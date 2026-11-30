using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace Gpw.Updates
{
    internal static class UpdatePaths
    {
        internal static string Root(string path)
        {
            if (String.IsNullOrWhiteSpace(path) || !Path.IsPathRooted(path)) throw new InvalidDataException("更新需要明确的安装目录。");
            string full = Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar);
            if (full.Length < 4 || full.StartsWith(@"\\", StringComparison.Ordinal)) throw new InvalidDataException("更新仅支持明确的本机安装目录。");
            NoLinks(full); return full;
        }
        internal static void NoLinks(string path)
        {
            for (string p = Path.GetFullPath(path); !String.IsNullOrEmpty(p); p = Path.GetDirectoryName(p))
            {
                try { if ((File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0) throw new InvalidDataException("更新路径包含目录链接，已停止。"); }
                catch (FileNotFoundException) { }
                catch (DirectoryNotFoundException) { }
                string parent = Path.GetDirectoryName(p); if (parent == p) break;
            }
        }
        internal static string Relative(string value)
        {
            if (String.IsNullOrWhiteSpace(value) || value.IndexOf('\\') >= 0 || Path.IsPathRooted(value) || value.Contains(":"))
                throw new InvalidDataException("更新包中有无效路径。");
            string[] parts = value.Split('/');
            foreach (string part in parts)
            {
                if (part.Length == 0 || part == "." || part == ".." || part.EndsWith(".", StringComparison.Ordinal) || part.EndsWith(" ", StringComparison.Ordinal)
                    || part.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 || part.Any(Char.IsControl)) throw new InvalidDataException("更新包路径越界或无效。");
                string stem = part.Split('.')[0].ToUpperInvariant();
                if (new[] { "CON", "PRN", "AUX", "NUL", "CLOCK$", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9" }.Contains(stem))
                    throw new InvalidDataException("更新包使用了保留文件名。");
            }
            return String.Join("/", parts);
        }
        internal static string Child(string root, string relative)
        {
            string canonical = Root(root), rel = Relative(relative);
            string full = Path.GetFullPath(Path.Combine(canonical, rel.Replace('/', Path.DirectorySeparatorChar)));
            if (!full.StartsWith(canonical + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("更新路径越出安装目录。");
            NoLinks(full); return full;
        }
        internal static void ProgramPath(string path)
        {
            Relative(path);
            if (new[] { "app/bin/GPW.Client.exe", "app/bin/GPW.Client.exe.config", "offline_entry.py", "legacy_import.py", "client_state.py",
                        "updater/TFD.Updater.exe", "updater/TFD.Updater.exe.config", "adapter/python_desktop_adapter.py",
                        "test_profile_copy.py", "README.md", "NOTICE.md", "THIRD-PARTY-NOTICES.txt" }.Contains(path, StringComparer.Ordinal)) return;
            if (path == "backend/evidence/client-update-20261117/content-catalog.sqlite3") return;
            if (new[] { "backend/assets/gm-images.zip", "backend/assets/launcher-poster.jpg", "backend/assets/logo_v2.png" }.Contains(path, StringComparer.Ordinal)) return;
            if (!path.StartsWith("backend/", StringComparison.Ordinal)) throw new InvalidDataException("更新包包含未允许的程序路径。");
            string[] parts = path.Split('/');
            var denied = new HashSet<string>(new[] { "config", "data", "logs", "cache", "caches", "saves", "accounts", "runs", "state", "authorization-data", "__pycache__", ".git", "licensing", "settings-backups" }, StringComparer.OrdinalIgnoreCase);
            if (parts.Any(p => denied.Contains(p))) throw new InvalidDataException("更新包包含个人数据或配置路径。");
            string extension = Path.GetExtension(path).ToLowerInvariant();
            if (!new[] { ".py", ".js", ".sql", ".json", ".txt", ".md", ".bin", ".pem", ".pub" }.Contains(extension)) throw new InvalidDataException("更新包包含不支持的程序文件。");
        }
        internal static string Hash(string path)
        {
            NoLinks(path);
            using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete))
            using (var hash = SHA256.Create()) return Hex(hash.ComputeHash(stream));
        }
        internal static string Hex(byte[] bytes) { return BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant(); }
        internal static bool IsHash(string value) { return value != null && value.Length == 64 && value.All(c => (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')); }
        internal static void MakeDirectory(string path) { NoLinks(path); Directory.CreateDirectory(path); NoLinks(path); }
        internal static void AtomicText(string path, string text)
        {
            NoLinks(path); MakeDirectory(Path.GetDirectoryName(path));
            string pending = path + ".new-" + Guid.NewGuid().ToString("N").Substring(0, 8);
            byte[] data = new UTF8Encoding(false).GetBytes(text);
            using (var stream = new FileStream(pending, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            { stream.Write(data, 0, data.Length); stream.Flush(true); }
            NoLinks(path);
            if (File.Exists(path)) File.Replace(pending, path, null); else File.Move(pending, path);
        }
        internal static void Report(IProgress<UpdateProgress> target, string state, string message, int percent = -1, long bytes = 0, long total = 0)
        { if (target != null) try { target.Report(new UpdateProgress(state, message, percent, bytes, total)); } catch (Exception) { /* Optional progress observation cannot authorize or roll back installation. */ } }
    }
}
