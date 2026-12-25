from types import SimpleNamespace
import unittest

from wuwa_story.engine.quotes import quote_attribution
from wuwa_story.engine.segment import panel_events
from wuwa_story.engine.story import resolve_missing_line


class RecoveryTests(unittest.TestCase):
    def test_quote_requires_unique_matching_dialogue_and_name(self):
        ref = {"FlowListName": "剧情_2_7_狄斯台地主线_上半_巡游天国", "FlowId": 35}
        target = {"TidTalk": "Main_Rinascita_2_12_6213_1", "WhoId": 50161}
        original = {"TidTalk": "Character_Zani_67_30", "WhoId": 12, "offset": 10}
        group = {"items": [original]}
        state = {"status": "matched", "file": "test", "actions": [group]}
        source = SimpleNamespace(lookup=lambda _: state)
        db = SimpleNamespace(texts={target["TidTalk"]: "示例，句子。", original["TidTalk"]: "示例句子。"},
                             speakers=SimpleNamespace(records={12: {"name": "角色"}}))

        def match():
            return quote_attribution(ref, "角色", [target], source, db)

        self.assertEqual(match()["match"], "comma")
        ref["FlowId"] = 36
        self.assertIsNone(match())
        ref["FlowId"] = 35
        db.texts[target["TidTalk"]] = "其他句子。"
        self.assertIsNone(match())
        db.texts[target["TidTalk"]] = db.texts[original["TidTalk"]]
        db.speakers.records[12]["name"] = "另一人"
        self.assertIsNone(match())
        db.speakers.records[12]["name"] = "角色"
        state["actions"].append(group)
        self.assertIsNone(match())

    def test_voice_match_requires_one_previous_line_by_same_speaker(self):
        line = {"kind": "dialogue", "text_id": "new", "speaker_id": 1, "raw_text": None}
        part = {"gaps": [{"kind": "missing_text", "text_id": "new"}], "events": [line]}
        db = SimpleNamespace(voice_alias=lambda _: {"text_id": "old"})
        other = dict(line, speaker_id=2, text_id="old", raw_text="例句", state_key="source")
        for history in ([], [other], [dict(other, speaker_id=1)] * 2):
            resolve_missing_line(part, history, db)
            self.assertEqual(len(part["gaps"]), 1)
            self.assertNotIn("resolved_text", line)

    def test_no_inference_from_board_id_alone(self):
        db = SimpleNamespace(has=lambda _: False, texts={})
        for kind, board_id in ((82, 5), (84, 0)):
            gaps = []
            action = {"system_type": kind, "board_id": board_id, "id": 5000137}
            events = panel_events(action, gaps, None, db)
            self.assertEqual(gaps[0]["kind"], "board_unverified")
            self.assertEqual(events[0]["kind"], "marker")
