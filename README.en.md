<h1 align="center">TFD Offline</h1>

<p align="center">The First Descendant · Game preservation and offline play</p>
<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>
<p align="center"><a href="https://github.com/Auth3r/TFD-offline/releases">Download</a> · <a href="#getting-started">Getting started</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="#community">Community</a></p>

---

TFD Offline continues maintenance, fixes, and version adaptation based on the original code, with the aim of preserving The First Descendant and its offline experience. It provides a Windows desktop launcher, a local Python backend, and a standalone updater.

**Original source code author: 呵**

**Project maintainer: 狗屁王**

**Project contributors: 星\*空, ~**

The original source code was shared by 呵 in a QQ group without a public project link. We retain the original author's credit and list subsequent maintenance and contributions separately. See [NOTICE.md](NOTICE.md).

> **Shared for free. Unauthorized commercial resale, paid distribution, and paid bundling are prohibited.** If you paid a third party for a version our team distributes for free, please request a refund from the seller. Public source code and free distribution do not grant a new open-source or third-party redistribution license.

## Downloads and versions

Get reviewed programs from this repository's **[GitHub Releases](https://github.com/Auth3r/TFD-offline/releases)**. Downloading the source alone does not provide a complete runnable installation.

| Item | Current version |
| --- | --- |
| Stable release | **0.5.1** · Build **20261203.8** |
| Target client | **1.4.10.773919** · Steam Build **26892955** |
| System | Windows x64 · .NET Framework 4.8 |
| Python | CPython 3.14.2 x64; dependencies in [requirements-runtime.txt](requirements-runtime.txt) |

See [member-components.json](member-components.json) for the client fingerprint. Supply your own matching game files; game assets and personal saves are not distributed in the source repository.

## Features and progress

| Area | Current scope |
| --- | --- |
| Desktop launcher | Start Game, Save Management, Version Updates, Logs, Settings, and About |
| Saves | Independent test copies, single-file legacy imports, and nickname-compatible loading, with original saves preserved |
| Shop and cosmetics | Ongoing purchase, outfit, dye, and product navigation fixes; recovery feedback has been received for product navigation and vehicle customization frames in 0.5.1 |
| Maps and gameplay | Ongoing fixes for waypoints, missions, Wall Crasher, Void Vessel, and Erosion; see the [changelog](CHANGELOG.md) for specific playtest coverage |
| Program updates | Signed updates from GitHub Releases, separate stable and test channels, and program rollback |
| Multiplayer | Modules remain disabled |

Development is ongoing. Fix records, automated checks, and actual gameplay verification are recorded separately; complete gameplay coverage is not guaranteed. GM tools are outside this project's scope.

<a id="getting-started"></a>
## Getting started

1. Get the program from [Releases](https://github.com/Auth3r/TFD-offline/releases), read its release notes, and prepare the matching game and runtime environment.
2. Open the launcher and select your game executable and save directory in “设置” (Settings).
3. Run “运行前检查” (Preflight Check), resolve any missing configuration, resources, or dependencies, then start the game. Character creation and selection use the game's native flow.
4. Use “版本更新” (Version Updates) to check for, download, and install signed updates for your selected channel.

The launcher opens without configuration so you can view settings and select saves. Missing required configuration or resources prevents game launch. Updates can be downloaded while the game or the current backend is running, but installation must wait until they exit; the updater does not close the game. Updates preserve personal configuration, saves, and client caches. Program rollback does not roll back saves.

### Legacy save imports

Select your own **`characters.sqlite3`** in Save Management, review the in-game name, level, and progress, then confirm. No old account directory, account database, or password is required. The program creates a new local launcher account for the imported copy while preserving the game UID, nickname, creation time, and progress; it does not claim to restore old credentials.

Imports use an independent, consistent SQLite copy. The source remains untouched, and existing progress is archived first. New imported copies use v3 receipts, while existing v1/v2 imports remain readable. Older programs may not read v3, and program rollback does not roll back your data. See [TEAM.md](TEAM.md) for details.

## Source and documentation

This is the clean source mainline for the current Python backend, WinForms launcher, updater, and publishing tools. It does not include the old private repository's Git history.

| Document | Contents |
| --- | --- |
| [Member guide](TEAM.md) | Environment preparation, saves, and development maintenance |
| [Changelog](CHANGELOG.md) | Version fixes, feedback, and unverified areas |
| [Component manifest](member-components.json) | Program versions, client identity, and checksums |
| [External asset manifest](backend/external-assets.json) | Runtime resources excluded from source and supplied through reviewed full Releases |
| [Publisher guide](publisher/README.md) | Signed release workflow and input requirements |
| [Attribution and distribution notice](NOTICE.md) | Original author, contributors, free distribution, and third-party license boundaries |

Source does not include Python, content databases, large assets, personal configuration, accounts, saves, logs, or caches. Prepare missing runtime resources according to the manifest; do not substitute personal databases or the maintainer's saves. Use `config/python-backend.example.xml` for development configuration and preserve existing local settings.

Development checks use `python -B -X utf8 tools/check-repository.py` and `python -B -X utf8 -m unittest discover -s tests`. Read [TEAM.md](TEAM.md) and [AGENTS.md](AGENTS.md) before building the launcher, updater, or publisher, and follow the member file policy and commit checks. Retain original third-party licenses and attribution.

The README is available in Simplified Chinese and English. Detailed technical documentation is currently primarily in Simplified Chinese.

<a id="community"></a>
## Community and feedback

**Discord: planned; no invite is available yet.** A real invite link will be published in both README versions once the server is ready.

Project updates and further information: [狗屁王 on Bilibili](https://space.bilibili.com/56553122). Report problems through this repository's [Issues](https://github.com/Auth3r/TFD-offline/issues) in Simplified Chinese or English.

Include your version, reproduction steps, expected and actual results, and only the necessary log excerpts with personal information removed. Do not publicly upload account databases, complete saves, login credentials, or private logs.

This is an unofficial community project with no affiliation to the game's official team. See [NOTICE.md](NOTICE.md) for source, attribution, and distribution boundaries.
