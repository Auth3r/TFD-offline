using System;
using System.Diagnostics;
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
        public readonly LocalLog Log;
        public readonly GameDirectoryService Directories = new GameDirectoryService();
        public readonly ILaunchManager LaunchManager;
        public readonly DirectLocalRuntime LocalRuntime;
        public readonly EnvironmentService Environments;
        public ClientSettings Settings { get; private set; }
        public string StartupWarning { get { return store.Warning; } }
        public ClientApplication(string dataDirectory) : this(dataDirectory, RuntimePaths.LaunchConfiguration) { }
        internal ClientApplication(string dataDirectory, string launchConfiguration)
        {
            LocalRuntime = new DirectLocalRuntime(dataDirectory, launchConfiguration);
            LaunchManager = LocalRuntime;
            Environments = new EnvironmentService(dataDirectory);
            store = new SettingsStore(dataDirectory);
            Log = new LocalLog(dataDirectory);
            Settings = store.Load();
            if (!String.IsNullOrEmpty(Settings.M1Program))
                try { LocalRuntime.SelectClient(Settings.M1Program); }
                catch (Exception ex) { Log.Write("saved-m1-validation-error", ex); }
            Log.Write("startup", null);
        }
        public bool NeedsNotice { get { return Settings.AcceptedNoticeRevision != ProductInfo.NoticeRevision; } }
        private ClientSettings CopySettings()
        {
            return new ClientSettings { SchemaVersion = Settings.SchemaVersion, AcceptedNoticeRevision = Settings.AcceptedNoticeRevision, AcceptedAtUtc = Settings.AcceptedAtUtc, GameDirectory = Settings.GameDirectory, M1Program = Settings.M1Program, AccountDirectory = Settings.AccountDirectory };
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
    }
}
