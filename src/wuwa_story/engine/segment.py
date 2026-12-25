"""Project a flow state and its nested messages, movies and interaction panels."""
from ..sources.captions import decode_captions
from ..sources.controls import flow_key
from ..sources.panels import (inspect_confirm_box, inspect_information, read_letter,
                             read_transition, student_card_fields)
from .quotes import quote_attribution
from .route import project, controls


def movie_events(act, db, gaps):
    captions = db.captions
    name = act.get("asset")
    if not captions.get(name):
        return [{"kind": "marker", "text": "视频 · 无可用字幕", "asset": name}]
    try:
        result = decode_captions(name, captions[name], db.texts)
    except ValueError as exc:
        gaps.append({"kind": "caption_layout", "asset": name, "error": str(exc)})
        return []
    act["captions"] = result
    if result["caption_missing_text_ids"]:
        gaps.append({"kind": "missing_caption_text", "asset": name, "keys": result["caption_missing_text_ids"]})
    if not (result["caption_order_consensus"] or result["single_track_order"]):
        gaps.append({"kind": "caption_order", "asset": name})
        return [{"kind": "marker", "text": "视频字幕顺序待核", "asset": name}]
    return [dict(kind="subtitle", text=x["text"], text_id=x["text_id"], asset=name,
                 caption_id=x["caption_id"]) for x in result["captions"]]


def panel_events(action, gaps, source, db, outline=None):
    kind, board_id = action["system_type"], action["board_id"]
    try:
        if kind == 82 and db.has("db_TransitionPopup.db"):
            board = read_transition(board_id, db)
            action["board"] = board
            if board["layout"] == 2:
                return [{"kind": "system_tip", "id": board_id, "text_id": board["text_ids"][0],
                         "text": board["title"]}]
            return [{"kind": "transition_popup", "id": board_id, "text_ids": board["text_ids"],
                     "title": board["title"], "body": board["body"]}]
        if kind == 84 and board_id == 0 and action["id"] == 5000137 and outline:
            key = outline["text_id"]
            summary = (db.texts.get(key) or "").split("。", 1)[0]
            if key == "Main_LahaiRoi_3_1_18_31" and "学生证" in summary and "沃斯" in summary:
                fields = student_card_fields(db)
                action["board"] = {"outline": outline, "candidate_prefab": "UiView_AdmissionStudentCard",
                                   "source_table": "db_ui_prefabTextItem.db/prefabtextitem",
                                   "static_fields": fields, "view_binding_verified": False,
                                   "runtime_return_verified": False}
                gaps.append({"kind": "enrollment_ui_unverified", "id": board_id,
                             "system_type": kind, "outline_text_id": key})
                return [{"kind": "enrollment_summary", "text_id": key, "text": summary + "。",
                         "source": "talk_outline", "excerpt": True}]
        if kind == 5 and db.has("db_infodisplay.db"):
            board = inspect_information(board_id, db)
            action["board"] = board
            if board["missing_text_ids"]:
                gaps.append({"kind": "board_text", "keys": board["missing_text_ids"]})
            return [{"kind": "information_board", "id": board_id,
                     "title": board["texts"][0]["text"], "body": board["texts"][1]["text"]}]
        if kind == 27 and db.has("db_confirmbox.db"):
            board = inspect_confirm_box(board_id, db)
            action["board"] = board
            return [{"kind": "confirm_box", "id": board_id,
                     "text": " · ".join(t["raw_text"] for t in board["texts"])}]
        if kind == 116 and action.get("letter_id") and db.has("db_WriteLetter.db"):
            ref, title, digest = read_letter(action["letter_id"], db)
            state = source.lookup(ref)
            groups = [a for a in state.get("actions", []) if a["name"] == "ShowTalk"]
            if len(groups) != 1 or any(t["options"] or t["actions"] for t in groups[0]["items"]):
                raise ValueError("letter is not a single static dialogue")
            path = project(groups[0]["items"], flow_key(ref), 1, {}, {"variables": {}}, db.texts, db.speakers)
            if path["gaps"] or not path["events"]:
                raise ValueError("letter text incomplete")
            action["letter"] = {"Flow": ref, "state": state, "sha256": digest}
            return [{"kind": "letter", "title": title,
                     "body": "\n".join(e["raw_text"] for e in path["events"] if e["kind"] == "dialogue")}]
    except ValueError as exc:
        gaps.append({"kind": "board_lookup", "id": board_id, "system_type": kind, "error": str(exc)})
        return [{"kind": "marker", "text": "面板内容待核"}]
    gaps.append({"kind": "board_unverified", "id": board_id, "system_type": kind})
    return [{"kind": "marker", "text": "交互面板"}]


def segment(source, db, entry, choices, context):
    texts, speakers = db.texts, db.speakers
    ref = entry["Flow"]
    key = flow_key(ref)
    state = source.lookup(ref)
    result = {"entry": entry, "state_key": key, "state": state, "events": [], "gaps": [], "groups": []}
    gaps, events = result["gaps"], result["events"]
    if state["status"] != "matched":
        gaps.append({"kind": state["status"], "state_key": key, "file": state.get("file"),
                     "index_status": state.get("index_status"), "index_offset": state.get("index_offset")})
        return result
    local = {"variables": dict(context.get("variables", {})), "items": context.get("items", {})}

    def panel(action, issues):
        return panel_events(action, issues, source, db, act.get("outline"))

    for act in state["actions"]:
        if act["name"] in ("FinishFlow", "FinishState"):
            break
        if act["name"] == "SetVar":
            controls([act], local, gaps)
        if act["name"] == "OpenSystemBoard":
            events.extend(panel(act, gaps))
        elif act["name"] == "MovieReference":
            events.append({"kind": "marker", "text": "视频引用 · " + act["asset"]})
        elif act["name"] == "PlayMovie":
            events.extend(movie_events(act, db, gaps))
        elif act["name"] == "PlaySequence":
            events.append({"kind": "marker", "text": "过场演出", "asset": act.get("asset")})
        elif act["name"] == "ShowCenterText" and texts.get(act.get("text_id")):
            events.append({"kind": "center_text", "text": texts[act["text_id"]], "text_id": act["text_id"]})
        if act["kind"] != "talk_candidates":
            continue
        if not act["items"] and act.get("sequence"):
            events.append({"kind": "marker", "text": "过场演出", "asset": act["sequence"]})
        group = len(result["groups"]) + 1
        initial = {"variables": dict(local["variables"]), "items": local["items"]}
        attribution = quote_attribution(ref, state["label"], act["items"], source, db)
        path = project(act["items"], key, group, choices, local, texts, speakers,
                       panel=panel, attribution=attribution)
        for gap in path["gaps"]:
            for index in gap.get("untried", []):
                scenario = {"variables": dict(initial["variables"]), "items": initial["items"]}
                branch = project(act["items"], key, group, choices, scenario, texts, speakers,
                                 preview=(gap["key"], index), panel=panel)
                result.setdefault("conditional_alternatives", []).append({
                    "condition_unverified": True, "choice_key": gap["key"], "index": index,
                    "events": branch["events"][len(path["events"]):], "gaps": branch["gaps"]})
        result["groups"].append({"offset": act["offset"], "visited": path["visited"], "end": path.get("end")})
        for issue in path["gaps"]:
            if issue["kind"] == "unknown_speaker":
                issue["state_label"] = state["label"]
                issue["name_source"] = speakers.records.get(issue["id"], {}).get("source")
        for event in path["events"]:
            if event.get("display_name") == "未知说话人" and state["label"]:
                event["state_label"] = state["label"]
        events.extend(path["events"])
        gaps.extend(path["gaps"])
        if path.get("end") in ("FinishState", "FinishFlow", "blocked"):
            break
    result["writes"] = {k: v for k, v in local["variables"].items()
                        if v is not None and context.get("variables", {}).get(k) != v}
    if not events:
        talks = [a for a in state["actions"] if a["name"] == "ShowTalk"]
        reason = "empty_talk_array" if talks and all(a.get("items") == [] for a in talks) else "no_readable_events"
        gaps.append({"kind": reason, "state_key": key, "label": state["label"],
                     "talk_sizes": [len(a.get("items", ())) for a in talks]})
    return result
