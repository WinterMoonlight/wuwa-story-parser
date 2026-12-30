"""Join ordered reading events to local Wwise sources without guessing by text."""
from collections import defaultdict
from pathlib import Path
import subprocess
import wave

from ..sources.binary import Buffer


def voice_map(db):
    result = {}
    for row in db.rows("db_plot_audio.db", "plotaudio"):
        table = Buffer(row["BinData"]).root()
        key = row["Id"]
        if table.text(0) != key or key in result:
            raise ValueError(f"语音表键冲突 {key}")
        result[key] = table.text(2)
    return result


class VoiceLibrary:
    def __init__(self, mapping, folder):
        self.mapping = mapping
        self.files = {}
        self.templates = defaultdict(list)
        for path in folder.glob("*.wem"):
            if not path.is_file():
                continue
            self.files[path.stem] = path
            if "_team_" in path.stem:
                self.templates[path.stem.partition("_team_")[0] + "_team_{VarParams}"].append(path)
        if not self.files:
            raise ValueError(f"找不到 WEM 文件 {folder}")

    def match(self, key, gender):
        voice = self.mapping.get(key)
        if not voice:
            return {"status": "无语音配置"}, None
        suffix = "_M" if gender == "male" else "_F"
        candidates = []
        variants = []
        for prefix in ("zh_", "gl_"):
            base = prefix + voice
            candidates.extend(self.templates.get(base, ()))
            for ending in ("", "_F", "_M"):
                path = self.files.get(base + ending)
                if path:
                    candidates.append(path)
                    if ending:
                        variants.append(path)
        info = {"voice_id": voice, "candidates": sorted(p.name for p in candidates)}
        if not candidates:
            return dict(info, status="缺少文件"), None
        if "{" in voice:
            return dict(info, status="动态参数待核实"), None
        options = [p for p in variants if p.stem.endswith(suffix)] if variants else candidates
        if not options:
            return dict(info, status="缺少所选性别版本"), None
        if len(options) != 1 or (variants and len(variants) != len(candidates)):
            return dict(info, status="多候选待核实"), None
        path = options[0]
        return dict(info, status="已匹配", source_file=path.name,
                    variant=gender if variants else "common", prefix=path.stem[:2]), path


def decode(decoder, source, target):
    # The caller supplies a fresh output folder; never write beside game inputs.
    result = subprocess.run([str(decoder), "-i", "-o", str(target), str(source)],
                            capture_output=True, timeout=90)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace")[-300:] or f"exit {result.returncode}")
    with wave.open(str(target)) as wav:
        frames = wav.getnframes()
        if not frames or not wav.getframerate():
            raise ValueError("空音频")
        wav.setpos(frames - 1)
        if len(wav.readframes(1)) != wav.getsampwidth() * wav.getnchannels():
            raise ValueError("音频不完整")
        return dict(duration=round(frames / wav.getframerate(), 3),
                    sample_rate=wav.getframerate(), channels=wav.getnchannels())
