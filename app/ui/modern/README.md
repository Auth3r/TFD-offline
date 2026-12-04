# TFD Offline 新界面

界面来自 `TFD-Launcher-UI-Handoff-20261204.zip` 中的布局与深浅色样式，接入当前 WinForms 启动器。这里只保留展示和导航；启动、预检、停止、游戏文件校验、存档管理、旧档导入及配置写入继续由 P8 完整启动器处理。版本管理、存档操作和当前后端适用的高级设置都在所选界面内完成；版本管理直接展示真实签名检查、本地导入、下载/取消、安装与回退状态，不切换整个窗口到另一种界面。更改昵称使用当前所选存档的改名接口，界面不直接读写账号表。

运行 `Start-Desktop.cmd` 或 `app/bin/GPW.Client.exe`，首次声明后默认显示新版。首页和设置页可切换深色、浅色；两种界面都只在“设置 → 界面 → 界面样式”中选择新版或经典；不在页头或侧栏另放切换入口，切换保留当前页面。选择保存在本机 `data/desktop/settings.xml`，不改共享环境配置。缺少系统 Microsoft Edge WebView2 运行时时自动显示经典界面，启动器仍可打开。SDK 与界面资源嵌入同一个 EXE；SDK 来源与原许可见 `app/vendor/webview2/`。发布版本与 Build 由原有 ReleaseIdentity 统一提供，不使用样式交接包的示例版本。

原包面向另一套安装布局，其 `offline_entry.py`、配置重写、账号查询、演示日志、随机遥测、更新下载与独立外壳均未采用。ZIP 没有包含其 CSS 引用的 `backend/assets/launcher-poster.jpg`；现已从项目已有发行资料 `outputs/TFD Offline/backend/assets/launcher-poster.jpg` 复用同一张 173638 字节原图，作为顶部及全屏背景。`assets/game-icon.png` 与 `assets/app.ico` 原样取自交接 ZIP，分别用于界面标识和 Windows 图标。只登记这三张必要素材，未复制发行目录；素材随 EXE 嵌入，不请求外部图片、字体或网络。

顶部“更换背景”和设置页可选择自己的 PNG/JPEG，并可“恢复原版海报”。图片先实际解码，再保存为本机 `data/desktop/modern-backgrounds/` 中的独立 PNG；只记图片标识，不记原图路径，不改用户原图。选择在切换深浅色、返回经典及重开窗口后保留，保存失败保留原选择。缺失或损坏的自选背景只回退原版海报，不影响启动与当前运行会话。

主页硬件卡读取宿主每 2 秒采集的 CPU 占用、内存占用、GPU 温度及磁盘空间占用。只有 `hardware.sequence` 变化才追加曲线，最多保留 30 个实际采样点；缺失值显示「—」并保留曲线断点，不用随机值或零补齐。GPU 传感器未提供时，其余可用读数继续显示。采样状态只影响硬件展示，不控制本局游戏生命周期。

GPU 温度按现有驱动读取：NVIDIA 使用系统 NVML，AMD 使用系统 ADL2。现代 Radeon 可由只读 PMLog EDGE 传感器返回摄氏温度；旧接口只采用文档明确的单位，未明确的原始值只留作诊断。接口声明来源为 [AMD 官方 ADL SDK](https://github.com/GPUOpen-LibrariesAndSDKs/display-library/tree/master/include)。不安装驱动、不读取项目目录中的驱动 DLL，不修改频率、风扇或功耗。`hardware.gpuSource` 保留成功接口及返回码，卡片显示实际显卡名称。开发验收可设置 `TFD_TEST_EXPECT_GPU` 为本机显卡名称的一部分，要求连续两次真实温度和界面显示均通过。

主页和设置页都提供「选择游戏程序」入口，指向游戏安装目录中的 `M1\Binaries\Win64\M1-Win64-Shipping.exe`，不选择游戏根目录启动器。宿主负责选择与指纹校验；未选择时只展示相对路径引导，页面不写配置。本局运行中暂停重新选择。

`launcher.js` 通过 `window.chrome.webview.postMessage({ action, value })` 发送固定动作。宿主通过 WebMessage 推送真实状态，前端交给 `window.TFD.render(state)` 显示；初次收到状态前动作保持禁用。运行中锁定目录和启动参数，主题与设置中的界面样式选择仍可使用。页面或状态连接失败仅返回经典界面，不改变游戏生命周期。`window.TFD.showPage(name)` 和 `window.TFD.setTheme(name)` 可用于有界的界面检查。

项目署名以根目录 `NOTICE.md` 为准：原始源码作者「呵」、维护者「狗屁王」、贡献者「星⭐空、~」。交接包说明其按钮与卡片语言参考 Uiverse.io / galaxy 社区组件，样式保留原包来源注释。本次未将交接包中的额外项目署名推定为已有源码归属。

独立界面回归：`app/build.cmd /t:UiTest /v:minimal` 在新建的隔离成员布局编译实际应用库与嵌入 WebView，验证真实页面、背景和同风格管理导航；另起独立检查进程验证缺失浏览器运行时的经典界面回退。该目标不加载本机配置、原账号库、后台服务或真实游戏；默认 Python `/t:Test` 目标保留。用户自选背景和 WebView 缓存只落在本地桌面数据目录，不属于成员清单。

统一管理页验收另用 `app/tests/UnifiedManagementTests.cs`，在新建自有布局加载实际交付EXE、点击真实WebView、读回设置并消费正式签名本地包。冻结旧P3作为会隐式切旧界面的红例；只有显式样式选择和Runtime故障可切换外观。签名载荷不为测试重写，公网下载未跑不能写成通过。
