using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace Gpw.Updates
{
    internal sealed class UpdatePlan
    {
        public string Schema = "tfd.update-handoff.v1", Root, Cache, Operation, ParentImage, WorkerSha256;
        public int ParentPid;
        public long ParentCreatedUtcTicks;
        public bool Reopen;
    }
    internal sealed class ProgramRow
    {
        public string Relative, BeforeSha256, NewSha256, Backup, Staged;
        public long BeforeSize, NewSize;
        public bool Existed, Changed;
    }
    internal sealed class ProgramJournal
    {
        public string Schema = "tfd.program-transaction.v1", Root, Id, Status, Version, Build, CreatedUtc, Envelope;
        public List<ProgramRow> Files = new List<ProgramRow>();
    }
    public static class UpdateInstaller
    {
        internal static IDisposable OwnInstallation(string root)
        {
            string path = UpdatePaths.Child(root, "logs/updates/install.lock"); UpdatePaths.MakeDirectory(Path.GetDirectoryName(path));
            try { return new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None); }
            catch (IOException ex) { throw new InvalidOperationException("此目录已有程序更新或恢复正在进行，请等待完成。", ex); }
        }
        public static string GetInstallBlockReason(string root) { return UpdateProcesses.BlockReason(UpdatePaths.Root(root)); }
        static void RequireIndependentWorker(string root)
        {
            if (String.Equals(UpdateProcesses.Image(Process.GetCurrentProcess().Id), UpdatePaths.Child(root, "app/bin/GPW.Client.exe"), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("请交接独立更新器并退出启动器后再替换程序。");
        }
        public static string PrepareHandoff(string root, VerifiedUpdate update, int parentPid, bool reopen)
        {
            root = UpdatePaths.Root(root); if (update == null) throw new ArgumentNullException("update");
            var verified = UpdateClient.VerifyCached(root, update.Directory, null);
            return Prepare(root, verified.Directory, "install", parentPid, reopen);
        }
        public static string PrepareRollbackHandoff(string root, int parentPid, bool reopen)
        {
            root = UpdatePaths.Root(root); FindPrevious(root);
            return Prepare(root, "", "rollback", parentPid, reopen);
        }
        public static bool NeedsRecovery(string root)
        {
            root = UpdatePaths.Root(root); string transactions = TransactionRoot(root); if (!Directory.Exists(transactions)) return false;
            foreach (string directory in Directory.GetDirectories(transactions))
            {
                UpdatePaths.NoLinks(directory); if (!File.Exists(JournalPath(directory))) continue;
                string status = ReadJournal(root, directory).Status;
                if (status != "completed" && status != "rolled-back" && status != "user-rolled-back") return true;
            }
            return false;
        }
        public static string PrepareRecoveryHandoff(string root, int parentPid, bool reopen)
        {
            root = UpdatePaths.Root(root); if (!NeedsRecovery(root)) throw new InvalidOperationException("没有待恢复的程序更新。");
            return Prepare(root, "", "recover", parentPid, reopen);
        }
        public static bool HasPrevious(string root)
        { try { return FindPrevious(UpdatePaths.Root(root)) != null; } catch (InvalidOperationException) { return false; } }
        static string Prepare(string root, string cache, string operation, int parentPid, bool reopen)
        {
            if (parentPid != Process.GetCurrentProcess().Id) throw new InvalidDataException("更新交接必须来自当前启动器进程。");
            using (var parent = Process.GetProcessById(parentPid))
            {
                string image = UpdateProcesses.Image(parentPid); if (image.Length == 0) throw new IOException("无法确认当前启动器身份。");
                string directory = UpdatePaths.Child(root, "logs/updates/jobs/" + Guid.NewGuid().ToString("N").Substring(0, 12)); UpdatePaths.MakeDirectory(directory);
                string updater = UpdatePaths.Child(root, "updater/TFD.Updater.exe"), worker = Path.Combine(directory, "TFD.Updater.exe");
                if (!File.Exists(updater)) throw new FileNotFoundException("独立更新器尚未安装，不能交接更新。");
                // Run an owned copy: neither the launcher nor the updater replaces itself in use.
                using (var input = new FileStream(updater, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (var output = new FileStream(worker, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { input.CopyTo(output); output.Flush(true); }
                string sourceHash = UpdatePaths.Hash(updater), copiedHash = UpdatePaths.Hash(worker);
                if (sourceHash != copiedHash) throw new IOException("独立更新器复制校验失败。");
                var plan = new UpdatePlan { Root = root, Cache = cache, Operation = operation, ParentPid = parentPid,
                    ParentCreatedUtcTicks = parent.StartTime.ToUniversalTime().Ticks, ParentImage = image, WorkerSha256 = copiedHash, Reopen = reopen };
                string path = Path.Combine(directory, "plan.json"); UpdatePaths.AtomicText(path, UpdateTrust.Json.Serialize(plan)); return path;
            }
        }
        public static void StartUpdater(string root, string planPath, bool headless = false)
        {
            UpdatePlan plan = ReadPlan(root, planPath); string worker = Path.Combine(Path.GetDirectoryName(planPath), "TFD.Updater.exe");
            if (UpdatePaths.Hash(worker) != plan.WorkerSha256) throw new InvalidDataException("独立更新器已发生变化，未启动。");
            Process.Start(new ProcessStartInfo(worker, "--plan \"" + planPath + "\"" + (headless ? " --headless" : "")) { UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(worker), CreateNoWindow = headless });
        }
        internal static UpdatePlan ReadPlan(string root, string path)
        {
            root = UpdatePaths.Root(root); path = Path.GetFullPath(path); UpdatePaths.NoLinks(path);
            string jobs = UpdatePaths.Child(root, "logs/updates/jobs");
            if (Path.GetFileName(path) != "plan.json" || !String.Equals(Path.GetDirectoryName(Path.GetDirectoryName(path)), jobs, StringComparison.OrdinalIgnoreCase) || new FileInfo(path).Length > 65536)
                throw new InvalidDataException("更新交接路径无效。");
            var plan = UpdateTrust.Json.Deserialize<UpdatePlan>(File.ReadAllText(path, Encoding.UTF8));
            if (plan == null || plan.Schema != "tfd.update-handoff.v1" || !String.Equals(plan.Root, root, StringComparison.OrdinalIgnoreCase)
                || (plan.Operation != "install" && plan.Operation != "rollback" && plan.Operation != "recover") || plan.ParentPid <= 0 || plan.ParentCreatedUtcTicks <= 0 || !UpdatePaths.IsHash(plan.WorkerSha256))
                throw new InvalidDataException("更新交接记录不完整。");
            return plan;
        }
        public static void ExecutePlan(string planPath, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            // Only the root is read before containment validation; no package-supplied code executes.
            UpdatePaths.NoLinks(planPath); if (new FileInfo(planPath).Length > 65536) throw new InvalidDataException("更新交接记录过大。");
            var first = UpdateTrust.Json.Deserialize<UpdatePlan>(File.ReadAllText(planPath, Encoding.UTF8));
            if (first == null) throw new InvalidDataException("更新交接记录无效。");
            UpdatePlan plan = ReadPlan(first.Root, planPath);
            string worker = Path.Combine(Path.GetDirectoryName(planPath), "TFD.Updater.exe");
            if (UpdatePaths.Hash(worker) != plan.WorkerSha256 || !String.Equals(UpdateProcesses.Image(Process.GetCurrentProcess().Id), worker, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("必须由本次交接的独立更新器安装。");
            UpdateProcesses.WaitParent(plan.ParentPid, plan.ParentCreatedUtcTicks, plan.ParentImage, progress, cancellation);
            UpdateProcesses.WaitIdle(plan.Root, progress, cancellation);
            if (plan.Operation == "rollback") RollbackPrevious(plan.Root, progress);
            else if (plan.Operation == "recover") RecoverBeforeLaunch(plan.Root, progress);
            else Install(UpdateClient.VerifyCached(plan.Root, plan.Cache, progress), plan.Root, progress, cancellation);
            UpdatePaths.AtomicText(Path.Combine(Path.GetDirectoryName(planPath), "result.json"), UpdateTrust.Json.Serialize(new { state = "completed", operation = plan.Operation, gameStarted = false, programsOnly = true }));
            if (plan.Reopen)
            {
                string launcher = UpdatePaths.Child(plan.Root, "app/bin/GPW.Client.exe");
                if (!File.Exists(launcher)) throw new FileNotFoundException("程序安装完成，但启动器文件不存在，未重开。");
                Process.Start(new ProcessStartInfo(launcher) { WorkingDirectory = plan.Root, UseShellExecute = false });
            }
        }
        static string TransactionRoot(string root) { return UpdatePaths.Child(root, "logs/updates/transactions"); }
        static string JournalPath(string directory) { return Path.Combine(directory, "journal.json"); }
        static void WriteJournal(string directory, ProgramJournal journal) { UpdatePaths.AtomicText(JournalPath(directory), UpdateTrust.Json.Serialize(journal)); }
        static ProgramJournal ReadJournal(string root, string directory)
        {
            UpdatePaths.NoLinks(directory); string path = JournalPath(directory);
            if (!String.Equals(Path.GetDirectoryName(directory), TransactionRoot(root), StringComparison.OrdinalIgnoreCase) || new FileInfo(path).Length > UpdateTrust.EnvelopeLimit) throw new InvalidDataException("程序恢复记录路径或大小无效。");
            var journal = UpdateTrust.Json.Deserialize<ProgramJournal>(File.ReadAllText(path, Encoding.UTF8));
            if (journal == null || journal.Schema != "tfd.program-transaction.v1" || journal.Id != Path.GetFileName(directory) || !String.Equals(journal.Root, root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("程序恢复记录归属无效。");
            var manifest = UpdateTrust.Verify(Convert.FromBase64String(journal.Envelope), UpdateSettings.Load(root));
            if (manifest.IsIndex || manifest.Files.Count != journal.Files.Count || manifest.Version != journal.Version || manifest.Build != journal.Build) throw new InvalidDataException("程序恢复记录与签名发布不一致。");
            for (int i = 0; i < journal.Files.Count; i++)
            {
                var row = journal.Files[i]; var declared = manifest.Files[i];
                if (row.Relative != declared.Path || row.NewSha256 != declared.Sha256 || row.NewSize != declared.Size || row.Backup != "b" + i.ToString("D4") + ".old" || row.Staged != "p" + i.ToString("D4") + ".new"
                    || (row.Existed && (!UpdatePaths.IsHash(row.BeforeSha256) || (row.BeforeSha256 != declared.Sha256 && !declared.PreviousSha256.Contains(row.BeforeSha256))))
                    || (!row.Existed && (!declared.AllowMissing || row.BeforeSha256 != "")) || row.Changed != (!row.Existed || row.BeforeSha256 != row.NewSha256))
                    throw new InvalidDataException("程序恢复文件映射未通过签名约束。");
            }
            return journal;
        }
        public static void RecoverBeforeLaunch(string root, IProgress<UpdateProgress> progress)
        {
            root = UpdatePaths.Root(root); string transactions = TransactionRoot(root); if (!Directory.Exists(transactions)) return;
            if (NeedsRecovery(root) && String.Equals(UpdateProcesses.Image(Process.GetCurrentProcess().Id), UpdatePaths.Child(root, "app/bin/GPW.Client.exe"), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("启动器须先交接独立更新器并退出，再恢复程序；不能覆盖正在运行的自己。");
            using (OwnInstallation(root)) RecoverUnderLock(root, progress);
        }
        static void RecoverUnderLock(string root, IProgress<UpdateProgress> progress)
        {
            string transactions = TransactionRoot(root); if (!Directory.Exists(transactions)) return;
            foreach (string directory in Directory.GetDirectories(transactions).OrderBy(x => x, StringComparer.Ordinal))
            {
                UpdatePaths.NoLinks(directory); if (!File.Exists(JournalPath(directory))) continue;
                var journal = ReadJournal(root, directory);
                if (journal.Status == "completed" || journal.Status == "rolled-back" || journal.Status == "user-rolled-back") continue;
                string blocked = GetInstallBlockReason(root); if (blocked.Length != 0) throw new InvalidOperationException(blocked + " 上次程序更新尚待恢复。");
                UpdatePaths.Report(progress, "Recovering", "检测到未完成的程序更新，正在恢复上一版程序；存档不回滚。");
                Restore(root, directory, journal, progress);
            }
        }
        static string FindPrevious(string root)
        {
            string transactions = TransactionRoot(root); if (!Directory.Exists(transactions)) throw new InvalidOperationException("尚无可回退的上一版程序。");
            string chosen = null, time = "";
            foreach (string directory in Directory.GetDirectories(transactions))
            {
                UpdatePaths.NoLinks(directory); if (!File.Exists(JournalPath(directory))) continue;
                var journal = ReadJournal(root, directory);
                if (journal.Files.Any(x => x.Changed) && (journal.Status == "completed" || journal.Status == "user-rolled-back") && String.CompareOrdinal(journal.CreatedUtc, time) > 0) { chosen = directory; time = journal.CreatedUtc; }
            }
            if (chosen == null || ReadJournal(root, chosen).Status != "completed") throw new InvalidOperationException("尚无可回退的上一版程序。"); return chosen;
        }
        public static void RollbackPrevious(string root, IProgress<UpdateProgress> progress)
        {
            root = UpdatePaths.Root(root);
            RequireIndependentWorker(root);
            using (OwnInstallation(root))
            {
            RecoverUnderLock(root, progress);
            string blocked = GetInstallBlockReason(root); if (blocked.Length != 0) throw new InvalidOperationException(blocked);
            string directory = FindPrevious(root); var journal = ReadJournal(root, directory);
            UpdatePaths.Report(progress, "Recovering", "正在回退上一版程序；账号、存档、配置与缓存保持原位。");
            Restore(root, directory, journal, progress);
            journal.Status = "user-rolled-back"; WriteJournal(directory, journal);
            UpdatePaths.Report(progress, "Completed", "上一版程序已恢复，个人数据未回滚。", 100);
            }
        }
        static ProgramJournal KnownInstalledPrograms(string root, List<ProgramRow> current)
        {
            string transactions = TransactionRoot(root); if (!Directory.Exists(transactions)) return null;
            ProgramJournal chosen = null;
            foreach (string directory in Directory.GetDirectories(transactions).OrderByDescending(x => x, StringComparer.Ordinal))
            {
                UpdatePaths.NoLinks(directory); if (!File.Exists(JournalPath(directory))) continue;
                var journal = ReadJournal(root, directory); if (journal.Status != "completed") continue;
                var manifest = UpdateTrust.Verify(Convert.FromBase64String(journal.Envelope), UpdateSettings.Load(root));
                var files = manifest.Files.ToDictionary(x => x.Path, StringComparer.OrdinalIgnoreCase);
                // A signed single file does not authorize a mixed installation.
                // Require the complete current program roster, bytes and sizes.
                if (files.Count != current.Count || current.Any(x => !x.Existed || !files.ContainsKey(x.Relative))) continue;
                if (current.All(x => files[x.Relative].Path == x.Relative && files[x.Relative].Sha256 == x.BeforeSha256 && files[x.Relative].Size == x.BeforeSize)
                    && (chosen == null || String.CompareOrdinal(journal.CreatedUtc, chosen.CreatedUtc) > 0)) chosen = journal;
            }
            return chosen;
        }
        static void ReturnToSignedStable(VerifiedUpdate verified, string root, string directory, ProgramJournal current,
            List<FileStream> held, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            if (verified.Manifest.Channel != "stable") throw new InvalidDataException("只有明确选择的已签名稳定版可使用程序回退来源。");
            var installed = UpdateTrust.Verify(Convert.FromBase64String(current.Envelope), UpdateSettings.Load(root));
            var targets = verified.Manifest.Files.ToDictionary(x => x.Path, StringComparer.OrdinalIgnoreCase);
            if (targets.Count != installed.Files.Count || installed.Files.Any(x => !targets.ContainsKey(x.Path) || targets[x.Path].Path != x.Path))
                throw new InvalidDataException("稳定版与当前已签名程序的完整文件集不一致，未安装。");
            // Keep the existing journal contract readable by the released 0.3.0
            // worker. Its signed current manifest must already authorize every
            // requested stable hash as a predecessor. No new trust or version
            // ordering rule is introduced, and unknown edits remain refused.
            foreach (var file in installed.Files)
                if (targets[file.Path].Sha256 != file.Sha256 && !file.PreviousSha256.Contains(targets[file.Path].Sha256))
                    throw new InvalidDataException("当前发布未声明该稳定版程序为兼容前版，未安装：" + file.Path);
            var journal = new ProgramJournal { Root = root, Id = Path.GetFileName(directory), Version = installed.Version, Build = installed.Build,
                CreatedUtc = DateTime.UtcNow.ToString("o"), Status = "prepared", Envelope = current.Envelope };
            for (int i = 0; i < installed.Files.Count; i++)
            {
                cancellation.ThrowIfCancellationRequested(); var file = installed.Files[i]; var target = targets[file.Path];
                var row = new ProgramRow { Relative = file.Path, BeforeSha256 = target.Sha256, BeforeSize = target.Size, Existed = true,
                    NewSha256 = file.Sha256, NewSize = file.Size, Changed = target.Sha256 != file.Sha256,
                    Backup = "b" + i.ToString("D4") + ".old", Staged = "p" + i.ToString("D4") + ".new" };
                journal.Files.Add(row); if (!row.Changed) continue;
                int sourceIndex = verified.Manifest.Files.IndexOf(target); string backup = Path.Combine(directory, row.Backup);
                using (var input = new FileStream(Path.Combine(verified.Directory, "p" + sourceIndex.ToString("D4") + ".new"), FileMode.Open, FileAccess.Read, FileShare.Read))
                using (var output = new FileStream(backup, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { input.CopyTo(output); output.Flush(true); }
                if (UpdatePaths.Hash(backup) != row.BeforeSha256 || new FileInfo(backup).Length != row.BeforeSize) throw new InvalidDataException("稳定版恢复文件校验失败。");
            }
            cancellation.ThrowIfCancellationRequested(); string blocked = GetInstallBlockReason(root); if (blocked.Length != 0) throw new InvalidOperationException(blocked);
            WriteJournal(directory, journal); // Durable before the first program replacement.
            // Consume that previous-program choice as well. If an old released
            // worker recovers an interrupted return, its "rolled-back" result
            // must not expose the already-consumed preview transaction again.
            current.Status = "user-rolled-back"; WriteJournal(Path.Combine(TransactionRoot(root), current.Id), current);
            foreach (var guard in held) guard.Dispose(); held.Clear();
            Restore(root, directory, journal, progress);
            journal.Status = "user-rolled-back"; WriteJournal(directory, journal);
            UpdatePaths.Report(progress, "Completed", "已安装所选稳定版程序；账号、存档、配置与缓存未回滚。", 100);
        }
        internal static void Install(VerifiedUpdate verified, string root, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            root = UpdatePaths.Root(root); verified = UpdateClient.VerifyCached(root, verified.Directory, progress);
            RequireIndependentWorker(root);
            using (OwnInstallation(root))
            {
            RecoverUnderLock(root, progress);
            string blocked = GetInstallBlockReason(root); if (blocked.Length != 0) throw new InvalidOperationException(blocked);
            string id = Guid.NewGuid().ToString("N").Substring(0, 12), directory = UpdatePaths.Child(root, "logs/updates/transactions/" + id); UpdatePaths.MakeDirectory(directory);
            var journal = new ProgramJournal { Root = root, Id = id, Version = verified.Manifest.Version, Build = verified.Manifest.Build,
                CreatedUtc = DateTime.UtcNow.ToString("o"), Status = "prepared", Envelope = Convert.ToBase64String(verified.Manifest.SignedEnvelope) };
            var held = new List<FileStream>(); bool prepared = false; string unknown = null;
            try
            {
                for (int i = 0; i < verified.Manifest.Files.Count; i++)
                {
                    cancellation.ThrowIfCancellationRequested(); var file = verified.Manifest.Files[i]; string target = UpdatePaths.Child(root, file.Path);
                    bool exists = File.Exists(target); string before = ""; long beforeSize = 0;
                    if (exists)
                    {
                        var guard = new FileStream(target, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete); held.Add(guard); beforeSize = guard.Length;
                        using (var sha = SHA256.Create()) before = UpdatePaths.Hex(sha.ComputeHash(guard));
                        if (before != file.Sha256 && !file.PreviousSha256.Contains(before) && unknown == null) unknown = file.Path;
                    }
                    else if (!file.AllowMissing) throw new InvalidDataException("必要的原程序文件缺失，未安装：" + file.Path);
                    var row = new ProgramRow { Relative = file.Path, BeforeSha256 = before, BeforeSize = beforeSize, Existed = exists,
                        NewSha256 = file.Sha256, NewSize = file.Size, Changed = !exists || before != file.Sha256, Backup = "b" + i.ToString("D4") + ".old", Staged = "p" + i.ToString("D4") + ".new" };
                    journal.Files.Add(row);
                }
                if (unknown != null)
                {
                    var known = verified.Manifest.Channel == "stable" ? KnownInstalledPrograms(root, journal.Files) : null;
                    if (known == null) throw new InvalidDataException("已安装程序含未知改动，更新未覆盖：" + unknown);
                    ReturnToSignedStable(verified, root, directory, known, held, progress, cancellation); return;
                }
                for (int i = 0; i < journal.Files.Count; i++)
                {
                    cancellation.ThrowIfCancellationRequested(); var row = journal.Files[i]; var file = verified.Manifest.Files[i];
                    string staged = Path.Combine(directory, row.Staged);
                    if (row.Changed)
                    {
                        using (var input = new FileStream(Path.Combine(verified.Directory, "p" + i.ToString("D4") + ".new"), FileMode.Open, FileAccess.Read, FileShare.Read))
                        using (var output = new FileStream(staged, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { input.CopyTo(output); output.Flush(true); }
                        if (UpdatePaths.Hash(staged) != file.Sha256 || new FileInfo(staged).Length != file.Size) throw new InvalidDataException("安装暂存文件校验失败。");
                    }
                }
                if (!journal.Files.Any(x => x.Changed)) { Directory.Delete(directory); UpdatePaths.Report(progress, "Completed", "程序已经是目标版本；保留原有上一版程序，不重复安装。", 100); return; }
                blocked = GetInstallBlockReason(root); if (blocked.Length != 0) throw new InvalidOperationException(blocked);
                // Durable actual-row mapping exists before the very first replacement.
                WriteJournal(directory, journal); prepared = true; int count = 0;
                foreach (var row in journal.Files)
                {
                    cancellation.ThrowIfCancellationRequested(); if (!row.Changed) continue;
                    string target = UpdatePaths.Child(root, row.Relative); UpdatePaths.MakeDirectory(Path.GetDirectoryName(target));
                    if (row.Existed && (!File.Exists(target) || UpdatePaths.Hash(target) != row.BeforeSha256)) throw new IOException("安装前原程序发生变化，已停止替换。");
                    if (!row.Existed && File.Exists(target)) throw new IOException("安装前目标路径被其它文件占用。");
                    if (row.Existed) File.Replace(Path.Combine(directory, row.Staged), target, Path.Combine(directory, row.Backup));
                    else File.Move(Path.Combine(directory, row.Staged), target);
                    journal.Status = "installing"; WriteJournal(directory, journal);
                    UpdatePaths.Report(progress, "Installing", "正在安装程序文件，个人数据目录保持原位。", (++count) * 100 / journal.Files.Count);
#if UPDATE_TESTS
                    if (FixtureAfterReplace != null) FixtureAfterReplace(count);
#endif
                }
                foreach (var row in journal.Files) if (UpdatePaths.Hash(UpdatePaths.Child(root, row.Relative)) != row.NewSha256) throw new IOException("安装完成校验失败。");
                journal.Status = "completed"; WriteJournal(directory, journal);
                UpdatePaths.Report(progress, "Completed", "程序更新完成；保留上一版程序及恢复记录。", 100);
            }
            catch
            {
                // Read guards refer to the renamed backups after File.Replace.
                // Release before rollback, or Windows can deny our own restore.
                foreach (var guard in held) guard.Dispose(); held.Clear();
                if (prepared) Restore(root, directory, journal, progress);
                throw;
            }
            finally { foreach (var guard in held) guard.Dispose(); }
            }
        }
#if UPDATE_TESTS
        internal static Action<int> FixtureAfterReplace;
        internal static Action<int> FixtureAfterRestore;
#endif
        static void Restore(string root, string directory, ProgramJournal journal, IProgress<UpdateProgress> progress)
        {
            try
            {
                // Validate every restore before mutating the first file.
                foreach (var row in journal.Files.Where(x => x.Changed))
                {
                    string target = UpdatePaths.Child(root, row.Relative), backup = Path.Combine(directory, row.Backup);
                    string current = File.Exists(target) ? UpdatePaths.Hash(target) : "";
                    if (row.Existed)
                    {
                        if (current == row.BeforeSha256) continue;
                        if (current != row.NewSha256 || !File.Exists(backup) || UpdatePaths.Hash(backup) != row.BeforeSha256) throw new IOException("程序恢复遇到未知文件或备份缺失；保留恢复记录，未回滚数据。");
                    }
                    else if (current != "" && current != row.NewSha256) throw new IOException("新增程序路径已被未知文件改动，不能自动回退。");
                }
#if UPDATE_TESTS
                int restored = 0;
#endif
                foreach (var row in journal.Files.Where(x => x.Changed).Reverse())
                {
                    string target = UpdatePaths.Child(root, row.Relative), backup = Path.Combine(directory, row.Backup);
                    if (row.Existed)
                    {
                        if (UpdatePaths.Hash(target) == row.BeforeSha256) continue;
                        if (UpdatePaths.Hash(backup) != row.BeforeSha256 || UpdatePaths.Hash(target) != row.NewSha256) throw new IOException("恢复前程序发生变化。");
                        File.Replace(backup, target, null);
                    }
                    else if (File.Exists(target)) { if (UpdatePaths.Hash(target) != row.NewSha256) throw new IOException("恢复前新增文件发生变化。"); File.Delete(target); }
#if UPDATE_TESTS
                    if (FixtureAfterRestore != null) FixtureAfterRestore(++restored);
#endif
                }
                foreach (var row in journal.Files)
                {
                    string target = UpdatePaths.Child(root, row.Relative);
                    if ((row.Existed && (!File.Exists(target) || UpdatePaths.Hash(target) != row.BeforeSha256)) || (!row.Existed && File.Exists(target))) throw new IOException("上一版程序恢复不完整。");
                }
                journal.Status = "rolled-back"; WriteJournal(directory, journal);
                UpdatePaths.Report(progress, "Recovering", "已恢复全部旧程序文件，个人数据未回滚。", 100);
            }
            catch { journal.Status = "recovery-required"; WriteJournal(directory, journal); throw; }
        }
    }
}
