using System;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;

namespace Gpw.Client
{
    internal sealed partial class MainWindow : DarkWindow
    {
        private readonly ClientApplication app;
        private bool loadingOptions, runtimeBusy;
        private string runtimeError = "", lastRuntimeStatus = "";
        private void LoadOptionControls()
        {
            loadingOptions = true;
            SharedLaunchOptions options = app.LocalRuntime.Options;
            echoCompatibility.CheckState = app.LocalRuntime.PythonBackendSelected ? (app.LocalRuntime.EchoTest ? CheckState.Checked : CheckState.Unchecked) : options == null ? CheckState.Unchecked : options.CustomEcho ? CheckState.Indeterminate : options.Game && options.Client ? CheckState.Checked : CheckState.Unchecked;
            observeMinimal.Checked = options != null && options.ObserveMinimal; observe164.Checked = options != null && options.Observe164;
            loadingOptions = false;
        }
        private void SaveOptionControls(bool echo, bool observe, bool observe164Changed)
        {
            if (loadingOptions) return;
            try { if(app.LocalRuntime.PythonBackendSelected) { app.LocalRuntime.SetEchoTest(echoCompatibility.Checked); runtimeError=""; LoadOptionControls(); RenderRuntime(); return; } app.LocalRuntime.SaveOptions(echo ? (bool?)echoCompatibility.Checked : null, observe ? (bool?)observeMinimal.Checked : null, observe164Changed ? (bool?)observe164.Checked : null); runtimeError = ""; }
            catch (Exception ex) { runtimeError = "设置未保存：" + ex.Message; }
            LoadOptionControls(); RenderRuntime();
        }
        private async Task InspectRuntime()
        {
            runtimeBusy = true; runtimeError = ""; RenderRuntime(); runtimeStage.Text = "正在核对主程序指纹及组件…"; footer.Text = runtimeStage.Text;
            try { await Task.Run(() => app.LocalRuntime.Inspect()); }
            catch (Exception e) { runtimeError = "入口校验失败：" + e.Message; runtimeStage.Text = runtimeError; runtimeLog.Text = e.ToString(); }
            finally { runtimeBusy = false; UpdateDirectoryState(); RenderRuntime(); footer.Text = runtimeStage.Text; }
        }
        internal bool RuntimeOperationBusy { get { return runtimeBusy; } }
        internal Task StartOfflineServiceForCheck() { return RunRuntime(true, true); }
        private async Task RunRuntime(bool check, bool serve = false)
        {
            runtimeBusy = true; runtimeError = ""; if (!app.LocalRuntime.PythonBackendSelected) { app.LocalRuntime.Variant = worldVariant.SelectedIndex == 1 ? "1400-a" : "1400-b"; app.LocalRuntime.Capture = captureFrames.Checked; } RenderRuntime();
            runtimeStage.Text = app.LocalRuntime.PythonBackendSelected ? (check ? "正在检查离线后台（游戏未启动）…" : "正在准备离线游戏…") : (check ? "运行前检查中…" : "准备启动…") + " · Echo：" + (app.LocalRuntime.Options == null ? "配置无效" : app.LocalRuntime.Options.EchoDescription);
            footer.Text = runtimeStage.Text;
            try { await Task.Run(() => { if (serve && app.LocalRuntime.PythonBackendSelected) app.LocalRuntime.StartPythonBackend("serve"); else if (check) app.LocalRuntime.Preflight(); else app.LocalRuntime.Launch(app.LocalRuntime.ClientEntry); }); }
            catch (Exception e) { runtimeError = "启动未完成：" + e.Message; runtimeStage.Text = runtimeError; runtimeLog.Text = e.ToString(); }
            finally { runtimeBusy = false; RefreshRuntime(); }
        }
        private async Task StopRuntime()
        {
            runtimeBusy = true; runtimeError = ""; RenderRuntime(); runtimeStage.Text = app.LocalRuntime.PythonBackendSelected ? "正在停止本轮离线后台…" : "正在清理本局客户端与核…"; footer.Text = runtimeStage.Text;
            try { await Task.Run(() => app.LocalRuntime.Stop()); }
            catch (Exception e) { runtimeError = "清理需复核：" + e.Message; runtimeStage.Text = runtimeError; runtimeLog.Text = e.ToString(); }
            finally { runtimeBusy = false; RefreshRuntime(); }
        }
        private void RefreshRuntime()
        {
            if (runtimeBusy) return; // Start/Stop own the Process until their task completes.
            try { app.LocalRuntime.Refresh(); if (runtimeLog.Text != app.LocalRuntime.LogText && app.LocalRuntime.LogText != "") { runtimeLog.Text = app.LocalRuntime.LogText; runtimeLog.SelectionStart = runtimeLog.TextLength; runtimeLog.ScrollToCaret(); } }
            catch (Exception e) { footer.Text = "日志读取需复核：" + e.Message; }
            RenderRuntime();
            if (runtimeStage.Text != lastRuntimeStatus) { lastRuntimeStatus = runtimeStage.Text; footer.Text = runtimeStage.Text; }
        }
        private void RenderRuntime()
        {
            bool active = app.LocalRuntime.Lifecycle.Active;
            bool blocked = runtimeBusy || active || app.LocalRuntime.OfflineExitConfirmationPending;
            launchGame.Text = "启动游戏"; stopGame.Text = "停止本局";
            stopGame.Enabled = !runtimeBusy && active;
            browseDirectory.Enabled = chooseSaveDirectory.Enabled = legacyButton.Enabled = !blocked;
            if (app.LocalRuntime.PythonBackendSelected)
            {
                launchGame.Enabled = !blocked && app.LocalRuntime.DirectAvailable;
                preflightGame.Enabled = !blocked && app.LocalRuntime.DirectAvailable;
                inspectGame.Enabled = !blocked;
                worldVariant.Enabled = observeMinimal.Enabled = observe164.Enabled = false;
                echoCompatibility.Enabled = !blocked;
                ShowLegacyOptions(false);
                if (!runtimeBusy) runtimeStage.Text = runtimeError != "" ? runtimeError : app.LocalRuntime.UnavailableReason != "" ? app.LocalRuntime.UnavailableReason : app.LocalRuntime.Stage;
                runtimeStage.ForeColor = runtimeError != "" ? Theme.Warning : app.LocalRuntime.OfflinePreflightPassed || active ? Theme.Accent : Theme.Muted;
            }
            else
            {
                launchGame.Enabled = !blocked && app.LocalRuntime.IsAvailable;
                inspectGame.Enabled = preflightGame.Enabled = !blocked;
                worldVariant.Enabled = captureFrames.Enabled = !blocked;
                echoCompatibility.Enabled = observeMinimal.Enabled = observe164.Enabled = !blocked && app.LocalRuntime.Options != null;
                ShowLegacyOptions(true);
                SharedLaunchOptions options = active && app.LocalRuntime.CurrentLaunch != null ? app.LocalRuntime.CurrentLaunch.Options : app.LocalRuntime.Options;
                if (!runtimeBusy) runtimeStage.Text = (runtimeError != "" ? runtimeError : app.LocalRuntime.UnavailableReason == "" ? app.LocalRuntime.Stage : app.LocalRuntime.UnavailableReason) + " · Echo：" + (options == null ? "配置无效" : options.EchoDescription);
                runtimeStage.ForeColor = runtimeError != "" ? Theme.Warning : launchGame.Enabled || active ? Theme.Accent : Theme.Muted;
            }
            RenderSummary();
            RefreshInterfaceStyleSelector();
            RefreshMaintenanceControls();
            RefreshRenameControls();
            PushModernState();
        }
        internal async Task SelectOfflineSaveDirectory(string folder)
        {
            runtimeBusy=true;runtimeError="";RenderRuntime();
            try { await Task.Run(()=>app.LocalRuntime.PrepareOfflineProfile(folder)); footer.Text=app.LocalRuntime.Stage+"  "+app.LocalRuntime.SelectedSave; }
            catch(Exception error) { runtimeError=error.Message; footer.Text=error.Message; }
            finally { runtimeBusy=false;RenderRuntime(); }
        }
        internal Task SelectClientForCheck(string path) { return SelectClientProgram(path); }
        internal async Task ImportLegacyForCheck(string source,string sourceFingerprint,string expectedGameName)
        {
            runtimeBusy=true;runtimeError="";RenderRuntime();
            try {
                await Task.Run(()=>app.LocalRuntime.ImportOfflineProfile(source,sourceFingerprint,expectedGameName));
                footer.Text="旧档已导入并切换；原档与导入前进度均保留。";
            }
            catch(Exception error){runtimeError=error.Message;footer.Text=error.Message;throw;}
            finally{runtimeBusy=false;RenderRuntime();}
        }
        internal static OpenFileDialog CreateClientPicker(string current)
        {
            OpenFileDialog picker = new OpenFileDialog { Title = "选择本机 M1 程序", Filter = "M1 程序|M1-Win64-Shipping.exe", CheckFileExists = true, Multiselect = false, RestoreDirectory = true };
            // A fresh install has no saved path. Leave the native picker unseeded.
            if (!string.IsNullOrWhiteSpace(current) && System.IO.File.Exists(current))
            {
                string fullPath = System.IO.Path.GetFullPath(current);
                picker.InitialDirectory = System.IO.Path.GetDirectoryName(fullPath);
                picker.FileName = System.IO.Path.GetFileName(fullPath);
            }
            return picker;
        }
        private async Task SelectClientProgram(string path)
        {
            runtimeBusy = true; RenderRuntime(); directoryFeedback.Text = "正在校验所选 M1 程序…";
            try
            {
                await Task.Run(() => {
                    app.SaveClientProgram(path);
                    if(app.LocalRuntime.PythonBackendSelected && app.LocalRuntime.SelectedSave.Equals(OfflinePreferences.DefaultSave,StringComparison.OrdinalIgnoreCase)) app.LocalRuntime.PrepareOfflineProfile(OfflinePreferences.DefaultSave);
                }); runtimeError=""; UpdateDirectoryState();
                directoryFeedback.Text = "M1 指纹校验通过，已保存程序位置"; directoryFeedback.ForeColor = Theme.Accent;
            }
            catch (Exception ex) { app.Log.Write("m1-save-error", ex); directoryFeedback.ForeColor = Theme.Warning; directoryFeedback.Text = "未更改程序位置：" + ex.Message; }
            finally { runtimeBusy = false; RenderRuntime(); }
        }
        private void UpdateDirectoryState()
        {
            savedPath.Visible = false;
            directoryInput.Text = app.LocalRuntime.ClientEntry;
            if (app.LocalRuntime.PythonBackendSelected) { directoryFeedback.Text = app.LocalRuntime.LastSha256 == DirectLocalRuntime.ExpectedSha256 ? "同版游戏文件校验通过。" : "选择同版 M1 程序，存档将自动保存在 data\\launcher。"; directoryFeedback.ForeColor = Theme.Muted; return; }
            directoryFeedback.Text = app.LocalRuntime.UnavailableReason == "" ? "M1 指纹校验通过" : app.LocalRuntime.UnavailableReason;
            directoryFeedback.ForeColor = app.LocalRuntime.IsAvailable ? Theme.Accent : Theme.Warning;
        }
    }
}

