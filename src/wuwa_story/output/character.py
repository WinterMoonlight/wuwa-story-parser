"""Optional character audio, transcripts and offline audition page."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import os
import unicodedata
from datetime import datetime
from itertools import groupby
from pathlib import Path
import re
import shutil
import subprocess
import wave

from ..engine.character import collect, select_speakers
from ..sources.voice import VoiceLibrary, decode, voice_map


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


def write_text(rows, root):
    with (root/"dialogue.csv").open("w", encoding="utf-8-sig", newline="") as stream, (
            root/"台词.txt").open("w", encoding="utf-8-sig") as txt:
        writer = csv.writer(stream)
        writer.writerow("序号 角色 WhoId 版本 文件 台词 秒 原文件 语音ID 文本ID 流程/流程ID/状态ID/对白ID 状态 备注".split())
        for r in rows:
            file = r.get("audio") or r.get("source_file", "")
            notes = "、".join(r["flags"])
            txt.write(f'{r["number"]:05}  {file}  {r["speaker"]}（{r["version"]}）  {r["text"]}'
                      + (f"  [{notes}]" if notes else "") + "\n")
            values = [r["number"], r["speaker"], r["sid"], r["version"], file, r["text"],
                      r.get("duration"), r.get("source_file"), r["voice_id"], "|".join(r["keys"]),
                      "|".join(r["locations"]), r["status"], notes]
            writer.writerow("'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                            else v for v in values)


def export(rows, root, title, gender, decoder=None, text=False, html=False):
    root.mkdir(parents=True)
    for index, r in enumerate(rows, 1):
        r["number"] = index
    if decoder:
        convert(rows, root, decoder)
    if text:
        write_text(rows, root)
    stats = dict(dialogues=len(rows), files=len({r["audio"] for r in rows if "audio" in r}),
                 statuses=dict(Counter(r["status"] for r in rows)))
    if html:
        from .voice_html import render
        sections = []
        for sid, group in groupby(rows, key=lambda r: r["sid"]):
            items = list(group)
            sections.append(dict(label=f'{items[0]["speaker"]} · ID {sid} · {len(items)} 条',
                                 gaps=[], start=items[0]["number"]-1, end=items[-1]["number"]))
        project = dict(character=True, title=title, gender=gender, stats=stats, rows=rows,
                       sections=sections, basis="剧情流程中的说话人记录")
        (root/"index.html").write_text(render(project), encoding="utf-8")
    issues = [f'{r["voice_id"]} {r["version"]} {r["status"]} {r.get("error", "")} '
              + " ".join(r["flags"]) + " " + " ".join(r["candidates"])
              for r in rows if r["status"] != "已匹配" or r["flags"]]
    if issues:
        (root/"待核实.txt").write_text("\n".join(issues), encoding="utf-8-sig")
    return stats


def run_character(args):
    from ..sources.config import ConfigDB
    from ..sources.universe import UniverseSource
    if not args.aki:
        raise ValueError("请指定 --aki 或设置 WUWA_AKI")
    if args.text_only and args.html:
        raise ValueError("--text-only 不生成音频，不能同时生成试听页")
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
    stats = export(rows, root, title, args.gender, decoder, args.text or args.text_only, args.html)
    print(f"共 {stats['dialogues']} 条记录，生成 {stats['files']} 个 WAV 文件")
    print("　".join(f"{k} {v}" for k, v in stats["statuses"].items()))
    if (root/"待核实.txt").exists():
        print("存在需核对的条目，详见待核实.txt")
