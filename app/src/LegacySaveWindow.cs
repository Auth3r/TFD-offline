using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed class LegacySaveWindow : DarkWindow
    {
        private readonly LegacySaveService service = new LegacySaveService();
        private readonly Button convert, openFolder;
        private readonly Label status;
        private readonly TextBox details;
        private bool busy;
        private string resultDirectory = "";
        public LegacySaveWindow()
        {
            Text = "旧存档转换"; Name = "legacySaveWindow";
            ClientSize = new Size(780, 440); MinimumSize = new Size(796, 479); MaximizeBox = false;
            Theme.Label(this, "旧存档转换", "legacyTitle", 28, 22, 720, 45, 22, true);
            Theme.Label(this, "选择旧存档后自动转换，并打开存档位置。\r\n原档和现在使用的存档都会保留。", "legacySafety", 30, 82, 720, 60, 11, false);
            Label scope = Theme.Label(this, "支持角色名、角色、货币、外观、栏位和染色。\r\n任务、精通及部分装备进度尚未完整迁移，原档会完整备份。", "legacyScope", 30, 153, 720, 55, 10, false);
            scope.ForeColor = Theme.Muted;
            convert = Theme.Button(this, "选择旧存档并转换", "legacyConvert", 30, 226, 240, true);
            openFolder = Theme.Button(this, "打开存档位置", "legacyOpenFolder", 286, 226, 190, false);
            openFolder.Enabled = false;
            convert.Click += async delegate
            {
                if (busy) return;
                string source;
                using (OpenFileDialog picker = new OpenFileDialog { Title = "选择要转换的旧存档", Filter = "SQLite 存档|*.sqlite3;*.sqlite;*.db|所有文件|*.*", CheckFileExists = true })
                {
                    if (picker.ShowDialog(this) != DialogResult.OK) return;
                    source = picker.FileName;
                }
                busy = true; convert.Enabled = openFolder.Enabled = false;
                status.Text = "正在备份并转换旧存档…";
                details.Text = "来源：" + source;
                try
                {
                    LegacyResult result = await service.Convert(source);
                    if (!result.Success) { status.Text = "转换未完成，原档保持不变。"; details.Text = result.Message + "\r\n日志：" + service.ControlDirectory; return; }
                    resultDirectory = SafePath.Data(result.Profile);
                    status.Text = "转换完成，原档已备份。";
                    details.Text = "存档位置：" + resultDirectory + "\r\n新存档：accounts.sqlite3\r\n原档备份：legacy-source.sqlite3\r\n转换报告：conversion-report.json";
                    OpenResult();
                }
                catch (Exception error) { status.Text = "转换未完成，原档保持不变。"; details.Text = error.Message; }
                finally { busy = false; convert.Enabled = true; openFolder.Enabled = resultDirectory != ""; }
            };
            openFolder.Click += delegate { OpenResult(); };
            status = Theme.Label(this, "请选择成员自己的旧存档。", "legacyStatus", 30, 283, 720, 32, 10, true);
            details = new TextBox { Name = "legacyDetails", Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Location = new Point(30, 325), Size = new Size(720, 88), Font = Theme.Font(9, false), BackColor = Theme.Surface, ForeColor = Theme.Text };
            Controls.Add(details);
            FormClosing += delegate(object sender, FormClosingEventArgs e) { if (busy) { e.Cancel = true; status.Text = "正在完成转换，请稍候…"; } };
            FormClosed += delegate { service.Dispose(); };
            CompleteLayout();
        }
        private void OpenResult()
        {
            try { if (resultDirectory != "") LegacySaveService.OpenResult(resultDirectory); }
            catch (Exception error) { status.Text = "转换已完成，请按下方路径打开存档位置。"; details.AppendText("\r\n" + error.Message); }
        }
    }
}
