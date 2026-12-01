"""Validate the exact public source cohort without opening databases or launching a game."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
EXES = {"app/bin/GPW.Client.exe", "updater/TFD.Updater.exe"}
NATIVE_SCOPE = "773919-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin"
NATIVE_MODULES = {"tools/launcher_" + name + ".js" for name in (
    "exception_observer", "event_router", "bridge", "title_creation_bridge", "progress_bridge", "selection_bridge",
    "boundary_bridge", "field_boss_bridge", "wallcrasher_mode_bridge", "field_loot_bridge", "instance_bridge",
    "instance_query_bridge", "session_bridge", "difficulty_bridge", "void_vessel_bridge", "shop_bridge", "world_observer")}
MODE_ENTRY_SIGNATURES = {"0x44fc046": "488d55c0488bcee87edaffff41c68588", "0x79b9680": "48894c24085355565741574883ec3048"}
ACTIVITY_QUERY_SIGNATURES = {
    0x1a5b190: "488b42204533c04885c0410f95c04c03",
    0x44f6990: "40554881eca0000000488be9e8ff6306",
    0x3705300: "48895c24084889742410574883ec4033",
    0x44f6d50: "48895c2408574883ec20488bda488bf9",
    0x33edaf0: "488b42204533c04885c0410f95c04c03",
    0x44f7550: "40554881eca0000000488be9e83f5806",
    0x3705910: "48895c24084889742410574883ec4033",
    0x44f7950: "48895c2420574883ec60488b05c7af16",
    0x44f7500: "40574883ec20488bf9e892580600488b",
    0x40e2000: "48895c24084889742410574883ec2048",
}
ACTIVITY_SERVICE_SLOTS = {
    (0x9b70a80, 0, 0x37055b0), (0x9b70a80, 8, 0x1125450),
    (0x9b70a80, 16, 0x52d35c0), (0x9b70a80, 24, 0x18eb9e0),
    (0x9b70a80, 32, 0x113e8a0), (0x9b70a80, 40, 0x52d8ec0),
    (0x9b70a80, 48, 0x52d8ee0), (0x9b70a80, 56, 0x1125450),
    (0x9b6f640, 0, 0x3705c50), (0x9b6f640, 8, 0x1125450),
    (0x9b6f640, 16, 0x52d35c0), (0x9b6f640, 24, 0x18eb9e0),
    (0x9b6f640, 32, 0x113e8a0), (0x9b6f640, 40, 0x52d8ec0),
    (0x9b6f640, 48, 0x52d8ee0), (0x9b6f640, 56, 0x1125450),
}
ENDGAME_SIGNATURES = {
    0x4567fa0: "4c8bdc41564881ecb0000000488b8188",
    0x433cd70: "e92b0affffcccccccccccccccccccccc",
    0x432d7a0: "448b51044c8bda4c8bc94585d20f84a5",
    0x432c980: "48895c24105556574154415541564157",
    0x432d500: "4885c90f848702000048894c24085541",
    0x3d07ae0: "488d0589cc240548894210488d4218f2",
    0x1144420: "488d4108c3cccccccccccccccccccccc",
    0x1144430: "488b0133d248ff6018cccccccccccccc",
    0x1144bb0: "40534883ec20488d0593fbe007488bd9",
    0x36fa570: "488bc4534883ec5048897010488bda48",
    0x44e6840: "48895c24084889742410574883ec2041",
    0x36fa890: "48895c2420574883ec50488974246033",
    0x44e62b0: "48896c24104889742418574883ec2049",
    0x3731210: "488bc44889580848897010574883ec50",
    0x4553950: "488954241048894c24085341554883ec",
    0x422a010: "48895c24104889742418574883ec7048",
    0x422b250: "48895c2420574883ec20488b018bda48",
    0x4229b70: "48895c24104889742418574883ec2048",
    0x7a1a800: "83b908020000007e54488b8100020000",
    0x4e1dea9: "e8c2bc40ff488bcb8b10e888d240ff48",
}
ENDGAME_VTABLE_SLOTS = {
    (0xa1e8b90, 0, 0x3d07ae0),
    (0xa1e8b90, 8, 0x1144420),
    (0xa1e8b90, 16, 0x1144430),
    (0xa1e8b90, 24, 0x1144bb0),
    (0x9b6dd10, 0, 0x36fb970),
    (0x9b6dd10, 8, 0x1125450),
    (0x9b6dd10, 16, 0x52d35c0),
    (0x9b6dd10, 24, 0x18eb9e0),
    (0x9b6dd10, 32, 0x113e8a0),
    (0x9b6dd10, 40, 0x52d8ec0),
    (0x9b6dd10, 48, 0x52d8ee0),
    (0x9b6dd10, 56, 0x1125450),
    (0x9b90cb0, 0, 0x3731620),
    (0x9b90cb0, 8, 0x1125450),
    (0x9b90cb0, 16, 0x52d35c0),
    (0x9b90cb0, 24, 0x18eb9e0),
    (0x9b90cb0, 32, 0x113e8a0),
    (0x9b90cb0, 40, 0x52d8ec0),
    (0x9b90cb0, 48, 0x52d8ee0),
    (0x9b90cb0, 56, 0x1125450),
}
EROSION_RELOGIN_SIGNATURES = {
    0x4337c70: "48895c24084889742410574883ec2048",
    0x4553500: "48895c2408574883ec20488bda488bf9",
    0x4553560: "405541544881ec980000004c8be2488b",
    0x3731380: "48895c24104889742418574883ec2048",
    0x4133110: "8b41304c8bd1440fb60a3b415c743b48",
    0x422b140: "48895c2408574883ec20488b018bda48",
    0x422b320: "ff9018030000488bcee8f25b29008998",
    0x4e1de98: "807b6800751a41b001488d542430488b",
    0x4e161eb: "e8504f41ff498d8f600700008bd3488b",
    0x481e913: "e828c8a0ff488b742438488bd5488bcf",
    0x481f6c5: "e876baa0ff488d4c2440e88c5c90fc48",
    0x4e2f499: "e8a2bc3fff498b4500498bcd488b150c",
}
EROSION_RELOGIN_VTABLE_SLOTS = {
    (0x9b90cb0, 616, 0x52bab30),
    (0x9b90cb0, 800, 0x4553560),
}
PRIVATE_DIRS = {"data", "logs", "cache", "saves", "accounts", "licensing", "profile", "runtime", "artifacts", "outputs", "__pycache__", ".git", ".repo-review"}
DENIED = {".sqlite", ".sqlite3", ".db", ".sav", ".zip", ".7z", ".gz", ".i64", ".id0", ".id1", ".dll", ".pyd", ".pyc", ".pfx", ".pem", ".log", ".jsonl", ".png", ".jpg", ".bmp"}


def git(*args, input=None):
    return subprocess.check_output(["git", *args], input=input, cwd=ROOT, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))


def safe_name(name):
    parts = PurePosixPath(name).parts
    return bool(parts) and not name.startswith("/") and "\\" not in name and ":" not in name and all(part not in {".", "..", ""} for part in parts) and name == "/".join(parts)


def allowed(name, policy):
    if not safe_name(name) or name not in policy["files"]: return False
    path = PurePosixPath(name)
    if any(part.casefold() in PRIVATE_DIRS for part in path.parts): return False
    if path.suffix.lower() in DENIED or name.lower().endswith(("-wal", "-shm", ".local.xml", ".local.cmd", ".local.ps1")): return False
    return path.suffix.lower() != ".exe" or name in EXES


def ignore_text(policy):
    parents = {str(parent) for name in policy["files"] for parent in PurePosixPath(name).parents if str(parent) != "."}
    lines = ["# Generated from repository-files.json; exact source members only.", "/*"]
    for parent in sorted(parents, key=lambda value: (value.count("/"), value)):
        lines.extend(["!/" + parent + "/", "/" + parent + "/*"])
    lines.extend("!/" + name for name in sorted(policy["files"]))
    return "\n".join(lines) + "\n"


def privacy(name, data):
    errors = []
    if data.startswith((b"SQLite format 3\0", b"GVAS")): errors.append("database or personal save bytes")
    if name not in EXES:
        text = data.decode("utf-8-sig", errors="replace")
        patterns = [r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", r"github_pat_[A-Za-z0-9_]{20,}", r"\bgh[pousr]_[A-Za-z0-9]{25,}", r"\bAKIA[A-Z0-9]{16}\b", r'"ticket"\s*:\s*"[A-Za-z0-9_.=-]{24,}"', r"C:(?:\\+|/)+Users(?:\\+|/)+[^\\/\s\"<>%]+(?:\\+|/)"]
        if any(re.search(pattern, text, re.I) for pattern in patterns): errors.append("private key, credential-shaped value or workstation profile")
        if re.search(r"<RSAKeyValue>(?:(?!</RSAKeyValue>).)*<D>[A-Za-z0-9+/=]{20,}</D>", text, re.S): errors.append("RSA private key XML")
    return [name + ": " + error for error in errors]


def decode(blobs, name):
    if name not in blobs: raise ValueError("Required metadata missing: " + name)
    return json.loads(blobs[name].decode("utf-8-sig"))


def validate(blobs, policy):
    errors = []
    names = set(blobs)
    if policy.get("maxFileBytes") != MAX_FILE or policy.get("maxTotalBytes") != MAX_TOTAL or policy.get("trees") != {}: errors.append("Member size or exact-file policy changed")
    files = policy.get("files", [])
    if len(files) != len(set(files)) or len({name.casefold() for name in files}) != len(files): errors.append("Duplicate/case-colliding member path")
    errors.extend("Missing member: " + name for name in sorted(set(files) - names))
    for name, data in blobs.items():
        if not allowed(name, policy): errors.append("Excluded member: " + name)
        if len(data) > MAX_FILE: errors.append("Member exceeds 8MiB: " + name)
        errors.extend(privacy(name, data))
        if name.endswith(".py"):
            try: ast.parse(data.decode("utf-8-sig"), filename=name)
            except (SyntaxError, UnicodeError) as error: errors.append("Python syntax: " + name + " (" + type(error).__name__ + ")")
    if sum(map(len, blobs.values())) > MAX_TOTAL: errors.append("Member tree exceeds 16MiB")
    if blobs.get(".gitignore", b"").decode("utf-8-sig").replace("\r\n", "\n") != ignore_text(policy): errors.append("Regenerate .gitignore with --write-list")
    try:
        components = decode(blobs, "member-components.json")
        if components.get("status") != "ready": errors.append("Final desktop/updater artifact registration is pending")
        actual_exes = {name for name in names if name.endswith(".exe")}
        if actual_exes != EXES: errors.append("Only the registered desktop and updater EXEs may be members")
        for key, expected in (("desktop", "app/bin/GPW.Client.exe"), ("updater", "updater/TFD.Updater.exe")):
            entry = components[key]
            data = blobs.get(expected)
            if entry.get("path") != expected or data is None or len(data) != entry.get("bytes") or hashlib.sha256(data).hexdigest() != entry.get("sha256") or not data.startswith(b"MZ"): errors.append("Registered program identity differs: " + key)
        release_source = blobs["updates/ReleaseIdentity.cs"].decode("utf-8-sig")
        if not re.search(r'TargetFramework\("\.NETFramework,Version=v4\.8"', blobs["updates/AssemblyTarget.cs"].decode("utf-8-sig")): errors.append("Shared managed net48 target declaration missing")
        values = dict(re.findall(r'const string (\w+)\s*=\s*"([^"]*)"', release_source))
        version, channel = values.get("Version", ""), values.get("Channel", "")
        if not ((channel == "stable" and re.fullmatch(r"\d+\.\d+\.\d+", version))
                or (channel == "test" and re.fullmatch(r"\d+\.\d+\.\d+-preview\.[1-9]\d*", version))):
            errors.append("Release version/channel must use stable x.y.z or test x.y.z-preview.N")
        changelog = blobs.get("CHANGELOG.md", b"").decode("utf-8-sig")
        if not re.search(r"^##\s+\[?" + re.escape(version) + r"\]?(?:\s|$)", changelog, re.M):
            errors.append("Current release missing from CHANGELOG.md")
        for field in ("Version", "Build", "FileVersion", "AssemblyVersion", "Channel", "ClientRevision", "SteamBuild", "ClientSha256"):
            if components["release"].get(field) != values.get(field): errors.append("Release identity differs: " + field)
        manifest = decode(blobs, "backend/source-manifest.json")
        pairs = [(entry["relative"], entry["sha256"]) for entry in manifest["files"]]
        if len(pairs) != len({name for name, _ in pairs}): errors.append("Duplicate frozen backend member")
        source_identity = hashlib.sha256(json.dumps(sorted(pairs), ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        if source_identity != manifest.get("final_source_identity_sha256") or source_identity != components["backend"]["sourceIdentity"]: errors.append("Frozen backend identity differs")
        external = decode(blobs, "backend/external-assets.json")
        external_rows = {entry["path"]: entry for entry in external["files"]}
        if len(external_rows) != len(external["files"]) or external.get("source_identity_sha256") != source_identity: errors.append("External asset roster differs")
        for relative, digest in pairs:
            name = "backend/" + relative
            if not safe_name(name): errors.append("Unsafe frozen backend path"); continue
            if name in blobs:
                if hashlib.sha256(blobs[name]).hexdigest() != digest: errors.append("Frozen backend bytes differ: " + name)
                if name in external_rows: errors.append("Runtime asset was copied into Git: " + name)
            elif external_rows.get(name, {}).get("sha256") != digest: errors.append("Unaccounted backend resource: " + name)
        if set(external_rows) != {"backend/" + relative for relative, _ in pairs if "backend/" + relative not in blobs}: errors.append("External roster is not the exact missing subset")
        if not re.search(r'SOURCE_ID\s*=\s*"' + source_identity + r'"', blobs["adapter/python_desktop_adapter.py"].decode("utf-8-sig")): errors.append("Adapter/source identity differs")
        native = decode(blobs, "backend/assets/native-entry-manifest.json")
        if native["target_client_sha256"] != values["ClientSha256"] or native["scope"] != NATIVE_SCOPE or native["scope"] != components["backend"]["nativeScope"] or native["offset_overrides_allowed"] is not False: errors.append("Native target/scope/override gate differs")
        signature_contract = native["signature_contract"]
        signature_count = components["backend"]["textSignatureCount"]
        if type(signature_count) is not int or signature_count != 141 or signature_count != signature_contract["required_code_entries"]: errors.append("Native code-signature count differs")
        if any(signature_contract.get(name) != count for name, count in {
            "required_field_boss_scheduler_vtable_slots": 4, "required_shop_caller_entries": 3, "required_shop_predicates": 2}.items()): errors.append("Native field/shop signature profile differs")
        mode_entries = signature_contract.get("wallcrasher_mode_entry_signatures", [])
        if (signature_contract.get("required_wallcrasher_mode_code_entries") != 2 or len(mode_entries) != 2
                or {(entry["rva"], entry["prefix16"]) for entry in mode_entries} != set(MODE_ENTRY_SIGNATURES.items())):
            errors.append("Native Wallcrasher mode entry signature profile differs")
        activity_entries = signature_contract.get("activity_query_entry_signatures", [])
        if (signature_contract.get("required_activity_query_code_entries") != 10 or len(activity_entries) != 10
                or {(entry["rva"], entry["prefix16"]) for entry in activity_entries} != set(ACTIVITY_QUERY_SIGNATURES.items())):
            errors.append("Native activity query entry signature profile differs")
        activity_slots = signature_contract.get("activity_service_vtable_slots", [])
        if (signature_contract.get("required_activity_service_vtable_slots") != 16 or len(activity_slots) != 16
                or {(entry["vtable_rva"], entry["offset"], entry["target_rva"]) for entry in activity_slots} != ACTIVITY_SERVICE_SLOTS):
            errors.append("Native activity service vtable profile differs")
        endgame_entries = signature_contract.get("endgame_entry_signatures", [])
        if (signature_contract.get("required_endgame_code_entries") != 20 or len(endgame_entries) != 20
                or {(entry["rva"], entry["prefix16"]) for entry in endgame_entries} != set(ENDGAME_SIGNATURES.items())):
            errors.append("Native instance completion entry signature profile differs")
        endgame_slots = signature_contract.get("endgame_vtable_slots", [])
        if (signature_contract.get("required_endgame_vtable_slots") != 20 or len(endgame_slots) != 20
                or {(entry["vtable_rva"], entry["offset"], entry["target_rva"]) for entry in endgame_slots} != ENDGAME_VTABLE_SLOTS):
            errors.append("Native instance completion vtable profile differs")
        relogin_entries = signature_contract.get("erosion_relogin_entry_signatures", [])
        if (signature_contract.get("required_erosion_relogin_code_entries") != 12 or len(relogin_entries) != 12
                or {(entry["rva"], entry["prefix16"]) for entry in relogin_entries} != set(EROSION_RELOGIN_SIGNATURES.items())):
            errors.append("Native erosion relogin entry signature profile differs")
        relogin_slots = signature_contract.get("erosion_relogin_vtable_slots", [])
        if (signature_contract.get("required_erosion_relogin_vtable_slots") != 2 or len(relogin_slots) != 2
                or {(entry["vtable_rva"], entry["offset"], entry["target_rva"]) for entry in relogin_slots} != EROSION_RELOGIN_VTABLE_SLOTS):
            errors.append("Native erosion relogin vtable profile differs")
        enabled = [entry["relative"] for entry in native["enabled_modules"]]
        order = native["load_order"]
        if len(enabled) != 17 or set(enabled) != NATIVE_MODULES or len(enabled) != components["backend"]["enabledNativeModules"] or len(enabled) != len(set(enabled)) or set(enabled) & set(native["disabled_modules"]) or len(order) != len(set(order)) or set(order) != set(enabled) or order != components["backend"]["nativeLoadOrder"]: errors.append("Native exact module roster/load order differs")
        for entry in native["enabled_modules"]:
            data = blobs.get("backend/" + entry["relative"], b"")
            if not data or hashlib.sha256(data).hexdigest() != entry["sha256"]: errors.append("Native module bytes differ: " + entry["relative"])
        template = ET.fromstring(blobs["config/python-backend.example.xml"])
        expected = {"SourceRoot": "backend", "PythonExecutable": "runtime/python.exe", "DataRoot": "data/python-backend", "GameExecutable": "", "ExpectedGameSha256": values["ClientSha256"], "AdapterPath": "adapter/python_desktop_adapter.py"}
        if template.tag != "PythonBackend" or template.attrib or len(template) != len(expected) or {child.tag: child.text or "" for child in template} != expected: errors.append("Public template contains unexpected/individual configuration")
        for role in ("legacyImporter", "offlineEntry", "testProfileCopy"):
            entry = components[role]
            if hashlib.sha256(blobs[entry["path"]]).hexdigest() != entry["sha256"]: errors.append("Entry identity differs: " + role)
    except (KeyError, ValueError, TypeError, ET.ParseError) as error:
        errors.append("Invalid member metadata: " + type(error).__name__)
    return errors


def staged():
    entries = []
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row: continue
        meta, name = row.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if mode not in (b"100644", b"100755") or stage != b"0": raise ValueError("Linked, nested or unmerged index entry")
        entries.append((name.decode("utf-8"), oid.decode()))
    if not entries: raise ValueError("Index is empty; stage only the reviewed explicit member list")
    ids = sorted({oid for _, oid in entries})
    sizes = git("cat-file", "--batch-check=%(objectname) %(objectsize)", input=("\n".join(ids) + "\n").encode()).decode().splitlines()
    lengths = {oid: int(size) for oid, size in (row.split() for row in sizes)}
    if any(size > MAX_FILE for size in lengths.values()) or sum(lengths[oid] for _, oid in entries) > MAX_TOTAL: raise ValueError("Index size exceeds member limit; large blobs not read")
    raw = git("cat-file", "--batch", input=("\n".join(ids) + "\n").encode()); offset = 0; objects = {}
    for oid in ids:
        end = raw.index(b"\n", offset); size = int(raw[offset:end].split()[2]); offset = end + 1
        objects[oid] = raw[offset:offset + size]; offset += size + 1
    return {name: objects[oid] for name, oid in entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write-list", action="store_true"); parser.add_argument("--staged", action="store_true"); args = parser.parse_args()
    if args.write_list and args.staged: raise ValueError("Choose working list generation or staged validation")
    if args.staged:
        blobs = staged(); policy = decode(blobs, "repository-files.json")
    else:
        policy = json.loads((ROOT / "repository-files.json").read_text(encoding="utf-8-sig"))
        if args.write_list:
            (ROOT / ".gitignore").write_text(ignore_text(policy), encoding="utf-8")
            review = ROOT / ".repo-review"; review.mkdir(exist_ok=True)
            (review / "member-files.nul").write_bytes(b"\0".join(name.encode() for name in sorted(policy["files"])) + b"\0")
        blobs = {}
        for name in policy["files"]:
            if not allowed(name, policy): raise ValueError("Excluded policy member: " + name)
            path = ROOT / name
            if not path.is_file() or path.is_symlink() or any(parent.is_junction() for parent in path.parents if parent != ROOT.parent): raise ValueError("Absent or linked member: " + name)
            if path.stat().st_size > MAX_FILE: raise ValueError("Large member not read: " + name)
            blobs[name] = path.read_bytes()
    errors = validate(blobs, policy)
    report = {"passed": not errors, "scope": "public small source/program cohort; external assets not installed or executed", "files": len(blobs), "bytes": sum(map(len, blobs.values())), "errors": errors}
    if (ROOT / ".repo-review").exists(): (ROOT / ".repo-review/repository-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for error in errors[:25]: print("FAIL " + error)
    print(("PASS" if not errors else "FAIL") + " member tree: " + str(len(blobs)) + " files, " + str(report["bytes"]) + " bytes")
    return int(bool(errors))


if __name__ == "__main__":
    try: raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error: print("FAIL " + str(error)); raise SystemExit(1)
