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
NATIVE_SCOPE = '786341-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras'
NATIVE_MODULES = {"tools/launcher_" + name + ".js" for name in (
    "exception_observer", "event_router", "bridge", "title_creation_bridge", "progress_bridge", "selection_bridge",
    "boundary_bridge", "field_boss_bridge", "wallcrasher_mode_bridge", "field_loot_bridge", "instance_bridge",
    "instance_query_bridge", "session_bridge", "difficulty_bridge", "void_vessel_bridge", "shop_bridge", "inventory_bridge", "mission_bridge", "fortress_bridge", "fortress_core_bridge", "name_display_bridge", "wheel_bridge", "weapon_paint_bridge", "luna_bridge", "monet_bridge", "outpost_marker_bridge", "period_rewards_bridge", "rotation_shop_bridge", "gameplay_observer", "world_observer")}
MODE_ENTRY_SIGNATURES = {'0x45af946': '488d55c0488bcee87edaffff41c68588', '0x7abdd60': '48894c24085355565741574883ec3048'}
ACTIVITY_QUERY_SIGNATURES = {27836688: '488b42204533c04885c0410f95c04c03', 73048720: '40554881eca0000000488be9e81f7906', 58041792: '48895c24084889742410574883ec4033', 73049680: '48895c2408574883ec20488bda488bf9', 54702864: '488b42204533c04885c0410f95c04c03', 73051728: '40554881eca0000000488be9e85f6d06', 58043344: '48895c24084889742410574883ec4033', 73052752: '48895c2420574883ec60488b05c70623', 73051648: '40574883ec20488bf9e8b26d0600488b', 68494304: '48895c24084889742410574883ec2048'}
ACTIVITY_SERVICE_SLOTS = {(164252544, 8, 18123920), (164252544, 32, 18227424), (164252544, 0, 58042480), (164246040, 48, 87945296), (164246040, 32, 18227424), (164246040, 40, 87945264), (164246040, 56, 18123920), (164252544, 16, 87922480), (164252544, 40, 87945264), (164246040, 16, 87922480), (164246040, 24, 26331504), (164252544, 56, 18123920), (164252544, 24, 26331504), (164246040, 0, 58044176), (164246040, 8, 18123920), (164252544, 48, 87945296)}
ENDGAME_SIGNATURES = {73519568: '4c8bdc41564881ecb0000000488b8188', 71324400: 'e93b6bfdffcccccccccccccccccccccc', 71155248: '448b51044c8bda4c8bc94585d20f84a5', 71151632: '48895c24105556574154415541564157', 71154576: '4885c90f848702000048894c24085541', 64469008: '488d0559e92d0548894210488d4218f2', 18250848: '488d4108c3cccccccccccccccccccccc', 18250864: '488b0133d248ff6018cccccccccccccc', 18252784: '40534883ec20488d05531def07488bd9', 57994384: '488bc4534883ec5048897010488bda48', 72981760: '48895c24084889742410574883ec2041', 57995184: '48895c2420574883ec50488974246033', 72980336: '48896c24104889742418574883ec2049', 58229600: '488bc44889580848897010574883ec50', 73435088: '488954241048894c24085341554883ec', 70057632: '48895c24104889742418574883ec7048', 70062272: '48895c2420574883ec20488b018bda48', 70056384: '48895c24104889742418574883ec2048', 129101584: '83b908020000007e54488b8100020000', 82938857: 'e8d26d3bff488bcb8b10e8c8833bff48'}
ENDGAME_VTABLE_SLOTS = {(164391896, 56, 18123920), (164391896, 16, 87922480), (164391896, 40, 87945264), (171240048, 8, 18250848), (171240048, 16, 18250864), (171240048, 24, 18252784), (164220456, 32, 18227424), (164391896, 24, 26331504), (164220456, 8, 18123920), (171240048, 0, 64469008), (164220456, 48, 87945296), (164220456, 0, 57999504), (164220456, 56, 18123920), (164220456, 40, 87945264), (164220456, 16, 87922480), (164391896, 32, 18227424), (164391896, 8, 18123920), (164220456, 24, 26331504), (164391896, 0, 58230640), (164391896, 48, 87945296)}
EROSION_RELOGIN_SIGNATURES = {71298512: '48895c24084889742410574883ec2048', 73433984: '48895c2408574883ec20488bda488bf9', 73434080: '405541544881ec980000004c8be2488b', 58229968: '48895c24104889742418574883ec2048', 68882224: '8b41304c8bd1440fb60a3b415c743b48', 70062016: '48895c2408574883ec20488b018bda48', 70062480: 'ff9018030000488bcee822582a008998', 82938840: '807b6800751a41b001488d542430488b', 82904315: 'e8c00a3cff498d8f600700008bd3488b', 76522043: 'e8806d9dff488bd6488bcf488b5c2438', 76525709: 'e82e5f9dff488d4c2440e804db84fc48', 83012969: 'e852623aff498b4500498bcd488b15fc'}
EROSION_RELOGIN_VTABLE_SLOTS = {(164391896, 800, 73434080), (164391896, 616, 87821472)}
THREE_CHAIN_SIGNATURES = {70733872: '4883ec28448b49044c8bd24c8bc14585', 70888144: 'e95ba5fdffcccccccccccccccccccccc', 73506912: '4c8bdc554156498dab58ffffff4881ec', 57964816: '48895c24084889742410574883ec400f', 57965056: '48895c24084889742410574883ec400f', 57965296: '488bc44889580848897010574883ec40', 57965664: '48895c24084889742410574883ec400f', 57966016: '48895c2408488974241048897c241855', 57967136: '48895c24084889742410574883ec4033', 57967488: '488bc44889580848897010574883ec50', 58169632: '48895c24104889742418574883ec2033', 58172816: '48895c24084889742410574883ec4033', 58173456: '48895c2408488974241048897c241855', 72909984: '48895c241048896c2418574156415748', 72910480: '48895c240848896c2410488974241857', 72910560: '48895c2410488974241848897c242041', 72928624: '48895c2408574883ec20488bd9e83e4e', 72957680: '48895c2418565741574883ec40450fb6', 72957952: '48895c240848896c2410488974241857', 72960304: '48895c241848897c242041564883ec30', 72960592: '48895c2418564883ec30488bf2e85ed1', 72960784: '48895c24185556574154415541564157', 72964192: '48894c2408555356574156488d6c24c9', 72965008: '48894c2408555356574156488d6c24c9', 72967664: '405553564157488d6c24c14881ecf800', 72968416: '48896c2420564883ec30488beae8ceb2', 73307248: '48895c2408574883ec20488bfa488bd9', 73313680: '48895c2408574883ec20488bfa488bd9', 73333872: '48895c241048896c2418488974242057', 73334400: '48895c24084889742410574883ec3048', 73334848: '48894c240855564156488d6c24b94881', 73337232: '48895c24084889742410574883ec2048', 73337344: '405341574883ec38488bda4c8bf9e8ad', 85945392: '48895c241848897c242055488bec4883', 128335104: '48895c24084889742410574883ec2048', 71662704: '80b978020000000f95c004028802488b', 67736112: '40574883ec2080b96004000003488bf9', 71495952: '40534883ec20488b99500100004885db', 70615040: '48895c24084889742410574883ec2048', 18262496: '4c8bdc4883ec78488b05e27fd30a4885', 18371296: '4c8bdc4883ec78488b05d2efd80a4885', 18262448: '4885d2741d486342384c8d42303b4138', 87964496: '40555356574154415541564157488dac', 69035808: '4053574881ecb8000000488b05f75160', 117182064: '4055565741544157488dac24a0feffff', 117196032: '440fb64160410fb6c0c0e8073ac27413', 117196080: '4c8bdc564881ec00010000488b05e673', 119795280: '48895c2418555657415641574881ec00', 119795920: '48895c2418555657415641574881ec00', 119232448: '48895c2408574883ec30488b010f57c0', 117174320: '4883ec28488b05f553f5044885c0751a', 71484304: '405541564157488d6c24b94881ecd000', 71491024: '405557488d6c24b14881ecf800000048', 70835600: '48895c2408574883ec20488b02488bf9', 55159968: '66c742010000488bc2c60203c3cccccc', 71473872: '40534883ec20488bd9e8d248b802488b'}
THREE_CHAIN_VTABLE_SLOTS = {(162726128, 56, 18123920), (162065032, 32, 18227424), (162786312, 0, 56841664), (162726128, 48, 87945296), (162726128, 72, 38680048), (162786312, 2080, 71489632), (162786312, 88, 18123920), (162065032, 48, 87945296), (162065032, 0, 56405216), (162065032, 16, 87922480), (162726128, 1976, 71540864), (162726128, 16, 87922480), (162065032, 56, 18123920), (164197360, 0, 57954528), (162065032, 72, 38680048), (162065032, 80, 18123920), (162726128, 2216, 71483568), (162726128, 40, 117082992), (162065032, 24, 26331504), (162726128, 80, 18123920), (162786312, 32, 18227424), (162726128, 64, 18293072), (162786312, 2032, 71481936), (164179064, 616, 87821472), (162786312, 8, 18123920), (162065032, 40, 117082992), (162726128, 24, 26331504), (152822968, 0, 20388672), (162065032, 64, 18293072), (164335696, 616, 87821472), (162786312, 48, 87945296), (162786312, 72, 38680048), (162726128, 2032, 71637360), (162065032, 88, 18123920), (162786312, 56, 18123920), (162065032, 1296, 70700800), (162726128, 2080, 71489632), (152822968, 8, 18250848), (162786312, 80, 18123920), (162726128, 88, 18123920), (164179064, 0, 57990288), (152822968, 24, 18252784), (164197360, 616, 87821472), (162786312, 16, 87922480), (152822968, 16, 18250864), (162726128, 32, 18227424), (162786312, 40, 117082992), (162786312, 64, 18293072), (162786312, 24, 26331504), (162065032, 8, 18123920), (162786312, 2216, 71483568), (162726128, 0, 56806224), (164335696, 0, 58178064), (162786312, 1976, 71481984), (162726128, 8, 18123920)}
SHOP_SLOT_SIGNATURES = {81757536: '40555741544156488d6c24e84881ec18', 68644096: '48895c2408574883ec30488bb9180300', 68641936: '48895c241848897c242041564883ec30', 68739504: '8b81b00400004c8bd9440fb6d23b81dc', 24879808: '448b49044585c974448b0185c0783e3b', 68643440: '8b81980200004c8bc93b81c402000074', 81758961: 'e80ae237ff84c00f84980000004883c3', 68644130: 'e869f7ffffb203488bcf488bd8e87c74', 68644143: 'e87c740100394308488d4c24200f9cc3'}
PAINT_PREVIEW_LOOKUP_SIGNATURES = {76878560: '4055535641564157488bec4883ec704c', 76878757: 'e836864cff4c8bf84885c074294863f7'}
COSMETIC_SHOP_SIGNATURES = {77007056: '4885d20f849d04000055564155488bec', 77008256: '4885d20f84990400005541564157488d', 76881520: '48895c2418488974242055574156488d', 68872624: '48895c24184c894c2420555657415441', 68873869: 'e88e40540084c00f859d000000488b06', 77007329: 'e8cadf83ff8b5dd8eb0c8bdf48897dd0', 77008448: 'e88b8a4aff4885c00f84a903000033c0', 76881707: 'e8b07a4cff4885c07434488b8e780700'}
REMAINING_OFFLINE_SIGNATURES = {24920800: '488d4128c3cccccccccccccccccccccc', 56032352: '4c8bdc4883ec78488b05b26c8c084885', 57505264: '40534883ec20488b01488d5970ff90d0', 57505504: '4c8bdc4883ec78488b0522b676084885', 57974352: '48895c2418555657415641574883ec40', 59649392: '48895c24104889742418574883ec2033', 59788256: '4c8bdc4883ec78488b05eaf354084885', 63363136: '4885d20f84d4090000488bc455564154', 68690256: '48895c2420895424105556574883ec40', 68697360: '40534883ec204c63c2b207e8f0f1ffff', 68705856: '48895c2408574883ec308bda488bf9e8', 72945120: '48895c240848896c2410488974241857', 72952064: '48894c24085357415441554883ec3845', 73665920: '4883c128e9f7acb2fccccccccccccccc', 81006256: '48895c2408574883ec208bf9e86f6d81', 85502688: '48896c24184889742420574883ec2048', 72952048: '0fb644242888442428e902000000cccc', 57518832: '40534883ec20488b194885db743ee87d', 63919935: '488b1dca9f23084883bba00200000075', 19947504: '448b0d4da7af0a4585c9744a488b053d', 19941312: '40534883ec20488bd9e8221800004885', 19901568: '48895c24088b81d800000033db4c8bd9', 19901904: '48895c240848896c2410488974241857', 19180644: '48895c2468488974247048897c2450e8', 19165396: '48895c2468488974247048897c2450e8', 54269328: '4c8bdc4883ec78488b056a31a8084885', 85943264: '48895c2408574883ec30488bd9488954', 19593568: '4055565741564883ec2844894108418b', 19593264: '48895c240848896c2410488974241857', 19595008: '48895c24084889742410574883ec3048', 19595536: '48895c240848896c2410488974241857', 19586640: '48895c24084889742410574883ec2048', 74377760: '4053555741564883ec5880b9e8010000', 74384576: '48894c240855564155488d6c24b94881', 73518160: '4c8bdc5541564881ec88000000488b81', 73516992: '4c8bdc5541564881ec88000000488b81', 74387280: '40534883ec20488b8198000000488bd9', 68892080: '4c8bc980fa010f859c0000008b818000', 69034240: '488bc44889581048897018574883ec70', 68900464: '48895c24105556574154415541564157', 68903254: '498b06498bceff90880100004885c00f', 68905355: '33c0488945f848894500488945084889', 68905404: '4c8d45f8488d542430488bc8ffd3488d', 21482208: '40534883ec40488b0133d24c897c2420', 56634352: '4c8bdc4883ec78488b05ea9183084885', 56643248: '4c8bdc4883ec78488b05627583084885', 56664256: '4c8bdc4883ec78488b05aa2583084885', 56720176: '4c8bdc4883ec78488b05da4c82084885', 56870288: '4c8bdc4883ec78488b05d21980084885', 61351696: '4c8bdc4883ec78488b057a183e084885', 61351872: '4c8bdc4883ec78488b05fa173e084885', 61987056: '4883c1b0e927030000cccccccccccccc', 61989632: '4056574883ec4880b9b2010000010fb6', 62132544: '488bc44c8948204c8940184889501048', 62145392: '488bc44c8948204c8940184889501048', 62150896: '48895c24084488442418488954241055', 71223533: '418b8638070000488d4c24484881c6f8', 71292736: '4883ec2880b96404000000740b8b8160', 71428285: '488d059cf06d0548898798030000488d', 71430384: '8b81b8040000c3cccccccccccccccccc', 71646513: '8982500800008b8f200a0000ffc04983', 71761456: '48895c2420555657488dac24b0fcffff', 71767808: '40555356574154415541564157488bec', 71769712: '48895c2408574883ec20488bfa4c8bc1', 74842432: '488bc441554883ec4080b98402000002', 76483568: '48895c24205556574881ecd000000048', 76484080: '48895c2418488974242055574156488d', 76485344: '48895c2418574881ecc0000000488b05', 76485760: '40555357488d6c24b94881ecf0000000', 113388624: '40564883ec20448b894c020000488bf1', 128416912: '4885d20f84a70200005553488d6c24b1'}
REMAINING_OFFLINE_SLOTS = {(152759936, 24, 26331504), (152759936, 768, 19901904), (153038888, 72, 119623728), (152760736, 16, 87922480), (164678176, 8, 18123920), (163622488, 712, 73665920), (153038888, 32, 18227424), (153038888, 8, 18123920), (162519392, 16, 71430384), (153038888, 48, 87945296), (164179064, 952, 72952048), (153038888, 16, 87922480), (164179064, 616, 87821472), (153038888, 56, 18123920), (164678176, 392, 20587056), (153038888, 80, 18123920), (164678176, 16, 87922480), (152760736, 24, 26331504), (153038888, 40, 87945264), (152759936, 8, 18123920), (153038888, 64, 18293072), (164179064, 0, 57990288), (152760736, 8, 18123920), (164678176, 24, 26331504), (153038888, 0, 21464096), (152760736, 768, 19901568), (163622488, 720, 24920800), (164678176, 0, 58432720), (153038888, 1104, 119761296), (153038888, 88, 18123920), (152759936, 0, 19904016), (152759936, 16, 87922480), (153038888, 24, 21474304), (170135008, 392, 113388624), (170135008, 0, 61354960), (152760736, 0, 19903568), (170135008, 1360, 76485760), (163622488, 752, 57505264)}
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


FOUR_UI_CENTRAL_GATE_SHA256 = 'a3a9456868044069f4cf30899433a2e699ce327d5d90f946aef27a84798a9e88'
FOUR_UI_PROFILES = {'weapon_paint_preview_lookup': {'codes': [(77064208, '405553564156488d6c24c14881ec8800'), (77064469, 'e8c6b049ff4c8bf84885c074294863f7')], 'slots': None, 'gate': 'weaponPaintPreviewLookupVerified'}, 'vault_exit': {'codes': [(82670672, '48896c2418574883ec20488ba9c00300'), (82671072, '48896c2410488974241848897c242041'), (79409360, '48895c2408574883ec20488b01488bd9'), (72837568, '48895c2408574883ec20448b812c0200'), (117196864, '48895c2408574883ec20488bd9e8ce43'), (68653392, '48895c24084889742410574883ec308b'), (76548656, '40574883ec204883b95807000000488b')], 'slots': [[170505352, 1360, 82664048], [167091168, 0, 60011168]], 'gate': 'vaultExitVerified'}, 'weapon_experience': {'codes': [(73493344, '40534883ec40488b8188010000488bda'), (72846576, '405641564883ec684c8bf2488bf1e8bd'), (72846560, 'e90b000000cccccccccccccccccccccc')], 'slots': [[164126016, 1576, 72846560]], 'gate': 'weaponExperienceVerified'}, 'daily_challenge': {'codes': [(72631024, '405541544881ec980000004c8be2488b'), (72632032, '48895c242041564883ec304c8bf2488b'), (73248976, '40535641574881ecd0000000410fb6d8'), (64436800, '48895c24084889742410574883ec2048'), (73472960, '48895c2408574883ec20488bd9e8ee36'), (73473216, '48895c2408574883ec20488bd9e8ee35')], 'slots': [[164086432, 760, 72631024], [164086432, 752, 72631984], [164308816, 1016, 73248976]], 'gate': 'dailyChallengeRefreshVerified'}, 'weapon_f_preview_purchase': {'codes': [(77066352, '48895c2418488974242055574156488d'), (77066539, 'e8b0a849ff4885c07434488b8e780700')], 'slots': None, 'gate': 'weaponFPreviewPurchaseVerified'}, 'vault_additional': {'codes': [(79417760, '48895c24184889742420574883ec2048')], 'slots': None, 'gate': 'vaultAdditionalVerified'}, 'daily_challenge_ui': {'codes': [(73255904, '488954241048894c2408555356415548'), (73259072, '488d91d000000048634a08488b0248c1'), (65113200, '48895c241848896c2420574883ec2048'), (79409360, '48895c2408574883ec20488b01488bd9'), (77150480, '48895c2410574883ec20488bd94885c9'), (79323152, '40534883ec20488b018bdaff50104885'), (76548656, '40574883ec204883b95807000000488b'), (73253744, '4055535641564157488dac24e0feffff'), (73258816, '48895c2408574883ec20488bf9e86e7b'), (75407008, '40555357488bec4881ec80000000488b'), (75408512, '48895c2410574881ec80000000488b05'), (68837008, '40574883ec20488d7978448bc285d27f'), (68837184, '48895c2408574883ec308bda488bf9e8'), (68837552, '8b81e00000004c8bd13b810c01000074'), (68837664, '48895c24084889742410574883ec308b'), (68838096, '48895c2408574883ec208b81e0000000')], 'slots': [[165884768, 0, 59282688], [165884768, 392, 113388624], [165884768, 616, 87821472], [166658992, 0, 59716864], [166658992, 392, 87435216], [166658992, 616, 87821472], [164308816, 0, 58140768], [164308816, 392, 87435216], [164308816, 616, 87821472], [164308816, 992, 73259072]], 'gate': 'dailyChallengeUiVerified'}, 'outpost_explosion_marker': {'codes': [(56710240, '4c8bdc4883ec78488b057a7482084885'), (56922832, '4c8bdc4883ec78488b05d24e7f084885'), (56821728, '4c8bdc4883ec78488b0532cb80084885'), (71880320, '4885d20f84c901000056574883ec3848'), (71880384, '4839380f84f10000004883c008483bc2'), (71880585, '8b86900100008987b804000048636b08'), (71880634, '488bd6488d8f68040000e81755cdfc48'), (71411564, 'c783b8040000ffffffff4088b3d80400'), (71418636, '448b8eb80400004c8d0506b6c30441ff'), (71672646, '488bb1000a00004885f60f84ab000000'), (71833578, '488b9998000000488bf94885db0f84a8')], 'slots': None, 'gate': 'outpostExplosionMarkerVerified'}, 'eta_schedule_bootstrap': {'codes': [(74379360, '40534883ec60488b05bbc80e074833c4')], 'slots': None, 'gate': 'etaScheduleBootstrapVerified'}, 'vault_initial_result': {'codes': [(57998720, '4c8bdc534883ec4033c049896b084989'), (72978752, '44884c2420448844241848894c240855'), (77682976, '4c8944241848894c2408535556574154'), (77685616, '4885c90f841503000048895424105641'), (73473216, '48895c2408574883ec20488bd9e8ee35'), (67640368, '48895c24084889742410574883ec2048'), (117083168, '4883ec288b41084c8bc1c1e804a80175')], 'slots': None, 'gate': 'vaultInitialResultVerified'}, 'outpost_cached_marker': {'codes': [(79771056, '4885d20f846f03000048895c24185648'), (60629504, '4c8bdc4883ec78488b056ab248084885'), (57538048, '4c8bdc4883ec78488b05cadb76084885'), (63771840, '40534883ec20e8f52ccdff488bd84883'), (84431728, '4c8bdc498953104d8943184d894b2053'), (82294128, '48895c240848896c2410488974241857')], 'slots': None, 'gate': 'outpostCachedMarkerVerified'}}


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
        if len(pairs) != 307: errors.append("Complete backend source roster must contain307 members")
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
        native = decode(blobs, "backend/assets/native-entry-manifest-786341.json")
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
