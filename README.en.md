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
| Stable release | **0.6.2** · Build **20261205.5** |
| Target client | **1.4.10.773919** · Steam Build **26892955** |
| System | Windows x64 · .NET Framework 4.8 |
| Python | CPython 3.14.2 x64; see [requirements-runtime.txt](requirements-runtime.txt) |
| Modern interface | System WebView2 Runtime; classic WinForms fallback remains available |

Supply your own matching game files and compatible save. Game assets and personal saves are not distributed in this source repository. Client fingerprints and component identities are recorded in [member-components.json](member-components.json).

## What is included in 0.6.2

- Full normal-update compatibility: the new engine verifies signed targets and paths, backs up actual installed bytes, allows missing program files, and restores the original state through versioned transactions. Installed-file hashes are no longer eligibility rules. README stays outside program updates. The backend remains byte-identical to 0.6.1; no new local in-game test is claimed.
- Promoted the user-approved 0.6.1-preview.2 candidate with unchanged backend bytes. The optional mission-marker midpoint listener is removed. No new local in-game test is claimed, and individual settlement/relogin outcomes are not newly verified. Some duplicate-target marker labels may return to their previous display issue.
- Modern Version Management, Save Management and Settings use the existing real operations without switching to the classic interface. Signed update checks, local imports, downloads, cancellation, progress, installation and rollback remain available.
- Choose modern or classic in **Settings → Interface**. The selection persists. Dark/light themes, original artwork, custom backgrounds and actual hardware readings are retained; unavailable sensor values display “—”.
- Edit the current nickname directly in Save Management. Chinese characters and emoji are supported. Saving creates a consistent backup and preserves the account identity and other progress. Changes are blocked while the game or the same save is in use.
- One-click cleanup removes known eligible launcher temporary files, old logs and unused update caches. Accounts, saves, configuration, current-session logs, prepared updates and rollback/recovery backups are preserved. Occupied or unknown files are skipped.
- Version Management and About show the fixed public [GitHub project address](https://github.com/Auth3r/TFD-offline). Signed updates retain exact file authorization; unknown program changes are rejected. Program rollback does not roll back saves.
- The release includes the weapon paint purchase, V15 import/season compatibility, battle-pass, guaranteed vault result, fully upgraded ordinary module, ETA-0 catalogue, outpost label and unjoined rift-detail compatibility work from the preview series. See the scope below and the [changelog](CHANGELOG.md).

## Known issues and verification scope

- A group member confirmed weapon **F preview → X purchase**. V15 imports were also reported to enter the game, but that feedback did not identify a specific version. Normal saving, exit/relogin and every map are not thereby verified.
- Guaranteed vault return/additional shaping, Week 1 weapon proficiency, daily challenge refresh/completion state and fully upgraded module saving have offline fixes but no complete final-candidate gameplay acceptance.
- ETA-0 has **35 screenshot-reference products**, not a live official catalogue. NPC appearance was reported; final goods/exchange pages and outpost labels still need in-game confirmation. The complete Frozen One Monet bundle and cropped screenshot products are not provided.
- **First participation in Axion Fall and complete rift details for already joined accounts remain incomplete.** Desktop nickname saving, consecutive edits and cold reads were tested separately from the new name appearing in the game.
- Multiplayer modules remain disabled. GM tools are outside this project's scope. Other gameplay retains its previously recorded verification limits.

<a id="getting-started"></a>
## Getting started

1. For a new installation, extract the **complete program archive into a new directory** and prepare the matching game/runtime environment. Do not use a full archive as an update import.
2. For an existing launcher, select **`program-update.zip`** in Version Management. Select the ZIP directly; do not extract it first.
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
