"""Regression coverage for the optional 4.0.0 world configuration snapshot."""
from collections import Counter
import unittest

from wuwa_story.lore import CATEGORIES
from wuwa_story.lore.catalog import documents
from wuwa_story.lore.export import audit, render, summarize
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
        level = special["sections"][5]
        self.assertIsNone(level["arguments"][1])
        if (DATABASE_DIR / "db_buff.db").is_file():
            self.assertEqual(level["parameter_evidence"]["buffs"], [110031010, 110031015])
            self.assertIn("可叠加4层", level["rendered"])
            self.assertNotIn("{1}", render(special))
        else:
            self.assertIn("{1}", level["rendered"])

    def test_parameter_vectors(self):
        chain = self.lookup["resonantchain", 1]["sections"][0]["fields"]["效果"]
        self.assertEqual(chain["arguments"], ["15%", "8"])
        self.assertIn("{0}", chain["raw"])
        self.assertIn("15%", chain["rendered"])
        first = self.lookup["skill", 1000104]["sections"][0]["fields"]["技能描述"]
        self.assertIn("30点耐力", first["rendered"])
        fields = self.lookup["skill", 1006602]["sections"][0]["fields"]
        self.assertEqual(fields["技能描述"]["rendered"], fields["补充描述"]["rendered"])
        self.assertEqual(fields["补充描述"]["parameter_evidence"]["slot"], 18)
        variants = [p["fields"]["技能说明"]["variants"] for d in self.docs for p in d["sections"]
                    if p["source"]["table"] == "phantomskill"]
        self.assertEqual(len(variants), 112)
        self.assertTrue(all(len(v) == 5 for v in variants))
        weapons = [d for d in self.docs if d["source"]["table"] == "weaponhandbook"]
        self.assertEqual(len(weapons), 40)
        for doc in weapons:
            self.assertIn("谐振 5 阶", render(doc))
            self.assertNotRegex(render(doc), r"\{\d+\}")

    @unittest.skipUnless((DATABASE_DIR / "db_DangoBrawl.db").is_file(), "Requires shop data")
    def test_shop_link_does_not_forge_a_term_definition(self):
        doc = self.lookup["termconfig", 853717]
        part = doc["sections"][0]
        field = part["fields"]["释义"]
        self.assertEqual((field["key"], field["raw"]), ("Term853717_Desc", None))
        self.assertEqual(field["evidence"]["item"]["id"], 100127)
        self.assertIn("获得10点生命值", part["rendered"])
        self.assertIn("关联活动道具效果", render(doc))

    def test_recovery_breakdown(self):
        summary = summarize([audit(self.docs)])
        self.assertEqual(summary["original_missing_references"], 181)
        self.assertEqual(summary["original_missing_keys"], 147)
        self.assertEqual(summary["untitled_by_reason"],
                         dict(missing=12, empty=17, unconfigured=1, image_only=4))
        self.assertIn("图片面板", render(self.lookup["infodisplay", 120101036]))
        self.assertIn("同名物品推定", render(self.lookup["iteminfo", 50000051]))
        self.assertIn("异写键补文", render(self.lookup["infodisplay", 70050066]))
        self.assertIn("名称待核", render(self.lookup["monsterinfo", 340000111]))
        self.assertIn("名称待核", render(self.lookup["iteminfo", 203]))
        self.assertEqual(self.lookup["skill", 1000608]["sections"][0]["fields"]["技能描述"]["status"],
                         "missing")
        if all((DATABASE_DIR / f"db_{name}.db").is_file() for name in ("DangoBrawl", "buff", "PersonalTitle")):
            self.assertEqual(summary["recoveries_by_method"],
                             dict(key_variant=8, weapon_type=8, item_variant=21, skill_variant=5,
                                  shop_item_effect=24, buff_stack_limit=1, shared_skill_template=6))
            self.assertEqual((summary["missing_references"], summary["missing_keys"]), (115, 86))
            self.assertEqual((summary["unresolved_parameters"], summary["progress_templates"]), (0, 1))

    def test_cross_table_content(self):
        self.assertEqual(self.lookup["nounhandbook", 133001001]["title"], "黑海岸")
        self.assertEqual(self.lookup["termconfig", 850086]["title"], "夜归")
        self.assertEqual(self.lookup["phantomhandbook", 6000106]["title"],
                         self.lookup["monsterinfo", 340000121]["title"])
        self.assertNotIn(("monsterhandbook", 340000121), self.lookup)
        self.assertNotIn(("monsterinfo", 310000010), self.lookup)
        self.assertEqual(self.lookup["itemhandbook", 42300010]["title"], self.lookup["iteminfo", 42300010]["title"])
