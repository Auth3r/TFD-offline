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
NATIVE_SCOPE = "773919-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras"
NATIVE_MODULES = {"tools/launcher_" + name + ".js" for name in (
    "exception_observer", "event_router", "bridge", "title_creation_bridge", "progress_bridge", "selection_bridge",
    "boundary_bridge", "field_boss_bridge", "wallcrasher_mode_bridge", "field_loot_bridge", "instance_bridge",
    "instance_query_bridge", "session_bridge", "difficulty_bridge", "void_vessel_bridge", "shop_bridge", "inventory_bridge", "mission_bridge", "fortress_bridge", "fortress_core_bridge", "name_display_bridge", "wheel_bridge", "weapon_paint_bridge", "luna_bridge", "monet_bridge", "outpost_marker_bridge", "period_rewards_bridge", "rotation_shop_bridge", "gameplay_observer", "world_observer")}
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
THREE_CHAIN_SIGNATURES = {
    0x42c8cc0: "4883ec28448b49044c8bd24c8bc14585",
    0x42d0740: "e97b85ffffcccccccccccccccccccccc",
    0x4564fd0: "4c8bdc554156498dab58ffffff4881ec",
    0x36f3210: "48895c24084889742410574883ec400f",
    0x36f3300: "48895c24084889742410574883ec400f",
    0x36f33f0: "488bc44889580848897010574883ec40",
    0x36f3560: "48895c24084889742410574883ec400f",
    0x36f36c0: "48895c2408488974241048897c241855",
    0x36f3b20: "48895c24084889742410574883ec4033",
    0x36f3c80: "488bc44889580848897010574883ec50",
    0x3723a40: "48895c24104889742418574883ec2033",
    0x37246b0: "48895c24084889742410574883ec4033",
    0x3724930: "48895c2408488974241048897c241855",
    0x44d5090: "48895c241048896c2418574156415748",
    0x44d5280: "48895c240848896c2410488974241857",
    0x44d52d0: "48895c2410488974241848897c242041",
    0x44d9960: "48895c2408574883ec20488bd9e82e34",
    0x44e0ae0: "48895c2418565741574883ec40450fb6",
    0x44e0bf0: "48895c240848896c2410488974241857",
    0x44e1520: "48895c241848897c242041564883ec30",
    0x44e1640: "48895c2418564883ec30488bf2e84eb7",
    0x44e1700: "48895c24185556574154415541564157",
    0x44e2450: "48894c2408555356574156488d6c24c9",
    0x44e2780: "48894c2408555356574156488d6c24c9",
    0x44e31e0: "405553564157488d6c24c14881ecf800",
    0x44e34d0: "48896c2420564883ec30488beae8be98",
    0x4534a10: "48895c2408574883ec20488bfa488bd9",
    0x4536390: "48895c2408574883ec20488bda488bf9",
    0x453b310: "48895c241048896c2418488974242057",
    0x453b520: "48895c24084889742410574883ec3048",
    0x453b6e0: "48894c240855564156488d6c24b94881",
    0x453c030: "48895c24084889742410574883ec2048",
    0x453c0a0: "405341574883ec38488bda4c8bf9e8ed",
    0x50f0b50: "48895c241848897c242055488bec4883",
    0x795f620: "48895c24084889742410574883ec2048",
    0x43af950: "80b978020000000f95c004028802488b",
    0x401eb20: "40574883ec2080b96004000003488bf9",
    0x438ab30: "40534883ec20488b99500100004885db",
    0x42b3720: "48895c24084889742410574883ec2048",
    0x11471a0: "4c8bdc4883ec78488b05625dbd0a4885",
    0x1169890: "4c8bdc4883ec78488b05524fc20a4885",
    0x1147170: "4885d2741d486342384c8d42303b4138",
    0x52dd9e0: "40555356574154415541564157488dac",
    0x415b5b0: "4053574881ecb8000000488b05677350",
    0x6ebb600: "4055565741544157488dac24a0feffff",
    0x6ebec90: "440fb64160410fb6c0c0e8073ac27413",
    0x6ebecc0: "4c8bdc564881ec00010000488b05563c",
    0x7139670: "48895c2418555657415641574881ec00",
    0x71398f0: "48895c2418555657415641574881ec00",
    0x70aff70: "48895c2408574883ec30488b010f57c0",
    0x6eb97c0: "4883ec28488b050552ed044885c0751a",
    0x4387df0: "405541554156488d6c24b94881ecd000",
    0x4389830: "405557488d6c24b14881ecf800000048",
    0x42e83e0: "48895c2408574883ec20488b02488bf9",
    0x345a1c0: "66c742010000488bc2c60203c3cccccc",
    0x4385580: "40534883ec20488bd9e8b235b202488b",
}
THREE_CHAIN_VTABLE_SLOTS = {
    (0x90b0158, 0, 0x1341f00),
    (0x90b0158, 8, 0x1144420),
    (0x90b0158, 16, 0x1144430),
    (0x90b0158, 24, 0x1144bb0),
    (0x9b643b0, 0, 0x36f9580),
    (0x9b643b0, 616, 0x52bab30),
    (0x9b67de0, 0, 0x36f09e0),
    (0x9b67de0, 616, 0x52bab30),
    (0x9b8c280, 0, 0x3725b30),
    (0x9b8c280, 616, 0x52bab30),
    (0x99fb308, 0, 0x35df540),
    (0x99fb308, 8, 0x1125450),
    (0x99fb308, 16, 0x52d35c0),
    (0x99fb308, 24, 0x18eb9e0),
    (0x99fb308, 32, 0x113e8a0),
    (0x99fb308, 40, 0x6ea3300),
    (0x99fb308, 48, 0x52d8ee0),
    (0x99fb308, 56, 0x1125450),
    (0x99fb308, 64, 0x114eba0),
    (0x99fb308, 72, 0x24b25e0),
    (0x99fb308, 80, 0x1125450),
    (0x99fb308, 88, 0x1125450),
    (0x9a08908, 0, 0x35e81b0),
    (0x9a08908, 8, 0x1125450),
    (0x9a08908, 16, 0x52d35c0),
    (0x9a08908, 24, 0x18eb9e0),
    (0x9a08908, 32, 0x113e8a0),
    (0x9a08908, 40, 0x6ea3300),
    (0x9a08908, 48, 0x52d8ee0),
    (0x9a08908, 56, 0x1125450),
    (0x9a08908, 64, 0x114eba0),
    (0x9a08908, 72, 0x24b25e0),
    (0x9a08908, 80, 0x1125450),
    (0x9a08908, 88, 0x1125450),
    (0x995ebe0, 0, 0x357f530),
    (0x995ebe0, 8, 0x1125450),
    (0x995ebe0, 16, 0x52d35c0),
    (0x995ebe0, 24, 0x18eb9e0),
    (0x995ebe0, 32, 0x113e8a0),
    (0x995ebe0, 40, 0x6ea3300),
    (0x995ebe0, 48, 0x52d8ee0),
    (0x995ebe0, 56, 0x1125450),
    (0x995ebe0, 64, 0x114eba0),
    (0x995ebe0, 72, 0x24b25e0),
    (0x995ebe0, 80, 0x1125450),
    (0x995ebe0, 88, 0x1125450),
    (0x99fb308, 1976, 0x4395f10),
    (0x99fb308, 2032, 0x43a4c60),
    (0x99fb308, 2080, 0x43892c0),
    (0x99fb308, 2216, 0x4387b10),
    (0x9a08908, 1976, 0x43874f0),
    (0x9a08908, 2032, 0x43874c0),
    (0x9a08908, 2080, 0x43892c0),
    (0x9a08908, 2216, 0x4387b10),
    (0x995ebe0, 1296, 0x42c0da0),
}
SHOP_SLOT_SIGNATURES = {
    0x4d01220: "40555741544156488d6c24e84881ec18",
    0x40fa930: "48895c2408574883ec30488bb9180300",
    0x40fa0c0: "48895c241848897c242041564883ec30",
    0x4111d80: "8b81b00400004c8bd9440fb6d23b81dc",
    0x17893e0: "448b49044585c974448b0185c0783e3b",
    0x40fa6a0: "8b81980200004c8bc93b81c402000074",
    0x4d017b1: "e87a913fff84c00f84980000004883c3",
    0x40fa952: "e869f7ffffb203488bcf488bd8e81c74",
    0x40fa95f: "e81c740100394308488d4c24200f9cc3",
}
PAINT_PREVIEW_LOOKUP_SIGNATURES = {
    0x487a640: "4055535641564157488bec4883ec704c",
    0x487a705: "e8369c52ff4c8bf84885c074294863f7",
}
COSMETIC_SHOP_SIGNATURES = {
    0x4896ac0: "4885d20f849d04000055564155488bec",
    0x4896f70: "4885d20f84990400005541564157488d",
    0x487b1d0: "48895c2418488974242055574156488d",
    0x4130b90: "48895c24184c894c2420555657415441",
    0x413106d: "e87e84500084c00f859d000000488b06",
    0x4896bd1: "e8ba9f89ff8b5dd8eb0c8bdf48897dd0",
    0x4897030: "e8fbd150ff4885c00f84a903000033c0",
    0x487b28b: "e8b09052ff4885c07434488b8e780700",
}
REMAINING_OFFLINE_SIGNATURES = {
    0x1793400: "488d4128c3cccccccccccccccccccccc",
    0x3527630: "4c8bdc4883ec78488b05faad78084885",
    0x3683190: "40534883ec20488b01488d5970ff90d0",
    0x3683280: "4c8bdc4883ec78488b0582b063084885",
    0x36f5750: "48895c2418555657415641574883ec40",
    0x38836b0: "48895c24104889742418574883ec2033",
    0x38a3120: "4c8bdc4883ec78488b0562bf42084885",
    0x3c01440: "4885d20f84d4090000488bc455564154",
    0x4105d30: "48895c2420895424105556574883ec40",
    0x41078f0: "40534883ec204c63c2b207e8f0f1ffff",
    0x4109a20: "48895c2408574883ec308bda488bf9e8",
    0x44dd9d0: "48895c240848896c2410488974241857",
    0x44df4f0: "48894c24085357415441554883ec3845",
    0x458b690: "4883c128e9a7cbbbfccccccccccccccc",
    0x4c4fff0: "48895c2408574883ec208bf9e8cfff8b",
    0x5084a00: "48896c24184889742420574883ec2048",
    0x44df4e0: "0fb644242888442428e902000000cccc",
    0x3686690: "40534883ec20488b194885db743ee86d",
    0x3c83e5f: "488b1d825d12084883bba00200000075",
    0x12d76f0: "448b0d9d539a0a4585c9744a488b058d",
    0x12d5ec0: "40534883ec20488bd9e8221800004885",
    0x12cc8a0: "48895c24088b81d800000033db4c8bd9",
    0x12cc9f0: "48895c240848896c2410488974241857",
    0x12221d0: "4883ec58488b05ed3ca50a4885c00f85",
    0x121e980: "4883ec58488b05e578a50a4885c00f85",
    0x3385c10: "4c8bdc4883ec78488b05baa093084885",
    0x50f0300: "48895c2408574883ec30488bd9488954",
    0x1283ec0: "4055565741564883ec2844894108418b",
    0x1283d90: "48895c240848896c2410488974241857",
    0x1284420: "48895c24084889742410574883ec3048",
    0x1284630: "48895c240848896c2410488974241857",
    0x1282410: "48895c24084889742410574883ec2048",
    0x4634ff0: "4053555741564883ec5880b9e8010000",
    0x4636a90: "48894c240855564155488d6c24b94881",
    0x4567a20: "4c8bdc5541564881ec88000000488b81",
    0x4567590: "4c8bdc5541564881ec88000000488b81",
    0x4637520: "40534883ec20488b8198000000488bd9",
    0x4135790: "4c8bc980fa010f859c0000008b818000",
    0x415af90: "488bc44889581048897018574883ec70",
    0x4137850: "48895c24105556574154415541564157",
    0x4138336: "498b06498bceff90880100004885c00f",
    0x4138b6b: "33c0488945f848894500488945084889",
    0x4138b9c: "4c8d45f8488d542430488bc8ffd3488d",
    0x144be80: "40534883ec40488b0133d24c897c2420",
    0x35b6490: "4c8bdc4883ec78488b05b21270084885",
    0x35b86f0: "4c8bdc4883ec78488b0592f66f084885",
    0x35b8b70: "4c8bdc4883ec78488b052aef6f084885",
    0x35cb870: "4c8bdc4883ec78488b0502cc6e084885",
    0x35ef110: "4c8bdc4883ec78488b0532a26c084885",
    0x3a193f0: "4c8bdc4883ec78488b05425a2c084885",
    0x3a194a0: "4c8bdc4883ec78488b057a592c084885",
    0x3ab09a0: "4883c1b0e9f7030000cccccccccccccc",
    0x3ab1480: "4056574883ec4880b9b2010000010fb6",
    0x3ad41e0: "488bc44c8948204c8940184889501048",
    0x3ad75e0: "488bc44c8948204c8940184889501048",
    0x3ad8b60: "48895c24084488442418488954241055",
    0x434c28d: "418b8638070000488d4c24484881c6e0",
    0x435ca00: "4883ec2880b96404000000740b8b8160",
    0x436fcbd: "488d05cc40670548898780030000488d",
    0x43704f0: "8b81b8040000c3cccccccccccccccccc",
    0x43aba01: "8982380800008b8f180a0000ffc04983",
    0x43c2ee0: "48895c2420555657488dac24b0fcffff",
    0x43c47b0: "40555356574154415541564157488bec",
    0x43c4f20: "48895c2408574883ec20488bfa4c8bc1",
    0x46a65f0: "488bc441554883ec4080b98402000002",
    0x48195f0: "48895c24205556574881ecd000000048",
    0x48197f0: "48895c2418488974242055574156488d",
    0x4819ce0: "48895c2418574881ecc0000000488b05",
    0x4819e80: "40555357488d6c24b94881ecf0000000",
    0x6b1d350: "40564883ec20448b894c020000488bf1",
    0x79735b0: "4885d20f84a70200005553488d6c24b1",
}
REMAINING_OFFLINE_SLOTS = {
    (0x9b643b0, 0, 0x36f9580),
    (0x9b643b0, 616, 0x52bab30),
    (0x9b643b0, 952, 0x44df4e0),
    (0x9adc9c8, 712, 0x458b690),
    (0x9adc9c8, 720, 0x1793400),
    (0x9adc9c8, 752, 0x3683190),
    (0x909e240, 0, 0x12cd070),
    (0x909e240, 8, 0x1125450),
    (0x909e240, 16, 0x52d35c0),
    (0x909e240, 24, 0x18eb9e0),
    (0x909e240, 768, 0x12cc8a0),
    (0x909dc10, 0, 0x12cd230),
    (0x909dc10, 8, 0x1125450),
    (0x909dc10, 16, 0x52d35c0),
    (0x909dc10, 24, 0x18eb9e0),
    (0x909dc10, 768, 0x12cc9f0),
    (0x9bdc618, 0, 0x3762f40),
    (0x9bdc618, 8, 0x1125450),
    (0x9bdc618, 16, 0x52d35c0),
    (0x9bdc618, 24, 0x18eb9e0),
    (0x9bdc618, 392, 0x1372150),
    (0x90deab8, 0, 0x14477c0),
    (0x90deab8, 8, 0x1125450),
    (0x90deab8, 16, 0x52d35c0),
    (0x90deab8, 24, 0x1449fa0),
    (0x90deab8, 32, 0x113e8a0),
    (0x90deab8, 40, 0x52d8ec0),
    (0x90deab8, 48, 0x52d8ee0),
    (0x90deab8, 56, 0x1125450),
    (0x90deab8, 64, 0x114eba0),
    (0x90deab8, 72, 0x710f7e0),
    (0x90deab8, 80, 0x1125450),
    (0x90deab8, 88, 0x1125450),
    (0x90deab8, 1104, 0x71311b0),
    (0x99e3d90, 16, 0x43704f0),
    (0xa0f6c40, 0, 0x3a19ed0),
    (0xa0f6c40, 392, 0x6b1d350),
    (0xa0f6c40, 1360, 0x4819e80),
}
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


FOUR_UI_CENTRAL_GATE_SHA256 = '0d9aad67a773097f3c84c9e142a2dc97cb785620e72c11ee3885a5c32b9b9395'
FOUR_UI_PROFILES = {'weapon_paint_preview_lookup': {'codes': [(76182512, '405553564156488d6c24c14881ec8800'), (76182773, 'e846ce4fff4c8bf84885c074294863f7')], 'slots': None, 'gate': 'weaponPaintPreviewLookupVerified'}, 'vault_exit': {'codes': [(81654448, '48895c2408574883ec20488b99c00300'), (81654640, '48896c2410488974241848897c242041'), (78453280, '48895c2408574883ec20488b01488bd9'), (72093472, '48895c2408574883ec20448b812c0200'), (116125648, '48895c2408574883ec20488bd9e8ce43'), (68144512, '48895c24084889742410574883ec308b'), (75664672, '40574883ec204883b95807000000488b')], 'slots': [[169101392, 1360, 81647824], [165765152, 0, 59608368]], 'gate': 'vaultExitVerified'}, 'weapon_experience': {'codes': [(72752272, '40534883ec40488b8188010000488bda'), (72102656, '405641564883ec684c8bf2488bf1e80d'), (72102640, 'e90b000000cccccccccccccccccccccc')], 'slots': [[162892296, 1576, 72102640]], 'gate': 'weaponExperienceVerified'}, 'daily_challenge': {'codes': [(71907408, '405541544881ec980000004c8be2488b'), (71908416, '48895c242041564883ec304c8bf2488b'), (72513824, '40535641574881ecd0000000410fb6d8'), (63963312, '48895c24084889742410574883ec2048'), (72732064, '48895c2408574883ec20488bd9e8be1a'), (72732320, '48895c2408574883ec20488bd9e8be19')], 'slots': [[162845888, 760, 71907408], [162845888, 752, 71908368], [163070432, 1016, 72513824]], 'gate': 'dailyChallengeRefreshVerified'}, 'weapon_f_preview_purchase': {'codes': [(76184656, '48895c2418488974242055574156488d'), (76184843, 'e830c64fff4885c07434488b8e780700')], 'slots': None, 'gate': 'weaponFPreviewPurchaseVerified'}, 'vault_additional': {'codes': [(78461680, '48895c24184889742420574883ec2048')], 'slots': None, 'gate': 'vaultAdditionalVerified'}, 'daily_challenge_ui': {'codes': [(72520752, '488954241048894c2408555356415548'), (72523920, '488d91d000000048634a08488b0248c1'), (64632272, '48895c241848896c2420574883ec2048'), (78453280, '48895c2408574883ec20488b01488bd9'), (76260032, '48895c2410574883ec20488bd94885c9'), (78395696, '40534883ec20488b018bdaff50104885'), (75664672, '40574883ec204883b95807000000488b'), (72518592, '4055535641564157488dac24e0feffff'), (72523664, '48895c2408574883ec20488bf9e8ce48'), (74622832, '40555357488bec4881ec80000000488b'), (74624336, '48895c2410574881ec80000000488b05'), (68323760, '40574883ec20488d7978448bc285d27f'), (68323936, '48895c2408574883ec308bda488bf9e8'), (68324304, '8b81e00000004c8bd13b810c01000074'), (68324416, '48895c24084889742410574883ec308b'), (68324848, '48895c2408574883ec208b81e0000000')], 'slots': [[164600496, 0, 58901792], [164600496, 392, 112317264], [164600496, 616, 86747952], [165360864, 0, 59327312], [165360864, 392, 86361840], [165360864, 616, 86747952], [163070432, 0, 57791536], [163070432, 392, 86361840], [163070432, 616, 86747952], [163070432, 992, 72523920]], 'gate': 'dailyChallengeUiVerified'}, 'outpost_explosion_marker': {'codes': [(56398464, '4c8bdc4883ec78488b0582f26e084885'), (56609296, '4c8bdc4883ec78488b057ad36b084885'), (56510144, '4c8bdc4883ec78488b05ba496d084885'), (71196832, '4885d20f84c901000056574883ec3848'), (71196896, '4839380f84f10000004883c008483bc2'), (71197097, '8b86900100008987b804000048636b08'), (71197146, '488bd6488d8f68040000e8b78ad5fc48'), (70695532, 'c783b8040000ffffffff4088b3d80400'), (70702604, '448b8eb80400004c8d050649be0441ff'), (70983718, '488bb1f80900004885f60f84ab000000'), (71149802, '488b9998000000488bf94885db0f84a8')], 'slots': None, 'gate': 'outpostExplosionMarkerVerified'}, 'eta_schedule_bootstrap': {'codes': [(73618992, '40534883ec60488b05ebd202074833c4')], 'slots': None, 'gate': 'etaScheduleBootstrapVerified'}, 'vault_initial_result': {'codes': [(57652832, '4c8bdc534883ec4033c049896b084989'), (72244352, '44884c2420448844241848894c240855'), (76763008, '4c8944241848894c2408535556574154'), (76765648, '4885c90f841503000048895424105641'), (72732320, '48895c2408574883ec20488bd9e8be19'), (67167200, '48895c24084889742410574883ec2048'), (116011952, '4883ec288b41084c8bc1c1e804a80175')], 'slots': None, 'gate': 'vaultInitialResultVerified'}, 'outpost_cached_marker': {'codes': [(78812256, '4885d20f846f03000048895c24185648'), (60217152, '4c8bdc4883ec78488b0582ac36084885'), (57192864, '4c8bdc4883ec78488b0562d463084885'), (63311424, '40534883ec20e8b50aceff488bd84883'), (83358272, '4c8bdc498953104d8943184d894b2053'), (81278640, '48895c240848896c2410488974241857')], 'slots': None, 'gate': 'outpostCachedMarkerVerified'}}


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
