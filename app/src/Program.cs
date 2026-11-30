using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Gpw.Updates;

namespace Gpw.Client
{
    internal static class Program
    {
        [STAThread]
        private static int Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (PythonBackendSettings.OfflineCandidate && args.Length == 2 && Array.IndexOf(new string[] { "--paths-check", "--screenshot", "--self-test", "--desktop-self-test", "--integration-check" }, args[0]) >= 0)
            {
                try { SafePath.Data(Path.GetFullPath(args[1])); }
                catch (ArgumentException) { return 2; }
            }
            if (args.Length == 2 && args[0] == "--pure-offline-check") return PureOfflineCheckMode.Run(args[1]);
            if (args.Length == 2 && args[0] == "--python-backend-check") return PythonDesktopCheckMode.Run(args[1]);
            if (args.Length == 2 && args[0] == "--python-backend-stop-check") return PythonDesktopCheckMode.Run(args[1], true);
            if (args.Length == 1 && args[0] == "--legacy-save-tool")
            {
                if (PythonBackendSettings.OfflineCandidate) return 2;
                try { using (LegacySaveWindow legacy = new LegacySaveWindow()) Application.Run(legacy); return 0; }
                catch (Exception error) { MessageBox.Show("旧档工具无法打开：" + error.Message, ProductInfo.Name); return 2; }
            }
            if (args.Length == 2 && args[0] == "--member-dialog") return PythonBackendSettings.OfflineCandidate ? 2 : MemberSetupDialog.Run(args[1]);
            if (args.Length == 2 && args[0] == "--paths-check") { XmlDisk.Save(Path.GetFullPath(args[1]), new RuntimeResolvedPaths(), false); return 0; }
            if (args.Length == 2 && (args[0] == "--screenshot" || args[0] == "--self-test" || args[0] == "--desktop-self-test" || args[0] == "--integration-check")) return CheckMode.Run(args[0], args[1]);
            string dataDirectory;
            try
            {
                dataDirectory = RuntimePaths.DesktopData;
            }
            catch (Exception e)
            {
                MessageBox.Show("环境配置未完成：" + e.Message, ProductInfo.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return 2;
            }
            if (args.Length == 2 && args[0] == "--data-dir") { try { dataDirectory = SafePath.Local(args[1]); } catch (Exception e) { MessageBox.Show(e.Message, ProductInfo.Name); return 2; } }
            else if (args.Length != 0) { MessageBox.Show("仅支持 --data-dir <绝对路径>。", ProductInfo.Name); return 2; }
            try { dataDirectory = SafePath.Data(dataDirectory); } catch (Exception e) { MessageBox.Show(e.Message, ProductInfo.Name); return 2; }
            try
            {
                if (UpdateInstaller.NeedsRecovery(PythonBackendSettings.DesktopRoot))
                {
                    string plan = UpdateInstaller.PrepareRecoveryHandoff(PythonBackendSettings.DesktopRoot, Process.GetCurrentProcess().Id, true);
                    UpdateInstaller.StartUpdater(PythonBackendSettings.DesktopRoot, plan);
                    return 0; // The independent worker waits for this exact image to exit.
                }
            }
            catch (Exception error)
            {
                MessageBox.Show("上次程序更新需要恢复，尚未启动后台或游戏。\r\n" + error.Message, ProductInfo.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return 4;
            }
            LocalLog log = new LocalLog(dataDirectory);
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object sender, ThreadExceptionEventArgs e)
            {
                log.Write("ui-error", e.Exception);
                MessageBox.Show("操作未完成。请检查目录访问权限后重试；错误类型：" + e.Exception.GetType().Name, ProductInfo.Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
            };
            try
            {
                string key;
                using (SHA256 sha = SHA256.Create()) key = BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(dataDirectory.ToUpperInvariant()))).Replace("-", "");
                bool created;
                using (Mutex mutex = new Mutex(true, "Local\\GPW-Client-" + key, out created))
                {
                    if (!created) { MessageBox.Show("这个配置目录已有客户端运行，请切换到已打开的窗口。", ProductInfo.Name); return 3; }
                    try
                    {
                        ClientApplication app = new ClientApplication(dataDirectory);
                        if (app.NeedsNotice)
                            using (NoticeWindow notice = new NoticeWindow(app))
                                if (notice.ShowDialog() != DialogResult.OK) return 0;
                        using (MainWindow window = new MainWindow(app)) Application.Run(window);
                    }
                    finally { mutex.ReleaseMutex(); }
                }
                return 0;
            }
            catch (Exception ex)
            {
                log.Write("startup-error", ex);
                MessageBox.Show("客户端无法启动。请检查程序旁 data 目录的写入权限及设置版本。\r\n错误类型：" + ex.GetType().Name + "\r\n" + ex.Message, ProductInfo.Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
