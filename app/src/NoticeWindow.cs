using System;
using System.Drawing;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed class NoticeWindow : DarkWindow
    {
        public NoticeWindow(ClientApplication app)
        {
            Text = ProductInfo.Name + " · 免费分享";
            Name = "noticeWindow";
            ClientSize = new Size(760, 620);
            MinimumSize = new Size(700, 640);
            MaximizeBox = false;
            Theme.Label(this, ProductInfo.NoticeTitle, "noticeTitle", 32, 25, 690, 44, 22, true);
            Label body = Theme.Label(this, ProductInfo.Notice, "noticeText", 36, 88, 684, 355, 10, false);
            body.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
            LinkLabel official = Theme.Link(this, "打开 Bilibili 主页", "noticeOfficialLink", 36, 453, 660);
            official.LinkClicked += delegate { OpenOfficial(app, null); };
            Label error = Theme.Label(this, app.StartupWarning ?? "确认后会在本地保存，下次启动无需重复确认。", "noticeFeedback", 36, 491, 684, 52, 10, false);
            error.ForeColor = Theme.Muted;
            Button cancel = Theme.Button(this, "退出", "noticeExit", 36, 558, 110, false);
            Button accept = Theme.Button(this, "我已了解，进入启动器", "noticeAccept", 470, 558, 250, true);
            accept.Anchor = AnchorStyles.Bottom | AnchorStyles.Right;
            cancel.Anchor = AnchorStyles.Bottom | AnchorStyles.Left;
            cancel.Click += delegate { DialogResult = DialogResult.Cancel; Close(); };
            accept.Click += delegate
            {
                try { app.AcceptNotice(); DialogResult = DialogResult.OK; Close(); }
                catch (Exception ex) { app.Log.Write("notice-save-error", ex); error.ForeColor = Theme.Warning; error.Text = "无法保存确认。请检查 data 目录写入权限后重试。"; }
            };
            CancelButton = cancel;
            // Require an explicit click; do not confirm the declaration with an accidental Enter key.
            CompleteLayout();
        }
    }
}
