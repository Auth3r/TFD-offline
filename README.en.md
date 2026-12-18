<h1 align="center">TFD Offline</h1>

> **Test previews are published (GitHub Pre-releases)**: 0.7.2-preview.1 targets 1.4.12.786341 (Steam Build 27471502, client SHA-256 `efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9`, 230631392 bytes); 0.7.1-preview.1 targets 1.4.12.785335 (Steam Build 27437619). Both are published as test previews (prerelease) and have not yet received in-game validation. The 0.7.0 stable downloads and results below apply only to 782063.



<p align="center">The First Descendant · Game preservation and offline play</p>

<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>

<p align="center"><a href="https://github.com/Auth3r/TFD-offline/releases">Download</a> · <a href="#getting-started">Getting started</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="#community">Community</a></p>



TFD Offline maintains and adapts the original code for offline play. It provides a Windows desktop launcher, a local Python backend and a standalone updater.



**Original source code author: 呵**  

**Project maintainer: 狗屁王**  

**Project contributors: 星⭐空, ~**



The original code was shared by 呵 in a QQ group without a public project link. Original authorship and subsequent maintenance are credited separately. See [NOTICE.md](NOTICE.md).



> **Shared for free. Unauthorized commercial resale, paid distribution and paid bundling are prohibited.** Public source code and free distribution do not grant a new open-source or third-party redistribution license.



## Test previews (GitHub Pre-releases)

> **Note: both test previews are GitHub Pre-releases. They do not appear in the repository homepage “Latest” sidebar or under the Releases “Latest” badge.** Open the [Releases list](https://github.com/Auth3r/TFD-offline/releases) to see all pre-releases, or use the tag links below.

| Version | Target client | Release link | Notes |
|---|---|---|---|
| **0.7.2-preview.1** (Build 20261218.1) | 1.4.12 · **Revision 786341** / Steam Build 27471502; client SHA-256 `efd81d88…` | [v0.7.2-preview.1](https://github.com/Auth3r/TFD-offline/releases/tag/v0.7.2-preview.1) | Test preview, **not yet in-game validated**; includes the full package plus signed update assets for 786341 identities (`program-update.zip` + `update-index.json`). |
| **0.7.1-preview.1** (Build 20261217.1) | 1.4.12 · **Revision 785335** / Steam Build 27437619; client SHA-256 `f1a9fa4b…` | [v0.7.1-preview.1](https://github.com/Auth3r/TFD-offline/releases/tag/v0.7.1-preview.1) | Test preview, **not yet in-game validated**; standalone full package only (no `program-update.zip` / `update-index.json`). |

- **0.7.0 Stable remains the current stable release and the Latest release**; the test previews do not replace it and are not shown under the Latest badge.
- **Cross-client online upgrades are not supported**: the updaters in 0.7.1 (785335) and 0.7.0 (782063) reject the 0.7.2 (786341) update manifest by client identity. To use 0.7.2-preview.1, download its **full package**, extract it to a new empty directory, and create/switch to an independent 786341 test profile in the launcher; keep the original directory and saves untouched. The signed update assets of 0.7.2 target 786341 identities and later same-client updates only.
- Both previews are for testing only and have not yet received in-game validation; back up your saves and use an independent test copy. See each Release body for details.

## Downloads and versions



Download reviewed programs from **[GitHub Releases](https://github.com/Auth3r/TFD-offline/releases)**. A source archive alone is not a complete runnable installation.



| Item | Version or requirement |

| --- | --- |

| Stable release | **0.7.0** (`stable`) · Build **20261212.6** |

| Target client | **Revision 782063** · Steam Build **27255315** |

| System | Windows x64 · .NET Framework 4.8 |

| Python | CPython 3.14.2 x64; see [requirements-runtime.txt](requirements-runtime.txt) |

| Modern interface | System WebView2 Runtime; classic WinForms fallback remains available |



Supply your own matching game files and compatible save. Game assets and personal saves are not distributed in this source repository. Client fingerprints and component identities are recorded in [member-components.json](member-components.json).



## What is included in 0.7.0

This stable release adapts the existing WinForms launcher and complete Python backend to the exact **1.4.11 (Revision 782063 / Steam Build 27255315)** client SHA-256 `afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919` (230568928 bytes), separating the `0.7.x` series from legacy `0.6.x` (773919). All 30 enabled native modules, 341 required central signatures, 203 unique slots, authentication and save-ownership checks are retained.

- **One-Click EN / 中文 Launcher Toggle**: Added a language toggle button in the top-right bar of the modern launcher covering all 6 pages and live status hints, persisted locally across restarts.
- **1.4.11 (782063) Stability & Content Fixes**: Resolved world-entry `EXCEPTION_ACCESS_VIOLATION` crashes and matching version gates; restored Winter Shop bundles & discounts, Frost Maiden entry, Anais Event Research (RPC `713`), Trigger Modules (`TriggerRune` full flow incl. RPC `422` & Notice `150`), new Ultimate weapon & modules, Unique Ability enhancement disconnect, outpost target markers, aerial signal-bomb height, full-slot relogin dye persistence, White-night Gulch Hard Mystery's End settlement disconnect, limited bundle / Lounge collectible repeat-purchase limits (live-verified on the Asuka bundle), and the 49-day Winter Soldier attendance event (live-verified claim & rewards).
- **Verified Entry & Legacy Save Loading**: Live-verified zero-character native creation, normal Skip, world entry, character/equipment restore, and explicit independent-copy loading of a 37-character legacy save (8 equipment slots applied) via the launcher. Original saves remain untouched.

## Known issues and verification scope



These results do not establish every mission settlement, map, boss reward, activity or old save. Previously recorded limits remain, including first participation in Axion Fall, complete rift details for joined accounts, and incomplete final gameplay acceptance for vault/challenge/fully-upgraded-module paths. ETA-0's 35 screenshot-reference products are not a live official catalogue. Multiplayer remains disabled and GM tools are outside this release.



<a id="getting-started"></a>

## Getting started



1. For a new installation, extract the **complete program archive into a new empty directory**, double-click `启动器.cmd` (click `EN` in the top-right bar to switch to English), and select your matching 782063 game executable. Do not use a full archive as an update import.
2. This client-transition release (`0.7.x`) is a **standalone complete package**. Keep your existing `0.6.2` installation untouched; automatic cross-client upgrades from `0.6.2` are not supported, and this full archive is not a `program-update.zip` import.
3. Select your own game executable and save directory, then run the preflight check before launching. The launcher itself can open without configuration; missing required configuration or resources prevents game launch.

4. Keep your own save backup. Installation waits for the current game/backend to exit; the updater does not close the game. Personal saves, settings and client caches are preserved.



### Legacy saves



In Save Management, select your own **`characters.sqlite3`**, review its in-game name, level and progress, and confirm the independent import. Formats **22 and 23** are supported. No old password is required; imported copies use a new local launcher account while preserving game UID, creation records and progress, without claiming to restore old credentials.



The original remains untouched. Imports use a consistent SQLite copy and archive existing progress first. Older programs may not understand newer import receipts; program rollback does not revert personal data. See [TEAM.md](TEAM.md).



## Source and documentation



This is the clean public mainline, not a copy of the old private repository's Git history. It contains the reviewed small member set; Python, large runtime resources, content databases, accounts, saves, personal configuration, logs and caches are excluded.



Read [TEAM.md](TEAM.md), [AGENTS.md](AGENTS.md), [backend/external-assets.json](backend/external-assets.json) and the [publisher guide](publisher/README.md) before development. Use `config/python-backend.example.xml` for development configuration and preserve existing personal settings. The member check is `python -B -X utf8 tools/check-repository.py`; follow the repository's staged checks before committing. Third-party licenses and attribution remain in force.



<a id="community"></a>

## Community and feedback



**Discord: planned; no invite is available yet.** Updates and further information: [狗屁王 on Bilibili](https://space.bilibili.com/56553122). Report issues in Simplified Chinese or English through [GitHub Issues](https://github.com/Auth3r/TFD-offline/issues).



Include the exact version, action sequence, expected/actual result and only necessary log excerpts with personal information removed. Do not publicly upload account databases, complete saves, credentials or private logs.



This is an unofficial community project with no affiliation to the game's official team. See [NOTICE.md](NOTICE.md) for attribution and distribution boundaries.

