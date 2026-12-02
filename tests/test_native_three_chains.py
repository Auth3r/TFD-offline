"""Execute actual shipped JS; native APIs are inert substitutes, never gameplay."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class NativeThreeChains(unittest.TestCase):
    def test_real_sqlite_slot_bundles(self):
        if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required; actual purchase cases not executed')
        directory=ROOT/'.repo-review/temp';directory.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            report=Path(work)/'purchase-results.json'
            result=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tests/verify_shop_slots_sqlite.py'),
                                   '--backend',str(ROOT/'backend'),'--assets',str(ROOT/'backend'),'--out',str(report)],
                                  cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=90)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            actual=json.loads(report.read_bytes());self.assertTrue(actual['passed'])
            self.assertEqual(actual['failures'],0);self.assertEqual(actual['errors'],0)
            self.assertTrue(actual['actual_sqlite']);self.assertFalse(actual['native_game_started'])

    def test_actual_js_control_flow(self):
        node=shutil.which('node')
        if not node: raise unittest.SkipTest('node unavailable; native JS checks not executed')
        scripts={
            'verify_mission_bridge.js':'launcher_mission_bridge.js',
            'verify_inventory_bridge.js':'launcher_inventory_bridge.js',
            'verify_cosmetic_bridge.js':'launcher_inventory_bridge.js',
            'verify_v61_inventory_bridge.js':'launcher_inventory_bridge.js',
            'verify_vehicle_and_guard.js':'launcher_inventory_bridge.js',
            'verify_fortress_bridge.js':'launcher_fortress_bridge.js',
            'verify_fortress_core_bridge.js':'launcher_fortress_core_bridge.js',
            'verify_native_entry_gate.js':'launcher_bridge.js',
            'verify_shop_owned_gate.js':'launcher_shop_bridge.js',
        }
        for script,bridge in scripts.items():
            with self.subTest(script=script):
                result=subprocess.run([node,str(ROOT/'tests'/script),str(ROOT/'backend/tools') if 'fortress' in script else str(ROOT/'backend/tools'/bridge)],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                report=json.loads(result.stdout)
                self.assertTrue(report.get('passed',report.get('ok',False)),result.stdout)
                print(script+': '+result.stdout.strip(),flush=True)

if __name__=='__main__':unittest.main()
