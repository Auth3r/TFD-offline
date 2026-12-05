using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Reflection;
using Gpw.Updates;

static class UpdateFixture
{
    static string suite, worker, oldClient;
    static readonly List<object> results = new List<object>();
    static int failures;
    sealed class BrokenObserver : IProgress<UpdateProgress> { public void Report(UpdateProgress value) { throw new IOException("synthetic observation failure"); } }
    static string Self { get { return Process.GetCurrentProcess().MainModule.FileName; } }
    static void Assert(bool okay, string message) { if (!okay) throw new Exception(message); }
    static string BytesHash(byte[] data) { using (var sha = SHA256.Create()) return UpdatePaths.Hex(sha.ComputeHash(data)); }
    static void Write(string path, byte[] data) { Directory.CreateDirectory(Path.GetDirectoryName(path)); File.WriteAllBytes(path, data); }
    static void Text(string path, string value) { Write(path, Encoding.UTF8.GetBytes(value)); }
    static string[] Programs = { "app/bin/GPW.Client.exe", "legacy_import.py", "backend/fixture_update.py", "updater/TFD.Updater.exe", "README.md", "NOTICE.md" };
    static string[] Sentinels = { "data/launcher/characters.sqlite3", "data/client/773919/accounts/fixture/Saved/Config/GameUserSettings.ini", "data/client/773919/shaders.cache", "config/runtime.local.xml", "config/update.local.xml", "logs/existing-user.txt" };
    static Dictionary<string, string> Personal(string root)
    { return Sentinels.ToDictionary(p => p, p => { string f = Path.Combine(root, p); return UpdatePaths.Hash(f) + ":" + File.GetLastWriteTimeUtc(f).Ticks; }); }
    static void PersonalUnchanged(string root, Dictionary<string, string> before)
    { var after = Personal(root); Assert(before.All(x => after[x.Key] == x.Value), "Personal sentinel hash/mtime changed"); }
    static string Fresh(string name, RSACryptoServiceProvider signer)
    {
        string root = Path.Combine(suite, name); Directory.CreateDirectory(root);
        Text(Path.Combine(root, Programs[0]), "synthetic old frontend; not executed");
        Text(Path.Combine(root, Programs[1]), "# old synthetic importer\n");
        Text(Path.Combine(root, Programs[2]), "# old synthetic backend\n");
        Write(Path.Combine(root, Programs[3]), File.ReadAllBytes(worker));
        Text(Path.Combine(root, Programs[4]), "Old fixture README; may be edited locally.\n");
        Text(Path.Combine(root, Programs[5]), "Old fixture distribution notice.\n");
        Text(Path.Combine(root, Sentinels[0]), "synthetic bytes only, not a real user database");
        Text(Path.Combine(root, Sentinels[1]), "[Fixture]\nResolutionSizeX=1376\nWindowedMode=1\n");
        Text(Path.Combine(root, Sentinels[2]), "retain shader cache");
        Text(Path.Combine(root, Sentinels[3]), "<OfflineRuntimeSettings><ClientExecutable>harmless-not-running.exe</ClientExecutable></OfflineRuntimeSettings>");
        Text(Path.Combine(root, Sentinels[5]), "retain user log");
        var settings = new UpdateSettings { AllowLoopbackHttpForFixture = true };
        settings.TrustedKeys.Add("private-fixture", signer.ToXmlString(false)); settings.Save(root);
        return root;
    }
    static Dictionary<string, object> Metadata(string schema, string version = "0.3.1", string channel = "stable")
    {
        return new Dictionary<string, object> { { "schema", schema }, { "version", version }, { "build", "20261201.2" }, { "channel", channel },
            { "steam_build", "26892955" }, { "client_version", ReleaseIdentity.ClientRevision }, { "client_sha256", ReleaseIdentity.ClientSha256 },
            { "notes", "Private synthetic release" }, { "test_focus", "Signature/download/transaction/data preservation" }, { "known_issues", "Not a public release or gameplay test" },
            { "required_updater_version", ReleaseIdentity.UpdaterVersion }, { "data_compatibility", "tfd773919-schema23" },
            { "minimum_data_schema", 23 }, { "maximum_data_schema", 23 }, { "requires_migration", false } };
    }
    static byte[] Sign(Dictionary<string, object> payload, RSACryptoServiceProvider key)
    {
        byte[] bytes = Encoding.UTF8.GetBytes(UpdateTrust.Json.Serialize(payload));
        return Encoding.UTF8.GetBytes(UpdateTrust.Json.Serialize(new { schema = "tfd.signed-update.v1", key_id = "private-fixture",
            payload = Convert.ToBase64String(bytes), signature = Convert.ToBase64String(key.SignData(bytes, CryptoConfig.MapNameToOID("SHA256"))) }));
    }
    sealed class Package
    { internal string Path; internal byte[] Envelope; internal Dictionary<string, byte[]> NewFiles; internal Dictionary<string, object> Payload; }
    static Package MakePackage(string root, RSACryptoServiceProvider signer, string suffix = "valid", string injected = null, bool incompatible = false, bool corruptFile = false, string version = "0.3.1", string channel = "stable", bool versioned = false)
    {
        var files = new Dictionary<string, byte[]> { { Programs[0], File.ReadAllBytes(Self) }, { Programs[1], Encoding.UTF8.GetBytes("# new synthetic importer\n") },
            { Programs[2], Encoding.UTF8.GetBytes("# new synthetic backend\n") }, { Programs[3], File.ReadAllBytes(worker) },
            { Programs[4], Encoding.UTF8.GetBytes("New signed fixture README.\n") }, { Programs[5], Encoding.UTF8.GetBytes("New signed fixture notice.\n") } };
        if (versioned)
        {
            files[Programs[0]] = files[Programs[0]].Concat(Encoding.ASCII.GetBytes("fixture-program-version:" + version)).ToArray();
            files[Programs[1]] = Encoding.UTF8.GetBytes("# synthetic importer " + version + "\n");
            files[Programs[2]] = Encoding.UTF8.GetBytes("# synthetic backend " + version + "\n");
        }
        var payload = Metadata("tfd.program-update.v1", version, channel); if (incompatible) payload["requires_migration"] = true;
        payload["files"] = Programs.Select(p => (object)new Dictionary<string, object> { { "path", p }, { "size", files[p].Length }, { "sha256", BytesHash(files[p]) },
            { "previous_sha256", new[] { UpdatePaths.Hash(Path.Combine(root, p)) } }, { "allow_missing", false } }).ToArray();
        byte[] envelope = Sign(payload, signer); string path = Path.Combine(root, "input-" + suffix + ".zip");
        using (var zip = ZipFile.Open(path, ZipArchiveMode.Create))
        {
            using (var output = zip.CreateEntry("update.manifest.json").Open()) output.Write(envelope, 0, envelope.Length);
            foreach (var pair in files) using (var output = zip.CreateEntry(pair.Key).Open())
            { byte[] data = (byte[])pair.Value.Clone(); if (corruptFile && pair.Key == Programs[1]) data[0] ^= 1; output.Write(data, 0, data.Length); }
            if (injected != null) using (var output = zip.CreateEntry(injected).Open()) { byte[] data = Encoding.UTF8.GetBytes("unsigned injected bytes"); output.Write(data, 0, data.Length); }
        }
        return new Package { Path = path, Envelope = envelope, NewFiles = files, Payload = payload };
    }
    static Package Variant(Package source, RSACryptoServiceProvider signer, string suffix, string omit, bool extra, bool noPredecessors = false, string extraPath = "backend/fixture_extra.py")
    {
        var payload = UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(UpdateTrust.Json.Serialize(source.Payload)));
        var files = source.NewFiles.Where(x => x.Key != omit).ToDictionary(x => x.Key, x => x.Value);
        var declarations = UpdateTrust.Array(payload, "files").Select(UpdateTrust.Object).Where(x => UpdateTrust.Text(x, "path") != omit).Cast<object>().ToList();
        if (noPredecessors) foreach (object row in declarations) UpdateTrust.Object(row)["previous_sha256"] = new string[0];
        if (extra)
        {
            string name = extraPath; byte[] data = Encoding.UTF8.GetBytes("# signed unexpected roster member\n"); files.Add(name, data);
            declarations.Add(new Dictionary<string, object> { { "path", name }, { "size", data.Length }, { "sha256", BytesHash(data) }, { "previous_sha256", new string[0] }, { "allow_missing", true } });
        }
        payload["files"] = declarations.ToArray(); byte[] envelope = Sign(payload, signer);
        string path = source.Path + "." + suffix + ".zip";
        using (var zip = ZipFile.Open(path, ZipArchiveMode.Create))
        {
            using (var output = zip.CreateEntry("update.manifest.json").Open()) output.Write(envelope, 0, envelope.Length);
            foreach (var file in files) using (var output = zip.CreateEntry(file.Key).Open()) output.Write(file.Value, 0, file.Value.Length);
        }
        return new Package { Path = path, Envelope = envelope, NewFiles = files, Payload = payload };
    }
    static Tuple<Package, Package> StablePreview(string root, RSACryptoServiceProvider signer)
    {
        var stable = MakePackage(root, signer, "stable-030", null, false, false, "0.3.0", "stable", true);
        UpdateInstaller.Install(Import(root, stable), root, null, CancellationToken.None);
        var preview = MakePackage(root, signer, "preview-031", null, false, false, "0.3.1-preview.1", "test", true);
        UpdateInstaller.Install(Import(root, preview), root, null, CancellationToken.None);
        return Tuple.Create(stable, preview);
    }
    static object OldCore(string type, string method, params object[] args)
    { return Assembly.LoadFile(oldClient).GetType("Gpw.Updates." + type, true).GetMethod(method, BindingFlags.Public | BindingFlags.Static).Invoke(null, args); }
    static void OldCanRead(string root, bool pending)
    { Assert((bool)OldCore("UpdateInstaller", "NeedsRecovery", root) == pending, "Released stable recovery reader disagrees"); }
    static void OldRefusesV2(string root)
    {
        bool refused = false;
        try { OldCore("UpdateInstaller", "NeedsRecovery", root); }
        catch (TargetInvocationException error) { refused = error.InnerException is InvalidDataException; }
        Assert(refused, "Released stable must explicitly reject an in-flight v2 journal");
    }
    static string[] Journals(string root)
    { return new[] { "transactions", "transactions-v2" }.Select(p => Path.Combine(root, "logs/updates/" + p)).Where(Directory.Exists).SelectMany(p => Directory.GetFiles(p, "journal.json", SearchOption.AllDirectories)).ToArray(); }
    static void OldImport(string root, Package package)
    {
        var assembly = Assembly.LoadFile(oldClient); var settings = OldCore("UpdateSettings", "Load", root);
        var type = assembly.GetType("Gpw.Updates.UpdateClient", true); var client = Activator.CreateInstance(type, new[] { (object)root, settings });
        var task = (Task)type.GetMethod("ImportLocalAsync").Invoke(client, new object[] { package.Path, null, CancellationToken.None }); task.GetAwaiter().GetResult();
        var verified = task.GetType().GetProperty("Result").GetValue(task, null); var manifest = verified.GetType().GetProperty("Manifest").GetValue(verified, null);
        Assert((string)manifest.GetType().GetProperty("Version").GetValue(manifest, null) == "0.3.1-preview.1", "Released stable could not verify future preview metadata");
    }
    static void IsNew(string root, Package package)
    { foreach (var file in package.NewFiles) Assert(UpdatePaths.Hash(Path.Combine(root, file.Key)) == BytesHash(file.Value), "New program mismatch " + file.Key); }
    static string PresentHash(string path) { return File.Exists(path) ? UpdatePaths.Hash(path) : ""; }
    static Dictionary<string, string> Old(string root) { return Programs.ToDictionary(p => p, p => PresentHash(Path.Combine(root, p))); }
    static void IsOld(string root, Dictionary<string, string> before)
    { Assert(before.All(x => PresentHash(Path.Combine(root, x.Key)) == x.Value), "Old program or original absence not fully restored"); }
    static VerifiedUpdate Import(string root, Package package)
    { return new UpdateClient(root, UpdateSettings.Load(root)).ImportLocalAsync(package.Path, null, CancellationToken.None).GetAwaiter().GetResult(); }
    static void Case(string name, Action action)
    {
        try { action(); results.Add(new { name = name, passed = true }); Console.WriteLine("PASS " + name); }
        catch (Exception error) { failures++; results.Add(new { name = name, passed = false, error = error.ToString() }); Console.WriteLine("FAIL " + name + ": " + error.Message); }
    }
    static void Rejected(Action action)
    { bool rejected = false; try { action(); } catch (Exception) { rejected = true; } Assert(rejected, "Bad update was accepted"); }
    static Process Child(string arguments)
    { return Process.Start(new ProcessStartInfo(Self, arguments) { UseShellExecute = false, CreateNoWindow = true }); }
    static string Q(string value) { return "\"" + value + "\""; }
    static void WaitFile(string path, int milliseconds)
    { var clock = Stopwatch.StartNew(); while (!File.Exists(path) && clock.ElapsedMilliseconds < milliseconds) Thread.Sleep(50); Assert(File.Exists(path), "Timed out waiting " + Path.GetFileName(path)); }
    sealed class GitHubReleaseFixture
    { internal Dictionary<string, object> Row, Index; internal Package Package; internal string IndexCdn, PackageCdn, IndexRoute, PackageRoute; }
    static GitHubReleaseFixture AddGitHubRelease(string root, FixtureHttp server, RSACryptoServiceProvider signer, long id, string version, bool prerelease, bool draft = false, bool versioned = false)
    {
        string channel = prerelease ? "test" : "stable", tag = "v" + version, prefix = "/fixture/repository/releases/download/" + tag + "/";
        var package = MakePackage(root, signer, version, null, false, false, version, channel, versioned);
        var index = Metadata("tfd.update-index.v1", version, channel); index["package_url"] = server.Url.TrimEnd('/') + prefix + UpdateDefaults.PackageAssetName;
        index["package_size"] = new FileInfo(package.Path).Length; index["package_sha256"] = UpdatePaths.Hash(package.Path); index["release_manifest_sha256"] = BytesHash(package.Envelope);
        byte[] signed = Sign(index, signer); string indexCdn = "/cdn/" + tag + "/index", packageCdn = "/cdn/" + tag + "/program";
        string indexRoute = prefix + UpdateDefaults.IndexAssetName, packageRoute = prefix + UpdateDefaults.PackageAssetName;
        server.Redirects[indexRoute] = server.Url.TrimEnd('/') + indexCdn; server.Redirects[packageRoute] = server.Url.TrimEnd('/') + packageCdn;
        server.Routes[indexCdn] = signed; server.Routes[packageCdn] = File.ReadAllBytes(package.Path);
        object[] assets = { new Dictionary<string, object> { { "id", id * 10 }, { "name", UpdateDefaults.IndexAssetName }, { "state", "uploaded" }, { "size", signed.Length }, { "browser_download_url", server.Url.TrimEnd('/') + indexRoute } },
            new Dictionary<string, object> { { "id", id * 10 + 1 }, { "name", UpdateDefaults.PackageAssetName }, { "state", "uploaded" }, { "size", new FileInfo(package.Path).Length }, { "browser_download_url", index["package_url"] }, { "digest", "sha256:" + UpdatePaths.Hash(package.Path) } } };
        return new GitHubReleaseFixture { Row = new Dictionary<string, object> { { "id", id }, { "draft", draft }, { "prerelease", prerelease }, { "tag_name", tag }, { "published_at", new DateTime(2026, 12, 1, 0, 0, 0, DateTimeKind.Utc).AddSeconds(id).ToString("o") }, { "assets", assets } },
            Index = index, Package = package, IndexCdn = indexCdn, PackageCdn = packageCdn, IndexRoute = indexRoute, PackageRoute = packageRoute };
    }
    static UpdateSettings GitHubSettings(string root, FixtureHttp server)
    {
        var settings = UpdateSettings.Load(root); settings.GitHubRepository = "fixture/repository"; settings.GitHubApiBaseForFixture = server.Url;
        settings.StableManifestUrl = ""; settings.TestManifestUrl = ""; return settings;
    }
    static string FeedRoute { get { return "/repos/fixture/repository/releases?per_page=100&page=1"; } }
    static void Releases(FixtureHttp server, params GitHubReleaseFixture[] releases)
    { server.Routes[FeedRoute] = Encoding.UTF8.GetBytes(UpdateTrust.Json.Serialize(releases.Select(x => (object)x.Row).ToArray())); }
    static void ResignIndex(FixtureHttp server, GitHubReleaseFixture release, RSACryptoServiceProvider signer)
    { byte[] signed = Sign(release.Index, signer); server.Routes[release.IndexCdn] = signed; ((Dictionary<string, object>)((object[])release.Row["assets"])[0])["size"] = signed.Length; }

    [STAThread] static int Main(string[] args)
    { try { return Run(args); } catch (Exception error) { Console.Error.WriteLine(error); return 11; } }
    static int Run(string[] args)
    {
        if (String.Equals(Path.GetFileName(Self), "GPW.Client.exe", StringComparison.OrdinalIgnoreCase))
        {
            string root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "../.."));
            if (UpdateInstaller.NeedsRecovery(root))
            {
                string plan = UpdateInstaller.PrepareRecoveryHandoff(root, Process.GetCurrentProcess().Id, true);
                Text(Path.Combine(root, "logs/updates/recovery-plan.txt"), plan); UpdateInstaller.StartUpdater(root, plan, true); return 0;
            }
            Text(Path.Combine(root, "logs/reopened-fixture.txt"), "Synthetic launcher reopened; no game"); return 0;
        }
        if (args.Length != 0 && args[0] == "--hold")
        { Text(args[2], "ready"); var deadline = DateTime.UtcNow.AddMinutes(2); while (!File.Exists(args[1]) && DateTime.UtcNow < deadline) Thread.Sleep(50); return 0; }
        if (args.Length != 0 && args[0] == "--hold-install-lock")
        { using (UpdateInstaller.OwnInstallation(args[1])) { Text(args[3], "ready"); var deadline = DateTime.UtcNow.AddMinutes(2); while (!File.Exists(args[2]) && DateTime.UtcNow < deadline) Thread.Sleep(50); } return 0; }
        if (args.Length != 0 && args[0] == "--interrupt")
        { UpdateInstaller.FixtureAfterReplace = count => { if (count == 2) Environment.Exit(17); }; UpdateInstaller.Install(UpdateClient.VerifyCached(args[1], args[2], null), args[1], null, CancellationToken.None); return 3; }
        if (args.Length != 0 && args[0] == "--interrupt-return")
        { UpdateInstaller.FixtureAfterReplace = count => { if (count == 1) Environment.Exit(19); }; UpdateInstaller.Install(UpdateClient.VerifyCached(args[1], args[2], null), args[1], null, CancellationToken.None); return 3; }
        if (args.Length != 0 && args[0] == "--interrupt-rollback")
        { UpdateInstaller.FixtureAfterRestore = count => { if (count == 1) Environment.Exit(19); }; UpdateInstaller.RollbackPrevious(args[1], null); return 3; }
        if (args.Length != 0 && args[0] == "--handoff")
        {
            string plan = UpdateInstaller.PrepareHandoff(args[1], UpdateClient.VerifyCached(args[1], args[2], null), Process.GetCurrentProcess().Id, true);
            Text(Path.Combine(args[1], "logs/updates/fixture-plan.txt"), plan); UpdateInstaller.StartUpdater(args[1], plan, true); return 0;
        }
        if (args.Length != 2 && args.Length != 3) return 2;
        suite = Path.GetFullPath(args[0]); worker = Path.GetFullPath(args[1]);
        oldClient = args.Length == 3 ? Path.GetFullPath(args[2]) : "";
        if (oldClient.Length != 0) Assert(FileVersionInfo.GetVersionInfo(oldClient).FileVersion == "0.3.0.5", "Expected the released stable0.3.0 assembly");
        string owned = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "runs"));
        Assert(suite.StartsWith(owned + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase), "Fixture must remain in owned QA runs"); Directory.CreateDirectory(suite);
        using (var signer = new RSACryptoServiceProvider(2048))
        {
            signer.PersistKeyInCsp = false;
            Case("default-github-stable-trust-anchor-and-explicit-offline", () => {
                string root = Path.Combine(suite, "defaults"); Directory.CreateDirectory(root); var settings = UpdateSettings.Load(root);
                Assert(settings.Channel == "stable" && !settings.AutoCheck && settings.GitHubRepository == UpdateDefaults.GitHubRepository && settings.StableManifestUrl == "", "Wrong configured default");
                Assert(settings.ManifestUrl("stable").StartsWith("https://api.github.com/repos/" + UpdateDefaults.GitHubRepository + "/releases", StringComparison.Ordinal), "GitHub default not active");
                Assert(settings.TrustedKeys.ContainsKey(UpdateDefaults.PublisherKeyId) && UpdateTrust.PublicKey(settings.TrustedKeys[UpdateDefaults.PublisherKeyId]).Modulus.Length == 384, "RSA3072 production anchor missing");
                settings.GitHubRepository = ""; // Explicit offline config; no public request from fixture.
                Rejected(() => new UpdateClient(root, settings).CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult());
            });
            Case("single-local-zip-install-repeat-real-rollback-personal-unchanged", () => {
                string root = Fresh("中文 空格 本地", signer); var personal = Personal(root); var old = Old(root); var package = MakePackage(root, signer);
                var verified = Import(root, package); UpdateInstaller.Install(verified, root, new BrokenObserver(), CancellationToken.None); IsNew(root, package); PersonalUnchanged(root, personal);
                Assert(UpdateInstaller.HasPrevious(root), "Previous program missing");
                UpdateInstaller.Install(verified, root, null, CancellationToken.None); // no-op must not consume previous.
                Assert(Journals(root).Length == 1, "No-op created another completed transaction");
                UpdateInstaller.RollbackPrevious(root, null); IsOld(root, old); PersonalUnchanged(root, personal); Assert(!UpdateInstaller.HasPrevious(root), "Rollback exposed unbounded older history");
                if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("stable-channel-can-download-older-stable-after-preview-with-complete-signed-cohort", () => {
                string root = Fresh("stable-preview-stable", signer); var personal = Personal(root);
                using (var server = new FixtureHttp())
                {
                    var stable = AddGitHubRelease(root, server, signer, 1, "0.3.0", false, false, true);
                    UpdateInstaller.Install(Import(root, stable.Package), root, null, CancellationToken.None);
                    var preview = AddGitHubRelease(root, server, signer, 2, "0.3.1-preview.1", true, false, true); Releases(server, stable, preview);
                    var client = new UpdateClient(root, GitHubSettings(root, server));
                    var next = client.CheckAsync("test", null, CancellationToken.None).GetAwaiter().GetResult(); Assert(next.Version == "0.3.1-preview.1", "Preview channel missing");
                    if (oldClient.Length != 0) OldImport(root, preview.Package);
                    UpdateInstaller.Install(client.DownloadAsync(next, null, CancellationToken.None).GetAwaiter().GetResult(), root, null, CancellationToken.None); IsNew(root, preview.Package);
                    var back = client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult(); Assert(back.Version == "0.3.0", "Stable selection incorrectly filtered as older");
                    UpdateInstaller.Install(client.DownloadAsync(back, null, CancellationToken.None).GetAwaiter().GetResult(), root, null, CancellationToken.None); IsNew(root, stable.Package);
                    Assert(!UpdateInstaller.NeedsRecovery(root) && UpdateInstaller.HasPrevious(root), "Signed downgrade did not preserve the previous program");
                    if (oldClient.Length != 0) { OldCanRead(root, false); Assert(!(bool)OldCore("UpdateInstaller", "HasPrevious", root), "Archived v2 journals leaked into the old reader"); }
                    UpdateInstaller.RollbackPrevious(root, null); IsNew(root, preview.Package);
                }
                PersonalUnchanged(root, personal);
            });
            Case("trusted-target-roster-evolution-and-unknown-old-programs-backup-exactly", () => {
                string root = Fresh("roster-and-local-edits", signer); var personal = Personal(root); var package = MakePackage(root, signer);
                foreach (var target in new[] { Variant(package, signer, "omit", Programs[1], false), Variant(package, signer, "extra", null, true) })
                {
                    var before = Old(root); UpdateInstaller.Install(Import(root, target), root, null, CancellationToken.None); IsNew(root, target);
                    if (!target.NewFiles.ContainsKey(Programs[1])) Assert(UpdatePaths.Hash(Path.Combine(root, Programs[1])) == before[Programs[1]], "Unlisted program was changed");
                    UpdateInstaller.RollbackPrevious(root, null); IsOld(root, before);
                    Assert(!File.Exists(Path.Combine(root, "backend/fixture_extra.py")), "New target path survived rollback to its original absence");
                }
                foreach (string relative in Programs)
                {
                    string path = Path.Combine(root, relative); byte[] saved = File.ReadAllBytes(path); Write(path, saved.Concat(new byte[] { 17 }).ToArray()); var before = Old(root);
                    UpdateInstaller.Install(Import(root, package), root, null, CancellationToken.None); IsNew(root, package);
                    UpdateInstaller.RollbackPrevious(root, null); IsOld(root, before); Write(path, saved);
                }
                PersonalUnchanged(root, personal); Assert(!UpdateInstaller.NeedsRecovery(root), "Completed backups still need recovery");
                if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("signed-target-needs-no-old-hash-and-restores-missing-required-files-and-documents", () => {
                string root = Fresh("no-predecessor-documents", signer); var personal = Personal(root);
                var target = Variant(MakePackage(root, signer), signer, "no-history", null, false, true);
                foreach (var raw in UpdateTrust.Array(target.Payload, "files"))
                { var row = UpdateTrust.Object(raw); Assert(UpdateTrust.Array(row, "previous_sha256").Length == 0 && !UpdateTrust.Boolean(row, "allow_missing"), "Fixture must not authorize old hashes or missing files"); }
                Text(Path.Combine(root, "README.md"), "Member's locally edited README\n"); File.Delete(Path.Combine(root, "NOTICE.md")); File.Delete(Path.Combine(root, Programs[1]));
                var before = Old(root); UpdateInstaller.Install(Import(root, target), root, null, CancellationToken.None); IsNew(root, target);
                UpdateInstaller.RollbackPrevious(root, null); IsOld(root, before);
                Assert(File.ReadAllText(Path.Combine(root, "README.md")) == "Member's locally edited README\n" && !File.Exists(Path.Combine(root, "NOTICE.md")) && !File.Exists(Path.Combine(root, Programs[1])), "Rollback lost the actual old document or an original absence");
                PersonalUnchanged(root, personal); if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("interrupted-signed-downgrade-v2-restores-the-previous-preview", () => {
                string root = Fresh("stable-return-interrupted", signer); var personal = Personal(root); var pair = StablePreview(root, signer); var verified = Import(root, pair.Item1);
                using (var child = Child("--interrupt-return " + Q(root) + " " + Q(verified.Directory))) Assert(child.WaitForExit(10000) && child.ExitCode == 19, "Return interruption did not happen after a real replacement");
                Assert(UpdateInstaller.NeedsRecovery(root), "Pending downgrade journal missing");
                Assert(Programs.Any(p => UpdatePaths.Hash(Path.Combine(root, p)) != BytesHash(pair.Item1.NewFiles[p])) && Programs.Any(p => UpdatePaths.Hash(Path.Combine(root, p)) != BytesHash(pair.Item2.NewFiles[p])), "Expected mixed intermediate program files");
                if (oldClient.Length != 0) OldRefusesV2(root);
                UpdateInstaller.RecoverBeforeLaunch(root, null);
                IsNew(root, pair.Item2); PersonalUnchanged(root, personal); Assert(!UpdateInstaller.NeedsRecovery(root), "Downgrade recovery remains pending");
                if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("controlled-http-signed-index-download-install-same-chain", () => {
                string root = Fresh("online", signer); var personal = Personal(root); var package = MakePackage(root, signer);
                using (var server = new FixtureHttp())
                {
                    server.Routes["/program.zip"] = File.ReadAllBytes(package.Path);
                    var index = Metadata("tfd.update-index.v1"); index["package_url"] = server.Url + "program.zip"; index["package_size"] = new FileInfo(package.Path).Length;
                    index["package_sha256"] = UpdatePaths.Hash(package.Path); index["release_manifest_sha256"] = BytesHash(package.Envelope); server.Routes["/index.json"] = Sign(index, signer);
                    var settings = UpdateSettings.Load(root); settings.StableManifestUrl = server.Url + "index.json"; // trusted fixture override, not persisted personal config.
                    var client = new UpdateClient(root, settings); var release = client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult();
                    var verified = client.DownloadAsync(release, null, CancellationToken.None).GetAwaiter().GetResult(); UpdateInstaller.Install(verified, root, null, CancellationToken.None);
                    IsNew(root, package); PersonalUnchanged(root, personal); Assert(server.Requests.Contains("/index.json") && server.Requests.Contains("/program.zip"), "No real HTTP chain");
                }
            });
            Case("wrong-signature-and-unconfigured-key-rejected", () => {
                string root = Fresh("wrong-signature", signer); var old = Old(root); var personal = Personal(root);
                using (var other = new RSACryptoServiceProvider(2048)) { other.PersistKeyInCsp = false; var package = MakePackage(root, other); Rejected(() => Import(root, package)); }
                var proper = MakePackage(root, signer, "proper"); var noKey = new UpdateSettings();
                Rejected(() => new UpdateClient(root, noKey).ImportLocalAsync(proper.Path, null, CancellationToken.None).GetAwaiter().GetResult()); IsOld(root, old); PersonalUnchanged(root, personal);
                var privateConfig = UpdateSettings.Load(root); privateConfig.TrustedKeys["private-fixture"] = signer.ToXmlString(true);
                Rejected(() => privateConfig.Save(root)); PersonalUnchanged(root, personal);
            });
            Case("unsigned-injection-escape-and-incompatible-data-rejected", () => {
                string root = Fresh("unsafe", signer); var old = Old(root); var personal = Personal(root);
                foreach (string path in new[] { "data/accounts/injected.sqlite3", "../escape.py" }) { var package = MakePackage(root, signer, Guid.NewGuid().ToString("N"), path); Rejected(() => Import(root, package)); }
                var signedBase = MakePackage(root, signer, "signed-private-path-base");
                foreach (string path in new[] { "data/accounts/injected.sqlite3", "config/runtime.local.xml" })
                { var package = Variant(signedBase, signer, Guid.NewGuid().ToString("N"), null, true, false, path); Rejected(() => Import(root, package)); }
                var wrong = MakePackage(root, signer, "migration", null, true); Rejected(() => Import(root, wrong)); IsOld(root, old); PersonalUnchanged(root, personal);
                var corrupt = MakePackage(root, signer, "file-hash", null, false, true); Rejected(() => Import(root, corrupt)); IsOld(root, old); PersonalUnchanged(root, personal);
                Assert(!File.Exists(Path.Combine(root, "escape.py")), "Escaped ZIP wrote a file");
            });
            Case("truncated-download-and-http-or-redirect-rejected", () => {
                string root = Fresh("truncated", signer); var old = Old(root); var personal = Personal(root); var package = MakePackage(root, signer);
                using (var server = new FixtureHttp())
                {
                    server.Routes["/truncated.zip"] = File.ReadAllBytes(package.Path); server.Truncate = "/truncated.zip";
                    var index = Metadata("tfd.update-index.v1"); index["package_url"] = server.Url + "truncated.zip"; index["package_size"] = new FileInfo(package.Path).Length;
                    index["package_sha256"] = UpdatePaths.Hash(package.Path); index["release_manifest_sha256"] = BytesHash(package.Envelope); server.Routes["/index.json"] = Sign(index, signer);
                    var settings = UpdateSettings.Load(root); settings.StableManifestUrl = server.Url + "index.json"; var client = new UpdateClient(root, settings);
                    var release = client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult(); Rejected(() => client.DownloadAsync(release, null, CancellationToken.None).GetAwaiter().GetResult());
                    settings.AllowLoopbackHttpForFixture = false; Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult()); settings.AllowLoopbackHttpForFixture = true;
                    settings.StableManifestUrl = server.Url + "redirect"; Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult());
                    Assert(!server.Requests.Contains("/redirect-target"), "Redirect was followed");
                }
                IsOld(root, old); PersonalUnchanged(root, personal);
            });
            Case("archive-symlink-and-real-directory-junction-refused", () => {
                string root = Fresh("links", signer); var personal = Personal(root); var old = Old(root); var package = MakePackage(root, signer);
                using (var archive = ZipFile.Open(package.Path, ZipArchiveMode.Update)) archive.GetEntry(Programs[2]).ExternalAttributes = unchecked((int)0xA1FF0000);
                Rejected(() => Import(root, package)); IsOld(root, old);
                var normal = MakePackage(root, signer, "no-link"); var verified = Import(root, normal);
                string original = Path.Combine(root, "backend"), retained = Path.Combine(root, "backend-original"), outside = Path.Combine(suite, "junction-destination");
                Assert(original.StartsWith(suite + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) && outside.StartsWith(suite + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase), "Synthetic junction paths escaped fixture");
                Directory.Move(original, retained); Directory.CreateDirectory(outside); Write(Path.Combine(outside, "fixture_update.py"), File.ReadAllBytes(Path.Combine(retained, "fixture_update.py")));
                string outsideHash = UpdatePaths.Hash(Path.Combine(outside, "fixture_update.py"));
                using (var link = Process.Start(new ProcessStartInfo("cmd.exe", "/c mklink /J " + Q(original) + " " + Q(outside)) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true }))
                    Assert(link.WaitForExit(5000) && link.ExitCode == 0, "Could not construct owned Windows junction fixture");
                Rejected(() => UpdateInstaller.Install(verified, root, null, CancellationToken.None));
                Assert(UpdatePaths.Hash(Path.Combine(outside, "fixture_update.py")) == outsideHash, "Junction target was modified"); PersonalUnchanged(root, personal);
            });
            Case("injected-install-failure-atomic-full-rollback", () => {
                string root = Fresh("failure", signer); var personal = Personal(root); var old = Old(root); var verified = Import(root, MakePackage(root, signer));
                try { UpdateInstaller.FixtureAfterReplace = count => { if (count == 2) throw new IOException("synthetic injected replacement failure"); }; Rejected(() => UpdateInstaller.Install(verified, root, null, CancellationToken.None)); }
                finally { UpdateInstaller.FixtureAfterReplace = null; }
                IsOld(root, old); PersonalUnchanged(root, personal);
                string journal = Journals(root).Single(); Assert(File.ReadAllText(journal).Contains("rolled-back"), "Rollback receipt absent");
            });
            Case("actual-process-interruption-startup-recovery", () => {
                string root = Fresh("interruption", signer); var personal = Personal(root); var old = Old(root); var package = MakePackage(root, signer); var verified = Import(root, package);
                using (var child = Child("--interrupt " + Q(root) + " " + Q(verified.Directory))) { Assert(child.WaitForExit(10000) && child.ExitCode == 17, "Interruption helper did not exit as specified"); }
                Assert(Programs.Any(p => UpdatePaths.Hash(Path.Combine(root, p)) != old[p]), "No real replacement occurred before interruption");
                if (oldClient.Length != 0) OldRefusesV2(root);
                UpdateInstaller.RecoverBeforeLaunch(root, null); IsOld(root, old); PersonalUnchanged(root, personal);
                if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("actual-interrupted-v2-rollback-recovers-before-archiving", () => {
                string root = Fresh("rollback-interrupted", signer); var personal = Personal(root); var old = Old(root); var target = MakePackage(root, signer);
                UpdateInstaller.Install(Import(root, target), root, null, CancellationToken.None);
                using (var child = Child("--interrupt-rollback " + Q(root))) Assert(child.WaitForExit(10000) && child.ExitCode == 19, "Rollback did not stop after a real restored file");
                Assert(UpdateInstaller.NeedsRecovery(root), "Interrupted rollback lost its pending journal");
                if (oldClient.Length != 0) OldRefusesV2(root);
                UpdateInstaller.RecoverBeforeLaunch(root, null); IsOld(root, old); PersonalUnchanged(root, personal);
                Assert(!UpdateInstaller.NeedsRecovery(root), "Rollback recovery remains pending"); if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("legacy-v1-pending-keeps-signed-before-constraints-and-new-reader-recovery", () => {
                string root = Fresh("legacy-v1-recovery", signer); var personal = Personal(root); var old = Old(root); var target = MakePackage(root, signer); var verified = Import(root, target);
                using (var child = Child("--interrupt " + Q(root) + " " + Q(verified.Directory))) Assert(child.WaitForExit(10000) && child.ExitCode == 17, "Legacy setup did not make a real partial install");
                string path = Directory.GetFiles(Path.Combine(root, "logs/updates/transactions"), "journal.json", SearchOption.AllDirectories).Single();
                // Construct a synthetic prior-v1 record only where every old hash
                // already has the signed predecessor authorization v1 requires.
                var journal = UpdateTrust.Json.Deserialize<ProgramJournal>(File.ReadAllText(path)); journal.Schema = "tfd.program-transaction.v1";
                Text(path, UpdateTrust.Json.Serialize(journal)); if (oldClient.Length != 0) OldCanRead(root, true);
                string valid = File.ReadAllText(path); var mixed = Old(root); journal.Files[0].BeforeSha256 = new string('0', 64); Text(path, UpdateTrust.Json.Serialize(journal));
                Rejected(() => UpdateInstaller.RecoverBeforeLaunch(root, null)); IsOld(root, mixed); PersonalUnchanged(root, personal);
                Text(path, valid); UpdateInstaller.RecoverBeforeLaunch(root, null); IsOld(root, old); PersonalUnchanged(root, personal);
                Assert(!UpdateInstaller.NeedsRecovery(root), "Legacy-v1 recovery remains pending"); if (oldClient.Length != 0) OldCanRead(root, false);
            });
            Case("exclusive-transaction-lock-still-refused", () => {
                string root = Fresh("exclusive", signer); var personal = Personal(root); var package = MakePackage(root, signer); var verified = Import(root, package);
                var old = Old(root); string stop = Path.Combine(root, "lock.stop"), ready = Path.Combine(root, "lock.ready");
                using (var child = Child("--hold-install-lock " + Q(root) + " " + Q(stop) + " " + Q(ready)))
                { try { WaitFile(ready, 5000); Rejected(() => UpdateInstaller.Install(verified, root, null, CancellationToken.None)); IsOld(root, old); } finally { Text(stop, "owned stop"); Assert(child.WaitForExit(5000), "Owned lock helper failed to stop itself"); } }
                PersonalUnchanged(root, personal);
            });
            Case("running-synthetic-frontend-handoff-before-restoring-own-image", () => {
                string root = Fresh("frontend-recovery", signer);
                // Both old/new frontend are harmless real managed PEs; overlay
                // bytes make their hashes differ without changing entry code.
                Write(Path.Combine(root, Programs[0]), File.ReadAllBytes(Self).Concat(Encoding.ASCII.GetBytes("old-fixture-overlay")).ToArray());
                var personal = Personal(root); var old = Old(root); var package = MakePackage(root, signer); var verified = Import(root, package);
                using (var child = Child("--interrupt " + Q(root) + " " + Q(verified.Directory))) Assert(child.WaitForExit(10000) && child.ExitCode == 17, "Interruption fixture failed");
                using (var frontend = Process.Start(new ProcessStartInfo(Path.Combine(root, Programs[0])) { UseShellExecute = false, CreateNoWindow = true }))
                    Assert(frontend.WaitForExit(10000) && frontend.ExitCode == 0, "Running frontend did not hand off recovery and exit");
                WaitFile(Path.Combine(root, "logs/reopened-fixture.txt"), 20000); IsOld(root, old); PersonalUnchanged(root, personal);
                Assert(!UpdateInstaller.NeedsRecovery(root), "Recovery still pending after independent worker");
            });
            Case("real-owned-updater-parent-exit-host-wait-install-reopen", () => {
                string root = Fresh("worker-wait", signer); var personal = Personal(root); var old = Old(root); var package = MakePackage(root, signer);
                string host = Path.Combine(root, "runtime/python.exe"); Write(host, File.ReadAllBytes(Self)); string stop = Path.Combine(root, "host.stop"), ready = Path.Combine(root, "host.ready");
                using (var active = Process.Start(new ProcessStartInfo(host, "--hold " + Q(stop) + " " + Q(ready)) { UseShellExecute = false, CreateNoWindow = true }))
                {
                    try
                    {
                        WaitFile(ready, 5000); var verified = Import(root, package); // download/import remains available with active service.
                        using (var parent = Child("--handoff " + Q(root) + " " + Q(verified.Directory))) Assert(parent.WaitForExit(10000) && parent.ExitCode == 0, "Handoff parent did not exit naturally");
                        string pointer = Path.Combine(root, "logs/updates/fixture-plan.txt"); WaitFile(pointer, 5000); string plan = File.ReadAllText(pointer), status = Path.Combine(Path.GetDirectoryName(plan), "status.json");
                        var deadline = Stopwatch.StartNew(); bool waiting = false;
                        while (deadline.ElapsedMilliseconds < 10000) { if (File.Exists(status) && File.ReadAllText(status).Contains("本地服务")) { waiting = true; break; } Thread.Sleep(100); }
                        Assert(waiting, "Updater did not wait for exact active host"); IsOld(root, old);
                        Text(stop, "owned normal stop"); Assert(active.WaitForExit(5000), "Owned harmless host failed to exit");
                        WaitFile(Path.Combine(Path.GetDirectoryName(plan), "result.json"), 20000); WaitFile(Path.Combine(root, "logs/reopened-fixture.txt"), 10000);
                        IsNew(root, package); PersonalUnchanged(root, personal);
                    }
                    finally { Text(stop, "owned normal stop"); active.WaitForExit(5000); }
                }
            });
            Case("github-two-channels-draft-filter-assets-302-signature-install", () => {
                string root = Fresh("github-channels", signer); var personal = Personal(root);
                using (var server = new FixtureHttp())
                {
                    var stable = AddGitHubRelease(root, server, signer, 1, "0.3.1", false);
                    var preview = AddGitHubRelease(root, server, signer, 2, "0.3.2-preview.1", true);
                    var draft = AddGitHubRelease(root, server, signer, 3, "9.0.0", false, true); Releases(server, draft, preview, stable);
                    var client = new UpdateClient(root, GitHubSettings(root, server));
                    var a = client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult(); Assert(a.Version == "0.3.1" && a.Channel == "stable", "Stable included prerelease/draft");
                    var b = client.CheckAsync("test", null, CancellationToken.None).GetAwaiter().GetResult(); Assert(b.Version == "0.3.2-preview.1" && b.Channel == "test", "Test did not choose published preview");
                    Releases(server, stable); var fallback = client.CheckAsync("test", null, CancellationToken.None).GetAwaiter().GetResult(); Assert(fallback.Channel == "stable", "Test cannot include stable fallback");
                    var verified = client.DownloadAsync(b, null, CancellationToken.None).GetAwaiter().GetResult(); UpdateInstaller.Install(verified, root, null, CancellationToken.None); IsNew(root, preview.Package);
                    Assert(!server.Requests.Contains(draft.IndexRoute) && server.Requests.Contains(preview.PackageCdn), "Draft downloaded or CDN not exercised");
                    Assert(server.Headers.All(x => !x.StartsWith("Authorization:", StringComparison.OrdinalIgnoreCase) && !x.StartsWith("Cookie:", StringComparison.OrdinalIgnoreCase)), "Credentials/cookie crossed requests");
                    Assert(server.Headers.Any(x => x.StartsWith("User-Agent: TFDLauncher/", StringComparison.OrdinalIgnoreCase)) && server.Headers.Any(x => x.StartsWith("X-GitHub-Api-Version:", StringComparison.OrdinalIgnoreCase)), "Missing official API request headers");
                }
                PersonalUnchanged(root, personal);
            });
            Case("github-wrong-assets-tag-channel-signature-rejected", () => {
                string root = Fresh("github-wrong", signer); var old = Old(root); var personal = Personal(root);
                using (var server = new FixtureHttp())
                {
                    var release = AddGitHubRelease(root, server, signer, 1, "0.3.1", false); var client = new UpdateClient(root, GitHubSettings(root, server));
                    var assets = (object[])release.Row["assets"]; release.Row["assets"] = assets.Concat(new[] { assets[0] }).ToArray(); Releases(server, release);
                    Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult()); release.Row["assets"] = assets;
                    release.Index["version"] = "7.0.0"; ResignIndex(server, release, signer); Releases(server, release); Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult());
                    release.Index["version"] = "0.3.1"; release.Index["channel"] = "test"; ResignIndex(server, release, signer); Releases(server, release); Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult());
                    release.Index["channel"] = "stable";
                    using (var other = new RSACryptoServiceProvider(2048)) { other.PersistKeyInCsp = false; ResignIndex(server, release, other); Releases(server, release); Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult()); }
                    ResignIndex(server, release, signer); ((Dictionary<string, object>)assets[1])["size"] = new FileInfo(release.Package.Path).Length + 1; Releases(server, release); Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult());
                    ((Dictionary<string, object>)assets[1])["size"] = new FileInfo(release.Package.Path).Length;
                    ((Dictionary<string, object>)assets[1])["browser_download_url"] = server.Url + "foreign/repository/releases/download/v0.3.1/program-update.zip"; Releases(server, release); Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult());
                }
                IsOld(root, old); PersonalUnchanged(root, personal);
            });
            Case("github-network-error-unsafe-redirect-and-package-hash-refused", () => {
                string root = Fresh("github-failure", signer); var personal = Personal(root); var old = Old(root);
                using (var server = new FixtureHttp())
                {
                    var release = AddGitHubRelease(root, server, signer, 1, "0.3.1", false); Releases(server, release); var client = new UpdateClient(root, GitHubSettings(root, server));
                    foreach (int status in new[] { 404, 403, 429 }) { server.Statuses[FeedRoute] = status; Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult()); }
                    server.Statuses.Remove(FeedRoute); string correctRedirect = server.Redirects[release.IndexRoute]; server.Redirects[release.IndexRoute] = "https://untrusted.invalid/index.json";
                    Rejected(() => client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult()); server.Redirects[release.IndexRoute] = correctRedirect;
                    var manifest = client.CheckAsync("stable", null, CancellationToken.None).GetAwaiter().GetResult(); byte[] damaged = (byte[])server.Routes[release.PackageCdn].Clone(); damaged[0] ^= 1; server.Routes[release.PackageCdn] = damaged;
                    Rejected(() => client.DownloadAsync(manifest, null, CancellationToken.None).GetAwaiter().GetResult());
                }
                IsOld(root, old); PersonalUnchanged(root, personal);
            });
            Case("github-exact-official-cdn-policy-and-pinned-key-conflict", () => {
                var settings = new UpdateSettings(); var initial = new Uri("https://github.com/" + UpdateDefaults.GitHubRepository + "/releases/download/v0.3.1/program-update.zip");
                UpdateHttp.Redirect(initial, initial, new Uri("https://release-assets.githubusercontent.com/github-production-release-asset/1/synthetic?expiry=fixture"), settings, UpdateRequestKind.GitHubAsset);
                foreach (string target in new[] { "http://release-assets.githubusercontent.com/github-production-release-asset/1/x", "https://release-assets.githubusercontent.com.evil.invalid/github-production-release-asset/1/x", "https://github.com/other/repository/releases/download/v0.3.1/program-update.zip", "https://release-assets.githubusercontent.com/unrelated/path" })
                    Rejected(() => UpdateHttp.Redirect(initial, initial, new Uri(target), settings, UpdateRequestKind.GitHubAsset));
                string root = Fresh("pinned-key", signer); var personal = Personal(root); var original = UpdateSettings.Load(root);
                original.TrustedKeys[UpdateDefaults.PublisherKeyId] = signer.ToXmlString(false); Rejected(() => original.Save(root)); PersonalUnchanged(root, personal);
            });
        }
        Text(Path.Combine(suite, "results.json"), UpdateTrust.Json.Serialize(new { passed = failures == 0, cases = results, tests = results.Count, failures = failures,
            realWindows = true, controlledLoopbackOnly = true, signingPrivateKeyPersisted = false, gameOrRealLauncherStarted = false, personalSentinelHashAndMtimeChecked = true,
            releasedStableAssemblyUsed = oldClient, releasedStableAssemblySha256 = oldClient.Length == 0 ? "" : UpdatePaths.Hash(oldClient) }));
        return failures == 0 ? 0 : 1;
    }
    sealed class FixtureHttp : IDisposable
    {
        readonly TcpListener listener = new TcpListener(IPAddress.Loopback, 0);
        readonly Thread thread;
        bool stopped;
        internal readonly Dictionary<string, byte[]> Routes = new Dictionary<string, byte[]>();
        internal readonly Dictionary<string, string> Redirects = new Dictionary<string, string>();
        internal readonly Dictionary<string, int> Statuses = new Dictionary<string, int>();
        internal readonly List<string> Requests = new List<string>();
        internal readonly List<string> Headers = new List<string>();
        internal string Truncate;
        internal string Url;
        internal FixtureHttp()
        {
            listener.Start(); Url = "http://127.0.0.1:" + ((IPEndPoint)listener.LocalEndpoint).Port + "/";
            thread = new Thread(Run) { IsBackground = true }; thread.Start();
        }
        void Run()
        {
            while (!stopped) try
            {
                using (var client = listener.AcceptTcpClient()) using (var stream = client.GetStream())
                {
                    var reader = new StreamReader(stream, Encoding.ASCII, false, 1024, true); string first = reader.ReadLine(); if (first == null) continue;
                    string route = first.Split(' ')[1]; Requests.Add(route); string line; while (!String.IsNullOrEmpty(line = reader.ReadLine())) { Headers.Add(line); }
                    string location; if (Redirects.TryGetValue(route, out location)) { byte[] redirect = Encoding.ASCII.GetBytes("HTTP/1.1 302 Found\r\nLocation: " + location + "\r\nSet-Cookie: must-not-follow=fixture\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); stream.Write(redirect, 0, redirect.Length); continue; }
                    if (route == "/redirect") { byte[] redirect = Encoding.ASCII.GetBytes("HTTP/1.1 302 Found\r\nLocation: " + Url + "redirect-target\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); stream.Write(redirect, 0, redirect.Length); continue; }
                    int status; if (Statuses.TryGetValue(route, out status)) { byte[] failure = Encoding.ASCII.GetBytes("HTTP/1.1 " + status + " Fixture\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); stream.Write(failure, 0, failure.Length); continue; }
                    byte[] bytes; if (!Routes.TryGetValue(route, out bytes)) bytes = new byte[0];
                    byte[] headers = Encoding.ASCII.GetBytes("HTTP/1.1 200 OK\r\nContent-Length: " + bytes.Length + "\r\nConnection: close\r\n\r\n"); stream.Write(headers, 0, headers.Length);
                    stream.Write(bytes, 0, route == Truncate ? bytes.Length / 2 : bytes.Length);
                }
            }
            catch (SocketException) { if (stopped) return; }
            catch (IOException) { }
        }
        public void Dispose() { stopped = true; listener.Stop(); thread.Join(3000); }
    }
}
