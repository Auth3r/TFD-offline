using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed partial class MainWindow
    {
        private Panel home, savesPage, versionsPage, logsPage, settingsPage, about;
        private Panel runtimePanel, advancedSettings, pageHeader;
        private Button advancedToggle, launchGame, stopGame, inspectGame, preflightGame;
        private Button browseDirectory, chooseSaveDirectory, legacyButton, createTestSave, useTestSave;
        private readonly System.Collections.Generic.Dictionary<string, Panel> pages = new System.Collections.Generic.Dictionary<string, Panel>();
        private readonly System.Collections.Generic.Dictionary<string, Button> navigation = new System.Collections.Generic.Dictionary<string, Button>();
        private Label directoryFeedback, savedPath, footer, runtimeStage, pageTitle, windowState;
        private Label homeSave, homeGame, saveSummary, testProfileStatus, captureNotice, homeSaveDetail;
        private TextBox directoryInput, saveDirectoryInput, runtimeLog;
        private ComboBox worldVariant;
        private CheckBox captureFrames, observeMinimal, observe164, echoCompatibility;
        private Timer runtimeTimer;
        private readonly ToolTip optionHelp = new ToolTip { AutoPopDelay = 15000 };
        private string currentPage = "home";
        private ComboBox interfaceStyleSelector;
        private Button maintenanceClean;
        private Label maintenanceStatus;
        private bool projectingInterfaceStyle;
        internal string CurrentPageForCheck { get { return currentPage; } }

        public MainWindow(ClientApplication application)
        {
            app = application;
            Theme.Apply(app.Themes.Resolve(app.Settings.ThemeId));
            SetProductIcon();
            SuspendLayout();
            Text = ProductInfo.Name;
            Name = "mainWindow";
            ClientSize = new Size(1040, 680);
            MinimumSize = new Size(960, 630);
            KeyPreview = true;
            KeyDown += delegate(object sender, KeyEventArgs e)
            {
                if (e.KeyCode == Keys.F1) { Navigate(true); e.Handled = true; }
                if (e.Control && e.KeyCode >= Keys.D1 && e.KeyCode <= Keys.D6)
                {
                    string[] keys = { "home", "saves", "versions", "logs", "settings", "about" };
                    NavigatePage(keys[(int)e.KeyCode - (int)Keys.D1]); e.Handled = true; e.SuppressKeyPress = true;
                }
            };

            Panel side = new Panel { Name = "sidebar", Dock = DockStyle.Left, Size = new Size(184, 680), BackColor = Theme.Sidebar };
            Controls.Add(side);
            Theme.Label(side, "TFD", "brand", 22, 27, 78, 39, 20, true);
            Theme.Label(side, "OFFLINE", "brandSubtitle", 104, 39, 70, 24, 10, false).ForeColor = Theme.Accent;
            string[] ids = { "home", "saves", "versions", "logs", "settings", "about" };
            string[] texts = { "开始游戏", "存档管理", "版本更新", "运行日志", "设置", "关于" };
            string[] names = { "homeNavigation", "savesNavigation", "versionsNavigation", "logsNavigation", "settingsNavigation", "aboutNavigation" };
            for (int i = 0; i < ids.Length; i++)
            {
                string key = ids[i];
                Button button = Theme.Button(side, texts[i], names[i], 12, 105 + i * 48, 160, false);
                button.Height = 40; button.TextAlign = ContentAlignment.MiddleLeft; button.Padding = new Padding(14, 0, 0, 0);
                button.BackColor = Theme.Sidebar; button.FlatAppearance.BorderSize = 0;
                button.Click += delegate { NavigatePage(key); };
                optionHelp.SetToolTip(button, texts[i] + "（Ctrl+" + (i + 1) + "）");
                navigation.Add(key, button);
            }
            Label version = Theme.Label(side, "v" + ProductInfo.Version + "\r\nBuild " + ProductInfo.BuildNumber, "sidebarVersion", 22, 521, 152, 52, 10, false);
            version.ForeColor = Theme.Muted; version.Anchor = AnchorStyles.Bottom | AnchorStyles.Left;
            Label owner = Theme.Label(side, "项目维护者：" + ProductInfo.Maintainer + "\r\n项目贡献者：" + ProductInfo.Contributors + "\r\nTFD Offline", "maintainer", 22, 584, 152, 72, 10, false);
            owner.ForeColor = Theme.Muted; owner.Anchor = AnchorStyles.Bottom | AnchorStyles.Left;

            Panel content = new Panel { Name = "content", Dock = DockStyle.Fill, Size = new Size(856, 680), Padding = new Padding(28, 24, 28, 14) };
            Controls.Add(content); content.BringToFront();
            pageHeader = new Panel { Name = "pageHeader", Dock = DockStyle.Top, Size = new Size(800, 58) };
            pageTitle = Theme.Label(pageHeader, "开始游戏", "pageTitle", 0, 0, 340, 38, 20, true);
            windowState = Theme.Label(pageHeader, "游戏未启动", "windowState", 410, 12, 390, 28, 10, false);
            windowState.TextAlign = ContentAlignment.TopRight; windowState.ForeColor = Theme.Muted;
            windowState.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            Panel footerPanel = new Panel { Name = "footerPanel", Dock = DockStyle.Bottom, Size = new Size(800, 38), Padding = new Padding(0, 12, 0, 0) };
            footerPanel.Paint += delegate(object sender, PaintEventArgs e) { using (Pen pen = new Pen(Theme.Line)) e.Graphics.DrawLine(pen, 0, 0, footerPanel.Width, 0); };
            footer = new Label { Dock = DockStyle.Fill, Height = 25, ForeColor = Theme.Muted, Font = Theme.Font(10, false), Name = "footer", AutoEllipsis = true, Text = "就绪" };
            footerPanel.Controls.Add(footer);
            Panel pagesHost = new Panel { Name = "pagesHost", Dock = DockStyle.Fill, Size = new Size(800, 546) };
            content.Controls.Add(pagesHost); content.Controls.Add(footerPanel); content.Controls.Add(pageHeader);
            home = Page(pagesHost, "home", "homePage");
            savesPage = Page(pagesHost, "saves", "savesPage");
            versionsPage = Page(pagesHost, "versions", "versionsPage");
            logsPage = Page(pagesHost, "logs", "logsPage");
            settingsPage = Page(pagesHost, "settings", "settingsPage");
            about = Page(pagesHost, "about", "aboutPage");
            BuildHomePage(); BuildSavesPage(); BuildUpdatesPage(versionsPage); BuildLogsPage(); BuildSettingsPage(); BuildAboutPage();
            LoadOptionControls();
            echoCompatibility.CheckedChanged += delegate { SaveOptionControls(true, false, false); };
            observeMinimal.CheckedChanged += delegate { SaveOptionControls(false, true, false); };
            observe164.CheckedChanged += delegate { SaveOptionControls(false, false, true); };
            runtimeTimer = new Timer { Interval = 1000 };
            runtimeTimer.Tick += delegate { if (!runtimeBusy) RefreshRuntime(); };
            runtimeTimer.Start();
            FormClosing += async delegate(object sender, FormClosingEventArgs e)
            {
                if (runtimeBusy) { e.Cancel = true; return; }
                if (app.LocalRuntime.Lifecycle.Active) { e.Cancel = true; await StopRuntime(); if (!app.LocalRuntime.Lifecycle.Active) Close(); }
            };
            FormClosed += delegate { runtimeTimer.Stop(); runtimeTimer.Dispose(); optionHelp.Dispose(); app.LocalRuntime.Dispose(); };
            Shown += async delegate
            {
                if (app.LocalRuntime.PythonBackendSelected && app.LocalRuntime.SelectedSave.Equals(OfflinePreferences.DefaultSave, StringComparison.OrdinalIgnoreCase) && File.Exists(app.LocalRuntime.ClientEntry))
                    await SelectClientProgram(app.LocalRuntime.ClientEntry);
                if (app.LocalRuntime.PythonBackendSelected) RenderRuntime();
                else if (!RuntimePaths.Unified || RuntimePaths.HasLocalConfiguration) await InspectRuntime();
            };
            Theme.Changed += ModernAppearanceChanged;
            FormClosed += delegate { Theme.Changed -= ModernAppearanceChanged; };
            UpdateDirectoryState(); Navigate(false);
            if (!String.IsNullOrEmpty(app.StartupWarning)) footer.Text = app.StartupWarning;
            RenderRuntime();
            ResumeLayout(true);
            CompleteLayout();
        }

        private Panel Page(Control parent, string key, string name)
        {
            Panel page = new Panel { Name = name, Dock = DockStyle.Fill, Size = parent.ClientSize, AutoScroll = true, Visible = false };
            parent.Controls.Add(page); pages.Add(key, page); return page;
        }
        private void Navigate(bool showAbout) { NavigatePage(showAbout ? "about" : "home"); }
        private void NavigatePage(string key)
        {
            if (!pages.ContainsKey(key)) return;
            currentPage = key;
            foreach (var row in pages) row.Value.Visible = row.Key == key;
            pages[key].BringToFront();
            foreach (var row in navigation)
            {
                row.Value.BackColor = row.Key == key ? Theme.AccentSurface : Theme.Sidebar;
                row.Value.ForeColor = row.Key == key ? Theme.Accent : Theme.Text;
                row.Value.Invalidate();
            }
            pageTitle.Text = navigation[key].Text;
            pageHeader.Visible = key != "versions";
            if (key == "saves" && !ModernVisible) RequestNicknameLoad(true);
            OnManagementPageChanged();
        }
        private static void HelpLabel(Control parent, string text, string name, int x, int y, int width, int height)
        {
            Label label = Theme.Label(parent, text, name, x, y, width, height, 10, false);
            label.ForeColor = Theme.Muted; label.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        }
        private static Label Section(Control parent, string text, string name, int y, int width)
        {
            Label label = Theme.Label(parent, text, name, 0, y, width, 30, 12, true);
            label.ForeColor = Theme.Accent; label.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right; return label;
        }
        private static TextBox PathBox(Control parent, string name, string accessibleName, int x, int y, int width)
        {
            TextBox box = new TextBox { Name = name, AccessibleName = accessibleName, ReadOnly = true, Multiline = false, AutoSize = false, Location = new Point(x, y), Size = new Size(width, 34), BackColor = Theme.Background, ForeColor = Theme.Text, BorderStyle = BorderStyle.FixedSingle, Font = Theme.Font(10, false), Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right };
            parent.Controls.Add(box); return box;
        }
        private void BuildHomePage()
        {
            runtimePanel = new RoundedPanel { Name = "localRuntimePanel", Location = new Point(0, 0), Size = new Size(800, 214), Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right };
            home.Controls.Add(runtimePanel);
            Theme.Label(runtimePanel, "Steam 版 · 本地离线运行", "homeEdition", 24, 20, 600, 26, 10, false).ForeColor = Theme.Accent;
            Theme.Label(runtimePanel, "第一后裔", "projectTitle", 24, 51, 600, 39, 20, true);
            Theme.Label(runtimePanel, "适配客户端 " + ProductInfo.GameVersion, "productTitle", 24, 91, 600, 26, 10, false).ForeColor = Theme.Muted;
            launchGame = Theme.Button(runtimePanel, "启动游戏", "launchGame", 24, 129, 148, true);
            stopGame = Theme.Button(runtimePanel, "停止本局", "stopGame", 184, 129, 132, false);
            preflightGame = Theme.Button(runtimePanel, "运行前检查", "preflightGame", 328, 129, 148, false);
            launchGame.Click += async delegate { await RunRuntime(false); };
            preflightGame.Click += async delegate { await RunRuntime(true); };
            stopGame.Click += async delegate { await StopRuntime(); };
            runtimeStage = Theme.Label(runtimePanel, "尚未启动", "runtimeStage", 24, 178, 750, 31, 10, false);
            runtimeStage.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right; runtimeStage.AutoEllipsis = true;
            optionHelp.SetToolTip(preflightGame, "核对组件、所选存档与后台登录连接，不启动游戏。");
            Section(home, "本次启动", "launchSummaryTitle", 238, 800);
            homeSave = Theme.Label(home, "尚未选择存档", "homeSave", 0, 281, 560, 29, 12, true);
            homeSave.AutoEllipsis = true; homeSave.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            homeSaveDetail = Theme.Label(home, "", "homeSaveDetail", 0, 314, 600, 27, 10, false);
            homeSaveDetail.ForeColor = Theme.Muted; homeSaveDetail.AutoEllipsis = true; homeSaveDetail.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Button switchSave = Theme.Button(home, "管理存档", "homeManageSaves", 650, 285, 146, false);
            switchSave.Anchor = AnchorStyles.Top | AnchorStyles.Right; switchSave.Click += delegate { NavigatePage("saves"); };
            Panel line = new Panel { Location = new Point(0, 355), Size = new Size(800, 1), BackColor = Theme.Line, Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right }; home.Controls.Add(line);
            Theme.Label(home, "游戏位置", "homeGameTitle", 0, 374, 560, 28, 12, true);
            homeGame = Theme.Label(home, "尚未选择本机 M1 程序", "homeGame", 0, 410, 600, 27, 10, false);
            homeGame.ForeColor = Theme.Muted; homeGame.AutoEllipsis = true; homeGame.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Button settings = Theme.Button(home, "管理路径", "homeManagePaths", 650, 382, 146, false);
            settings.Anchor = AnchorStyles.Top | AnchorStyles.Right; settings.Click += delegate { NavigatePage("settings"); };
            home.AutoScrollMinSize = new Size(0, 460);
        }
        private void BuildSavesPage()
        {
            Section(savesPage, "当前所选存档", "saveSectionTitle", 0, 800);
            saveSummary = Theme.Label(savesPage, "尚未选择", "selectedSaveSummary", 0, 39, 796, 62, 10, false);
            saveSummary.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Button open = Theme.Button(savesPage, "打开存档位置", "openSaveDirectory", 0, 115, 156, false);
            open.Click += delegate { OpenFolder(app.LocalRuntime.SelectedSave, "存档目录尚未准备。"); };
            Button select = Theme.Button(savesPage, "选择存档目录", "manageSaveDirectory", 168, 115, 156, false);
            select.Click += delegate { NavigatePage("settings"); chooseSaveDirectory.Focus(); };
            HelpLabel(savesPage, "角色创建与选择沿用游戏内流程。", "characterSelectionNotice", 0, 323, 796, 30);
            Section(savesPage, "独立测试存档", "testSaveSectionTitle", 375, 800);
            HelpLabel(savesPage, "从自己的存档建立一致性副本，测试进度单独保存。", "testSaveNotice", 0, 414, 796, 30);
            createTestSave = Theme.Button(savesPage, "建立测试副本", "createTestSave", 0, 458, 156, false);
            useTestSave = Theme.Button(savesPage, "使用已有测试档", "useTestSave", 168, 458, 176, false);
            createTestSave.Click += async delegate { await ChangeTestProfile(true); };
            useTestSave.Click += async delegate { await ChangeTestProfile(false); };
            testProfileStatus = Theme.Label(savesPage, "尚未建立测试副本", "testProfileStatus", 0, 513, 796, 36, 10, false);
            testProfileStatus.ForeColor = Theme.Muted; testProfileStatus.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Section(savesPage, "旧版进度", "legacySectionTitle", 575, 800);
            legacyButton = Theme.Button(savesPage, app.LocalRuntime.PythonBackendSelected ? "导入旧存档" : "旧档转换", "legacyConversionNavigation", 0, 617, 156, false);
            legacyButton.Click += async delegate { await OpenLegacyImport(); };
            HelpLabel(savesPage, "只选 characters.sqlite3，自动处理账号；原档保留。", "legacyImportNotice", 174, 626, 610, 46);
            InstallRenameControls();
            savesPage.AutoScrollMinSize = new Size(0, 690);
        }
        private void BuildLogsPage()
        {
            Button open = Theme.Button(logsPage, "打开日志目录", "openRuntimeLogs", 0, 0, 156, false);
            open.Click += delegate { OpenFolder(String.IsNullOrEmpty(app.LocalRuntime.RunDirectory) ? RuntimePaths.Runs : app.LocalRuntime.RunDirectory, "尚无本局日志目录。"); };
            Button copy = Theme.Button(logsPage, "复制显示内容", "copyRuntimeLog", 168, 0, 156, false);
            copy.Click += delegate { try { if (runtimeLog.TextLength > 0) { Clipboard.SetText(runtimeLog.Text); footer.Text = "已复制当前显示的日志。"; } } catch (System.Runtime.InteropServices.ExternalException) { footer.Text = "剪贴板正忙，请稍后重试。"; } };
            HelpLabel(logsPage, "连接、观察和本局进程状态分别记录。", "runtimeLogNotice", 0, 54, 800, 30);
            runtimeLog = new TextBox { Name = "runtimeLog", AccessibleName = "本局日志", Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Both, WordWrap = false, Location = new Point(0, 96), Size = new Size(798, 422), Font = Theme.Font(10, false), BackColor = Theme.Surface, ForeColor = Theme.Text, BorderStyle = BorderStyle.FixedSingle, Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right };
            logsPage.Controls.Add(runtimeLog);
        }
        private void BuildSettingsPage()
        {
            Section(settingsPage, "游戏与环境", "environmentSectionTitle", 0, 800);
            Panel directory = new RoundedPanel { Name = "directorySettings", Location = new Point(0, 40), Size = new Size(800, 166), Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right };
            settingsPage.Controls.Add(directory);
            Theme.Label(directory, "本机 M1 主程序", "directoryTitle", 20, 15, 730, 28, 12, true);
            savedPath = Theme.Label(directory, "", "savedDirectory", 20, 48, 590, 28, 10, false); savedPath.Visible = false;
            directoryInput = PathBox(directory, "directoryInput", "M1 程序完整路径", 20, 51, 586);
            browseDirectory = Theme.Button(directory, "选择 M1…", "browseDirectory", 624, 54, 156, false);
            browseDirectory.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            browseDirectory.Click += async delegate
            {
                try
                {
                    if (runtimeBusy || app.LocalRuntime.Lifecycle.Active) return;
                    using (OpenFileDialog picker = CreateClientPicker(app.LocalRuntime.ClientEntry))
                        if (picker.ShowDialog(this) == DialogResult.OK) await SelectClientProgram(picker.FileName);
                }
                catch (Exception ex) { app.Log.Write("m1-picker-error", ex); directoryFeedback.ForeColor = Theme.Warning; directoryFeedback.Text = "选择未完成：" + ex.Message; }
            };
            directoryFeedback = Theme.Label(directory, "", "directoryFeedback", 20, 115, 760, 42, 10, false);
            directoryFeedback.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            Panel save = new RoundedPanel { Name = "saveDirectorySettings", Location = new Point(0, 222), Size = new Size(800, 155), Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right };
            settingsPage.Controls.Add(save);
            Theme.Label(save, "存档目录", "saveDirectoryTitle", 20, 15, 730, 28, 12, true);
            saveDirectoryInput = PathBox(save, "saveDirectoryInput", "所选存档完整路径", 20, 51, 586);
            chooseSaveDirectory = Theme.Button(save, "选择目录…", "chooseSaveDirectory", 624, 54, 156, false);
            chooseSaveDirectory.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            chooseSaveDirectory.Click += async delegate { await ChooseSaveDirectory(); };
            HelpLabel(save, "仅切换所选目录；空目录沿用现有新档准备流程。", "saveDirectoryNotice", 20, 113, 760, 34);
            inspectGame = Theme.Button(settingsPage, "检查组件", "inspectGame", 0, 395, 156, false);
            inspectGame.Click += async delegate { if (app.LocalRuntime.PythonBackendSelected) await RunRuntime(true); else await InspectRuntime(); };
            optionHelp.SetToolTip(inspectGame, "核验已登记 M1 文件的 SHA-256、大小和本地组件。不会启动游戏，不代替实际玩法验收。");
            advancedToggle = Theme.Button(settingsPage, "高级与测试选项", "advancedToggle", 168, 395, 190, false);
            advancedToggle.Click += delegate { ToggleAdvanced(); };
            Button updateSettings = Theme.Button(settingsPage, "更新源设置…", "updateSourceSettings", 376, 395, 184, false);
            updateSettings.Click += delegate { OpenUpdateSettingsDialog(); };
            advancedSettings = new Panel { Name = "advancedSettings", Location = new Point(0, 454), Size = new Size(798, 360), Visible = false, Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right };
            settingsPage.Controls.Add(advancedSettings);
            echoCompatibility = new CheckBox { Name = "echoCompatibility", Text = "Echo 兼容模式（测试用）", Location = new Point(0, 0), Size = new Size(730, 30), Font = Theme.Font(10, false), ForeColor = Theme.Text };
            advancedSettings.Controls.Add(echoCompatibility);
            HelpLabel(advancedSettings, app.LocalRuntime.PythonBackendSelected ? "默认关闭；仅供兼容测试，不代表未实现功能已修复。" : "尝试保持未接入功能交互时的连接；功能可能无效果或重复请求。", "echoNotice", 0, 35, 770, 44);
            captureFrames = new CheckBox { Name = "captureFrames", Text = "定时截图", Location = new Point(0, 88), Size = new Size(144, 30), Font = Theme.Font(10, false), ForeColor = Theme.Text }; advancedSettings.Controls.Add(captureFrames);
            captureNotice = Theme.Label(advancedSettings, "每10秒保存图片，不操作游戏。", "captureNotice", 164, 92, 570, 28, 10, false); captureNotice.ForeColor = Theme.Muted;
            observeMinimal = new CheckBox { Name = "observeMinimal", Text = "基础连接兼容（临时应答）", Location = new Point(0, 135), Size = new Size(730, 30), Font = Theme.Font(10, false), ForeColor = Theme.Text }; advancedSettings.Controls.Add(observeMinimal);
            HelpLabel(advancedSettings, "117/3400 业务字段未证，不代表功能已恢复。", "observeMinimalNotice", 0, 171, 770, 30);
            observe164 = new CheckBox { Name = "observe164", Text = "交互连接兼容（临时应答）", Location = new Point(0, 215), Size = new Size(730, 30), Font = Theme.Font(10, false), ForeColor = Theme.Text }; advancedSettings.Controls.Add(observe164);
            HelpLabel(advancedSettings, "164 仅提供观察应答，不代表对应交互已恢复。", "observe164Notice", 0, 251, 770, 30);
            Theme.Label(advancedSettings, "世界资料版本", "worldVersionLabel", 0, 300, 170, 28, 10, false);
            worldVariant = new ComboBox { Name = "worldVariant", AccessibleName = "世界资料版本", DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(180, 296), Size = new Size(240, 32), Font = Theme.Font(10, false), BackColor = Theme.Background, ForeColor = Theme.Text };
            worldVariant.Items.AddRange(new object[] { "默认", "历史回退" }); worldVariant.SelectedIndex = 0; advancedSettings.Controls.Add(worldVariant);
            HelpLabel(advancedSettings, "历史回退仅供对照，不能通用修复。", "worldVersionNotice", 0, 336, 770, 30);
            optionHelp.SetToolTip(worldVariant, "默认 = 1400-b；历史回退 = 1400-a。只调整已有世界资料布局。");
            foreach (Control control in settingsPage.Controls) control.Top += 330;
            Section(settingsPage, "界面", "interfaceSectionTitle", 0, 800);
            Theme.Label(settingsPage, "界面样式", "interfaceStyleLabel", 0, 50, 140, 30, 10, false);
            interfaceStyleSelector = new ComboBox { Name = "interfaceStyleSelector", AccessibleName = "界面样式", DropDownStyle = ComboBoxStyle.DropDownList,
                Location = new Point(150, 46), Size = new Size(220, 32), Font = Theme.Font(10, false), BackColor = Theme.Surface, ForeColor = Theme.Text };
            interfaceStyleSelector.Items.AddRange(new object[] { "新版", "经典" });
            settingsPage.Controls.Add(interfaceStyleSelector);
            RefreshInterfaceStyleSelector();
            interfaceStyleSelector.SelectedIndexChanged += async delegate
            {
                if (!projectingInterfaceStyle) await SwitchInterfaceStyle(interfaceStyleSelector.SelectedIndex == 0 ? "modern" : "classic");
            };
            HelpLabel(settingsPage, "切换新版或经典，保留当前页面与本局状态。", "interfaceStyleNotice", 0, 94, 796, 30);
            Panel maintenance = new RoundedPanel { Name = "maintenanceSettings", Location = new Point(0, 140), Size = new Size(800, 166), Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right };
            settingsPage.Controls.Add(maintenance);
            Theme.Label(maintenance, "空间清理", "maintenanceTitle", 20, 15, 760, 28, 12, true);
            HelpLabel(maintenance, "清理启动器临时文件、历史日志和过期更新缓存。账号、存档、配置及回退备份保留。", "maintenanceNotice", 20, 49, 760, 46);
            maintenanceClean = Theme.Button(maintenance, "一键清理", "maintenanceClean", 20, 108, 156, false);
            maintenanceClean.Click += async delegate { await CleanMaintenance(); };
            maintenanceStatus = Theme.Label(maintenance, "", "maintenanceStatus", 188, 108, 592, 46, 10, false);
            maintenanceStatus.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            RefreshMaintenanceControls();
            settingsPage.AutoScrollMinSize = new Size(0, 784);
        }
        private void RefreshInterfaceStyleSelector()
        {
            if (interfaceStyleSelector == null) return;
            projectingInterfaceStyle = true;
            try
            {
                bool showClassic = ModernView == null
                    ? (app.Settings.InterfaceStyle == "classic" || (!modernLoading && IsHandleCreated && Visible))
                    : !ModernVisible;
                interfaceStyleSelector.SelectedIndex = showClassic ? 1 : 0;
            }
            finally { projectingInterfaceStyle = false; }
        }
        private void BuildAboutPage()
        {
            Theme.Label(about, ProductInfo.AboutEnglishName, "aboutTitle", 0, 0, 780, 37, 20, true);
            Theme.Label(about, ProductInfo.AboutChineseName, "aboutProduct", 0, 44, 780, 30, 10, false).ForeColor = Theme.Muted;
            Theme.Label(about, "启动器 " + ProductInfo.Version + "    Build " + ProductInfo.BuildNumber + "\r\n适配客户端 " + ProductInfo.GameVersion, "aboutVersion", 0, 88, 780, 56, 10, false).ForeColor = Theme.Muted;
            Section(about, "项目开发与维护", "aboutCreditsTitle", 164, 790);
            Theme.Label(about, ProductInfo.Credits, "aboutCredits", 0, 207, 780, 100, 10, false);
            Theme.Label(about, ProductInfo.ProjectDescription, "aboutProjectDescription", 0, 324, 780, 95, 10, false);
            Section(about, ProductInfo.NoticeTitle, "aboutNoticeTitle", 441, 790);
            Theme.Label(about, ProductInfo.FreeSharing, "aboutFreeSharing", 0, 484, 780, 42, 10, false);
            Theme.Label(about, "下载及后续更新渠道：", "aboutChannelLabel", 0, 533, 780, 27, 10, false);
            LinkLabel link = Theme.Link(about, ProductInfo.OfficialUrl, "aboutOfficialLink", 0, 565, 780);
            link.LinkClicked += delegate { OpenOfficial(app, footer); };
            Theme.Label(about, ProductInfo.RefundNotice, "aboutRefund", 0, 612, 780, 42, 10, false);
            Theme.Label(about, ProductInfo.ResaleNotice, "aboutResale", 0, 665, 780, 42, 10, false);
            Theme.Label(about, ProductInfo.CommunityNotice, "aboutCommunity", 0, 718, 780, 42, 10, false);
            Section(about, "许可证与第三方组件", "licenseTitle", 786, 790);
            Theme.Label(about, ProductInfo.License, "licenseText", 0, 829, 780, 98, 10, false).ForeColor = Theme.Muted;
            foreach (Control child in about.Controls) if (child.Top >= 612) child.Top += 38;
            LinkLabel project = Theme.Link(about, ProductInfo.GitHubUrl, "aboutGitHubLink", 0, 603, 780);
            project.LinkClicked += delegate { OpenProjectPage(); };
            foreach (Control control in about.Controls) control.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            about.AutoScrollMinSize = new Size(0, 983);
        }
        private void OpenProjectPage()
        {
            try { app.OpenProjectPage(); footer.Text = "已请求默认浏览器打开 GitHub 项目地址。"; }
            catch (Exception ex) { app.Log.Write("project-page-error", ex); footer.Text = "无法打开项目地址：" + ex.Message; }
        }
        private void ToggleAdvanced()
        {
            advancedSettings.Visible = !advancedSettings.Visible;
            advancedToggle.Text = advancedSettings.Visible ? "收起高级选项" : "高级与测试选项";
            advancedToggle.AccessibleName = advancedToggle.Text;
            settingsPage.AutoScrollMinSize = new Size(0, advancedSettings.Visible ? advancedSettings.Bottom + 12 : advancedToggle.Bottom + 16);
        }
        private void ShowLegacyOptions(bool visible)
        {
            string[] names = { "captureFrames", "captureNotice", "observeMinimal", "observeMinimalNotice", "observe164", "observe164Notice", "worldVariant", "worldVersionLabel", "worldVersionNotice" };
            foreach (string name in names) { Control[] found = advancedSettings.Controls.Find(name, false); if (found.Length > 0) found[0].Visible = visible; }
            advancedSettings.Height = (int)Math.Round((visible ? 374 : 90) * (advancedToggle.Height / 40.0));
            if (advancedSettings.Visible) settingsPage.AutoScrollMinSize = new Size(0, advancedSettings.Bottom + 12);
        }
        private async Task ChooseSaveDirectory()
        {
            if (runtimeBusy || app.LocalRuntime.Lifecycle.Active || app.LocalRuntime.OfflineExitConfirmationPending) return;
            if (!app.LocalRuntime.PythonBackendSelected)
            {
                using (SaveLocationsWindow window = new SaveLocationsWindow(app)) window.ShowDialog(this);
                if (RuntimePaths.HasLocalConfiguration && File.Exists(RuntimePaths.Client)) await SelectClientProgram(RuntimePaths.Client);
                else RenderRuntime();
                return;
            }
            string path = FolderPicker.Pick(this, "选择本机存档目录（空目录可准备新档）", app.LocalRuntime.SelectedSave);
            if (path != null) await SelectOfflineSaveDirectory(path);
        }
        private async Task OpenLegacyImport()
        {
            if (!app.LocalRuntime.PythonBackendSelected) { using (LegacySaveWindow legacy = new LegacySaveWindow()) legacy.ShowDialog(this); return; }
            if (runtimeBusy || app.LocalRuntime.Lifecycle.Active || app.LocalRuntime.OfflineExitConfirmationPending) return;
            if (!File.Exists(app.LocalRuntime.ClientEntry)) { footer.Text = "请先在设置中选择已适配的 M1 程序。"; return; }
            string source;
            using (var picker = new OpenFileDialog { Title="选择要导入的 characters.sqlite3", Filter="角色存档 (characters*.sqlite3)|characters*.sqlite3|SQLite 存档 (*.sqlite3)|*.sqlite3", CheckFileExists=true, Multiselect=false, RestoreDirectory=true })
            {
                if (picker.ShowDialog(this)!=DialogResult.OK) return;
                source=picker.FileName;
            }
            runtimeBusy = true; RenderRuntime();
            try
            {
                var choices = await Task.Run(() => app.LocalRuntime.ReadLegacyCandidates(source));
                if (choices.Count!=1) throw new InvalidOperationException("请选择一份角色存档。");
                using (var import = new LegacyImportWindow(choices[0], ImportLegacyForCheck)) import.ShowDialog(this);
            }
            catch (Exception error) { footer.Text = error.Message; runtimeError = error.Message; }
            finally { runtimeBusy = false; RenderRuntime(); }
        }
        private async Task ChangeTestProfile(bool create)
        {
            if (runtimeBusy || app.LocalRuntime.Lifecycle.Active || app.LocalRuntime.OfflineExitConfirmationPending) return;
            runtimeBusy = true; runtimeError = ""; RenderRuntime();
            try
            {
                await Task.Run(() => { if (create) app.LocalRuntime.CreateTestProfileCopy(); else app.LocalRuntime.UseIndependentTestProfile(); });
                footer.Text = create ? "独立测试副本已建立并选用；来源存档保留。" : "已选用已有独立测试档。";
            }
            catch (Exception error) { runtimeError = error.Message; footer.Text = error.Message; }
            finally { runtimeBusy = false; RenderRuntime(); }
        }
        private void OpenFolder(string path, string missing)
        {
            try
            {
                if (!Directory.Exists(path)) { footer.Text = missing; return; }
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(path) { UseShellExecute = true });
            }
            catch (Exception error) { app.Log.Write("open-folder-error", error); footer.Text = "无法打开目录：" + error.Message; }
        }
        private void RenderSummary()
        {
            string selected = app.LocalRuntime.SelectedSave;
            bool test = app.LocalRuntime.PythonBackendSelected && app.LocalRuntime.IsIndependentTestProfileSelected;
            string label = String.IsNullOrEmpty(selected) ? "尚未选择存档" : test ? "独立测试存档" : selected.Equals(OfflinePreferences.DefaultSave, StringComparison.OrdinalIgnoreCase) ? "默认存档" : Path.GetFileName(selected.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar));
            homeSave.Text = label;
            homeSaveDetail.Text = test ? "测试进度单独保存" : "使用当前所选目录的进度";
            homeGame.Text = String.IsNullOrEmpty(app.LocalRuntime.ClientEntry) ? "尚未选择本机 M1 程序" : Path.GetDirectoryName(app.LocalRuntime.ClientEntry);
            saveSummary.Text = label + "\r\n" + (String.IsNullOrEmpty(selected) ? "可在设置中选择自己的存档目录。" : "完整目录位置可在设置中查看。使用当前所选账号与进度。");
            saveDirectoryInput.Text = selected;
            directoryInput.Text = app.LocalRuntime.ClientEntry;
            bool exists = app.LocalRuntime.PythonBackendSelected && app.LocalRuntime.HasIndependentTestProfile;
            testProfileStatus.Text = test ? "本次已选用独立测试档。" : exists ? "已有测试副本，可继续使用；不会覆盖重建。" : "尚未建立独立测试副本。";
            createTestSave.Enabled = !runtimeBusy && !app.LocalRuntime.Lifecycle.Active && !app.LocalRuntime.OfflineExitConfirmationPending && app.LocalRuntime.PythonBackendSelected && app.LocalRuntime.DirectAvailable && !exists;
            useTestSave.Enabled = !runtimeBusy && !app.LocalRuntime.Lifecycle.Active && !app.LocalRuntime.OfflineExitConfirmationPending && exists && !test;
            RuntimeRecord record = app.LocalRuntime.Lifecycle.Record;
            windowState.Text = app.LocalRuntime.Lifecycle.Active ? "本局后台运行中" : app.LocalRuntime.OfflineExitConfirmationPending ? "正在确认后台退出" : record.State == "Unobserved" ? "上次运行状态待确认" : record.HasExitCode ? "本局进程已结束" : "游戏未启动";
            windowState.ForeColor = app.LocalRuntime.Lifecycle.Active ? Theme.Accent : Theme.Muted;
            optionHelp.SetToolTip(runtimeStage, runtimeStage.Text);
        }
    }
}
