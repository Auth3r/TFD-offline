using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using Gpw.Updates;

namespace Gpw.Client
{
    public sealed class MaintenanceCleanupOptions
    {
        public string Root, DesktopDataDirectory, PreparedUpdateDirectory;
        public List<string> ProtectedPaths = new List<string>();
        public DateTime UtcNow = DateTime.UtcNow;
        public TimeSpan MinimumTemporaryAge = TimeSpan.FromHours(24);
    }

    public sealed class MaintenanceCleanupResult
    {
        public int Files, Skipped, Errors;
        // Sum of the lengths of files actually deleted, not physical free-space measurement.
        public long FreedBytes;
        public bool UpdateCacheSkipped;
        public List<string> Notes = new List<string>();
    }

    public static class MaintenanceCleanup
    {
        private static readonly Regex RunName = new Regex(@"^\d{8}-\d{6}-\d{3}-[A-Za-z0-9_-]+-[a-f0-9]{6}$", RegexOptions.CultureInvariant);
        private static readonly Regex CacheName = new Regex(@"^[a-f0-9]{12}$", RegexOptions.CultureInvariant);
        private static readonly Regex StageName = new Regex(@"^p\d{4}\.new$", RegexOptions.CultureInvariant);
        private static readonly HashSet<string> PrivateDirectories = new HashSet<string>(new[] {
            "user", "cache", "Saved", "Config", "SaveGames", "profile", "profiles", "saves", "accounts", "licensing",
            "themes", "backgrounds", "modern-backgrounds", "backups", "settings-backups"
        }, StringComparer.OrdinalIgnoreCase);
        private static readonly HashSet<string> DiagnosticNames = new HashSet<string>(new[] {
            "host-console.txt", "run.txt", "offline-result.xml", "runtime-result.xml", "stdout.txt", "stderr.txt"
        }, StringComparer.OrdinalIgnoreCase);

        public static MaintenanceCleanupResult Clean(MaintenanceCleanupOptions options)
        {
            if (options == null) throw new ArgumentNullException("options");
            string root = SafePath.Local(options.Root);
            if (!Directory.Exists(root) || root.Length <= 3) throw new InvalidDataException("清理需要明确的启动器目录。");
            if (options.MinimumTemporaryAge < TimeSpan.FromHours(24)) throw new ArgumentException("临时文件至少保留 24 小时。");
            var result = new MaintenanceCleanupResult();
            var protect = new List<string>();
            foreach (string path in options.ProtectedPaths ?? new List<string>())
                if (!String.IsNullOrWhiteSpace(path)) protect.Add(SafePath.Local(path));
            if (!String.IsNullOrWhiteSpace(options.PreparedUpdateDirectory)) protect.Add(SafePath.Local(options.PreparedUpdateDirectory));
            var work = new CleanupWork(root, protect, options, result);

            if (!String.IsNullOrWhiteSpace(options.DesktopDataDirectory))
            {
                try
                {
                    string desktop = SafePath.Local(options.DesktopDataDirectory);
                    if (SafePath.Within(desktop, root))
                    {
                        protect.Add(Path.Combine(desktop, "client.log"));
                        work.DeleteFile(Path.Combine(desktop, "client.log.1"), false, true);
                    }
                    else { result.Skipped++; result.Notes.Add("桌面日志目录在启动器目录外，已保留。"); }
                }
                catch (Exception) { result.Skipped++; result.Notes.Add("桌面日志路径无法确认，已保留。"); }
            }

            work.TemporaryTree(Path.Combine(root, "data", "client", "773919", "temp"));
            string runs = Path.Combine(root, "logs", "runs");
            foreach (string run in work.Directories(runs))
            {
                if (!RunName.IsMatch(Path.GetFileName(run))) { result.Skipped++; continue; }
                if (!work.CanVisit(run, true)) continue;
                work.RunTree(run, false);
            }
            work.UpdateCache();
            return result;
        }

        private sealed class CleanupWork
        {
            private readonly string root;
            private readonly List<string> protect;
            private readonly MaintenanceCleanupOptions options;
            private readonly MaintenanceCleanupResult result;

            internal CleanupWork(string root, List<string> protect, MaintenanceCleanupOptions options, MaintenanceCleanupResult result)
            { this.root = root; this.protect = protect; this.options = options; this.result = result; }

            private bool Protected(string path, bool wholeTree)
            {
                foreach (string keep in protect)
                    if (SafePath.Within(path, keep) || (wholeTree && SafePath.Within(keep, path))) return true;
                return false;
            }

            internal bool CanVisit(string path, bool wholeTree)
            {
                try
                {
                    string full = Path.GetFullPath(path);
                    if (!SafePath.Within(full, root) || Protected(full, wholeTree)) { result.Skipped++; return false; }
                    UpdatePaths.NoLinksUnder(root, full);
                    return true;
                }
                catch (Exception) { result.Skipped++; return false; }
            }

            internal string[] Directories(string path)
            {
                if (!CanVisit(path, false) || !Directory.Exists(path)) return new string[0];
                try { return Directory.GetDirectories(path); }
                catch (Exception) { result.Errors++; return new string[0]; }
            }

            private string[] Files(string path)
            {
                if (!CanVisit(path, false) || !Directory.Exists(path)) return new string[0];
                try { return Directory.GetFiles(path); }
                catch (Exception) { result.Errors++; return new string[0]; }
            }

            private static bool PrivateFile(string path)
            {
                string name = Path.GetFileName(path).ToLowerInvariant(), extension = Path.GetExtension(path).ToLowerInvariant();
                if (extension == ".sqlite" || extension == ".sqlite3" || extension == ".db" || extension == ".db3" || extension == ".sav"
                    || extension == ".ini" || extension == ".bak" || name.EndsWith("-wal") || name.EndsWith("-shm")
                    || Regex.IsMatch(name, @"\.(sqlite3?|db3?|sav|ini|bak)([.\-]|$)", RegexOptions.CultureInvariant)) return true;
                return Regex.IsMatch(name, @"account|character|credential|auth|token|setting|profile|config|backup|licen", RegexOptions.CultureInvariant);
            }

            private static bool TemporaryName(string path)
            {
                string extension = Path.GetExtension(path);
                return extension.Equals(".tmp", StringComparison.OrdinalIgnoreCase) || extension.Equals(".temp", StringComparison.OrdinalIgnoreCase)
                    || extension.Equals(".part", StringComparison.OrdinalIgnoreCase);
            }

            internal void TemporaryTree(string path)
            {
                if (!Directory.Exists(path) || !CanVisit(path, true)) return;
                foreach (string file in Files(path))
                {
                    if (TemporaryName(file) && !PrivateFile(file)) DeleteFile(file, true, true);
                    else result.Skipped++;
                }
                foreach (string child in Directories(path))
                {
                    if (PrivateDirectories.Contains(Path.GetFileName(child))) { result.Skipped++; continue; }
                    TemporaryTree(child);
                }
            }

            internal void RunTree(string path, bool temporary)
            {
                if (!CanVisit(path, true)) return;
                foreach (string file in Files(path))
                {
                    string name = Path.GetFileName(file), extension = Path.GetExtension(file);
                    bool diagnostic = extension.Equals(".log", StringComparison.OrdinalIgnoreCase) || extension.Equals(".jsonl", StringComparison.OrdinalIgnoreCase)
                        || DiagnosticNames.Contains(name) || Regex.IsMatch(name, @"^core_.+\.stderr\.txt$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
                    if (!PrivateFile(file) && (temporary ? TemporaryName(file) : diagnostic)) DeleteFile(file, temporary, true);
                    else result.Skipped++;
                }
                foreach (string child in Directories(path))
                {
                    string name = Path.GetFileName(child);
                    if (PrivateDirectories.Contains(name)) { result.Skipped++; continue; }
                    RunTree(child, temporary || name.Equals("temp", StringComparison.OrdinalIgnoreCase) || name.Equals("tmp", StringComparison.OrdinalIgnoreCase));
                }
            }

            internal void DeleteFile(string path, bool oldTemporary, bool rejectSqlite)
            {
                if (!File.Exists(path) || !CanVisit(path, false)) return;
                try
                {
                    var file = new FileInfo(path);
                    if ((file.Attributes & (FileAttributes.ReadOnly | FileAttributes.ReparsePoint | FileAttributes.Directory)) != 0
                        || (oldTemporary && options.UtcNow.ToUniversalTime() - file.LastWriteTimeUtc < options.MinimumTemporaryAge))
                    { result.Skipped++; return; }
                    if (rejectSqlite)
                    {
                        using (var input = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
                        {
                            var header = new byte[16]; int count = input.Read(header, 0, header.Length);
                            if (count == 16 && Encoding.ASCII.GetString(header) == "SQLite format 3\0") { result.Skipped++; return; }
                        }
                    }
                    long size = file.Length;
                    if (!CanVisit(path, false)) return;
                    File.Delete(path);
                    if (File.Exists(path)) { result.Skipped++; return; }
                    result.Files++; result.FreedBytes += size;
                }
                catch (IOException) { result.Skipped++; }
                catch (UnauthorizedAccessException) { result.Skipped++; }
                catch (Exception) { result.Errors++; }
            }

            private void SkipCache(string note)
            { result.UpdateCacheSkipped = true; result.Skipped++; result.Notes.Add(note); }

            internal void UpdateCache()
            {
                string cache = Path.Combine(root, "logs", "updates", "cache");
                if (!Directory.Exists(cache)) return;
                if (!CanVisit(cache, false)) { SkipCache("更新缓存路径无法确认，已保留。"); return; }
                try
                {
                    using (UpdateInstaller.OwnInstallation(root))
                    {
                        if (UpdateInstaller.NeedsRecovery(root)) { SkipCache("存在待恢复更新，已保留全部更新缓存。"); return; }
                        var referenced = PendingCaches(cache);
                        foreach (string directory in Directories(cache))
                        {
                            if (!CacheName.IsMatch(Path.GetFileName(directory)) || referenced.Contains(Path.GetFullPath(directory)) || !CanVisit(directory, true))
                            { result.Skipped++; continue; }
                            foreach (string file in Files(directory))
                            {
                                string name = Path.GetFileName(file);
                                bool atomicTemporary = name.EndsWith(".tmp", StringComparison.OrdinalIgnoreCase);
                                string original = atomicTemporary ? name.Substring(0, name.Length - 4) : name;
                                bool known = original == "package.zip" || original == "package.zip.part" || original == "envelope.json" || original == "index.json" || StageName.IsMatch(original);
                                if (known) DeleteFile(file, atomicTemporary, false); else result.Skipped++;
                            }
                        }
                    }
                }
                catch (Exception) { SkipCache("更新记录或安装锁无法确认，已保留全部更新缓存。"); }
            }

            private HashSet<string> PendingCaches(string cache)
            {
                var referenced = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                string jobs = Path.Combine(root, "logs", "updates", "jobs");
                if (!Directory.Exists(jobs)) return referenced;
                UpdatePaths.NoLinksUnder(root, jobs);
                // Incomplete job records are not evidence that a cache is disposable.
                foreach (string directory in Directory.GetDirectories(jobs))
                {
                    UpdatePaths.NoLinksUnder(root, directory);
                    if (!CacheName.IsMatch(Path.GetFileName(directory))) throw new InvalidDataException("未知更新交接目录。");
                    var plan = UpdateInstaller.ReadPlan(root, Path.Combine(directory, "plan.json"));
                    if (plan.Operation != "install") continue;
                    string target = SafePath.Local(plan.Cache);
                    if (!String.Equals(Path.GetDirectoryName(target), cache, StringComparison.OrdinalIgnoreCase) || !CacheName.IsMatch(Path.GetFileName(target)))
                        throw new InvalidDataException("更新交接缓存路径无效。");
                    string completion = Path.Combine(directory, "result.json"); bool completed = false;
                    if (File.Exists(completion))
                    {
                        try
                        {
                            UpdatePaths.NoLinksUnder(root, completion);
                            if (new FileInfo(completion).Length > 65536) throw new InvalidDataException();
                            var state = UpdateTrust.Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(completion, Encoding.UTF8));
                            object value, operation, gameStarted, programsOnly;
                            completed = state != null && state.TryGetValue("state", out value) && (value as string) == "completed"
                                && state.TryGetValue("operation", out operation) && (operation as string) == plan.Operation
                                && state.TryGetValue("gameStarted", out gameStarted) && gameStarted is bool && !(bool)gameStarted
                                && state.TryGetValue("programsOnly", out programsOnly) && programsOnly is bool && (bool)programsOnly;
                        }
                        catch (Exception) { completed = false; }
                    }
                    if (!completed) referenced.Add(target);
                }
                return referenced;
            }
        }
    }
}
