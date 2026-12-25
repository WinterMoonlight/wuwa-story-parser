"""World text batches: per-category pairs, optional individual pairs and an audit."""
from collections import Counter, defaultdict
from datetime import datetime
import re
from urllib.parse import quote

from ..model import safe_name
from ..output.files import save
from . import CATEGORIES
from .catalog import UNTITLED, documents

SCHEMA = "4.0-lore-2"
NOTES = {
    "key_variant": "异写键补文",
    "shop_item_effect": "关联活动道具效果",
    "item_variant": "同名物品推定",
    "weapon_type": "同类武器推定",
    "skill_variant": "同类技能推定",
    "buff_stack_limit": "增益配置补参",
    "shared_skill_template": "同键技能补参",
}


def note(field):
    evidence = field.get("evidence") or field.get("parameter_evidence")
    if evidence:
        return f"〔{NOTES[evidence['method']]}〕"
    return ""


def title_reason(doc):
    if any(p.get("image_only") and "名称" in p["fields"] for p in doc["sections"]):
        return "image_only"
    statuses = {p["fields"]["名称"]["status"] for p in doc["sections"] if "名称" in p["fields"]}
    if "missing" in statuses:
        return "missing"
    return "empty" if "empty" in statuses else "unconfigured"


def render(doc):
    title = doc["title"]
    if title == UNTITLED:
        title = {"image_only": "【图片资料】", "empty": "【配置标题为空】",
                 "unconfigured": "【未配置名称】"}.get(title_reason(doc), UNTITLED)
    else:
        title += next((note(p["fields"]["名称"]) for p in doc["sections"]
                       if p["fields"].get("名称", {}).get("text") == title), "")
    lines = [f"【{doc['kind']} · {doc['id']}】{title}"]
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
        if part.get("image_only"):
            body.append("【图片面板，未配置文字标题和正文】")
            if item := part.get("linked_item"):
                body.append(f"关联物品　{item['name']}（{item['id']}）")
        for key, value in fields.items():
            text = value.get("rendered", value["text"])
            if not text or key == "标题":
                continue
            if key == "效果" and part["source"]["table"] == "weaponconf":
                continue  # Display the per-rank values below.
            if value.get("variants"):
                for variant in value["variants"]:
                    body.append(f"【{key} · 第 {variant['group']} 组】\n{variant['rendered']}")
                continue
            if key == "释义" and "rendered" in part:
                text = part["rendered"]
            if key == "名称" and text == doc["title"]:
                continue
            # A repeated value can be meaningful (e.g. 未知 for several profile fields).
            if key in ("角色简介", "简介", "用途", "背景", "物品描述", "获得说明", "描述",
                       "发现后描述", "技能描述", "技能简述", "补充描述"):
                if text in descriptions and "evidence" not in value:
                    continue
                descriptions.add(text)
            if marker := note(value):
                key = marker if key == "释义" else key + marker
            if "progress_template" in value:
                key += "〔称号进度模板，未读取玩家进度〕"
            if key == "正文":
                body.append(text)
            elif len(text) > 70 or "\n" in text:
                body.append(f"【{key}】\n{text}")
            else:
                body.append(f"{key}　{text}")
        if "level" in part:
            body.append(note(part) + (part["rendered"] or "【效果文本待核】"))
        if not body and not heading:
            continue
        if label != previous:
            lines.extend(["", f"—— {label} ——"])
        previous = label
        if heading:
            lines.append(f"【{heading}】" + note(fields["标题"]))
        lines.extend(body)
    if len(lines) == 1:
        lines.extend(["", "【未取到更多文本，见 JSON 字段状态】"])
    return "\n".join(lines).rstrip() + "\n"


def audit(records):
    counts = Counter()
    issues = []
    recoveries = []
    progress = []
    for doc in records:
        if doc["title"] == UNTITLED:
            issues.append({**doc["source"], "issue": "untitled", "reason": title_reason(doc)})
        for part in doc["sections"]:
            source = {**part["source"], "entry_id": doc["id"], "entry_table": doc["source"]["table"]}
            for name, field in part["fields"].items():
                counts[field["status"]] += 1
                if field["status"] == "missing":
                    issues.append({**source, "issue": "missing", "reason": "not_in_multitext",
                                   "field": name, "key": field["key"]})
                elif field["status"] == "recovered":
                    recoveries.append({**source, "field": name, "key": field["key"],
                                       "evidence": field["evidence"]})
                if "parameter_evidence" in field:
                    recoveries.append({**source, "field": name, "evidence": field["parameter_evidence"]})
                if "progress_template" in field:
                    progress.append({**source, "field": name, "key": field["key"],
                                     "title_source": field["progress_template"]})
                    continue
                # Weapon and term templates are checked against the section renderings below.
                if (source["table"], name) in {("weaponconf", "效果"), ("termconfig", "释义")}:
                    continue
                for variant in field.get("variants") or [field]:
                    tokens = re.findall(r"\{[0-9]+\}", variant.get("rendered", field["text"]))
                    if tokens:
                        issues.append({**source, "issue": "unresolved_parameters", "field": name,
                                       "group": variant.get("group"), "section": part["label"], "tokens": tokens})
            if "parameter_evidence" in part:
                recoveries.append({**source, "section": part["label"], "evidence": part["parameter_evidence"]})
            unresolved = re.findall(r"\{[0-9]+\}", part.get("rendered", ""))
            if unresolved:
                issues.append({**source, "issue": "unresolved_parameters",
                               "section": part["label"], "tokens": unresolved})
    return {"field_counts": dict(counts), "issues": issues, "recoveries": recoveries,
            "progress_templates": progress}


def summarize(categories):
    categories = list(categories)
    issues = [i for category in categories for i in category["issues"]]
    recovered = [r for category in categories for r in category["recoveries"]]
    keys = [i["key"] for i in issues if i["issue"] == "missing"]
    original = keys + [r["key"] for r in recovered if "key" in r]
    return {
        "original_missing_references": len(original), "original_missing_keys": len(set(original)),
        "missing_references": len(keys), "missing_keys": len(set(keys)),
        "missing_by_field": dict(Counter(i["field"] for i in issues if i["issue"] == "missing")),
        "untitled_by_reason": dict(Counter(i["reason"] for i in issues if i["issue"] == "untitled")),
        "unresolved_parameters": sum(i["issue"] == "unresolved_parameters" for i in issues),
        "progress_templates": sum(len(c["progress_templates"]) for c in categories),
        "recoveries_by_method": dict(Counter(r["evidence"]["method"] for r in recovered)),
    }


def summary_lines(summary):
    titles = summary["untitled_by_reason"]
    methods = summary["recoveries_by_method"]
    lines = [
        "## 核对结果", "",
        f"原始配置缺少 {summary['original_missing_keys']} 个简中键，涉及 "
        f"{summary['original_missing_references']} 处引用。补充后仍有 {summary['missing_keys']} 个键、"
        f"{summary['missing_references']} 处引用没有对应文本。", "",
        f"无标题 {sum(titles.values())} 条，其中缺键 {titles.get('missing', 0)} 条、"
        f"空标题 {titles.get('empty', 0)} 条、未配置名称 {titles.get('unconfigured', 0)} 条、"
        f"纯图片面板 {titles.get('image_only', 0)} 条。", "",
        f"静态参数待核 {summary['unresolved_parameters']} 处。"
        f"称号进度模板 {summary['progress_templates']} 处，保留玩家进度占位符。", "",
    ]
    if methods:
        lines.extend(["补充依据按引用次数统计。", ""])
        lines.extend(f"- {NOTES[key]} {count} 处" for key, count in methods.items())
        lines.append("")
    return lines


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
    intro = ["# 鸣潮 · 世界观文本", "",
             "按配置记录统计，图鉴可能引用其他分类。包含未解锁或未展示的内容。"
             "文本键、原文和来源见 JSON。", "",
             "〔〕标明补充依据。同类推定和关联道具效果仅供参考，原字段未改写。"
             "无标题包括空标题、图片面板和缺键等情况，与缺键数可能重叠。", "",
             "[查看核对报告](核对报告.json)", ""]
    lines = []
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
                  f"补充字段或参数 {len(details['recoveries'])} 处。仍缺本地化的字段引用 {issues['missing']} 处。"
                  f"无标题 {issues['untitled']} 条。静态参数待核 {issues['unresolved_parameters']} 处。"
                  f"称号进度模板 {len(details['progress_templates'])} 处。", ""]
        if split or (category == "roles" and len(records) > 1):
            for r in records:
                table_name = r["source"]["table"]
                title = safe_name(r["title"])[:40].rstrip(". ")
                stem = f"分条/{name}/{table_name}/{r['id']}_{title}"
                pair(root, stem, [r])
                lines.append(f"- {r['kind']} · {r['id']} · {title} · {links(stem)}")
            lines.append("")
    report["summary"] = summarize(report["categories"].values())
    report["sources"] = db.hashes()
    save(root / "核对报告.json", report)
    index = intro + summary_lines(report["summary"]) + lines
    (root / "索引.md").write_text("\n".join(index), encoding="utf-8")
    return root, report["counts"]
