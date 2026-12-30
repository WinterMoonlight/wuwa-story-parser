"""Index configured ShowTalk occurrences, including routes outside the default recap."""
from ..output.render import event_line

from ..sources.universe import decode_actions
from ..text import clean, render_text


def select_speakers(records, character, speaker_id):
    if speaker_id is not None:
        if speaker_id not in records:
            raise ValueError(f"未知说话人 ID {speaker_id}")
        return {speaker_id: records[speaker_id]["name"] or str(speaker_id)}
    name = (character or "").strip()
    if not name:
        raise ValueError("请输入角色名")
    names = {name}
    if name == "漂泊者":
        names.add("{PlayerName}")
    accepted = {variant for n in names for variant in (n, n+"（通讯中）", "{message}"+n)}
    matched = {sid: info["name"] for sid, info in records.items() if info["name"] in accepted}
    if not matched:
        raise ValueError(f"未找到角色「{name}」，请核对名称或使用 --speaker-id")
    return matched


def occurrences(universe):
    for (flow, fid, state_id), states in universe.states.items():
        for state in states:
            for action in decode_actions(state):
                for item in action.get("items", []):
                    if item["type"] in (1, 4, 5):
                        continue
                    if item.get("message_type") == item.get("message_tag") == 3:
                        continue
                    key = item["TidTalk"]
                    if not key and item["type"] == 0 and item["WhoId"]:
                        key = item["field9"]
                    if key:
                        yield item["WhoId"], key, f"{flow}/{fid}/{state_id}/{item['Id']}"


def groups(doc, selected):
    parts = doc["source"]["segments"]
    if selected is not None and not 1 <= selected <= len(parts):
        raise ValueError(f"段号超出范围，共 {len(parts)} 段")
    for number, part in enumerate(parts, 1):
        if selected is not None and selected != number:
            continue
        start, end = part["event_start"], part["event_end"]
        if not 0 <= start <= end <= len(doc["events"]):
            raise ValueError(f"第 {number} 段事件范围无效")
        yield number, "", part, doc["events"][start:end]
        for alt in part.get("conditional_alternatives", []):
            yield number, f"条件分支 {alt['index'] + 1} · 可用性待核", alt, alt["events"]


def describe(event, gender):
    def show(text):
        return clean(render_text(text or "", gender))
    if event["kind"] == "dialogue":
        return show(event["display_name"]), show(event.get("resolved_text") or event["raw_text"]) or "【正文缺失】"
    if event["kind"] == "choice":
        return "已选", show(event["options"][event["selected_index"]]["text"]) or "【交互选项】"
    fields = {"text", "title", "body"}
    return "", event_line({k: render_text(v, gender) if k in fields and isinstance(v, str) else v
                           for k, v in event.items()})
