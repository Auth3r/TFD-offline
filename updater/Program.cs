using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Gpw.Updates;

[assembly: AssemblyTitle("TFD Launcher Updater")]
[assembly: AssemblyVersion(Gpw.Updates.ReleaseIdentity.AssemblyVersion)]
[assembly: AssemblyFileVersion(Gpw.Updates.ReleaseIdentity.FileVersion)]

namespace Gpw.Updater
{
    sealed class ImmediateProgress : IProgress<UpdateProgress>
    {
        readonly Action<UpdateProgress> callback;
        internal ImmediateProgress(Action<UpdateProgress> action) { callback = action; }
        public void Report(UpdateProgress value) { callback(value); }
    }
    static class Program
    {
        [STAThread] static int Main(string[] args)
        {
            Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
            string plan = null; bool headless = false;
            if (args.Length != 0)
            {
                if (args.Length < 2 || args[0] != "--plan" || (args.Length != 2 && (args.Length != 3 || args[2] != "--headless"))) return 2;
                plan = Path.GetFullPath(args[1]); headless = args.Length == 3;
            }
            if (!headless) { Application.Run(new UpdaterWindow(plan)); return 0; }
            try { UpdateInstaller.ExecutePlan(plan, new ImmediateProgress(v => SaveStatus(plan, v)), CancellationToken.None); return 0; }
            catch (Exception error) { SaveStatus(plan, new UpdateProgress("Failed", error.Message)); return 1; }
        }
        internal static void SaveStatus(string plan, UpdateProgress value)
        {
            if (plan == null) return;
            // ExecutePlan validates containment before doing any installation;
            // status goes beside an already-existing owned handoff plan only.
            try
            {
            plan = UpdatePaths.ResolveFinalPath(plan); if (!File.Exists(plan) || new FileInfo(plan).Length > 65536) return;
            var raw = UpdateTrust.Json.Deserialize<UpdatePlan>(File.ReadAllText(plan)); if (raw == null) return;
            var validated = UpdateInstaller.ReadPlan(raw.Root, plan);
            string directory = Path.GetDirectoryName(plan), worker = Path.Combine(directory, "TFD.Updater.exe");
            if (!String.Equals(UpdateProcesses.Image(Process.GetCurrentProcess().Id), worker, StringComparison.OrdinalIgnoreCase) || UpdatePaths.Hash(worker) != validated.WorkerSha256) return;
            UpdatePaths.AtomicText(Path.Combine(directory, "status.json"), UpdateTrust.Json.Serialize(new {
                state = value.State, message = value.Message, percent = value.Percent,
                pid = Process.GetCurrentProcess().Id, image = UpdateProcesses.Image(Process.GetCurrentProcess().Id),
                startedUtcTicks = Process.GetCurrentProcess().StartTime.ToUniversalTime().Ticks, gameStarted = false,
                utc = DateTime.UtcNow.ToString("o") }));
            }
            catch (Exception) { /* Status observation cannot authorize or abort a program transaction. */ }
        }
    }
    sealed class UpdaterWindow : Form
    {
        readonly string plan;
        readonly CancellationTokenSource cancellation = new CancellationTokenSource();
        readonly Label title, state, detail;
        readonly ProgressBar bar;
        readonly Button close;
        bool running;
        internal UpdaterWindow(string path)
        {
            plan = path; Text = "TFD Launcher 更新器"; StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(650, 350); MinimumSize = new Size(620, 350); BackColor = Color.FromArgb(17, 19, 24); ForeColor = Color.FromArgb(239, 241, 245);
            AutoScaleMode = AutoScaleMode.None; Font = new Font("Microsoft YaHei UI", 10);
            title = new Label { Text = "程序更新", Location = new Point(30, 27), Size = new Size(580, 40), Font = new Font("Microsoft YaHei UI", 20, FontStyle.Bold) };
            state = new Label { Text = plan == null ? "尚未收到更新任务" : "正在验证更新交接…", Location = new Point(32, 91), Size = new Size(580, 48), Font = new Font("Microsoft YaHei UI", 12) };
            detail = new Label { Text = "v" + ReleaseIdentity.Version + " · Build " + ReleaseIdentity.Build + "\r\n仅替换程序文件，账号、存档、设置与缓存保持原位。", Location = new Point(32, 151), Size = new Size(580, 62), ForeColor = Color.FromArgb(162, 170, 186) };
            bar = new ProgressBar { Location = new Point(32, 231), Size = new Size(580, 8), Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top, Style = ProgressBarStyle.Continuous };
            close = new Button { Text = "关闭", Location = new Point(466, 282), Size = new Size(146, 36), FlatStyle = FlatStyle.Flat, BackColor = Color.FromArgb(25, 28, 35), ForeColor = ForeColor, Anchor = AnchorStyles.Right | AnchorStyles.Bottom };
            close.Click += delegate { if (running) cancellation.Cancel(); else Close(); };
            Controls.AddRange(new Control[] { title, state, detail, bar, close });
            using (var graphics = CreateGraphics())
            { float ratio = graphics.DpiX / 96f; if (Math.Abs(ratio - 1f) > 0.01f) Scale(new SizeF(ratio, ratio)); }
            FormClosing += delegate(object sender, FormClosingEventArgs args) { if (running) { cancellation.Cancel(); args.Cancel = true; state.Text = "正在安全停止并核对程序恢复状态…"; } };
            Shown += async delegate { if (plan != null) await Run(); };
        }
        async Task Run()
        {
            running = true; close.Text = "取消等待";
            var progress = new Progress<UpdateProgress>(value => {
                state.Text = value.Message; Program.SaveStatus(plan, value);
                close.Text = value.State == "Waiting" ? "取消等待" : "安全取消";
                if (value.Percent < 0) bar.Style = ProgressBarStyle.Marquee;
                else { bar.Style = ProgressBarStyle.Continuous; bar.Value = Math.Max(0, Math.Min(100, value.Percent)); }
            });
            try { await Task.Run(() => UpdateInstaller.ExecutePlan(plan, progress, cancellation.Token)); state.Text = "程序更新完成"; bar.Style = ProgressBarStyle.Continuous; bar.Value = 100; }
            catch (OperationCanceledException) { state.Text = "已取消；如发生替换，旧程序已按恢复记录处理。"; Program.SaveStatus(plan, new UpdateProgress("Cancelled", state.Text)); }
            catch (Exception error) { state.Text = "未完成：" + error.Message; Program.SaveStatus(plan, new UpdateProgress("Failed", state.Text)); }
            finally { running = false; close.Text = "关闭"; }
        }
    }
}
