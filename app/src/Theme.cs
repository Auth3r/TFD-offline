using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal static class Theme
    {
        internal enum ColorRole { Fixed, Transparent, Background, Surface, Sidebar, Line, Text, Muted, Accent, AccentEnd, Warning, Hover }
        private sealed class ColorState
        {
            public ColorRole Fore, Back;
            public Color LastFore, LastBack;
            public bool HasFore, HasBack;
            public ColorState() { }
        }
        private sealed class Palette
        {
            public readonly Color Background, Surface, Sidebar, Line, Text, Muted, Accent, AccentEnd, Warning, Hover;
            public Palette(ThemeDefinition d)
            {
                Background = ColorTranslator.FromHtml(d.Background); Surface = ColorTranslator.FromHtml(d.Surface);
                Sidebar = ColorTranslator.FromHtml(d.Sidebar); Line = ColorTranslator.FromHtml(d.Line);
                Text = ColorTranslator.FromHtml(d.Text); Muted = ColorTranslator.FromHtml(d.Muted);
                Accent = ColorTranslator.FromHtml(d.Accent); Warning = ColorTranslator.FromHtml(d.Warning);
                AccentEnd = String.IsNullOrEmpty(d.AccentEnd) ? Accent : ColorTranslator.FromHtml(d.AccentEnd);
                Hover = ColorTranslator.FromHtml(d.Hover);
            }
        }
        private static readonly Palette classic = new Palette(ThemeCatalog.Classic());
        private static Palette palette = classic;
        private static InstalledTheme current = new InstalledTheme { Definition = ThemeCatalog.Classic(), Directory = "" };
        private static readonly List<WeakReference> windows = new List<WeakReference>();
        private static readonly ConditionalWeakTable<Control, ColorState> colorRoles = new ConditionalWeakTable<Control, ColorState>();
        private static Image backgroundImage;
        public static event EventHandler Changed;
        public static InstalledTheme Current { get { return current; } }
        public static Color Background { get { return palette.Background; } }
        public static Color Surface { get { return palette.Surface; } }
        public static Color Sidebar { get { return palette.Sidebar; } }
        public static Color Line { get { return palette.Line; } }
        public static Color Text { get { return palette.Text; } }
        public static Color Muted { get { return palette.Muted; } }
        public static Color Accent { get { return palette.Accent; } }
        public static Color AccentSurface { get { return current.IsClassic ? Color.FromArgb(27, 45, 64) : Blend(Surface, Accent, 0.16F); } }
        public static Color AccentEnd { get { return palette.AccentEnd; } }
        public static Color Warning { get { return palette.Warning; } }
        public static Color Hover { get { return palette.Hover; } }
        public static int CornerRadius { get { return current.IsClassic ? 0 : current.Definition.CornerRadius; } }
        internal static Color PrimaryText { get { return String.IsNullOrEmpty(current.Definition.AccentEnd) ? Background : Text; } }
        public static Font Font(float size, bool bold) { return new Font("Microsoft YaHei UI", size, bold ? FontStyle.Bold : FontStyle.Regular); }

        internal static void Register(DarkWindow window) { windows.Add(new WeakReference(window)); }
        internal static void Track(Control control, ColorRole foreground, ColorRole background)
        {
            ColorState state = colorRoles.GetOrCreateValue(control);
            state.Fore = foreground; state.Back = background;
            state.LastFore = control.ForeColor; state.LastBack = control.BackColor;
            state.HasFore = state.HasBack = true;
        }
        internal static void Unregister(DarkWindow window)
        {
            windows.RemoveAll(delegate(WeakReference reference) { return !reference.IsAlive || reference.Target == window; });
        }
        public static void Apply(InstalledTheme selected)
        {
            if (selected == null || selected.Definition == null) throw new ArgumentNullException("selected");
            Palette next = new Palette(selected.Definition);
            Image nextBackground = LoadAsset(selected, selected.Definition.BackgroundImage);
            Palette previous = palette;
            Image previousBackground = backgroundImage;
            current = selected; palette = next; backgroundImage = nextBackground;
            try
            {
                foreach (WeakReference reference in windows.ToArray())
                {
                    DarkWindow window = reference.Target as DarkWindow;
                    if (window == null || window.IsDisposed) continue;
                    RemapTree(window, previous, next);
                    window.Invalidate(true);
                }
                windows.RemoveAll(delegate(WeakReference reference) { return !reference.IsAlive; });
                EventHandler changed = Changed;
                if (changed != null) changed(null, EventArgs.Empty);
            }
            finally { if (previousBackground != null) previousBackground.Dispose(); }
        }
        public static void ApplyTo(Control root)
        {
            if (root == null) throw new ArgumentNullException("root");
            RemapTree(root, palette, palette);
            root.Invalidate(true);
        }
        private static Color RoleColor(ColorRole role, Palette source, Color fallback)
        {
            switch (role)
            {
                case ColorRole.Transparent: return Color.Transparent;
                case ColorRole.Background: return source.Background;
                case ColorRole.Surface: return source.Surface;
                case ColorRole.Sidebar: return source.Sidebar;
                case ColorRole.Line: return source.Line;
                case ColorRole.Text: return source.Text;
                case ColorRole.Muted: return source.Muted;
                case ColorRole.Accent: return source.Accent;
                case ColorRole.AccentEnd: return source.AccentEnd;
                case ColorRole.Warning: return source.Warning;
                case ColorRole.Hover: return source.Hover;
                default: return fallback;
            }
        }
        private static ColorRole InferRole(Color value, Palette source, bool foreground)
        {
            if (value.A == 0) return ColorRole.Transparent;
            ColorRole[] order = foreground
                ? new ColorRole[] { ColorRole.Text, ColorRole.Muted, ColorRole.Warning, ColorRole.Accent, ColorRole.AccentEnd, ColorRole.Background, ColorRole.Surface, ColorRole.Sidebar, ColorRole.Line, ColorRole.Hover }
                : new ColorRole[] { ColorRole.Background, ColorRole.Surface, ColorRole.Sidebar, ColorRole.Line, ColorRole.Hover, ColorRole.Accent, ColorRole.AccentEnd, ColorRole.Warning, ColorRole.Text, ColorRole.Muted };
            foreach (ColorRole role in order)
                if (value.ToArgb() == RoleColor(role, source, Color.Empty).ToArgb()) return role;
            return ColorRole.Fixed;
        }
        private static Color Remap(Color value, Palette previous, Palette next, bool foreground, ref ColorRole role, ref Color last, ref bool tracked)
        {
            // Keep the original meaning when a theme uses the same colour for multiple roles.
            // Re-infer only after application code has assigned a different colour itself.
            if (!tracked || value.ToArgb() != last.ToArgb())
            {
                role = InferRole(value, previous, foreground);
                if (role == ColorRole.Fixed) role = InferRole(value, classic, foreground);
                if (role == ColorRole.Fixed && value.ToArgb() == SystemColors.Window.ToArgb()) role = ColorRole.Surface;
                if (role == ColorRole.Fixed && (value.ToArgb() == SystemColors.WindowText.ToArgb() || value.ToArgb() == SystemColors.ControlText.ToArgb())) role = ColorRole.Text;
            }
            last = RoleColor(role, next, value);
            tracked = true;
            return last;
        }
        private static void RemapTree(Control control, Palette previous, Palette next)
        {
            // Children may inherit their parent's old colour. Read them before changing the parent.
            foreach (Control child in control.Controls) RemapTree(child, previous, next);
            ColorState state = colorRoles.GetOrCreateValue(control);
            control.ForeColor = Remap(control.ForeColor, previous, next, true, ref state.Fore, ref state.LastFore, ref state.HasFore);
            control.BackColor = Remap(control.BackColor, previous, next, false, ref state.Back, ref state.LastBack, ref state.HasBack);
            LinkLabel link = control as LinkLabel;
            if (link != null) { link.LinkColor = next.Accent; link.ActiveLinkColor = next.Text; link.VisitedLinkColor = next.Accent; }
            ThemedButton themed = control as ThemedButton;
            if (themed != null) themed.RefreshTheme();
            else
            {
                Button button = control as Button;
                if (button != null)
                {
                    button.UseVisualStyleBackColor = false;
                    ColorRole borderRole = InferRole(button.FlatAppearance.BorderColor, previous, false);
                    button.FlatAppearance.BorderColor = RoleColor(borderRole, next, button.FlatAppearance.BorderColor);
                    button.FlatAppearance.MouseOverBackColor = next.Hover;
                }
            }
            CheckBox check = control as CheckBox;
            if (check != null) check.UseVisualStyleBackColor = false;
            control.Invalidate();
        }
        public static Image LoadAsset(string relativePath) { return LoadAsset(current, relativePath); }
        public static Image LoadAsset(InstalledTheme installed, string relativePath)
        {
            if (installed == null || installed.IsClassic || String.IsNullOrEmpty(relativePath)) return null;
            if (String.IsNullOrEmpty(installed.Directory) || Path.IsPathRooted(relativePath)) throw new InvalidDataException("主题图片路径无效。");
            string directory = Path.GetFullPath(installed.Directory).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar;
            string path = Path.GetFullPath(Path.Combine(directory, relativePath.Replace('/', Path.DirectorySeparatorChar)));
            if (!path.StartsWith(directory, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("主题图片必须位于主题目录中。");
            byte[] bytes;
            using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (stream.Length > 4194304) throw new InvalidDataException("主题图片过大。");
                bytes = new byte[(int)stream.Length];
                int offset = 0;
                while (offset < bytes.Length)
                {
                    int read = stream.Read(bytes, offset, bytes.Length - offset);
                    if (read == 0) throw new InvalidDataException("主题图片读取不完整。");
                    offset += read;
                }
                if (stream.ReadByte() != -1) throw new InvalidDataException("主题图片读取时发生变化。");
            }
            ThemeCatalog.ValidateImage(bytes);
            using (MemoryStream stream = new MemoryStream(bytes, false))
            using (Image source = Image.FromStream(stream, true, true)) return new Bitmap(source);
        }
        internal static void PaintBackground(Graphics graphics, Rectangle rectangle)
        {
            using (Brush brush = new SolidBrush(Background)) graphics.FillRectangle(brush, rectangle);
            if (backgroundImage != null && rectangle.Width > 0 && rectangle.Height > 0) graphics.DrawImage(backgroundImage, rectangle);
        }
        internal static GraphicsPath RoundRectangle(Rectangle rectangle, float radius)
        {
            GraphicsPath path = new GraphicsPath();
            float diameter = Math.Min(radius * 2, Math.Min(rectangle.Width, rectangle.Height));
            if (diameter < 2) path.AddRectangle(rectangle);
            else
            {
                path.AddArc(rectangle.Left, rectangle.Top, diameter, diameter, 180, 90);
                path.AddArc(rectangle.Right - diameter, rectangle.Top, diameter, diameter, 270, 90);
                path.AddArc(rectangle.Right - diameter, rectangle.Bottom - diameter, diameter, diameter, 0, 90);
                path.AddArc(rectangle.Left, rectangle.Bottom - diameter, diameter, diameter, 90, 90);
                path.CloseFigure();
            }
            return path;
        }
        internal static Color Blend(Color first, Color second, float amount)
        {
            return Color.FromArgb((int)(first.R * (1 - amount) + second.R * amount), (int)(first.G * (1 - amount) + second.G * amount), (int)(first.B * (1 - amount) + second.B * amount));
        }
        public static Label Label(Control parent, string text, string name, int x, int y, int width, int height, float size, bool bold)
        {
            Label label = new Label { Text = text, Name = name, Location = new Point(x, y), Size = new Size(width, height), ForeColor = Text, Font = Font(size, bold), BackColor = Color.Transparent };
            parent.Controls.Add(label); Track(label, ColorRole.Text, ColorRole.Transparent); return label;
        }
        public static Button Button(Control parent, string text, string name, int x, int y, int width, bool primary)
        {
            ThemedButton button = new ThemedButton(primary) { Text = text, Name = name, AccessibleName = text, Location = new Point(x, y), Size = new Size(width, 42), Font = Font(10, true), Cursor = Cursors.Hand };
            parent.Controls.Add(button); return button;
        }
        public static LinkLabel Link(Control parent, string text, string name, int x, int y, int width)
        {
            LinkLabel link = new LinkLabel { Text = text, Name = name, AccessibleName = text, Location = new Point(x, y), Size = new Size(width, 28), Font = Font(10, false), ForeColor = Text, LinkColor = Accent, ActiveLinkColor = Text, VisitedLinkColor = Accent, BackColor = Color.Transparent };
            parent.Controls.Add(link); Track(link, ColorRole.Text, ColorRole.Transparent); return link;
        }
        public static Panel Panel(Control parent, string name, int x, int y, int width, int height, bool card)
        {
            ThemedPanel panel = new ThemedPanel(card) { Name = name, Location = new Point(x, y), Size = new Size(width, height) };
            parent.Controls.Add(panel); return panel;
        }
    }

    internal sealed class ThemedButton : Button
    {
        private readonly bool primary;
        private bool hovering, pressed;
        public ThemedButton(bool primary)
        {
            this.primary = primary; DoubleBuffered = true; FlatStyle = FlatStyle.Flat; UseVisualStyleBackColor = false;
            BackColor = primary ? Theme.Accent : Theme.Surface;
            ForeColor = primary ? Theme.PrimaryText : Theme.Text;
            Theme.Track(this, primary && String.IsNullOrEmpty(Theme.Current.Definition.AccentEnd) ? Theme.ColorRole.Background : Theme.ColorRole.Text, primary ? Theme.ColorRole.Accent : Theme.ColorRole.Surface);
            RefreshTheme();
        }
        internal void RefreshTheme()
        {
            if (primary)
            {
                BackColor = Theme.Accent; ForeColor = Theme.PrimaryText;
                Theme.Track(this, String.IsNullOrEmpty(Theme.Current.Definition.AccentEnd) ? Theme.ColorRole.Background : Theme.ColorRole.Text, Theme.ColorRole.Accent);
            }
            FlatAppearance.BorderColor = primary ? Theme.Accent : Theme.Line;
            FlatAppearance.MouseOverBackColor = primary ? (Theme.Current.IsClassic ? Color.FromArgb(224, 239, 180) : Theme.Blend(Theme.Accent, Theme.Text, .2F)) : Theme.Hover;
            FlatAppearance.MouseDownBackColor = Theme.Hover;
            Invalidate();
        }
        protected override void OnMouseEnter(EventArgs e) { hovering = true; base.OnMouseEnter(e); Invalidate(); }
        protected override void OnMouseLeave(EventArgs e) { hovering = false; pressed = false; base.OnMouseLeave(e); Invalidate(); }
        protected override void OnMouseDown(MouseEventArgs e) { if (e.Button == MouseButtons.Left) pressed = true; base.OnMouseDown(e); Invalidate(); }
        protected override void OnMouseUp(MouseEventArgs e) { pressed = false; base.OnMouseUp(e); Invalidate(); }
        protected override void OnKeyDown(KeyEventArgs e) { if (e.KeyCode == Keys.Space) pressed = true; base.OnKeyDown(e); Invalidate(); }
        protected override void OnKeyUp(KeyEventArgs e) { pressed = false; base.OnKeyUp(e); Invalidate(); }
        protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
        protected override void OnLostFocus(EventArgs e) { pressed = false; base.OnLostFocus(e); Invalidate(); }
        protected override void OnEnabledChanged(EventArgs e) { base.OnEnabledChanged(e); Invalidate(); }
        protected override void OnPaint(PaintEventArgs e)
        {
            if (Theme.Current.IsClassic) { base.OnPaint(e); return; }
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle rectangle = new Rectangle(0, 0, Math.Max(1, Width - 1), Math.Max(1, Height - 1));
            using (GraphicsPath path = Theme.RoundRectangle(rectangle, Theme.CornerRadius * e.Graphics.DpiX / 96F))
            {
                Color start = primary ? Theme.Accent : BackColor;
                Color end = primary ? Theme.AccentEnd : BackColor;
                if (!Enabled) { start = end = Theme.Blend(BackColor, Theme.Background, .55F); }
                else if (pressed) { start = Theme.Blend(start, Theme.Background, .22F); end = Theme.Blend(end, Theme.Background, .22F); }
                else if (hovering) { start = primary ? Theme.Blend(start, Theme.Text, .12F) : Theme.Hover; end = primary ? Theme.Blend(end, Theme.Text, .12F) : Theme.Hover; }
                using (Brush fill = new LinearGradientBrush(rectangle, start, end, 0F)) e.Graphics.FillPath(fill, path);
                using (Pen border = new Pen(Enabled && Focused ? Theme.Accent : primary ? Theme.Blend(Theme.Accent, Theme.Text, .25F) : Theme.Line)) e.Graphics.DrawPath(border, path);
            }
            TextFormatFlags flags = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis;
            if (!ShowKeyboardCues) flags |= TextFormatFlags.HidePrefix;
            Rectangle textBounds = Rectangle.Inflate(ClientRectangle, -6, -3);
            if (pressed) textBounds.Offset(0, 1);
            TextRenderer.DrawText(e.Graphics, Text, Font, textBounds, Enabled ? ForeColor : Theme.Muted, flags);
            if (Focused && ShowFocusCues) ControlPaint.DrawFocusRectangle(e.Graphics, Rectangle.Inflate(ClientRectangle, -5, -5), ForeColor, BackColor);
        }
        protected override void OnPaintBackground(PaintEventArgs e)
        {
            if (Theme.Current.IsClassic || Parent == null) { base.OnPaintBackground(e); return; }
            GraphicsState state = e.Graphics.Save();
            e.Graphics.TranslateTransform(-Left, -Top);
            InvokePaintBackground(Parent, new PaintEventArgs(e.Graphics, Parent.ClientRectangle));
            e.Graphics.Restore(state);
        }
    }

    internal sealed class ThemedPanel : Panel
    {
        public bool Card { get; private set; }
        public ThemedPanel() : this(true) { }
        public ThemedPanel(bool card)
        {
            Card = card;
            SetStyle(ControlStyles.SupportsTransparentBackColor | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.UserPaint, true);
            BackColor = card ? Theme.Surface : Color.Transparent;
            ForeColor = Theme.Text;
            Theme.Track(this, Theme.ColorRole.Text, card ? Theme.ColorRole.Surface : Theme.ColorRole.Transparent);
        }
        protected override void OnPaintBackground(PaintEventArgs e)
        {
            if (!Card)
            {
                if (BackColor.A == 0 && Parent is Form) Theme.PaintBackground(e.Graphics, ClientRectangle);
                else base.OnPaintBackground(e);
                return;
            }
            if (Theme.CornerRadius == 0) { base.OnPaintBackground(e); return; }
            if (Parent != null)
            {
                GraphicsState state = e.Graphics.Save();
                e.Graphics.TranslateTransform(-Left, -Top);
                InvokePaintBackground(Parent, new PaintEventArgs(e.Graphics, Parent.ClientRectangle));
                e.Graphics.Restore(state);
            }
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle rectangle = new Rectangle(0, 0, Math.Max(1, Width - 1), Math.Max(1, Height - 1));
            using (GraphicsPath path = Theme.RoundRectangle(rectangle, Theme.CornerRadius * e.Graphics.DpiX / 96F))
            {
                using (Brush brush = new SolidBrush(BackColor)) e.Graphics.FillPath(brush, path);
                using (Pen pen = new Pen(Theme.Line)) e.Graphics.DrawPath(pen, path);
            }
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
    internal class DarkWindow : Form
    {
        private bool layoutCompleted;
        protected override bool ShowWithoutActivation { get { return CheckMode.Passive || base.ShowWithoutActivation; } }
        protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; if (CheckMode.Passive) p.ExStyle |= 0x08000000; return p; } }
        [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);
        public DarkWindow()
        {
            Font = Theme.Font(10, false); BackColor = Theme.Background; ForeColor = Theme.Text;
            Theme.Track(this, Theme.ColorRole.Text, Theme.ColorRole.Background);
            AutoScaleMode = AutoScaleMode.None; StartPosition = FormStartPosition.CenterScreen; DoubleBuffered = true;
            Theme.Register(this);
        }
        protected void CompleteLayout()
        {
            if (layoutCompleted) return;
            layoutCompleted = true;
            using (Graphics graphics = CreateGraphics()) Scale(new SizeF(graphics.DpiX / 96F, graphics.DpiY / 96F));
            Theme.ApplyTo(this);
        }
        protected override void OnPaintBackground(PaintEventArgs e) { Theme.PaintBackground(e.Graphics, ClientRectangle); }
        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            try { int enabled = 1; DwmSetWindowAttribute(Handle, 20, ref enabled, 4); }
            catch (DllNotFoundException) { }
            catch (EntryPointNotFoundException) { }
        }
        protected override void Dispose(bool disposing)
        {
            if (disposing) Theme.Unregister(this);
            base.Dispose(disposing);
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
