"""Regenerate reading text from saved JSON without running the story engine."""
from hashlib import sha256

from ..model import SCHEMA, validate_document
from .batch import supplements
from .chapters import write_chapter_reading_index
from .files import load_json, within
from .render import render


def refresh_reading(root, db=None):
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"找不到阅读稿目录 {root}")
    report_path = root / "覆盖报告.json"
    report = load_json(report_path) if report_path.is_file() else None
    if report is not None:
        name = "db_QuestTree.db"
        expected = load_json(root / "sources.json")["ConfigDB"][name]
        if db is None or sha256((db.root / name).read_bytes()).hexdigest() != expected:
            raise ValueError("章节树与原始批次不一致，无法刷新连读稿")
        tree = list(db.chapter_tree())
        files = []
        for task in report["tasks"]:
            path, text = (within(root, f) for f in task["files"])
            if path.suffix != ".json" or path.with_suffix(".txt") != text:
                raise ValueError(f"任务文件不配对 {path}")
            files.append((path, task["quest_id"]))
    else:
        files = [(path, None) for path in sorted(root.glob("*.json"))]
    planned, extra = {}, []
    for path, expected_id in files:
        doc = load_json(path)
        if not isinstance(doc, dict) or doc.get("schema_version") != SCHEMA:
            if report is not None:
                raise ValueError(f"批次含不支持的任务文件 {path}")
            continue
        validate_document(doc, expected_id)
        target = within(root, path.relative_to(root).with_suffix(".txt"))
        planned[target] = render(doc)
        extra.extend(supplements(doc))
    if not planned:
        raise ValueError("未找到可刷新的 4.0 阅读稿")
    changed = 0
    for path, content in planned.items():
        if not path.exists() or path.read_text("utf-8") != content:
            path.write_text(content, encoding="utf-8")
            changed += 1
    if report is not None:
        (root / "补充片段.txt").write_text("\n".join(extra), encoding="utf-8")
        write_chapter_reading_index(root, report, tree)
    return {"task_files": len(planned), "txt_changed": changed}
