# TFD Offline

**免费分享，禁止未经授权的商业转售、收费分发及捆绑收费。** 本项目公开源码不等于授予新的开源或第三方再分发许可，完整声明见 [NOTICE.md](NOTICE.md)。

原始代码作者：**呵**；项目维护者：**狗屁王**；项目贡献者：**星*空、~**。

本仓库是当前 Python 后台、WinForms 启动器、独立更新器和本地发布工具的干净源码主线。旧仓库及其个人运行历史已另行私有归档；本仓库不包含旧 Git 历史。

## 下载与适配范围

成员使用 [GitHub Releases](https://github.com/Auth3r/TFD-offline/releases) 提供的已审程序。启动器直接查询该仓库的 Releases，程序更新包和签名索引也直接从 GitHub Releases 下载。稳定与测试渠道分别选择；查询、下载和安装是不同步骤。没有可用 Release 或网络失败会如实提示，不会伪造更新成功。

当前源码版本为 **`0.3.1-preview.1` 测试版**，Build `20261201.6`，渠道 `test`；**`0.3.0` 继续作为稳定版**。`preview` 后缀只用于测试版，通过本轮实测后转为无后缀稳定版；每次变更记录在[更新日志](https://github.com/Auth3r/TFD-offline/blob/main/CHANGELOG.md)。目标客户端 `1.4.10.773919`，已核对的本机 Steam Build 为 `26892955`，主程序 SHA-256 为 `59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896`。游戏由成员自行准备，不随源码或程序包分发。

这是本地离线运行方案。已有验证包括原生新档创建、部分普通任务与同档恢复、本地匹配入场、普通怪及阻击战地面掉落和拾取；这些结果不代表全部地图、任务、奖励模式或多人功能均已完成。

本版登记15模块、109项必要代码签名，保留原99项并新增活动查询10项及16个服务虚表槽校验。测试候选补齐Standalone每日次数/入侵轮换查询、回包与空或过期缓存初始化，不改玩法资格、排期、时间或奖励；每日灰显恢复、400%进图、每周玩法和冰霜少女仍待群友实测，不把离线检查当作可玩结论。

上个稳定版已实测确认破墙者从公共地图自然进入专用战场后正常出现、功能恢复，以及普通商店分类显示与购买落库。破墙者仅在精确所属账号、Standalone、专用地图/实例且缺少game选项时选择原生战斗模式；商店保留真实商品归属与原UTC销售窗口。不改全局时间、不把充值商品改成普通商品、不直接生成Boss，也不全开未移植模块。

preview.3进入专用地图仍无Boss的失败已保留，preview.4补充模式选择后通过本轮实测并转正。本轮结果不扩大为全部Boss奖励、完整结算、精确购买扣款差额、重登或全部玩法均已验收；刷新计数、模式选中日志与实际Boss出现分别记录。后台清单中的构建时静态待验说明保持原样，当前验收范围见[更新日志](https://github.com/Auth3r/TFD-offline/blob/main/CHANGELOG.md)。

## 源码与运行资源

源码仓库不包含 Python 环境、游戏、内容库、大型数据资产、任何人的账号、存档、配置、日志或缓存。`backend/source-manifest.json` 保留完整301成员的真实摘要；[backend/external-assets.json](backend/external-assets.json) 列出未入 Git 的21项运行资源。它们必须来自已审完整 Release，不能拿个人数据库或维护者存档补齐。

只克隆源码不会得到可直接游玩的完整安装。缺少内容库或资源时预检会拒绝；不会跳过摘要、填空数据或回退到其他档。历史资料的 a601 指纹表示内容和既有协议捕获来源，不冒充新版59784目标程序。

运行环境为 Windows x64、.NET Framework 4.8、CPython 3.14.2 x64，以及 `requirements-runtime.txt` 中登记的依赖。Python 运行时按完整发行布局置于 `runtime/python.exe`；不要把系统环境或大型运行时目录提交到 Git。

`config/python-backend.example.xml` 是无个人路径的样例。源码开发时仅在目标 `.local.xml` 不存在时复制它，保留成员已有配置；完整首次安装包负责提供对应默认布局。更新包不覆盖 `config/`、`data/`、日志、缓存或游戏资源。

## 本地使用

启动器保留开始游戏、存档管理、版本更新、运行日志、设置、关于六页。先在设置中选择经过指纹校验的自己的 M1 程序与存档目录，再执行运行前检查。角色创建和选择沿用游戏原生流程。

测试版可从自己的档建立独立一致性副本，测试进度单独保存。旧档导入要求真实账号验证与角色确认，完整解析已提交 WAL；不会因为存在陈旧 WAL/SHM 文件就误判占用，也不会绕过真实写锁。原档保留，不能把其他成员的库当默认种子。

签名更新的发布公钥来自随程序登记的可信锚或本机可信配置，不能从待验包自动信任公钥。游戏或本局后台仍活动时可下载，安装要等待其结束；更新器不会关闭游戏。程序回退不回滚存档。

## 构建与检查

在 Windows 的源码根执行：

```powershell
./app/build.cmd /t:Build /v:minimal
./updater/build.ps1
./publisher/build.ps1
python -B -X utf8 tools/check-repository.py
python -B -X utf8 -m unittest discover -s tests
./updater/test.ps1
```

启动器、更新器和发布器共用 `updates/ReleaseIdentity.cs`。`publisher/README.md` 说明签名发布输入；私钥必须放在源码、候选和发布输出之外，不能进入客户端或 Git。

提交前先更新显式成员清单，执行 `tools/check-repository.py --write-list`，按生成的精确清单暂存，再执行 `tools/check-repository.py --staged`。本地 hook 安装方式见 `tools/install-repository-hook.ps1`。检查拒绝须修复原因，不能跳过 hook。

离线检查、协议回包、进程退出码、客户端消费、实际玩法和保存恢复分别记录。观察缺证不等于游戏失败，宿主结束不能写成自然退出。
