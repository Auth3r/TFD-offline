import hashlib
from contextlib import closing
import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("member_legacy_import", ROOT / "legacy_import.py")
IMPORTER = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(IMPORTER)


def fingerprints(directory):
    return {path.name: (path.stat().st_size, path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest()) for path in directory.iterdir() if path.is_file()}


@unittest.skipUnless(os.name == "nt", "The shipped raw source lock uses Windows sharing semantics.")
class LegacyWal(unittest.TestCase):
    def setUp(self):
        directory = ROOT / ".repo-review/temp"; directory.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="wal-", dir=directory)
        self.fixture = Path(self.temporary.name); self.source = self.fixture / "source"; self.source.mkdir()
        self.database = self.source / "characters.sqlite3"
        self.original_root = IMPORTER.ROOT; IMPORTER.ROOT = self.fixture

    def tearDown(self):
        IMPORTER.ROOT = self.original_root; self.temporary.cleanup()

    def seed(self):
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("CREATE TABLE fixture(value INTEGER)"); db.execute("INSERT INTO fixture VALUES(1)"); db.commit()

    def test_stale_zero_wal_and_locks_preserve_source(self):
        self.seed(); Path(str(self.database) + "-wal").write_bytes(b""); Path(str(self.database) + "-shm").write_bytes(b"\0" * 32768)
        (self.source / "launcher.lock").write_bytes(b"0")
        before = fingerprints(self.source)
        target = self.fixture / "copy.sqlite3"; IMPORTER.backup(self.database, target)
        with closing(sqlite3.connect(target)) as db: self.assertEqual(db.execute("SELECT value FROM fixture").fetchall(), [(1,)])
        self.assertEqual(fingerprints(self.source), before)

    def test_committed_wal_is_applied_in_private_copy(self):
        self.seed(); active = sqlite3.connect(self.database)
        active.execute("PRAGMA journal_mode=WAL"); active.execute("PRAGMA wal_autocheckpoint=0"); active.execute("INSERT INTO fixture VALUES(2)"); active.commit()
        # Hold bytes in an independently owned source, then close the writer.
        snapshot = {suffix: Path(str(self.database) + suffix).read_bytes() for suffix in ("", "-wal", "-shm")}
        active.close()
        for suffix, data in snapshot.items(): Path(str(self.database) + suffix).write_bytes(data)
        before = fingerprints(self.source); target = self.fixture / "copy.sqlite3"; IMPORTER.backup(self.database, target)
        with closing(sqlite3.connect(target)) as db: self.assertEqual(db.execute("SELECT value FROM fixture ORDER BY value").fetchall(), [(1,), (2,)])
        self.assertEqual(fingerprints(self.source), before)

    def test_real_active_sqlite_writer_rejected(self):
        self.seed(); db = sqlite3.connect(self.database); db.execute("BEGIN IMMEDIATE"); db.execute("INSERT INTO fixture VALUES(2)")
        try:
            with self.assertRaises(ValueError): IMPORTER.backup(self.database, self.fixture / "copy.sqlite3")
        finally: db.rollback(); db.close()


if __name__ == "__main__": unittest.main()
