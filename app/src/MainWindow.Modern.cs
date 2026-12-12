using System;
using System.IO;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Runtime.InteropServices;

namespace Gpw.Client
{
    internal sealed partial class MainWindow
    {
        internal ModernLauncherView ModernView { get; private set; }
        private bool modernLoading;
        private byte[] backgroundImage;
        private string backgroundId = "";
        private const string DefaultBackgroundUrl = "https://tfd-launcher.invalid/assets/launcher-poster.jpg";
        private HardwareMonitor hardwareMonitor;
        private Timer hardwareTimer;
        private volatile bool hardwareSampling, hardwareClosed;
        internal HardwareSnapshot CurrentHardware { get; private set; }
        internal const string GameProgramRelativePath = @"M1\Binaries\Win64\M1-Win64-Shipping.exe";
        private bool ModernMutationBlocked { get { return runtimeBusy || app.LocalRuntime.Lifecycle.Active || app.LocalRuntime.OfflineExitConfirmationPending; } }
        private string ModernAccountDatabase { get { return app.LocalRuntime.PythonBackendSelected ? Path.Combine(app.LocalRuntime.SelectedSave, "launcher-accounts.sqlite3") : RuntimePaths.AccountDatabase; } }
        private string DisplayClientProgram
        {
            get
            {
                string path = app.LocalRuntime.ClientEntry;
                bool selected = File.Exists(path);
                return selected && Path.GetFileName(path).Equals("M1-Win64-Shipping.exe", StringComparison.OrdinalIgnoreCase) ? path : "";
            }
        }
        private readonly string machineCpu = ReadMachineCpu();
        [StructLayout(LayoutKind.Sequential)]
        private struct MachineMemory
        {
            public uint Length, Load;
            public ulong TotalPhysical, AvailablePhysical, TotalPage, AvailablePage, TotalVirtual, AvailableVirtual, AvailableExtended;
        }
        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GlobalMemoryStatusEx(ref MachineMemory memory);
        private static string ReadMachineCpu()
        {
            try { return Convert.ToString(Microsoft.Win32.Registry.GetValue(@"HKEY_LOCAL_MACHINE\HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", "")).Trim(); }
            catch (Exception) { return ""; }
        }
        internal bool ModernVisible { get { return ModernView != null && ModernView.Visible; } }

        private void ModernAppearanceChanged(object sender, EventArgs e)
        {
            NavigatePage(currentPage);
            RenderRuntime();
        }

        internal MainWindow(ClientApplication application, bool useSavedInterface) : this(application)
        {
            if (useSavedInterface && app.Settings.InterfaceStyle == "modern")
            {
                using (Graphics graphics = CreateGraphics())
                {
                    double scale = graphics.DpiX / 96.0;
                    Rectangle area = Screen.FromControl(this).WorkingArea;
                    ClientSize = new Size(Math.Min((int)(1400 * scale), area.Width - 48), Math.Min((int)(830 * scale), area.Height - 80));
                }
                Shown += async delegate { await ShowModernInterface(false); };
            }
        }

        internal async Task ShowModernInterface(bool persist)
        {
            if (modernLoading) return;
            modernLoading = true;
            try
            {
                WebViewRuntime.Prepare(app.DataDirectory);
                if (ModernView != null && ModernView.LastError != null) { ModernView.Dispose(); ModernView = null; }
                if (ModernView == null)
                {
                    LoadModernBackground();
                    ModernView = new ModernLauncherView();
                    ModernView.BackgroundRequested = delegate(string id) { return id == backgroundId ? backgroundImage : null; };
                    ModernView.ActionRequested += async delegate(string action, string value) { await ModernAction(action, value); };
                    ModernView.Failed += delegate(string message) { ShowClassicInterface(false); footer.Text = message; };
                    Controls.Add(ModernView); DisplayModernInterface(true);
                    await ModernView.Initialize(app.DataDirectory, app.Settings.ModernZoom);
                }
                if (persist) app.SaveInterfaceStyle("modern");
                DisplayModernInterface(true);
                RefreshInterfaceStyleSelector();
                RefreshRenameControls();
                StartHardwareMonitoring();
                await SampleHardware();
                PushModernState();
            }
            catch (Exception ex)
            {
                modernLoading = false;
                app.Log.Write("modern-ui-error", ex);
                if (ModernView != null) { ModernView.Dispose(); ModernView = null; }
                ShowClassicInterface(false);
                footer.Text = "新版界面无法打开，继续使用经典界面。请检查 Microsoft Edge WebView2 运行时。";
            }
            finally { modernLoading = false; }
        }

        private void SetProductIcon()
        {
            try
            {
                using (MemoryStream data = new MemoryStream(WebViewRuntime.Read("TFD.Modern.app.ico"), false))
                using (Icon image = new Icon(data)) Icon = (Icon)image.Clone();
                FormClosed += delegate { if (Icon != null) Icon.Dispose(); };
            }
            catch (IOException) { }
            catch (ArgumentException) { }
        }

        private void LoadModernBackground()
        {
            backgroundImage = app.ReadModernBackground();
            backgroundId = backgroundImage == null ? "" : app.Settings.ModernBackgroundId;
        }

        internal void RefreshModernAppearance()
        {
            LoadModernBackground();
            PushModernState();
        }

        private void ShowClassicInterface(bool persist)
        {
            if (persist) app.SaveInterfaceStyle("classic");
            DisplayModernInterface(false);
            NavigatePage(currentPage);
            RefreshInterfaceStyleSelector();
        }

        private void DisplayModernInterface(bool visible)
        {
            if (hardwareTimer != null) { if (visible) hardwareTimer.Start(); else hardwareTimer.Stop(); }
            foreach (Control control in Controls)
                if (control != ModernView) control.Visible = !visible;
            if (ModernView != null)
            {
                ModernView.Visible = visible;
                if (visible) ModernView.BringToFront();
            }
        }

        private void StartHardwareMonitoring()
        {
            if (hardwareMonitor != null) return;
            hardwareMonitor = new HardwareMonitor();
            CurrentHardware = new HardwareSnapshot();
            hardwareTimer = new Timer { Interval = 2000 };
            hardwareTimer.Tick += async delegate { await SampleHardware(); };
            FormClosed += delegate
            {
                hardwareClosed = true;
                hardwareTimer.Stop(); hardwareTimer.Dispose();
                HardwareMonitor monitor = hardwareMonitor;
                if (hardwareSampling) Task.Run(() => monitor.Dispose());
                else monitor.Dispose();
            };
            hardwareTimer.Start();
        }

        private async Task SampleHardware()
        {
            if (hardwareSampling || hardwareClosed || !ModernVisible) return;
            hardwareSampling = true;
            try
            {
                string client = DisplayClientProgram;
                HardwareSnapshot sample = await Task.Run(() => hardwareMonitor.Sample(client));
                if (!hardwareClosed && !IsDisposed) { CurrentHardware = sample; PushModernState(); }
            }
            catch (Exception ex)
            {
                app.Log.Write("hardware-sample-error", ex);
                if (!hardwareClosed && !IsDisposed)
                {
                    CurrentHardware = new HardwareSnapshot {
                        sequence = CurrentHardware == null ? 1 : CurrentHardware.sequence + 1,
                        sampledUtc = DateTime.UtcNow.ToString("o"), error = "本次硬件读数未取得，等待下次采样。"
                    };
                    PushModernState();
                }
            }
            finally { hardwareSampling = false; }
        }

        private async Task ModernAction(string action, string value)
        {
            try
            {
                if (action == "ready") { PushModernState(); return; }
                if (await HandleModernManagementAction(action, value)) return;
                if (action == "nickname-reload") { await LoadInlineNickname(true); return; }
                if (action == "nickname-draft" || action == "nickname-save")
                {
                    string context, draft;
                    if (ReadNicknameMessage(value, out context, out draft))
                    {
                        if (action == "nickname-save") await SaveInlineNickname(context, draft);
                        else SetNicknameDraft(context, draft);
                    }
                    return;
                }
                if (action == "theme" || action == "zoom")
                {
                    double zoom = app.Settings.ModernZoom;
                    if (action == "zoom" && !Double.TryParse(value, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out zoom)) return;
                    app.SaveModernAppearance(action == "theme" ? value : app.Settings.ModernTheme, zoom);
                    ModernView.SetZoom(zoom); PushModernState(); return;
                }
                if (action == "choose-background")
                {
                    using (OpenFileDialog picker = new OpenFileDialog {
                        Title = "选择启动器背景图", Filter = "背景图片 (*.png;*.jpg;*.jpeg)|*.png;*.jpg;*.jpeg",
                        CheckFileExists = true, Multiselect = false, RestoreDirectory = true
                    })
                        if (picker.ShowDialog(this) == DialogResult.OK) { app.ImportModernBackground(picker.FileName); RefreshModernAppearance(); }
                    return;
                }
                if (action == "clear-background") { app.ClearModernBackground(); RefreshModernAppearance(); return; }
                if (action == "appearance") { using (AppearanceWindow window = new AppearanceWindow(app)) window.ShowDialog(this); return; }
                if (action == "copy-log") { if (runtimeLog.Text.Length != 0) Clipboard.SetText(runtimeLog.Text); return; }
                if (action == "copy-environment") { Clipboard.SetText(Environment.OSVersion + "\r\n客户端：" + app.LocalRuntime.ClientEntry + "\r\n账号库：" + ModernAccountDatabase); return; }
                if (action == "official") { app.OpenOfficialPage(); return; }
                if (action == "github") { OpenProjectPage(); return; }
                if (runtimeBusy) return;
                if (action == "stop") { if (stopGame.Enabled) await StopRuntime(); return; }
                if (ModernMutationBlocked) return;
                if (action == "launch") { if (launchGame.Enabled) await RunRuntime(false); }
                else if (action == "choose-client") await PickClientProgram();
                else if (action == "preflight") { if (preflightGame.Enabled) await RunRuntime(true); }
                else if (action == "inspect")
                {
                    if (inspectGame.Enabled)
                    {
                        if (app.LocalRuntime.PythonBackendSelected) await RunRuntime(true);
                        else await InspectRuntime();
                    }
                }
            }
            catch (Exception ex) { app.Log.Write("modern-action-error", ex); footer.Text = "操作未完成：" + ex.Message; MessageBox.Show(this, footer.Text, ProductInfo.Name); }
            finally { PushModernState(); }
        }

        private static bool ReadNicknameMessage(string value, out string context, out string draft)
        {
            context = null; draft = null;
            try
            {
                var message = new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string, object>>(value);
                object scope, text;
                if (message == null || message.Count != 2 || !message.TryGetValue("context", out scope) || !(scope is string)
                    || !message.TryGetValue("draft", out text) || !(text is string)) return false;
                context = (string)scope; draft = (string)text;
                return context.Length <= 32 && draft.Length <= 256;
            }
            catch (ArgumentException) { return false; }
            catch (InvalidOperationException) { return false; }
        }

        private async Task PickClientProgram()
        {
            if (ModernMutationBlocked || !browseDirectory.Enabled) return;
            try
            {
                using (OpenFileDialog picker = CreateClientPicker(app.LocalRuntime.ClientEntry))
                {
                    picker.Title = "选择游戏本体程序：M1 → Binaries → Win64 → M1-Win64-Shipping.exe";
                    if (picker.ShowDialog(this) == DialogResult.OK) await SelectClientProgram(picker.FileName);
                }
            }
            catch (Exception ex)
            {
                app.Log.Write("m1-picker-error", ex);
                directoryFeedback.ForeColor = Theme.Warning; directoryFeedback.Text = "选择未完成：" + ex.Message;
                if (ModernVisible) MessageBox.Show(this, directoryFeedback.Text, ProductInfo.Name);
            }
            finally { PushModernState(); }
        }

        private void PushModernState()
        {
            if (IsDisposed || !IsHandleCreated) return;
            if (InvokeRequired)
            {
                try { BeginInvoke(new Action(PushModernState)); }
                catch (InvalidOperationException) { }
                return;
            }
            if (ModernView == null || !ModernView.Ready || ModernView.IsDisposed) return;
            try
            {
            MachineMemory memory = new MachineMemory { Length = (uint)Marshal.SizeOf(typeof(MachineMemory)) };
            bool hasMemory = GlobalMemoryStatusEx(ref memory);
            ModernView.Render(new {
                version = ProductInfo.Version, build = ProductInfo.BuildNumber, githubUrl = ProductInfo.GitHubUrl,
                page = currentPage, pageRevision = modernPageRevision,
                versions = ModernVersionsState(), saves = ModernSavesState(), settings = ModernSettingsState(),
                busy = runtimeBusy, active = app.LocalRuntime.Lifecycle.Active, available = launchGame.Enabled,
                exitPending = app.LocalRuntime.OfflineExitConfirmationPending,
                canLaunch = launchGame.Enabled, canPreflight = preflightGame.Enabled, canInspect = inspectGame.Enabled,
                canStop = stopGame.Enabled, canChooseClient = browseDirectory.Enabled,
                canLegacy = legacyButton.Enabled, nickname = InlineNicknameState(),
                stage = runtimeStage.Text, log = runtimeLog.Text, client = DisplayClientProgram,
                clientSelected = DisplayClientProgram != "", clientHint = "请选择上述目录内的 M1 程序，不要选择游戏根目录的启动器。选择后先校验文件，不会启动游戏。",
                hardware = CurrentHardware,
                backgroundUrl = backgroundImage == null ? DefaultBackgroundUrl : "https://tfd-launcher.invalid/appearance/background/" + backgroundId + ".png",
                backgroundCustom = backgroundImage != null,
                accountDatabase = ModernAccountDatabase, accountExists = File.Exists(ModernAccountDatabase),
                selectedSave = app.LocalRuntime.SelectedSave,
                configured = app.LocalRuntime.PythonBackendSelected ? app.LocalRuntime.DirectAvailable : RuntimePaths.HasLocalConfiguration, theme = app.Settings.ModernTheme, zoom = app.Settings.ModernZoom,
                os = Environment.OSVersion.ToString(), cpu = machineCpu,
                memory = hasMemory ? memory.Load + "% 已用" : "",
                totalMemory = hasMemory ? (memory.TotalPhysical / (1024.0 * 1024 * 1024)).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + " GB" : ""
            });
            }
            catch (IOException ex)
            {
                app.Log.Write("modern-projection-transient-error", ex);
            }
            catch (UnauthorizedAccessException ex)
            {
                app.Log.Write("modern-projection-transient-error", ex);
            }
            catch (Exception ex)
            {
                app.Log.Write("modern-projection-error", ex);
                ModernView.Suspend("新版界面状态读取中断，已返回经典界面；本局运行状态保留。");
            }
        }
    }
}
