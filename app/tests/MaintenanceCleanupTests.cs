using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;

// Run only against a freshly built candidate and synthetic files below the temp-owned QA root.
// The real cleanup implementation and the real update lease/recovery reader run;
// the tests never supply replacement deletion, recovery, or locking functions.
internal static class MaintenanceCleanupTests
{
    private static readonly string OwnedQa = Path.Combine(Path.GetTempPath(), "TFD-Offline-OwnedQa") + Path.DirectorySeparatorChar;
    private static readonly DateTime Now = new DateTime(2026, 12, 4, 15, 0, 0, DateTimeKind.Utc);
    private static string suiteRoot;
    private static Assembly product;
    private static int checks;
    private static readonly List<object> rows = new List<object>();
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CreateHardLink(string name, string existing, IntPtr reserved);

    private sealed class Fixture
    {
        internal string Root, Data, Run, CurrentRun, Outside;
        internal List<string> Protected = new List<string>();
    }
    private static void Require(bool condition, string message)
    {
        checks++;
        if (!condition) throw new InvalidOperationException(message);
    }
    private static void Own(string path)
    {
        string full = Path.GetFullPath(path);
        if (!full.StartsWith(suiteRoot + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Test write escaped its newly owned QA directory.");
    }
    private static string Put(string path, string value, bool old)
    {
        Own(path); Directory.CreateDirectory(Path.GetDirectoryName(path));
        File.WriteAllText(path, value, new UTF8Encoding(false));
        File.SetLastWriteTimeUtc(path, old ? Now.AddDays(-4) : Now.AddMinutes(-1));
        return path;
    }
    private static Fixture New(string name)
    {
        string area = Path.Combine(suiteRoot, name);
        var f = new Fixture { Root = Path.Combine(area, "TFD Offline"), Outside = Path.Combine(area, "outside") };
        f.Data = Path.Combine(f.Root, "data/desktop");
        f.Run = Path.Combine(f.Root, "logs/runs/20261201-010101-001-offline-check-abcdef");
        f.CurrentRun = Path.Combine(f.Root, "logs/runs/20261204-220000-001-offline-current-fedcba");
        Put(Path.Combine(f.Root, "app/bin/GPW.Client.exe"), "synthetic-program-never-executed", false);
        Put(Path.Combine(f.Root, "config/runtime.local.xml"), "original-configuration-sentinel", false);
        Put(Path.Combine(f.Root, "data/launcher/launcher-accounts.sqlite3"), "private-account-sentinel", false);
        Put(Path.Combine(f.Root, "data/launcher/saves/player/characters.sqlite3"), "private-progress-sentinel", false);
        Put(Path.Combine(f.Data, "settings.xml"), "desktop-settings-sentinel", false);
        Put(Path.Combine(f.Data, "client.log"), "current-client-log-sentinel", false);
        Put(Path.Combine(f.CurrentRun, "host-console.txt"), "current-run-log-sentinel", false);
        f.Protected.Add(Path.Combine(f.Root, "data/launcher")); f.Protected.Add(f.CurrentRun);
        return f;
    }
    private static void Set(object value, string name, object fieldValue)
    {
        var flags = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        FieldInfo field = value.GetType().GetField(name, flags);
        if (field != null) { field.SetValue(value, fieldValue); return; }
        PropertyInfo property = value.GetType().GetProperty(name, flags);
        if (property == null) throw new InvalidOperationException("Missing cleanup option: " + name);
        property.SetValue(value, fieldValue, null);
    }
    private static object Get(object value, string name)
    {
        var flags = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        FieldInfo field = value.GetType().GetField(name, flags);
        if (field != null) return field.GetValue(value);
        PropertyInfo property = value.GetType().GetProperty(name, flags);
        if (property == null) throw new InvalidOperationException("Missing cleanup result: " + name);
        return property.GetValue(value, null);
    }
    private static object Clean(Fixture f, string prepared)
    {
        object options = Activator.CreateInstance(product.GetType("Gpw.Client.MaintenanceCleanupOptions", true), true);
        Set(options, "Root", f.Root); Set(options, "DesktopDataDirectory", f.Data);
        Set(options, "ProtectedPaths", f.Protected); Set(options, "PreparedUpdateDirectory", prepared ?? "");
        Set(options, "UtcNow", Now); Set(options, "MinimumTemporaryAge", TimeSpan.FromHours(24));
        Type engine = product.GetType("Gpw.Client.MaintenanceCleanup", true);
        try { return engine.GetMethod("Clean", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic).Invoke(null, new object[] { options }); }
        catch (TargetInvocationException error) { throw error.InnerException ?? error; }
    }
    private static Dictionary<string, string> Preserve(Fixture f)
    {
        var result = new Dictionary<string, string>();
        foreach (string path in new[] {
            "app/bin/GPW.Client.exe", "config/runtime.local.xml", "data/launcher/launcher-accounts.sqlite3",
            "data/launcher/saves/player/characters.sqlite3", "data/desktop/settings.xml", "data/desktop/client.log",
            "logs/runs/20261204-220000-001-offline-current-fedcba/host-console.txt" })
        {
            string full = Path.Combine(f.Root, path);
            result[full] = Convert.ToBase64String(File.ReadAllBytes(full)) + ":" + File.GetLastWriteTimeUtc(full).Ticks;
        }
        return result;
    }
    private static void Unchanged(Dictionary<string, string> before)
    {
        foreach (var row in before)
            Require(File.Exists(row.Key) && Convert.ToBase64String(File.ReadAllBytes(row.Key)) + ":" + File.GetLastWriteTimeUtc(row.Key).Ticks == row.Value,
                "A protected program/configuration/account/progress/current log changed: " + row.Key);
    }
    private static void EligibleAndRepeat()
    {
        Fixture f = New("eligible-and-repeat"); var before = Preserve(f);
        string log = Put(Path.Combine(f.Run, "host-console.txt"), "old-log", true);
        string native = Put(Path.Combine(f.Run, "client-native.log"), "native-log", true);
        string rotated = Put(Path.Combine(f.Data, "client.log.1"), "rotated-log", true);
        string temporary = Put(Path.Combine(f.Root, "data/client/773919/temp/old.tmp"), "old-temp", true);
        string fresh = Put(Path.Combine(f.Root, "data/client/773919/temp/fresh.tmp"), "fresh-temp", false);
        string saveTemporary = Put(Path.Combine(f.Root, "data/client/773919/temp/characters.sqlite3.tmp"), "save-temporary-sentinel", true);
        string settingsTemporary = Put(Path.Combine(f.Root, "data/client/773919/temp/settings.xml.tmp"), "settings-temporary-sentinel", true);
        string package = Put(Path.Combine(f.Root, "logs/updates/cache/012345abcdef/package.zip"), "expired-package", true);
        string member = Put(Path.Combine(f.Root, "logs/updates/cache/012345abcdef/p0001.new"), "expired-member", true);
        long expected = 0; foreach (string path in new[] { log, native, rotated, temporary, package, member }) expected += new FileInfo(path).Length;
        object result = Clean(f, "");
        foreach (string path in new[] { log, native, rotated, temporary, package, member }) Require(!File.Exists(path), "Eligible history/cache file remained.");
        Require(File.Exists(fresh), "A fresh atomic temporary file was removed.");
        Require(File.Exists(saveTemporary) && File.Exists(settingsTemporary), "A save/configuration temporary or recovery copy was treated as disposable data.");
        Require(Convert.ToInt64(Get(result, "Files")) == 6 && Convert.ToInt64(Get(result, "FreedBytes")) == expected, "Deleted-file count or logical byte total is inaccurate.");
        Unchanged(before); object second = Clean(f, "");
        Require(Convert.ToInt64(Get(second, "Files")) == 0 && Convert.ToInt64(Get(second, "FreedBytes")) == 0, "Repeated cleanup reported files that no longer exist.");
        Unchanged(before);
    }
    private static void PreparedAndUnknown()
    {
        Fixture f = New("prepared-and-unknown"); var before = Preserve(f);
        string prepared = Path.Combine(f.Root, "logs/updates/cache/aaaaaaaaaaaa");
        string retained = Put(Path.Combine(prepared, "p0000.new"), "prepared-target", true);
        string unknown = Put(Path.Combine(f.Root, "logs/updates/cache/bbbbbbbbbbbb/personal-notes.txt"), "unknown-user-file", true);
        string nonCache = Put(Path.Combine(f.Root, "logs/updates/cache/my-folder/package.zip"), "not-an-owned-cache", true);
        string other = Put(Path.Combine(f.Root, "logs/updates/cache/cccccccccccc/package.zip"), "expired-other", true);
        Clean(f, prepared);
        Require(File.Exists(retained) && File.Exists(unknown) && File.Exists(nonCache), "Prepared or unknown cache data was removed.");
        Require(!File.Exists(other), "An unreferenced recognized cache could not be cleared."); Unchanged(before);
    }
    private static void RunStorageAndSelectedSave()
    {
        Fixture f = New("run-storage-and-selected-save"); var before = Preserve(f);
        var keep = new List<string>();
        foreach (string path in new[] { "user/debug.log", "cache/debug.log", "Saved/debug.log", "Config/debug.log", "SaveGames/profile.sav", "profile/debug.log", "saves/debug.log", "accounts/debug.log", "licensing/debug.log", "themes/debug.log", "backgrounds/debug.log", "backups/debug.log", "characters.sqlite3", "configuration.ini" })
            keep.Add(Put(Path.Combine(f.Run, path), "private-storage-sentinel", true));
        keep.Add(Put(Path.Combine(f.Run, "disguised-database.log"), "SQLite format 3\0database-sentinel", true));
        string selected = Path.Combine(f.Root, "logs/runs/20261202-010101-001-offline-profile-123abc/selected-save");
        keep.Add(Put(Path.Combine(selected, "client.log"), "selected-save-log-is-protected", true)); f.Protected.Add(selected);
        string removable = Put(Path.Combine(f.Run, "diagnostic.log"), "old-diagnostic", true);
        Clean(f, "");
        foreach (string path in keep) Require(File.Exists(path), "Run client storage or a selected save was deleted: " + path);
        Require(!File.Exists(removable), "Ordinary diagnostic log was not cleared."); Unchanged(before);
    }
    private static void LockedAndReadOnly()
    {
        Fixture f = New("locked-and-readonly"); var before = Preserve(f);
        string locked = Put(Path.Combine(f.Run, "locked.log"), "locked-log", true);
        string readOnly = Put(Path.Combine(f.Run, "readonly.log"), "readonly-log", true);
        string ordinary = Put(Path.Combine(f.Run, "ordinary.log"), "ordinary-log", true);
        File.SetAttributes(readOnly, File.GetAttributes(readOnly) | FileAttributes.ReadOnly);
        object result;
        using (var held = new FileStream(locked, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) result = Clean(f, "");
        Require(File.Exists(locked) && File.Exists(readOnly), "An occupied or read-only file was forced away.");
        Require((File.GetAttributes(readOnly) & FileAttributes.ReadOnly) != 0, "Cleanup changed read-only attributes.");
        Require(!File.Exists(ordinary) && Convert.ToInt64(Get(result, "Skipped")) > 0, "Partial cleanup did not truthfully retain skipped files."); Unchanged(before);
    }
    private static void UpdateLease()
    {
        Fixture f = New("real-update-lease"); var before = Preserve(f);
        string cache = Put(Path.Combine(f.Root, "logs/updates/cache/dddddddddddd/package.zip"), "held-update-cache", true);
        string log = Put(Path.Combine(f.Run, "old.log"), "history-log", true);
        string lease = Put(Path.Combine(f.Root, "logs/updates/install.lock"), "", false);
        object result;
        using (var held = new FileStream(lease, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) result = Clean(f, "");
        Require(File.Exists(cache) && !File.Exists(log), "The real update lock did not isolate cache cleanup from independent history cleanup.");
        Require(Convert.ToBoolean(Get(result, "UpdateCacheSkipped")), "An occupied update cache was reported as fully cleaned."); Unchanged(before);
    }
    private static void PendingAndBrokenRecords()
    {
        Fixture f = New("pending-and-broken-records"); var before = Preserve(f);
        string cacheDirectory = Path.Combine(f.Root, "logs/updates/cache/eeeeeeeeeeee");
        string cache = Put(Path.Combine(cacheDirectory, "package.zip"), "pending-package", true);
        string backup = Put(Path.Combine(f.Root, "logs/updates/transactions/111111111111/program.old"), "rollback-backup", true);
        string job = Path.Combine(f.Root, "logs/updates/jobs/222222222222/plan.json");
        var plan = new Dictionary<string, object> { { "Schema", "tfd.update-handoff.v1" }, { "Root", f.Root }, { "Cache", cacheDirectory }, { "Operation", "install" }, { "ParentPid", Process.GetCurrentProcess().Id }, { "ParentCreatedUtcTicks", Process.GetCurrentProcess().StartTime.ToUniversalTime().Ticks }, { "ParentImage", Process.GetCurrentProcess().MainModule.FileName }, { "WorkerSha256", new string('a', 64) }, { "Reopen", false } };
        Put(job, new JavaScriptSerializer().Serialize(plan), true);
        Clean(f, ""); Require(File.Exists(cache) && File.Exists(job) && File.Exists(backup), "Pending handoff/cache/rollback data was removed.");
        Put(Path.Combine(f.Root, "logs/updates/transactions/111111111111/journal.json"), "not-a-valid-journal", true);
        string other = Put(Path.Combine(f.Root, "logs/updates/cache/ffffffffffff/package.zip"), "cache-with-unknown-recovery", true);
        string log = Put(Path.Combine(f.Run, "independent.log"), "independent-old-log", true);
        object result = Clean(f, "");
        Require(File.Exists(other) && File.Exists(backup) && File.Exists(job), "Unknown recovery state allowed cache or rollback removal.");
        Require(!File.Exists(log) && Convert.ToBoolean(Get(result, "UpdateCacheSkipped")), "Unknown update state unnecessarily prevented safe independent log cleanup."); Unchanged(before);
    }
    private static void LinksAndOutsideData()
    {
        Fixture f = New("links-and-outside-data"); var before = Preserve(f);
        string outside = Put(Path.Combine(f.Outside, "must-stay.log"), "outside-sentinel", true);
        string linkedDirectory = Path.Combine(f.Run, "linked"); Own(linkedDirectory); Directory.CreateDirectory(f.Run);
        var info = new ProcessStartInfo("cmd.exe", "/c mklink /J \"" + linkedDirectory + "\" \"" + f.Outside + "\"") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        using (var command = Process.Start(info)) { string output = command.StandardOutput.ReadToEnd() + command.StandardError.ReadToEnd(); command.WaitForExit(); Require(command.ExitCode == 0, "Unable to create the owned junction fixture: " + output); }
        string hardLink = Path.Combine(f.Run, "hardlink.log");
        Require(CreateHardLink(hardLink, outside, IntPtr.Zero), "Unable to create owned hard-link fixture.");
        string outsideDesktop = Put(Path.Combine(f.Outside, "client.log.1"), "outside-desktop-sentinel", true);
        f.Data = f.Outside;
        Clean(f, "");
        Require(File.ReadAllText(outside) == "outside-sentinel", "Cleanup followed a link or changed outside file data.");
        Require(File.Exists(linkedDirectory) || Directory.Exists(linkedDirectory), "The untraversed junction itself was removed.");
        Require(File.Exists(outsideDesktop), "An unrelated desktop-data directory outside the installation was cleaned."); Unchanged(before);
    }
    private static void Run(string name, Action action)
    {
        int before = checks; action(); rows.Add(new { name = name, passed = true, checks = checks - before });
    }
    private static int Main(string[] args)
    {
        if (args.Length != 2) return 2;
        suiteRoot = Path.GetFullPath(args[1]).TrimEnd(Path.DirectorySeparatorChar);
        if (!suiteRoot.StartsWith(OwnedQa, StringComparison.OrdinalIgnoreCase) || Directory.Exists(suiteRoot)) return 2;
        Directory.CreateDirectory(suiteRoot);
        var report = new Dictionary<string, object>();
        try
        {
            product = Assembly.LoadFrom(Path.GetFullPath(args[0]));
            Run("eligible files and idempotence", EligibleAndRepeat);
            Run("prepared cache and unknown files", PreparedAndUnknown);
            Run("client storage and nested selected save", RunStorageAndSelectedSave);
            Run("occupied and read-only files", LockedAndReadOnly);
            Run("real installer lease", UpdateLease);
            Run("pending handoff and real recovery-reader failure", PendingAndBrokenRecords);
            Run("junction, hard link and outside desktop", LinksAndOutsideData);
            report["passed"] = true;
        }
        catch (Exception error) { report["passed"] = false; report["error"] = error.ToString(); }
        report["checks"] = checks; report["cases"] = rows; report["root"] = suiteRoot;
        report["product"] = Path.GetFullPath(args[0]); report["game_started"] = false;
        report["original_database_accessed"] = false; report["replacement_filesystem_or_recovery_delegates"] = false;
        File.WriteAllText(Path.Combine(suiteRoot, "receipt.json"), new JavaScriptSerializer().Serialize(report), new UTF8Encoding(false));
        Console.WriteLine(new JavaScriptSerializer().Serialize(report));
        return (bool)report["passed"] ? 0 : 1;
    }
}
