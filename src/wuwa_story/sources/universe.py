"""4.0 structural reader. Slot mappings are observations, not a runtime schema."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from .binary import Buffer, U8, U16
from .controls import talk_item, action_record, reference
from .task_tree import prerequisites, task_nodes


def flow_name(path):
    # FModel can omit .bytes and leave version numbers in the name.
    return path.name.removesuffix(".bytes")


def decode_actions(state):
    for action in state.tables(7):
        tag = action.number(0, U16)
        record = dict(action_record(action), kind="unknown")
        if tag == 87:
            wrapper = action.child(2)
            params = wrapper.child(2) if wrapper else None
            if params is not None:
                record["kind"] = "talk_candidates"
                if params.field(4):
                    record["sequence"] = params.text(4)
                record["items"] = [talk_item(t) for t in params.tables(2)]
                if any(a.get("system_type") == 84 for item in record["items"] for a in item["actions"]):
                    outline = params.child(3)
                    if outline and outline.text(1) and outline.text(1) == outline.text(2):
                        record["outline"] = {"offset": outline.pos, "text_id": outline.text(1)}
        yield record


class UniverseSource:
    def __init__(self, root):
        self.root = Path(root)
        self.hashes = {}
        self.quests = {}
        self.quest_tables = {}
        self.books = {}
        self.states = defaultdict(list)
        self.flow_count = 0
        self.flow_headers = defaultdict(list)
        self.checked_states = 0
        self.level_count = 0
        self.level_paths = {}
        for name in ("Quests", "PlotHandBooks", "FlowLists", "LevelPlays"):
            directory = self.root / name
            if not directory.is_dir():
                raise ValueError(f"缺少目录 {directory}")
            files = sorted(p for p in directory.iterdir() if p.is_file() and not p.name.startswith("."))
            if not files:
                raise ValueError(f"空目录 {directory}")
            for path in files:
                key = path.relative_to(self.root).as_posix()
                data = path.read_bytes()
                self.hashes[key] = sha256(data).hexdigest()
                table = Buffer(data, key).root(flow=name == "FlowLists")
                if name == "FlowLists":
                    self._index_flows(flow_name(path), table)
                    continue
                slot = {"Quests": 6, "PlotHandBooks": 0, "LevelPlays": 4}[name]
                qid = table.number(slot)
                if str(qid) != path.name.removesuffix(".bytes"):
                    raise ValueError(f"{key}: unexpected ID {qid}")
                if name == "LevelPlays":
                    self.level_paths[qid] = path
                    self.level_count += 1
                    continue
                target = self.quests if name == "Quests" else self.books
                if qid in target:
                    raise ValueError(f"{key}: duplicate ID {qid}")
                if name == "Quests":
                    self.quest_tables[qid] = table
                    self.quests[qid] = {"Id": qid, "Type": table.number(4, U8),
                                        "TidName": table.text(9), "ChapterId": table.number(17),
                                        "file": key}
                else:
                    self.books[qid] = list(self._entries(table))

    def level(self, level_id):
        path = self.level_paths[level_id]
        key = path.relative_to(self.root).as_posix()
        data = path.read_bytes()
        if sha256(data).hexdigest() != self.hashes[key]:
            raise ValueError(f"{key}: snapshot changed during export")
        return task_nodes(Buffer(data, key).root())

    def task(self, qid):
        table = self.quest_tables[qid]
        quest = dict(self.quests[qid], ProvideType=prerequisites(table))
        quest["description_key"] = table.text(11)
        quest["internal_label"] = table.text(10)
        if quest["Type"] == 15 and table.child(43):
            quest["replay_of"] = table.child(43).number(0)
        return quest, task_nodes(table)

    @staticmethod
    def _entries(table):
        for index, entry in enumerate(table.tables(1)):
            ref = entry.child(1)
            item = {"index": index, "file": table.buf.name, "offset": entry.pos,
                    "hint": entry.text(0)}
            if ref and ref.text(0):
                item["Flow"] = reference(ref)
            yield item

    def _index_flows(self, name, root):
        self.flow_headers[name].append(root.buf)
        for flow in root.tables(2):
            self.flow_count += 1
            for state in flow.tables(12):
                key = (name, flow.number(4), state.number(4))
                self.states[key].append(state)
                if self.header_entry(root.buf, key[1], key[2]) == ("present", state.pos):
                    self.checked_states += 1

    @staticmethod
    def header_entry(buf, fid, sid):
        # FLWH direct index is independent of the nested FlatBuffers table walk.
        end = buf.read(4)
        slot = 16 + 12 * fid
        if fid < 0 or sid < 0 or slot + 12 > end:
            return "outside_flow_index", None
        if not buf.read(slot):
            return "empty_flow_slot", None
        start, size = buf.read(slot + 4), buf.read(slot + 8)
        if start + size * 4 > end:
            return "invalid_index", None
        if sid >= size:
            return "outside_state_index", None
        address = buf.read(start + 4 * sid)
        return ("present", address) if address else ("empty_state_slot", None)

    def lookup(self, ref):
        key = (ref["FlowListName"], ref["FlowId"], ref["StateId"])
        hits = self.states.get(key, ())
        if not hits:
            buffers = self.flow_headers.get(key[0], [])
            if len(buffers) == 1:
                status, offset = self.header_entry(buffers[0], *key[1:])
                return {"status": "missing", "matches": [], "file": buffers[0].name,
                        "index_status": status, "index_offset": offset}
        if len(hits) != 1:
            return {"status": "missing" if not hits else "ambiguous",
                    "matches": [(s.buf.name, s.pos) for s in hits]}
        state = hits[0]
        return {"status": "matched", "file": state.buf.name, "offset": state.pos,
                "label": state.text(5), "actions": list(decode_actions(state))}

    def has_flow_literal(self, qid):
        return "剧情_".encode() in self.quest_tables[qid].buf.data

    def reading_ids(self):
        return sorted(q for q, record in self.quests.items() if record["Type"] in (1, 15))

    def inventory(self):
        return {"format": "universe", "level_ids": self.level_count, "flows": self.flow_count, "indexed_states_verified": self.checked_states,
                "states": sum(map(len, self.states.values()))}, self.hashes
