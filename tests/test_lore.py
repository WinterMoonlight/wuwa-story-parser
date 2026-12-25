"""Regression coverage for the optional 4.0.0 world configuration snapshot."""
from collections import Counter
import unittest

from wuwa_story.lore import CATEGORIES
from wuwa_story.lore.catalog import documents
from wuwa_story.lore.export import audit
from wuwa_story.paths import DATABASE_DIR
from wuwa_story.sources.config import LocalizedDB


def snapshot_available():
    build = DATABASE_DIR / "Misc/BuildInfo.txt"
    return (build.is_file() and "PatchVersion=4.0.0" in build.read_text("utf-8-sig").splitlines()
            and (DATABASE_DIR / "db_favor.db").is_file())


@unittest.skipUnless(snapshot_available(), "Requires world text ConfigDB 4.0.0")
class LoreSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = list(documents(LocalizedDB(DATABASE_DIR), CATEGORIES))
        cls.lookup = {(d["source"]["table"], d["id"]): d for d in cls.docs}

    def test_no_lost_records(self):
        self.assertEqual(len(self.lookup), len(self.docs))
        self.assertEqual(Counter(d["category"] for d in self.docs),
                         dict(roles=67, weapons=138, items=2548, handbook=1105, records=832,
                              terms=700, cards=88, chains=378, skills=642))
        indexed = [d for d in self.docs if d["source"]["file"] == "db_handbook.db"]
        self.assertEqual(len(indexed), 1061)
        self.assertFalse(any(d["title"] == "【名称待核】" for d in indexed))

    def test_role_text_and_aliases(self):
        parts = self.lookup["favorroleinfo", 1402]["sections"]
        stories = [p for p in parts if p["label"] == "共鸣者故事"]
        self.assertEqual(len(stories), 5)
        self.assertEqual(stories[0]["fields"]["标题"]["text"], "优胜的秘法")
        self.assertEqual(self.lookup["favorroleinfo", 1406]["sections"][1]["fields"]["简介"]["key"],
                         "FavorRoleInfo_1501_Info")
        totals = Counter(p["label"] for d in self.docs if d["category"] == "roles" for p in d["sections"])
        self.assertEqual((totals["个性语音"], totals["战斗语音"], totals["珍贵之物"], totals["服饰背景"]),
                         (1926, 2549, 177, 84))

    def test_weapon_levels_and_missing_parameter(self):
        weapon = self.lookup["weaponconf", 21010074]
        self.assertIn("4%", weapon["sections"][1]["rendered"])
        self.assertIn("12.8%", weapon["sections"][5]["rendered"])
        special = self.lookup["weaponconf", 21030104]
        issues = audit([special])["issues"]
        self.assertTrue(any(x.get("tokens") == ["{1}"] and x["section"] == "谐振 5 阶" for x in issues))

    def test_cross_table_content(self):
        self.assertEqual(self.lookup["nounhandbook", 133001001]["title"], "黑海岸")
        self.assertEqual(self.lookup["termconfig", 850086]["title"], "夜归")
        self.assertEqual(self.lookup["phantomhandbook", 6000106]["title"],
                         self.lookup["monsterinfo", 340000121]["title"])
        self.assertNotIn(("monsterhandbook", 340000121), self.lookup)
        self.assertNotIn(("monsterinfo", 310000010), self.lookup)
        self.assertEqual(self.lookup["itemhandbook", 42300010]["title"], self.lookup["iteminfo", 42300010]["title"])
