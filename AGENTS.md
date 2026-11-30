# TFD 协作工程

- 先读 README.md、TEAM.md、NOTICE.md、repository-files.json 和 member-components.json。本文适用于当前干净的 Python/WinForms 主线，不从旧私有 Rust 分支移入历史或私人资料。
- 保护原账号、原档、现用程序、配置与缓存。只在明确授权的独立候选内修复；SQLite 使用一致性副本，不覆盖、回滚原档或拿维护者库作默认种子，保留认证和真实写入隔离。
- 观察失败只表示缺证，连接关闭只表示该连接结束；游戏退出须有本局进程身份和实际退出证据。普通观察、解码或日志失败不得自动关游戏。宿主结束必须单列，不能记成自然退出或正常保存。
- 用户手动游戏时不抢窗口、不发输入。停止只针对本局 PID、创建时间、映像或持有的 owned Job；不按名字批量清理，不改全局策略、代理或系统设置。
- 复用已有 Python 启动链、所选账号、UserDir、客户端缓存和 owned 生命周期；只修最早有证缺口，不重造启动器或保护器。UI 保留 WinForms/.NET Framework 4.8，不引入 WebView。
- 启动器缺配置也要能打开，缺必要配置/账号/资源必须阻止游戏启动。不同存档的选择、独立测试复制与旧档导入都沿用明确流程，不自动回退或重建已有库。
- 后台目标59784与历史内容/协议来源a601分别登记；不改资源 metadata 冒充新版。本轮 native manifest 登记15模块与99项必要代码签名，是精确白名单，未移植模块不得全量启用。
- `backend/source-manifest.json` 描述完整301成员，源码仓库仅保留小代码与必要协议合同；大型资源在 `backend/external-assets.json` 引用并由已审 Release 提供。缺资产应如实拒绝，不删字段、吞尾字节、填0或空数组绕过严格解析。
- 版本统一由 `updates/ReleaseIdentity.cs` 提供；启动器、更新器、发布器共用签名和路径合同。检查与下载直接使用本仓库 GitHub Releases。更新不关闭游戏，不覆盖个人配置/数据/缓存；程序回退不回滚存档。
- `preview` 明确表示测试版；通过本轮既定实测验收后转为无后缀稳定版，同步推进版本、Build、FileVersion与渠道，并更新 `CHANGELOG.md` 的修复和验收范围。不得同版本换源覆盖失败产物；构建时静态记录与后续实测结论分开保留。
- 新增成员文件须先更新 repository-files.json，再用 tools/check-repository.py --write-list 生成忽略规则与精确清单；禁止 git add 整个目录。提交前运行 --staged 与对应 hook，拒绝后修复原因，不绕过检查。
- 单文件8MiB、成员树16MiB；禁止私人数据库、WAL/SHM、原始捕获、日志、截图、运行时、游戏、大型 catalog、私钥、凭据、历史 Git 对象进入成员集。不能把检查当前文件集当作历史安全承诺。
- 用户未明确授权时不提交、推送、发 Release 或更改远端设置。已授权发布仅限本轮审阅的 main 和版本 tag，不能推旧 refs、重写历史或导入私有归档祖先。
- 免费、禁止未经授权商业化、作者呵、维护者狗屁王、贡献者星*空与~的声明保持明显；不改写第三方原许可证。
- 检查结果分开报告：工具、连接、原生消费、实际地图/角色操作、持久化和重登；离线通过不等于玩法完成。必要验证覆盖本次变更，失败原始证据保留在 Git 之外。
- 0.3.0稳定版的本轮实测已确认破墙者出现/功能恢复、普通商店分类和购买落库。保留preview.3空Boss失败和后继模式选择命中，不把count2或日志选中单独当玩法成功；不扩大到全部Boss奖励、完整结算、精确扣款差额、重登或全玩法已验。当前范围记入 `CHANGELOG.md`，不回写冻结后台中的构建时待验记录。

| 发布规则 | 自动检查 |
| --- | --- |
| stable使用纯版本号，test使用preview.N；当前版本必须写更新日志 | `tools/check-repository.py`；`test_release_channel_matches_preview_suffix` 和 `test_current_release_requires_changelog_entry` 的错误渠道/缺日志反例必须被拒绝 |
