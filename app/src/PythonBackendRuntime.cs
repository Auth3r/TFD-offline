using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;
using System.Xml;

namespace Gpw.Client
{
    // This build is the explicitly authorized offline copy. Missing configuration
    // must never select a game-capable fallback.
    internal sealed class PythonBackendSettings
    {
        internal static readonly bool OfflineCandidate = true;
        internal static readonly string CaseRoot = Gpw.Updates.UpdatePaths.ResolveFinalPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, @"..\.."));
        internal static readonly string DesktopRoot = CaseRoot;
        internal static readonly string ConfigurationPath = Path.Combine(DesktopRoot, @"config\python-backend.local.xml");
        internal static readonly string FixedSource = Path.Combine(CaseRoot, "backend");
        internal static readonly string FixedPython = Path.Combine(CaseRoot, @"runtime\python.exe");
        internal static readonly string FixedAdapter = Path.Combine(CaseRoot, @"adapter\python_desktop_adapter.py");
        internal static readonly string FixedData = Path.Combine(DesktopRoot, @"data\python-backend");
        internal static readonly string FixedGame = Path.Combine(CaseRoot, @"game\M1-Win64-Shipping.exe");
        internal string SourceRoot, PythonExecutable, DataRoot, GameExecutable, ExpectedGameSha256, AdapterPath;

        private static string ExactPath(XmlElement root, string name, string expected)
        {
            XmlNode node = root.SelectSingleNode(name);
            if (node == null || node.InnerText.Length > 2048) throw new InvalidDataException("离线后台配置缺少必要字段。");
            if (Path.IsPathRooted(node.InnerText)) throw new InvalidDataException("分发配置须使用包内相对位置。");
            string path = SafePath.Local(Path.GetFullPath(Path.Combine(DesktopRoot, node.InnerText)));
            if (!path.Equals(SafePath.Local(expected), StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("离线后台配置超出本轮独立候选范围。");
            return path;
        }
        internal static PythonBackendSettings Load(string path)
        {
            if (!SafePath.Local(path).Equals(ConfigurationPath, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("后台配置文件不属于当前桌面副本。");
            XmlDocument document = new XmlDocument { XmlResolver = null };
            using (XmlReader reader = XmlReader.Create(path, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 32768 })) document.Load(reader);
            XmlElement root = document.DocumentElement;
            if (root == null || root.Name != "PythonBackend" || root.Attributes.Count != 0) throw new InvalidDataException("离线后台配置格式无效。");
            string[] fields = { "SourceRoot", "PythonExecutable", "DataRoot", "GameExecutable", "ExpectedGameSha256", "AdapterPath" };
            if (root.SelectNodes("*").Count != fields.Length) throw new InvalidDataException("离线后台配置字段无效。");
            foreach (string field in fields) if (root.SelectNodes(field).Count != 1) throw new InvalidDataException("离线后台配置字段重复或缺失。");
            PythonBackendSettings result = new PythonBackendSettings {
                SourceRoot = ExactPath(root, "SourceRoot", FixedSource), PythonExecutable = ExactPath(root, "PythonExecutable", FixedPython),
                DataRoot = ExactPath(root, "DataRoot", FixedData), GameExecutable = root.SelectSingleNode("GameExecutable").InnerText,
                AdapterPath = ExactPath(root, "AdapterPath", FixedAdapter), ExpectedGameSha256 = root.SelectSingleNode("ExpectedGameSha256").InnerText
            };
            if (result.ExpectedGameSha256 != DirectLocalRuntime.ExpectedSha256) throw new InvalidDataException("后台配置的同版客户端身份无效。");
            return result;
        }
        internal string MissingPrerequisite()
        {
            if (!Directory.Exists(SourceRoot) || !File.Exists(Path.Combine(SourceRoot, "login_server.py"))) return "独立后台源码尚未准备好。";
            if (!File.Exists(PythonExecutable)) return "独立 Python 环境尚未准备好。";
            if (!File.Exists(AdapterPath)) return "离线后台适配文件尚未准备好。";
            if (GameExecutable != "") return "请在账号窗口选择游戏，离线检查配置不接受游戏位置。";
            return "";
        }
        internal string Bootstrap(string action, string run)
        {
            if (action != "preflight" && action != "serve") throw new NotSupportedException("仅允许离线后台检查或后台服务。");
            return "import sys;sys.path.insert(0," + LaunchSnapshot.PythonString(Path.GetDirectoryName(AdapterPath)) + ");from python_desktop_adapter import main;sys.exit(main(" + LaunchSnapshot.PythonString(ConfigurationPath) + "," + LaunchSnapshot.PythonString(action) + "," + LaunchSnapshot.PythonString(run) + "))";
        }
    }

    internal sealed class PythonBackendEvent
    {
        internal string State, Run, Message;
        internal int Pid, LoginPort, GamePort;
        internal bool ListenersClosed, FixturesRemoved, Cancelled;
        internal static PythonBackendEvent Parse(string line, int ownedPid, string ownedRun)
        {
            if (line == null || line.Length > 8192) throw new InvalidDataException("后台返回内容无效。");
            XmlDocument document = new XmlDocument { XmlResolver = null };
            using (XmlReader reader = XmlReader.Create(new StringReader(line), new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 8192 })) document.Load(reader);
            XmlElement root = document.DocumentElement;
            if (root == null || root.Name != "backend" || root.GetAttribute("mode") != "offline" || root.GetAttribute("gameStarted") != "false") throw new InvalidDataException("后台离线身份不匹配。");
            PythonBackendEvent result = new PythonBackendEvent { State = root.GetAttribute("state"), Run = SafePath.Local(root.GetAttribute("run")), Message = root.GetAttribute("message") };
            if (!Int32.TryParse(root.GetAttribute("pid"), out result.Pid) || result.Pid != ownedPid || ownedPid <= 0 || !result.Run.Equals(SafePath.Local(ownedRun), StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("后台消息不属于本轮进程。");
            if (result.State != "checking" && result.State != "ready" && result.State != "stopped" && result.State != "error") throw new InvalidDataException("后台状态无效。");
            string login = root.GetAttribute("loginPort"), game = root.GetAttribute("gamePort");
            if (login != "" && !Int32.TryParse(login, out result.LoginPort) || game != "" && !Int32.TryParse(game, out result.GamePort)) throw new InvalidDataException("后台端口状态无效。");
            if (result.State == "ready" && (result.LoginPort < 1 || result.LoginPort > 65535 || result.GamePort < 1 || result.GamePort > 65535 || result.LoginPort == result.GamePort)) throw new InvalidDataException("后台未提供本轮有效端点。");
            if (result.Message.Length > 512 || result.Message.IndexOfAny(new char[] { '\r', '\n', '\0' }) >= 0) throw new InvalidDataException("后台说明无效。");
            result.ListenersClosed = root.GetAttribute("listenersClosed") == "true"; result.FixturesRemoved = root.GetAttribute("fixturesRemoved") == "true"; result.Cancelled = root.GetAttribute("cancelled") == "true";
            return result;
        }
    }

    internal sealed class PythonBackendTranscript
    {
        private readonly int ownedPid;
        private readonly string ownedRun;
        private string phase = "initial";
        internal bool Ready, Stopped, Error, Cancelled, ListenersClosed, FixturesRemoved;
        internal int LoginPort, GamePort;
        internal PythonBackendTranscript(int pid, string run) { ownedPid = pid; ownedRun = run; }
        internal PythonBackendEvent Observe(string line)
        {
            PythonBackendEvent value;
            try { value = PythonBackendEvent.Parse(line, ownedPid, ownedRun); }
            catch { Error = true; throw; }
            bool valid = value.State == "checking" && phase == "initial"
                || value.State == "ready" && phase == "checking"
                || value.State == "error" && (phase == "checking" || phase == "ready")
                || value.State == "stopped" && (phase == "ready" || phase == "error" || phase == "checking" && value.Cancelled);
            if (!valid) { Error = true; throw new InvalidDataException("后台状态顺序无效。"); }
            phase = value.State;
            if (value.State == "ready") { Ready = true; LoginPort = value.LoginPort; GamePort = value.GamePort; }
            else if (value.State == "error") Error = true;
            else if (value.State == "stopped") { Stopped = true; Cancelled = value.Cancelled; ListenersClosed = value.ListenersClosed; FixturesRemoved = value.FixturesRemoved; }
            return value;
        }
        internal void OutputError() { Error = true; }
        internal bool TryObserve(string line)
        {
            try { Observe(line); return true; }
            catch (Exception error)
            {
                if (!(error is InvalidDataException || error is XmlException || error is IOException || error is ArgumentException)) throw;
                Error = true; return false;
            }
        }
        internal bool PortsClosed()
        {
            if (!Ready) return false;
            return PortClosed(LoginPort) && PortClosed(GamePort);
        }
        private static bool PortClosed(int port)
        {
            // Only the two endpoints reported by this owned offline run are
            // probed. A failed enumeration is not evidence of port closure.
            using (Socket probe = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp))
            {
                IAsyncResult attempt = probe.BeginConnect(IPAddress.Loopback, port, null, null);
                try
                {
                    if (!attempt.AsyncWaitHandle.WaitOne(3000)) return false;
                    try { probe.EndConnect(attempt); return false; }
                    catch (SocketException error) { return error.SocketErrorCode == SocketError.ConnectionRefused; }
                }
                finally { attempt.AsyncWaitHandle.Close(); }
            }
        }
        internal bool Passed(int exitCode)
        {
            return phase == "stopped" && Ready && Stopped && !Error && !Cancelled && ListenersClosed && FixturesRemoved && exitCode == 0 && PortsClosed();
        }
    }

    internal sealed partial class DirectLocalRuntime
    {
        private PythonBackendSettings pythonBackend;
        private PythonBackendTranscript pythonTranscript;
        private bool pythonOutputClosed, pythonErrorOutputClosed, pythonStopRequested, pythonCleanupConfirmed;
        private Task<bool> pythonExitCheck;
        public bool OfflineExitConfirmationPending { get { return pythonExitCheck != null; } }
        public bool PythonBackendSelected { get { return PythonBackendSettings.OfflineCandidate; } }
        public bool OfflinePreflightPassed { get; private set; }
        public bool OfflineStopPassed { get; private set; }
        internal bool OfflineServiceReady { get { lock (consoleGate) return pythonTranscript != null && pythonTranscript.Ready && !pythonTranscript.Stopped && !pythonTranscript.Error; } }
        public long MaximumUiRefreshMilliseconds { get; private set; }
        public string PythonDataRoot { get { return SelectedSave; } }
        private void InitializePythonBackend()
        {
            try { pythonBackend = PythonBackendSettings.Load(PythonBackendSettings.ConfigurationPath); }
            catch (Exception error)
            {
                if (!(error is InvalidDataException || error is IOException || error is UnauthorizedAccessException || error is ArgumentException || error is XmlException || error is InvalidOperationException)) throw;
                ConfigurationError = "离线后台配置缺失或无效；当前副本不会回退到游戏启动。";
            }
        }
        internal void StartPythonBackend(string action)
        {
            if(!DirectAvailable) throw new NotSupportedException("请先选择同版 M1 程序和存档目录。");
            if (action != "preflight" && action != "serve") throw new NotSupportedException("当前仅离线后台验证。");
            if (Lifecycle.Active || pythonExitCheck != null) throw new InvalidOperationException("本轮后台仍在运行或确认退出。");
            if (pythonBackend == null || ConfigurationError != "") throw new NotSupportedException(ConfigurationError);
            string missing = pythonBackend.MissingPrerequisite(); if (missing != "") throw new NotSupportedException(missing);
            // Offline package checks do not require the recipient's game. The
            // account runtime validates the exact client before creating it.
            CurrentControl = NewRun("python-" + action); RunDirectory = CurrentControl; CurrentLaunch = null; preflight = action == "preflight";
            pythonOutputClosed = pythonErrorOutputClosed = pythonStopRequested = pythonCleanupConfirmed = false; OfflinePreflightPassed = OfflineStopPassed = false; MaximumUiRefreshMilliseconds = 0;
            string temp = Path.Combine(CurrentControl, "temp"), user = Path.Combine(CurrentControl, "user"); Directory.CreateDirectory(temp); Directory.CreateDirectory(user);
            ProcessStartInfo info = new ProcessStartInfo(pythonBackend.PythonExecutable) { Arguments = "", WorkingDirectory = CurrentControl, UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
            System.Collections.Generic.List<string> remove = new System.Collections.Generic.List<string>();
            foreach (string key in info.EnvironmentVariables.Keys) if (key.StartsWith("GPW_", StringComparison.OrdinalIgnoreCase) || key == "PYTHONPATH" || key == "PYTHONHOME" || key == "PYTHONSTARTUP" || key == "PYTHONINSPECT") remove.Add(key);
            foreach (string key in remove) info.EnvironmentVariables.Remove(key);
            info.EnvironmentVariables["PYTHONUTF8"] = "1"; info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1"; info.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
            info.EnvironmentVariables["TEMP"] = temp; info.EnvironmentVariables["TMP"] = temp; info.EnvironmentVariables["USERPROFILE"] = user; info.EnvironmentVariables["APPDATA"] = Path.Combine(user, "AppData", "Roaming"); info.EnvironmentVariables["LOCALAPPDATA"] = Path.Combine(user, "AppData", "Local");
            consoleLog = new StreamWriter(Path.Combine(CurrentControl, "host-console.txt"), false, new UTF8Encoding(false)); consoleLog.AutoFlush = true;
            try
            {
                ownedJob = new OwnedFacadeJob(); facadeProcess = Lifecycle.Start(info); ownedJob.Add(facadeProcess);
                int ownedPid = facadeProcess.Id; string ownedRun = CurrentControl; pythonTranscript = new PythonBackendTranscript(ownedPid, ownedRun);
                facadeProcess.OutputDataReceived += delegate(object sender, DataReceivedEventArgs args)
                {
                    lock (consoleGate)
                    {
                        if (args.Data == null) { pythonOutputClosed = true; return; }
                        bool accepted = pythonTranscript.TryObserve(args.Data);
                        if (consoleLog != null) consoleLog.WriteLine(accepted ? args.Data : "后台输出未通过本轮离线协议校验；内容未显示。");
                    }
                };
                facadeProcess.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs args) { lock (consoleGate) { if (args.Data == null) { pythonErrorOutputClosed = true; return; } pythonTranscript.OutputError(); if (consoleLog != null) consoleLog.WriteLine("后台标准错误已记录为失败；内容未显示。"); } };
                facadeProcess.BeginOutputReadLine(); facadeProcess.BeginErrorReadLine();
                string bootstrap = pythonBackend.Bootstrap(action, CurrentControl); File.WriteAllText(Path.Combine(CurrentControl, "bootstrap.txt"), bootstrap, Encoding.ASCII);
                facadeProcess.StandardInput.WriteLine(bootstrap); facadeProcess.StandardInput.Close(); Stage = "正在检查离线后台（游戏未启动）";
            }
            catch { if (ownedJob != null) { ownedJob.Dispose(); ownedJob = null; } Lifecycle.StopOwned(0); facadeProcess = null; CloseConsole(); throw; }
        }
        private string PythonBackendDisplayLog()
        {
            lock (consoleGate)
            {
                if (pythonTranscript == null) return "";
                StringBuilder display = new StringBuilder("本轮仅检查独立离线后台，游戏未启动。");
                if (pythonTranscript.Ready) display.Append("\r\n后台连接检查已通过。");
                else display.Append("\r\n登录与会话检查尚未通过。");
                if (pythonTranscript.Stopped && pythonTranscript.FixturesRemoved) display.Append("\r\n后台已报告测试数据清理完成。");
                if (pythonCleanupConfirmed) display.Append("\r\n本轮后台已退出，两个测试端点已确认拒绝连接。");
                else if (pythonExitCheck != null) display.Append("\r\n正在确认后台退出和测试端点关闭。");
                else if (Lifecycle.Record.HasExitCode) display.Append("\r\n本轮后台已结束，完整收束尚未确认。");
                if (pythonTranscript.Error) display.Append("\r\n本轮后台未通过验证，详细记录保存在本轮日志目录。");
                else if (pythonTranscript.Cancelled) display.Append("\r\n本轮检查已取消。");
                return display.ToString();
            }
        }
        internal static Task<bool> BeginPythonExitConfirmation(PythonBackendTranscript transcript, int exitCode) { return Task.Run(() => transcript != null && transcript.Passed(exitCode)); }
        private void RefreshPythonBackend()
        {
            bool finished = facadeProcess != null && facadeProcess.HasExited;
            lock (consoleGate)
            {
                if (pythonTranscript != null && pythonTranscript.Error) Stage = "离线后台检查失败（游戏未启动）";
                else if (pythonTranscript != null && pythonTranscript.Ready && !pythonTranscript.Stopped) Stage = "离线服务就绪（游戏未启动）";
                if (finished && (!pythonOutputClosed || !pythonErrorOutputClosed)) return; // Do not turn an undrained exit into success.
            }
            if (finished)
            {
                facadeProcess = null; Lifecycle.Poll(); if (ownedJob != null) { ownedJob.Dispose(); ownedJob = null; }
                CloseConsole();
                // The actual local connection-refused observation can take two
                // seconds per endpoint on this Windows build. Keep it off the
                // WinForms timer thread and start it only once for this run.
                PythonBackendTranscript transcript = pythonTranscript; int exitCode = Lifecycle.Record.ExitCode;
                pythonExitCheck = BeginPythonExitConfirmation(transcript, exitCode);
            }
            if (pythonExitCheck != null)
            {
                if (!pythonExitCheck.IsCompleted) Stage = "正在确认后台退出与端点关闭（游戏未启动）";
                else
                {
                    bool clean = pythonExitCheck.Status == TaskStatus.RanToCompletion && pythonExitCheck.Result;
                    pythonCleanupConfirmed = clean;
                    OfflinePreflightPassed = preflight && clean && !pythonStopRequested;
                    Stage = OfflinePreflightPassed ? "离线后台预检通过（游戏未启动）" : clean && !preflight ? "离线后台已停止（游戏未启动）" : pythonTranscript != null && pythonTranscript.Cancelled ? "离线后台检查已取消（游戏未启动）" : "离线后台未通过完整预检（游戏未启动）";
                    pythonExitCheck = null;
                }
            }
            if (!String.IsNullOrEmpty(CurrentControl)) LogText = PythonBackendDisplayLog();
        }
        private void StopPythonBackend()
        {
            if (!Lifecycle.Active) return;
            pythonStopRequested = true; OfflinePreflightPassed = false;
            File.WriteAllText(Path.Combine(CurrentControl, "stop-requested"), "owned offline backend stop", Encoding.ASCII);
            Lifecycle.StopOwned(5000); facadeProcess = null;
            if (ownedJob != null) { ownedJob.Dispose(); ownedJob = null; }
            Stopwatch drain = Stopwatch.StartNew();
            while (drain.ElapsedMilliseconds < 1000)
            {
                lock (consoleGate) { if (pythonOutputClosed && pythonErrorOutputClosed) break; }
                System.Threading.Thread.Sleep(10);
            }
            lock (consoleGate) { if (!pythonOutputClosed || !pythonErrorOutputClosed) pythonTranscript.OutputError(); }
            OfflineStopPassed = !Lifecycle.Record.HostTerminated && pythonTranscript != null && pythonTranscript.Passed(Lifecycle.Record.ExitCode);
            pythonCleanupConfirmed = OfflineStopPassed;
            CloseConsole(); LogText = PythonBackendDisplayLog();
            Stage = OfflineStopPassed ? "离线后台已停止（游戏未启动）" : "本轮后台已结束，完整收束状态需复核（游戏未启动）";
        }
    }
}
