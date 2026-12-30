"""Character dialogue audio and optional transcripts."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import os
import unicodedata
from datetime import datetime
from pathlib import Path
import re
import shutil
import subprocess
import wave

from ..engine.dialogue import occurrences, select_speakers
from ..text import clean, render_text
from .library import VoiceLibrary, decode, voice_map
from .table import write_table


def collect(universe, db, library, speakers, gender):
    refs = defaultdict(set)
    owners = defaultdict(set)
    for sid, key, location in occurrences(universe):
        if not library.mapping.get(key):
            continue
        owners[library.mapping[key]].add(sid)
        if sid in speakers:
            refs[sid, key].add(location)
    groups = {}
    for (sid, key), locations in refs.items():
        voice = library.mapping[key]
        variants = ("female", "male") if gender == "all" else (gender,)
        for view in variants:
            match, path = library.match(key, view)
            if not path and match["status"] == "缺少所选性别版本":
                match["variant"] = view
            variant = match.get("variant", "common")
            group = (sid, voice, variant)
            if group not in groups:
                groups[group] = dict(match, sid=sid, speaker=clean(speakers[sid]), path=path,
                                     keys=[], locations=set(), texts=[], flags=[])
            row = groups[group]
            row["keys"].append(key)
            row["locations"].update(locations)
            raw = db.texts.get(key) or ""
            if variant == "common" and gender == "all":
                texts = [clean(render_text(raw, g)) for g in variants]
            else:
                texts = [clean(render_text(raw, view))]
            row["texts"].extend(texts)
            if variant == "common":
                break
    if not groups:
        raise ValueError("没有找到该说话人的剧情语音配置")
    rows = []
    for (sid, voice, variant), row in groups.items():
        texts = list(dict.fromkeys(row.pop("texts")))
        flags = row["flags"]
        if len(texts) > 1:
            flags.append("多种字幕待核实")
        if "" in texts:
            flags.append("字幕缺失")
        if len(owners[voice]) > 1:
            flags.append("多说话人共用")
        row["text"] = " / ".join(t or "【字幕缺失】" for t in texts)
        row["locations"] = sorted(row["locations"])
        row["variant"] = variant
        row["version"] = {"common": "通用", "female": "女漂", "male": "男漂"}[variant]
        if row.get("prefix") == "gl":
            row["version"] += " · GL"
        rows.append(row)
    return sorted(rows, key=lambda r: (r["sid"], r["locations"][0].rsplit("/", 1)[0],
                                       int(r["locations"][0].rsplit("/", 1)[1]), r["variant"]))


def _safe_part(value):
    value = unicodedata.normalize("NFC", " ".join(value.split()))
    table = str.maketrans('<>:"/\\|?*', '＜＞：＂／＼｜？＊')
    return re.sub(r'[\x00-\x1f]', '', value.translate(table)).strip(" .")


def audio_names(rows, folder):
    """Allocate names before parallel decoding, including case-insensitive collisions."""
    limit = 120
    if os.name == "nt":
        limit = min(limit, 250 - len(str(folder.resolve()).encode("utf-16-le")) // 2)
    if limit < 24:
        raise ValueError("输出目录路径过长，请用 --output 指定更短的目录")
    names, used = {}, set()
    for row in rows:
        src = row["path"]
        if not src or src in names:
            continue
        speaker = _safe_part(row["speaker"]) or "未署名"
        text = _safe_part(row["text"]) or "【字幕缺失】"
        stem = f"{speaker} - {text}"
        tag = {"female": " [女漂]", "male": " [男漂]"}.get(row["variant"], "")
        if row.get("prefix") == "gl":
            tag += " [GL]"
        number = 1
        while True:
            suffix = tag + (f" ({number})" if number > 1 else "") + ".wav"
            short = stem
            for encoding, budget in (("utf-16-le", limit * 2), ("utf-8", 240)):
                available = budget - len(suffix.encode(encoding))
                encoded = short.encode(encoding)
                if len(encoded) > available:
                    end = available - len("…".encode(encoding))
                    short = encoded[:end].decode(encoding, errors="ignore") + "…"
            name = short + suffix
            if name.casefold() not in used:
                names[src] = name
                used.add(name.casefold())
                break
            number += 1
    return names


def convert(rows, root, decoder):
    folder = root / "audio"
    folder.mkdir()
    sources = audio_names(rows, folder)

    def one(item):
        index, source = item
        target = folder / f"{index:05}.wav"
        try:
            data = decode(decoder, source, target)
            target.rename(folder / sources[source])
            return dict(data, audio="audio/" + sources[source])
        except (ValueError, OSError, wave.Error, EOFError, subprocess.TimeoutExpired) as exc:
            target.unlink(missing_ok=True)
            return dict(status="解码失败", error=str(exc))

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = {}
        for src, result in zip(sources, pool.map(one, enumerate(sources, 1))):
            results[src] = result
            if len(results) % 50 == 0 or len(results) == len(sources):
                print(f"音频处理 {len(results)}/{len(sources)}", flush=True)
    for row in rows:
        if row["path"]:
            row.update(results[row["path"]])


def export(rows, root, decoder=None, text=False, table=True):
    root.mkdir(parents=True)
    for index, row in enumerate(rows, 1):
        row["number"] = index
    if decoder:
        convert(rows, root, decoder)
    if table:
        write_table(rows, root)
    if text:
        with (root / "台词.txt").open("w", encoding="utf-8-sig") as txt:
            for r in rows:
                file = r.get("audio") or r.get("source_file", "")
                notes = "、".join(r["flags"])
                txt.write(f'{r["number"]:05}  {file}  {r["speaker"]}（{r["version"]}）  {r["text"]}'
                          + (f"  [{notes}]" if notes else "") + "\n")
    return dict(dialogues=len(rows), files=len({r["audio"] for r in rows if "audio" in r}),
                statuses=dict(Counter(r["status"] for r in rows)))


def run_character(args):
    from ..sources.config import ConfigDB
    from ..sources.universe import UniverseSource
    if not args.aki:
        raise ValueError("请指定 --aki 或设置 WUWA_AKI")
    decoder = None
    if not args.text_only:
        executable = args.decoder or shutil.which("vgmstream-cli")
        if not executable or not Path(executable).is_file():
            raise ValueError("请指定 --decoder 或设置 WUWA_DECODER")
        decoder = Path(executable).resolve()
    db = ConfigDB(args.aki / "ConfigDB")
    speakers = select_speakers(db.speakers.records, args.character, args.speaker_id)
    title = args.character or speakers[args.speaker_id]
    library = VoiceLibrary(voice_map(db), args.aki / "WwiseAudio_Generated/WwiseExternalSource")
    universe = UniverseSource(args.aki / "Config/UniverseEditorConfig")
    rows = collect(universe, db, library, speakers, args.gender)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title)[:60]
    root = args.output / f"{safe}_{args.gender}_{stamp}"
    print(f"{title} · {len(rows)} 条 · {root}", flush=True)
    stats = export(rows, root, decoder, args.text or args.text_only, not args.audio_only)
    print(f"共 {stats['dialogues']} 条记录，生成 {stats['files']} 个 WAV 文件")
    print("　".join(f"{k} {v}" for k, v in stats["statuses"].items()))
    if any(r["flags"] or r["status"] != "已匹配" for r in rows):
        print("部分记录待核实" + ("，请查看对照表备注" if not args.audio_only else ""))
