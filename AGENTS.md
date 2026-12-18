# TFD 协作工程

- 先读 README.md、TEAM.md、NOTICE.md、repository-files.json 和 member-components.json。本文适用于当前干净的 Python/WinForms 主线，不从旧私有 Rust 分支移入历史或私人资料。
- 保护原账号、原档、现用程序、配置与缓存。只在明确授权的独立候选内修复；SQLite 使用一致性副本，不覆盖、回滚原档或拿维护者库作默认种子，保留认证和真实写入隔离。
- 用户未特别说明时，“报错”默认表示返回标题；仍须以日志分别核实请求、连接和进程状态。
- 观察失败只表示缺证，连接关闭只表示该连接结束；游戏退出须有本局进程身份和实际退出证据。普通观察、解码或日志失败不得自动关游戏。宿主结束必须单列，不能记成自然退出或正常保存。
- 用户手动游戏时不抢窗口、不发输入。停止只针对本局 PID、创建时间、映像或持有的 owned Job；不按名字批量清理，不改全局策略、代理或系统设置。
- 复用已有 Python 启动链、所选账号、UserDir、客户端缓存和 owned 生命周期；只修最早有证缺口，不重造启动器或保护器。UI 保留 WinForms/.NET Framework 4.8，按用户明确选择嵌入已核WebView2展示层，并保留经典回退；后台和启动/签名更新链不换栈。
- 启动器缺配置也要能打开，缺必要配置/账号/资源必须阻止游戏启动。不同存档的选择、独立测试复制与旧档导入都沿用明确流程，不自动回退或重建已有库。
- 当前候选后台目标efd81d88（786341）与历史内容/协议来源a601分别登记；不改资源 metadata 冒充新版。当前独立候选继承P7，登记30模块、341项必要代码前缀与203槽（原335顺序保留，另有10项可选世界代码入口，其中6项为侦查文字缓存入口），保留原有全部活动/完成/重登/三链/礼包合同，另核剩余单机38项类型/服务槽。入口按已审预览范围批准（786341 新清单在签核中），尚未发布或实机验收；0.7.1 的验证仅代表上一版。联机4桥、纯诊断5项与撤回日历仍禁用；gameplay_observer仅恢复已拥有模组推荐预览，不恢复旧被动任务诊断。不得全开、改时间/资格或伪造奖励。
- `backend/source-manifest.json` 描述完整307成员，源码仓库仅保留小代码与必要协议合同；大型资源在 `backend/external-assets.json` 引用并由已审 Release 提供。缺资产应如实拒绝，不删字段、吞尾字节、填0或空数组绕过严格解析。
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
| 原生扩展保留旧141及活动/完成/重登合同，保留P3原318顺序与P8的30模块/341前缀/203槽精确范围（原单机71前缀/38槽保留） | 成员检查与发布器对照固定集合；缺项、错值、重复、伪计数的因果反例必须被拒绝 |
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

| 已支持旧格式22只在owned副本用既有migration023升级，所有原表原行必须保留；昵称仍可改，未知版本不能冒充损坏 | `tests/test_selected_legacy_import.py` 的PreviousSchemaImportTests覆盖预览原档保护、完整原行、真实任务修复敏感档、虚标结构及改金币SQL回滚；现有昵称/WAL/身份回执回归保留 |

| 后台/原生回归规则 | 自动检查 |
| --- | --- |
| 原生数组头中的地址不保活独立Frida分配；延后请求的元素内存必须仍由JS持有，未知类型拒绝不放宽 | `backend/tests/test_daily_refetch_lifetime.py` 在真实Frida默认引擎和无害自有进程做GC，实际P3旧初始化须失败；永不回收的内存替身不能证明该生命周期 |
| 核桃成功回调可重建footer；请求关联用原页/数据/账号及代际，当前逻辑Back单独核验 | `tests/verify_vault_additional.js` 模拟原生body重建Back及复用指针新代际，旧P3须失败；换页/账号/奖励、失败ACK仍不得处理 |
| V15入世兼容须验证实际2900及必要后续查询，旧赛季Level/Exp保留；1400单独通过不算入世修复 | `tests/test_v15_season_entry.py` 核精确旧形状、首次关联、无活动季后再关联、冷读与正常换季边界；原P3 2900失败事实保留 |

| 宣称支持的前代必须实际完成更新安装；验签/暂存通过不等于安装通过，完整包与更新包分别交付 | CASE-20261204-08-p3-p5-install/verify_actual_upgrade.py以真实P3副本复现P5的README拒绝，再对新包实际Install及312项冷读，并验证未知README仍拒、个人哨兵不变；predecessor_contract.py只使用已验发行hash |

| ETA必须覆盖无目录请求的原生IsOpen消费，保留系统/原生时间语义；保底意图退休必须覆盖首次factory且不重复绑定 | verify_rotation_shop_bridge.js旧无请求序列失败、新候选及同步重入/关闭UTC边界；verify_vault_additional.js旧首次序列失败，新sender/ACK/factory/updater与并发/代际边界；不当作实机通过 |

| 侦查编号恢复或认证绑定建立时，仅同步当前仍绑定同一目标的原生标签；不重复重绑、不硬编码文字或触任务状态 | tests/verify_outpost_marker_bridge.js保留旧桥缓存反例及新候选的对象复用/换页/身份/原生FString生命周期边界；仅替身控制流不冒充实机通过 |
| 已撤回的Explosion注册中段0x43e61da不再安装监听，原生序号不由该补丁修改；其他Steal/Interaction及缓存修复保留 | tests/verify_outpost_marker_bridge.js的--retired-hook-counterexample须拒绝原0.6桥；完整回归另核原有编号及缓存行为，不代替游戏验收 |
| ETA截图参考货单使用真实物品定义、独立SKU与原有每周限购，不猜裁切商品或皮肤包内容 | CASE-20261204-10-scout-eta-catalog的独立实际602/SQLite验收逐项对照35个已核商品、跨周、三币和容量；记录剩余礼包/裁切条目，不能声称实时官服全表 |

| 中文昵称只经存档管理正式动作修改当前账号name，保留登录身份、导入凭据与其他进度 | tests/test_account_rename.py真实22导入、中文连续改名、冷读/严格wire及双锁拒绝；app/tests/ModernIntegrationTests.cs验证实际WebView入口，交付前另验正式EXE→Python→SQLite，不以委托替身冒充持久化 |
| 新样式只迁移展示层，原P8启动/停止/签名更新与退出确认保护保持；已核SDK和素材不得变成通用二进制准入 | UiTest的真实深浅色/同风格管理页/缺Runtime/待退出确认反例；tests/test_repository.py逐项SHA与额外DLL、图片、图标拒绝 |

| 现代版的版本/存档/高级设置不能隐式切换经典界面；两种界面只从设置→界面选择样式，禁止侧栏/页头快捷入口 | app/tests/UnifiedManagementTests.cs 真实WebView从冻结旧P3复现管理页切旧UI红例，新页连续操作、正式签名包消费、样式留页/冷读及两种设置入口回归；缺Runtime的失败回退另测，不混作用户选择 |

| 一键清理只处理已知自有临时/历史日志/未使用更新cache，保留存档配置及jobs/transactions/回退和prepared；链接/占用/未知恢复跳过，不能为清理关闭游戏 | app/tests/MaintenanceCleanupTests.cs 在CASE14/qa合成文件中实际删除，验证字节/幂等、嵌套所选存档、链接外部、只读/占用、真实安装锁与坏恢复记录；UnifiedManagementTests真实settings入口与当前prepared保留 |

| 正常更新只核验签名目标和受管路径，旧文件按实际字节备份；缺失程序文件可补齐。README禁止入程序更新清单；兼容字段仅供已发行旧更新器首次升级 | `updater/test.ps1`运行真实签名/更新/回退/中断恢复夹具；publisher含README输入必须拒绝。新v2事务与旧v1严格恢复校验均须保留 |
