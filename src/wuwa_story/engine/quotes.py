"""Attribute the short quotations in 光路D级 to their original dialogue.

50161 is shared by unrelated content. These references locate earlier lines,
not a mapping from the unnamed speaker to a character.
"""
from dataclasses import dataclass

from ..sources.controls import flow_key
from ..sources.speakers import anonymous


@dataclass(frozen=True)
class Quote:
    flow: str
    flow_id: int
    state_id: int
    lines: tuple[str, ...]
    introduction: str = ""


_AVINOLUM = "剧情_2_2_阿维纽林主线"
_SEPTIMONT = "剧情_2_6_狄斯台地主线_上半_2"
_ORIGINS = {
    "Main_Rinascita_2_12_621_3": Quote("剧情_2_0_黎那汐塔主线_序幕", 14, 1,
                                       ("Main_Linaxita_2_0_8_1",), "Main_Linaxita_2_0_8_13"),
    "Main_Rinascita_2_12_6211_1": Quote("剧情_2_0_黎那汐塔主线_第三幕上_帕尔米罗", 4, 11,
                                        ("Main_Linaxita_2_3_40_13",)),
    "Main_Rinascita_2_12_6212_1": Quote("剧情_2_0_黎那汐塔主线_第二幕上", 36, 1,
                                        ("Main_Linaxita_2_2_49_26",)),
    "Main_Rinascita_2_12_6213_1": Quote("剧情_2_3_角色_赞妮线", 15, 1, ("Character_Zani_67_30",)),
    "Main_Rinascita_2_12_6214_1": Quote("剧情_2_0_角色_珂莱塔线", 1, 31, ("RGZYYYGJZ_49_19",)),
    "Main_Rinascita_2_12_6215_1": Quote(_AVINOLUM, 1, 10, ("Main_Linaxita_2_4_2_1",),
                                        "Main_Linaxita_2_4_2_6"),
    "Main_Rinascita_2_12_6216_1": Quote(_AVINOLUM, 11, 24, ("Main_Linaxita_2_4_128_27",)),
    "Main_Rinascita_2_12_6217_1": Quote("剧情_2_4_七丘主线_放水后日谈", 6, 1, ("MAIN_YGDX_38_30",)),
    "Main_Rinascita_2_12_6218_1": Quote(_SEPTIMONT, 18, 1, ("Main_Linaxita_2_9_500_67",)),
    "Main_Rinascita_2_12_6219_1": Quote(_SEPTIMONT, 33, 1, ("Main_Linaxita_2_9_565_17",)),
    "Main_Rinascita_2_12_6220_1": Quote(_AVINOLUM, 11, 22,
                                        ("Main_Linaxita_2_4_138_31", "Main_Linaxita_2_4_138_32")),
}


def quote_attribution(ref, label, items, source, db):
    if (ref["FlowListName"] != "剧情_2_7_狄斯台地主线_上半_巡游天国"
            or ref["FlowId"] != 35 or len(items) != 1):
        return None
    item = items[0]
    key = item["TidTalk"]
    origin = _ORIGINS.get(key)
    if not origin or item["WhoId"] != 50161 or not label:
        return None
    original = {"FlowListName": origin.flow, "FlowId": origin.flow_id, "StateId": origin.state_id}
    state = source.lookup(original)
    if state["status"] != "matched":
        return None
    # Require a unique contiguous run in a single ShowTalk group.
    n = len(origin.lines)
    matches = []
    for action in state["actions"]:
        lines = action.get("items", [])
        for start, line in enumerate(lines):
            if line["TidTalk"] == origin.lines[0]:
                run = lines[start:start + n]
                if tuple(i["TidTalk"] for i in run) == origin.lines:
                    matches.append((run, lines[start + n:]))
    if len(matches) != 1:
        return None
    run, later = matches[0]
    texts = [db.texts.get(i["TidTalk"]) for i in run]
    quote = db.texts.get(key)
    if not quote or not all(texts) or len({i["WhoId"] for i in run}) != 1:
        return None
    # Only the observed comma, sentence prefix and trailing clause may differ.
    full = "，".join(texts)
    if quote == full:
        match = "joined" if n > 1 else "exact"
    elif n == 1 and quote.replace("，", "") == full.replace("，", ""):
        match = "comma"
    elif n == 1 and len(quote) >= 12 and (full.startswith(quote) or full.endswith(quote)):
        match = "excerpt"
    else:
        return None

    speaker = run[0]["WhoId"]
    name = db.speakers.records.get(speaker, {}).get("name")
    if origin.introduction:
        introductions = [i for i in later if i["TidTalk"] == origin.introduction]
        if not anonymous(name) or len(introductions) != 1:
            return None
        speaker = introductions[0]["WhoId"]
        name = db.speakers.records.get(speaker, {}).get("name")
        intro = db.texts.get(origin.introduction) or ""
        if not any(prefix + label in intro for prefix in ("我叫", "我的名字叫")):
            return None
    if not name or anonymous(name):
        return None
    # Retain the spelling in the editor label separately. The joined line
    # is credited to the speaker of both original lines, not to that label.
    if name != label and not (n == 2 and label == "卡提西亚" and name == "芙露德莉斯"):
        return None
    return {"kind": "quoted_dialogue", "name": name, "origin_speaker_id": speaker,
            "origin_line_speaker_id": run[0]["WhoId"], "origin_state_key": flow_key(original),
            "origin_file": state["file"], "origin_offsets": [i["offset"] for i in run],
            "origin_text_ids": list(origin.lines), "match": match, "state_label": label,
            "introduction_text_id": origin.introduction or None, "runtime_name_verified": False}
