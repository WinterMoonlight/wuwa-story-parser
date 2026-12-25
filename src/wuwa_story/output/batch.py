"""Single-task and full reading exports share the same document builder."""
from collections import Counter
from datetime import datetime

from .audit import recovery_notes
from .chapters import write_chapter_reading_index
from .files import save, write_pair
from .render import event_line
from .reports import summarize, write_reports


def supplements(doc):
    for part in doc["unordered_attachments"]:
        if not part["events"]:
            continue
        label = "未选分支" if part["entry"].get("excluded") else "位置待核"
        yield f"【{label}】{doc['quest_id']} {doc['title']} · {part['state_key']}"
        yield from (event_line(e) for e in part["events"])
        yield ""


def export_reading(engine, output, quest_id=None, choices=None, context=None):
    source = engine.source
    batch = quest_id is None
    ids = source.reading_ids() if batch else [quest_id]
    if not ids or any(q not in source.quests for q in ids):
        raise ValueError(f"找不到任务 {quest_id}")
    if batch and choices:
        raise ValueError("选项覆盖仅适用于单个任务")
    root = output / datetime.now().strftime("%Y%m%d_%H%M%S_%f") / "覆盖阅读版" if batch else output
    report = {"tasks": [], "chapter_task_orders": engine.orders}
    blockers, extra, notes = [], [], []
    for qid in ids:
        doc = engine.build(qid, choices, context)
        unused = set(choices or {}) - {e["choice_key"] for e in doc["route"]["choices"]}
        if unused:
            raise ValueError(f"未经过的选项 {sorted(unused)}")
        kind = doc["classification"]["type_id"]
        folder = root / f"Type{kind}" / doc["classification"]["chapter"]["folder"] if batch else root
        files = write_pair(folder, doc)
        if batch:
            extra.extend(supplements(doc))
            notes.extend(recovery_notes(doc))
        counts = Counter(e["kind"] for e in doc["events"])
        gaps = doc["validation"]["gaps"]
        blockers.extend(dict(gap, quest_id=qid) for gap in gaps)
        report["tasks"].append({"quest_id": qid, "title": doc["title"], "type_id": kind,
                                "basis": doc["route"]["basis"], "counts": dict(counts), "gaps": len(gaps),
                                "attachments": len(doc["unordered_attachments"]),
                                "files": [f.relative_to(root).as_posix() for f in files]})
    report["summary"] = summarize(report["tasks"])
    if batch:
        write_chapter_reading_index(root, report, engine.db.chapter_tree())
        (root / "补充片段.txt").write_text("\n".join(extra), encoding="utf-8")
        write_reports(root, report, blockers, source, notes)
        save(root / "sources.json", {"UniverseEditorConfig": source.hashes, "ConfigDB": engine.db.hashes()})
    return root
