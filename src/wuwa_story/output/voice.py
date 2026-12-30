"""Portable voice projects derived from a reading route, including its alternatives."""
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import wave

from ..sources.voice import VoiceLibrary, decode, voice_map
from ..text import clean, render_text
from .render import event_line


def groups(doc, selected):
    parts = doc["source"]["segments"]
    if selected is not None and not 1 <= selected <= len(parts):
        raise ValueError(f"段号超出范围，共 {len(parts)} 段")
    for number, part in enumerate(parts, 1):
        if selected is not None and selected != number:
            continue
        start, end = part["event_start"], part["event_end"]
        if not 0 <= start <= end <= len(doc["events"]):
            raise ValueError(f"第 {number} 段事件范围无效")
        yield number, "", part, doc["events"][start:end]
        for alt in part.get("conditional_alternatives", []):
            yield number, f"条件分支 {alt['index'] + 1} · 可用性待核", alt, alt["events"]


def describe(event, gender):
    def show(text):
        return clean(render_text(text or "", gender))
    if event["kind"] == "dialogue":
        return show(event["display_name"]), show(event.get("resolved_text") or event["raw_text"]) or "【正文缺失】"
    if event["kind"] == "choice":
        return "已选", show(event["options"][event["selected_index"]]["text"]) or "【交互选项】"
    fields = {"text", "title", "body"}
    return "", event_line({k: render_text(v, gender) if k in fields and isinstance(v, str) else v
                           for k, v in event.items()})


def build(doc, selected, gender, library, decoder, root):
    rows, sections, cache = [], [], {}
    (root / "audio").mkdir(parents=True)
    for number, branch, part, events in groups(doc, selected):
        sections.append(dict(segment=number, branch=branch, state_key=part.get("state_key"),
                             gaps=part.get("gaps", []), start=len(rows), end=len(rows)+len(events)))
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
            if source not in cache:
                filename = f"audio/{len(cache)+1:05}.wav"
                target = root / filename
                try:
                    cache[source] = dict(audio=filename, **decode(decoder, source, target))
                except (ValueError, OSError, wave.Error, EOFError, subprocess.TimeoutExpired) as exc:
                    target.unlink(missing_ok=True)
                    cache[source] = dict(status="解码失败", error=str(exc))
            row.update(cache[source])
    counts = Counter(r["status"] for r in rows if r["event"]["kind"] == "dialogue")
    return dict(format_version=1, title=doc["title"], quest_id=doc["quest_id"], gender=gender,
                basis=doc["route"]["basis"], segment=selected, sections=sections, rows=rows,
                stats=dict(dialogues=sum(counts.values()), files=sum("audio" in v for v in cache.values()),
                           statuses=dict(counts)))


def save(project, root):
    from .voice_html import render
    (root / "story.json").write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    with (root / "dialogue.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("序号 段号 分支 类型 角色 WhoId 台词 文本ID 语音ID 原文件 WAV 秒 状态".split())
        for r in project["rows"]:
            e = r["event"]
            values = [r["number"], r["segment"], r["branch"], e["kind"], r["speaker"],
                      e.get("speaker_id"), r["text"], e.get("text_id"), r.get("voice_id"),
                      r.get("source_file"), r.get("audio"), r.get("duration"), r["status"]]
            writer.writerow("'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                            else v for v in values)
    (root / "index.html").write_text(render(project), encoding="utf-8")


def run_voice(args, doc, choices, context):
    from ..engine.story import StoryEngine
    from ..sources.config import ConfigDB
    from ..sources.universe import UniverseSource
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
    save(project, root)
    print(root / "index.html")
    print(json.dumps(project["stats"], ensure_ascii=False))
