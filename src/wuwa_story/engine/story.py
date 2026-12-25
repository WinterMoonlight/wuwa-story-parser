"""One engine per pair of source snapshots. Each reading owns its route state."""
from collections import Counter

from ..model import ReadingDocument, SCHEMA, chapter_info
from ..text import clean
from .schedule import chapter_windows, schedules, follow_selector
from .segment import segment


def resolve_missing_line(part, earlier, db):
    """Use a voice alias only if the same speaker already spoke it on this route."""
    missing = [g for g in part["gaps"] if g["kind"] == "missing_text"]
    if len(missing) != 1:
        return
    key = missing[0]["text_id"]
    lines = [e for e in part["events"] if e["kind"] == "dialogue" and e["text_id"] == key]
    if len(lines) != 1 or not lines[0]["speaker_id"] or lines[0]["raw_text"] is not None:
        return
    evidence = db.voice_alias(key)
    if not evidence:
        return
    origin = [e for e in earlier if e["kind"] == "dialogue" and e["text_id"] == evidence["text_id"]]
    if len(origin) != 1 or origin[0]["speaker_id"] != lines[0]["speaker_id"] or not origin[0]["raw_text"]:
        return
    evidence["origin_state_key"] = origin[0]["state_key"]
    lines[0].update(text_source="voice_alias", resolved_text=origin[0]["raw_text"], text_evidence=evidence)
    part["gaps"].remove(missing[0])


class StoryEngine:
    def __init__(self, source, db):
        self.source = source
        self.db = db
        self.windows, self.orders = chapter_windows(source)
        self.chapters = {}
        for cid, values in db.chapters():
            fields = ("chapter", "section", "act", "chapter_title")
            self.chapters[cid] = dict(zip(fields, map(clean, values)), id=cid)

    def build(self, qid, choices=None, context=None) -> ReadingDocument:
        source, db = self.source, self.db
        choices, context = choices or {}, context or {}
        texts = db.texts
        definition, nodes = source.task(qid)
        chapter = chapter_info(definition.get("ChapterId") or None, self.chapters)
        basis, schedule, extras, levels = schedules(source, qid, nodes, self.windows, context, db.messages)
        segments, events, gaps, attachments = [], [], [], []
        for i, entry in enumerate(schedule):
            if "Flow" not in entry:
                continue
            if entry.get("excluded"):
                extras.append(entry)
                continue
            part = segment(source, db, entry, choices, context)
            follow_selector(part, nodes, schedule[i + 1:])
            resolve_missing_line(part, events, db)
            part["schedule_index"] = i
            part["event_start"] = len(events)
            events.extend(part.pop("events"))
            part["event_end"] = len(events)
            segments.append(part)
            gaps.extend(dict(g, state_key=part["state_key"]) for g in part["gaps"])
        for entry in extras:
            attachments.append(segment(source, db, entry, {}, context))
        if not events:
            for key in dict.fromkeys([definition["description_key"]] + [n.get("TidTip") for n in nodes]):
                if texts.get(key):
                    events.append({"kind": "task_tip", "text_id": key, "text": texts[key]})
            label = definition["internal_label"]
            gaps.append({"kind": "no_route", "internal_label": label, "replay_of": definition.get("replay_of"),
                         "flow_name_literal": source.has_flow_literal(qid),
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
        return {"schema_version": SCHEMA, "quest_id": qid, "title": title,
                "classification": {"chapter": chapter, "type_id": definition["Type"]},
                "source": {"quest_definition": definition, "task_nodes": nodes, "levels": levels,
                           "schedule": schedule, "segments": segments},
                "route": {"basis": basis, "context": context, "choices": [e for e in events if e["kind"] == "choice"]},
                "events": events, "unordered_attachments": attachments,
                "validation": {"status": "reading_draft", "runtime_verified": False, "uninterpreted_action_tags": dict(unknown), "gaps": gaps}}
