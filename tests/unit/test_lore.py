"""Tiny SQLite fixtures exercise the CLI without a local game installation."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from wuwa_story.cli import main
from wuwa_story.lore.catalog import Catalog, Row, substitute
from wuwa_story.lore.export import export_lore, render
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
