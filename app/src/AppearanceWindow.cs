using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed class AppearanceWindow : DarkWindow
    {
        private readonly ClientApplication app;
        private readonly ListBox themes;
        private readonly PictureBox preview;
        private readonly TextBox details;
        private readonly Label status;
        private readonly Button apply, delete;

        public AppearanceWindow(ClientApplication application)
        {
            app = application;
            Text = "外观与主题 · TFD Offline";
            Name = "appearanceWindow";
            ClientSize = new Size(900, 650);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            Theme.Label(this, "外观与主题", "appearanceTitle", 28, 20, 830, 44, 22, true);
            Theme.Label(this, "导入主题包，预览后应用。", "appearanceHelp", 30, 76, 830, 28, 10, false).ForeColor = Theme.Muted;
            themes = new ListBox { Name = "themeList", AccessibleName = "已安装主题", Location = new Point(30, 120), Size = new Size(230, 377), IntegralHeight = false,
                Font = Theme.Font(12, false), BackColor = Theme.Surface, ForeColor = Theme.Text, BorderStyle = BorderStyle.FixedSingle, DrawMode = DrawMode.OwnerDrawFixed, ItemHeight = 52 };
            themes.DrawItem += DrawThemeItem;
            themes.SelectedIndexChanged += delegate { ShowSelection(); };
            Controls.Add(themes);
            preview = new PictureBox { Name = "themePreview", AccessibleName = "所选主题预览", Location = new Point(282, 120), Size = new Size(586, 286), SizeMode = PictureBoxSizeMode.Zoom, BackColor = Theme.Surface };
            Controls.Add(preview);
            details = new TextBox { Name = "themeDetails", AccessibleName = "主题作者与说明", Location = new Point(284, 421), Size = new Size(580, 90),
                Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, BorderStyle = BorderStyle.None, Font = Theme.Font(10, false), BackColor = Theme.Surface, ForeColor = Theme.Text };
            Controls.Add(details);
            Button import = Theme.Button(this, "导入主题包…", "importTheme", 30, 518, 230, false);
            import.Click += delegate
            {
                using (OpenFileDialog picker = new OpenFileDialog { Title = "导入 TFD Offline 主题", Filter = "TFD Offline 主题包 (*.tfdtheme)|*.tfdtheme", CheckFileExists = true, Multiselect = false, RestoreDirectory = true })
                    if (picker.ShowDialog(this) == DialogResult.OK) ImportPackage(picker.FileName);
            };
            apply = Theme.Button(this, "应用主题", "applyTheme", 282, 518, 166, true);
            apply.Click += delegate { ApplySelection(); };
            delete = Theme.Button(this, "删除主题", "deleteTheme", 462, 518, 166, false);
            delete.Click += delegate { DeleteSelection(); };
            Button restore = Theme.Button(this, "恢复默认", "restoreTheme", 642, 518, 226, false);
            restore.Click += delegate { try { app.SaveTheme("classic"); Reload("classic"); Feedback("已恢复经典外观。", false); } catch (Exception ex) { Feedback("恢复未完成：" + ex.Message, true); } };
            status = Theme.Label(this, "", "appearanceStatus", 30, 578, 838, 56, 10, false);
            Theme.Changed += AppearanceChanged;
            FormClosed += delegate { Theme.Changed -= AppearanceChanged; };
            Reload(app.Settings.ThemeId);
            CompleteLayout();
        }

        internal void ImportPackage(string path)
        {
            try
            {
                InstalledTheme installed = app.Themes.Import(path);
                Reload(installed.Id);
                Feedback("已导入“" + installed.DisplayName + "”，点击“应用主题”启用。", false);
            }
            catch (Exception ex) { Feedback("导入未完成：" + ex.Message, true); }
        }

        private void Reload(string selectedId)
        {
            themes.BeginUpdate();
            themes.Items.Clear();
            int index = 0;
            foreach (InstalledTheme item in app.Themes.List())
            {
                if (item.Id == selectedId) index = themes.Items.Count;
                themes.Items.Add(item);
            }
            if (themes.Items.Count != 0) themes.SelectedIndex = index;
            themes.EndUpdate();
            ShowSelection();
        }

        private void ShowSelection()
        {
            InstalledTheme selected = themes.SelectedItem as InstalledTheme;
            apply.Enabled = selected != null && !selected.IsUnavailable && selected.Id != Theme.Current.Id;
            delete.Enabled = selected != null && !selected.IsClassic;
            if (selected == null) return;
            details.Text = selected.DisplayName + "   ·   " + selected.Definition.Version + "\r\n作者：" + selected.Definition.Author + "\r\n" + selected.Definition.Description;
            Image next = null;
            try
            {
                if (!selected.IsClassic && !String.IsNullOrEmpty(selected.Definition.PreviewImage))
                    next = Theme.LoadAsset(selected, selected.Definition.PreviewImage);
                else next = DrawPreview(selected.Definition);
            }
            catch (Exception) { next = DrawPreview(selected.Definition); }
            Image previous = preview.Image;
            preview.Image = next;
            if (previous != null) previous.Dispose();
        }

        private void ApplySelection()
        {
            InstalledTheme selected = themes.SelectedItem as InstalledTheme;
            if (selected == null) return;
            try { app.SaveTheme(selected.Id); ShowSelection(); Feedback("已应用“" + selected.DisplayName + "”，下次打开将继续使用。", false); }
            catch (Exception ex) { Feedback("应用未完成：" + ex.Message, true); }
        }

        private void DeleteSelection()
        {
            InstalledTheme selected = themes.SelectedItem as InstalledTheme;
            if (selected == null || selected.IsClassic) return;
            try
            {
                bool active = selected.Id == Theme.Current.Id || selected.Id == app.Settings.ThemeId;
                if (active) app.SaveTheme("classic");
                app.Themes.Delete(selected.Id);
                Reload(app.Settings.ThemeId);
                Feedback(active ? "已删除主题，并恢复经典外观。原主题包仍可重新导入。" : "已删除主题。原主题包仍可重新导入。", false);
            }
            catch (Exception ex) { Reload(app.Settings.ThemeId); Feedback("删除未完成：" + ex.Message, true); }
        }

        private void Feedback(string message, bool warning)
        {
            status.Text = message;
            status.ForeColor = warning ? Theme.Warning : Theme.Text;
        }

        private void AppearanceChanged(object sender, EventArgs e)
        {
            themes.Invalidate();
            ShowSelection();
        }

        private void DrawThemeItem(object sender, DrawItemEventArgs e)
        {
            if (e.Index < 0) return;
            InstalledTheme item = (InstalledTheme)themes.Items[e.Index];
            bool selected = (e.State & DrawItemState.Selected) != 0;
            using (Brush fill = new SolidBrush(selected ? Theme.Line : Theme.Surface)) e.Graphics.FillRectangle(fill, e.Bounds);
            Rectangle text = new Rectangle(e.Bounds.X + 12, e.Bounds.Y, e.Bounds.Width - 24, e.Bounds.Height);
            TextRenderer.DrawText(e.Graphics, item.DisplayName + (item.Id == Theme.Current.Id ? "  · 使用中" : ""), themes.Font, text, Theme.Text, TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
            e.DrawFocusRectangle();
        }

        private static Bitmap DrawPreview(ThemeDefinition definition)
        {
            Bitmap result = new Bitmap(720, 350);
            using (Graphics graphics = Graphics.FromImage(result))
            using (Brush background = new SolidBrush(ColorTranslator.FromHtml(definition.Background)))
            using (Brush sidebar = new SolidBrush(ColorTranslator.FromHtml(definition.Sidebar)))
            using (Brush surface = new SolidBrush(ColorTranslator.FromHtml(definition.Surface)))
            using (Brush text = new SolidBrush(ColorTranslator.FromHtml(definition.Text)))
            using (Font title = Theme.Font(22, true))
            using (Font body = Theme.Font(12, false))
            {
                graphics.FillRectangle(background, 0, 0, 720, 350);
                graphics.FillRectangle(sidebar, 0, 0, 138, 350);
                graphics.DrawString("TFD", title, text, 22, 24);
                graphics.DrawString("概览\r\n\r\n存档与环境\r\n\r\n外观与主题", body, text, 20, 110);
                graphics.DrawString("TFD Offline", title, text, 165, 25);
                graphics.FillRectangle(surface, 166, 92, 525, 83);
                graphics.DrawString("本机游戏环境", body, text, 184, 119);
                graphics.FillRectangle(surface, 166, 192, 525, 133);
                Rectangle button = new Rectangle(186, 220, 190, 58);
                using (Brush accent = new LinearGradientBrush(button, ColorTranslator.FromHtml(definition.Accent), ColorTranslator.FromHtml(String.IsNullOrEmpty(definition.AccentEnd) ? definition.Accent : definition.AccentEnd), 0F)) graphics.FillRectangle(accent, button);
                using (Brush foreground = new SolidBrush(ColorTranslator.FromHtml(definition.Background))) graphics.DrawString("开始游戏", body, foreground, 218, 237);
            }
            return result;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                Theme.Changed -= AppearanceChanged;
                if (preview != null && preview.Image != null) { Image image = preview.Image; preview.Image = null; image.Dispose(); }
            }
            base.Dispose(disposing);
        }
    }
}
