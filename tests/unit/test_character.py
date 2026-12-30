from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from wuwa_story.engine.character import collect, select_speakers
from wuwa_story.output.character import audio_names, export
from wuwa_story.sources.voice import VoiceLibrary


class CharacterTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.records = {i: {"name": n} for i, n in enumerate(
            ["今汐", "今汐（通讯中）", "忌炎&今汐", "{message}今汐", "今汐旧友"], 1)}
        self.names = select_speakers(self.records, "今汐", None)
        for stem in ("zh_vo_a_F", "zh_vo_a_M", "gl_vo_b"):
            (self.root / (stem + ".wem")).touch()
        self.lib = VoiceLibrary({"a": "vo_a", "b": "vo_b", "c": "vo_b"}, self.root)

    def test_identity(self):
        self.assertEqual(set(self.names), {1, 2, 4})
        self.assertEqual(select_speakers(self.records, None, 1), {1: "今汐"})
        with self.assertRaises(ValueError):
            select_speakers(self.records, "今", None)

    def rows(self, gender="all"):
        refs = [(1, "a", "A/1/1/1"), (1, "a", "B/1/2/1"),
                (2, "b", "B/1/1/1"), (2, "c", "B/1/1/2"), (3, "c", "B/1/1/3")]
        db = SimpleNamespace(texts={"a": "{Male=哥哥;Female=姐姐}", "b": "嗯", "c": "唔"})
        with patch("wuwa_story.engine.character.occurrences", return_value=refs):
            return collect(None, db, self.lib, self.names, gender)

    def test_variants_reuse_and_conflict(self):
        rows = self.rows()
        self.assertEqual([r["text"] for r in rows], ["姐姐", "哥哥", "嗯 / 唔"])
        self.assertEqual(len(rows[0]["locations"]), 2)
        self.assertEqual(rows[-1]["flags"], ["多种字幕待核实", "多说话人共用"])
        self.assertEqual([r["text"] for r in self.rows("male")], ["哥哥", "嗯 / 唔"])

    def test_filenames(self):
        rows = [dict(path=i, speaker="今汐", text=t, variant="common")
                for i, t in enumerate(["你好。", "你好。", 'a/b:*?"<>|\n你好', "声🎧"*100, "声🎧"*100], 1)]
        names = audio_names(rows, self.root)
        self.assertEqual(names[1], "今汐 - 你好。.wav")
        self.assertEqual(names[2], "今汐 - 你好。 (2).wav")
        self.assertNotRegex(names[3], r'[<>:"/\\|?*\n]')
        self.assertTrue(names[5].endswith("… (2).wav"))
        self.assertLessEqual(len(names[5].encode()), 240)

    @patch("wuwa_story.output.character.decode")
    def test_independent_outputs(self, decode):
        def fake(decoder, source, target):
            target.touch()
            return {"duration": 1}
        decode.side_effect = fake
        for i, (audio, text, html) in enumerate([(1,0,0),(1,1,0),(1,0,1),(1,1,1),(0,1,0)]):
            root = self.root / str(i)
            export(self.rows(), root, "今汐", "all", audio, text, html)
            self.assertEqual((root/"dialogue.csv").exists(), bool(text))
            self.assertEqual((root/"台词.txt").exists(), bool(text))
            self.assertEqual((root/"index.html").exists(), bool(html))
            self.assertEqual((root/"audio").exists(), bool(audio))
            if html:
                self.assertTrue((root/"audio/今汐 - 姐姐 [女漂].wav").exists())
                self.assertEqual((root/"index.html").read_text(encoding="utf8").count("data-src="), 3)
        self.assertEqual(decode.call_count, 12)
