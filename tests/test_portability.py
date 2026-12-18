import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class ExternalResourceTests(unittest.TestCase):
    backend = ROOT / 'backend'

    def bind(self, directory, overrides=None, source=None):
        # Exercise the actual environment opt-in without reloading other tests'
        # app_paths module. Manifest counterexamples exist only in memory.
        read = Path.read_bytes
        def read_bytes(path):
            if overrides and path in overrides:
                return json.dumps(overrides[path]).encode()
            return read(path)

        with patch.dict(os.environ, TFD_OFFLINE_RESOURCE_ROOT=str(directory)), \
             patch.object(sys, 'path', [str(self.backend), *sys.path]), \
             patch.object(Path, 'read_bytes', read_bytes):
            return runpy.run_path(str((source or self.backend) / 'app_paths.py'))

    def test_complete_reviewed_root(self):
        external = self.backend / 'external-assets.json'
        rows = json.loads(external.read_bytes())['files']
        if not all((ROOT / row['path']).is_file() for row in rows):
            self.skipTest('Reviewed runtime assets unavailable')
        # Put just the source entry and its small, unchanged identity documents
        # in an isolated checkout. No runtime resource is copied or linked.
        parent = ROOT / '.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            project = Path(folder)
            for rel in ('backend/app_paths.py', 'backend/source-manifest.json',
                        'backend/external-assets.json', 'member-components.json',
                        'repository-files.json', 'adapter/python_desktop_adapter.py'):
                (project / rel).parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / rel, project / rel)
            mod = self.bind(self.backend, source=project / 'backend')
            self.assertNotEqual(mod['RESOURCE_DIR'], mod['SOURCE_DIR'])
            self.assertEqual(mod['resource_text']('assets/feedback-20261107.json'),
                             (self.backend / 'assets/feedback-20261107.json').read_text(encoding='utf8'))
        binding = mod['RESOURCE_BINDING']
        self.assertTrue(binding['read_only'])
        self.assertEqual(mod['RESOURCE_DIR'], self.backend)
        self.assertEqual(mod['EXTERNAL_RESOURCE_FILES'], {r['path'].split('/', 1)[1] for r in rows})
        self.assertEqual(binding['external_manifest_sha256'], hashlib.sha256(external.read_bytes()).hexdigest())
        self.assertEqual(len(binding['members']), 21)

    def test_same_length_corrupt_resource_is_rejected(self):
        first = json.loads((self.backend / 'external-assets.json').read_bytes())['files'][0]
        parent = ROOT / '.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            bad = Path(folder) / first['path'].split('/', 1)[1]
            bad.parent.mkdir(parents=True)
            bad.write_bytes(bytes(first['bytes']))
            with self.assertRaisesRegex(ValueError, 'resource SHA256 differs'):
                self.bind(folder)

    def test_forged_manifest_and_matching_identity_labels_rejected(self):
        source = self.backend / 'source-manifest.json'
        external = self.backend / 'external-assets.json'
        doc = json.loads(external.read_bytes())
        doc['files'][0]['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'roster'):
            self.bind(self.backend, {external: doc})
        manifest = json.loads(source.read_bytes())
        name = doc['files'][0]['path'].split('/', 1)[1]
        next(r for r in manifest['files'] if r['relative'] == name)['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'identity'):
            self.bind(self.backend, {source: manifest, external: doc})
        pairs = sorted((r['relative'], r['sha256']) for r in manifest['files'])
        identity = hashlib.sha256(json.dumps(pairs, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        manifest['final_source_identity_sha256'] = doc['source_identity_sha256'] = identity
        with self.assertRaisesRegex(ValueError, 'identity'):
            self.bind(self.backend, {source: manifest, external: doc})

    def test_relative_root_rejected(self):
        with self.assertRaisesRegex(ValueError, 'absolute'):
            self.bind('assets')

    def test_roster_cannot_replace_resource_with_local_contract(self):
        external = self.backend / 'external-assets.json'
        doc = json.loads(external.read_bytes())
        contract = self.backend / 'assets/matching-schemas.json'
        raw = contract.read_bytes()
        doc['files'][0] = dict(path=contract.relative_to(ROOT).as_posix(), bytes=len(raw),
                               sha256=hashlib.sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, 'roster'):
            self.bind(self.backend, {external: doc})

    def test_component_pin_and_target_are_independent_checks(self):
        path = ROOT / 'member-components.json'
        for section, key in (('backend', 'sourceIdentity'), ('release', 'ClientSha256')):
            member = json.loads(path.read_bytes())
            member[section][key] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'identity'):
                self.bind(self.backend, {path: member})


@unittest.skipUnless(os.name == "nt", "The actual WinForms member regression runs on Windows.")
class DeliveredMember(unittest.TestCase):
    def test_missing_configuration_and_inherited_paths_stay_isolated(self):
        components = json.loads((ROOT / "member-components.json").read_text(encoding="utf-8"))
        original = ROOT / components["desktop"]["path"]
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), components["desktop"]["sha256"])
        temporary_root = ROOT / ".repo-review/temp"; temporary_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="member-", dir=temporary_root) as folder:
            fixture = Path(folder); member = fixture / "中文 空格"; binary = member / "app/bin"; binary.mkdir(parents=True)
            shutil.copyfile(original, binary / "GPW.Client.exe")
            shutil.copyfile(ROOT / "app/bin/GPW.Client.exe.config", binary / "GPW.Client.exe.config")
            untouched = fixture / "do-not-use"; untouched.mkdir(); sentinel = untouched / "sentinel.txt"; sentinel.write_text("owned synthetic fixture", encoding="ascii")
            before = (sentinel.read_bytes(), sentinel.stat().st_mtime_ns)
            env = dict(os.environ)
            for key in ("GPW_RUNS_ROOT", "GPW_ACCOUNT_SAVE_PATH", "GPW_CLIENT_PATH", "GPW_CORE_PATH", "GPW_FACADE_PATH", "GPW_PYTHON_PATH"):
                env[key] = str(untouched / "not-a-real-component")
            result = member / "logs/paths.xml"
            subprocess.run([str(binary / "GPW.Client.exe"), "--paths-check", str(result)], check=True, timeout=20, env=env)
            paths = {child.tag: child.text for child in ET.parse(result).getroot()}
            self.assertEqual(Path(paths["Runs"]), member / "logs/runs")
            self.assertEqual(Path(paths["DesktopData"]), member / "data/desktop")
            self.assertEqual(Path(paths["AccountDatabase"]), member / "data/unused-rust-account.sqlite3")
            self.assertEqual(Path(paths["Client"]), member / "game/M1-Win64-Shipping.exe")
            probe = binary / "TFD.MemberProbe.exe"
            compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
            subprocess.run([str(compiler), "/nologo", "/target:exe", "/platform:x64", "/warnaserror+", "/codepage:65001", "/reference:System.dll,System.Core.dll,System.Drawing.dll,System.Windows.Forms.dll", "/out:" + str(probe), str(ROOT / "tests/MemberProbe.cs"), str(ROOT / "updates/AssemblyTarget.cs")], check=True, timeout=30)
            subprocess.run([str(probe), str(binary / "GPW.Client.exe"), str(member / "data/probe"), str(ROOT / "updater/TFD.Updater.exe")], check=True, timeout=30, env=env)
            self.assertEqual((sentinel.read_bytes(), sentinel.stat().st_mtime_ns), before)
            self.assertEqual({item.name for item in untouched.iterdir()}, {"sentinel.txt"})
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), components["desktop"]["sha256"])


if __name__ == "__main__": unittest.main()
