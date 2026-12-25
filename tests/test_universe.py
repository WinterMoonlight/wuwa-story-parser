"""Optional regression checks for the local 4.0.0 snapshot."""
import unittest

from wuwa_story.paths import DATABASE_DIR, UNIVERSE_DIR


def has_snapshot():
    build = DATABASE_DIR / "Misc/BuildInfo.txt"
    return (build.is_file() and "PatchVersion=4.0.0" in build.read_text("utf-8-sig").splitlines()
            and (UNIVERSE_DIR / "Quests").is_dir())


@unittest.skipUnless(has_snapshot(), "Requires 4.0.0 ConfigDB and UniverseEditorConfig")
class UniverseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from wuwa_story.sources.universe import UniverseSource
        from wuwa_story.sources.config import ConfigDB
        from wuwa_story.engine.story import StoryEngine
        cls.source = UniverseSource(UNIVERSE_DIR)
        cls.db = ConfigDB(DATABASE_DIR)
        cls.engine = StoryEngine(cls.source, cls.db)

    def test_reference_coverage(self):
        from collections import Counter
        source = self.source
        self.assertEqual((len(source.quests), len(source.books), source.level_count), (2052, 105, 7151))
        self.assertEqual((source.flow_count, len(source.states)), (12074, 23631))
        counts = Counter(source.lookup(e["Flow"])["status"]
                         for book in source.books.values() for e in book if "Flow" in e)
        self.assertEqual(counts, {"matched": 4006, "missing": 17})

    def test_chapter_five_candidates(self):
        from wuwa_story.candidates import collect
        texts, speakers = self.db.texts, self.db.speakers.records
        ids = [120000001, 263000000, 277000001, 159000002, 120000002]
        docs = [collect(self.source, qid, texts, speakers) for qid in ids]
        self.assertEqual([d["counts"]["matched"] for d in docs], [5, 21, 28, 44, 67])
        self.assertEqual(sum(d["counts"]["candidates"] for d in docs), 1812)
        self.assertEqual(sum(d["counts"].get("unnamed", 0) for d in docs), 9)
        for doc in docs:
            for key in ("missing", "ambiguous", "missing_text", "missing_speaker"):
                self.assertNotIn(key, doc["counts"])

    def test_tree_writes_and_choice_overrides(self):
        windows, orders = self.engine.windows, self.engine.orders
        self.assertIn(125000123, windows)
        self.assertEqual(orders["125900000"][-1], 125000124)
        for index, expected in [(0, 64), (1, 104)]:
            key = "剧情_2_5_隐海试验场_声骸培养场_1_2:11"
            doc = self.engine.build(147000002, {key: index})
            selector = next(n for n in doc["source"]["task_nodes"] if n["Id"] == 33)
            self.assertEqual(selector["projection"]["selected"], expected)
            self.assertEqual(sum(s["state_key"].endswith("_1_17") for s in doc["source"]["segments"]), 1)

    def test_batch_reading(self):
        import json
        import tempfile
        from pathlib import Path
        from wuwa_story.output.batch import export_reading
        with tempfile.TemporaryDirectory() as parent:
            root = export_reading(self.engine, Path(parent))
            report = json.loads((root / "覆盖报告.json").read_text("utf-8"))
            self.assertEqual(len(report["tasks"]), 145)
            self.assertEqual(report["summary"]["1"], dict(tasks=90, with_text=90, dialogue=26975,
                                                        choices=2615, subtitles=826))
            self.assertEqual(report["summary"]["15"], dict(tasks=55, with_text=42, dialogue=6796,
                                                         choices=1019, subtitles=175))
            from wuwa_story.output.refresh import refresh_reading
            before = (root / "主线连读.txt").read_bytes()
            self.assertEqual(refresh_reading(root, self.db), {"task_files": 145, "txt_changed": 0})
            self.assertEqual((root / "主线连读.txt").read_bytes(), before)
            audit = json.loads((root / "缺口归因.json").read_text("utf-8"))
            self.assertEqual(audit["states"], audit["verified_offsets"])
            missing = [g for g in audit["records"] if g["kind"] == "missing"]
            self.assertEqual(len({g["state_key"] for g in missing}), 10)
            self.assertTrue(all(g["category"] == "本地资源未收录" for g in missing))
            self.assertFalse(any(g["kind"] == "caption_order" for g in audit["records"]))
            self.assertEqual(report["summary"]["15"]["with_text"], 42)
            self.assertEqual(report["continuous_tasks"], 85)
            self.assertEqual(report["summary"]["1"]["with_text"], 90)
            index = (root / "主线连读索引.md").read_text("utf-8")
            chain = [120000001, 263000000, 277000001, 159000002, 120000002]
            offsets = [index.index(str(q)) for q in chain]
            self.assertEqual(offsets, sorted(offsets))
            for task in report["tasks"]:
                for path in task["files"]:
                    self.assertTrue((root / path).is_file())
                document = json.loads((root / task["files"][0]).read_text("utf-8"))
                for gap in document["validation"]["gaps"]:
                    self.assertNotIn(gap["kind"], ("missing_target", "cycle", "duplicate_talk_id"))
                if task["quest_id"] == 102000000:
                    self.assertTrue({"Flow_31000069_1040", "Flow_31000069_1042", "Flow_31000069_1043"}
                                    <= {e["text_id"] for e in document["events"] if e.get("text_source") == "field9"})
                if task["quest_id"] == 145000004:
                    self.assertTrue({103000005, 103000006, 103000007, 103000008} <= {
                        e["id"] for e in document["events"] if e["kind"] == "information_board"})
                if task["quest_id"] == 192000006:
                    self.assertTrue(any(e["kind"] == "letter" and e["body"] for e in document["events"]))
                if task["quest_id"] == 886000001:
                    alternatives = [a for s in document["source"]["segments"]
                                    for a in s.get("conditional_alternatives", [])]
                    self.assertEqual(len(alternatives), 2)
