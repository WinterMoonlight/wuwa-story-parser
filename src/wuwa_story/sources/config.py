"""One ConfigDB snapshot per run. Importing this module performs no I/O."""
from collections import defaultdict
from contextlib import closing
from functools import cached_property
from hashlib import sha256
from pathlib import Path
import sqlite3

from .binary import Buffer
from .localization import load_texts, MAIN
from .speakers import SpeakerResolver


class ConfigDB:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self._tables = {}
        self._files = {}
        self.require(MAIN, "db_speaker.db", "zh-Hans/lang_speaker.db")
        self.texts, self.text_files, self.redirects = load_texts(self.root, self.rows)
        self.speakers = SpeakerResolver.from_rows(self.rows, self.texts)

    def require(self, *files):
        missing = [name for name in files if not self.has(name)]
        if missing:
            raise ValueError(f"ConfigDB 缺少 {', '.join(missing)}（目录 {self.root}）")

    def has(self, name):
        return (self.root / name).is_file()

    def rows(self, name, table):
        key = name, table
        if key not in self._tables:
            self.require(name)
            self._files[name] = None
            uri = (self.root / name).as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                db.row_factory = sqlite3.Row
                quoted = table.replace('"', '""')
                rows = [dict(row) for row in db.execute(f'SELECT * FROM "{quoted}"')]
                # Large localizations are already indexed by load_texts.
                if name.startswith("zh-Hans/"):
                    return rows
                self._tables[key] = rows
        return self._tables[key]

    def hashes(self):
        # Stable manifest order, independent of the order individual tasks access data.
        files = self._files
        preferred = [*self.text_files, "db_speaker.db", "zh-Hans/lang_speaker.db",
                     "db_QuestTree.db", "db_quest_chapter.db", "db_infodisplay.db",
                     "db_confirmbox.db", "db_WriteLetter.db", "db_PhoneMsg.db", "db_cgVedio.db"]
        ordered = dict.fromkeys([*preferred, *files])
        return {name: sha256((self.root / name).read_bytes()).hexdigest()
                for name in ordered if name in files}

    @cached_property
    def captions(self):
        result = defaultdict(list)
        if self.has("db_cgVedio.db"):
            for row in self.rows("db_cgVedio.db", "videocaption"):
                result[row["CgName"]].append(row)
        return result

    @cached_property
    def messages(self):
        if not self.has("db_PhoneMsg.db"):
            return {}
        return {row["Id"]: Buffer(row["BinData"]).root().strings(2)
                for row in self.rows("db_PhoneMsg.db", "shortmessage")}

    def chapters(self):
        for row in self.rows("db_quest_chapter.db", "questchapter"):
            table = Buffer(row["BinData"]).root()
            keys = [table.text(i) for i in range(1, 5)]
            yield row["Id"], [self.texts.get(key, key) for key in keys]

    def chapter_tree(self):
        for row in self.rows("db_QuestTree.db", "questtreenode"):
            table = Buffer(row["BinData"]).root()
            yield row["Id"], table.integers(2), table.number(10), table.integers(9)
