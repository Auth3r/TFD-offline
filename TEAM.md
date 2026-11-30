# 成员准备与维护

本主线使用 Python 后台、WinForms/.NET Framework 4.8 桌面界面与独立更新器，版本唯一源为 `updates/ReleaseIdentity.cs`。不再把旧 Rust 核、旧账号路径或旧 CMD 回归当成本版本入口。

当前版本为0.3.0稳定版 / Build20261201.5 / stable，native精确范围为15模块、99项必要代码签名。破墙者出现及本轮功能恢复、普通商店分类与购买落库已实测确认；不扩大到全部奖励、完整结算、扣款差额、重登或全玩法均验。preview.3空Boss失败保留，preview.4的受限模式选择通过实测后转正。`preview`只表示测试版，后续版本与验收范围按 `CHANGELOG.md` 递增记录。

继续沿用自己的隔离账号、客户端缓存与原生流程，不改全局时钟、跳过资格、伪造Boss或奖励。构建时冻结后台中的静态待验记录不回写，当前验收以更新日志的具体范围为准。

普通成员从 GitHub Releases 获取已审完整程序，自备匹配游戏。源码开发者按 README 准备外部运行资源；不要复制维护者目录、原档、缓存或运行环境进 Git。所有依赖以实际适配器检查与 `requirements-runtime.txt` 为准。

启动前需要自己的有效配置和兼容进度。缺配置时窗口仍可打开，选择存档和查看设置不依赖环境向导。空目录的新档准备、已拥有的独立测试副本和旧档认证导入是不同操作，不能偷偷替换来源或覆盖现有库。

新增源码先更新 `repository-files.json`；成员集以逐文件白名单和生成的忽略规则为准。单文件8MiB、成员树16MiB是上限，不是复制许可。大型资源仅在 `backend/external-assets.json` 登记精确摘要，使用 Release 提供的完整资源。

程序构建只写本源码候选的 `app/bin`、`updater/bin`、`publisher/bin`。正式登记的两个小程序位置为 `app/bin/GPW.Client.exe` 和 `updater/TFD.Updater.exe`；构建产物经摘要登记后由维护者明确集成，不能拿临时测试 EXE 冒充交付。

发布私钥、GitHub 凭据和个人 `*.local.xml` 不入库。发布者只推本次审过的 main 和 Release tag，不镜像旧仓库历史或其他 refs。免费与禁止商业化声明、原作者和贡献者署名必须保留，第三方原许可不得改写。
