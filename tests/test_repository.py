import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("member_checker", ROOT / "tools/check-repository.py")
CHECK = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(CHECK)


class RepositoryChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = json.loads((ROOT / "repository-files.json").read_text(encoding="utf-8"))
        cls.blobs = {name: (ROOT / name).read_bytes() for name in cls.policy["files"]}

    def test_actual_member_cohort(self):
        self.assertEqual(CHECK.validate(self.blobs, self.policy), [])

    def test_database_bytes_cannot_hide_as_code(self):
        blobs = dict(self.blobs); blobs["backend/protocol.py"] = b"SQLite format 3\0synthetic only"
        self.assertTrue(any("database or personal save" in item for item in CHECK.validate(blobs, self.policy)))

    def test_secret_shape_rejected_without_printing_it(self):
        self.assertTrue(CHECK.privacy("fixture.py", ("ghp_" + "x" * 36).encode()))

    def test_private_paths_and_unknown_executable_rejected(self):
        for name in ("data/member.sqlite3", "config/runtime.local.xml", "../escape.py", "app/bin/unknown.exe", "logs/event.jsonl"):
            self.assertFalse(CHECK.allowed(name, self.policy))

    def test_backend_change_requires_real_source_reseal(self):
        blobs = dict(self.blobs); blobs["backend/protocol.py"] += b"\n"
        self.assertTrue(any("Frozen backend bytes differ" in item for item in CHECK.validate(blobs, self.policy)))

    def test_missing_resources_cannot_be_hidden_by_empty_roster(self):
        blobs = dict(self.blobs); external = json.loads(blobs["backend/external-assets.json"]); external["files"] = []
        blobs["backend/external-assets.json"] = json.dumps(external).encode()
        self.assertTrue(any("Unaccounted backend resource" in item for item in CHECK.validate(blobs, self.policy)))


if __name__ == "__main__": unittest.main()
