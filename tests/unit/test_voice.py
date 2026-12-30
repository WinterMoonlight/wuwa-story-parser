import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wuwa_story.sources.voice import VoiceLibrary
from wuwa_story.output.voice import build, save


class VoiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("zh_vo_a_F", "zh_vo_a_M", "zh_vo_b_M", "gl_vo_c", "zh_vo_d", "gl_vo_d"):
            (self.root / (name + ".wem")).touch()
        self.lib = VoiceLibrary({k: "vo_" + k for k in "abcde"}, self.root)

    def test_no_cross_gender_or_ambiguous_fallback(self):
        self.assertEqual(self.lib.match("b", "female")[0]["status"], "缺少所选性别版本")
        self.assertEqual(self.lib.match("c", "male")[0]["prefix"], "gl")
        self.assertEqual(self.lib.match("d", "female")[0]["status"], "多候选待核实")
        self.assertEqual(self.lib.match("e", "female")[0]["status"], "缺少文件")
        self.assertEqual(self.lib.match("missing", "female")[0]["status"], "无语音配置")

    def document(self):
        line = dict(kind="dialogue", display_name="安可", text_id="a",
                    raw_text="{Male=大哥哥;Female=大姐姐}，你好！")
        choice = dict(kind="choice", selected_index=0, options=[{"text": "继续"}])
        alt = dict(index=0, events=[line, dict(line, text_id="e")])
        return dict(title="<标题>", quest_id=1, events=[line, choice], route={"basis": "handbook"},
                    source=dict(segments=[dict(event_start=0, event_end=2,
                                               conditional_alternatives=[alt])]))

    @patch("wuwa_story.output.voice.decode")
    def test_portable_branches_and_reuse(self, decode):
        def fake(decoder, src, dest):
            dest.write_bytes(b"audio")
            return dict(duration=1.0)
        decode.side_effect = fake
        for gender, title, ending in [("female", "大姐姐", "_F"), ("male", "大哥哥", "_M")]:
            root = self.root / gender
            project = build(self.document(), 1, gender, self.lib, None, root)
            save(project, root)
            moved = self.root / ("copy_" + gender)
            shutil.move(str(root), moved)
            rows = json.loads((moved / "story.json").read_text(encoding="utf-8"))["rows"]
            self.assertEqual(rows[0]["speaker"], "安可")
            self.assertTrue(rows[0]["text"].startswith(title))
            self.assertTrue(rows[0]["source_file"].endswith(ending + ".wem"))
            self.assertEqual(rows[1]["text"], "继续")
            self.assertTrue(rows[2]["branch"])
            self.assertEqual(rows[0]["audio"], rows[2]["audio"])
            self.assertTrue((moved / rows[0]["audio"]).is_file())
            self.assertNotIn("audio", rows[3])
            html = (moved / "index.html").read_text(encoding="utf-8")
            self.assertIn("&lt;标题&gt;", html)
            self.assertIn("缺少文件", html)
            self.assertNotIn(str(root), html)
        self.assertEqual(decode.call_count, 2)

    @patch("wuwa_story.output.voice.decode", side_effect=ValueError("bad audio"))
    def test_failed_audio_keeps_text(self, decode):
        p = build(self.document(), 1, "male", self.lib, None, self.root / "bad")
        self.assertEqual(p["stats"]["statuses"]["解码失败"], 2)
        self.assertIn("大哥哥", p["rows"][0]["text"])
        self.assertEqual(decode.call_count, 1)
