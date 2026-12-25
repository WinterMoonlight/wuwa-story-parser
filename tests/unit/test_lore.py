"""Tiny SQLite fixtures exercise the CLI without a local game installation."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from wuwa_story.cli import main
from wuwa_story.lore.catalog import Catalog, Row, expand_fields, substitute
from wuwa_story.lore.export import audit, export_lore, render
from wuwa_story.lore.recovery import consensus
from wuwa_story.sources.binary import Buffer
from wuwa_story.sources.config import LocalizedDB


def blob(number, fields):
    # Inline integer in slot zero, all remaining populated slots point to UTF-8 strings.
    slots = max(fields, default=0) + 1
    root = 8 + 2 * slots
    size = 4 + 4 * slots
    offsets = [4] + [4 + 4 * i if i in fields else 0 for i in range(1, slots)]
    data = bytearray(struct.pack(f"<IHH{slots}H", root, root - 4, size, *offsets))
    data.extend(struct.pack("<II", root - 4, number))
    data.extend(bytes(size - 8))
    for i, key in fields.items():
        pos = root + offsets[i]
        struct.pack_into("<I", data, pos, len(data) - pos)
        encoded = key.encode()
        data.extend(struct.pack("<I", len(encoded)) + encoded + b"\0")
    return bytes(data)


def database(path, table, columns, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute(f"CREATE TABLE {table} ({columns})")
        db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in data[0])})", data)
        db.commit()


class LoreFixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "export"
        database(self.root / "zh-Hans/lang_multi_text.db", "MultiText", "Id,Content,RedirectDbIndex",
                 [("a", "海/边", 0), ("b", "", 1), ("c", "", 0), ("d", "未知", 0)])
        database(self.root / "zh-Hans/lang_multi_text_1sthalf.db", "MultiText", "Id,Content",
                 [("b", "<te href=42>港湾</te>与{PlayerName}",)])
        database(self.root / "db_infodisplay.db", "infodisplay", "Id, ItemId, BinData",
                 [(8, 0, blob(8, {3: "a", 4: "b"})), (9, 0, blob(9, {3: "c", 4: "missing"}))])

    def test_cli_slice_uses_only_relevant_inputs(self):
        with patch("wuwa_story.cli.DATABASE_DIR", self.root), contextlib.redirect_stdout(io.StringIO()):
            main(["export-lore", "--category", "records", "--id", "8", "--split", "--output", str(self.out)])
        batch, = self.out.iterdir()
        doc, = json.loads((batch / "资料正文.json").read_text("utf8"))["records"]
        self.assertEqual(doc["id"], 8)
        self.assertEqual(doc["title"], "海/边")
        body = doc["sections"][0]["fields"]["正文"]
        self.assertEqual(body["text"], "港湾与{PlayerName}")
        self.assertIn("<te", body["raw"])
        split = batch / "分条/资料正文/infodisplay/8_海_边.txt"
        self.assertEqual(split.read_bytes(), (batch / "资料正文.txt").read_bytes())
        self.assertIn(body["text"], split.read_text("utf8"))

    def test_audit_distinguishes_missing_empty_and_absent(self):
        db = LocalizedDB(self.root)
        path, counts = export_lore(db, self.out, table="infodisplay")
        report = json.loads((path / "核对报告.json").read_text("utf8"))
        self.assertEqual(counts, {"records": 2})
        self.assertEqual(report["categories"]["records"]["field_counts"], {"ok": 2, "missing": 1, "empty": 1})
        self.assertEqual(Catalog(db).field("")["status"], "unconfigured")
        self.assertIn("zh-Hans/lang_multi_text_1sthalf.db", report["sources"])
        self.assertEqual(report["summary"]["untitled_by_reason"], {"empty": 1})

    def test_spelling_variant_requires_matching_body_and_missing_title(self):
        cat = Catalog(LocalizedDB(self.root))
        cat.db.texts["InfoDisplay_8_Tittle"] = "别名"
        def section(body):
            row = Row("fixture", "infodisplay", {"Id": 8, "BinData": blob(8, {3: "InfoDisplay_8_Title", 4: body})})
            return cat.section(row, "资料", {3: "名称", 4: "正文"})["fields"]["名称"]
        self.assertEqual(section("InfoDisplay_9_Text")["status"], "missing")
        self.assertEqual(section("InfoDisplay_8_Text")["text"], "别名")
        cat.db.texts["InfoDisplay_8_Title"] = ""
        self.assertEqual(section("InfoDisplay_8_Text")["status"], "empty")
        cat.db.texts["InfoDisplay_8_Title"] = "标题"
        self.assertEqual(section("InfoDisplay_8_Text")["text"], "标题")

    def test_consensus_cannot_chain_or_vote_away_disagreement(self):
        cat = Catalog(LocalizedDB(self.root))
        field = cat.field("missing")
        peers = [Row("fixture", "row", {"Id": i, "BinData": blob(i, {1: key})})
                 for i, key in enumerate(["a", "a", "a", "d"], 1)]
        for subset in (peers, peers[:2], [peers[0]] * 3):
            consensus(field, subset, 1, cat.db.texts, 3, "item_variant")
            self.assertEqual(field["status"], "missing")
        consensus(field, peers[:3], 1, cat.db.texts, 3, "item_variant")
        self.assertEqual(field["evidence"]["peer_ids"], [1, 2, 3])
        self.assertIsNone(field["raw"])
        self.assertNotIn("missing", cat.db.texts)

    def test_missing_optional_databases_keep_original_gaps(self):
        cat = Catalog(LocalizedDB(self.root))
        fields = {"释义": cat.field("missing")}
        self.assertIsNone(cat.recovery.term(None, fields))
        self.assertEqual(fields["释义"]["status"], "missing")
        self.assertIsNone(cat.recovery.stack_limit(None, "可叠加{0}层", [["4", "4"]], [None]))

    def test_conflicting_buff_limits_do_not_restore_parameter(self):
        cat = Catalog(LocalizedDB(self.root))
        level, trigger, first, second = Mock(), Mock(), Mock(), Mock()
        level.blob.doubles.return_value = [1.0]
        trigger.number.return_value = 2
        trigger.strings.return_value = ["0", "0", "2#3"]
        first.number.side_effect = {2: 2, 19: 4}.__getitem__
        second.number.side_effect = {2: 2, 19: 5}.__getitem__
        with patch.object(cat.db, "has", return_value=True), \
                patch.object(cat.recovery, "buff", side_effect=[trigger, first, second]):
            self.assertIsNone(cat.recovery.stack_limit(level, "可叠加{0}层", [["4", "4"]], [None]))

    def test_shop_link_requires_a_unique_match_and_same_title(self):
        cat = Catalog(LocalizedDB(self.root))
        cat.db.texts.update(shop="<te href=8>甲</te>", other="乙", title="「甲」")
        event = Row("fixture", "shop", {"Id": 1, "BinData": blob(1, {7: "shop"})})
        item = Row("fixture", "item", {"Id": 2, "BinData": blob(2, {29: "other"})})
        fields = {"释义": cat.field("missing"), "名称": cat.field("title")}
        with patch.object(cat.db, "has", return_value=True), patch.object(cat, "rows", return_value={2: item}):
            for links in ([(event, 2)], [(event, 2), (event, 3)]):
                cat.recovery.shop_links = {8: links}
                self.assertIsNone(cat.recovery.term(Mock(id=8), fields))
                self.assertEqual(fields["释义"]["status"], "missing")

    def test_mismatched_skill_templates_stay_unresolved(self):
        cat = Catalog(LocalizedDB(self.root))
        cat.db.texts.update(full="增加{0}", extra="回复{0}")
        fields = {"技能描述": cat.field("full"), "技能简述": cat.field(""), "补充描述": cat.field("extra")}
        row = Mock(table="skill")
        row.blob.strings.side_effect = lambda slot: ["2"] if slot == 18 else []
        expand_fields(row, fields)
        doc = dict(id=1, title="标题", source={"table": "skill"},
                   sections=[dict(label="技能", source={"table": "skill"}, fields=fields)])
        issue, = audit([doc])["issues"]
        self.assertEqual((issue["field"], issue["tokens"]), ("补充描述", ["{0}"]))

    def test_double_vector_checks_entire_element(self):
        data = blob(1, {1: "a"})[:-6] + struct.pack("<Id", 1, 110031005.0)
        self.assertEqual(Buffer(data).root().doubles(1), [110031005.0])
        with self.assertRaisesRegex(ValueError, "invalid span"):
            Buffer(data[:-1]).root().doubles(1)

    def test_no_match_creates_no_batch(self):
        with self.assertRaisesRegex(ValueError, "未找到匹配"):
            export_lore(LocalizedDB(self.root), self.out, ["records"], entry_id=123)
        self.assertFalse(self.out.exists())

    def test_handbook_joins_by_id_not_by_row_order(self):
        database(self.root / "db_handbook.db", "nounhandbook", "Id, Type, BinData",
                 [(8, 3, blob(8, {}))])
        database(self.root / "db_handbook.db", "nountype", "Id, BinData", [(3, blob(3, {1: "d"}))])
        root, _ = export_lore(LocalizedDB(self.root), self.out, table="nounhandbook")
        entry, = json.loads((root / "图鉴.json").read_text("utf8"))["records"]
        self.assertEqual([p["source"]["table"] for p in entry["sections"]],
                         ["nounhandbook", "infodisplay", "nountype"])
        self.assertEqual(entry["title"], "海/边")

    def test_repeated_profile_values_keep_labels(self):
        field = Catalog(LocalizedDB(self.root)).field("d")
        text = render({"kind": "角色档案", "category": "roles", "id": 5, "title": "甲",
                       "sections": [{"label": "档案", "fields": {"生日": field, "所属": field}}]})
        self.assertIn("生日　未知", text)
        self.assertIn("所属　未知", text)

    def test_bad_primary_key_and_partial_parameters(self):
        with self.assertRaisesRegex(ValueError, "主键"):
            _ = Row("fixture", "row", {"Id": 1, "BinData": blob(2, {})}).blob
        self.assertEqual(substitute("{0}/{1}/{2}/{PlayerName}", ["5%", None]), "5%/{1}/{2}/{PlayerName}")
