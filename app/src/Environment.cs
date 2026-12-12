using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Threading;
using System.Xml;
using System.Xml.Serialization;
using System.Diagnostics;
using System.Text.RegularExpressions;
using Microsoft.Win32;

namespace Gpw.Client
{
    public sealed class RuntimeResolvedPaths
    {
        public string Core = RuntimePaths.Core, Facade = RuntimePaths.Facade, Client = RuntimePaths.Client,
            Runs = RuntimePaths.Runs, DesktopData = RuntimePaths.DesktopData, AccountDatabase = RuntimePaths.AccountDatabase;
    }
    public sealed class UnifiedRuntimeSettings
    {
        public string ClientExecutable = "", CoreExecutable = "", CoreSha256 = "", PythonExecutable = "", RunsDirectory = "logs/runs", AccountDatabase = "data/accounts/accounts.sqlite3", DesktopData = "data/desktop";
    }
    internal static class RuntimePaths
    {
        public static readonly string AppRoot = FindRoot();
        private static string FindRoot()
        {
            if (PythonBackendSettings.OfflineCandidate) return Path.GetDirectoryName(AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\'));
            for (DirectoryInfo dir = new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory); dir != null; dir = dir.Parent)
                if (File.Exists(Path.Combine(dir.FullName, "GPW.Client.csproj")) ||
                    (Directory.Exists(Path.Combine(dir.FullName, "services")) && Directory.Exists(Path.Combine(dir.FullName, "runtime")))) return dir.FullName;
            return AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        }
        public static string ProjectRoot { get { string root = Path.GetDirectoryName(AppRoot); if (PythonBackendSettings.OfflineCandidate && !String.Equals(root, PythonBackendSettings.DesktopRoot, StringComparison.OrdinalIgnoreCase)) throw new InvalidOperationException("离线桌面副本位置已改变，请从本轮独立目录打开。"); return root; } }
        private static string Config { get { return Path.Combine(ProjectRoot, "config", "runtime.local.xml"); } }
        private static string Template { get { return Path.Combine(ProjectRoot, "config", "runtime.example.xml"); } }
        public static bool HasLocalConfiguration { get { return File.Exists(Config); } }
        public static bool Unified { get { return !PythonBackendSettings.OfflineCandidate && File.Exists(Template); } }
        private static string Setting(string field, string fallback)
        {
            if (!Unified) return fallback;
            UnifiedRuntimeSettings settings = XmlDisk.Read<UnifiedRuntimeSettings>(HasLocalConfiguration ? Config : Template);
            string value = (string)typeof(UnifiedRuntimeSettings).GetField(field).GetValue(settings);
            if (String.IsNullOrWhiteSpace(value)) throw new InvalidDataException("统一配置缺少 " + field);
            return Path.IsPathRooted(value) ? value : Path.GetFullPath(Path.Combine(ProjectRoot, value));
        }
        public static string Resolve(string variable, string fallback)
        {
            string value = PythonBackendSettings.OfflineCandidate ? null : System.Environment.GetEnvironmentVariable(variable);
            if (String.IsNullOrWhiteSpace(value)) value = fallback;
            return SafePath.Local(Path.IsPathRooted(value) ? value : Path.GetFullPath(Path.Combine(Unified ? ProjectRoot : AppRoot, value)));
        }
        public static string Facade { get { return Resolve("GPW_FACADE_PATH", Unified ? Path.Combine(ProjectRoot, "core", "facade", "facade2.py") : Path.Combine(AppRoot, "facade", "facade2.py")); } }
        public static string Python { get { return PythonBackendSettings.OfflineCandidate ? PythonBackendSettings.FixedPython : Resolve("GPW_PYTHON_PATH", Setting("PythonExecutable", @"runtime\python\cpython-3.14.2-windows-x86_64-none\python.exe")); } }
        public static string Client { get { return PythonBackendSettings.OfflineCandidate ? PythonBackendSettings.FixedGame : Resolve("GPW_CLIENT_PATH", Setting("ClientExecutable", @"game\M1\Binaries\Win64\M1-Win64-Shipping.exe")); } }
        public static string Core { get { return Resolve("GPW_CORE_PATH", Setting("CoreExecutable", Path.Combine(Path.GetDirectoryName(Facade), "bin", "gpw-offline-core.exe"))); } }
        public static string FridaRoot { get { return Resolve("GPW_FRIDA_MODULE_ROOT", Path.Combine(Path.GetDirectoryName(Python), "Lib", "site-packages")); } }
        public static string Runs { get { return SafePath.Data(PythonBackendSettings.OfflineCandidate ? Path.Combine(ProjectRoot, "logs", "runs") : Resolve("GPW_RUNS_ROOT", Setting("RunsDirectory", "runs"))); } }
        public static string DesktopData { get { return PythonBackendSettings.OfflineCandidate ? Path.Combine(ProjectRoot,"data","desktop") : Setting("DesktopData", Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data")); } }
        public static string AccountDatabase { get { return PythonBackendSettings.OfflineCandidate ? Path.Combine(ProjectRoot,"data","unused-rust-account.sqlite3") : Resolve("GPW_ACCOUNT_SAVE_PATH", Setting("AccountDatabase", Path.Combine(AppRoot,"data","accounts.sqlite3"))); } }
        public static void SelectAccountDirectory(string folder)
        {
            if (PythonBackendSettings.OfflineCandidate) throw new NotSupportedException("当前离线后台不接收原账号库。");
            string account = SafePath.Local(Path.Combine(folder, "accounts.sqlite3"));
            string overridden = System.Environment.GetEnvironmentVariable("GPW_ACCOUNT_SAVE_PATH");
            if (!String.IsNullOrWhiteSpace(overridden) && !String.Equals(Resolve("GPW_ACCOUNT_SAVE_PATH", account), account, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("当前进程的 GPW_ACCOUNT_SAVE_PATH 覆盖了账号库位置，请移除该覆盖并重开启动器后再切换目录。");
            if (!Unified || !HasLocalConfiguration) return;
            byte[] original = File.ReadAllBytes(Config);
            XmlDocument document = new XmlDocument { PreserveWhitespace = true, XmlResolver = null };
            using (var input = new MemoryStream(original))
            using (var reader = XmlReader.Create(input, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 1048576 })) document.Load(reader);
            XmlNode node = document.SelectSingleNode("/UnifiedRuntimeSettings/AccountDatabase");
            if (node == null) throw new InvalidDataException("统一配置缺少 AccountDatabase，未切换账号库。");
            string value = SafePath.Within(account, ProjectRoot) ? account.Substring(ProjectRoot.TrimEnd('\\').Length + 1).Replace('\\', '/') : account;
            if (node.InnerText == value) return;
            node.InnerText = value;
            string temporary = Config + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                using (var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    using (var writer = XmlWriter.Create(file, new XmlWriterSettings { Encoding = new System.Text.UTF8Encoding(false), CloseOutput = false })) document.Save(writer);
                    file.Flush(true);
                }
                if (!File.ReadAllBytes(Config).SequenceEqual(original)) throw new IOException("环境配置已被其他入口修改，请重新读取后再切换账号库。");
                File.Replace(temporary, Config, Config + ".bak");
            }
            finally { if (File.Exists(temporary)) File.Delete(temporary); }
        }
        public static string LaunchConfiguration { get { return Path.Combine(Path.GetDirectoryName(Facade), "启动配置.ini"); } }
    }
    internal static class SafePath
    {
        public static string Local(string value)
        {
            if (String.IsNullOrWhiteSpace(value) || !Regex.IsMatch(value, @"^[A-Za-z]:[\\/]"))
                throw new ArgumentException("需要完全限定的本地路径，如 F:\\GPW；不支持盘符相对、根相对、UNC 或设备路径。");
            foreach (string part in value.Substring(3).Split(new char[] { '\\', '/' }))
                if (part.Contains(":") || part.Contains("~") || part.EndsWith(" ") || part.EndsWith("."))
                    throw new ArgumentException("不支持短文件名别名、尾部空格/点、相对段或备用数据流路径。");
            string path = Path.GetFullPath(value);
            for (string p = path; !String.IsNullOrEmpty(p); p = Path.GetDirectoryName(p))
            {
                try { if ((File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0) throw new ArgumentException("不支持包含链接或重解析点的路径。"); }
                catch (FileNotFoundException) { }
                catch (DirectoryNotFoundException) { }
            }
            return path.Length <= 3 ? path : path.TrimEnd('\\');
        }
        public static bool Within(string a, string b) { return a.Equals(b, StringComparison.OrdinalIgnoreCase) || a.StartsWith(b.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase); }
        public static string Data(string value)
        {
            string path = Local(value);
            if (PythonBackendSettings.OfflineCandidate) { if (!Within(path, RuntimePaths.ProjectRoot)) throw new ArgumentException("离线副本的数据只能写入本轮独立目录。"); return path; }
            if (!Within(path, RuntimePaths.AppRoot) && !(RuntimePaths.Unified && (Within(path, Path.Combine(RuntimePaths.ProjectRoot, "data")) || Within(path, Path.Combine(RuntimePaths.ProjectRoot, "logs"))))) throw new ArgumentException("管理数据目录须在当前客户端目录内：" + RuntimePaths.AppRoot);
            return path;
        }
        public static string Workspace(string value, string game)
        {
            string path = Local(value), root = Local(game);
            if (PythonBackendSettings.OfflineCandidate) { if (!Within(path, RuntimePaths.ProjectRoot) || Within(path, root) || Within(root, path)) throw new ArgumentException("离线副本的工作区只能位于本轮独立目录且不能覆盖游戏。"); return path; }
            if (!Within(path, RuntimePaths.AppRoot) && !(RuntimePaths.Unified && (Within(path, Path.Combine(RuntimePaths.ProjectRoot, "data")) || Within(path, Path.Combine(RuntimePaths.ProjectRoot, "logs"))))) throw new ArgumentException("工作区须在当前客户端目录内：" + RuntimePaths.AppRoot);
            if (Within(path, root) || Within(root, path)) throw new ArgumentException("工作区不能与游戏目录相同或互相嵌套。");
            return path;
        }
    }
    public sealed class GameEnvironment
    {
        public string Executable = "", Root = "", Manifest = "", AppId = "", BuildId = "", Source = "手动选择；Steam 元数据未知";
        public override string ToString() { return Executable + (AppId == "" ? " · Steam 未知" : " · App " + AppId); }
    }
    public sealed class FileIdentity
    {
        public string Path = "", Sha256 = "", Version = "";
        public long Size;
    }
    public sealed class IdentitySnapshot
    {
        public int Schema = 1;
        public GameEnvironment Environment = new GameEnvironment();
        public string CheckedUtc = "";
        public List<FileIdentity> Files = new List<FileIdentity>();
        public bool Complete;
        public override string ToString() { return CheckedUtc + " · " + Environment.BuildId; }
    }
    public sealed class EnvironmentState
    {
        public int Schema = 1;
        public GameEnvironment Selected;
        public string Workspace = "", Baseline = "";
    }
    internal static class XmlDisk
    {
        public static T Read<T>(string path)
        {
            const int HResultSharingViolation = unchecked((int)0x80070020);
            const int HResultLockViolation = unchecked((int)0x80070021);
            for (int attempt = 0; ; attempt++)
            {
                try
                {
                    using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                    {
                        if (stream.Length > 1048576) throw new InvalidDataException("管理文件超过容量限制。");
                        using (XmlReader r = XmlReader.Create(stream, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 1048576 }))
                            return (T)new XmlSerializer(typeof(T)).Deserialize(r);
                    }
                }
                catch (IOException ex)
                {
                    int hr = System.Runtime.InteropServices.Marshal.GetHRForException(ex);
                    if (attempt >= 3 || (hr != HResultSharingViolation && hr != HResultLockViolation)) throw;
                    Thread.Sleep(25 * (attempt + 1));
                }
            }
        }
        public static void Save<T>(string path, T value, bool createOnly)
        {
            SafePath.Local(path);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temp = Path.Combine(Path.GetDirectoryName(path), ".gpw-" + Guid.NewGuid().ToString("N") + ".tmp");
            try
            {
                using (FileStream s = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { new XmlSerializer(typeof(T)).Serialize(s, value); s.Flush(true); }
                if (createOnly || !File.Exists(path)) File.Move(temp, path); else File.Replace(temp, path, path + ".bak");
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }
    }
    internal sealed class EnvironmentService
    {
        private readonly string stateFile;
        private bool stateReadable = true;
        public EnvironmentState State { get; private set; }
        public IdentitySnapshot Current { get; private set; }
        public string Warning = "";
        public string DefaultWorkspace { get { return Path.Combine(Path.GetDirectoryName(stateFile), "workspaces", "default"); } }
        public string Compatibility { get { return "功能兼容性未验证；本地直接启动另设入口，服务连接、注入、商店修复、GM 写入尚未验证"; } }
        public EnvironmentService(string data)
        {
            stateFile = Path.Combine(data, "environments-v1.xml"); State = new EnvironmentState();
            try { State = XmlDisk.Read<EnvironmentState>(stateFile); if (State.Schema != 1) throw new NotSupportedException("未知环境 schema"); }
            catch (FileNotFoundException) { } catch (DirectoryNotFoundException) { }
            catch (Exception e) { stateReadable = false; Warning = "环境记录未加载，原件保留；请关闭程序并恢复该文件，或用独立 --data-dir 重试：" + e.GetType().Name; }
        }
        public static GameEnvironment Manual(string exe)
        {
            string path = SafePath.Local(exe);
            if (!String.Equals(Path.GetFileName(path), "M1-Win64-Shipping.exe", StringComparison.OrdinalIgnoreCase)) throw new ArgumentException("请选择 M1-Win64-Shipping.exe；同名不代表可信原版。");
            if (!File.Exists(path)) throw new FileNotFoundException("主程序不存在或无法访问", path);
            string dir = Path.GetDirectoryName(path);
            string suffix = @"\M1\Binaries\Win64";
            bool relation = dir.EndsWith(suffix, StringComparison.OrdinalIgnoreCase);
            return new GameEnvironment { Executable = path, Root = relation ? dir.Substring(0, dir.Length - suffix.Length) : dir, Source = relation ? "手动选择；目录关系 M1/Binaries/Win64；Steam 元数据未知" : "手动选择；非标准目录关系；Steam 元数据未知" };
        }
        public static string Field(string text, string key) { Match m = Regex.Match(text, "\"" + Regex.Escape(key) + "\"\\s*\"([^\"]*)\"", RegexOptions.IgnoreCase); return m.Success ? m.Groups[1].Value.Replace(@"\\", @"\") : ""; }
        private static string ReadVdf(string path) { SafePath.Local(path); if (new FileInfo(path).Length > 1048576) throw new InvalidDataException("Steam 元数据过大"); return File.ReadAllText(path); }
        public static List<GameEnvironment> DiscoverLibrary(string library, List<string> issues)
        {
            List<GameEnvironment> found = new List<GameEnvironment>();
            string apps = Path.Combine(SafePath.Local(library), "steamapps");
            if (!Directory.Exists(apps)) { issues.Add("Steam 库 steamapps 不存在：" + library); return found; }
            foreach (string manifest in Directory.GetFiles(apps, "appmanifest_*.acf", SearchOption.TopDirectoryOnly))
            {
                try
                {
                    string text = ReadVdf(manifest), name = Field(text, "name");
                    if (!name.Equals("The First Descendant", StringComparison.OrdinalIgnoreCase) && name != "第一后裔") continue;
                    string install = Field(text, "installdir");
                    if (install == "" || install.IndexOfAny(new char[] { '\\', '/', ':' }) >= 0 || install == "..") throw new InvalidDataException("安装目录字段无效");
                    string root = SafePath.Local(Path.Combine(apps, "common", install));
                    GameEnvironment env = new GameEnvironment { Root = root, Executable = Path.Combine(root, @"M1\Binaries\Win64\M1-Win64-Shipping.exe"), Manifest = manifest, AppId = Field(text, "appid"), BuildId = Field(text, "buildid"), Source = manifest };
                    if (!File.Exists(env.Executable)) issues.Add("主程序缺失：" + env.Executable);
                    found.Add(env);
                }
                catch (Exception e) { issues.Add(Path.GetFileName(manifest) + "：" + e.GetType().Name); }
            }
            return found.GroupBy(x => x.Executable, StringComparer.OrdinalIgnoreCase).Select(g => g.First()).ToList();
        }
        public static List<GameEnvironment> Discover(List<string> issues)
        {
            HashSet<string> libraries = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (string key in new string[] { @"HKEY_CURRENT_USER\Software\Valve\Steam", @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam" })
            {
                string steam = Registry.GetValue(key, key.Contains("CURRENT_USER") ? "SteamPath" : "InstallPath", null) as string;
                if (String.IsNullOrEmpty(steam)) continue;
                try
                {
                    steam = SafePath.Local(steam); libraries.Add(steam);
                    string text = ReadVdf(Path.Combine(steam, @"steamapps\libraryfolders.vdf"));
                    foreach (Match m in Regex.Matches(text, "\"path\"\\s*\"([^\"]+)\"")) libraries.Add(SafePath.Local(m.Groups[1].Value.Replace(@"\\", @"\")));
                }
                catch (Exception e) { issues.Add("Steam 库发现：" + e.GetType().Name); }
            }
            List<GameEnvironment> result = new List<GameEnvironment>();
            foreach (string lib in libraries) { try { result.AddRange(DiscoverLibrary(lib, issues)); } catch (Exception e) { issues.Add(e.GetType().Name); } }
            return result.GroupBy(x => x.Executable, StringComparer.OrdinalIgnoreCase).Select(g => g.First()).ToList();
        }
        public void Select(GameEnvironment env, string workspace)
        {
            if (!stateReadable) throw new IOException(Warning);
            SafePath.Local(env.Executable);
            string data = SafePath.Local(Path.GetDirectoryName(stateFile)), game = SafePath.Local(env.Root);
            if (SafePath.Within(data, game) || SafePath.Within(game, data)) throw new ArgumentException("配置目录不能与游戏目录互相嵌套。");
            string path = SafePath.Workspace(workspace, env.Root);
            Directory.CreateDirectory(path);
            string probe = Path.Combine(path, ".write-" + Guid.NewGuid().ToString("N"));
            using (FileStream s = new FileStream(probe, FileMode.CreateNew, FileAccess.Write, FileShare.None)) s.Flush(true);
            File.Delete(probe);
            EnvironmentState next = new EnvironmentState { Selected = env, Workspace = path };
            XmlDisk.Save(Path.Combine(path, "environment-v1.xml"), next, false);
            XmlDisk.Save(stateFile, next, false); State = next; Current = null;
        }
        public IdentitySnapshot Inspect(CancellationToken cancel, Action<long> progress)
        {
            Current = null;
            if (State.Selected == null) throw new InvalidOperationException("请先选择环境与工作区。");
            GameEnvironment env = State.Selected;
            IdentitySnapshot snapshot = new IdentitySnapshot { Environment = new GameEnvironment { Executable = env.Executable, Root = env.Root, Manifest = env.Manifest, Source = env.Source, AppId = env.AppId, BuildId = env.BuildId }, CheckedUtc = DateTime.UtcNow.ToString("o") };
            List<string> paths = new List<string> { env.Executable }; if (env.Manifest != "") paths.Add(env.Manifest);
            List<Tuple<string,long,DateTime,DateTime>> stamps = new List<Tuple<string,long,DateTime,DateTime>>();
            foreach (string file in paths)
            {
                cancel.ThrowIfCancellationRequested(); SafePath.Local(file);
                if (!File.Exists(file)) { snapshot.Files.Add(new FileIdentity { Path = file, Sha256 = "MISSING" }); continue; }
                FileInfo before = new FileInfo(file); long size = before.Length; DateTime modified = before.LastWriteTimeUtc, created = before.CreationTimeUtc;
                stamps.Add(Tuple.Create(file, size, modified, created));
                using (FileStream stream = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (SHA256 sha = SHA256.Create())
                {
                    byte[] buffer = new byte[1024 * 1024]; int count; long total = 0;
                    while ((count = stream.Read(buffer, 0, buffer.Length)) > 0) { cancel.ThrowIfCancellationRequested(); sha.TransformBlock(buffer, 0, count, buffer, 0); total += count; progress(total); }
                    sha.TransformFinalBlock(new byte[0], 0, 0); cancel.ThrowIfCancellationRequested();
                    string version = FileVersionInfo.GetVersionInfo(file).FileVersion;
                    snapshot.Files.Add(new FileIdentity { Path = file, Size = size, Sha256 = BitConverter.ToString(sha.Hash).Replace("-", ""), Version = String.IsNullOrEmpty(version) ? "未知（文件未提供）" : version });
                    if (file == env.Manifest) { string vdf = ReadVdf(file); snapshot.Environment.AppId = Field(vdf, "appid"); snapshot.Environment.BuildId = Field(vdf, "buildid"); }
                }
            }
            foreach (var stamp in stamps) { FileInfo after = new FileInfo(stamp.Item1); if (!after.Exists || after.Length != stamp.Item2 || after.LastWriteTimeUtc != stamp.Item3 || after.CreationTimeUtc != stamp.Item4) throw new IOException("读取期间文件改变；快照不可靠，请重新检查。"); }
            cancel.ThrowIfCancellationRequested();
            snapshot.Complete = snapshot.Files.All(f => f.Sha256 != "MISSING") && snapshot.Environment.AppId != "" && snapshot.Environment.BuildId != "";
            Current = snapshot; return snapshot;
        }
        private string Workspace() { if (State.Selected == null) throw new InvalidOperationException("未选择环境"); return SafePath.Workspace(State.Workspace, State.Selected.Root); }
        public string SaveSnapshot()
        {
            if (Current == null) throw new InvalidOperationException("没有成功完成的身份读取；不能保存。");
            string path = Path.Combine(Workspace(), "snapshot-" + DateTime.UtcNow.ToString("yyyyMMdd-HHmmssfff") + "-" + Guid.NewGuid().ToString("N") + ".xml");
            XmlDisk.Save(path, Current, true); return path;
        }
        public string[] Snapshots() { return Directory.GetFiles(Workspace(), "snapshot-*.xml", SearchOption.TopDirectoryOnly); }
        public void Baseline(string path)
        {
            path = SafePath.Local(path);
            if (!Snapshots().Contains(path, StringComparer.OrdinalIgnoreCase)) throw new ArgumentException("请选择本工作区的已保存快照。");
            IdentitySnapshot s = XmlDisk.Read<IdentitySnapshot>(path); if (s.Schema != 1 || s.Environment.Executable != State.Selected.Executable) throw new InvalidDataException("基线环境或 schema 不匹配");
            EnvironmentState next = new EnvironmentState { Selected = State.Selected, Workspace = State.Workspace, Baseline = path }; XmlDisk.Save(stateFile, next, false); State = next;
        }
        public string Compare()
        {
            if (State.Selected == null) return "尚未选择管理环境";
            if (Current == null) return "路径已识别；尚未读取身份";
            if (State.Baseline == "") return "身份已读取；尚未选择基线";
            SafePath.Local(State.Baseline);
            IdentitySnapshot baseline = XmlDisk.Read<IdentitySnapshot>(State.Baseline);
            List<string> diffs = new List<string>();
            foreach (string path in baseline.Files.Select(f => f.Path).Union(Current.Files.Select(f => f.Path)))
            {
                FileIdentity a = baseline.Files.Find(f => f.Path == path), b = Current.Files.Find(f => f.Path == path);
                if (b == null || b.Sha256 == "MISSING") diffs.Add("缺失：" + path);
                else if (a == null || a.Sha256 == "MISSING") diffs.Add("新增：" + path);
                else if (a.Sha256 != b.Sha256) diffs.Add("内容改变：" + path);
            }
            if (baseline.Environment.BuildId != Current.Environment.BuildId) diffs.Add("Steam Build ID 改变");
            return diffs.Count == 0 ? "相对基线未发现变化（仅所列关键文件）" : "检测到变化；旧身份兼容结果失效 / 待复核\r\n" + String.Join("\r\n", diffs);
        }
    }
}
