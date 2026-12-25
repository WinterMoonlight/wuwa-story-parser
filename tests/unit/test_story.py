"""Exercise the engine, exports and integrity checks without game assets."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from wuwa_story.engine.story import StoryEngine
from wuwa_story.model import validate_document
from wuwa_story.output.batch import export_reading
from wuwa_story.output.chapters import _order
from wuwa_story.output.files import within
from wuwa_story.output.render import render
from wuwa_story.sources.speakers import SpeakerResolver


class StoryTests(unittest.TestCase):
    def setUp(self):
        ref = {"FlowListName": "demo", "FlowId": 1, "StateId": 1}
        definition = {"Type": 1, "ChapterId": 12, "TidName": "title"}
        options = [{"TidTalkOption": "yes", "actions": []},
                   {"TidTalkOption": "no", "actions": [{"name": "FinishTalk"}]}]
        group = {"name": "ShowTalk", "kind": "talk_candidates", "offset": 0, "items": [
            {"Id": 1, "offset": 1, "type": 0, "TidTalk": "intro", "WhoId": 1,
             "options": options, "actions": []},
            {"Id": 2, "offset": 2, "type": 0, "TidTalk": "end", "WhoId": 0,
             "options": [], "actions": []}]}
        state = {"status": "matched", "label": "", "actions": [group]}
        source = SimpleNamespace(
            books={1: [{"Flow": ref, "hint": ""}]}, quests={1: definition},
            task=lambda qid: (definition, []), lookup=lambda ref: deepcopy(state),
            reading_ids=lambda: [1], hashes={}, checked_states=0, states={})
        db = SimpleNamespace(
            texts={"title": "示例：寻找灯塔", "intro": "灯塔就在前方。", "yes": "我去看看。",
                   "no": "稍后再来。", "end": "她沿着石阶走向灯塔。"},
            speakers=SpeakerResolver({1: {"name": "守望人", "source": "fixture"}}),
            chapters=lambda: [(12, ("示例", "序章", "灯塔", "示例"))],
            chapter_tree=lambda: [], hashes=lambda: {}, messages={})
        self.engine = StoryEngine(source, db)

    def test_reused_engine_has_isolated_choices(self):
        doc = self.engine.build(1)
        other = self.engine.build(1, {"demo_1_1:1": 1})
        self.assertEqual(len(other["events"]), 2)
        self.assertEqual(len(doc["events"]), 3)
        self.assertEqual(self.engine.build(1), doc)
        validate_document(other)

    def test_single_and_batch_use_same_document(self):
        with TemporaryDirectory() as temp:
            single = export_reading(self.engine, Path(temp) / "one", 1)
            batch = export_reading(self.engine, Path(temp) / "all")
            report = json.loads((batch / "覆盖报告.json").read_text("utf-8"))
            self.assertEqual(report["continuous_tasks"], 1)
            for name in report["tasks"][0]["files"]:
                self.assertEqual((single / Path(name).name).read_bytes(), (batch / name).read_bytes())
            text = (batch / "主线连读.txt").read_text("utf-8")
            self.assertIn("▷ 我去看看。", text)
            self.assertNotIn("稍后再来", text)

    def test_reject_mismatched_evidence(self):
        doc = self.engine.build(1)
        with self.assertRaises(ValueError):
            validate_document(doc, expected_id=2)
        doc["source"]["segments"][0]["event_end"] = 1
        with self.assertRaises(ValueError):
            validate_document(doc)
        doc = self.engine.build(1)
        doc["route"]["choices"] = []
        with self.assertRaises(ValueError):
            validate_document(doc)
        with self.assertRaises(ValueError):
            within(Path("batch"), "../unrelated.json")

    def test_unknown_override_writes_nothing(self):
        with TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                export_reading(self.engine, Path(temp), 1, {"missing": 0})
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_readme_example_is_renderable(self):
        root = Path(__file__).resolve().parents[2] / "examples"
        doc = json.loads((root / "minimal-story.json").read_text("utf-8"))
        validate_document(doc)
        self.assertEqual(render(doc), (root / "minimal-story.txt").read_text("utf-8"))

    def test_cycles_and_parallel_chapters_stay_uncertain(self):
        self.assertEqual(_order({1: {2}, 2: {1}}), ([1, 2], {1, 2}, True))
        self.assertEqual(_order({1: set(), 2: {1}, 3: {1}}), ([1, 2, 3], {2, 3}, False))
