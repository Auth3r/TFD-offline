using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed class RuntimeWindow : DarkWindow
    {
        private readonly DirectLocalRuntime runtime;
        private readonly Label status;
        private readonly TextBox details;
        private readonly Button inspect, launch, service;
        private readonly Timer timer;
        private bool busy;
        public RuntimeWindow(DirectLocalRuntime model)
        {
            runtime = model; Text = "GPW · 本地游戏启动"; Name = "runtimeWindow";
            ClientSize = new Size(980, 620); MinimumSize = new Size(1000, 660);
            Theme.Label(this, "本地游戏启动", "runtimeTitle", 24, 20, 920, 44, 22, true);
            Theme.Label(this, "检查运行前置：游戏本体、本地服务与桥接", "runtimeScope", 26, 76, 920, 30, 12, false);
            TextBox entry = new TextBox { Name = "runtimeEntry", ReadOnly = true, Text = DirectLocalRuntime.Entry, Location = new Point(24, 124), Size = new Size(930, 32), Font = Theme.Font(10, false) }; Controls.Add(entry);
            inspect = Theme.Button(this, "检查启动入口", "inspectRuntime", 24, 178, 184, false);
            launch = Theme.Button(this, "缺少运行前置", "launchRuntime", 226, 178, 184, false); launch.Enabled = false; launch.ForeColor = Theme.Muted;
            inspect.Click += async delegate { await Inspect(); };
            service = Theme.Button(this, "启动 GPW 服务", "serviceRuntime", 430, 178, 210, false);
            service.Click += async delegate { await ServiceOperation(false); };
            status = Theme.Label(this, DirectLocalRuntime.MissingRuntime, "runtimeStatus", 24, 246, 930, 64, 12, false);
            details = new TextBox { Name = "runtimeDetails", Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Location = new Point(24, 326), Size = new Size(930, 260), Font = Theme.Font(10, false), BackColor = Theme.Surface, ForeColor = Theme.Text, Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top | AnchorStyles.Bottom }; Controls.Add(details);
            timer = new Timer { Interval = 2000 };
            timer.Tick += async delegate { if (busy) return; if (runtime.Services.Active) await ServiceOperation(true); else Render(); };
            timer.Start(); Render();
            FormClosing += async delegate(object sender, FormClosingEventArgs e)
            {
                if (busy) { e.Cancel = true; return; }
                if (runtime.Services.Active) { e.Cancel = true; await ServiceOperation(false); Close(); }
            };
            FormClosed += delegate { timer.Stop(); timer.Dispose(); };
            CompleteLayout();
        }
        private async Task ServiceOperation(bool refresh)
        {
            busy = true; Render();
            try
            {
                await Task.Run(() => { if (refresh) runtime.Services.Refresh(); else if (runtime.Services.Active) runtime.Services.Stop(); else runtime.Services.Start(); });
                status.Text = runtime.Services.Record.Ready ? "GPW 自有服务已接入；游戏启动/连接适配器仍缺失。" : (runtime.Services.Active ? "GPW 自有服务异常；真实游戏未启动。" : "GPW 自有服务已停止；真实游戏未启动。");
            }
            catch (Exception e) { status.Text = "GPW 服务操作失败：" + e.Message; }
            finally { busy = false; Render(); }
        }
        private async Task Inspect()
        {
            busy = true; inspect.Enabled = launch.Enabled = false; status.Text = "正在只读核对主程序 SHA-256…";
            try { await Task.Run(() => runtime.Inspect()); status.Text = "主程序指纹匹配；缺少本地服务与桥接，不能启动。"; }
            catch (Exception e) { status.Text = "入口检查失败：" + e.Message; }
            finally { busy = false; Render(); }
        }
        private void Render()
        {
            inspect.Enabled = !busy && !runtime.Lifecycle.Active;
            service.Enabled = !busy;
            service.Text = runtime.Services.Active ? "停止 GPW 服务" : "启动 GPW 服务";
            launch.Enabled = !busy && runtime.IsAvailable;
            RuntimeRecord r = runtime.Lifecycle.Record;
            details.Text = "游戏主程序：用户指定；历史正常运行需要先开TFD-Offline。\r\n文件指纹：" + (runtime.LastSha256 ?? "尚未检查") +
                "\r\n游戏本地服务：尚未接入；缺少游戏启动/连接适配器。" +
                "\r\nGPW 自有服务：" + runtime.Services.Record.State + " · PID " + runtime.Services.Record.WorkerPid +
                "\r\n服务实例：" + runtime.Services.Record.InstanceId + " · 健康 HTTP " + runtime.Services.Record.HttpStatus +
                "\r\n服务错误：" + runtime.Services.Record.Error +
                "\r\n\r\n游戏运行记录：" + r.State +
                "\r\n本轮 ID：" + r.RunId + "\r\n进程 ID：" + (r.Pid == 0 ? "—" : r.Pid.ToString()) +
                "\r\n请求成功 UTC：" + r.StartedUtc + "\r\n退出 UTC：" + r.FinishedUtc +
                "\r\n退出码：" + (r.HasExitCode ? r.ExitCode.ToString() : "尚无") + "\r\n" + r.Error;
            if (r.State == "Running") status.Text = "游戏进程已创建 · PID " + r.Pid + "；服务连接未验证。";
            else if (r.State == "Exited") status.Text = "受管游戏进程已退出 · 退出码 " + r.ExitCode + "；退出码不代表游戏业务成功。";
        }
    }
}
