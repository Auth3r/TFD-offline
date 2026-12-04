using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Gpw.Updates;

namespace Gpw.Client
{
    internal sealed partial class MainWindow
    {
        private long modernPageRevision, modernSourceRevision;
        private Dictionary<string, string> modernSourceKeys;
        private string modernSourceStatus = "";

        private void OnManagementPageChanged()
        {
            modernPageRevision++;
            modernNicknamePage = ModernVisible && currentPage == "saves";
            // Native update/navigation methods may bring a hidden panel forward.
            // Keep the selected interface while publishing their canonical page.
            if (ModernVisible) DisplayModernInterface(true);
            PushModernState();
        }

        internal async Task SwitchInterfaceStyle(string style)
        {
            if (style != "modern" && style != "classic") throw new ArgumentException("请选择新版或经典界面。");
            string page = currentPage;
            if (app.Settings.InterfaceStyle != style) app.SaveInterfaceStyle(style);
            if (style == "classic") ShowClassicInterface(false);
            else await ShowModernInterface(false);
            currentPage = page;
            if (ModernVisible) OnManagementPageChanged();
            else NavigatePage(page);
            RefreshInterfaceStyleSelector();
        }

        private async Task SelectModernManagementPage(string page)
        {
            if (!pages.ContainsKey(page)) return;
            currentPage = page;
            OnManagementPageChanged();
            if (modernNicknamePage) await LoadInlineNickname(true);
        }

        private static bool ControlEnabled(Control control) { return control != null && control.Enabled; }
        private static bool BooleanValue(string text, out bool value) { return Boolean.TryParse(text, out value); }

        private async Task<bool> HandleModernManagementAction(string action, string value)
        {
            if (action == "maintenance-clean") { await CleanMaintenance(); return true; }
            if (action == "interface-style") { await SwitchInterfaceStyle(value); return true; }
            if (action == "page" || action == "saves" || action == "versions" || action == "settings")
            {
                await SelectModernManagementPage(action == "page" ? value : action);
                return true;
            }
            if (action.StartsWith("update-", StringComparison.Ordinal))
            {
                try
                {
                    bool flag;
                    if (action == "update-channel" && ControlEnabled(updateChannel) && (value == "stable" || value == "test")) updateChannel.SelectedIndex = value == "test" ? 1 : 0;
                    else if (action == "update-auto-check" && ControlEnabled(autoUpdateCheck) && BooleanValue(value, out flag)) autoUpdateCheck.Checked = flag;
                    else if (action == "update-check" && ControlEnabled(checkUpdateButton)) await CheckUpdates(false);
                    else if (action == "update-download" && ControlEnabled(downloadUpdateButton)) await DownloadUpdate();
                    else if (action == "update-import" && ControlEnabled(importUpdateButton)) await ImportUpdate();
                    else if (action == "update-install" && ControlEnabled(installUpdateButton)) HandoffUpdate(false);
                    else if (action == "update-rollback" && ControlEnabled(rollbackUpdateButton)) HandoffUpdate(true);
                    else if (action == "update-cancel" && ControlEnabled(cancelUpdateButton) && updateCancellation != null) updateCancellation.Cancel();
                    else if (action == "update-source-save" && !updateBusy && !maintenanceBusy) SaveModernUpdateSource(value);
                    else if (action == "update-key-import" && !updateBusy && !maintenanceBusy) ImportModernUpdateKey(value);
                }
                catch (Exception error)
                {
                    updateStatus.Text = "操作未完成：" + error.Message;
                    if (action == "update-source-save" || action == "update-key-import") modernSourceStatus = updateStatus.Text;
                    app.Log.Write("modern-update-action", error);
                }
                return true;
            }
            if (action == "open-save")
            {
                OpenFolder(app.LocalRuntime.SelectedSave, "所选存档目录尚未建立，请先选择或准备自己的存档。");
                return true;
            }
            if (action == "choose-save")
            {
                if (ControlEnabled(chooseSaveDirectory))
                {
                    string before = app.LocalRuntime.SelectedSave, message = footer.Text;
                    await ChooseSaveDirectory();
                    if (before == app.LocalRuntime.SelectedSave && message == footer.Text) footer.Text = "所选存档目录未变化。";
                }
                return true;
            }
            if (action == "create-test") { if (ControlEnabled(createTestSave)) await ChangeTestProfile(true); return true; }
            if (action == "use-test") { if (ControlEnabled(useTestSave)) await ChangeTestProfile(false); return true; }
            if (action == "legacy")
            {
                if (ControlEnabled(legacyButton))
                {
                    string before = app.LocalRuntime.SelectedSave, message = footer.Text;
                    await OpenLegacyImport();
                    if (before == app.LocalRuntime.SelectedSave && message == footer.Text) footer.Text = "未导入旧存档，当前所选存档未变化。";
                }
                return true;
            }
            bool setting;
            if (action == "echo")
            {
                if (ControlEnabled(echoCompatibility) && BooleanValue(value, out setting))
                {
                    CheckState selected = setting ? CheckState.Checked : CheckState.Unchecked;
                    bool changed = echoCompatibility.CheckState != selected;
                    echoCompatibility.CheckState = selected;
                    footer.Text = changed && runtimeError != "" ? runtimeError : "当前 Echo 兼容模式：" + (setting ? "开启" : "关闭") + "。";
                }
                return true;
            }
            if (action == "observe-minimal" || action == "observe-164" || action == "capture" || action == "world-variant")
            {
                if (app.LocalRuntime.PythonBackendSelected) return true;
                if (action == "observe-minimal" && ControlEnabled(observeMinimal) && BooleanValue(value, out setting)) observeMinimal.Checked = setting;
                else if (action == "observe-164" && ControlEnabled(observe164) && BooleanValue(value, out setting)) observe164.Checked = setting;
                else if (action == "capture" && ControlEnabled(captureFrames) && BooleanValue(value, out setting)) captureFrames.Checked = setting;
                else if (action == "world-variant" && ControlEnabled(worldVariant) && (value == "default" || value == "legacy")) worldVariant.SelectedIndex = value == "legacy" ? 1 : 0;
                return true;
            }
            return false;
        }

        private void ResetModernUpdateSourceDraft()
        {
            modernSourceRevision++;
            modernSourceKeys = null;
            modernSourceStatus = "";
        }

        private void SaveModernUpdateSource(string value)
        {
            if (value == null || value.Length > 16384) throw new InvalidDataException("更新源设置无效。");
            var request = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(value);
            object repository, stable, test;
            if (request == null || request.Count != 3 || !request.TryGetValue("repository", out repository) || !(repository is string)
                || !request.TryGetValue("stableUrl", out stable) || !(stable is string) || !request.TryGetValue("testUrl", out test) || !(test is string))
                throw new InvalidDataException("请填写完整的更新源设置。");
            if (((string)repository).Length > 200 || ((string)stable).Length > 4096 || ((string)test).Length > 4096)
                throw new InvalidDataException("更新源设置过长。");
            var keys = modernSourceKeys ?? new Dictionary<string, string>(updateSettings.TrustedKeys, StringComparer.Ordinal);
            SaveUpdateSourceConfiguration(UpdateRoot, updateSettings, (string)repository, (string)stable, (string)test, keys);
            UpdateSourceConfigurationSaved();
            modernSourceStatus = updateStatus.Text;
        }

        private void ImportModernUpdateKey(string id)
        {
            ValidatePublisherKeyId(id);
            using (var picker = new OpenFileDialog { Title = "选择可信发布公钥", Filter = "RSA 公钥 (*.xml)|*.xml", CheckFileExists = true, Multiselect = false, RestoreDirectory = true })
            {
                if (picker.ShowDialog(this) != DialogResult.OK) return;
                var keys = modernSourceKeys ?? new Dictionary<string, string>(updateSettings.TrustedKeys, StringComparer.Ordinal);
                AddPublisherPublicKey(keys, id, picker.FileName);
                modernSourceKeys = keys;
                modernSourceStatus = "已读取发布公钥，保存更新源设置后生效。";
            }
        }

        private object ModernVersionsState()
        {
            UpdateManifest target = preparedUpdate == null ? offeredUpdate : preparedUpdate.Manifest;
            var keys = modernSourceKeys ?? updateSettings.TrustedKeys;
            var ids = new List<string>(keys.Keys); ids.Sort(StringComparer.Ordinal);
            return new {
                currentVersion = ReleaseIdentity.Version, currentBuild = ReleaseIdentity.Build,
                currentText = "v" + ReleaseIdentity.Version + " · " + ReleaseIdentity.Build,
                channel = updateSettings.Channel, autoCheck = autoUpdateCheck.Checked, busy = updateBusy,
                targetText = updateTarget.Text, targetVersion = target == null ? "" : target.Version, targetBuild = target == null ? "" : target.Build,
                scope = updateScope.Text, status = updateStatus.Text, sourceSummary = updateSource.Text,
                notes = target == null ? "" : target.Notes, testFocus = target == null ? "" : target.TestFocus, knownIssues = target == null ? "" : target.KnownIssues,
                detailsText = updateNotes.Text,
                progress = new { visible = updateProgressRequestedVisible, indeterminate = updateProgress.Style == ProgressBarStyle.Marquee, value = updateProgress.Value },
                canCheck = ControlEnabled(checkUpdateButton), canImport = ControlEnabled(importUpdateButton), canDownload = ControlEnabled(downloadUpdateButton),
                canInstall = ControlEnabled(installUpdateButton), canRollback = ControlEnabled(rollbackUpdateButton), canCancel = ControlEnabled(cancelUpdateButton),
                canChangeChannel = ControlEnabled(updateChannel), canAutoCheck = ControlEnabled(autoUpdateCheck),
                source = new { repository = updateSettings.GitHubRepository, stableUrl = updateSettings.StableManifestUrl, testUrl = updateSettings.TestManifestUrl,
                    revision = modernSourceRevision, keyCount = keys.Count, keyIds = ids.ToArray(), status = modernSourceStatus,
                    canSave = !updateBusy && !maintenanceBusy, canImportKey = !updateBusy && !maintenanceBusy }
            };
        }

        private object ModernSavesState()
        {
            bool python = app.LocalRuntime.PythonBackendSelected;
            return new {
                directory = app.LocalRuntime.SelectedSave, accountDatabase = ModernAccountDatabase, accountExists = File.Exists(ModernAccountDatabase),
                status = footer.Text, testDirectory = python ? app.LocalRuntime.TestProfileDirectory : "",
                hasTestProfile = python && app.LocalRuntime.HasIndependentTestProfile, testSelected = python && app.LocalRuntime.IsIndependentTestProfileSelected,
                canOpen = Directory.Exists(app.LocalRuntime.SelectedSave), canChoose = ControlEnabled(chooseSaveDirectory),
                canCreateTest = ControlEnabled(createTestSave), canUseTest = ControlEnabled(useTestSave), canImport = ControlEnabled(legacyButton)
            };
        }

        private object ModernSettingsState()
        {
            bool python = app.LocalRuntime.PythonBackendSelected;
            return new { interfaceStyle = app.Settings.InterfaceStyle, backend = python ? "python" : "legacy",
                maintenance = ModernMaintenanceState(),
                advanced = new { pythonBackend = python, echo = echoCompatibility.CheckState == CheckState.Checked,
                    echoIndeterminate = echoCompatibility.CheckState == CheckState.Indeterminate,
                    echoDescription = python ? "连接兼容用途；不代表玩法恢复，也不会重复执行业务请求。" : app.LocalRuntime.Options == null ? "配置无效" : app.LocalRuntime.Options.EchoDescription,
                    canEcho = ControlEnabled(echoCompatibility), showLegacy = !python,
                    observeMinimal = observeMinimal.Checked, canObserveMinimal = !python && ControlEnabled(observeMinimal),
                    observe164 = observe164.Checked, canObserve164 = !python && ControlEnabled(observe164),
                    capture = captureFrames.Checked, canCapture = !python && ControlEnabled(captureFrames),
                    worldVariant = worldVariant.SelectedIndex == 1 ? "legacy" : "default", canWorldVariant = !python && ControlEnabled(worldVariant),
                    status = footer.Text }
            };
        }
    }
}
