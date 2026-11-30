using System;
using System.Diagnostics;
using System.Text;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace Gpw.Client
{
    public sealed class MemberDialogRequest
    {
        public string Title = "", Explanation = "", Filter = "", InitialDirectory = "";
        public string[] Choices = new string[0];
    }
    public sealed class MemberDialogResult
    {
        public bool Cancelled = true;
        public string Selection = "";
    }
    internal static class MemberSetupDialog
    {
        public static void ConfigureEnvironment()
        {
            if (!RuntimePaths.Unified) throw new InvalidOperationException("请使用完整成员目录进行环境配置。");
            string script = Path.Combine(RuntimePaths.ProjectRoot, "Setup-Member.ps1");
            if (!File.Exists(script)) throw new FileNotFoundException("缺少环境配置向导，请重新获取完整成员包。", script);
            string shell = Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
            ProcessStartInfo start = new ProcessStartInfo(shell, "-NoProfile -ExecutionPolicy Bypass -STA -File \"" + script + "\" -Interactive")
            {
                WorkingDirectory = RuntimePaths.ProjectRoot, UseShellExecute = false,
                CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = new UTF8Encoding(false), StandardErrorEncoding = new UTF8Encoding(false)
            };
            start.EnvironmentVariables["GPW_SETUP_DIALOG_HOST"] = Application.ExecutablePath;
            using (Process process = Process.Start(start))
            {
                var output = process.StandardOutput.ReadToEndAsync();
                var error = process.StandardError.ReadToEndAsync();
                process.WaitForExit();
                string details = output.Result + error.Result;
                string logs = SafePath.Data(Path.Combine(RuntimePaths.ProjectRoot, "logs", "setup"));
                Directory.CreateDirectory(logs);
                string report = Path.Combine(logs, "desktop-setup-" + DateTime.UtcNow.ToString("yyyyMMdd-HHmmssfff") + ".txt");
                File.WriteAllText(report, details, new UTF8Encoding(false));
                if (process.ExitCode != 0 || !RuntimePaths.HasLocalConfiguration)
                {
                    string reason = "配置已取消或缺少必要组件。";
                    foreach (string line in details.Split('\n')) if (line.Trim().StartsWith("STOP: ", StringComparison.Ordinal)) reason = line.Trim().Substring(6);
                    throw new InvalidOperationException(reason + "\r\n未启动游戏。可重新运行根目录 Configure-Environment.cmd。详情：" + report);
                }
            }
        }

        public static int Run(string requestPath)
        {
            try
            {
                requestPath = SafePath.Local(Path.GetFullPath(requestPath));
                string folder = Path.Combine(RuntimePaths.ProjectRoot, "logs", "setup");
                if (!SafePath.Within(requestPath, folder)) throw new ArgumentException("环境选择请求必须位于本项目 logs/setup。");
                MemberDialogRequest request = XmlDisk.Read<MemberDialogRequest>(requestPath);
                MemberDialogResult result = new MemberDialogResult();
                using (Form form = new Form { Text = request.Title, ClientSize = new Size(780, 480), StartPosition = FormStartPosition.CenterScreen, AutoScaleMode = AutoScaleMode.Dpi, MinimizeBox = false, MaximizeBox = false })
                {
                    FlowLayoutPanel buttons = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 48, FlowDirection = FlowDirection.RightToLeft, Padding = new Padding(6) };
                    Button cancel = new Button { Text = "取消", AutoSize = true };
                    Button accept = new Button { Text = request.Choices.Length > 0 ? "使用所选" : "选择文件…", AutoSize = true };
                    buttons.Controls.Add(cancel); buttons.Controls.Add(accept);
                    cancel.Click += delegate { form.Close(); };
                    form.AcceptButton = accept; form.CancelButton = cancel;
                    if (request.Choices.Length > 0)
                    {
                        ListBox choices = new ListBox { Dock = DockStyle.Fill, HorizontalScrollbar = true };
                        Label help = new Label { Text = "检测到多个匹配组件，请明确选择一个。本次不会修改系统 PATH。", Dock = DockStyle.Top, Height = 42 };
                        choices.Items.AddRange(request.Choices); choices.SelectedIndex = 0;
                        form.Controls.Add(choices); form.Controls.Add(help);
                        accept.Click += delegate { if (choices.SelectedIndex >= 0) { result.Selection = request.Choices[choices.SelectedIndex]; result.Cancelled = false; form.Close(); } };
                    }
                    else
                    {
                        TextBox explanation = new TextBox { Text = request.Explanation.Replace("\r\n", "\n").Replace("\n", Environment.NewLine), Multiline = true, ReadOnly = true, Dock = DockStyle.Fill, ScrollBars = ScrollBars.Vertical, Font = new Font("Microsoft YaHei UI", 10), BorderStyle = BorderStyle.None };
                        form.Controls.Add(explanation);
                        accept.Click += delegate
                        {
                            using (OpenFileDialog picker = new OpenFileDialog { Title = request.Title, Filter = request.Filter, CheckFileExists = true, RestoreDirectory = true, InitialDirectory = request.InitialDirectory, AutoUpgradeEnabled = false })
                                if (picker.ShowDialog(form) == DialogResult.OK) { result.Selection = picker.FileName; result.Cancelled = false; form.Close(); }
                        };
                    }
                    form.Controls.Add(buttons);
                    form.Shown += delegate { form.Activate(); accept.Focus(); };
                    Application.Run(form);
                }
                XmlDisk.Save(requestPath + ".result.xml", result, true);
                return result.Cancelled ? 2 : 0;
            }
            catch (Exception error)
            {
                MessageBox.Show("环境选择未完成：" + error.Message, "TFD 环境配置", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return 2;
            }
        }
    }
}
