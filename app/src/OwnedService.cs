using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Xml;

namespace Gpw.Client
{
    public sealed class OwnedServiceSettings
    {
        public int Schema = 1;
        public string PythonExecutable = ""; // Empty uses the runtime selected for this installation.
    }
    public sealed class OwnedServiceRecord
    {
        public string State = "STOPPED", InstanceId = "", Error = "", ObservedUtc = "";
        public int WorkerPid, HealthPort, HttpStatus;
        public bool Ready, HasExitCode;
        public int ExitCode;
    }
    // Consumes the inherited Round 4 manager, not a game transport.
    internal sealed class OwnedServiceSession : IDisposable
    {
        public static string Root { get { return RuntimePaths.AppRoot; } }
        private readonly string profile, journal;
        private Process bridge;
        private int sequence;
        private readonly object gate = new object();
        public readonly string Workspace;
        public OwnedServiceRecord Record { get; private set; }
        public bool Active { get { return bridge != null; } }
        public OwnedServiceSession(string dataDirectory)
        {
            profile = SafePath.Data(dataDirectory);
            journal = Path.Combine(profile, "owned-service-latest.xml");
            string id;
            using (SHA256 sha = SHA256.Create()) id = BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes((RuntimePaths.Unified && profile.Equals(RuntimePaths.DesktopData, StringComparison.OrdinalIgnoreCase) ? Path.Combine(Root, "bin", "data") : profile).ToUpperInvariant()))).Replace("-", "").ToLowerInvariant();
            Workspace = SafePath.Data(RuntimePaths.Unified ? Path.Combine(RuntimePaths.ProjectRoot, "data", "owned-services", id) : Path.Combine(Root, "services", "workspaces", id));
            Record = new OwnedServiceRecord(); // Never adopt a PID from disk.
        }
        private void Save()
        {
            Record.ObservedUtc = DateTime.UtcNow.ToString("o");
            XmlDisk.Save(journal, Record, false);
        }
        private XmlElement Request(string operation)
        {
            if (bridge == null || bridge.HasExited) throw new IOException("GPW_SERVICE_EXITED");
            string id = (++sequence).ToString(System.Globalization.CultureInfo.InvariantCulture);
            bridge.StandardInput.WriteLine("<request id=\"" + id + "\" op=\"" + operation + "\" />");
            bridge.StandardInput.Flush();
            Task<string> read = bridge.StandardOutput.ReadLineAsync();
            if (!read.Wait(12000)) throw new TimeoutException("GPW_SERVICE_CONTROL_TIMEOUT");
            string line = read.Result;
            if (line == null || line.Length > 8192) throw new IOException("GPW_SERVICE_INVALID_RESPONSE");
            XmlDocument doc = new XmlDocument { XmlResolver = null };
            using (XmlReader reader = XmlReader.Create(new StringReader(line), new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 8192 })) doc.Load(reader);
            XmlElement value = doc.DocumentElement;
            if (value.Name != "reply" || value.GetAttribute("id") != id || value.GetAttribute("bridgePid") != bridge.Id.ToString() || value.GetAttribute("gameAttempted") != "false" || value.GetAttribute("gameConnected") != "false")
                throw new IOException("GPW_SERVICE_RESPONSE_MISMATCH");
            if (value.GetAttribute("ok") != "true") throw new IOException("GPW_SERVICE_FAILED: " + value.GetAttribute("code"));
            return value;
        }
        private void Observe(XmlElement value)
        {
            int pid = Int32.Parse(value.GetAttribute("workerPid")), port = Int32.Parse(value.GetAttribute("healthPort")), http = Int32.Parse(value.GetAttribute("httpStatus"));
            string instance = value.GetAttribute("instanceId");
            bool ready = value.GetAttribute("ready") == "true";
            if (pid <= 0 || port < 1 || port > 65535 || instance.Length != 32 || (http != 200 && http != 503) || ready != (http == 200)) throw new IOException("GPW_SERVICE_INVALID_HEALTH");
            if (Record.InstanceId != "" && (Record.InstanceId != instance || Record.WorkerPid != pid || Record.HealthPort != port)) throw new IOException("GPW_SERVICE_INSTANCE_CHANGED");
            Record.InstanceId = instance; Record.WorkerPid = pid; Record.HealthPort = port;
            Record.HttpStatus = http; Record.Ready = ready; Record.State = ready ? "RUNNING" : "DEGRADED";
            Save();
        }
        public void Start()
        {
            if (PythonBackendSettings.OfflineCandidate) throw new NotSupportedException("本副本只运行已登记的离线 Python 后台。");
            lock (gate)
            {
                if (Active) throw new InvalidOperationException("GPW_SERVICE_ALREADY_RUNNING");
                Record = new OwnedServiceRecord { State = "STARTING" };
                Save();
                try
                {
                    string config = Path.Combine(profile, "service-settings.xml");
                    OwnedServiceSettings settings;
                    if (File.Exists(config))
                    {
                        if (new FileInfo(config).Length > 8192) throw new InvalidDataException("GPW_SERVICE_CONFIG_TOO_LARGE");
                        settings = XmlDisk.Read<OwnedServiceSettings>(config);
                    }
                    else { settings = new OwnedServiceSettings(); XmlDisk.Save(config, settings, false); }
                    if (settings.Schema != 1) throw new InvalidDataException("GPW_SERVICE_CONFIG_VERSION");
                    string python = String.IsNullOrWhiteSpace(settings.PythonExecutable) ? RuntimePaths.Python : RuntimePaths.Resolve("GPW_PYTHON_PATH", settings.PythonExecutable);
                    if (!File.Exists(python)) throw new FileNotFoundException("GPW_PYTHON_NOT_FOUND", python);
                    string consumer = SafePath.Data(Path.Combine(Root, "services", "desktop_consumer.py"));
                    ProcessStartInfo info = new ProcessStartInfo(python, "-B -X utf8 \"" + consumer + "\" --workspace \"" + Workspace + "\"")
                    { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Path.GetDirectoryName(consumer), RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
                    info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
                    info.EnvironmentVariables["TEMP"] = SafePath.Data(Path.Combine(Root, "bin", "temp"));
                    info.EnvironmentVariables["TMP"] = info.EnvironmentVariables["TEMP"];
                    bridge = Process.Start(info);
                    bridge.ErrorDataReceived += delegate { };
                    bridge.BeginErrorReadLine(); sequence = 0;
                    Observe(Request("start"));
                    if (!Record.Ready) throw new IOException("GPW_SERVICE_NOT_READY");
                }
                catch (Exception ex) { Fail(ex); throw; }
            }
        }
        public void Refresh()
        {
            lock (gate) { try { Observe(Request("health")); } catch (Exception ex) { Fail(ex); throw; } }
        }
        private void CloseBridge()
        {
            if (bridge == null) return;
            Process owned = bridge; bridge = null;
            try
            {
                if (!owned.HasExited) owned.StandardInput.Close();
                if (!owned.WaitForExit(12000))
                {
                    owned.Kill(); owned.WaitForExit(3000);
                    throw new IOException("GPW_SERVICE_STOP_UNCONFIRMED");
                }
            }
            finally { owned.Dispose(); }
        }
        private void Fail(Exception ex)
        {
            Record.Ready = false; Record.State = "FAILED"; Record.Error = ex.GetType().Name + ": " + ex.Message;
            try { CloseBridge(); } catch (Exception stop) { Record.Error += " / " + stop.Message; }
            Save();
        }
        public void Stop()
        {
            lock (gate)
            {
                if (!Active) return;
                try
                {
                    XmlElement stopped = Request("stop");
                    if (stopped.GetAttribute("state") != "STOPPED" || stopped.GetAttribute("exitCode") != "0") throw new IOException("GPW_SERVICE_STOP_FAILED");
                    CloseBridge(); Record.State = "STOPPED"; Record.Ready = false;
                    Record.ExitCode = 0; Record.HasExitCode = true; Save();
                }
                catch (Exception ex) { Fail(ex); throw; }
            }
        }
        public void Dispose() { Stop(); }
    }
}
