<h1 align="center">TFD Offline</h1>

<p align="center">第一后裔离线项目 · 游戏保存与体验延续</p>
<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a></p>
<p align="center"><a href="https://github.com/Auth3r/TFD-offline/releases">下载</a> · <a href="#getting-started">开始使用</a> · <a href="CHANGELOG.md">更新日志</a> · <a href="#community">社区</a></p>

---

TFD Offline 基于原有代码开展后续维护、功能修复与版本适配，致力于 The First Descendant 的游戏保存与离线体验延续。项目提供 Windows 桌面启动器、本地 Python 后台和独立更新器。

**原始源码作者：呵**

**项目维护者：狗屁王**

**项目贡献者：星\*空、~**

原始源码由「呵」在 QQ 群分享，未提供公开项目链接。我们保留原作者署名，并分别记录后续维护与协作贡献，详见 [NOTICE.md](NOTICE.md)。

> **免费分享，禁止未经授权的商业转售、收费分发及捆绑收费。** 如果付费购买了本团队免费发布的版本，请向收费方申请退款。公开源码与免费分享不等于授予新的开源或第三方再分发许可。

## 下载与版本

请从本仓库的 **[GitHub Releases](https://github.com/Auth3r/TFD-offline/releases)** 获取已审程序。仅下载源码不能得到可直接运行的完整安装。

| 项目 | 当前版本 |
| --- | --- |
| 稳定版 | **0.5.1** · Build **20261203.8** |
| 目标客户端 | **1.4.10.773919** · Steam Build **26892955** |
| 系统 | Windows x64 · .NET Framework 4.8 |
| Python | CPython 3.14.2 x64；依赖见 [requirements-runtime.txt](requirements-runtime.txt) |

客户端指纹以 [member-components.json](member-components.json) 为准。请自行准备匹配的游戏文件；源码仓库不分发游戏资源或个人存档。

## 功能与进度

| 范围 | 当前说明 |
| --- | --- |
| 桌面启动器 | 开始游戏、存档管理、版本更新、运行日志、设置与关于 |
| 存档 | 支持独立测试副本、单文件旧档导入与昵称读档兼容，保留原档 |
| 商店与外观 | 持续维护购买、换装、染色与商品跳转；0.5.1 的商品跳转和载具改造框已收到恢复反馈 |
| 地图与玩法 | 持续修复路径点、任务、破墙者、虚空舰与净化等流程；具体实测范围见[更新日志](CHANGELOG.md) |
| 程序更新 | GitHub Releases 签名更新，稳定与测试渠道分开，支持程序回退 |
| 多人联机 | 模块保持禁用 |

项目仍在持续完善。修复记录、自动检查和实际游戏验收分别记录，不保证全部玩法均已完成。GM 工具不纳入本项目。

<a id="getting-started"></a>
## 开始使用

1. 从 [Releases](https://github.com/Auth3r/TFD-offline/releases) 获取程序，阅读对应版本说明，准备匹配的游戏与运行环境。
2. 打开启动器，在“设置”中选择自己的游戏程序与存档目录。
3. 执行“运行前检查”，按提示解决缺少的配置、资源或环境问题，再启动游戏。角色创建和选择沿用游戏原生流程。
4. 后续通过“版本更新”查询、下载并安装对应渠道的签名更新。

没有配置时仍可打开启动器、查看设置和选择存档；缺少必要配置或资源会阻止启动游戏。游戏或本局后台仍在运行时可以下载更新，安装须等待其结束，更新器不会关闭游戏。更新不覆盖个人配置、存档或客户端缓存；程序回退不回滚存档。

### 旧档导入

在存档管理中选择自己的 **`characters.sqlite3`**，核对游戏内名字、等级和进度后确认。无需提供旧账号目录、账号库或密码；程序为导入副本创建新的本地启动器账号，保留游戏 UID、昵称、创建时间与进度，不声称恢复旧凭据。

导入使用独立 SQLite 一致性副本，原档不动，已有进度先归档。新导入副本使用 v3 回执，既有 v1/v2 仍可读；旧程序可能无法读取 v3，程序回退不会替你回退数据。详细说明见 [TEAM.md](TEAM.md)。

## 源码与文档

本仓库是当前 Python 后台、WinForms 启动器、更新器与发布工具的干净源码主线，不含旧私有仓库的 Git 历史。

| 文档 | 内容 |
| --- | --- |
| [成员指南](TEAM.md) | 环境准备、存档与开发维护 |
| [更新日志](CHANGELOG.md) | 各版本修复、反馈与未验范围 |
| [组件清单](member-components.json) | 程序版本、客户端身份及校验摘要 |
| [外部资源清单](backend/external-assets.json) | 源码不附带、须从已审完整 Release 获取的运行资源 |
| [发布工具说明](publisher/README.md) | 签名发布流程与输入要求 |
| [署名与分发声明](NOTICE.md) | 原作者、贡献者、免费与第三方许可边界 |

源码不包含 Python 环境、内容库、大型资产、个人配置、账号、存档、日志或缓存。缺少运行资源时须按清单准备，不能用个人数据库或维护者存档补齐。开发配置使用 `config/python-backend.example.xml`，保留已有本机配置。

开发检查使用 `python -B -X utf8 tools/check-repository.py` 与 `python -B -X utf8 -m unittest discover -s tests`。构建启动器、更新器和发布器前请阅读 [TEAM.md](TEAM.md) 与 [AGENTS.md](AGENTS.md)，遵循成员清单和提交检查。第三方原许可证与署名须保留。

首页支持简体中文与英文切换；详细技术文档目前以简体中文为主。

<a id="community"></a>
## 社区与反馈

**Discord：筹备中，暂未开放邀请。** 建立后会在中英文首页同步公布真实邀请链接。

项目主页与后续说明：[狗屁王的 Bilibili 主页](https://space.bilibili.com/56553122)。问题反馈请使用本仓库的 [Issues](https://github.com/Auth3r/TFD-offline/issues)，简体中文与英文均可。

请提供版本、复现步骤、预期与实际结果，以及去除个人信息的必要日志片段。不要公开上传账号库、完整存档、登录凭据或私人日志。

本项目为非官方社区项目，与游戏官方不存在隶属关系。来源、署名和分发范围以 [NOTICE.md](NOTICE.md) 为准。
