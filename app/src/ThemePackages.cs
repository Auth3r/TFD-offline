using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Serialization;

namespace Gpw.Client
{
    [XmlRoot("TfdTheme")]
    public sealed class ThemeDefinition
    {
        public int FormatVersion = 1;
        public string Id = "", Name = "", Author = "", Version = "1.0", Description = "";
        public string Background = "#13161B", Surface = "#1D2128", Sidebar = "#0F1216", Line = "#343A43";
        public string Text = "#EBEEF2", Muted = "#9FA8B5", Accent = "#CFE199", AccentEnd = "", Warning = "#EFC074", Hover = "#2C323C";
        public int CornerRadius;
        public string BackgroundImage = "", LogoImage = "", PreviewImage = "";
    }

    public sealed class InstalledTheme
    {
        public ThemeDefinition Definition;
        public string Directory;
        public bool IsUnavailable;
        public string Id { get { return Definition.Id; } }
        public string DisplayName { get { return Definition.Name; } }
        public bool IsClassic { get { return Id == "classic"; } }
        public override string ToString() { return DisplayName; }
    }

    public sealed class ThemeCatalog
    {
        private const int MaximumPackageBytes = 4 * 1024 * 1024;
        private const int MaximumExpandedBytes = 8 * 1024 * 1024;
        private const int MaximumImageBytes = 4 * 1024 * 1024;
        private const int MaximumManifestBytes = 32768;
        private const int MaximumEntries = 32;
        private const long MaximumTotalPixels = 20L * 1024 * 1024;
        private readonly string root;
        public string Warning { get; private set; }

        public ThemeCatalog(string dataDirectory) { root = Gpw.Updates.UpdatePaths.ResolveFinalPath(Path.Combine(dataDirectory, "themes")); }

        public static ThemeDefinition Classic()
        {
            return new ThemeDefinition { Id = "classic", Name = "经典", Author = "TFD Offline", Description = "启动器默认外观", Background = "#111318", Sidebar = "#0E1014", Surface = "#191C23", Line = "#2B303A", Text = "#EFF1F5", Muted = "#A2AABA", Accent = "#63AFFF", Warning = "#EFC074" };
        }

        private static InstalledTheme DefaultTheme() { return new InstalledTheme { Definition = Classic(), Directory = "" }; }

        public InstalledTheme[] List()
        {
            Warning = null;
            List<InstalledTheme> result = new List<InstalledTheme>(); result.Add(DefaultTheme());
            if (!System.IO.Directory.Exists(root)) return result.ToArray();
            EnsurePlainDirectory(root);
            string[] directories = System.IO.Directory.GetDirectories(root); Array.Sort(directories, StringComparer.OrdinalIgnoreCase);
            foreach (string directory in directories)
            {
                string id = Path.GetFileName(directory);
                if (!ValidId(id)) continue;
                try { result.Add(ReadInstalled(id)); }
                catch (Exception error)
                {
                    if (!IsReadFailure(error)) throw;
                    Warning = "部分已安装主题不可用，可在外观页面删除后重新导入。";
                    result.Add(new InstalledTheme { Directory = directory, IsUnavailable = true,
                        Definition = new ThemeDefinition { Id = id, Name = id + "（不可用）", Author = "无法读取",
                            Description = "主题已损坏或不兼容。请删除此项后重新导入完整主题包。" } });
                }
            }
            return result.ToArray();
        }

        public InstalledTheme Resolve(string id)
        {
            Warning = null;
            if (String.IsNullOrEmpty(id) || id == "classic") return DefaultTheme();
            try
            {
                if (!ValidId(id)) throw new InvalidDataException("主题标识无效。");
                return ReadInstalled(id);
            }
            catch (Exception error)
            {
                if (!IsReadFailure(error)) throw;
                Warning = "上次使用的主题已缺失或损坏，已显示经典外观；其他设置保留。";
                return DefaultTheme();
            }
        }

        public InstalledTheme Import(string path)
        {
            if (!String.Equals(Path.GetExtension(path), ".tfdtheme", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("请选择 .tfdtheme 主题包。");
            Dictionary<string, byte[]> files = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
            using (FileStream input = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (input.Length > MaximumPackageBytes) throw new InvalidDataException("主题包不能超过 4 MiB。");
                using (ZipArchive archive = new ZipArchive(input, ZipArchiveMode.Read))
                {
                    if (archive.Entries.Count > MaximumEntries) throw new InvalidDataException("主题包最多包含 32 项。");
                    HashSet<string> names = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    long expanded = 0;
                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        bool directory = entry.FullName.EndsWith("/", StringComparison.Ordinal);
                        string name = RelativeName(directory ? entry.FullName.TrimEnd('/') : entry.FullName);
                        if (!names.Add(name)) throw new InvalidDataException("主题包内有重复路径。");
                        int type = (entry.ExternalAttributes >> 16) & 0xf000;
                        if (type == 0xa000 || (entry.ExternalAttributes & (int)FileAttributes.ReparsePoint) != 0)
                            throw new InvalidDataException("主题包不能包含链接。");
                        if (directory)
                        {
                            if (entry.Length != 0) throw new InvalidDataException("主题包目录项无效。");
                            continue;
                        }
                        if (entry.Length > MaximumExpandedBytes || entry.Length < 0 || expanded + entry.Length > MaximumExpandedBytes)
                            throw new InvalidDataException("主题包解压后不能超过 8 MiB。");
                        int limit = String.Equals(name, "theme.xml", StringComparison.OrdinalIgnoreCase) ? MaximumManifestBytes : MaximumImageBytes;
                        using (Stream stream = entry.Open()) files.Add(name, ReadBytes(stream, limit));
                        if (files[name].LongLength != entry.Length) throw new InvalidDataException("主题包文件长度不一致。");
                        expanded += files[name].LongLength;
                    }
                }
            }
            ThemeDefinition definition = Validate(files);
            EnsurePlainDirectory(root);
            System.IO.Directory.CreateDirectory(root);
            string target = Path.Combine(root, definition.Id);
            if (System.IO.Directory.Exists(target) || File.Exists(target))
                throw new InvalidDataException("已安装同名标识的主题。请先切换到经典并删除旧主题，再导入新版本。");
            string temporary = Path.Combine(root, ".import-" + Guid.NewGuid().ToString("N"));
            System.IO.Directory.CreateDirectory(temporary);
            try
            {
                foreach (KeyValuePair<string, byte[]> file in files)
                {
                    string destination = Path.Combine(temporary, file.Key.Replace('/', Path.DirectorySeparatorChar));
                    System.IO.Directory.CreateDirectory(Path.GetDirectoryName(destination));
                    File.WriteAllBytes(destination, file.Value);
                }
                System.IO.Directory.Move(temporary, target);
                return new InstalledTheme { Definition = definition, Directory = target };
            }
            finally { if (System.IO.Directory.Exists(temporary)) RemoveOwnedDirectory(temporary); }
        }

        public void Delete(string id)
        {
            if (!ValidId(id)) throw new InvalidDataException("经典外观不能删除，或主题标识无效。");
            EnsurePlainDirectory(root);
            string target = Path.Combine(root, id);
            if (System.IO.Directory.Exists(target)) RemoveOwnedDirectory(target);
        }

        private InstalledTheme ReadInstalled(string id)
        {
            EnsurePlainDirectory(root);
            string directory = Path.Combine(root, id);
            if (!System.IO.Directory.Exists(directory)) throw new DirectoryNotFoundException("主题目录不存在。");
            Dictionary<string, byte[]> files = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
            long total = 0; ReadDirectory(directory, directory, files, ref total);
            ThemeDefinition definition = Validate(files);
            if (definition.Id != id) throw new InvalidDataException("主题标识与目录不一致。");
            return new InstalledTheme { Definition = definition, Directory = directory };
        }

        private void ReadDirectory(string baseDirectory, string directory, Dictionary<string, byte[]> files, ref long total)
        {
            EnsurePlainDirectory(directory);
            foreach (string entry in System.IO.Directory.GetFileSystemEntries(directory))
            {
                FileAttributes attributes = File.GetAttributes(entry);
                if ((attributes & FileAttributes.ReparsePoint) != 0) throw new InvalidDataException("已安装主题不能包含链接。");
                string name = RelativeName(entry.Substring(baseDirectory.Length + 1).Replace('\\', '/'));
                if ((attributes & FileAttributes.Directory) != 0) { ReadDirectory(baseDirectory, entry, files, ref total); continue; }
                if (files.Count >= MaximumEntries) throw new InvalidDataException("主题文件过多。");
                int limit = String.Equals(name, "theme.xml", StringComparison.OrdinalIgnoreCase) ? MaximumManifestBytes : MaximumImageBytes;
                using (FileStream stream = new FileStream(entry, FileMode.Open, FileAccess.Read, FileShare.Read))
                {
                    if (stream.Length > limit || total + stream.Length > MaximumExpandedBytes) throw new InvalidDataException("已安装主题过大。");
                    byte[] bytes = ReadBytes(stream, limit); files.Add(name, bytes); total += bytes.Length;
                }
            }
        }

        private static ThemeDefinition Validate(Dictionary<string, byte[]> files)
        {
            byte[] manifest;
            if (!files.TryGetValue("theme.xml", out manifest)) throw new InvalidDataException("主题包根目录缺少 theme.xml。");
            ThemeDefinition definition;
            XmlSerializer serializer = new XmlSerializer(typeof(ThemeDefinition));
            serializer.UnknownNode += delegate { throw new InvalidDataException("主题清单包含不支持的字段。"); };
            serializer.UnknownAttribute += delegate { throw new InvalidDataException("主题清单包含不支持的属性。"); };
            try
            {
                using (MemoryStream bytes = new MemoryStream(manifest, false))
                using (XmlReader reader = XmlReader.Create(bytes, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = MaximumManifestBytes }))
                    definition = (ThemeDefinition)serializer.Deserialize(reader);
            }
            catch (InvalidOperationException error) { throw new InvalidDataException("主题清单无法读取，请检查 XML 格式和字段。", error); }
            if (definition.FormatVersion != 1) throw new InvalidDataException("此主题格式不兼容，当前支持 FormatVersion 1。");
            if (!ValidId(definition.Id)) throw new InvalidDataException("主题 Id 须为 1–48 位小写字母、数字或连字符，不能使用 classic。");
            CheckText(definition.Name, 60, false); CheckText(definition.Author, 80, false); CheckText(definition.Version, 32, false); CheckText(definition.Description, 500, true);
            foreach (string color in new string[] { definition.Background, definition.Surface, definition.Sidebar, definition.Line, definition.Text, definition.Muted, definition.Accent, definition.Warning, definition.Hover })
                if (color == null || !Regex.IsMatch(color, "^#[0-9a-fA-F]{6}$")) throw new InvalidDataException("主题颜色须使用 #RRGGBB。");
            if (!String.IsNullOrEmpty(definition.AccentEnd) && !Regex.IsMatch(definition.AccentEnd, "^#[0-9a-fA-F]{6}$")) throw new InvalidDataException("按钮渐变颜色须使用 #RRGGBB。");
            if (definition.CornerRadius < 0 || definition.CornerRadius > 24) throw new InvalidDataException("主题圆角须在 0–24 之间。");
            HashSet<string> declared = new HashSet<string>(StringComparer.OrdinalIgnoreCase); declared.Add("theme.xml");
            long pixels = 0;
            foreach (string image in new string[] { definition.BackgroundImage, definition.LogoImage, definition.PreviewImage })
            {
                if (String.IsNullOrEmpty(image)) continue;
                string name = RelativeName(image);
                string extension = Path.GetExtension(name).ToLowerInvariant();
                if (extension != ".png" && extension != ".jpg" && extension != ".jpeg") throw new InvalidDataException("主题素材只支持 PNG 和 JPEG 图片。");
                byte[] data;
                if (!files.TryGetValue(name, out data)) throw new InvalidDataException("主题缺少声明的图片：" + name);
                if (declared.Add(name)) pixels += ValidateImage(data);
                if (pixels > MaximumTotalPixels) throw new InvalidDataException("主题图片总像素过大。");
            }
            foreach (string name in files.Keys)
                if (!declared.Contains(name)) throw new InvalidDataException("主题包包含未声明的文件：" + name);
            return definition;
        }

        internal static long ValidateImage(byte[] data)
        {
            int width = 0, height = 0;
            if (data.Length >= 24 && data[0] == 137 && data[1] == 80 && data[2] == 78 && data[3] == 71 && data[4] == 13 && data[5] == 10 && data[6] == 26 && data[7] == 10)
            {
                if (data[12] != 73 || data[13] != 72 || data[14] != 68 || data[15] != 82) throw new InvalidDataException("PNG 图片头无效。");
                width = BigEndian32(data, 16); height = BigEndian32(data, 20);
            }
            else if (data.Length >= 4 && data[0] == 255 && data[1] == 216)
            {
                int offset = 2;
                while (offset + 3 < data.Length)
                {
                    if (data[offset++] != 255) break;
                    while (offset < data.Length && data[offset] == 255) offset++;
                    if (offset >= data.Length) break;
                    int marker = data[offset++];
                    if (marker == 217 || marker == 218) break;
                    if (marker == 216 || marker == 1 || (marker >= 208 && marker <= 215)) continue;
                    if (offset + 1 >= data.Length) break;
                    int length = (data[offset] << 8) | data[offset + 1];
                    if (length < 2 || offset + length > data.Length) break;
                    if (marker >= 192 && marker <= 207 && marker != 196 && marker != 200 && marker != 204 && length >= 8)
                    {
                        height = (data[offset + 3] << 8) | data[offset + 4]; width = (data[offset + 5] << 8) | data[offset + 6]; break;
                    }
                    offset += length;
                }
            }
            if (width < 1 || height < 1 || width > 4096 || height > 4096) throw new InvalidDataException("主题图片无效或超过 4096 × 4096 像素。");
            try
            {
                using (MemoryStream stream = new MemoryStream(data, false))
                using (Image image = Image.FromStream(stream, true, true))
                    if (image.Width != width || image.Height != height) throw new InvalidDataException("主题图片尺寸不一致。");
            }
            catch (ArgumentException error) { throw new InvalidDataException("主题图片无法读取。", error); }
            catch (OutOfMemoryException error) { throw new InvalidDataException("主题图片无法解码。", error); }
            return (long)width * height;
        }

        private static int BigEndian32(byte[] bytes, int offset) { return (bytes[offset] << 24) | (bytes[offset + 1] << 16) | (bytes[offset + 2] << 8) | bytes[offset + 3]; }
        private static bool ValidId(string id) { return id != null && id != "classic" && Regex.IsMatch(id, "^[a-z0-9][a-z0-9-]{0,47}$"); }
        private static void CheckText(string value, int maximum, bool optional)
        {
            if (value == null || value.Length > maximum || (!optional && String.IsNullOrWhiteSpace(value))) throw new InvalidDataException("主题名称、作者、版本或说明不完整或过长。");
            foreach (char character in value) if (Char.IsControl(character) && !(optional && (character == '\r' || character == '\n' || character == '\t'))) throw new InvalidDataException("主题资料包含无效字符。");
        }

        private static string RelativeName(string name)
        {
            if (String.IsNullOrEmpty(name) || name.Length > 160 || name.IndexOf('\\') >= 0 || name.StartsWith("/", StringComparison.Ordinal))
                throw new InvalidDataException("主题包路径须为包内相对路径。");
            string[] parts = name.Split('/');
            if (parts.Length > 5) throw new InvalidDataException("主题包目录层级过深。");
            foreach (string part in parts)
            {
                if (part == "." || part == ".." || !Regex.IsMatch(part, "^[A-Za-z0-9][A-Za-z0-9._-]*$") || part.EndsWith(".", StringComparison.Ordinal))
                    throw new InvalidDataException("主题包路径包含无效字符或越界路径。");
                string stem = part.Split('.')[0];
                if (Regex.IsMatch(stem, "^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$", RegexOptions.IgnoreCase)) throw new InvalidDataException("主题包路径使用了系统保留名称。");
            }
            return name;
        }

        private static byte[] ReadBytes(Stream stream, int maximum)
        {
            using (MemoryStream output = new MemoryStream())
            {
                byte[] buffer = new byte[8192]; int count;
                while ((count = stream.Read(buffer, 0, buffer.Length)) != 0)
                {
                    if (output.Length + count > maximum) throw new InvalidDataException("主题文件超过容量限制。");
                    output.Write(buffer, 0, count);
                }
                return output.ToArray();
            }
        }

        private static bool IsReadFailure(Exception error)
        {
            return error is InvalidDataException || error is IOException || error is UnauthorizedAccessException || error is InvalidOperationException || error is XmlException || error is ArgumentException;
        }

        private void EnsurePlainDirectory(string directory)
        {
            string full = Path.GetFullPath(directory).TrimEnd(Path.DirectorySeparatorChar);
            string baseRoot = root.TrimEnd(Path.DirectorySeparatorChar);
            if (String.Equals(full, baseRoot, StringComparison.OrdinalIgnoreCase)) return;
            if (!full.StartsWith(baseRoot + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("主题目录路径越界。");
            for (string current = full; !String.IsNullOrEmpty(current) && !String.Equals(current, baseRoot, StringComparison.OrdinalIgnoreCase); current = Path.GetDirectoryName(current))
            {
                DirectoryInfo info = new DirectoryInfo(current);
                if (info.Exists && (info.Attributes & FileAttributes.ReparsePoint) != 0) throw new InvalidDataException("主题目录包含链接，请手动检查。");
            }
        }

        private void RemoveOwnedDirectory(string directory)
        {
            string absolute = Path.GetFullPath(directory);
            if (!absolute.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("拒绝删除主题目录以外的路径。");
            EnsurePlainDirectory(absolute);
            foreach (string entry in System.IO.Directory.GetFileSystemEntries(absolute))
            {
                FileAttributes attributes = File.GetAttributes(entry);
                if ((attributes & FileAttributes.ReparsePoint) != 0) throw new InvalidDataException("主题目录包含链接，请手动检查。");
                if ((attributes & FileAttributes.Directory) != 0) RemoveOwnedDirectory(entry); else File.Delete(entry);
            }
            System.IO.Directory.Delete(absolute);
        }
    }
}
