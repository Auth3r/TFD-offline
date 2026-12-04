using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;

namespace Gpw.Client
{
    internal sealed class LocalLog
    {
        private readonly string file;
        public LocalLog(string directory) { file = Path.Combine(directory, "client.log"); }
        public void Write(string operation, Exception error)
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                if (File.Exists(file) && new FileInfo(file).Length > 262144)
                {
                    if (File.Exists(file + ".1")) File.Delete(file + ".1");
                    File.Move(file, file + ".1");
                }
                // Do not record selected paths, settings contents, or exception messages.
                File.AppendAllText(file, DateTime.UtcNow.ToString("o") + " " + operation + (error == null ? " OK" : " " + error.GetType().Name + " HRESULT=" + error.HResult) + Environment.NewLine);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    internal sealed class DirectoryStatus
    {
        public bool Valid;
        public string FullPath = "";
        public string Summary;
    }

    internal sealed class GameDirectoryService
    {
        // This is a file-name presence rule, not a game identity or compatibility check.
        public const string RequiredFile = "TFD-Offline.exe";
        public DirectoryStatus Check(string path)
        {
            DirectoryStatus result = new DirectoryStatus();
            if (String.IsNullOrWhiteSpace(path)) { result.Summary = "未选择游戏目录"; return result; }
            try
            {
                if (!System.Text.RegularExpressions.Regex.IsMatch(path.Trim(), @"^[A-Za-z]:[\\/]")) { result.Summary = "请输入完整的本地目录路径"; return result; }
                result.FullPath = SafePath.Local(path.Trim());
                if (!Directory.Exists(result.FullPath)) { result.Summary = "目录不存在或无法访问"; return result; }
                if (!File.Exists(Path.Combine(result.FullPath, RequiredFile))) { result.Summary = "目录存在，缺少必要文件 " + RequiredFile; return result; }
                result.Valid = true;
                result.Summary = "路径检查通过 · 必要文件存在";
            }
            catch (Exception ex)
            {
                if (!(ex is ArgumentException || ex is NotSupportedException || ex is IOException || ex is UnauthorizedAccessException || ex is System.Security.SecurityException)) throw;
                result.Summary = "路径无效或无法访问";
            }
            return result;
        }
    }

    internal interface ILaunchManager
    {
        bool IsAvailable { get; }
        string UnavailableReason { get; }
        void Launch(string directory);
    }
    internal interface IFeatureModule
    {
        string Name { get; }
        bool IsAvailable { get; }
    }

    internal sealed class ClientApplication
    {
        private readonly SettingsStore store;
        private const int MaximumBackgroundBytes = 8 * 1024 * 1024;
        private const long MaximumBackgroundPixels = 24000000;
        public readonly string DataDirectory;
        public readonly LocalLog Log;
        public readonly GameDirectoryService Directories = new GameDirectoryService();
        public readonly ILaunchManager LaunchManager;
        public readonly DirectLocalRuntime LocalRuntime;
        public readonly EnvironmentService Environments;
        public readonly ThemeCatalog Themes;
        public ClientSettings Settings { get; private set; }
        public string StartupWarning { get { return store.Warning; } }
        public ClientApplication(string dataDirectory) : this(dataDirectory, RuntimePaths.LaunchConfiguration) { }
        internal ClientApplication(string dataDirectory, string launchConfiguration)
        {
            DataDirectory = SafePath.Data(dataDirectory);
            dataDirectory = DataDirectory;
            LocalRuntime = new DirectLocalRuntime(dataDirectory, launchConfiguration);
            LaunchManager = LocalRuntime;
            Environments = new EnvironmentService(dataDirectory);
            store = new SettingsStore(dataDirectory);
            Log = new LocalLog(dataDirectory);
            Settings = store.Load();
            Themes = new ThemeCatalog(dataDirectory);
            if (!String.IsNullOrEmpty(Settings.M1Program))
                try { LocalRuntime.SelectClient(Settings.M1Program); }
                catch (Exception ex) { Log.Write("saved-m1-validation-error", ex); }
            Log.Write("startup", null);
        }
        public bool NeedsNotice { get { return Settings.AcceptedNoticeRevision != ProductInfo.NoticeRevision; } }
        private ClientSettings CopySettings()
        {
            return new ClientSettings { SchemaVersion = Settings.SchemaVersion, AcceptedNoticeRevision = Settings.AcceptedNoticeRevision, AcceptedAtUtc = Settings.AcceptedAtUtc, GameDirectory = Settings.GameDirectory, M1Program = Settings.M1Program, AccountDirectory = Settings.AccountDirectory, ThemeId = Settings.ThemeId, InterfaceStyle = Settings.InterfaceStyle, ModernTheme = Settings.ModernTheme, ModernZoom = Settings.ModernZoom, ModernBackgroundId = Settings.ModernBackgroundId };
        }
        internal void ImportModernBackground(string path)
        {
            if (String.IsNullOrWhiteSpace(path)) throw new ArgumentException("请选择背景图片。", "path");
            string extension = Path.GetExtension(path).ToLowerInvariant();
            if (extension != ".png" && extension != ".jpg" && extension != ".jpeg")
                throw new InvalidDataException("背景只支持 PNG 和 JPEG 图片。");
            byte[] png = DecodeModernBackground(ReadModernBackgroundFile(path));
            string id = Guid.NewGuid().ToString("N");
            string destination = ModernBackgroundPath(id);
            Directory.CreateDirectory(Path.GetDirectoryName(destination));
            bool created = false, saved = false;
            try
            {
                using (FileStream output = new FileStream(destination, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    created = true;
                    output.Write(png, 0, png.Length); output.Flush(true);
                }
                ClientSettings next = CopySettings(); next.ModernBackgroundId = id;
                store.Save(next); Settings = next; saved = true;
                Log.Write("modern-background-imported", null);
            }
            finally
            {
                if (created && !saved)
                {
                    try { File.Delete(destination); }
                    catch (IOException error) { Log.Write("modern-background-rollback-error", error); }
                    catch (UnauthorizedAccessException error) { Log.Write("modern-background-rollback-error", error); }
                }
            }
        }
        internal void ClearModernBackground()
        {
            ClientSettings next = CopySettings(); next.ModernBackgroundId = "";
            store.Save(next); Settings = next;
            Log.Write("modern-background-cleared", null);
        }
        internal byte[] ReadModernBackground()
        {
            if (!ValidModernBackgroundId(Settings.ModernBackgroundId)) return null;
            try { return DecodeModernBackground(ReadModernBackgroundFile(ModernBackgroundPath(Settings.ModernBackgroundId))); }
            catch (Exception error)
            {
                Log.Write("modern-background-read-error", error);
                return null;
            }
        }
        private string ModernBackgroundPath(string id)
        {
            if (!ValidModernBackgroundId(id)) throw new InvalidDataException("背景图片标识无效。");
            return SafePath.Data(Path.Combine(DataDirectory, "modern-backgrounds", id + ".png"));
        }
        private static bool ValidModernBackgroundId(string id)
        {
            if (id == null || id.Length != 32) return false;
            foreach (char value in id)
                if (!((value >= '0' && value <= '9') || (value >= 'a' && value <= 'f') || (value >= 'A' && value <= 'F'))) return false;
            return true;
        }
        private static byte[] ReadModernBackgroundFile(string path)
        {
            using (FileStream input = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (input.Length < 1 || input.Length > MaximumBackgroundBytes) throw new InvalidDataException("背景图片须不超过 8 MiB。");
                byte[] bytes = new byte[(int)input.Length];
                int offset = 0;
                while (offset < bytes.Length)
                {
                    int read = input.Read(bytes, offset, bytes.Length - offset);
                    if (read == 0) throw new InvalidDataException("背景图片读取不完整。");
                    offset += read;
                }
                if (input.ReadByte() != -1) throw new InvalidDataException("背景图片读取时发生变化。");
                return bytes;
            }
        }
        private static Size ModernBackgroundDimensions(byte[] bytes)
        {
            int width = 0, height = 0;
            if (bytes.Length >= 24 && bytes[0] == 137 && bytes[1] == 80 && bytes[2] == 78 && bytes[3] == 71 && bytes[4] == 13 && bytes[5] == 10 && bytes[6] == 26 && bytes[7] == 10)
            {
                if (bytes[12] != 73 || bytes[13] != 72 || bytes[14] != 68 || bytes[15] != 82) throw new InvalidDataException("背景 PNG 图片头无效。");
                width = (bytes[16] << 24) | (bytes[17] << 16) | (bytes[18] << 8) | bytes[19];
                height = (bytes[20] << 24) | (bytes[21] << 16) | (bytes[22] << 8) | bytes[23];
            }
            else if (bytes.Length >= 4 && bytes[0] == 255 && bytes[1] == 216)
            {
                int offset = 2;
                while (offset + 3 < bytes.Length)
                {
                    if (bytes[offset++] != 255) break;
                    while (offset < bytes.Length && bytes[offset] == 255) offset++;
                    if (offset >= bytes.Length) break;
                    int marker = bytes[offset++];
                    if (marker == 217 || marker == 218) break;
                    if (marker == 216 || marker == 1 || (marker >= 208 && marker <= 215)) continue;
                    if (offset + 1 >= bytes.Length) break;
                    int length = (bytes[offset] << 8) | bytes[offset + 1];
                    if (length < 2 || offset + length > bytes.Length) break;
                    if (marker >= 192 && marker <= 207 && marker != 196 && marker != 200 && marker != 204 && length >= 8)
                    {
                        height = (bytes[offset + 3] << 8) | bytes[offset + 4]; width = (bytes[offset + 5] << 8) | bytes[offset + 6]; break;
                    }
                    offset += length;
                }
            }
            if (width < 1 || height < 1 || (long)width * height > MaximumBackgroundPixels)
                throw new InvalidDataException("背景须为有效 PNG 或 JPEG，且不超过 2400 万像素。");
            return new Size(width, height);
        }
        private static byte[] DecodeModernBackground(byte[] bytes)
        {
            Size dimensions = ModernBackgroundDimensions(bytes);
            try
            {
                using (MemoryStream input = new MemoryStream(bytes, false))
                using (Image source = Image.FromStream(input, true, true))
                {
                    if (!(source is Bitmap) || source.Width != dimensions.Width || source.Height != dimensions.Height
                        || (source.RawFormat.Guid != ImageFormat.Png.Guid && source.RawFormat.Guid != ImageFormat.Jpeg.Guid))
                        throw new InvalidDataException("背景图片格式或尺寸不一致。");
                    using (Bitmap normalized = new Bitmap(source.Width, source.Height, PixelFormat.Format32bppArgb))
                    using (Graphics graphics = Graphics.FromImage(normalized))
                    using (MemoryStream output = new MemoryStream())
                    {
                        graphics.CompositingMode = CompositingMode.SourceCopy;
                        graphics.DrawImage(source, new Rectangle(Point.Empty, dimensions), 0, 0, source.Width, source.Height, GraphicsUnit.Pixel);
                        normalized.Save(output, ImageFormat.Png);
                        if (output.Length >= MaximumBackgroundBytes) throw new InvalidDataException("背景转为 PNG 后达到 8 MiB，请缩小图片后重试。");
                        return output.ToArray();
                    }
                }
            }
            catch (ArgumentException error) { throw new InvalidDataException("背景图片无法读取。", error); }
            catch (OutOfMemoryException error) { throw new InvalidDataException("背景图片无法解码。", error); }
            catch (System.Runtime.InteropServices.ExternalException error) { throw new InvalidDataException("背景图片无法解码。", error); }
        }
        public void SaveInterfaceStyle(string style)
        {
            if (style != "modern" && style != "classic") throw new ArgumentException("请选择新版或经典界面。", "style");
            ClientSettings next = CopySettings();
            next.InterfaceStyle = style;
            store.Save(next);
            Settings = next;
            Log.Write("interface-style-saved", null);
        }
        public void SaveModernAppearance(string theme, double zoom)
        {
            if (theme != "dark" && theme != "light") throw new ArgumentException("请选择深色或浅色外观。", "theme");
            if (Double.IsNaN(zoom) || Double.IsInfinity(zoom) || zoom < 0.75 || zoom > 1.5)
                throw new ArgumentOutOfRangeException("zoom", "界面缩放须在 75% 至 150% 之间。");
            ClientSettings next = CopySettings();
            next.ModernTheme = theme;
            next.ModernZoom = zoom;
            store.Save(next);
            Settings = next;
            Log.Write("modern-appearance-saved", null);
        }
        public void SaveTheme(string id)
        {
            InstalledTheme selected = Themes.Resolve(id);
            if (!String.IsNullOrEmpty(id) && id != selected.Id)
                throw new InvalidOperationException("主题不可用，请重新导入后再应用。");
            ClientSettings next = CopySettings();
            next.ThemeId = selected.Id;
            store.Save(next);
            Settings = next;
            Theme.Apply(selected);
            Log.Write("theme-saved", null);
        }
        public void SaveAccountDirectory(string path)
        {
            if (LocalRuntime.PythonBackendSelected) throw new NotSupportedException("当前离线后台不接收或转换原账号库。");
            if (LocalRuntime.Lifecycle.Active) throw new InvalidOperationException("请先停止本局，再切换账号库目录。");
            string folder = SafePath.Local(path);
            if (!Directory.Exists(folder)) throw new DirectoryNotFoundException("账号库目录不存在或无法访问。");
            if (File.Exists(Path.Combine(folder, "legacy-profile.json")))
                throw new InvalidOperationException("这是部分转换的旧档，请从侧栏“旧档转换”独立启动，不能切换成日常账号库。");
            ClientSettings next = CopySettings();
            next.AccountDirectory = folder;
            RuntimePaths.SelectAccountDirectory(folder);
            // Once configured, the shared runtime XML is authoritative for every entry.
            // Before setup, retain the member's target directory without creating half a runtime configuration.
            if (!RuntimePaths.Unified || !RuntimePaths.HasLocalConfiguration) store.Save(next);
            Settings = next;
            Log.Write("account-directory-saved", null);
        }
        public void SaveClientProgram(string path)
        {
            ClientSettings next = CopySettings();
            LocalRuntime.SelectClient(path, delegate(string verified) { next.M1Program = verified; store.Save(next); });
            Settings = next;
            Log.Write("m1-program-saved", null);
        }
        public void AcceptNotice()
        {
            ClientSettings next = CopySettings();
            next.AcceptedNoticeRevision = ProductInfo.NoticeRevision;
            next.AcceptedAtUtc = DateTime.UtcNow.ToString("o");
            store.Save(next);
            Settings = next;
            Log.Write("notice-confirmed", null);
        }
        public DirectoryStatus SaveDirectory(string path)
        {
            DirectoryStatus status = Directories.Check(path);
            if (!status.Valid) return status;
            ClientSettings next = CopySettings();
            next.GameDirectory = status.FullPath;
            store.Save(next);
            Settings = next;
            Log.Write("directory-saved", null);
            return status;
        }
        public void OpenOfficialPage()
        {
            Process.Start(new ProcessStartInfo(ProductInfo.OfficialUrl) { UseShellExecute = true });
            Log.Write("official-page-requested", null);
        }
        public void OpenProjectPage()
        {
            Process.Start(new ProcessStartInfo(ProductInfo.GitHubUrl) { UseShellExecute = true });
            Log.Write("project-page-requested", null);
        }
    }
}
