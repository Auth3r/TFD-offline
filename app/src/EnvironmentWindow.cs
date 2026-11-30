using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed class EnvironmentWindow : DarkWindow
    {
        private readonly EnvironmentService service;
        private readonly ComboBox candidates, baselines;
        private readonly TextBox workspace, details;
        private readonly Label status;
        private CancellationTokenSource cancellation;
        private bool discovering;
        private readonly List<Button> actions = new List<Button>();
        public EnvironmentWindow(EnvironmentService model)
        {
            service = model; Text = "GPW · 游戏环境与版本快照"; Name = "environmentWindow";
            ClientSize = new Size(1040, 760); MinimumSize = new Size(1060, 800);
            Theme.Label(this, "游戏环境与版本快照", "environmentTitle", 24, 16, 980, 44, 22, true);
            Theme.Label(this, "只读关键文件 · 同名文件不证明可信原版 · 不启动 Steam 或游戏", "scope", 26, 66, 980, 28, 10, false);
            Add("自动查找 Steam", "discover", 24, 106, async delegate { await Discover(); });
            Add("手动选择主程序…", "manual", 222, 106, delegate
            {
                using (OpenFileDialog picker = new OpenFileDialog { Filter = "游戏主程序|M1-Win64-Shipping.exe", CheckFileExists = true })
                    if (picker.ShowDialog(this) == DialogResult.OK) { GameEnvironment env = EnvironmentService.Manual(picker.FileName); candidates.Items.Add(env); candidates.SelectedItem = env; status.Text = "候选路径已识别；请选择工作区并管理此环境"; }
            });
            candidates = new ComboBox { Name = "environments", DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(24, 164), Size = new Size(980, 32), Font = Theme.Font(10, false) }; Controls.Add(candidates);
            Theme.Label(this, "GPW 工作区（项目内独立目录）", "workspaceLabel", 24, 207, 950, 28, 10, false);
            workspace = new TextBox { Name = "workspace", Location = new Point(24, 244), Size = new Size(750, 30), Font = Theme.Font(10, false), Text = service.State.Workspace == "" ? service.DefaultWorkspace : service.State.Workspace }; Controls.Add(workspace);
            Add("选择工作区…", "pickWorkspace", 804, 235, delegate { string p = FolderPicker.Pick(this); if (p != null) workspace.Text = p; });
            Add("管理此环境", "selectEnvironment", 24, 290, delegate { if (candidates.SelectedItem == null) throw new InvalidOperationException("请先选择一个候选环境。"); service.Select((GameEnvironment)candidates.SelectedItem, workspace.Text); RefreshBaselines(); Render(); });
            Add("重新检查身份", "inspectIdentity", 222, 290, async delegate { await Inspect(); });
            Add("取消读取", "cancelIdentity", 420, 290, delegate { if (cancellation != null) cancellation.Cancel(); }, false);
            Add("保存当前快照", "saveSnapshot", 618, 290, delegate { service.SaveSnapshot(); RefreshBaselines(); status.Text = "快照已保存；选择基线后比较，基线不会自动替换"; });
            baselines = new ComboBox { Name = "baselines", DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(24, 351), Size = new Size(750, 32), Font = Theme.Font(10, false) }; Controls.Add(baselines);
            Add("设为比较基线", "setBaseline", 804, 342, delegate { if (baselines.SelectedItem == null) throw new InvalidOperationException("尚无已保存的快照。"); service.Baseline((string)baselines.SelectedItem); Render(); });
            status = Theme.Label(this, "", "environmentStatus", 24, 405, 980, 54, 10, false); status.ForeColor = Theme.Warning;
            details = new TextBox { Name = "identityDetails", Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Both, WordWrap = false, Location = new Point(24, 467), Size = new Size(980, 266), BackColor = Theme.Surface, ForeColor = Theme.Text, Font = Theme.Font(10, false), Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right }; Controls.Add(details);
            if (service.State.Selected != null) { candidates.Items.Add(service.State.Selected); candidates.SelectedIndex = 0; RefreshBaselines(); }
            Render(); if (service.Warning != "") status.Text = service.Warning;
            FormClosing += delegate(object sender, FormClosingEventArgs e) { if (cancellation != null) { cancellation.Cancel(); e.Cancel = true; status.Text = "正在取消，请完成后关闭"; } if (discovering) { e.Cancel = true; status.Text = "正在读取 Steam 元数据，请完成后关闭"; } };
            CompleteLayout();
        }
        private void Add(string text, string name, int x, int y, Action action, bool busyDisabled = true)
        {
            Button b = Theme.Button(this, text, name, x, y, 184, false);
            if (busyDisabled) actions.Add(b);
            b.Click += delegate { try { action(); } catch (Exception e) { status.Text = "操作未完成：" + e.Message; } };
        }
        private void RefreshBaselines()
        {
            baselines.Items.Clear(); foreach (string path in service.Snapshots()) baselines.Items.Add(path);
            if (service.State.Baseline != "") baselines.SelectedItem = service.State.Baseline;
        }
        private async Task Discover()
        {
            discovering = true;
            foreach (Button b in actions) b.Enabled = false;
            status.Text = "正在读取 Steam 安装元数据…";
            try
            {
                List<string> issues = new List<string>();
                List<GameEnvironment> found = await Task.Run(() => EnvironmentService.Discover(issues));
                candidates.Items.Clear(); foreach (GameEnvironment env in found) candidates.Items.Add(env);
                status.Text = "发现 " + found.Count + " 个候选；请明确选择后管理。";
                details.Text = String.Join("\r\n", issues.ToArray());
            }
            catch (Exception e) { status.Text = "发现失败：" + e.Message; }
            finally { discovering = false; foreach (Button b in actions) b.Enabled = true; }
        }
        private async Task Inspect()
        {
            cancellation = new CancellationTokenSource(); foreach (Button b in actions) b.Enabled = false;
            status.Text = "正在流式读取关键文件…可取消";
            try
            {
                await Task.Run(() => service.Inspect(cancellation.Token, bytes => { if (!IsDisposed) BeginInvoke((Action)(() => status.Text = "正在读取 " + (bytes / 1048576) + " MiB…可取消")); }));
                Render();
            }
            catch (OperationCanceledException) { status.Text = "读取已取消；未产生有效指纹或快照"; }
            catch (Exception e) { status.Text = "身份读取失败；结果不可保存：" + e.Message; }
            finally { cancellation.Dispose(); cancellation = null; foreach (Button b in actions) b.Enabled = true; }
        }
        private void Render()
        {
            status.Text = service.Compare();
            string text = service.Compatibility + "\r\n范围：仅主程序和发现来源的 Steam appmanifest；非整个游戏完整性验证，也非原子目录快照。\r\n";
            if (service.State.Selected != null) text += "游戏目录：" + service.State.Selected.Root + "\r\n主程序：" + service.State.Selected.Executable + "\r\n来源：" + service.State.Selected.Source + "\r\n";
            if (service.Current != null)
            {
                IdentitySnapshot s = service.Current;
                text += "检查时间 UTC：" + s.CheckedUtc + "\r\n" + (s.Complete ? "身份已读取" : "身份信息不完整：缺少 Steam 元数据或关键文件") + "\r\nApp ID：" + s.Environment.AppId + "   Build ID：" + s.Environment.BuildId + "\r\n";
                foreach (FileIdentity f in s.Files) text += f.Path + "\r\n大小：" + f.Size + "  文件版本：" + f.Version + "\r\nSHA-256：" + f.Sha256 + "\r\n";
            }
            details.Text = text;
        }
    }
}
