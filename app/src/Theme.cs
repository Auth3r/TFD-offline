using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal static class Theme
    {
        public static readonly Color Background = Color.FromArgb(17, 19, 24);
        public static readonly Color Sidebar = Color.FromArgb(14, 16, 20);
        public static readonly Color Surface = Color.FromArgb(25, 28, 35);
        public static readonly Color Line = Color.FromArgb(43, 48, 58);
        public static readonly Color Text = Color.FromArgb(239, 241, 245);
        public static readonly Color Muted = Color.FromArgb(162, 170, 186);
        public static readonly Color Accent = Color.FromArgb(99, 175, 255);
        public static readonly Color AccentSurface = Color.FromArgb(27, 45, 64);
        public static readonly Color Warning = Color.FromArgb(239, 192, 116);
        public static Font Font(float size, bool bold) { return new Font("Microsoft YaHei UI", size, bold ? FontStyle.Bold : FontStyle.Regular); }
        public static Label Label(Control parent, string text, string name, int x, int y, int width, int height, float size, bool bold)
        {
            Label label = new Label { Text = text, Name = name, Location = new Point(x, y), Size = new Size(width, height), ForeColor = Text, Font = Font(size, bold), UseMnemonic = false };
            parent.Controls.Add(label);
            return label;
        }
        public static Button Button(Control parent, string text, string name, int x, int y, int width, bool primary)
        {
            Button button = new RoundedButton { Text = text, Name = name, AccessibleName = text, Location = new Point(x, y), Size = new Size(width, 40), Font = Font(10, true), FlatStyle = FlatStyle.Flat, BackColor = primary ? Accent : Surface, ForeColor = primary ? Background : Text, Cursor = Cursors.Hand, UseVisualStyleBackColor = false };
            button.FlatAppearance.BorderColor = primary ? Accent : Line;
            button.FlatAppearance.MouseOverBackColor = primary ? Color.FromArgb(125, 188, 255) : Color.FromArgb(36, 42, 52);
            button.FlatAppearance.MouseDownBackColor = primary ? Color.FromArgb(83, 157, 237) : Color.FromArgb(43, 50, 62);
            parent.Controls.Add(button);
            return button;
        }
        public static LinkLabel Link(Control parent, string text, string name, int x, int y, int width)
        {
            LinkLabel link = new LinkLabel { Text = text, Name = name, AccessibleName = text, Location = new Point(x, y), Size = new Size(width, 28), Font = Font(10, false), LinkColor = Accent, ActiveLinkColor = Text, VisitedLinkColor = Accent, LinkBehavior = LinkBehavior.HoverUnderline };
            parent.Controls.Add(link); return link;
        }
        internal static GraphicsPath RoundRectangle(Rectangle rectangle, int radius)
        {
            GraphicsPath path = new GraphicsPath();
            int diameter = Math.Min(radius * 2, Math.Min(rectangle.Width, rectangle.Height));
            if (diameter < 2) { path.AddRectangle(rectangle); return path; }
            path.AddArc(rectangle.X, rectangle.Y, diameter, diameter, 180, 90);
            path.AddArc(rectangle.Right - diameter, rectangle.Y, diameter, diameter, 270, 90);
            path.AddArc(rectangle.Right - diameter, rectangle.Bottom - diameter, diameter, diameter, 0, 90);
            path.AddArc(rectangle.X, rectangle.Bottom - diameter, diameter, diameter, 90, 90);
            path.CloseFigure(); return path;
        }
    }
    internal sealed class RoundedPanel : Panel
    {
        public RoundedPanel() { DoubleBuffered = true; BackColor = Theme.Surface; }
        protected override void OnPaintBackground(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent == null ? Theme.Background : Parent.BackColor);
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (GraphicsPath path = Theme.RoundRectangle(new Rectangle(0, 0, Width - 1, Height - 1), 9))
            using (Brush brush = new SolidBrush(BackColor)) e.Graphics.FillPath(brush, path);
        }
    }
    internal sealed class RoundedButton : Button
    {
        private bool hovering, pressing;
        public RoundedButton() { SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true); }
        protected override void OnMouseEnter(EventArgs e) { hovering = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hovering = pressing = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { pressing = true; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { pressing = false; Invalidate(); base.OnMouseUp(e); }
        protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
        protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }
        protected override void OnEnabledChanged(EventArgs e) { Invalidate(); base.OnEnabledChanged(e); }
        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(Parent == null ? Theme.Background : Parent.BackColor);
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Color fill = !Enabled ? Theme.Surface : pressing ? FlatAppearance.MouseDownBackColor : hovering ? FlatAppearance.MouseOverBackColor : BackColor;
            using (GraphicsPath path = Theme.RoundRectangle(new Rectangle(0, 0, Width - 1, Height - 1), 6))
            {
                using (Brush brush = new SolidBrush(fill)) e.Graphics.FillPath(brush, path);
                if (FlatAppearance.BorderSize > 0)
                    using (Pen pen = new Pen(Enabled ? FlatAppearance.BorderColor : Theme.Line)) e.Graphics.DrawPath(pen, path);
            }
            TextFormatFlags flags = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine;
            if (TextAlign == ContentAlignment.MiddleLeft) flags = TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine;
            if (!ShowKeyboardCues) flags |= TextFormatFlags.HidePrefix;
            Rectangle textBounds = new Rectangle(Padding.Left + 7, 0, Width - Padding.Horizontal - 14, Height);
            TextRenderer.DrawText(e.Graphics, Text, Font, textBounds, Enabled ? ForeColor : Theme.Muted, flags);
            if (Focused && ShowFocusCues) ControlPaint.DrawFocusRectangle(e.Graphics, new Rectangle(4, 4, Width - 9, Height - 9), ForeColor, fill);
        }
    }
    internal class DarkWindow : Form
    {
        protected override bool ShowWithoutActivation { get { return CheckMode.Passive || base.ShowWithoutActivation; } }
        protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; if (CheckMode.Passive) p.ExStyle |= 0x08000000; return p; } }
        [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
        public DarkWindow()
        {
            Font = Theme.Font(10, false);
            BackColor = Theme.Background;
            ForeColor = Theme.Text;
            // Construct at 96-DPI coordinates, then scale the complete control tree once.
            AutoScaleMode = AutoScaleMode.None;
            StartPosition = FormStartPosition.CenterScreen;
            DoubleBuffered = true;
        }
        protected void CompleteLayout()
        {
            // These forms are built at runtime rather than by the designer. Use the
            // system-DPI factor after adding every child; point fonts already use DPI.
            using (Graphics graphics = CreateGraphics())
                Scale(new SizeF(graphics.DpiX / 96F, graphics.DpiY / 96F));
        }
        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            try { int enabled = 1; DwmSetWindowAttribute(Handle, 20, ref enabled, 4); }
            catch (DllNotFoundException) { }
            catch (EntryPointNotFoundException) { }
        }
        protected void OpenOfficial(ClientApplication app, Label feedback)
        {
            try { app.OpenOfficialPage(); if (feedback != null) feedback.Text = "已请求默认浏览器打开主页"; }
            catch (Exception ex)
            {
                app.Log.Write("official-page-error", ex);
                if (feedback != null) feedback.Text = "无法打开浏览器，请复制关于页中的地址。";
                else MessageBox.Show(this, "无法打开默认浏览器。主页：\r\n" + ProductInfo.OfficialUrl, ProductInfo.Name);
            }
        }
    }
}
