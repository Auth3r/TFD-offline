import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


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
