# TFD 协作工程

- 对外名称只用 TFD Offline；旧内部文件名和命名空间不作为品牌或维护者别名。中英文首页首屏须分别列明原始作者、维护者及两位贡献者，署名与 NOTICE.md 一致。
- 先读 README.md、TEAM.md、NOTICE.md、repository-files.json 和 member-components.json。本文适用于当前干净的 Python/WinForms 主线，不从旧私有 Rust 分支移入历史或私人资料。
- 保护原账号、原档、现用程序、配置与缓存。只在明确授权的独立候选内修复；SQLite 使用一致性副本，不覆盖、回滚原档或拿维护者库作默认种子，保留认证和真实写入隔离。
- 观察失败只表示缺证，连接关闭只表示该连接结束；游戏退出须有本局进程身份和实际退出证据。普通观察、解码或日志失败不得自动关游戏。宿主结束必须单列，不能记成自然退出或正常保存。
- 用户手动游戏时不抢窗口、不发输入。停止只针对本局 PID、创建时间、映像或持有的 owned Job；不按名字批量清理，不改全局策略、代理或系统设置。
- 复用已有 Python 启动链、所选账号、UserDir、客户端缓存和 owned 生命周期；只修最早有证缺口，不重造启动器或保护器。UI 保留 WinForms/.NET Framework 4.8，不引入 WebView。
- 启动器缺配置也要能打开，缺必要配置/账号/资源必须阻止游戏启动。不同存档的选择、独立测试复制与旧档导入都沿用明确流程，不自动回退或重建已有库。
- 后台目标59784与历史内容/协议来源a601分别登记；不改资源 metadata 冒充新版。当前独立候选登记30模块、287项必要代码前缀（原277有序保留，含剩余单机71并新增外观UI8），保留原有全部活动/完成/重登/三链/礼包合同，另核剩余单机38项类型/服务槽。联机4桥、纯诊断5项与撤回日历仍禁用；gameplay_observer仅恢复已拥有模组推荐预览，不恢复旧被动任务诊断。不得全开、改时间/资格或伪造奖励。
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
| 原生扩展保留旧141及活动/完成/重登合同，在原277之后新增外观UI8前缀的30/287精确范围（原单机71前缀/38槽保留） | 成员检查与发布器对照固定集合；缺项、错值、重复、伪计数的因果反例必须被拒绝 |
| 改昵称后继续读取同一进度，原UID/创建记录/schema与导入证据保护保留 | `tests/test_nickname_binding.py`；真实旧binder改名反例须失败，不能用还原昵称或导入GM工具代替修复 |
| 净化自动难度不变成世界手动选择，冷登录不依赖点击刷新进度 | `tests/test_native_difficulty_and_erosion_bootstrap.py`执行实际JS控制流，固定旧3dace反例与新回归；Node/Git缺失时明确跳过，不冒充原生UI验收 |
| 难度模块的两处函数中段拦截使用指令探针，不能装成会拦截返回的函数调用监听 | 同一回归检查实际attach回调形式，固定拒绝withdrawn preview.1原样错误写法；API合同与51项替代原生调用的逻辑检查均不冒充真实加载验收 |
| 旧档由成员明确选择并确认后导入独立副本；v2选择回执不得伪称旧密码已验证，旧v1仍可读且UID/创建记录/schema/回执边界保持 | `tests/test_selected_legacy_import.py`检查两种回执兼容及错误身份、伪验证和篡改拒绝；合入后另验实际交付界面导入及同档冷读 |

| 季票同目标递增梯级可并行推进，真实前置/活动期/epoch仍有效，重报不重复发奖且冷读保留 | `tests/test_season_challenges.py`使用已审外部内容模板与新建SQLite合成账号执行真实refresh/advance_quests；缺资源明确跳过，不冒充通过 |
| 任务回调只在真实SQL提交后恢复一次，背包回包按实际宽度读取，要塞保留原生交互许可 | `tests/test_mission_settlement.py`、`test_mission_runtime_ack.py` 与 `test_native_three_chains.py`；实际JS替代原生API的控制流不等于游戏验收 |
| 60上限时混合礼包饱和赠栏可跳过，原生容量门仅跳过已拥有角色，真实新增角色/纯栏位与原子付款边界保留 | 真实SQLite购买回归与shop JS夹具分别验证；全局及发布器pin新增6函数与3精确caller前缀，缺项/错值/伪计数拒绝 |
| 名称设置桥在中央签名门之后、原生AccountLoaded广播之前；整包只拼接30项已审功能，不复活撤回日历/诊断 | `tests/test_remaining_bundle.py`执行真实过滤器与真实拼接语句，检查顺序/明确排除集合并编译整包JS；错误旧顺序须被拒绝 |
| UI/组件/玩家控制器按真实对象ABI取World，周奖必须有账号加载触发，ETA使用真实UTC窗口，推荐只预览已拥有模块 | `tests/test_remaining_native_chains.py`及静态函数/类型/字段证据分别验证；原生调用替身不等于实机通过 |

| 导入只需一个characters.sqlite3，不查找配套账号库；自动创建本地身份且不声称恢复旧凭据，游戏身份/进度与原文件保留 | tests/test_selected_legacy_import.py验证v1/v2/v3读取、改名及身份/回执拒绝；独立实际导入与交付界面验证单文件、原档摘要/mtime、WAL、冷读及现有进度归档 |
