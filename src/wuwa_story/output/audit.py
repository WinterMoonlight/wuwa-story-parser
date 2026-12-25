"""Classify observable evidence separately from unresolved runtime behavior."""
from collections import Counter


def recovery_notes(doc):
    """Keep derived readings discoverable even after they cease to block the reading."""
    for event in doc["events"]:
        if quote := event.get("speaker_attribution"):
            detail = "、".join(quote["origin_text_ids"])
            if quote["introduction_text_id"]:
                detail += "，同组自我介绍 " + quote["introduction_text_id"]
            if quote["name"] != quote["state_label"]:
                detail += "，编辑器状态名为“" + quote["state_label"] + "”"
            note = f"引语署名 · {quote['name']} · {event['text_id']} → {detail}"
        elif event.get("text_source") == "voice_alias":
            ref = event["text_evidence"]
            note = (f"同语音引用补文 · {event['text_id']} → {ref['text_id']} · {ref['voice']}。"
                    "原始简中键缺失，尚未核听。")
        elif event["kind"] == "transition_popup":
            note = f"转场弹窗 · TransitionPopup {event['id']} · {event['title']} {event['body']}"
        elif event["kind"] == "enrollment_summary":
            note = f"学生证交接 · 节选自同组剧情提要 {event['text_id']}，面板关联仍待核。"
        else:
            continue
        yield {"quest_id": doc["quest_id"], "evidence": note}


def classify(gap, verified):
    kind = gap["kind"]
    if kind == "missing":
        code = gap.get("index_status")
        reasons = {"empty_state_slot": "状态索引槽为零",
                   "outside_state_index": "目标状态 ID 超出流程声明的状态范围",
                   "empty_flow_slot": "流程索引槽为零"}
        if verified and code in reasons:
            return "本地资源未收录", reasons[code] + "，对象表也未命中"
        return "读取路径待核", "请核对文件名、FLWH 索引和对象表"
    if kind == "missing_text":
        return "本地资源未收录", "简中 MultiText 未找到键 " + gap["text_id"]
    if kind == "empty_text":
        return "配置留空", "简中 MultiText 键存在，正文为空 " + gap["text_id"]
    if kind == "empty_talk_array":
        return "配置留空", f"ShowTalk 数组长度 {gap['talk_sizes']}，状态名 {gap['label']}"
    if kind == "unknown_speaker":
        return "署名待核", f"说话人 {gap['id']} 未解析到名称，状态名 {gap['state_label']} 仅供对照"
    if kind == "board_unverified":
        return "面板适配待核", f"系统类型 {gap['system_type']}，面板 ID {gap['id']}，没有确认正文来源"
    if kind == "enrollment_ui_unverified":
        return "面板关联待核", f"学生证交接已由同组剧情提要 {gap['outline_text_id']} 确认，实际界面绑定及返回行为待核"
    if kind == "unresolved_menu":
        return "依赖运行状态", f"{gap['key']} 依赖未提供的条件值，不能确定默认选项"
    if kind == "no_route":
        label = gap["internal_label"] or "未命名"
        if not gap["has_handbook"] and not gap["flow_name_literal"] and "完成提示" in label:
            return "完成提示配置", f"{label}，无独立回顾，任务文件未见剧情名称前缀"
        return "任务触发待核", f"{label}，未定位可执行的正文路径"
    if kind == "no_readable_events":
        return "控制节点待核", f"ShowTalk 数组长度 {gap['talk_sizes']}，未产生可读事件"
    return "其他待核", kind


def audit(source, blockers, tasks, notes=()):
    types = {task["quest_id"]: task["type_id"] for task in tasks}
    count = sum(map(len, source.states.values()))
    verified = count > 0 and source.checked_states == count
    records = []
    totals = Counter()
    for gap in blockers:
        category, reason = classify(gap, verified)
        kind = types[gap["quest_id"]]
        totals[category, kind] += 1
        records.append(dict(gap, type_id=kind, category=category, evidence=reason))
    lines = ["# 阅读稿缺口归因", "",
             f"已用 FLWH 文件头的独立索引复核 {source.checked_states}/{count} 条状态的对象位置。",
             "只描述当前本地快照。按所选路线中的出现次数统计，跨任务回顾可能重复。"
             "未定位的补充流程与未选分支另存于任务 JSON。", "",
             "| 归因 | Type1 | Type15 |", "|---|---:|---:|"]
    for category in dict.fromkeys(r["category"] for r in records):
        lines.append(f"| {category} | {totals[category, 1]} | {totals[category, 15]} |")
    for kind in (1, 15):
        lines.extend(["", f"## Type{kind}", ""])
        for record in records:
            if record["type_id"] == kind:
                key = record.get("state_key", "")
                lines.append(f"- **{record['category']}** · {record['quest_id']} · {record['evidence']}"
                             + (f" · \x60{key}\x60" if key else ""))
    if notes:
        lines.extend(["", "## 补证记录", "", "引语按原对白署名，保留当前场景的原始说话人 ID。", ""])
        lines.extend(f"- {note['quest_id']} · {note['evidence']}" for note in notes)
    return {"states": count, "verified_offsets": source.checked_states, "records": records,
            "recovery_notes": list(notes)}, "\n".join(lines) + "\n"
