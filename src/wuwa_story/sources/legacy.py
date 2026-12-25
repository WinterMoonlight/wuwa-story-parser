"""Indexes shared by strict, coverage and individual 3.x exports."""
from collections import defaultdict
from functools import cached_property


def flow_key(flow):
    return f'{flow["FlowListName"]}_{flow["FlowId"]}_{flow["StateId"]}'


def decode_actions(blob, decoder):
    candidates = [(i, v) for i, v in decoder(blob) if isinstance(v, list)]
    if not candidates or any(v != candidates[0][1] for _, v in candidates):
        raise ValueError("Ambiguous action array")
    return candidates[0][1], [i for i, _ in candidates]


class Snapshot:
    def __init__(self, reader=None, decoder=None):
        if reader is None or decoder is None:
            from ..database import rows, embedded
            reader = reader or rows
            decoder = decoder or embedded
        self.decode = decoder
        self.reader = reader
        self.cache = {}

    def rows(self, file, table):
        key = (file, table)
        if key not in self.cache:
            self.cache[key] = self.reader(file, table)
        return self.cache[key]

    @cached_property
    def quests(self):
        result = {}
        for row in self.rows("db_QuestData.db", "questdata"):
            q = self.decode(row["BinData"])[0][1]
            if q["Id"] != row["QuestId"] or q["Id"] in result:
                raise ValueError(f"Invalid or duplicate quest ID {q['Id']}")
            result[q["Id"]] = q
        return result

    @cached_property
    def nodes(self):
        result = defaultdict(list)
        for row in self.rows("db_QuestNodeData.db", "questnodedata"):
            qid = int(row["Key"].split("_")[0])
            result[qid].append(self.decode(row["BinData"])[0][1])
        return result

    @cached_property
    def handbooks(self):
        result = defaultdict(list)
        for row in self.rows("db_PlotHandBook.db", "plothandbookconfig"):
            result[row["QuestId"]].append(row)
        return result

    @cached_property
    def states(self):
        result = {}
        for row in self.rows("db_flowState.db", "flowstate"):
            key = row["StateKey"]
            if key in result:
                raise ValueError(f"Duplicate state {key}")
            result[key] = row
        return result

    @cached_property
    def books(self):
        books = {}
        for qid, records in self.handbooks.items():
            arrays = [a for row in records for _, a in self.decode(row["BinData"]) if isinstance(a, list)]
            if len(records) != 1 or len(arrays) != 1:
                raise ValueError(f"Ambiguous handbook for {qid}")
            books[qid] = [dict(entry, index=i, hint=entry.get("TidTip", ""))
                          for i, entry in enumerate(arrays[0])]
        return books

    def lookup(self, ref):
        key = flow_key(ref)
        if key not in self.states:
            return {"status": "missing"}
        actions, slots = decode_actions(self.states[key]["BinData"], self.decode)
        records = []
        for index, action in enumerate(actions):
            tag = action.get("Name")
            record = {"tag": tag, "index": index, "kind": "unknown"}
            if tag == "ShowTalk":
                record.update(kind="talk_candidates", items=[
                    {"TidTalk": item.get("TidTalk"), "WhoId": item.get("WhoId"), "Id": item.get("Id")}
                    for item in action["Params"]["TalkItems"]])
            records.append(record)
        return {"status": "matched", "state_key": key, "fields": slots, "actions": records}

    def inventory(self):
        return {"format": "legacy", "states": len(self.states)}, {}
