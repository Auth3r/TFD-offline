using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Runtime.InteropServices;
using System.Threading;
using System.Net.NetworkInformation;

namespace Gpw.Client
{
    public sealed class RuntimeRecord
    {
        public string RunId = "", State = "Idle", Entry = "", WorkingDirectory = "", StartedUtc = "", FinishedUtc = "", Error = "";
        public int Pid, ExitCode;
        public bool HasExitCode, HostTerminated;
    }

    // Owns only the Process object it created. Never enumerates-and-kills by name.
    internal sealed class ProcessLifecycle : IDisposable
    {
        private readonly string journal;
        private Process process;
        public RuntimeRecord Record { get; private set; }
        public bool Active { get { return process != null; } }
        public ProcessLifecycle(string dataDirectory)
        {
            string local = SafePath.Local(dataDirectory);
            local = SafePath.Data(local);
            journal = Path.Combine(local, "runtime-latest.xml");
            try { Record = File.Exists(journal) ? XmlDisk.Read<RuntimeRecord>(journal) : new RuntimeRecord(); }
            catch (Exception ex)
            {
                if (!(ex is IOException || ex is UnauthorizedAccessException || ex is InvalidOperationException || ex is System.Xml.XmlException)) throw;
                Record = new RuntimeRecord { State = "Unobserved", Error = "上次运行记录无法读取；原文件保留，未启动任何进程。" };
            }
            if (Record.State == "Running" || Record.State == "Requested")
            {
                Record.State = "Unobserved";
                Record.Error = "上次监测已中断；未自动重启或接管旧进程。";
            }
        }
        private void Persist() { XmlDisk.Save(journal, Record, false); }
        public Process Start(ProcessStartInfo info)
        {
            Poll();
            if (Active) throw new InvalidOperationException("本轮进程仍在运行，不能重复启动。");
            if (info.UseShellExecute || info.Arguments != "" || !Path.IsPathRooted(info.FileName))
                throw new InvalidOperationException("只接受无参数的直接 EXE 入口。");
            Record = new RuntimeRecord { RunId = Guid.NewGuid().ToString("N"), State = "Requested", Entry = info.FileName, WorkingDirectory = info.WorkingDirectory };
            Persist(); // A non-writable journal must prevent process creation.
            try
            {
                process = Process.Start(info);
                if (process == null) throw new InvalidOperationException("系统未返回可监测的进程。");
                Record.Pid = process.Id;
                Record.StartedUtc = DateTime.UtcNow.ToString("o");
                Record.State = "Running";
            }
            catch (Exception ex)
            {
                Record.State = "Failed"; Record.Error = ex.GetType().Name + ": " + ex.Message;
                if (process != null) { process.Dispose(); process = null; }
                Persist(); throw;
            }
            try { Persist(); }
            catch (IOException) { Record.Error = "进程已创建，但运行记录写入失败；请保留当前客户端窗口。"; }
            catch (UnauthorizedAccessException) { Record.Error = "进程已创建，但运行记录无法保存；请保留当前客户端窗口。"; }
            return process;
        }
        public void Poll()
        {
            if (process == null || !process.HasExited) return;
            Record.ExitCode = process.ExitCode; Record.HasExitCode = true;
            Record.FinishedUtc = DateTime.UtcNow.ToString("o"); Record.State = "Exited";
            process.Dispose(); process = null; Persist();
        }
        public void StopOwned(int waitMilliseconds)
        {
            if (process == null) return;
            if (!process.WaitForExit(waitMilliseconds)) { Record.HostTerminated = true; process.Kill(); }
            // The parameterless overload waits for redirected pipes too. An owned
            // child can keep those open after its parent exits; Job cleanup follows.
            if (!process.WaitForExit(5000)) throw new IOException("本局进程退出超时，请保留当前窗口复核。");
            Poll();
        }
        public void Dispose()
        {
            if (process == null) return;
            Poll();
            if (process == null) return;
            Record.State = "Unobserved"; Record.Error = "GPW已停止监测；没有终止游戏。";
            try { Persist(); }
            finally { process.Dispose(); process = null; }
        }
    }

    internal sealed partial class DirectLocalRuntime : ILaunchManager, IDisposable
    {
        public static string Entry { get { return RuntimePaths.Client; } }
        public const string ExpectedSha256 = "59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896";
        public const long ExpectedBytes = 228703240;
        public static string AppRoot { get { return RuntimePaths.AppRoot; } }
        public static string Facade { get { return RuntimePaths.Facade; } }
        public static string Core { get { return RuntimePaths.Core; } }
        public static string Python { get { return RuntimePaths.Python; } }
        public static string FridaRoot { get { return RuntimePaths.FridaRoot; } }
        private sealed class EntryRegistration
        {
            internal readonly string Path, Sha; internal readonly long Bytes;
            internal EntryRegistration(string path, string sha, long bytes) { Path = path; Sha = sha; Bytes = bytes; }
        }
        private static readonly EntryRegistration[] RegisteredEntries = { new EntryRegistration("M1-Win64-Shipping.exe", ExpectedSha256, ExpectedBytes) };
        public readonly ProcessLifecycle Lifecycle;
        public readonly OwnedServiceSession Services;
        public string LastSha256 { get; private set; }
        public string ClientEntry { get; private set; }
        public string Variant = "1400-b";
        public bool Capture;
        public SharedLaunchOptions Options { get; private set; }
        public LaunchSnapshot CurrentLaunch { get; private set; }
        public string ConfigurationError { get; private set; }
        public string CurrentControl { get; private set; }
        public string RunDirectory { get; private set; }
        public string Stage { get; private set; }
        public string LogText { get; private set; }
        private readonly string sessionDirectory;
        private DateTime verifiedWriteTime;
        private bool preflight;
        private Process facadeProcess;
        private OwnedFacadeJob ownedJob;
        private StreamWriter consoleLog;
        private readonly object consoleGate = new object();
        private long milestoneOffset;
        private string milestoneSuffix = "";
        public const string MissingRuntime = "本机运行前置尚未就绪，请检查入口和运行时。";
        public bool IsAvailable { get { return PythonBackendSelected ? DirectAvailable : UnavailableReason == ""; } }
        public string UnavailableReason
        {
            get
            {
                if (PythonBackendSelected) return ConfigurationError != "" ? ConfigurationError : pythonBackend == null ? "离线后台尚未配置。" : pythonBackend.MissingPrerequisite();
                if (RuntimePaths.Unified && !RuntimePaths.HasLocalConfiguration) return "游戏环境尚未配置；可先查看存档位置，启动游戏前再完成环境配置。";
                if (RuntimePaths.Unified && !File.Exists(RuntimePaths.AccountDatabase)) return "尚无离线账号进度库：" + RuntimePaths.AccountDatabase + "。可在存档与环境中查看或选择目录。";
                if (ConfigurationError != "") return ConfigurationError;
                if (!File.Exists(Core)) return "缺少本机核：" + Core;
                if (!File.Exists(Python)) return "缺少自带 Python：" + Python;
                if (!File.Exists(Facade)) return "缺少门面实现：" + Facade;
                if (!File.Exists(Path.Combine(Path.GetDirectoryName(Facade), @"bridge\old_bridge_v30_bt.js"))) return "缺少仓库内桥脚本。";
                if (!File.Exists(Path.Combine(FridaRoot, @"frida\_frida.pyd"))) return "自带 Python 缺少离线 Frida 16.7.19。";
                if (!File.Exists(ClientEntry)) return "缺少已登记客户端：" + ClientEntry;
                if (LastSha256 != ExpectedSha256) return "客户端指纹尚未通过校验。";
                if (File.GetLastWriteTimeUtc(ClientEntry) != verifiedWriteTime) return "客户端文件发生变化，请重新校验。";
                return "";
            }
        }
        public DirectLocalRuntime(string dataDirectory) : this(dataDirectory, RuntimePaths.LaunchConfiguration) { }
        internal DirectLocalRuntime(string dataDirectory, string launchConfiguration)
        {
            ConfigurationError = "";
            try { if (PythonBackendSelected) InitializePythonBackend(); else Options = SharedLaunchOptions.Load(launchConfiguration); }
            catch (Exception ex) { ConfigurationError = "启动配置无效：" + ex.Message + " 请修正后重开启动器。"; }
            if(PythonBackendSelected) OfflinePreferences.PrepareDefaultDirectory();
            sessionDirectory = NewRun("shell-session");
            ClientEntry = PythonBackendSelected ? OfflinePreferences.Resolve(OfflinePreferences.Load().ClientExecutable) : Entry;
            Lifecycle = new ProcessLifecycle(sessionDirectory); Services = new OwnedServiceSession(dataDirectory);
            Stage = PythonBackendSelected ? "请选择同版 M1 程序，存档目录已自动准备" : "未启动"; LogText = ""; RunDirectory = "";
        }
        public void SaveOptions(bool? echo, bool? observe, bool? observe164)
        {
            if (PythonBackendSelected) throw new NotSupportedException("当前离线后台不使用原启动选项。");
            if (Lifecycle.Active) throw new InvalidOperationException("请先停止本局，再修改启动设置。");
            if (Options == null) throw new InvalidDataException(ConfigurationError);
            Options = Options.Save(echo, observe, observe164);
        }
        private LaunchSnapshot preparedLaunch;
        internal LaunchSnapshot Snapshot()
        {
            if (PythonBackendSelected) throw new NotSupportedException("离线后台不生成游戏启动参数。");
            if (preparedLaunch == null || preparedLaunch.Options != Options || preparedLaunch.Client != ClientEntry || preparedLaunch.Variant != Variant || preparedLaunch.Capture != Capture || preparedLaunch.Account != RuntimePaths.AccountDatabase)
                preparedLaunch = new LaunchSnapshot(Options, ClientEntry, Variant, Capture);
            return preparedLaunch;
        }
        private static string NewRun(string label)
        {
            string path = Path.Combine(RuntimePaths.Runs, DateTime.UtcNow.AddHours(8).ToString("yyyyMMdd-HHmmss-fff") + "-" + label + "-" + Guid.NewGuid().ToString("N").Substring(0, 6));
            Directory.CreateDirectory(path); return path;
        }
        private static EntryRegistration ValidatePath(string path)
        {
            string full = SafePath.Local(path);
            foreach (EntryRegistration entry in RegisteredEntries)
                if (Path.GetFileName(full).Equals(Path.GetFileName(entry.Path), StringComparison.OrdinalIgnoreCase))
                    return new EntryRegistration(full, entry.Sha, entry.Bytes);
            throw new NotSupportedException("入口不在登记表中；不能改用官服、Steam或第三方启动器。");
        }
        private static FileStream OpenVerified(string path, out string hash)
        {
            EntryRegistration entry = ValidatePath(path);
            FileStream stream = new FileStream(entry.Path, FileMode.Open, FileAccess.Read, FileShare.Read);
            try
            {
                using (SHA256 sha = SHA256.Create()) hash = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
                if (stream.Length != entry.Bytes || hash != entry.Sha)
                    throw new InvalidOperationException("入口内容与已登记基线不符，已拒绝启动。请重新审计，不能强制忽略。");
                return stream;
            }
            catch { stream.Dispose(); throw; }
        }
        public void Inspect()
        {
            SelectClient(ClientEntry);
        }
        public void SelectClient(string path)
        {
            SelectClient(path, null);
        }
        public void SelectClient(string path, Action<string> persist)
        {
            if (Lifecycle.Active) throw new InvalidOperationException("请先停止本局，再选择 M1 程序。");
            string hash;
            string full = SafePath.Local(path);
            using (FileStream stream = OpenVerified(full, out hash))
            {
                if (persist != null) persist(full);
                if(PythonBackendSelected) OfflinePreferences.Game(full);
                ClientEntry = full; LastSha256 = hash; verifiedWriteTime = File.GetLastWriteTimeUtc(full);
            }
        }
        public void Launch(string directory)
        {
            if (PythonBackendSelected) { LaunchDirectOffline(); return; }
            ValidatePath(directory);
            if (!SafePath.Local(directory).Equals(ClientEntry, StringComparison.OrdinalIgnoreCase)) SelectClient(directory);
            Start(false);
        }
        public void Preflight() { if (PythonBackendSelected) StartPythonBackend("preflight"); else Start(true); }
        private void Start(bool check)
        {
            if (PythonBackendSelected) throw new NotSupportedException("当前仅离线后台验证，未开放游戏启动。");
            if (CheckMode.Passive && !check) throw new NotSupportedException("桌面占位自检不启动真实客户端，请从启动按钮验收。");
            if (Lifecycle.Active) throw new InvalidOperationException("本局仍在运行。");
            if (RuntimePaths.Unified && (!RuntimePaths.HasLocalConfiguration || !File.Exists(RuntimePaths.AccountDatabase))) throw new NotSupportedException(UnavailableReason);
            Inspect();
            if (!IsAvailable) throw new NotSupportedException(UnavailableReason);
            LaunchSnapshot snapshot = Snapshot();
            CurrentControl = NewRun(check ? "shell-preflight" : "shell-live");
            RunDirectory = ""; preflight = check;
            CurrentLaunch = snapshot;
            milestoneOffset = 0; milestoneSuffix = "";
            string nonce = Guid.NewGuid().ToString("N"); File.WriteAllText(Path.Combine(CurrentControl, "owner.txt"), nonce);
            string control = CurrentControl;
            ProcessStartInfo info = new ProcessStartInfo(Python) { Arguments = "", WorkingDirectory = control, UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
            info.EnvironmentVariables["GPW_FRIDA_MODULE_ROOT"] = FridaRoot;
            info.EnvironmentVariables["GPW_ACCOUNT_SAVE_PATH"] = snapshot.Account;
            info.EnvironmentVariables.Remove("GPW_117_OBSERVE_MINIMAL");
            info.EnvironmentVariables.Remove("GPW_3400_OBSERVE_MINIMAL");
            info.EnvironmentVariables["PYTHONUTF8"] = "1"; info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
            consoleLog = new StreamWriter(Path.Combine(control, "host-console.txt"), false, new UTF8Encoding(false)); consoleLog.AutoFlush = true;
            try
            {
                ownedJob = new OwnedFacadeJob();
                facadeProcess = Lifecycle.Start(info); ownedJob.Add(facadeProcess);
                File.WriteAllText(Path.Combine(control, "owned-facade-pid.txt"), facadeProcess.Id.ToString());
                DataReceivedEventHandler receive = delegate(object sender, DataReceivedEventArgs e)
                {
                    if (e.Data == null) return;
                    lock (consoleGate)
                    {
                        if (consoleLog != null) consoleLog.WriteLine(e.Data);
                        Match match = Regex.Match(e.Data, @"\brun=(.+?) keep=");
                        if (match.Success)
                        {
                            string candidate = SafePath.Local(match.Groups[1].Value), pointer = Path.Combine(control, "facade-owned-run.txt");
                            if (SafePath.Within(candidate, RuntimePaths.Runs) && !File.Exists(pointer))
                            { string temp = pointer + ".tmp"; File.WriteAllText(temp, candidate); File.Move(temp, pointer); }
                        }
                    }
                };
                facadeProcess.OutputDataReceived += receive; facadeProcess.ErrorDataReceived += receive; facadeProcess.BeginOutputReadLine(); facadeProcess.BeginErrorReadLine();
                // The ProcessLifecycle invariant is retained: Python starts with
                // no command-line arguments. Only this fixed registered script and
                // the whitelisted variants and explicit boolean enter private stdin.
                string bootstrap = snapshot.BuildBootstrap(check, false);
                File.WriteAllText(Path.Combine(control, "bootstrap.txt"), bootstrap);
                facadeProcess.StandardInput.WriteLine(bootstrap); facadeProcess.StandardInput.Close();
                Stage = check ? "预检中" : "起核";
            }
            catch { if (ownedJob != null) { ownedJob.Dispose(); ownedJob = null; } Lifecycle.StopOwned(0); facadeProcess = null; CloseConsole(); throw; }
        }
        private static string Tail(string file)
        {
            if (!File.Exists(file)) return "";
            using (FileStream stream = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                long at = Math.Max(0, stream.Length - 65536); stream.Seek(at, SeekOrigin.Begin);
                using (StreamReader reader = new StreamReader(stream, Encoding.UTF8, true)) return reader.ReadToEnd();
            }
        }
        public void Refresh()
        {
            if(directSession) { RefreshDirectSession(); return; }
            if (PythonBackendSelected) { System.Diagnostics.Stopwatch clock = System.Diagnostics.Stopwatch.StartNew(); try { RefreshPythonBackend(); } finally { MaximumUiRefreshMilliseconds = Math.Max(MaximumUiRefreshMilliseconds, clock.ElapsedMilliseconds); } return; }
            bool finished = facadeProcess != null && facadeProcess.HasExited;
            if (finished) { facadeProcess = null; }
            Lifecycle.Poll();
            if (finished) { CloseConsole(); if (ownedJob != null) { ownedJob.Dispose(); ownedJob = null; } }
            if (String.IsNullOrEmpty(CurrentControl)) return;
            string pointer = Path.Combine(CurrentControl, "facade-owned-run.txt");
            if (File.Exists(pointer))
            {
                string candidate = SafePath.Local(File.ReadAllText(pointer).Trim());
                if (!SafePath.Within(candidate, RuntimePaths.Runs)) throw new IOException("门面返回的跑局目录越界。");
                RunDirectory = candidate;
            }
            string console = Tail(Path.Combine(CurrentControl, "host-console.txt"));
            string run = String.IsNullOrEmpty(RunDirectory) ? "" : Tail(Path.Combine(RunDirectory, "run.txt"));
            StringBuilder text = new StringBuilder(run == "" ? console : run);
            if (RunDirectory != "" && Directory.Exists(RunDirectory))
                foreach (string file in Directory.GetFiles(RunDirectory, "core_*.stderr.txt")) text.Append("\r\n--- " + Path.GetFileName(file) + " ---\r\n").Append(Tail(file));
            LogText = text.ToString();
            // Consume each appended byte once; verbose bridge logs can exceed 80 MB.
            string milestones = RunDirectory == "" ? console : ReadMilestones(Path.Combine(RunDirectory, "run.txt"));
            if (milestones.Contains("core_ready")) Stage = "起核";
            if (milestones.Contains("client_resumed")) Stage = "客户端";
            if (milestones.Contains("1004_and_10000_seen")) Stage = "标题协议就绪";
            if (milestones.Contains("native_profile_world_received")) Stage = "世界资料就绪（待画面确认）";
            if (RunDirectory != "" && File.Exists(Path.Combine(RunDirectory, "world-hud-confirmed.json"))) Stage = "已进世界（画面已确认）";
            if (preflight && Lifecycle.Record.HasExitCode && Lifecycle.Record.ExitCode == 0) Stage = "预检通过";
            else if (Lifecycle.Record.HasExitCode) Stage = "已退出 · 码 " + Lifecycle.Record.ExitCode;
        }
        private string ReadMilestones(string path)
        {
            if (!File.Exists(path)) return "";
            using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                if (stream.Length < milestoneOffset) { milestoneOffset = 0; milestoneSuffix = ""; }
                stream.Seek(milestoneOffset, SeekOrigin.Begin);
                using (StreamReader reader = new StreamReader(stream, Encoding.UTF8, true))
                {
                    string chunk = milestoneSuffix + reader.ReadToEnd(); milestoneOffset = stream.Position;
                    milestoneSuffix = chunk.Substring(Math.Max(0, chunk.Length-2048)); return chunk;
                }
            }
        }
        public void Stop()
        {
            if(directSession) { StopDirectSession(); return; }
            if (PythonBackendSelected) { StopPythonBackend(); return; }
            if (!Lifecycle.Active) return;
            if (!String.IsNullOrEmpty(CurrentControl)) File.WriteAllText(Path.Combine(CurrentControl, "stop-requested"), "owned stop");
            if (!String.IsNullOrEmpty(RunDirectory)) File.WriteAllText(Path.Combine(RunDirectory, "stop"), "owned shell stop");
            facadeProcess = null; Lifecycle.StopOwned(25000); CloseConsole(); Refresh();
            if (ownedJob != null) { ownedJob.Dispose(); ownedJob = null; }
            // Never kill a foreign listener to make a cleanup check look green.
            foreach (System.Net.IPEndPoint endpoint in IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners())
                if (endpoint.Port == 443 || endpoint.Port == 7891) throw new IOException("本局已停止，但443/7891仍有监听；未接管外部进程。");
        }
        private void CloseConsole() { lock (consoleGate) { if (consoleLog != null) { consoleLog.Dispose(); consoleLog = null; } } }
        public void Dispose() { try { Stop(); Services.Dispose(); } finally { if (ownedJob != null) ownedJob.Dispose(); CloseConsole(); Lifecycle.Dispose(); } }
    }

    // Owns only the facade process assigned immediately after creation, before
    // its registered script is delivered. Closing the UI cannot orphan its tree.
    internal sealed class OwnedFacadeJob : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)] private struct BasicLimit { public long PerProcess, PerJob; public uint Flags; public UIntPtr Min, Max; public uint Active; public UIntPtr Affinity; public uint Priority, Scheduling; }
        [StructLayout(LayoutKind.Sequential)] private struct IoCounters { public ulong ReadOps, WriteOps, OtherOps, ReadBytes, WriteBytes, OtherBytes; }
        [StructLayout(LayoutKind.Sequential)] private struct ExtendedLimit { public BasicLimit Basic; public IoCounters Io; public UIntPtr ProcessMemory, JobMemory, PeakProcess, PeakJob; }
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] private static extern IntPtr CreateJobObject(IntPtr security, string name);
        [DllImport("kernel32.dll", SetLastError=true)] private static extern bool SetInformationJobObject(IntPtr job, int info, IntPtr data, uint length);
        [DllImport("kernel32.dll", SetLastError=true)] private static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
        [DllImport("kernel32.dll")] private static extern bool CloseHandle(IntPtr handle);
        private IntPtr job;
        public OwnedFacadeJob()
        {
            job = CreateJobObject(IntPtr.Zero, null);
            try
            {
                if (job == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
                ExtendedLimit limits = new ExtendedLimit(); limits.Basic.Flags = 0x2000;
                IntPtr data = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(ExtendedLimit)));
                try { Marshal.StructureToPtr(limits, data, false); if (!SetInformationJobObject(job, 9, data, (uint)Marshal.SizeOf(typeof(ExtendedLimit)))) throw new System.ComponentModel.Win32Exception(); }
                finally { Marshal.FreeHGlobal(data); }
            }
            catch { Dispose(); throw; }
        }
        public void Add(Process process) { if (!AssignProcessToJobObject(job, process.Handle)) throw new System.ComponentModel.Win32Exception(); }
        public void Dispose() { if (job != IntPtr.Zero) { CloseHandle(job); job = IntPtr.Zero; } }
    }
}
