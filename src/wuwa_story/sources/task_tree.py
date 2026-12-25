"""Task topology and direct flow calls in 4.0. Preserve mutually exclusive paths."""
from .binary import U8
from .controls import action_record, conditions, reference

TYPES = {1: "QuestSucceed", 2: "QuestFailed", 3: "Decorator3", 4: "Decorator4",
         5: "ConditionalDecorator", 6: "Sequence", 8: "ParallelSelect", 9: "Condition",
         10: "ConditionSelector", 11: "ChildQuest", 12: "Actions"}


def prerequisites(quest):
    group = quest.child(25)
    tests = []
    if group:
        for item in group.tables(2):
            code = item.number(0, U8)
            if code == 1:
                tests.append({"Type": "PreQuest", "PreQuest": item.number(1)})
            elif code == 2:
                ref = item.child(1)
                tests.append({"Type": "PreChildQuest", "PreChildQuest": {
                    "QuestId": ref.number(0), "ChildQuestId": ref.number(1)}})
            else:
                tests.append({"Type": "Runtime", "tag": code, "offset": item.pos})
    return {"Type": group.number(0, U8) if group else 0, "Conditions": tests}


def interaction(record):
    option = record.child(0)
    if not option or not option.child(2):
        return []
    config = option.child(2)
    kind = option.number(1, U8)
    if kind == 2 and config.number(0, U8) == 0 and config.child(1):
        flows = [reference(config.child(1))]
    elif kind == 1 and config.number(0, U8) == 1:
        flows = [a["Flow"] for a in map(action_record, config.tables(1)) if a.get("Flow")]
    else:
        return []
    return [{"Flow": flow, "entity": record.number(1), "offset": record.pos,
             "prompt": option.text(5)} for flow in flows if flow["FlowListName"]]


def task_nodes(quest):
    nodes = []
    seen = set()

    def visit(t, parent, path, gate=None):
        if not t or t.pos in seen or len(path) > 128:
            raise ValueError(f"{quest.buf.name}: invalid node at {path}")
        seen.add(t.pos)
        tag = t.number(0, U8)
        node = {"Id": t.number(1), "Type": TYPES.get(tag, "Unknown"), "tag": tag,
                "ParentNodeId": parent, "offset": t.pos, "path": path, "label": t.text(2)}
        if gate is not None:
            node["branch_condition"] = gate
        nodes.append(node)
        children = []
        if tag in (6, 8):
            children = [(child, None) for child in t.tables(40)]
        elif tag == 10:
            children = [(branch.child(2), conditions(branch.child(0))) for branch in t.tables(40)]
        elif tag in (3, 4, 5):
            children = [(t.child(7), conditions(t.child(9)) if tag == 5 else None)]
        elif tag == 9:
            node["guard"] = conditions(t.child(6))
        elif tag == 11:
            node["TidTip"] = t.text(10)
            code = t.number(18, U8)
            condition = t.child(19)
            data = {"tag": code, "Type": "runtime"}
            if condition:
                data["offset"] = condition.pos
                if code == 46 and condition.number(0, U8) == 6 and condition.child(2):
                    data.update(Type="PlayFlow", Flow=reference(condition.child(2)))
                elif code == 18 and condition.number(0, U8) == 0:
                    data.update(Type="Interact", interactions=[call for record in condition.tables(2)
                                                              for call in interaction(record)])
                elif code == 50:
                    data.update(Type="ReadPhoneMessage", message_id=condition.number(2))
                elif code in (5, 47) and condition.child(2):
                    data["guard"] = conditions(condition.child(2))
            node["Condition"] = data
            node["EnterActions"] = [action_record(a) for a in t.tables(15)]
            node["FinishActions"] = [action_record(a) for a in t.tables(16)]
        elif tag == 12:
            node["Actions"] = [action_record(a) for a in t.tables(6)]
        node["children"] = [visit(child, node["Id"], path + [i], g)
                            for i, (child, g) in enumerate(children)]
        return node["Id"]

    tree = quest.child(42)
    if tree and tree.child(1):
        visit(tree.child(1).child(7), None, [])
    if nodes and quest.text(0) == "Quest" and quest.child(31):
        nodes[0]["accept_interactions"] = interaction(quest.child(31))
    return nodes


def calls(nodes):
    """Local configured order. Parallel and gated siblings are not a runtime sequence."""
    for node in nodes:
        for item in node.get("accept_interactions", []):
            yield dict(item, node=node["Id"], phase="Accept", path=node["path"])
        for phase in ("EnterActions", "Condition", "Actions", "FinishActions"):
            if phase == "Condition":
                for item in node.get("Condition", {}).get("interactions", []):
                    yield dict(item, node=node["Id"], phase=phase, path=node["path"])
            records = [node[phase]] if phase == "Condition" and phase in node else node.get(phase, [])
            for record in records:
                if record.get("Flow"):
                    yield {"Flow": record["Flow"], "node": node["Id"], "phase": phase,
                           "offset": record["offset"], "path": node["path"]}
