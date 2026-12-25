import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from wuwa_story.candidates import collect, render
from wuwa_story.sources.binary import Buffer
from wuwa_story.sources.legacy import Snapshot
from wuwa_story.sources.localization import load_texts, MAIN, SHARDS
from wuwa_story.sources.universe import UniverseSource, flow_name


class BinaryTests(unittest.TestCase):
    def setUp(self):
        # Root at 12, vtable at 4, inline ID and a relative string.
        self.data = struct.pack("<I4H4I4s", 12, 8, 12, 4, 8, 8, 42, 4, 3, b"abc")

    def test_plain_and_flow_roots(self):
        for root in [Buffer(self.data).root(), Buffer(b"FLWH" + struct.pack("<I", 8) + self.data).root(True)]:
            self.assertEqual(root.number(0), 42)
            self.assertEqual(root.text(1), "abc")
            self.assertEqual(root.text(7), "")
            self.assertIsNone(root.child(7))

    def test_bad_header_pointer_and_truncated_string(self):
        with self.assertRaises(ValueError):
            Buffer(self.data).root(True)
        with self.assertRaises(ValueError):
            Buffer(b"xxxx").root()
        with self.assertRaises(ValueError):
            Buffer(self.data[:-1]).root().text(1)
        with self.assertRaises(ValueError):
            list(Buffer(self.data).root().tables(1))

    def test_flow_names(self):
        for filename in ("name_2.7", "name_2.7.bytes"):
            self.assertEqual(flow_name(Path(filename)), "name_2.7")

    def test_missing_state_requires_independent_index_evidence(self):
        from wuwa_story.gap_audit import classify
        # Flow 0 has two slots. Only the first points to an object.
        buf = Buffer(b"FLWH" + struct.pack("<8I", 36, 0, 0, 1, 28, 2, 48, 0) + bytes(24))
        self.assertEqual(UniverseSource.header_entry(buf, 0, 0), ("present", 48))
        for sid, expected in [(1, "empty_state_slot"), (2, "outside_state_index")]:
            status, offset = UniverseSource.header_entry(buf, 0, sid)
            self.assertEqual((status, offset), (expected, None))
            gap = {"kind": "missing", "index_status": status}
            self.assertEqual(classify(gap, True)[0], "本地资源未收录")
            self.assertEqual(classify(gap, False)[0], "读取路径待核")
        for status in (None, "present", "invalid_index"):
            self.assertEqual(classify({"kind": "missing", "index_status": status}, True)[0], "读取路径待核")

    def test_no_arbitrary_choice_when_two_states_match(self):
        source = UniverseSource.__new__(UniverseSource)
        ref = {"FlowListName": "a", "FlowId": 2, "StateId": 3}
        source.states = {}
        self.assertEqual(source.lookup(ref)["status"], "missing")
        hit = SimpleNamespace(buf=SimpleNamespace(name="a"), pos=16)
        source.states[("a", 2, 3)] = [hit, hit]
        self.assertEqual(source.lookup(ref)["status"], "ambiguous")


class SourceTests(unittest.TestCase):
    def test_shards(self):
        rows = {MAIN: [{"Id": "a", "Content": "original"},
                       {"Id": "b", "Content": "*", "RedirectDbIndex": 2}],
                SHARDS[2]: [{"Id": "b", "Content": "resolved"}, {"Id": "a", "Content": "wrong"}]}
        with TemporaryDirectory() as temp:
            root = Path(temp)
            reader = lambda name, table: rows[name]
            with self.assertRaises(ValueError):
                load_texts(root, reader)
            (root / "zh-Hans").mkdir()
            (root / SHARDS[2]).touch()
            texts, files, counts = load_texts(root, reader)
            self.assertEqual(texts, {"a": "original", "b": "resolved"})
            self.assertEqual(counts, {2: 1})
            self.assertEqual(files, [MAIN, SHARDS[2]])

    def test_legacy_reader_and_candidate_contract(self):
        ref = {"FlowListName": "a", "FlowId": 2, "StateId": 3}
        actions = [{"Name": "ShowTalk", "Params": {"TalkItems": [{"WhoId": 2, "TidTalk": "x"}]}},
                   {"Name": "JumpTalk"}]
        data = {"questdata": [{"QuestId": 5, "BinData": {"Id": 5, "TidName": "q", "Type": 1}}],
                "plothandbookconfig": [{"QuestId": 5, "BinData": [{}, {"Flow": ref}]}],
                "flowstate": [{"StateKey": "a_2_3", "BinData": actions}],
                "questnodedata": [{"Key": "5_1", "BinData": {"Id": 1}}]}
        source = Snapshot(lambda file, table: data[table], lambda blob: [(0, blob)])
        self.assertIs(source.nodes, source.nodes)
        self.assertEqual(source.nodes[5], [{"Id": 1}])
        doc = collect(source, 5, {"x": "line", "q": "title"}, {2: {"name": "A"}})
        self.assertEqual(doc["status"], "candidates_only")
        self.assertEqual(doc["counts"], {"matched": 1, "candidates": 1, "unknown_actions": 1})
        self.assertIn("A：line", render(doc))
        self.assertNotIn("text", actions[0]["Params"]["TalkItems"][0])
