from ..text import clean


def event_line(event):
    if event["kind"] == "transition_popup":
        return "【转场】" + " · ".join(clean(x) for x in (event["title"], event["body"]) if x)
    if event["kind"] == "enrollment_summary":
        return "【入学办理 · 剧情提要节选】" + clean(event["text"])
    if event["kind"] in ("information_board", "letter"):
        return f"【{clean(event['title'])}】\n{clean(event['body'])}"
    if event["kind"] == "system_tip":
        return "【系统提示】" + clean(event["text"])
    if event["kind"] == "choice":
        opt = event["options"][event["selected_index"]]
        return "▷ " + (clean(opt["text"]) or "【交互选项】")
    if event["kind"] == "dialogue":
        name = clean(event["display_name"])
        if event.get("speaker_attribution"):
            name = "〔引语〕" + name
        if event.get("state_label"):
            name += f"（状态名：{clean(event['state_label'])}）"
        if event.get("text_source") == "voice_alias":
            return f"{name}：{clean(event['resolved_text'])}〔同语音引用补文〕"
        text = clean(event["raw_text"]) or "【正文缺失】"
        return f"{name}：{text}"
    if event["kind"] == "subtitle":
        return "〔字幕〕" + clean(event["text"])
    return f"【{clean(event['text'])}】"


def render(doc):
    lines = [doc["title"], ""]
    if review := doc.get("reading_review"):
        labels = {"readable": "可阅读", "readable_with_gaps": "带明确缺口可阅读",
                  "materials_only": "仅作资料"}
        lines.append(f"【{labels[review['verdict']]}】{review['summary']}")
        lines.extend(review.get("limitations", []))
        lines.append("")
    basis = doc["route"]["basis"]
    if basis != "handbook":
        lines.append({"chapter_window": "【按章节总回顾划分，任务边界待核】",
                      "task_tree": "【按任务树列出，条件分支和并行顺序待核】",
                      "scene_draft": "【场景关联草稿，触发顺序待核】"}[basis])
    for part in doc["source"]["segments"]:
        callers = part["entry"].get("callers", [])
        if part["entry"].get("placement") == "completed_message":
            lines.append("【飞讯】")
        if basis == "task_tree" and callers:
            call = callers[0]
            if call.get("branch_path"):
                lines.append(f"【分支片段 · 节点 {call['node']}】")
        for event in doc["events"][part["event_start"]:part["event_end"]]:
            lines.append(event_line(event))
        for branch in part.get("conditional_alternatives", []):
            lines.append(f"【条件分支 {branch['index'] + 1} · 可用性待核】")
            lines.extend(event_line(event) for event in branch["events"])
        if part.get("conditional_alternatives"):
            lines.append("【条件分支结束】")
        reasons = {g["kind"] for g in part["gaps"]}
        if reasons & {"missing", "ambiguous"}:
            lines.append("【流程缺失或不唯一】")
        if "empty_talk_array" in reasons:
            lines.append("【配置未列出对白】")
        if "no_readable_events" in reasons:
            lines.append("【演出或交互，未提取到对白】")
        if reasons - {"missing", "ambiguous", "no_readable_events", "unknown_speaker", "missing_text", "empty_text", "empty_talk_array", "board_unverified", "enrollment_ui_unverified"}:
            lines.append("【本段存在待核的条件、跳转或选项】")
        lines.append("")
    for event in doc["events"]:
        if event["kind"] == "task_tip":
            lines.append("【任务提示】" + clean(event["text"]))
    if not doc["events"]:
        lines.append("【未定位可读路线，详见同名 JSON】")
    if doc["unordered_attachments"]:
        lines.append("【另有未定位或条件分支片段，保留在同名 JSON】")
    return "\n".join(lines).rstrip() + "\n"
