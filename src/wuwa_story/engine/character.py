"""Index configured ShowTalk occurrences, including routes outside the default recap."""
from collections import defaultdict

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


def occurrences(universe, mapping):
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
                    if key and mapping.get(key):
                        yield item["WhoId"], key, f"{flow}/{fid}/{state_id}/{item['Id']}"


def collect(universe, db, library, speakers, gender):
    refs = defaultdict(set)
    owners = defaultdict(set)
    for sid, key, location in occurrences(universe, library.mapping):
        owners[library.mapping[key]].add(sid)
        if sid in speakers:
            refs[sid, key].add(location)
    groups = {}
    for (sid, key), locations in refs.items():
        voice = library.mapping[key]
        variants = ("female", "male") if gender == "all" else (gender,)
        for view in variants:
            match, path = library.match(key, view)
            if not path and match["status"] == "缺少所选性别版本":
                match["variant"] = view
            variant = match.get("variant", "common")
            group = (sid, voice, variant)
            if group not in groups:
                groups[group] = dict(match, sid=sid, speaker=clean(speakers[sid]), path=path,
                                     keys=[], locations=set(), texts=[], flags=[])
            row = groups[group]
            row["keys"].append(key)
            row["locations"].update(locations)
            raw = db.texts.get(key) or ""
            if variant == "common" and gender == "all":
                texts = [clean(render_text(raw, g)) for g in variants]
            else:
                texts = [clean(render_text(raw, view))]
            row["texts"].extend(texts)
            if variant == "common":
                break
    if not groups:
        raise ValueError("没有找到该说话人的剧情语音配置")
    rows = []
    for (sid, voice, variant), row in groups.items():
        texts = list(dict.fromkeys(row.pop("texts")))
        flags = row["flags"]
        if len(texts) > 1:
            flags.append("多种字幕待核实")
        if "" in texts:
            flags.append("字幕缺失")
        if len(owners[voice]) > 1:
            flags.append("多说话人共用")
        row["text"] = " / ".join(t or "【字幕缺失】" for t in texts)
        row["locations"] = sorted(row["locations"])
        row["variant"] = variant
        row["version"] = {"common": "通用", "female": "女漂", "male": "男漂"}[variant]
        if row.get("prefix") == "gl":
            row["version"] += " · GL"
        rows.append(row)
    return sorted(rows, key=lambda r: (r["sid"], r["locations"][0].rsplit("/", 1)[0],
                                       int(r["locations"][0].rsplit("/", 1)[1]), r["variant"]))
