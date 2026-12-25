"""Export evidence in handbook order without simulating control flow."""
from collections import Counter
from datetime import datetime

from .output.files import save


def collect(source, qid, texts, speakers):
    quest = source.quests.get(qid)
    entries = []
    counts = Counter()
    for entry in source.books.get(qid, []):
        row = dict(entry)
        entries.append(row)
        if not entry.get("Flow", {}).get("FlowListName"):
            continue
        result = source.lookup(entry["Flow"])
        row["state"] = result
        counts[result["status"]] += 1
        for action in result.get("actions", []):
            if action["kind"] == "unknown":
                counts["unknown_actions"] += 1
            for item in action.get("items", []):
                key = item["TidTalk"]
                if not key:
                    counts["empty_nodes"] += 1
                    continue
                item["text"] = texts.get(key)
                identity = speakers.get(item["WhoId"], {})
                item["speaker"] = identity.get("name")
                item["configured_empty_name"] = bool(identity.get("configured_empty_name"))
                counts["candidates"] += 1
                if not item["text"]:
                    counts["missing_text"] += 1
                if item["configured_empty_name"]:
                    counts["unnamed"] += 1
                elif not item["speaker"]:
                    counts["missing_speaker"] += 1
                if item.get("field9", key) != key:
                    counts["different_keys"] += 1
    return {"quest_id": qid, "quest": quest, "title": texts.get(quest.get("TidName")) if quest else None,
            "has_handbook": qid in source.books, "status": "candidates_only",
            "counts": dict(counts), "entries": entries}


def render(doc):
    lines = [f"{doc['quest_id']} {doc['title'] or ''}", "回顾候选 · 未验证分支、跳转与实机顺序"]
    if not doc["has_handbook"]:
        lines.append("【没有回顾配置】")
    for entry in doc["entries"]:
        if not entry.get("Flow", {}).get("FlowListName"):
            lines.append(f"【提示键 {entry['hint']}】")
            continue
        ref = entry["Flow"]
        state = entry["state"]
        lines.append(f"\n[{ref['FlowListName']} / {ref['FlowId']} / {ref['StateId']}]")
        if state["status"] != "matched":
            lines.append(f"【流程待核 {state['status']}】")
        for action in state.get("actions", []):
            if action["kind"] == "unknown":
                lines.append(f"【未解析动作 {action['tag']}】")
            for item in action.get("items", []):
                if not item["TidTalk"]:
                    lines.append("【空正文节点】")
                    continue
                who = "无署名" if item["configured_empty_name"] else item["speaker"] or f"#{item['WhoId']}"
                lines.append(f"{who}：{item['text'] or item['TidTalk']}")
    return "\n".join(lines) + "\n"


def export_candidates(source, db, output, quest_id=None):
    texts, speakers = db.texts, db.speakers.records
    selected = set(source.reading_ids())
    ids = sorted(selected | source.books.keys()) if quest_id is None else [quest_id]
    if quest_id is not None and quest_id not in source.quests and quest_id not in source.books:
        raise ValueError(f"找不到任务 {quest_id}")
    root = output / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    root.mkdir(parents=True)
    totals = Counter()
    tasks = []
    gaps = []
    for qid in ids:
        doc = collect(source, qid, texts, speakers)
        totals.update(doc["counts"])
        tasks.append({k: v for k, v in doc.items() if k != "entries"})
        for entry in doc["entries"]:
            if "state" in entry and entry["state"]["status"] != "matched":
                gaps.append({"quest_id": qid, **entry})
        save(root / f"{qid}.json", doc)
        (root / f"{qid}.txt").write_text(render(doc), encoding="utf-8")
    details, hashes = source.inventory()
    save(root / "sources.json", {"UniverseEditorConfig": hashes, "ConfigDB": db.hashes()})
    summary = {"quests": len(source.quests), "types": dict(Counter(q["Type"] for q in source.quests.values())),
               "handbooks": len(source.books), **details,
               "redirects": db.redirects, "selected": len(ids), "counts": dict(totals)}
    save(root / "report.json", {"status": "candidates_only", "summary": summary, "gaps": gaps, "tasks": tasks})
    return root
