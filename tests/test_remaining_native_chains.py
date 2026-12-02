"""Run the real offline bridge code and SQL, never a native/game acceptance test."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BACKEND=ROOT/'backend'

class RemainingNativeChains(unittest.TestCase):
    def node(self,script,*arguments):
        node=shutil.which('node')
        if not node:raise unittest.SkipTest('node unavailable; actual native-JS control flow not executed')
        run=subprocess.run([node,str(ROOT/'tests'/script),*map(str,arguments)],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=40)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        report=json.loads(run.stdout);self.assertTrue(report['passed'],run.stdout)
        print(script+': '+run.stdout.strip(),flush=True)
        return report

    def sql(self,script):
        if not (BACKEND/'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required; real SQLite checks not executed')
        temporary=ROOT/'.repo-review/temp';temporary.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary) as work:
            report=Path(work)/'result.json'
            run=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tests'/script),'--backend',str(BACKEND),'--assets',str(BACKEND),'--out',str(report)],
                               cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=100)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            actual=json.loads(report.read_bytes());self.assertTrue(actual['passed'],run.stdout+run.stderr)
            print(script+': '+run.stdout.strip(),flush=True)
            return actual

    def test_actual_cosmetic_helper_javascript(self):
        self.node('verify_cosmetic_helpers.js','--name_display',BACKEND/'tools/launcher_name_display_bridge.js',
                  '--wheel',BACKEND/'tools/launcher_wheel_bridge.js','--weapon_paint',BACKEND/'tools/launcher_weapon_paint_bridge.js')

    def test_actual_character_helper_javascript(self):
        for name in ('luna','monet','outpost_marker'):
            with self.subTest(bridge=name):self.node('verify_'+name+'_bridge.js',BACKEND/('tools/launcher_'+name+'_bridge.js'))

    def test_real_cosmetic_sqlite(self):
        self.sql('verify_cosmetic_sqlite.py')

    def test_actual_period_and_recommendation_javascript(self):
        self.node('verify_period_rewards_bridge.js',BACKEND/'tools/launcher_period_rewards_bridge.js')
        self.node('verify_recommendation_preview.js',BACKEND/'tools/launcher_gameplay_observer.js')

    def test_actual_rotation_shop_javascript_with_real_catalog(self):
        if not (BACKEND/'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required; actual ETA catalog checks not executed')
        temporary=ROOT/'.repo-review/temp';temporary.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary) as work:
            catalog=Path(work)/'actual-eta-catalog.json'
            run=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tests/test_scheduled_rotation_shop.py'),
                                '--assets',str(BACKEND),'--emit-catalog',str(catalog)],
                               cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=40)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            self.node('verify_rotation_shop_bridge.js',BACKEND/'tools/launcher_rotation_shop_bridge.js',catalog)

if __name__=='__main__':unittest.main()
