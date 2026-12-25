"""Bounded 4.0 reading projection. No gameplay state is inferred from node order."""


def _value(expr, context):
    if "value" in expr:
        return expr["value"]
    if "name" in expr:
        return context.get("variables", {}).get(f"{expr['scope']}:{expr['name']}")
    return None


def evaluate(group, context):
    """Three-valued logic. Absent inventory or a runtime dependency is unknown."""
    if not group or not group.get("tests"):
        return None
    values = []
    for test in group["tests"]:
        value = None
        if test["type"] == "CompareVar" and test["comparison"] == 0:
            left, right = _value(test["left"], context), _value(test["right"], context)
            if left is not None and type(left) is type(right):
                value = left == right
        elif test["type"] == "CheckItems" and test["comparison"] == 2:
            counts = context.get("items", {})
            items = test["items"]
            if items and all(str(i["id"]) in counts for i in items):
                value = all(counts[str(i["id"])] >= i["count"] for i in items)
        values.append(value)
    if group["mode"] == 0:
        return False if False in values else None if None in values else True
    if group["mode"] == 1:
        return True if True in values else None if None in values else False
    return None


def annotate_tree(nodes, context):
    """Track branch evidence without treating concurrent children as a sequence."""
    by_id = {node["Id"]: node for node in nodes}
    if len(by_id) != len(nodes):
        raise ValueError("duplicate task node ID")
    for node in nodes:
        parent = by_id.get(node["ParentNodeId"])
        guards = []
        if parent:
            guards = list(parent["branch_path"])
            if parent["Type"] in ("ConditionSelector", "ParallelSelect"):
                guards.append({"selector": parent["Id"], "kind": parent["Type"],
                               "child": node["Id"], "index": node["path"][-1]})
        node["branch_path"] = guards
        if "branch_condition" in node:
            node["eligible"] = evaluate(node["branch_condition"], context)
        if "guard" in node:
            node["guard_result"] = evaluate(node["guard"], context)
        condition = node.get("Condition", {})
        if "guard" in condition:
            condition["guard_result"] = evaluate(condition["guard"], context)
        node["excluded"] = bool(parent and parent["excluded"]) or node.get("eligible") is False
    return by_id


def controls(actions, context, gaps):
    jump = None
    end = None
    for action in actions:
        name = action["name"]
        if name == "JumpTalk":
            target = action.get("target")
            if target is None or (jump is not None and target != jump):
                gaps.append({"kind": "ambiguous_jump", "action": action})
                return None, "blocked"
            jump = target
        elif name in {"FinishTalk", "FinishState", "FinishFlow"}:
            if end is None or end == "FinishTalk":
                end = name
        elif name == "SetVar" and "left" in action:
            left = action["left"]
            if "name" in left:
                key = f"{left['scope']}:{left['name']}"
                context["variables"][key] = _value(action["right"], context)
    if jump is not None and end:
        gaps.append({"kind": "jump_and_end", "target": jump, "end": end})
        return None, "blocked"
    return jump, end


def project(items, key, group, choices, context, texts, speakers, preview=None, panel=None, attribution=None):
    """Walk one ShowTalk. A menu can be revisited only while an untried choice remains."""
    positions = {item["Id"]: i for i, item in enumerate(items)}
    events, decisions, visited, gaps = [], [], [], []
    result = {"events": events, "choices": decisions, "visited": visited, "gaps": gaps}
    if len(positions) != len(items):
        gaps.append({"kind": "duplicate_talk_id"})
        return result
    for item in items:
        for record in [item, *item["options"]]:
            for action in record["actions"]:
                if action["name"] == "JumpTalk" and action.get("target") not in positions:
                    gaps.append({"kind": "missing_target", "action": action})
    seen, tried = set(), {}
    index = 0
    while index < len(items):
        item = items[index]
        tid = item["Id"]
        signature = (tid, len(decisions))
        if signature in seen:
            gaps.append({"kind": "cycle", "talk_id": tid})
            break
        seen.add(signature)
        visited.append(tid)
        anchor = {"state_key": key, "talk_group": group, "talk_id": tid, "offset": item["offset"]}
        text_id = item["TidTalk"]
        alternate = item.get("field9")
        if not text_id and item["type"] == 0 and item.get("WhoId") and texts.get(alternate):
            text_id = alternate
            anchor["text_source"] = "field9"
        if item["type"] == 6 and item.get("message_type") == item.get("message_tag") == 3 and texts.get(text_id):
            events.append(dict(anchor, kind="system_tip", text_id=text_id, text=texts[text_id]))
        elif text_id and item["type"] not in (1, 4, 5):
            who = item["WhoId"]
            display = speakers.identify(who if who else None)
            raw = texts.get(text_id)
            if not raw and item.get("message_type") in (1, 2):
                label = "飞讯图片" if item["message_type"] == 2 else "飞讯附件"
                events.append(dict(anchor, kind="marker", text=label, media_id=item["message_value"]))
            elif raw is None:
                gaps.append({"kind": "missing_text", "text_id": text_id})
            elif raw == "":
                gaps.append({"kind": "empty_text", "text_id": text_id})
                events.append(dict(anchor, kind="marker", text="配置正文为空", text_id=text_id))
            if who and not display["name_source"].get("name") and not display["name_source"].get("configured_empty_name"):
                if attribution and raw and len(items) == 1:
                    anchor["speaker_attribution"] = attribution
                    display["display_name"] = attribution["name"]
                else:
                    gaps.append({"kind": "unknown_speaker", "id": who})
            if raw or (raw is None and item.get("message_type") not in (1, 2)):
                events.append(dict(anchor, kind="dialogue", text_id=text_id, raw_text=raw,
                                   speaker_id=who, display_name=display["display_name"]))
        elif item["type"] in (4, 5):
            events.append(dict(anchor, kind="marker", text="交互或演出节点"))
        if panel:
            for action in item["actions"]:
                if action["name"] == "OpenSystemBoard":
                    events.extend(panel(action, gaps))
        jump, end = controls(item["actions"], context, gaps)
        options = item["options"]
        if options and (jump is not None or end):
            gaps.append({"kind": "ambiguous_menu_control", "talk_id": tid})
            break
        if options:
            choice_key = f"{key}:{tid}" + (f":group{group}" if group > 1 else "")
            previous = tried.setdefault(tid, set())
            candidates = []
            for i, option in enumerate(options):
                available = evaluate(option["guard"], context) if "guard" in option else True
                token = option["TidTalkOption"]
                candidates.append({"index": i, "text_id": token, "text": texts.get(token),
                                   "available": available})
            eligible = [o["index"] for o in candidates if o["available"] is True and o["index"] not in previous]
            if not previous and preview and choice_key == preview[0]:
                selected = preview[1]
                if candidates[selected]["available"] is False:
                    raise ValueError("cannot preview a contradicted option")
            elif not previous and choice_key in choices:
                selected = choices[choice_key]
                if type(selected) is not int or selected not in eligible:
                    raise ValueError(f"{choice_key}: 选项越界或条件未满足")
            elif eligible:
                selected = eligible[0]
            else:
                gaps.append({"kind": "unresolved_menu", "key": choice_key, "options": candidates,
                             "untried": [o["index"] for o in candidates if o["available"] is None and o["index"] not in previous]})
                break
            previous.add(selected)
            decision = {"choice_key": choice_key, "selected_index": selected, "options": candidates}
            decisions.append(decision)
            events.append(dict(anchor, kind="choice", **decision))
            if not candidates[selected]["text"] and options[selected].get("field3"):
                gaps.append({"kind": "missing_option", "key": choice_key})
            if panel:
                for action in options[selected]["actions"]:
                    if action["name"] == "OpenSystemBoard":
                        events.extend(panel(action, gaps))
            jump, end = controls(options[selected]["actions"], context, gaps)
        if end:
            result["end"] = end
            break
        if jump is not None:
            if jump not in positions:
                break
            index = positions[jump]
        else:
            index += 1
    return result
