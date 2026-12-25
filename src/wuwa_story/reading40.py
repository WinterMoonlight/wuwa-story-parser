"""Reading exports backed by 4.0 tables, with separate unplaced and alternate material."""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
import re

from .batch import chapter_info, safe_name
from .chapter_reading_index import write_chapter_reading_index
from .database import rows, string, texts, resolve, TEXT_FILES, P
from .reading_markup import reading_markup
from .reading_templates import format_templates
from .route40 import annotate_tree, project, controls, evaluate
from .captions import decode_captions
from .phone import string_vector
from .information_boards import inspect_information
from .confirm_boxes import inspect_confirm_box
from .sources.legacy import flow_key
from .sources.task_tree import calls
from .speakers import SpeakerResolver


def clean(text):
    return reading_markup(format_templates((text or "").removeprefix("{message}"))).strip()


def chapter_windows(source):
    """Use contiguous quest-tip runs in a shared book, never infer order from quest IDs."""
    from .chapter_recap import _task_window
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
            normalized = [dict(e, TidTip=e["hint"]) for e in entries]
            orders[str(book_id)] = order
            for owner in order:
                region = _task_window(normalized, order, owner, tips, owners)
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
        target = string_vector(messages[message_id], 2)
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
        from .reading_cases.jinzhou import STORYTELLER, YUEHUI
        for key, anchor in [(STORYTELLER, "Huanglong_main_1_7_178_1"), (YUEHUI, "Huanglong_main_1_7_179_2")]:
            name, fid, sid = key.rsplit("_", 2)
            ref = {"FlowListName": name, "FlowId": int(fid), "StateId": int(sid)}
            state = source.lookup(ref)
            if any(t["TidTalk"] == anchor for a in state.get("actions", []) for t in a.get("items", [])):
                schedule.append({"Flow": ref, "anchor": anchor})
        basis = "scene_draft"
    return basis, schedule, extra, levels


def movie_events(act, captions, gaps):
    name = act.get("asset")
    if not captions.get(name):
        return [{"kind": "marker", "text": "视频 · 无可用字幕", "asset": name}]
    try:
        result = decode_captions(name, captions[name])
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


def panel_events(action, gaps, source, speakers):
    kind, board_id = action["system_type"], action["board_id"]
    try:
        if kind == 5 and (P / "db_infodisplay.db").is_file():
            board = inspect_information(board_id, rows)
            action["board"] = board
            if board["missing_text_ids"]:
                gaps.append({"kind": "board_text", "keys": board["missing_text_ids"]})
            return [{"kind": "information_board", "id": board_id,
                     "title": board["texts"][0]["text"], "body": board["texts"][1]["text"]}]
        if kind == 27 and (P / "db_confirmbox.db").is_file():
            board = inspect_confirm_box({"Name": "OpenSystemBoard", "Params": {
                "SystemType": "ConfirmBox", "BoardId": board_id}}, rows)
            action["board"] = board
            return [{"kind": "confirm_box", "id": board_id,
                     "text": " · ".join(t["raw_text"] for t in board["texts"])}]
        if kind == 116 and action.get("letter_id") and (P / "db_WriteLetter.db").is_file():
            matches = [r for r in rows("db_WriteLetter.db", "writeletter") if r["Id"] == action["letter_id"]]
            if len(matches) != 1:
                raise ValueError("ambiguous letter ID")
            blob = matches[0]["BinData"]
            name, fid, sid = string_vector(blob, 2)
            ref = {"FlowListName": name, "FlowId": int(fid), "StateId": int(sid)}
            state = source.lookup(ref)
            groups = [a for a in state.get("actions", []) if a["name"] == "ShowTalk"]
            if len(groups) != 1 or any(t["options"] or t["actions"] for t in groups[0]["items"]):
                raise ValueError("letter is not a single static dialogue")
            path = project(groups[0]["items"], flow_key(ref), 1, {}, {"variables": {}}, texts, speakers)
            if path["gaps"] or not path["events"]:
                raise ValueError("letter text incomplete")
            action["letter"] = {"Flow": ref, "state": state, "sha256": sha256(blob).hexdigest()}
            return [{"kind": "letter", "title": string(blob, 3),
                     "body": "\n".join(e["raw_text"] for e in path["events"] if e["kind"] == "dialogue")}]
    except ValueError as exc:
        gaps.append({"kind": "board_lookup", "id": board_id, "system_type": kind, "error": str(exc)})
        return [{"kind": "marker", "text": "面板内容待核"}]
    gaps.append({"kind": "board_unverified", "id": board_id, "system_type": kind})
    return [{"kind": "marker", "text": "交互面板"}]


def segment(source, entry, speakers, choices, context, captions):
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
        return panel_events(action, issues, source, speakers)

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
            events.extend(movie_events(act, captions, gaps))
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
        path = project(act["items"], key, group, choices, local, texts, speakers, panel=panel)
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


def build(source, qid, windows, chapters, choices, context, speakers, captions, messages):
    definition, nodes = source.task(qid)
    chapter = chapter_info(definition.get("ChapterId") or None, chapters)
    basis, schedule, extras, levels = schedules(source, qid, nodes, windows, context, messages)
    segments, events, gaps, attachments = [], [], [], []
    for i, entry in enumerate(schedule):
        if "Flow" not in entry:
            continue
        if entry.get("excluded"):
            extras.append(entry)
            continue
        part = segment(source, entry, speakers, choices, context, captions)
        follow_selector(part, nodes, schedule[i + 1:])
        part["schedule_index"] = i
        part["event_start"] = len(events)
        events.extend(part.pop("events"))
        part["event_end"] = len(events)
        segments.append(part)
        gaps.extend(dict(g, state_key=part["state_key"]) for g in part["gaps"])
    for entry in extras:
        attachments.append(segment(source, entry, speakers, {}, context, captions))
    if not events:
        for key in dict.fromkeys([definition["description_key"]] + [n.get("TidTip") for n in nodes]):
            if texts.get(key):
                events.append({"kind": "task_tip", "text_id": key, "text": texts[key]})
        label = definition["internal_label"]
        gaps.append({"kind": "no_route", "internal_label": label, "replay_of": definition.get("replay_of"),
                     "flow_name_literal": "剧情_".encode() in source.quest_tables[qid].buf.data,
                     "has_handbook": qid in source.books})
    title = clean(texts.get(definition["TidName"])) or str(qid)
    unknown = Counter()
    for part in segments:
        for act in part["state"].get("actions", []):
            if act["name"] == "unknown":
                unknown[act["tag"]] += 1
            for item in act.get("items", []):
                for record in [item, *item["options"]]:
                    unknown.update(a["tag"] for a in record["actions"] if a["name"] == "unknown")
    return {"schema_version": "4.0-reading-1", "quest_id": qid, "title": title,
            "classification": {"chapter": chapter, "type_id": definition["Type"]},
            "source": {"quest_definition": definition, "task_nodes": nodes, "levels": levels,
                       "schedule": schedule, "segments": segments},
            "route": {"basis": basis, "context": context, "choices": [e for e in events if e["kind"] == "choice"]},
            "events": events, "unordered_attachments": attachments,
            "validation": {"status": "reading_draft", "runtime_verified": False, "uninterpreted_action_tags": dict(unknown), "gaps": gaps}}


def event_line(event):
    if event["kind"] in ("information_board", "letter"):
        return f"【{clean(event['title'])}】\n{clean(event['body'])}"
    if event["kind"] == "system_tip":
        return "【系统提示】" + clean(event["text"])
    if event["kind"] == "choice":
        opt = event["options"][event["selected_index"]]
        return "▷ " + (clean(opt["text"]) or "【交互选项】")
    if event["kind"] == "dialogue":
        name = clean(event["display_name"])
        if event.get("state_label"):
            name += f"（状态名：{clean(event['state_label'])}）"
        text = clean(event["raw_text"]) or "【正文缺失】"
        return f"{name}：{text}"
    if event["kind"] == "subtitle":
        return "〔字幕〕" + clean(event["text"])
    return f"【{clean(event['text'])}】"


def render(doc):
    lines = [doc["title"], ""]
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
        if reasons - {"missing", "ambiguous", "no_readable_events", "unknown_speaker", "missing_text", "empty_text", "empty_talk_array", "board_unverified"}:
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


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def continuous_text(root, report):
    """Follow exactly the TXT links in the checked chapter index, excluding appendices."""
    index = (root / "主线连读索引.md").read_text("utf-8")
    links = {t["files"][1]: t for t in report["tasks"] if t["type_id"] == 1}
    body = []
    seen = set()
    for line in index.splitlines():
        if line in ("## 追月节", "## 章节位置待核"):
            break
        if line.startswith("##"):
            body.append(line.lstrip("# "))
        if line.startswith("总回顾入口"):
            continue
        for path in re.findall(r"\]\(<([^>]+\.txt)>\)", line):
            task = links[path]
            if task["quest_id"] in seen:
                raise ValueError(f"重复连读任务 {path}")
            seen.add(task["quest_id"])
            if "顺序待核" in line:
                body.append("【同幕任务顺序待核】")
            body.append((root / path).read_text("utf-8").strip())
    report["continuous_tasks"] = len(seen)
    (root / "主线连读.txt").write_text("\n\n".join(body) + "\n", encoding="utf-8")


def export_reading(source, output, quest_id=None, choices=None, context=None):
    chapters = {}
    for row in rows("db_quest_chapter.db", "questchapter"):
        values = [clean(resolve(string(row["BinData"], i))) for i in range(1, 5)]
        chapters[row["Id"]] = dict(zip(("chapter", "section", "act", "chapter_title"), values), id=row["Id"])
    windows, orders = chapter_windows(source)
    captions = defaultdict(list)
    if (P / "db_cgVedio.db").is_file():
        for row in rows("db_cgVedio.db", "videocaption"):
            captions[row["CgName"]].append(row)
    messages = {}
    if (P / "db_PhoneMsg.db").is_file():
        messages = {r["Id"]: r["BinData"] for r in rows("db_PhoneMsg.db", "shortmessage")}
    speakers = SpeakerResolver()
    batch = quest_id is None
    ids = sorted(q for q, v in source.quests.items() if v["Type"] in (1, 15)) if batch else [quest_id]
    if not ids or any(q not in source.quests for q in ids):
        raise ValueError(f"找不到任务 {quest_id}")
    root = output / datetime.now().strftime("%Y%m%d_%H%M%S_%f") / "覆盖阅读版" if batch else output
    report = {"tasks": [], "chapter_task_orders": orders}
    blockers = []
    supplements = []
    used = set()
    for qid in ids:
        doc = build(source, qid, windows, chapters, choices or {}, context or {}, speakers, captions, messages)
        used.update(e["choice_key"] for e in doc["route"]["choices"])
        kind = doc["classification"]["type_id"]
        folder = root / f"Type{kind}" / doc["classification"]["chapter"]["folder"] if batch else root
        folder.mkdir(parents=True, exist_ok=True)
        base = f"{qid}_{safe_name(doc['title'])}"
        files = [folder / (base + ext) for ext in (".json", ".txt")]
        if not batch and set(choices or {}) - used:
            raise ValueError(f"未经过的选项 {sorted(set(choices) - used)}")
        save(files[0], doc)
        files[1].write_text(render(doc), encoding="utf-8")
        if batch:
            for part in doc["unordered_attachments"]:
                if not part["events"]:
                    continue
                label = "未选分支" if part["entry"].get("excluded") else "位置待核"
                supplements.append(f"【{label}】{qid} {doc['title']} · {part['state_key']}")
                supplements.extend(event_line(e) for e in part["events"])
                supplements.append("")
        counts = Counter(e["kind"] for e in doc["events"])
        gaps = doc["validation"]["gaps"]
        blockers.extend(dict(gap, quest_id=qid) for gap in gaps)
        report["tasks"].append({"quest_id": qid, "title": doc["title"], "type_id": kind,
                                "basis": doc["route"]["basis"], "counts": dict(counts), "gaps": len(gaps),
                                "attachments": len(doc["unordered_attachments"]),
                                "files": [f.relative_to(root).as_posix() for f in files]})
    summary = {str(kind): {"tasks": len(tasks), "with_text": sum(bool(t["counts"].get("dialogue")) for t in tasks),
                           "dialogue": sum(t["counts"].get("dialogue", 0) for t in tasks),
                           "choices": sum(t["counts"].get("choice", 0) for t in tasks),
                           "subtitles": sum(t["counts"].get("subtitle", 0) for t in tasks)}
               for kind in (1, 15) if (tasks := [t for t in report["tasks"] if t["type_id"] == kind])}
    report["summary"] = summary
    if batch:
        write_chapter_reading_index(root, report, rows("db_QuestTree.db", "questtreenode"))
        continuous_text(root, report)
        (root / "补充片段.txt").write_text("\n".join(supplements), encoding="utf-8")
        save(root / "覆盖报告.json", report)
        from .gap_audit import audit
        audit_report, audit_text = audit(source, blockers, report["tasks"])
        save(root / "缺口归因.json", audit_report)
        (root / "缺口归因.md").write_text(audit_text, encoding="utf-8")
        save(root / "剩余阻塞.json", blockers)
        save(root / "主线阅读报告.json", {"tasks": [t for t in report["tasks"] if t["type_id"] == 1],
                                        "summary": summary["1"]})
        lines = ["# 4.0 阅读稿", "", "按回顾和任务树生成。条件、并行、演出与外部触发可能存在缺口。",
                 "", "| 类型 | 任务 | 有对白 | 对白事件 | 选项事件 |", "|---|---:|---:|---:|---:|"]
        for kind, stats in summary.items():
            lines.append(f"| Type{kind} | {stats['tasks']} | {stats['with_text']} | {stats['dialogue']} | {stats['choices']} |")
        labels = {"board_unverified": "交互面板待核", "empty_talk_array": "对白数组为空", "empty_text": "正文配置空字符串",
                  "missing": "流程未匹配", "ambiguous": "状态不唯一", "unknown_speaker": "未解析说话人",
                  "no_route": "未定位正文路线", "caption_order": "字幕顺序待核", "missing_text": "正文引用缺失",
                  "no_readable_events": "未提取到对白的流程", "unresolved_menu": "选项条件待核"}
        lines.extend(["", "## 待核记录", ""] + [f"- {labels.get(k, k)} · {v}"
                     for k, v in Counter(g["kind"] for g in blockers).items()])
        (root / "剩余阻塞.md").write_text("# 待核事件\n\n" + "\n".join(
            f"- {g['quest_id']} · {labels.get(g['kind'], g['kind'])} · {g.get('state_key', '')}"
            for g in blockers), encoding="utf-8")
        (root / "覆盖报告.md").write_text("\n".join(lines), encoding="utf-8")
        links = ["# 主线阅读报告", "", "[进入主线连读索引](主线连读索引.md) · [补充片段](补充片段.txt)", "",
                 "按任务列出所选路线的记录数。不含未选分支、待核位置和额外条件情景。", "",
                 "| 任务 | 对白 | 选项 | 字幕 | 待核 | 附加流程 |", "|---|---:|---:|---:|---:|---:|"]
        for task in report["tasks"]:
            if task["type_id"] != 1:
                continue
            c = task["counts"]
            links.append(f"| [{task['quest_id']} {task['title']}](<{task['files'][1]}>) | "
                         f"{c.get('dialogue', 0)} | {c.get('choice', 0)} | {c.get('subtitle', 0)} | "
                         f"{task['gaps']} | {task['attachments']} |")
        (root / "主线阅读报告.md").write_text("\n".join(links), encoding="utf-8")
        config = [*TEXT_FILES, "db_speaker.db", "zh-Hans/lang_speaker.db", "db_QuestTree.db", "db_quest_chapter.db"]
        config.extend(f for f in ("db_infodisplay.db", "db_confirmbox.db", "db_WriteLetter.db") if (P / f).is_file())
        if messages:
            config.append("db_PhoneMsg.db")
        if captions:
            config.append("db_cgVedio.db")
        save(root / "sources.json", {"UniverseEditorConfig": source.hashes,
                                     "ConfigDB": {f: sha256((P / f).read_bytes()).hexdigest() for f in config}})
    print(root)
    print(summary)
    return root
