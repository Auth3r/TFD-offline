# 本地签名发布工具

当前稳定版本为 0.5.0 / Build 20261202.21 / stable，整合 0.4.1-preview.1 至 preview.8 的最终修复。完整的 301 项后台成员、30 个原生模块和 287 项代码签名一起冻结。版本、改动和验收范围见根 CHANGELOG.md。

本工具从明确审过的完整程序候选生成更新包和签名索引，不上传、不替换现用程序或创建个人档。使用 `./build.ps1` 构建；`-Fixtures` 同时构建合成验证入口。发布器、启动器、更新器共用 `updates/ReleaseIdentity.cs` 和 `updates/*.cs`。

正式候选需有完整301项后台代码与运行资源。Git源码不包含21项大型资源；维护者须按 `backend/external-assets.json` 从已审资源恢复干净候选。不得递归收集现用个人目录，更不能把账号库、日志、缓存或私钥当程序成员。

此前0.3.3 / Build20261202.3 / stable由群友反馈可用的净化preview.2转正，合入选存档直接导入补丁。17模块、141项代码签名和服务槽范围保持；只合导入相关代码，不从独立0.3.2补丁回退玩法。发布输入按真实摘要合并稳定版、净化preview及独立导入补丁的完整前驱，不能因两个包同名preview.2就当作同一来源。新v2导入回执在旧0.3.2或未合入补丁的净化preview中不可读，已知问题须明确：退程序不退数据，重装0.3.3继续读取。

`preview`只用于测试版；通过既定实测验收后发布无后缀稳定版并推进版本、Build、文件版本和渠道，同步更新根 `CHANGELOG.md`。不得用同一已发布版本替换不同源码产物，发布说明需如实列出修复与验收边界。

输入合同为 `tfd.publish-input.v1`，包含已审独立 `candidate_root`、完整 `source_identity_sha256`、`source_manifest_sha256`、`source_roster_count=301`、`key_id`、渠道、更新说明、测试重点、已知问题、最终GitHub Releases包地址及精确 `program_files`。每项声明相对路径、大小、SHA-256、可替换的既有摘要与 `allow_missing`。渠道必须匹配实际版本。

私钥必须为源码、候选和输出之外的外部RSA私钥XML，只读使用。客户端仅登记可信公钥，私钥和GitHub上传凭据不进入客户端、Git或Release。程序重新核验301成员、适配器pin、native精确白名单及两个实际EXE版本和文件摘要，再签名生成产物。

生成结果包括 `program-update.zip`、`update-index.json`、仅公钥的 `publisher-public-key.xml` 与 `publish-report.json`。ZIP内为同一签名合同及声明成员，无外层目录；独立签名索引包含最终ZIP大小、SHA和包内签名清单摘要，没有自指摘要。

正式文件直接发布到 https://github.com/Auth3r/TFD-offline/releases 。启动器通过GitHub Releases API选择对应渠道和资产，再验证可信发布公钥、签名与全部文件；不会从待验包自动信任公钥。普通分享链接仅支持手动下载后导入，不作为内置查询/下载源。

更新包不更新Python运行时、游戏或个人config/data/logs/cache。唯一允许的SQLite程序资产为完整合同中的只读内容库，图片资源也按精确路径登记，不开放任意ZIP。首次安装完整程序和程序更新包不同，后者要求已有兼容运行时及schema23进度。测试版须在全部程序成员的前驱摘要中保留正式稳定版对应摘要；最低更新器版本与实际程序程序集版本分别登记，兼容现有合同的本版最低要求仍为0.3.0.0。

合成夹具可在构建后运行 `./bin/TFD.Publish.Fixtures.exe <本源码根绝对路径>`；夹具仅生成自己的临时数据，不需要个人库或大型内容库。程序回退不回滚存档，更新不杀游戏。免费分享、禁止未经授权商业化及第三方原许可声明见根目录NOTICE.md。
