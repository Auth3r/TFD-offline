<h1 align="center">TFD Offline</h1>

<p align="center">The First Descendant · Game preservation and offline play</p>
<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>
<p align="center"><a href="https://github.com/Auth3r/TFD-offline/releases">Download</a> · <a href="#getting-started">Getting started</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="#community">Community</a></p>

TFD Offline maintains and adapts the original code for offline play. It provides a Windows desktop launcher, a local Python backend and a standalone updater.

**Original source code author: 呵**  
**Project maintainer: 狗屁王**  
**Project contributors: 星⭐空, ~**

The original code was shared by 呵 in a QQ group without a public project link. Original authorship and subsequent maintenance are credited separately. See [NOTICE.md](NOTICE.md).

> **Shared for free. Unauthorized commercial resale, paid distribution and paid bundling are prohibited.** Public source code and free distribution do not grant a new open-source or third-party redistribution license.

## Downloads and versions

Download reviewed programs from **[GitHub Releases](https://github.com/Auth3r/TFD-offline/releases)**. A source archive alone is not a complete runnable installation.

| Item | Version or requirement |
| --- | --- |
| Test release | **0.6.3 p4** (`0.6.3-preview.4`) · Build **20261212.3** |
| Target client | **Revision 782063** · Steam Build **27255315** |
| System | Windows x64 · .NET Framework 4.8 |
| Python | CPython 3.14.2 x64; see [requirements-runtime.txt](requirements-runtime.txt) |
| Modern interface | System WebView2 Runtime; classic WinForms fallback remains available |

Supply your own matching game files and compatible save. Game assets and personal saves are not distributed in this source repository. Client fingerprints and component identities are recorded in [member-components.json](member-components.json).

## What is included in 0.6.3 p4

This test release adapts the existing WinForms launcher and complete Python backend to the exact client SHA-256 `afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919` (230568928 bytes). All 30 enabled native modules, 341 required central signatures, 203 unique slots, authentication and save-ownership checks are retained.

New-client tests have completed native creation from a zero-character account, normal Skip, world entry, character/HUD and minimum controls. Reopening that same test save restored the character, starter weapons and reactor; the user confirmed weapon switching and controls. Real equipment removal/re-equipping, native consumption and consistent cold reads were recorded separately.

The adaptation fixes the name-display pre-hook signature conflict, stale time-trial/shop instruction displacements and the shifted Equipment virtual slot. The remaining period-reward account-loaded callback has a minimal offline fix; its final in-game result is tracked separately.

**The existing launcher has now loaded the explicitly selected old save through an independent consistent copy.** The client loaded 37 characters and applied the selected character's eight equipment slots. The user confirmed the old-save contents and controls were normal and approved this test release. The original save was preserved. The host ended the test at its authorized 120-second limit; this does not establish normal-exit saving or compatibility with every old save.

## Known issues and verification scope

These results do not establish every mission settlement, map, boss reward, activity or old save. Previously recorded limits remain, including first participation in Axion Fall, complete rift details for joined accounts, and incomplete final gameplay acceptance for vault/challenge/fully-upgraded-module paths. ETA-0's 35 screenshot-reference products are not a live official catalogue. Multiplayer remains disabled and GM tools are outside this release.

<a id="getting-started"></a>
## Getting started

1. For a new installation, extract the **complete program archive into a new directory** and prepare the matching game/runtime environment. Do not use a full archive as an update import.
2. This client-transition test is a **standalone complete package**. Keep the existing 0.6.2 installation; automatic cross-client upgrades are not claimed, and this full archive is not a program-update import.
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
