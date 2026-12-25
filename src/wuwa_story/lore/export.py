"""World text batches: per-category pairs, optional individual pairs and an audit."""
from collections import Counter, defaultdict
from datetime import datetime
import re
from urllib.parse import quote

from ..model import safe_name
from ..output.files import save
from . import CATEGORIES
from .catalog import UNTITLED, documents

SCHEMA = "4.0-lore-1"


def render(doc):
    lines = [f"【{doc['kind']} · {doc['id']}】{doc['title']}"]
    if doc["category"] == "chains":
        meta = doc["metadata"]
        lines.append(f"组 {meta['GroupId']} · 第 {meta['GroupIndex']} 节点")
    previous = None
    descriptions = set()
    for part in doc["sections"]:
        label = part["label"]
        fields = part["fields"]
        heading = fields.get("标题", {}).get("text")
        body = []
        for key, value in fields.items():
            text = value["text"]
            if not text or key == "标题":
                continue
            if key == "效果" and doc["source"]["table"] == "weaponconf":
                continue  # Display the per-rank values below.
            if key == "释义" and "rendered" in part:
                text = part["rendered"]
            if key == "名称" and text == doc["title"]:
                continue
            # A repeated value can be meaningful (e.g. 未知 for several profile fields).
            if key in ("角色简介", "简介", "用途", "背景", "物品描述", "获得说明", "描述",
                       "发现后描述", "技能描述", "技能简述", "补充描述"):
                if text in descriptions:
                    continue
                descriptions.add(text)
            if key == "正文":
                body.append(text)
            elif len(text) > 70 or "\n" in text:
                body.append(f"【{key}】\n{text}")
            else:
                body.append(f"{key}　{text}")
        if "level" in part:
            body.append(part["rendered"] or "【效果文本待核】")
        if not body and not heading:
            continue
        if label != previous:
            lines.extend(["", f"—— {label} ——"])
        previous = label
        if heading:
            lines.append(f"【{heading}】")
        lines.extend(body)
    if len(lines) == 1:
        lines.extend(["", "【未取到更多文本，见 JSON 字段状态】"])
    return "\n".join(lines).rstrip() + "\n"


def audit(records):
    counts = Counter()
    issues = []
    for doc in records:
        if doc["title"] == UNTITLED:
            issues.append({**doc["source"], "issue": "untitled"})
        for part in doc["sections"]:
            for name, field in part["fields"].items():
                counts[field["status"]] += 1
                if field["status"] == "missing":
                    issues.append({**part["source"], "issue": "missing", "entry_id": doc["id"],
                                   "field": name, "key": field["key"]})
            unresolved = re.findall(r"\{[0-9]+\}", part.get("rendered", ""))
            if unresolved:
                issues.append({**part["source"], "issue": "unresolved_parameters",
                               "entry_id": doc["id"], "section": part["label"], "tokens": unresolved})
    return {"field_counts": dict(counts), "issues": issues}


def pair(root, stem, records):
    txt = root / (stem + ".txt")
    txt.parent.mkdir(parents=True, exist_ok=True)
    txt.write_text("\n\n".join(render(r).rstrip() for r in records) + "\n", encoding="utf-8")
    save(root / (stem + ".json"), {"schema_version": SCHEMA, "records": records})


def links(stem):
    target = quote(stem, safe="/")
    return f"[TXT]({target}.txt) · [JSON]({target}.json)"


def export_lore(db, output, categories=None, table=None, entry_id=None, split=False):
    categories = categories or list(CATEGORIES)
    grouped = defaultdict(list)
    for record in documents(db, categories, table, entry_id):
        grouped[record["category"]].append(record)
    if not grouped:
        raise ValueError(f"未找到匹配的世界观条目，检查分类、表名 {table} 和 ID {entry_id}")
    root = output / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    root.mkdir(parents=True)
    lines = ["# 鸣潮 · 世界观文本", "",
             "按配置记录统计，图鉴可能引用其他分类。包含未解锁或未展示的内容。"
             "文本键、原文和来源见 JSON。", "", "[查看核对报告](核对报告.json)", ""]
    report = {"schema_version": SCHEMA, "counts": {}, "tables": {}, "categories": {}}
    for category, records in grouped.items():
        name = CATEGORIES[category]
        pair(root, name, records)
        report["counts"][category] = len(records)
        tables = Counter(r["source"]["table"] for r in records)
        report["tables"].update(tables)
        details = report["categories"][category] = audit(records)
        issues = Counter(i["issue"] for i in details["issues"])
        lines += [f"## {name} · {len(records)} 条", "", links(name), "",
                  " · ".join(f"{k} ({n})" for k, n in tables.items()), "",
                  f"缺少本地化的字段引用 {details['field_counts'].get('missing', 0)} 处。"
                  f"名称待核 {issues['untitled']} 条。参数未能完全替换 {issues['unresolved_parameters']} 处。", ""]
        if split or (category == "roles" and len(records) > 1):
            for r in records:
                table_name = r["source"]["table"]
                title = safe_name(r["title"])[:40].rstrip(". ")
                stem = f"分条/{name}/{table_name}/{r['id']}_{title}"
                pair(root, stem, [r])
                lines.append(f"- {r['kind']} · {r['id']} · {title} · {links(stem)}")
            lines.append("")
    report["sources"] = db.hashes()
    save(root / "核对报告.json", report)
    (root / "索引.md").write_text("\n".join(lines), encoding="utf-8")
    return root, report["counts"]
