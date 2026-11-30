using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal static class AccountLocations
    {
        public static string EnsureDefaultDirectory(string projectRoot)
        {
            string folder = SafePath.Local(Path.Combine(projectRoot, "data", "accounts"));
            Directory.CreateDirectory(folder);
            return folder;
        }
        public static string[] Find(string projectRoot, string previous, string configuredDatabase)
        {
            List<string> found = new List<string>();
            foreach (string candidate in new[] { previous, String.IsNullOrWhiteSpace(configuredDatabase) ? "" : Path.GetDirectoryName(configuredDatabase), Path.Combine(projectRoot, "data", "accounts") })
            {
                if (String.IsNullOrWhiteSpace(candidate)) continue;
                try
                {
                    string full = SafePath.Local(candidate);
                    if (Directory.Exists(full) && !found.Exists(p => String.Equals(p, full, StringComparison.OrdinalIgnoreCase))) found.Add(full);
                }
                catch (Exception e)
                {
                    if (!(e is ArgumentException || e is IOException || e is UnauthorizedAccessException || e is NotSupportedException)) throw;
                }
            }
            return found.ToArray();
        }
    }

    internal sealed class SaveLocationsWindow : DarkWindow
    {
        private readonly ClientApplication app;
        private readonly ComboBox locations;
        private readonly Label status, accountPath;
        private readonly Button locate, browse, configure;
        private bool busy, loadingLocations;
        private string appliedDirectory = "";
        public SaveLocationsWindow(ClientApplication application)
        {
            app = application; Text = "离线账号进度库与游戏环境"; Name = "saveLocationsWindow";
            ClientSize = new Size(830, 535); MinimumSize = new Size(830, 535); MaximizeBox = false;
            Theme.Label(this, "离线账号进度库", "accountLocationTitle", 26, 20, 770, 40, 20, true);
            Theme.Label(this, "本项目的 SQLite 账号库，保存角色、背包和进度。", "accountLocationHelp", 28, 77, 770, 30, 11, false);
            accountPath = Theme.Label(this, "账号库文件：" + Path.Combine(RuntimePaths.ProjectRoot, "data", "accounts", "accounts.sqlite3"), "selectedAccountPath", 28, 117, 770, 60, 10, false);
            locations = new ComboBox { Name = "accountLocations", AccessibleName = "离线账号库目录", DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(28, 190), Size = new Size(770, 32), Font = Theme.Font(10, false), BackColor = Theme.Surface, ForeColor = Theme.Text, DropDownWidth = 1000 };
            Controls.Add(locations); locations.SelectedIndexChanged += delegate { Describe(); if (!loadingLocations) SaveSelection(); };
            locate = Theme.Button(this, "自动定位", "locateAccounts", 28, 244, 150, false);
            browse = Theme.Button(this, "选择目录…", "browseAccounts", 196, 244, 150, false);
            status = Theme.Label(this, "", "accountLocationStatus", 28, 307, 770, 100, 10, false); status.ForeColor = Theme.Warning;
            Theme.Label(this, "启动游戏使用所选目录中的 accounts.sqlite3。缺库会停止，不回退默认库；切换目录不会复制或覆盖存档。", "accountLocationNotice", 28, 416, 770, 44, 10, false);
            configure = Theme.Button(this, "配置游戏环境…", "configureMemberEnvironment", 28, 477, 200, true);
            locate.Click += delegate { Locate(); };
            browse.Click += delegate
            {
                try
                {
                    string folder = FolderPicker.Pick(this, "选择离线账号进度库所在目录", locations.SelectedItem as string ?? Path.Combine(RuntimePaths.ProjectRoot, "data", "accounts"));
                    if (folder == null) return;
                    if (!locations.Items.Contains(folder)) locations.Items.Add(folder);
                    locations.SelectedItem = folder;
                }
                catch (Exception e) { status.Text = "选择未完成：" + e.Message; }
            };
            configure.Click += async delegate { await Configure(); };
            FormClosing += delegate(object sender, FormClosingEventArgs e) { if (busy) e.Cancel = true; };
            Locate(); CompleteLayout();
        }
        private void Locate()
        {
            loadingLocations = true;
            locations.Items.Clear();
            string creationError = "";
            try { AccountLocations.EnsureDefaultDirectory(RuntimePaths.ProjectRoot); }
            catch (Exception e)
            {
                if (!(e is ArgumentException || e is IOException || e is UnauthorizedAccessException)) throw;
                creationError = "默认账号库目录未能创建，请检查写入权限或选择其他目录。\r\n";
            }
            string[] found = AccountLocations.Find(RuntimePaths.ProjectRoot, app.Settings.AccountDirectory, RuntimePaths.AccountDatabase);
            locations.Items.AddRange(found);
            string current = RuntimePaths.HasLocalConfiguration ? Path.GetDirectoryName(RuntimePaths.AccountDatabase) : app.Settings.AccountDirectory;
            int saved = Array.FindIndex(found, p => String.Equals(p, current, StringComparison.OrdinalIgnoreCase));
            if (saved >= 0) locations.SelectedIndex = saved;
            else if (found.Length == 1) locations.SelectedIndex = 0;
            else status.Text = found.Length == 0 ? "未定位到账号库目录，请选择你自己的离线账号进度库目录。" : "定位到多个目录，请选择需要使用的位置。不会自动导入其中的库。";
            loadingLocations = false;
            if (locations.SelectedIndex >= 0) SaveSelection();
            if (creationError != "") status.Text = creationError + status.Text;
        }
        private void Describe()
        {
            if (locations.SelectedItem == null) return;
            string file = Path.Combine((string)locations.SelectedItem, "accounts.sqlite3");
            accountPath.Text = "账号库文件：" + file;
            status.Text = File.Exists(file) ? "当前账号库：" + file + "\r\n启动游戏将使用此库；兼容性由运行前检查验证。" : "所选目录尚无 accounts.sqlite3。启动游戏会明确停止，不会改用默认目录中的库；启动器仍可使用。";
        }
        private void SaveSelection()
        {
            try
            {
                if (locations.SelectedItem == null) return;
                app.SaveAccountDirectory((string)locations.SelectedItem); appliedDirectory = (string)locations.SelectedItem; Describe(); status.Text += RuntimePaths.HasLocalConfiguration ? "\r\n已自动更新所有启动入口共用的账号库路径。" : "\r\n目录已保存；首次环境配置将在此目录使用或导入账号库。";
            }
            catch (Exception e)
            {
                loadingLocations = true; locations.SelectedItem = appliedDirectory; loadingLocations = false;
                status.Text = "目录未切换：" + e.Message + (appliedDirectory == "" ? "" : "\r\n继续使用：" + appliedDirectory);
            }
        }
        private async Task Configure()
        {
            busy = true; locations.Enabled = locate.Enabled = browse.Enabled = configure.Enabled = false;
            status.Text = "正在检测游戏环境。请在独立选择窗口中完成操作；取消后仍可留在启动器。";
            try { await Task.Run((Action)MemberSetupDialog.ConfigureEnvironment); status.Text = "游戏环境配置已通过。关闭此窗口返回概览，继续运行前检查。"; }
            catch (Exception e) { status.Text = "游戏环境未配置完成；启动器仍可使用。\r\n" + e.Message; }
            finally { busy = false; locations.Enabled = locate.Enabled = browse.Enabled = configure.Enabled = true; }
        }
    }
}
