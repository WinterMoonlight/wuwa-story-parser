"""Decode explicit control records. Unknown variants keep their source coordinates."""
from .binary import U8, U16


def flow_key(flow):
    return f'{flow["FlowListName"]}_{flow["FlowId"]}_{flow["StateId"]}'


def reference(t):
    return {"FlowListName": t.text(0), "FlowId": t.number(1), "StateId": t.number(2)}


def variable(t):
    kind, scope = t.number(0, U8), t.number(1, U8)
    if scope in (1, 3):
        return {"scope": scope, "name": t.text(2), "type": kind}
    if scope == 0 and t.child(3):
        payload = t.child(3)
        if kind == 0:
            return {"value": bool(payload.number(0, U8))}
        if kind == 1:
            return {"value": payload.number(0)}
        if kind == 2:
            return {"value": payload.text(0)}
    return {"offset": t.pos, "unsupported": True}


def predicate(t):
    tag = t.number(0, U8)
    data = {"offset": t.pos, "tag": tag}
    if tag == 0 and t.child(2) and t.child(5):
        data.update(type="CompareVar", left=variable(t.child(2)), right=variable(t.child(5)),
                    comparison=t.number(3, U8))
    elif tag == 12:
        data.update(type="CheckItems", comparison=t.number(1, U8),
                    items=[{"id": i.number(0), "count": i.number(1)} for i in t.tables(2)])
    else:
        data.update(type="runtime", fields={str(k): t.number(k, U8) for k in range(1, 7)
                                            if t.field(k, 1)})
    return data


def conditions(t):
    if not t:
        return None
    return {"offset": t.pos, "mode": t.number(0, U8),
            "tests": [predicate(test) for test in t.tables(2)]}


def action_record(a):
    tag = a.number(0, U16)
    result = {"tag": tag, "offset": a.pos, "id": a.number(3),
              "name": {31: "FinishFlow", 32: "FinishState", 33: "FinishTalk",
                       39: "JumpTalk", 56: "PlayFlow", 83: "SetVar",
                       57: "PlayMovie", 64: "PlaySequence", 85: "ShowCenterText", 87: "ShowTalk", 376: "PhoneSystemInteract"}.get(tag, "unknown")}
    wrapper = a.child(2)
    params = wrapper.child(4 if wrapper.number(0, U8) else 2) if wrapper else None
    if params:
        result["params_offset"] = params.pos
        if tag == 49:
            result.update(name="OpenSystemBoard", system_type=params.number(0, U8), board_id=params.number(1))
            if result["system_type"] == 116 and params.child(31):
                result["letter_id"] = params.child(31).number(0)
        elif tag == 118 and params.number(3, U8) == 9 and params.child(4):
            result.update(name="MovieReference", asset=params.child(4).text(1))
        elif tag == 376 and params.number(0, U8) == 4 and params.child(1):
            message = params.child(1).child(1)
            if message:
                result["message_id"] = message.number(0)
        elif tag in (57, 64):
            result["asset"] = params.text(0)
        elif tag == 85:
            result["text_id"] = params.text(1)
        elif tag == 39:
            result["target"] = params.number(0)
        elif tag == 56:
            result["Flow"] = reference(params)
        elif tag == 83 and params.child(1) and params.child(3):
            result.update(left=variable(params.child(1)), right=variable(params.child(3)))
    return result


def option(t):
    result = {"offset": t.pos, "TidTalkOption": t.text(0), "field3": t.text(3),
              "actions": [action_record(a) for a in t.tables(7)]}
    if t.field(9, 1) or t.field(10):
        guard = t.child(10)
        result["guard_type"] = t.number(9, U8)
        result["guard"] = conditions(guard.child(1)) if guard and result["guard_type"] == 1 else None
    if t.field(14, 1):
        result["variant"] = t.number(14, U8)
    return result


def talk_item(t):
    media = t.child(39) if t.number(0, U8) == 6 else None
    return {"message_tag": media.number(0, U8) if media else None,
            "message_type": t.number(38, U8) if media else None,
            "message_value": media.number(1) if media else None, "offset": t.pos, "Id": t.number(1), "type": t.number(0, U8),
            "TidTalk": t.text(3), "WhoId": t.number(7), "field9": t.text(9),
            "actions": [action_record(a) for a in t.tables(12)],
            "options": [option(o) for o in t.tables(13)]}
