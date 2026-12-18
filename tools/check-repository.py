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
NATIVE_SCOPE = '785335-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras'
NATIVE_MODULES = {"tools/launcher_" + name + ".js" for name in (
    "exception_observer", "event_router", "bridge", "title_creation_bridge", "progress_bridge", "selection_bridge",
    "boundary_bridge", "field_boss_bridge", "wallcrasher_mode_bridge", "field_loot_bridge", "instance_bridge",
    "instance_query_bridge", "session_bridge", "difficulty_bridge", "void_vessel_bridge", "shop_bridge", "inventory_bridge", "mission_bridge", "fortress_bridge", "fortress_core_bridge", "name_display_bridge", "wheel_bridge", "weapon_paint_bridge", "luna_bridge", "monet_bridge", "outpost_marker_bridge", "period_rewards_bridge", "rotation_shop_bridge", "gameplay_observer", "world_observer")}
MODE_ENTRY_SIGNATURES = {'0x45b0166': '488d55c0488bcee87edaffff41c68588', '0x7abf3b0': '48894c24085355565741574883ec3048'}
ACTIVITY_QUERY_SIGNATURES = {27836560: '488b42204533c04885c0410f95c04c03', 73050800: '40554881eca0000000488be9e81f7906', 58042784: '48895c24084889742410574883ec4033', 73051760: '48895c2408574883ec20488bda488bf9', 54703792: '488b42204533c04885c0410f95c04c03', 73053808: '40554881eca0000000488be9e85f6d06', 58044336: '48895c24084889742410574883ec4033', 73054832: '48895c2420574883ec60488b05a71e23', 73053728: '40574883ec20488bf9e8b26d0600488b', 68496432: '48895c24084889742410574883ec2048'}
ACTIVITY_SERVICE_SLOTS = {(164256608, 8, 18123920), (164256608, 32, 18227424), (164256608, 0, 58043472), (164250104, 48, 87947936), (164250104, 32, 18227424), (164250104, 40, 87947904), (164250104, 56, 18123920), (164256608, 16, 87925120), (164256608, 40, 87947904), (164250104, 16, 87925120), (164250104, 24, 26331328), (164256608, 56, 18123920), (164256608, 24, 26331328), (164250104, 0, 58045168), (164250104, 8, 18123920), (164256608, 48, 87947936)}
ENDGAME_SIGNATURES = {73521648: '4c8bdc41564881ecb0000000488b8188', 71326368: 'e93b6bfdffcccccccccccccccccccccc', 71157216: '448b51044c8bda4c8bc94585d20f84a5', 71153600: '48895c24105556574154415541564157', 71156544: '4885c90f848702000048894c24085541', 64471024: '488d0579f22d0548894210488d4218f2', 18250848: '488d4108c3cccccccccccccccccccccc', 18250864: '488b0133d248ff6018cccccccccccccc', 18252784: '40534883ec20488d05532eef07488bd9', 57995376: '488bc4534883ec5048897010488bda48', 72983840: '48895c24084889742410574883ec2041', 57996176: '48895c2420574883ec50488974246033', 72982416: '48896c24104889742418574883ec2049', 58230592: '488bc44889580848897010574883ec50', 73437168: '488954241048894c24085341554883ec', 70059600: '48895c24104889742418574883ec7048', 70064240: '48895c2420574883ec20488b018bda48', 70058352: '48895c24104889742418574883ec2048', 129107440: '83b908020000007e54488b8100020000', 82941225: 'e8426c3bff488bcb8b10e838823bff48'}
ENDGAME_VTABLE_SLOTS = {(164395960, 56, 18123920), (164395960, 16, 87925120), (164395960, 40, 87947904), (171244160, 8, 18250848), (171244160, 16, 18250864), (171244160, 24, 18252784), (164224520, 32, 18227424), (164395960, 24, 26331328), (164224520, 8, 18123920), (171244160, 0, 64471024), (164224520, 48, 87947936), (164224520, 0, 58000496), (164224520, 56, 18123920), (164224520, 40, 87947904), (164224520, 16, 87925120), (164395960, 32, 18227424), (164395960, 8, 18123920), (164224520, 24, 26331328), (164395960, 0, 58231632), (164395960, 48, 87947936)}
EROSION_RELOGIN_SIGNATURES = {71300480: '48895c24084889742410574883ec2048', 73436064: '48895c2408574883ec20488bda488bf9', 73436160: '405541544881ec980000004c8be2488b', 58230960: '48895c24104889742418574883ec2048', 68884400: '8b41304c8bd1440fb60a3b415c743b48', 70063984: '48895c2408574883ec20488b018bda48', 70064448: 'ff9018030000488bcee852582a008998', 82941208: '807b6800751a41b001488d542430488b', 82906683: 'e830093cff498d8f600700008bd3488b', 76524171: 'e8e06c9dff488bd6488bcf488b5c2438', 76527837: 'e88e5e9dff488d4c2440e8b4d284fc48', 83015337: 'e8c2603aff498b4500498bcd488b15bc'}
EROSION_RELOGIN_VTABLE_SLOTS = {(164395960, 800, 73436160), (164395960, 616, 87824112)}
THREE_CHAIN_SIGNATURES = {70735840: '4883ec28448b49044c8bd24c8bc14585', 70890112: 'e95ba5fdffcccccccccccccccccccccc', 73508992: '4c8bdc554156498dab58ffffff4881ec', 57965808: '48895c24084889742410574883ec400f', 57966048: '48895c24084889742410574883ec400f', 57966288: '488bc44889580848897010574883ec40', 57966656: '48895c24084889742410574883ec400f', 57967008: '48895c2408488974241048897c241855', 57968128: '48895c24084889742410574883ec4033', 57968480: '488bc44889580848897010574883ec50', 58170624: '48895c24104889742418574883ec2033', 58173808: '48895c24084889742410574883ec4033', 58174448: '48895c2408488974241048897c241855', 72912064: '48895c241048896c2418574156415748', 72912560: '48895c240848896c2410488974241857', 72912640: '48895c2410488974241848897c242041', 72930704: '48895c2408574883ec20488bd9e83e4e', 72959760: '48895c2418565741574883ec40450fb6', 72960032: '48895c240848896c2410488974241857', 72962384: '48895c241848897c242041564883ec30', 72962672: '48895c2418564883ec30488bf2e85ed1', 72962864: '48895c24185556574154415541564157', 72966272: '48894c2408555356574156488d6c24c9', 72967088: '48894c2408555356574156488d6c24c9', 72969744: '405553564157488d6c24c14881ecf800', 72970496: '48896c2420564883ec30488beae8ceb2', 73309328: '48895c2408574883ec20488bfa488bd9', 73315760: '48895c2408574883ec20488bfa488bd9', 73335952: '48895c241048896c2418488974242057', 73336480: '48895c24084889742410574883ec3048', 73336928: '48894c240855564156488d6c24b94881', 73339312: '48895c24084889742410574883ec2048', 73339424: '405341574883ec38488bda4c8bf9e8ad', 85947920: '48895c241848897c242055488bec4883', 128340560: '48895c24084889742410574883ec2048', 71664672: '80b978020000000f95c004028802488b', 67738240: '40574883ec2080b96004000003488bf9', 71497920: '40534883ec20488b99500100004885db', 70617008: '48895c24084889742410574883ec2048', 18262496: '4c8bdc4883ec78488b05e29fd30a4885', 18371296: '4c8bdc4883ec78488b05d20fd90a4885', 18262448: '4885d2741d486342384c8d42303b4138', 87967136: '40555356574154415541564157488dac', 69037984: '4053574881ecb8000000488b05776960', 117186448: '4055565741544157488dac24a0feffff', 117200416: '440fb64160410fb6c0c0e8073ac27413', 117200464: '4c8bdc564881ec00010000488b05c682', 119799664: '48895c2418555657415641574881ec00', 119800304: '48895c2418555657415641574881ec00', 119236784: '48895c2408574883ec30488b010f57c0', 117178704: '4883ec28488b05d562f5044885c0751a', 71486272: '405541564157488d6c24b94881ecd000', 71492992: '405557488d6c24b14881ecf800000048', 70837568: '48895c2408574883ec20488b02488bf9', 55160896: '66c742010000488bc2c60203c3cccccc', 71475840: '40534883ec20488bd9e84252b802488b'}
THREE_CHAIN_VTABLE_SLOTS = {(162730192, 56, 18123920), (162069096, 32, 18227424), (162790376, 0, 56842592), (162730192, 48, 87947936), (162730192, 72, 38680720), (162790376, 2080, 71491600), (162790376, 88, 18123920), (162069096, 48, 87947936), (162069096, 0, 56406096), (162069096, 16, 87925120), (162730192, 1976, 71542832), (162730192, 16, 87925120), (162069096, 56, 18123920), (164201424, 0, 57955520), (162069096, 72, 38680720), (162069096, 80, 18123920), (162730192, 2216, 71485536), (162730192, 40, 117087376), (162069096, 24, 26331328), (162730192, 80, 18123920), (162790376, 32, 18227424), (162730192, 64, 18293072), (162790376, 2032, 71483904), (164183128, 616, 87824112), (162790376, 8, 18123920), (162069096, 40, 117087376), (162730192, 24, 26331328), (152827320, 0, 20388720), (162069096, 64, 18293072), (164339760, 616, 87824112), (162790376, 48, 87947936), (162790376, 72, 38680720), (162730192, 2032, 71639328), (162069096, 88, 18123920), (162790376, 56, 18123920), (162069096, 1296, 70702768), (162730192, 2080, 71491600), (152827320, 8, 18250848), (162790376, 80, 18123920), (162730192, 88, 18123920), (164183128, 0, 57991280), (152827320, 24, 18252784), (164201424, 616, 87824112), (162790376, 16, 87925120), (152827320, 16, 18250864), (162730192, 32, 18227424), (162790376, 40, 117087376), (162790376, 64, 18293072), (162790376, 24, 26331328), (162069096, 8, 18123920), (162790376, 2216, 71485536), (162730192, 0, 56807152), (164339760, 0, 58179056), (162790376, 1976, 71483952), (162730192, 8, 18123920)}
SHOP_SLOT_SIGNATURES = {81759856: '40555741544156488d6c24e84881ec18', 68646272: '48895c2408574883ec30488bb9180300', 68644112: '48895c241848897c242041564883ec30', 68741680: '8b81b00400004c8bd9440fb6d23b81dc', 24879488: '448b49044585c974448b0185c0783e3b', 68645616: '8b81980200004c8bc93b81c402000074', 81761281: 'e87ae137ff84c00f84980000004883c3', 68646306: 'e869f7ffffb203488bcf488bd8e87c74', 68646319: 'e87c740100394308488d4c24200f9cc3'}
PAINT_PREVIEW_LOOKUP_SIGNATURES = {76880688: '4055535641564157488bec4883ec704c', 76880885: 'e8c6854cff4c8bf84885c074294863f7'}
COSMETIC_SHOP_SIGNATURES = {77009184: '4885d20f849d04000055564155488bec', 77010384: '4885d20f84990400005541564157488d', 76883648: '48895c2418488974242055574156488d', 68874800: '48895c24184c894c2420555657415441', 68876045: 'e85e40540084c00f859d000000488b06', 77009457: 'e8fadf83ff8b5dd8eb0c8bdf48897dd0', 77010576: 'e81b8a4aff4885c00f84a903000033c0', 76883835: 'e8407a4cff4885c07434488b8e780700'}
REMAINING_OFFLINE_SIGNATURES = {24920480: '488d4128c3cccccccccccccccccccccc', 56033184: '4c8bdc4883ec78488b0572898c084885', 57506256: '40534883ec20488b01488d5970ff90d0', 57506496: '4c8bdc4883ec78488b0542d276084885', 57975344: '48895c2418555657415641574883ec40', 59650624: '48895c24104889742418574883ec2033', 59789536: '4c8bdc4883ec78488b05ea0e55084885', 63365152: '4885d20f84d4090000488bc455564154', 68692432: '48895c2420895424105556574883ec40', 68699536: '40534883ec204c63c2b207e8f0f1ffff', 68708032: '48895c2408574883ec308bda488bf9e8', 72947200: '48895c240848896c2410488974241857', 72954144: '48894c24085357415441554883ec3845', 73668000: '4883c128e9d7a4b2fccccccccccccccc', 81008576: '48895c2408574883ec208bf9e89f6781', 85505216: '48896c24184889742420574883ec2048', 72954128: '0fb644242888442428e902000000cccc', 57519824: '40534883ec20488b194885db743ee8ed', 63921951: '488b1deab723084883bba00200000075', 19947552: '448b0d1dc7af0a4585c9744a488b050d', 19941360: '40534883ec20488bd9e8221800004885', 19901616: '48895c24088b81d800000033db4c8bd9', 19901952: '48895c240848896c2410488974241857', 19180692: '48895c2468488974247048897c2450e8', 19165444: '48895c2468488974247048897c2450e8', 54270256: '4c8bdc4883ec78488b05ca4da8084885', 85945792: '48895c2408574883ec30488bd9488954', 19593616: '4055565741564883ec2844894108418b', 19593312: '48895c240848896c2410488974241857', 19595056: '48895c24084889742410574883ec3048', 19595584: '48895c240848896c2410488974241857', 19586688: '48895c24084889742410574883ec2048', 74379888: '4053555741564883ec5880b9e8010000', 74386704: '48894c240855564155488d6c24b94881', 73520240: '4c8bdc5541564881ec88000000488b81', 73519072: '4c8bdc5541564881ec88000000488b81', 74389408: '40534883ec20488b8198000000488bd9', 68894256: '4c8bc980fa010f859c0000008b818000', 69036416: '488bc44889581048897018574883ec70', 68902640: '48895c24105556574154415541564157', 68905430: '498b06498bceff90880100004885c00f', 68907531: '33c0488945f848894500488945084889', 68907580: '4c8d45f8488d542430488bc8ffd3488d', 21482112: '40534883ec40488b0133d24c897c2420', 56635232: '4c8bdc4883ec78488b057aae83084885', 56644128: '4c8bdc4883ec78488b05f29183084885', 56665136: '4c8bdc4883ec78488b053a4283084885', 56721056: '4c8bdc4883ec78488b056a6982084885', 56871216: '4c8bdc4883ec78488b05323680084885', 61353648: '4c8bdc4883ec78488b05da303e084885', 61353824: '4c8bdc4883ec78488b055a303e084885', 61989072: '4883c1b0e927030000cccccccccccccc', 61991648: '4056574883ec4880b9b2010000010fb6', 62134560: '488bc44c8948204c8940184889501048', 62147408: '488bc44c8948204c8940184889501048', 62152912: '48895c24084488442418488954241055', 71225501: '418b8638070000488d4c24484881c6f8', 71294704: '4883ec2880b96404000000740b8b8160', 71430253: '488d05ccf86d0548898798030000488d', 71432352: '8b81b8040000c3cccccccccccccccccc', 71648481: '8982500800008b8f200a0000ffc04983', 71763424: '48895c2420555657488dac24b0fcffff', 71769776: '40555356574154415541564157488bec', 71771680: '48895c2408574883ec20488bfa4c8bc1', 74844560: '488bc441554883ec4080b98402000002', 76485696: '48895c24205556574881ecd000000048', 76486208: '48895c2418488974242055574156488d', 76487472: '48895c2418574881ecc0000000488b05', 76487888: '40555357488d6c24b94881ecf0000000', 113392528: '40564883ec20448b894c020000488bf1', 128422512: '4885d20f84a70200005553488d6c24b1'}
REMAINING_OFFLINE_SLOTS = {(152764288, 24, 26331328), (152764288, 768, 19901952), (153043240, 72, 119628112), (152765088, 16, 87925120), (164682240, 8, 18123920), (163626552, 712, 73668000), (153043240, 32, 18227424), (153043240, 8, 18123920), (162523456, 16, 71432352), (153043240, 48, 87947936), (164183128, 952, 72954128), (153043240, 16, 87925120), (164183128, 616, 87824112), (153043240, 56, 18123920), (164682240, 392, 20587104), (153043240, 80, 18123920), (164682240, 16, 87925120), (152765088, 24, 26331328), (153043240, 40, 87947904), (152764288, 8, 18123920), (153043240, 64, 18293072), (164183128, 0, 57991280), (152765088, 8, 18123920), (164682240, 24, 26331328), (153043240, 0, 21464000), (152765088, 768, 19901616), (163626552, 720, 24920480), (164682240, 0, 58433760), (153043240, 1104, 119765680), (153043240, 88, 18123920), (152764288, 0, 19904064), (152764288, 16, 87925120), (153043240, 24, 21474208), (170139120, 392, 113392528), (170139120, 0, 61356912), (152765088, 0, 19903616), (170139120, 1360, 76487888), (163626552, 752, 57506256)}
PRIVATE_DIRS = {"data", "logs", "cache", "saves", "accounts", "licensing", "profile", "runtime", "artifacts", "outputs", "__pycache__", ".git", ".repo-review"}
DENIED = {".sqlite", ".sqlite3", ".db", ".sav", ".zip", ".7z", ".gz", ".i64", ".id0", ".id1", ".dll", ".pyd", ".pyc", ".pfx", ".pem", ".log", ".jsonl", ".png", ".jpg", ".bmp", ".ico"}
MODERN_STATIC_ASSETS = {
    "app/ui/modern/assets/game-icon.png": (53321, "807ff7ae239f98c9ce7a6dcdf3cda1511299d15a9f5c3548ef38f2d03dac0f83"),
    "app/ui/modern/assets/app.ico": (71726, "f423390820aff86e9681d98f4dedcd41eefba2fab8f7b2e17a67187e28868b24"),
    "app/ui/modern/assets/launcher-poster.jpg": (173638, "718c1803ce7c356e8c9c7fa1802eb70de70e12089c6d23b23aae72f3808db14c"),
    "app/vendor/webview2/Microsoft.Web.WebView2.Core.dll": (703328, "43319abb99f77a74cc7e05c987e8e3dc9029bfd95bb2bbb9eef61c4976998313"),
    "app/vendor/webview2/Microsoft.Web.WebView2.WinForms.dll": (38752, "ad7fa76950f997368c17e8cc83cbaa2e75f8f9b4e66ad793ced7db82cb66caec"),
    "app/vendor/webview2/WebView2Loader.dll": (195424, "37996d81f0f3a13e93549f74f722fce25d70b00e93e4a470c34b75d7231bfd1d"),
}


def git(*args, input=None):
    return subprocess.check_output(["git", *args], input=input, cwd=ROOT, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))


def safe_name(name):
    parts = PurePosixPath(name).parts
    return bool(parts) and not name.startswith("/") and "\\" not in name and ":" not in name and all(part not in {".", "..", ""} for part in parts) and name == "/".join(parts)


def allowed(name, policy):
    if not safe_name(name) or name not in policy["files"]: return False
    path = PurePosixPath(name)
    if any(part.casefold() in PRIVATE_DIRS for part in path.parts): return False
    if name in MODERN_STATIC_ASSETS: return True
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
    if name in MODERN_STATIC_ASSETS:
        size, sha = MODERN_STATIC_ASSETS[name]
        return [] if len(data) == size and hashlib.sha256(data).hexdigest() == sha else [name + ": reviewed UI asset bytes differ"]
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


FOUR_UI_CENTRAL_GATE_SHA256 = 'da74b2ab929becce6a4e09499c22871b4c755e46b40660f7322a9f679ccb16ec'
FOUR_UI_PROFILES = {'weapon_paint_preview_lookup': {'codes': [(77066336, '405553564156488d6c24c14881ec8800'), (77066597, 'e856b049ff4c8bf84885c074294863f7')], 'slots': None, 'gate': 'weaponPaintPreviewLookupVerified'}, 'vault_exit': {'codes': [(82673040, '48896c2418574883ec20488ba9c00300'), (82673440, '48896c2410488974241848897c242041'), (79411536, '48895c2408574883ec20488b01488bd9'), (72839584, '48895c2408574883ec20448b812c0200'), (117201248, '48895c2408574883ec20488bd9e8ce43'), (68655568, '48895c24084889742410574883ec308b'), (76550784, '40574883ec204883b95807000000488b')], 'slots': [[170509464, 1360, 82666416], [167095248, 0, 60012800]], 'gate': 'vaultExitVerified'}, 'weapon_experience': {'codes': [(73495424, '40534883ec40488b8188010000488bda'), (72848592, '405641564883ec684c8bf2488bf1e8bd'), (72848576, 'e90b000000cccccccccccccccccccccc')], 'slots': [[164130080, 1576, 72848576]], 'gate': 'weaponExperienceVerified'}, 'daily_challenge': {'codes': [(72632992, '405541544881ec980000004c8be2488b'), (72634000, '48895c242041564883ec304c8bf2488b'), (73251056, '40535641574881ecd0000000410fb6d8'), (64438816, '48895c24084889742410574883ec2048'), (73475040, '48895c2408574883ec20488bd9e89e32'), (73475296, '48895c2408574883ec20488bd9e89e31')], 'slots': [[164090496, 760, 72632992], [164090496, 752, 72633952], [164312880, 1016, 73251056]], 'gate': 'dailyChallengeRefreshVerified'}, 'weapon_f_preview_purchase': {'codes': [(77068480, '48895c2418488974242055574156488d'), (77068667, 'e840a849ff4885c07434488b8e780700')], 'slots': None, 'gate': 'weaponFPreviewPurchaseVerified'}, 'vault_additional': {'codes': [(79419936, '48895c24184889742420574883ec2048')], 'slots': None, 'gate': 'vaultAdditionalVerified'}, 'daily_challenge_ui': {'codes': [(73257984, '488954241048894c2408555356415548'), (73261152, '488d91d000000048634a08488b0248c1'), (65115216, '48895c241848896c2420574883ec2048'), (79411536, '48895c2408574883ec20488b01488bd9'), (77152608, '48895c2410574883ec20488bd94885c9'), (79325328, '40534883ec20488b018bdaff50104885'), (76550784, '40574883ec204883b95807000000488b'), (73255824, '4055535641564157488dac24e0feffff'), (73260896, '48895c2408574883ec20488bf9e81e77'), (75409136, '40555357488bec4881ec80000000488b'), (75410640, '48895c2410574881ec80000000488b05'), (68839184, '40574883ec20488d7978448bc285d27f'), (68839360, '48895c2408574883ec308bda488bf9e8'), (68839728, '8b81e00000004c8bd13b810c01000074'), (68839840, '48895c24084889742410574883ec308b'), (68840272, '48895c2408574883ec208b81e0000000')], 'slots': [[165888848, 0, 59283920], [165888848, 392, 113392528], [165888848, 616, 87824112], [166663072, 0, 59718048], [166663072, 392, 87437856], [166663072, 616, 87824112], [164312880, 0, 58141760], [164312880, 392, 87437856], [164312880, 616, 87824112], [164312880, 992, 73261152]], 'gate': 'dailyChallengeUiVerified'}, 'outpost_explosion_marker': {'codes': [(56711120, '4c8bdc4883ec78488b050a9182084885'), (56923760, '4c8bdc4883ec78488b05326b7f084885'), (56822656, '4c8bdc4883ec78488b0592e780084885'), (71882288, '4885d20f84c901000056574883ec3848'), (71882352, '4839380f84f10000004883c008483bc2'), (71882553, '8b86900100008987b804000048636b08'), (71882602, '488bd6488d8f68040000e8674dcdfc48'), (71413532, 'c783b8040000ffffffff4088b3d80400'), (71420604, '448b8eb80400004c8d055ebfc30441ff'), (71674614, '488bb1000a00004885f60f84ab000000'), (71835546, '488b9998000000488bf94885db0f84a8')], 'slots': None, 'gate': 'outpostExplosionMarkerVerified'}, 'eta_schedule_bootstrap': {'codes': [(74381488, '40534883ec60488b056be00e074833c4')], 'slots': None, 'gate': 'etaScheduleBootstrapVerified'}, 'vault_initial_result': {'codes': [(57999712, '4c8bdc534883ec4033c049896b084989'), (72980832, '44884c2420448844241848894c240855'), (77685104, '4c8944241848894c2408535556574154'), (77687744, '4885c90f841503000048895424105641'), (73475296, '48895c2408574883ec20488bd9e89e31'), (67642496, '48895c24084889742410574883ec2048'), (117087552, '4883ec288b41084c8bc1c1e804a80175')], 'slots': None, 'gate': 'vaultInitialResultVerified'}, 'outpost_cached_marker': {'codes': [(79773280, '4885d20f846f03000048895c24185648'), (60631456, '4c8bdc4883ec78488b05caca48084885'), (57539040, '4c8bdc4883ec78488b05eaf776084885'), (63773856, '40534883ec20e8452ccdff488bd84883'), (84434096, '4c8bdc498953104d8943184d894b2053'), (82296496, '48895c240848896c2410488974241857')], 'slots': None, 'gate': 'outpostCachedMarkerVerified'}}


def four_ui_contract_errors(contract, bridge):
    errors = []
    for name, profile in FOUR_UI_PROFILES.items():
        rows = contract.get(name + "_entry_signatures")
        expected = profile["codes"]
        if (type(contract.get("required_" + name + "_code_entries")) is not int
                or contract.get("required_" + name + "_code_entries") != len(expected)
                or not isinstance(rows, list)
                or any(not isinstance(row, dict) or type(row.get("rva")) is not int for row in rows)
                or [(row.get("rva"), row.get("prefix16")) for row in rows] != expected):
            errors.append("Native four UI repair code profile differs: " + name)
        slots = profile["slots"]
        if slots is None:
            invalid = name + "_vtable_slots" in contract or "required_" + name + "_vtable_slots" in contract
        else:
            actual = contract.get(name + "_vtable_slots")
            invalid = (type(contract.get("required_" + name + "_vtable_slots")) is not int
                       or contract.get("required_" + name + "_vtable_slots") != len(slots)
                       or not isinstance(actual, list)
                       or any(not isinstance(row, list) or len(row) != 3 or any(type(v) is not int for v in row) for row in actual)
                       or actual != slots)
        if invalid:
            errors.append("Native four UI repair vtable profile differs: " + name)
    gate, separator, _ = bridge.replace("\r\n", "\n").replace("\r", "\n").partition("})();")
    if not separator or hashlib.sha256((gate + separator).encode("utf8")).hexdigest() != FOUR_UI_CENTRAL_GATE_SHA256:
        errors.append("Native four UI repair central checked gate differs")
    return errors


def cosmetic_shop_contract_errors(contract, bridge):
    """Pin the new group and its unconditional checked gate, without executing JS."""
    errors = []
    expected = list(COSMETIC_SHOP_SIGNATURES.items())
    rows = contract.get("cosmetic_shop_entry_signatures", [])
    if (type(contract.get("required_cosmetic_shop_code_entries")) is not int
            or contract.get("required_cosmetic_shop_code_entries") != 8
            or not isinstance(rows, list)
            or any(not isinstance(row, dict) or type(row.get("rva")) is not int for row in rows)
            or [(row.get("rva"), row.get("prefix16")) for row in rows] != expected):
        errors.append("Native cosmetic shop entry signature profile differs")
    preview_expected = list(PAINT_PREVIEW_LOOKUP_SIGNATURES.items())
    preview_rows = contract.get("paint_preview_lookup_entry_signatures", [])
    if (type(contract.get("required_paint_preview_lookup_code_entries")) is not int
            or contract.get("required_paint_preview_lookup_code_entries") != 2
            or not isinstance(preview_rows, list)
            or any(not isinstance(row, dict) or type(row.get("rva")) is not int for row in preview_rows)
            or [(row.get("rva"), row.get("prefix16")) for row in preview_rows] != preview_expected
            or "required_paint_preview_lookup_vtable_slots" in contract or "paint_preview_lookup_vtable_slots" in contract):
        errors.append("Native paint preview lookup entry signature profile differs")
    try:
        gate, separator, _ = bridge.partition("})();")
        if not separator:
            raise ValueError("missing gate")
        checker = re.search(r"function check\(rows\)\{.*?\n\s*\}\}", gate, re.S)
        trusted_checker = """function check(rows){for(const [rva,expected] of rows){
          const actual=Array.from(new Uint8Array(image.add(rva).readByteArray(16)),b=>b.toString(16).padStart(2,'0')).join('');
          if(actual!==expected)throw Error('Native entry signature mismatch at 0x'+rva.toString(16));
        }}"""
        if not checker or re.sub(r"\s+", "", checker[0]) != re.sub(r"\s+", "", trusted_checker):
            raise ValueError("checker bypassed")
        call = re.search(r"^[ \t]*check\(", gate, re.M)
        if not call or gate[checker.end():call.start()].strip():
            raise ValueError("check is not unconditional")
        text = gate[call.end():].lstrip()
        checked, end = json.JSONDecoder().raw_decode(text)
        if not text[end:].startswith(");") or not isinstance(checked, list):
            raise ValueError("invalid check list")
        if (len(checked) != 285 or any(not isinstance(row, list) or len(row) != 2
                or type(row[0]) is not int or not isinstance(row[1], str)
                or not re.fullmatch(r"[0-9a-f]{32}", row[1]) for row in checked)
                or len({row[0] for row in checked}) != 285
                or [tuple(row) for row in checked[-8:]] != expected):
            raise ValueError("checked group differs")
        # CASE17 deliberately preserves the original ordered 285-list verbatim
        # and checks the two preview entries immediately after it. Both calls
        # must be unconditional and precede the one returned proof object.
        preview_call = re.match(r"\s*check\((\[\[.*?\]\])\);", text[end+2:], re.S)
        if not preview_call:
            raise ValueError("preview check not unconditional")
        preview_checked = ast.literal_eval(preview_call[1])
        if (not isinstance(preview_checked, list)
                or any(not isinstance(row, list) or len(row) != 2 or type(row[0]) is not int for row in preview_checked)
                or [tuple(row) for row in preview_checked] != preview_expected
                or len({row[0] for row in checked + preview_checked}) != 287):
            raise ValueError("preview checked group differs")
        checked_end = call.end()+end+2+preview_call.end()
        returns = list(re.finditer(r"return\s+Object\.freeze\(\{([^{}]*)\}\);", gate))
        if (len(returns) != 1 or len(re.findall(r"\breturn\b", gate)) != 1
                or returns[0].start() < checked_end or gate[returns[0].end():].strip()
                or len(re.findall(r"\bcosmeticShopLookupVerified\s*:\s*true\b", returns[0][1])) != 1
                or len(re.findall(r"\bpaintPreviewLookupVerified\s*:\s*true\b", returns[0][1])) != 1
                or not re.search(r"\brequired_code_entries\s*:\s*341\b", gate)):
            raise ValueError("flag not returned after checks")
    except (ValueError, TypeError, IndexError, SyntaxError):
        errors.append("Native cosmetic shop central checked gate differs")
    return errors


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
        if len(pairs) != 305: errors.append("Complete backend source roster must contain305 members")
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
        native = decode(blobs, "backend/assets/native-entry-manifest-785335.json")
        if native["target_client_sha256"] != values["ClientSha256"] or native["scope"] != NATIVE_SCOPE or native["scope"] != components["backend"]["nativeScope"] or native["offset_overrides_allowed"] is not False: errors.append("Native target/scope/override gate differs")
        signature_contract = native["signature_contract"]
        signature_count = components["backend"]["textSignatureCount"]
        if type(signature_count) is not int or signature_count != 341 or signature_count != signature_contract["required_code_entries"]: errors.append("Native code-signature count differs")
        errors.extend(cosmetic_shop_contract_errors(signature_contract, blobs.get("backend/tools/launcher_bridge.js", b"").decode("utf-8-sig")))
        errors.extend(four_ui_contract_errors(signature_contract, blobs.get("backend/tools/launcher_bridge.js", b"").decode("utf-8-sig")))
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
        chain_entries = signature_contract.get("three_chain_entry_signatures", [])
        if (signature_contract.get("required_three_chain_code_entries") != 56 or len(chain_entries) != 56
                or {(entry["rva"], entry["prefix16"]) for entry in chain_entries} != set(THREE_CHAIN_SIGNATURES.items())):
            errors.append("Native mission/inventory/fortress entry signature profile differs")
        chain_slots = signature_contract.get("three_chain_vtable_slots", [])
        if (signature_contract.get("required_three_chain_vtable_slots") != 55 or len(chain_slots) != 55
                or {(entry["vtable_rva"], entry["offset"], entry["target_rva"]) for entry in chain_slots} != THREE_CHAIN_VTABLE_SLOTS):
            errors.append("Native mission/inventory/fortress vtable profile differs")
        shop_slot_entries = signature_contract.get("shop_slot_entry_signatures", [])
        if (signature_contract.get("required_shop_slot_code_entries") != 9 or len(shop_slot_entries) != 9
                or {(entry["rva"], entry["prefix16"]) for entry in shop_slot_entries} != set(SHOP_SLOT_SIGNATURES.items())):
            errors.append("Native owned-character shop slot entry signature profile differs")
        remaining_entries = signature_contract.get("remaining_offline_entry_signatures", [])
        if (signature_contract.get("required_remaining_offline_code_entries") != 71 or len(remaining_entries) != 71
                or {(entry["rva"], entry["prefix16"]) for entry in remaining_entries} != set(REMAINING_OFFLINE_SIGNATURES.items())):
            errors.append("Native remaining offline entry signature profile differs")
        remaining_slots = signature_contract.get("remaining_offline_vtable_slots", [])
        if (signature_contract.get("required_remaining_offline_vtable_slots") != 38 or len(remaining_slots) != 38
                or {(entry["vtable_rva"], entry["offset"], entry["target_rva"]) for entry in remaining_slots} != REMAINING_OFFLINE_SLOTS):
            errors.append("Native remaining offline vtable profile differs")
        enabled = [entry["relative"] for entry in native["enabled_modules"]]
        order = native["load_order"]
        if len(enabled) != 30 or set(enabled) != NATIVE_MODULES or len(enabled) != components["backend"]["enabledNativeModules"] or len(enabled) != len(set(enabled)) or set(enabled) & set(native["disabled_modules"]) or len(order) != len(set(order)) or set(order) != set(enabled) or order != components["backend"]["nativeLoadOrder"]: errors.append("Native exact module roster/load order differs")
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
