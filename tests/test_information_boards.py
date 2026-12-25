import unittest
from types import SimpleNamespace

from wuwa_story.paths import DATABASE_DIR
from wuwa_story.sources.config import ConfigDB
from wuwa_story.sources.panels import inspect_information


@unittest.skipUnless((DATABASE_DIR / "db_infodisplay.db").is_file(), "Requires local board snapshot")
class InformationBoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ConfigDB(DATABASE_DIR)

    def test_four_real_titles_and_bodies(self):
        expected = ['《关于归墟港市的悲鸣事件提交的记录（十一）》', 'K626号决议',
                    '记录着平和思绪的片段', '未经授权审阅的日志文件']
        for i, title in enumerate(expected, 103000005):
            board = inspect_information(i, self.db)
            self.assertEqual(board['texts'][0]['text'], title)
            self.assertGreater(len(board['texts'][1]['text']), 200)
            self.assertEqual(board['missing_text_ids'], [])

    def test_exact_id_missing_and_duplicate_are_not_guessed(self):
        with self.assertRaises(ValueError): inspect_information(1, SimpleNamespace(rows=lambda *args: []))
        with self.assertRaises(ValueError): inspect_information(True, self.db)
        with self.assertRaises(ValueError):
            inspect_information(1, SimpleNamespace(rows=lambda *args: [{'Id': 1}, {'Id': 1}]))

    def test_missing_text_preserved(self):
        board = inspect_information(103000006, SimpleNamespace(rows=self.db.rows, texts={}))
        self.assertEqual(len(board['missing_text_ids']), 2)
        self.assertIsNone(board['texts'][1]['raw_text'])
