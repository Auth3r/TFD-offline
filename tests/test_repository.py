import importlib.util
import hashlib
import json
from pathlib import Path
import re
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
        components = json.loads(self.blobs["member-components.json"])
        components["backend"]["textSignatureCount"] += 1
        blobs = dict(self.blobs); blobs["member-components.json"] = json.dumps(components).encode()
        self.assertTrue(any("Native code-signature count differs" in item for item in CHECK.validate(blobs, self.policy)))

    def test_database_bytes_cannot_hide_as_code(self):
        blobs = dict(self.blobs); blobs["backend/protocol.py"] = b"SQLite format 3\0synthetic only"
        self.assertTrue(any("database or personal save" in item for item in CHECK.validate(blobs, self.policy)))

    def test_release_channel_matches_preview_suffix(self):
        for version, channel in (("0.3.0-preview.4", "stable"), ("0.3.0", "test")):
            with self.subTest(version=version, channel=channel):
                blobs = dict(self.blobs)
                release = blobs["updates/ReleaseIdentity.cs"].decode("utf-8")
                for field, value in (("Version", version), ("Channel", channel)):
                    release = re.sub(r'(const string ' + field + r'\s*=\s*")[^"]*', lambda match: match[1] + value, release)
                blobs["updates/ReleaseIdentity.cs"] = release.encode()
                components = json.loads(blobs["member-components.json"])
                components["release"].update(Version=version, Channel=channel)
                blobs["member-components.json"] = json.dumps(components).encode()
                blobs["CHANGELOG.md"] = ("## " + version + " - 2026-12-01\n").encode()
                self.assertEqual(CHECK.validate(blobs, self.policy),
                                 ["Release version/channel must use stable x.y.z or test x.y.z-preview.N"])

    def test_current_release_requires_changelog_entry(self):
        blobs = dict(self.blobs)
        blobs["CHANGELOG.md"] = b"# Changelog\n\n## 0.0.0 - 2020-01-01\n"
        self.assertEqual(CHECK.validate(blobs, self.policy), ["Current release missing from CHANGELOG.md"])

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

    def coherent_native_change(self, mutate):
        # Keep the source/adapter locks coherent so a missing native proof is
        # rejected by its precise profile gate rather than an unrelated hash.
        blobs = dict(self.blobs)
        native = json.loads(blobs["backend/assets/native-entry-manifest.json"])
        components = json.loads(blobs["member-components.json"])
        mutate(native, components)
        blobs["backend/assets/native-entry-manifest.json"] = json.dumps(native).encode()
        source = json.loads(blobs["backend/source-manifest.json"])
        for entry in source["files"]:
            if entry["relative"] == "assets/native-entry-manifest.json":
                entry["sha256"] = hashlib.sha256(blobs["backend/assets/native-entry-manifest.json"]).hexdigest()
        pairs = sorted((entry["relative"], entry["sha256"]) for entry in source["files"])
        identity = hashlib.sha256(json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        source["final_source_identity_sha256"] = identity
        components["backend"]["sourceIdentity"] = identity
        blobs["backend/source-manifest.json"] = json.dumps(source).encode()
        blobs["member-components.json"] = json.dumps(components).encode()
        external = json.loads(blobs["backend/external-assets.json"])
        external["source_identity_sha256"] = identity
        blobs["backend/external-assets.json"] = json.dumps(external).encode()
        adapter = blobs["adapter/python_desktop_adapter.py"].decode("utf-8-sig")
        blobs["adapter/python_desktop_adapter.py"] = re.sub(r'^SOURCE_ID\s*=\s*"[0-9a-f]{64}"', 'SOURCE_ID = "' + identity + '"', adapter, flags=re.M).encode()
        return blobs

    def test_each_mode_entry_is_required_even_with_total_141(self):
        for index in (0, 1):
            with self.subTest(missing_entry=index):
                def mutate(native, components):
                    native["signature_contract"]["wallcrasher_mode_entry_signatures"].pop(index)
                errors = CHECK.validate(self.coherent_native_change(mutate), self.policy)
                self.assertEqual(errors, ["Native Wallcrasher mode entry signature profile differs"])

    def test_mode_entry_prefix_cannot_be_replaced(self):
        def mutate(native, components):
            native["signature_contract"]["wallcrasher_mode_entry_signatures"][0]["prefix16"] = "00" * 16
        self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy), ["Native Wallcrasher mode entry signature profile differs"])

    def test_each_activity_query_prefix_is_required_after_coherent_reseal(self):
        for index in range(10):
            with self.subTest(missing_prefix=index):
                def mutate(native, components):
                    native["signature_contract"]["activity_query_entry_signatures"].pop(index)
                self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy), ["Native activity query entry signature profile differs"])

    def test_wrong_or_duplicate_activity_prefix_is_rejected_after_coherent_reseal(self):
        for index in range(10):
            with self.subTest(wrong_prefix=index):
                def mutate(native, components):
                    native["signature_contract"]["activity_query_entry_signatures"][index]["prefix16"] = "00" * 16
                self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy), ["Native activity query entry signature profile differs"])
        def duplicate(native, components):
            entries = native["signature_contract"]["activity_query_entry_signatures"]
            entries[-1] = entries[0]
        self.assertEqual(CHECK.validate(self.coherent_native_change(duplicate), self.policy), ["Native activity query entry signature profile differs"])

    def test_each_activity_service_slot_is_required_after_coherent_reseal(self):
        for index in range(16):
            with self.subTest(missing_slot=index):
                def mutate(native, components):
                    native["signature_contract"]["activity_service_vtable_slots"].pop(index)
                self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy), ["Native activity service vtable profile differs"])

    def test_wrong_or_duplicate_activity_slot_is_rejected_after_coherent_reseal(self):
        for field in ("vtable_rva", "offset", "target_rva"):
            for index in range(16):
                with self.subTest(wrong_slot=index, field=field):
                    def mutate(native, components):
                        native["signature_contract"]["activity_service_vtable_slots"][index][field] += 8
                    self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy), ["Native activity service vtable profile differs"])
        def duplicate(native, components):
            slots = native["signature_contract"]["activity_service_vtable_slots"]
            slots[-1] = slots[0]
        self.assertEqual(CHECK.validate(self.coherent_native_change(duplicate), self.policy), ["Native activity service vtable profile differs"])

    def test_mode_cannot_be_omitted_from_coherent_module_roster(self):
        def mutate(native, components):
            mode = "tools/launcher_wallcrasher_mode_bridge.js"
            native["enabled_modules"] = [row for row in native["enabled_modules"] if row["relative"] != mode]
            native["load_order"].remove(mode)
            native["disabled_modules"].append(mode)
            components["backend"]["enabledNativeModules"] = 16
            components["backend"]["nativeLoadOrder"] = list(native["load_order"])
        self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy), ["Native exact module roster/load order differs"])

    def test_each_instance_completion_prefix_is_required_after_coherent_reseal(self):
        for index in range(20):
            with self.subTest(missing_prefix=index):
                def mutate(native, components):
                    native["signature_contract"]["endgame_entry_signatures"].pop(index)
                self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                                 ["Native instance completion entry signature profile differs"])

    def test_wrong_duplicate_or_count_only_instance_prefixes_are_rejected(self):
        for index in range(20):
            with self.subTest(wrong_prefix=index):
                def mutate(native, components):
                    native["signature_contract"]["endgame_entry_signatures"][index]["prefix16"] = "00" * 16
                self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                                 ["Native instance completion entry signature profile differs"])
        for defect in ("duplicate", "count"):
            def mutate(native, components):
                contract = native["signature_contract"]
                if defect == "count": contract["required_endgame_code_entries"] = 19
                else: contract["endgame_entry_signatures"][-1] = contract["endgame_entry_signatures"][0]
            self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                             ["Native instance completion entry signature profile differs"])

    def test_instance_service_and_delegate_slots_are_required_after_coherent_reseal(self):
        for index in range(20):
            for defect in ("missing", "vtable_rva", "offset", "target_rva"):
                with self.subTest(slot=index, defect=defect):
                    def mutate(native, components):
                        rows = native["signature_contract"]["endgame_vtable_slots"]
                        if defect == "missing": rows.pop(index)
                        else: rows[index][defect] += 8
                    self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                                     ["Native instance completion vtable profile differs"])
        for defect in ("duplicate", "count"):
            def mutate(native, components):
                contract = native["signature_contract"]
                if defect == "count": contract["required_endgame_vtable_slots"] = 19
                else: contract["endgame_vtable_slots"][-1] = contract["endgame_vtable_slots"][0]
            self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                             ["Native instance completion vtable profile differs"])

    def test_vessel_and_world_difficulty_modules_cannot_be_omitted(self):
        for relative in ("tools/launcher_void_vessel_bridge.js", "tools/launcher_difficulty_bridge.js"):
            with self.subTest(module=relative):
                def mutate(native, components):
                    native["enabled_modules"] = [row for row in native["enabled_modules"] if row["relative"] != relative]
                    native["load_order"].remove(relative)
                    native["disabled_modules"].append(relative)
                    components["backend"]["enabledNativeModules"] = 16
                    components["backend"]["nativeLoadOrder"] = list(native["load_order"])
                self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                                 ["Native exact module roster/load order differs"])

    def test_relogin_prefixes_reject_missing_changed_duplicate_or_count_only_after_reseal(self):
        for index in range(12):
            for defect in ("missing", "prefix"):
                with self.subTest(entry=index, defect=defect):
                    def mutate(native, components):
                        rows = native["signature_contract"]["erosion_relogin_entry_signatures"]
                        if defect == "missing": rows.pop(index)
                        else: rows[index]["prefix16"] = "00" * 16
                    self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                                     ["Native erosion relogin entry signature profile differs"])
        for defect in ("duplicate", "count"):
            def mutate(native, components):
                contract = native["signature_contract"]
                if defect == "count": contract["required_erosion_relogin_code_entries"] = 11
                else: contract["erosion_relogin_entry_signatures"][-1] = contract["erosion_relogin_entry_signatures"][0]
            self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                             ["Native erosion relogin entry signature profile differs"])

    def test_relogin_service_slots_reject_missing_changed_duplicate_or_count_only_after_reseal(self):
        for index in range(2):
            for defect in ("missing", "vtable_rva", "offset", "target_rva"):
                with self.subTest(entry=index, defect=defect):
                    def mutate(native, components):
                        rows = native["signature_contract"]["erosion_relogin_vtable_slots"]
                        if defect == "missing": rows.pop(index)
                        else: rows[index][defect] += 8
                    self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                                     ["Native erosion relogin vtable profile differs"])
        for defect in ("duplicate", "count"):
            def mutate(native, components):
                contract = native["signature_contract"]
                if defect == "count": contract["required_erosion_relogin_vtable_slots"] = 1
                else: contract["erosion_relogin_vtable_slots"][-1] = contract["erosion_relogin_vtable_slots"][0]
            self.assertEqual(CHECK.validate(self.coherent_native_change(mutate), self.policy),
                             ["Native erosion relogin vtable profile differs"])


if __name__ == "__main__": unittest.main()
