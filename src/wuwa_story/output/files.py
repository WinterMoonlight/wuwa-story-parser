"""Shared UTF-8 serialization for task pairs and reports."""
import json
from pathlib import Path

from ..model import safe_name, validate_document
from .render import render


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_pair(folder, doc):
    validate_document(doc)
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{doc['quest_id']}_{safe_name(doc['title'])}"
    paths = [folder / (base + ext) for ext in (".json", ".txt")]
    save(paths[0], doc)
    paths[1].write_text(render(doc), encoding="utf-8")
    return paths


def within(root, relative):
    path = (root / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(root.resolve()):
        raise ValueError(f"批次文件超出目录 {relative}")
    return path
