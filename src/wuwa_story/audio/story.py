"""Export each dialogue occurrence in reading order, with alternatives kept separate."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import wave

from ..engine.dialogue import groups, describe
from .library import VoiceLibrary, decode, voice_map
from .table import write_table


def build(doc, selected, gender, library, decoder, root):
    rows, cache, failures = [], {}, {}
    (root / "audio").mkdir(parents=True)
    for number, branch, part, events in groups(doc, selected):
        folder = "audio"
        if branch:
            folder = f"alternatives/segment-{number:04}/branch-{int(part['index'])+1:03}"
            (root / folder).mkdir(parents=True, exist_ok=True)
        for event in events:
            name, text = describe(event, gender)
            row = dict(number=len(rows)+1, segment=number, branch=branch, speaker=name,
                       text=text, event=event, status="非对白")
            rows.append(row)
            if event["kind"] != "dialogue":
                continue
            match, source = library.match(event["text_id"], gender)
            row.update(match)
            if source is None:
                continue
            if source in failures:
                row.update(status="解码失败", error=failures[source])
                continue
            filename = f"{folder}/{row['number']:05}.wav"
            target = root / filename
            try:
                if source in cache:
                    original, data = cache[source]
                    shutil.copyfile(original, target)
                else:
                    data = decode(decoder, source, target)
                    cache[source] = target, data
                row.update(audio=filename, **data)
            except (ValueError, OSError, wave.Error, EOFError, subprocess.TimeoutExpired) as exc:
                target.unlink(missing_ok=True)
                if source not in cache:
                    failures[source] = str(exc)
                row.update(status="解码失败", error=str(exc))
    counts = Counter(r["status"] for r in rows if r["event"]["kind"] == "dialogue")
    return dict(rows=rows, stats=dict(dialogues=sum(counts.values()), files=sum("audio" in r for r in rows),
                                      statuses=dict(counts)))


def run_voice(args, doc, choices, context):
    from ..engine.story import StoryEngine
    from ..sources.config import ConfigDB
    from ..sources.universe import UniverseSource
    if not args.aki:
        raise ValueError("请指定 --aki 或设置 WUWA_AKI")
    db = ConfigDB(args.aki / "ConfigDB")
    if doc is None:
        source = UniverseSource(args.aki / "Config/UniverseEditorConfig")
        doc = StoryEngine(source, db).build(args.quest_id, choices, context)
    if type(doc.get("quest_id")) is not int or not doc.get("source", {}).get("segments"):
        raise ValueError("需要含剧情段落的 export-recap JSON")
    if args.list_segments:
        for n, branch, _, events in groups(doc, args.segment):
            first = next((describe(e, args.gender)[1] for e in events if e["kind"] == "dialogue"), "—")
            print(n, branch, len(events), first[:55])
        return
    decoder = args.decoder or shutil.which("vgmstream-cli")
    if not decoder or not Path(decoder).is_file():
        raise ValueError("请用 --decoder 指定 vgmstream-cli")
    library = VoiceLibrary(voice_map(db), args.aki / "WwiseAudio_Generated/WwiseExternalSource")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    root = args.output / f"{doc['quest_id']}_{args.segment or 'all'}_{args.gender}_{stamp}"
    project = build(doc, args.segment, args.gender, library, Path(decoder).resolve(), root)
    write_table(project["rows"], root)
    print(root / "dialogue.csv")
    print(json.dumps(project["stats"], ensure_ascii=False))
