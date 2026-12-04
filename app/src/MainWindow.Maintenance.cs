using System;
using System.Globalization;
using System.Threading.Tasks;

namespace Gpw.Client
{
    internal sealed partial class MainWindow
    {
        private bool maintenanceBusy;
        private string maintenanceFeedback = "清理陈旧临时文件、历史日志和不再使用的更新缓存；保留存档、配置及程序回退记录。";

        private bool CanCleanMaintenance
        {
            get { return !maintenanceBusy && !runtimeBusy && !updateBusy && !app.LocalRuntime.Lifecycle.Active && !app.LocalRuntime.OfflineExitConfirmationPending; }
        }

        private void RefreshMaintenanceControls()
        {
            if (maintenanceClean == null || maintenanceStatus == null || IsDisposed) return;
            maintenanceClean.Enabled = CanCleanMaintenance;
            maintenanceClean.Text = maintenanceBusy ? "正在清理…" : "一键清理";
            maintenanceStatus.Text = maintenanceFeedback;
        }

        private object ModernMaintenanceState()
        {
            return new { busy = maintenanceBusy, canClean = CanCleanMaintenance, status = maintenanceFeedback };
        }

        private async Task CleanMaintenance()
        {
            if (!CanCleanMaintenance) return;
            var options = new MaintenanceCleanupOptions {
                Root = UpdateRoot, DesktopDataDirectory = app.DataDirectory,
                PreparedUpdateDirectory = preparedUpdate == null ? null : preparedUpdate.Directory
            };
            options.ProtectedPaths.Add(app.LocalRuntime.SelectedSave);
            options.ProtectedPaths.Add(app.LocalRuntime.CurrentControl);
            options.ProtectedPaths.Add(app.LocalRuntime.RunDirectory);
            options.ProtectedPaths.Add(app.Settings.AccountDirectory);
            maintenanceBusy = true; runtimeBusy = true;
            maintenanceFeedback = "正在清理启动器文件…";
            RenderRuntime(); RefreshUpdateButtons();
            try
            {
                MaintenanceCleanupResult value = await Task.Run(() => MaintenanceCleanup.Clean(options));
                maintenanceFeedback = "已删除 " + value.Files.ToString(CultureInfo.InvariantCulture) + " 个文件，合计 "
                    + (value.FreedBytes / 1048576.0).ToString("0.##", CultureInfo.CurrentCulture) + " MB。"
                    + " 跳过 " + value.Skipped.ToString(CultureInfo.InvariantCulture) + " 项，错误 " + value.Errors.ToString(CultureInfo.InvariantCulture) + " 项。";
                if (value.Notes.Count != 0) maintenanceFeedback += "\r\n" + String.Join("\r\n", value.Notes.ToArray());
            }
            catch (Exception error)
            {
                maintenanceFeedback = "清理未完成：" + error.Message;
                app.Log.Write("maintenance-cleanup", error);
            }
            finally
            {
                maintenanceBusy = false; runtimeBusy = false;
                if (!IsDisposed) { RenderRuntime(); RefreshUpdateButtons(); }
            }
        }
    }
}
