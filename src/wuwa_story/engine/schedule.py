"""Map task calls to handbook windows and preserve unplaced branches."""
from collections import Counter, defaultdict
import re

from ..sources.task_tree import calls
from ..sources.controls import flow_key
from .route import annotate_tree, evaluate


def _task_window(entries, task_ids, qid, tip_owners, flow_owners=None):
    starts = {}
    seen = []
    for index, entry in enumerate(entries):
        owners = tip_owners.get(entry.get('hint'), set())
        if len(owners) > 1:
            return None
        if not owners:
            continue
        owner = next(iter(owners))
        if not seen or seen[-1] != owner:
            seen.append(owner)
            starts[owner] = index
    if seen != task_ids:
        return None
    if flow_owners:
        flow_keys = [flow_key(entry["Flow"]) if "Flow" in entry else None for entry in entries]
        counts = Counter(flow_keys)
        for owner, first_tip in starts.items():
            start = first_tip
            while start:
                previous = entries[start - 1]
                key = flow_keys[start - 1]
                if (previous.get('hint') or previous.get('IsHideUi') or key is None
                        or counts[key] != 1 or flow_owners.get(key) != {owner}):
                    break
                start -= 1
            starts[owner] = start
    task_index = task_ids.index(qid)
    end = starts[task_ids[task_index + 1]] if task_index + 1 < len(task_ids) else len(entries)
    return starts[qid], end


def chapter_windows(source):
    """Use contiguous quest-tip runs in a shared book, never infer order from quest IDs."""
    windows, orders = {}, {}
    for book_id, entries in source.books.items():
        if book_id not in source.quests or source.quests[book_id]["ChapterId"]:
            continue
        order, tips = [], defaultdict(set)
        for entry in entries:
            match = re.match(r"Quest_(\d+)_", entry["hint"])
            if match:
                owner = int(match[1])
                if not order or order[-1] != owner:
                    order.append(owner)
                tips[entry["hint"]].add(owner)
        if len(order) > 1 and len(order) == len(set(order)):
            if not set(order) <= source.quests.keys():
                continue
            owners = defaultdict(set)
            for owner in order:
                for call in calls(source.task(owner)[1]):
                    owners[flow_key(call["Flow"])].add(owner)
            orders[str(book_id)] = order
            for owner in order:
                region = _task_window(entries, order, owner, tips, owners)
                if region and owner not in source.books:
                    windows[owner] = entries[region[0]:region[1]]
    return windows, orders


def insert_ordered_calls(schedule, extras, nodes):
    """Insert unique, non-branching calls between consistent Sequence anchors."""
    by_path = {tuple(n["path"]): n for n in nodes}
    def rank(ref):
        path = tuple(ref["path"])
        if ref.get("level_id") or ref.get("excluded") or not path or "entity" in ref:
            return None
        if any(by_path[path[:i]]["Type"] != "Sequence" for i in range(len(path))):
            return None
        phase = ("EnterActions", "Condition", "Actions", "FinishActions").index(ref["phase"])
        return path, phase

    pending = []
    for entry in extras:
        refs = entry["callers"]
        position = rank(refs[0]) if len(refs) == 1 else None
        if position is None:
            pending.append(entry)
            continue
        low, high = -1, len(schedule)
        same = False
        for i, other in enumerate(schedule):
            linked = other.get("callers", [])
            anchor = rank(linked[0]) if len(linked) == 1 else None
            if anchor is None:
                continue
            if anchor == position:
                same = True
            elif anchor < position:
                low = max(low, i)
            else:
                high = min(high, i)
        # Unanchored recap calls between bounds can have their own trigger order.
        ambiguous = any("Flow" in s for s in schedule[low + 1:high])
        if same or low >= high or ambiguous or (low < 0 and high == len(schedule)):
            pending.append(entry)
            continue
        entry["placement"] = "sequence_projection"
        schedule.insert(high, entry)
    return pending


def phone_calls(nodes, messages):
    for node in nodes:
        message_id = node.get("Condition", {}).get("message_id")
        if message_id not in messages:
            continue
        sends = [a for a in node.get("EnterActions", []) if a.get("message_id") == message_id]
        if len(sends) != 1:
            continue
        target = messages[message_id]
        if len(target) == 3 and target[1].isdigit() and target[2].isdigit():
            yield {"Flow": {"FlowListName": target[0], "FlowId": int(target[1]), "StateId": int(target[2])},
                   "node": node["Id"], "path": node["path"], "offset": sends[0]["offset"],
                   "phase": "Condition", "phone_id": message_id}


def schedules(source, qid, nodes, windows, context, messages):
    book = source.books.get(qid) or windows.get(qid, [])
    basis = "handbook" if qid in source.books else "chapter_window" if book else "task_tree"
    by_id = annotate_tree(nodes, context)
    records = list(calls(nodes)) + list(phone_calls(nodes, messages))
    records.sort(key=lambda r: r["path"])
    for r in records:
        node = by_id[r["node"]]
        r.update(branch_path=node["branch_path"], excluded=node["excluded"])
    levels = {}
    for entry in book:
        match = re.match(r"LevelPlay_(\d+)_", entry["hint"])
        if not match:
            continue
        lid = int(match[1])
        if lid in levels:
            continue
        levels[lid] = None
        if lid in source.level_paths:
            levels[lid] = source.level(lid)
            for r in calls(levels[lid]):
                records.append(dict(r, level_id=lid))
    owners = defaultdict(list)
    for r in records:
        owners[flow_key(r["Flow"])].append(r)
    tips = defaultdict(list)
    for node in nodes:
        if node.get("TidTip"):
            tips[node["TidTip"]].append(node["Id"])
    tip_ids = []
    schedule, extra = [], []
    for entry in book:
        if "Flow" not in entry:
            tip_ids = tips.get(entry["hint"], [])
            schedule.append(entry)
            continue
        refs = owners.get(flow_key(entry["Flow"]), [])
        anchored = [r for r in refs if "level_id" not in r and r["node"] in tip_ids]
        if len(anchored) == 1:
            refs = anchored
        schedule.append(dict(entry, callers=refs, excluded=bool(refs) and all(r.get("excluded") for r in refs)))
    covered = {flow_key(e["Flow"]) for e in book if "Flow" in e}
    for key, refs in owners.items():
        if key in covered:
            continue
        item = {"Flow": refs[0]["Flow"], "callers": refs, "file": source.quests[qid]["file"],
                "excluded": all(c.get("excluded") for c in refs)}
        (extra if book else schedule).append(item)
    if book:
        unplaced = []
        for item in extra:
            refs = item["callers"]
            if len(refs) != 1 or "level_id" in refs[0] or item["excluded"]:
                unplaced.append(item)
                continue
            ref = refs[0]
            tip = by_id[ref["node"]].get("TidTip")
            matches = [i for i, e in enumerate(schedule) if tip and e.get("hint") == tip]
            if (len(matches) == 1 and len(tips[tip]) == 1 and
                    ("phone_id" in ref or (ref["phase"] == "FinishActions" and
                     not ref["branch_path"] and matches[0] == len(schedule) - 1))):
                item["placement"] = "completed_message" if "phone_id" in ref else "final_tip"
                schedule.insert(matches[0] + 1, item)
            else:
                unplaced.append(item)
        extra = insert_ordered_calls(schedule, unplaced, nodes)
    # Historical link: require both the original scene nodes and the two named text anchors.
    if qid == 140800000 and not schedule and {331, 2, 330} <= by_id.keys():
        STORYTELLER, YUEHUI = "剧情_新主线_第五章1_10_3", "剧情_新主线_第五章1_10_1"
        for key, anchor in [(STORYTELLER, "Huanglong_main_1_7_178_1"), (YUEHUI, "Huanglong_main_1_7_179_2")]:
            name, fid, sid = key.rsplit("_", 2)
            ref = {"FlowListName": name, "FlowId": int(fid), "StateId": int(sid)}
            state = source.lookup(ref)
            if any(t["TidTalk"] == anchor for a in state.get("actions", []) for t in a.get("items", [])):
                schedule.append({"Flow": ref, "anchor": anchor})
        basis = "scene_draft"
    return basis, schedule, extra, levels


def follow_selector(part, nodes, schedule):
    # Scope a known Self write to the immediately following sibling selector.
    callers = part["entry"].get("callers", [])
    if len(callers) != 1 or "level_id" in callers[0] or part["gaps"] or not part.get("writes"):
        return
    by_id = {n["Id"]: n for n in nodes}
    writer = by_id[callers[0]["node"]]
    parent = by_id.get(writer["ParentNodeId"])
    if not parent or parent["Type"] != "Sequence":
        return
    after = parent["children"][parent["children"].index(writer["Id"]) + 1:]
    if not after or by_id[after[0]]["Type"] != "ConditionSelector":
        return
    if any(a["name"] in ("SetVar", "PlayFlow") for a in writer.get("FinishActions", [])):
        return
    selector = by_id[after[0]]
    branches = [by_id[n] for n in selector["children"]]
    ctx = {"variables": {k: v for k, v in part["writes"].items() if k.startswith("1:")}}
    scores = [evaluate(n.get("branch_condition"), ctx) for n in branches]
    if None in scores or scores.count(True) != 1:
        return
    selected = branches[scores.index(True)]["Id"]
    selector["projection"] = {"writer": writer["Id"], "selected": selected, "variables": ctx["variables"]}
    for entry in schedule:
        refs = entry.get("callers", [])
        if refs and all(any(b["selector"] == selector["Id"] and b["child"] != selected
                            for b in ref.get("branch_path", [])) for ref in refs):
            entry["excluded"] = True
