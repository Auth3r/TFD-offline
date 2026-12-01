"""Real JS control-flow checks with inert native substitutes, never a game test.

The public0.3.2 Git blobs provide the red controls without shipping another
copy of old source. No catalog, SQLite, Frida or frontend is needed.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
BASE = '3dace1e32f2ba84ce502d07f75b1c7ec4327e657'
OLD = {
    'launcher_difficulty_bridge.js': '6e253c2ae95132e88128819442f1e02018bbd33d5c9afde035f77e201bb6d699',
    'launcher_session_bridge.js': 'a60d9e511f3170e717d5d7fe2e92777ac5466af5330422505b0298c963cd9fa8',
}


class NativeDifficultyAndErosionBootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which('node')
        if not cls.node:
            raise unittest.SkipTest('node unavailable: actual native-JS regression NOT executed')
        temporary = ROOT / '.repo-review/temp'
        temporary.mkdir(parents=True, exist_ok=True)
        if not temporary.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError('Owned regression temporary directory escaped this checkout')
        cls.temporary = tempfile.TemporaryDirectory(prefix='native-regression-', dir=temporary)
        cls.old_root = Path(cls.temporary.name)
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.reports = ROOT / '.repo-review' / ('native-regression-' + uuid.uuid4().hex[:12])
        cls.reports.mkdir(exist_ok=False)

    def run_js(self, mode, source, part):
        script = ROOT / 'tests/native_difficulty_erosion_regression.cjs'
        result = subprocess.run(
            [self.node, str(script), mode, str(source / 'launcher_difficulty_bridge.js'),
             str(source / 'launcher_session_bridge.js'), part],
            cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace', timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        try:
            report = json.loads(result.stdout)
        except ValueError:
            self.fail('Actual JS regression did not produce JSON: ' + result.stdout + result.stderr)
        report['node_executable'] = self.node
        report['node_script_sha256'] = hashlib.sha256(script.read_bytes()).hexdigest()
        destination = self.reports / (mode + '-' + part + '.json')
        destination.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print('native-regression ' + mode + '/' + part + ': ' + str(len(report['tests']))
              + ' actual JS checks; evidence=' + str(destination), flush=True)
        failures = [row for row in report['tests'] if not row['passed']]
        self.assertEqual(result.returncode, 0, json.dumps(failures, indent=2) + result.stderr)
        self.assertTrue(report['passed'])
        self.assertTrue(report['native_functions_and_cache_writes_simulated'])
        self.assertFalse(report['game_started'])
        return report

    def test_original_public032_scripts_fail_the_two_new_contracts(self):
        git = shutil.which('git')
        if not git:
            self.skipTest('git unavailable: original0.3.2 red control NOT executed; current JS tests remain separate')
        for name, expected in OLD.items():
            result = subprocess.run(
                [git, 'show', BASE + ':backend/tools/' + name], cwd=ROOT,
                capture_output=True, timeout=15,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            if result.returncode:
                self.skipTest('Public0.3.2 Git blob unavailable: old red control NOT executed: ' + name)
            self.assertEqual(hashlib.sha256(result.stdout).hexdigest(), expected)
            (self.old_root / name).write_bytes(result.stdout)
        report = self.run_js('baseline', self.old_root, 'all')
        self.assertEqual(len(report['contracts']), 2)
        self.assertFalse(report['old_product_contract_passed'])
        self.assertTrue(all(not value['satisfied'] for value in report['contracts']))
        self.assertEqual(report['contracts'][0]['actual'],
                         dict(service=1, instance=1, field=1, Gmap=1))
        self.assertEqual(report['contracts'][1]['actual'], [])

    def test_current_difficulty_keeps_field_service_instance_cache_and_G_map_separate(self):
        report = self.run_js('candidate', ROOT / 'backend/tools', 'difficulty')
        self.assertEqual(report['contracts'][0]['actual'],
                         dict(service=2, instance=1, field=2, Gmap=2))
        self.assertTrue(report['contracts'][0]['satisfied'])

    def test_current_cold_erosion_queries_and_cache_lifecycle_without_menu_click(self):
        report = self.run_js('candidate', ROOT / 'backend/tools', 'erosion')
        self.assertEqual(report['contracts'][0]['actual'], [1, 2])
        self.assertTrue(report['contracts'][0]['satisfied'])


if __name__ == '__main__':
    unittest.main()
