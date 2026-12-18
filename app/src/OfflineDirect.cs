using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Xml;

namespace Gpw.Client
{
    public sealed class OfflineRuntimeSettings
    {
        public string ClientExecutable = "", SaveDirectory = @"data\launcher";
        public bool EchoCompatibility;
    }
    internal static class OfflinePreferences
    {
        internal static string FilePath { get { return Path.Combine(PythonBackendSettings.DesktopRoot,@"config\runtime.local.xml"); } }
        internal static OfflineRuntimeSettings Load() { OfflineRuntimeSettings value=File.Exists(FilePath) ? XmlDisk.Read<OfflineRuntimeSettings>(FilePath) : new OfflineRuntimeSettings(); if(String.IsNullOrEmpty(value.SaveDirectory)) value.SaveDirectory=@"data\launcher"; return value; }
        internal static string DefaultSave { get { return Path.Combine(PythonBackendSettings.DesktopRoot,@"data\launcher"); } }
        internal static void PrepareDefaultDirectory()
        {
            if(!File.Exists(FilePath) || String.IsNullOrEmpty(XmlDisk.Read<OfflineRuntimeSettings>(FilePath).SaveDirectory)) Directory.CreateDirectory(DefaultSave);
        }
        internal static string Resolve(string value) { return String.IsNullOrEmpty(value) ? "" : SafePath.Local(Path.IsPathRooted(value) ? value : Path.GetFullPath(Path.Combine(PythonBackendSettings.DesktopRoot,value))); }
        private static string StorePath(string path) { string root=PythonBackendSettings.DesktopRoot; return SafePath.Within(path,root) ? path.Substring(root.Length+1) : path; }
        internal static void Game(string path) { OfflineRuntimeSettings value=Load(); value.ClientExecutable=StorePath(path); XmlDisk.Save(FilePath,value,false); }
        internal static void SaveFolder(string path) { OfflineRuntimeSettings value=Load(); value.SaveDirectory=StorePath(path); XmlDisk.Save(FilePath,value,false); }
        internal static void Echo(bool enabled) { OfflineRuntimeSettings value=Load(); value.EchoCompatibility=enabled; XmlDisk.Save(FilePath,value,false); }
    }

    internal sealed partial class DirectLocalRuntime
    {
        private bool directSession;
        private bool directOutputDone, directErrorDone;
        internal string SelectedSave { get { return OfflinePreferences.Resolve(OfflinePreferences.Load().SaveDirectory); } }
        internal bool EchoTest { get { return OfflinePreferences.Load().EchoCompatibility; } }
        internal void SetEchoTest(bool enabled) { if (Lifecycle.Active) throw new InvalidOperationException("请先停止本局，再切换测试选项。"); OfflinePreferences.Echo(enabled); }
        internal bool DirectAvailable { get { return ConfigurationError=="" && File.Exists(ClientEntry) && Directory.Exists(SelectedSave) && File.Exists(Path.Combine(SelectedSave,"launcher-accounts.sqlite3")); } }

        private void StartDirectCommand(string action,string folder)
        {
            if (Lifecycle.Active || OfflineExitConfirmationPending) throw new InvalidOperationException("请先停止当前操作。");
            CurrentControl=NewRun("offline-"+action);RunDirectory=CurrentControl;directSession=true;
            directOutputDone=directErrorDone=false;
            ProcessStartInfo info=new ProcessStartInfo(PythonBackendSettings.FixedPython) { Arguments="",WorkingDirectory=CurrentControl,UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8 };
            info.EnvironmentVariables.Remove("PYTHONPATH");info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables["PYTHONUTF8"]="1";info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
            consoleLog=new StreamWriter(Path.Combine(CurrentControl,"host-console.txt"),false,new UTF8Encoding(false));consoleLog.AutoFlush=true;
            try
            {
                ownedJob=new OwnedFacadeJob();facadeProcess=Lifecycle.Start(info);ownedJob.Add(facadeProcess);
                int pid=facadeProcess.Id;string ownedRun=CurrentControl;
                facadeProcess.OutputDataReceived+=delegate(object sender,DataReceivedEventArgs args) {
                    lock(consoleGate) {
                        if(args.Data==null){directOutputDone=true;return;}
                        if(consoleLog!=null)consoleLog.WriteLine(args.Data);
                        try {
                            XmlDocument doc=new XmlDocument { XmlResolver=null };doc.LoadXml(args.Data);XmlElement e=doc.DocumentElement;
                            if(e.Name!="offline"||e.GetAttribute("pid")!=pid.ToString()||e.GetAttribute("run")!=ownedRun)return;
                            string message=e.GetAttribute("message");
                            if(message!=""){Stage=message;LogText=message;}
                            if(e.GetAttribute("state")=="started")Stage="游戏已启动";
                        } catch(XmlException) { /* Observation failure does not stop the game. */ }
                    }
                };
                facadeProcess.ErrorDataReceived+=delegate(object sender,DataReceivedEventArgs args) { lock(consoleGate) { if(args.Data==null){directErrorDone=true;return;}if(consoleLog!=null)consoleLog.WriteLine(args.Data); } };
                facadeProcess.BeginOutputReadLine();facadeProcess.BeginErrorReadLine();
                string bootstrap="import sys;sys.path.insert(0,"+LaunchSnapshot.PythonString(PythonBackendSettings.DesktopRoot)+");from offline_entry import main;sys.exit(main("+LaunchSnapshot.PythonString(action)+","+LaunchSnapshot.PythonString(CurrentControl)+","+LaunchSnapshot.PythonString(folder)+"))";
                facadeProcess.StandardInput.WriteLine(bootstrap);facadeProcess.StandardInput.Close();
            }
            catch { if(ownedJob!=null){ownedJob.Dispose();ownedJob=null;}Lifecycle.StopOwned(0);directSession=false;throw; }
        }

        internal void PrepareOfflineProfile(string folder)
        {
            folder=SafePath.Local(folder);
            StartDirectCommand("prepare-profile",folder);
            CompleteProfileCommand(folder);
        }
        internal System.Collections.Generic.List<LegacySaveCandidate> ReadLegacyCandidates(string source)
        {
            StartDirectCommand("inspect-legacy",SafePath.Local(source));
            XmlElement result=AwaitProfileReceipt();
            return new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.List<LegacySaveCandidate>>(result.SelectSingleNode("candidates_json").InnerText);
        }
        internal void ImportOfflineProfile(string source,string sourceFingerprint,string expectedGameName)
        {
            var request=new System.Collections.Generic.Dictionary<string,string> { {"source",SafePath.Local(source)}, {"source_fingerprint",sourceFingerprint}, {"expected_game_name",expectedGameName} };
            string input=new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(request);
            try { StartDirectCommand("import-legacy",input); }
            finally { request.Clear();input=null; }
            CompleteProfileCommand(OfflinePreferences.DefaultSave);
        }
        private void CompleteProfileCommand(string folder)
        {
            XmlElement root=AwaitProfileReceipt();
            string selected=root.SelectSingleNode("directory").InnerText;
            if(!SafePath.Local(selected).Equals(folder,StringComparison.OrdinalIgnoreCase))throw new IOException("存档目录回读不一致，未切换。");
            OfflinePreferences.SaveFolder(folder);
            Stage=root["requires_test_copy"]!=null && String.Equals(root["requires_test_copy"].InnerText,"true",StringComparison.OrdinalIgnoreCase)
                ? "已选择旧来源（785335 或更早的 782063），请创建独立测试档后启动。" : "存档目录已选择";
        }
        private XmlElement AwaitProfileReceipt()
        {
            if(!facadeProcess.WaitForExit(30000)){StopDirectSession();throw new IOException("存档准备超时；没有切换目录。");}
            // Wait for this command's redirected output before its receipt is read.
            facadeProcess.WaitForExit();RefreshDirectSession();
            string receipt=Path.Combine(CurrentControl,"offline-result.xml");
            XmlDocument doc=new XmlDocument { XmlResolver=null };doc.Load(receipt);XmlElement root=doc.DocumentElement;
            if(root.Name!="offlineResult"||root.GetAttribute("pid")!=Lifecycle.Record.Pid.ToString()||root.GetAttribute("success")!="true"||Lifecycle.Record.ExitCode!=0)
                throw new InvalidOperationException(doc.SelectSingleNode("/offlineResult/error")==null?"存档准备未通过。":doc.SelectSingleNode("/offlineResult/error").InnerText);
            return root;
        }
        internal void LaunchDirectOffline()
        {
            if(!DirectAvailable)throw new InvalidOperationException("请先选择同版 M1 程序和兼容存档目录。");
            Inspect();StartDirectCommand(CheckMode.Passive?"launch-plan":"launch","");Stage="正在准备离线游戏…";
        }
        private void RefreshDirectSession()
        {
            if(facadeProcess==null||!facadeProcess.HasExited)return;
            lock(consoleGate){if(!directOutputDone||!directErrorDone)return;}
            facadeProcess=null;Lifecycle.Poll();CloseConsole();if(ownedJob!=null){ownedJob.Dispose();ownedJob=null;}
            directSession=false;
            Stage=Lifecycle.Record.ExitCode==0?"本轮操作已结束":"本轮操作未完成，请查看日志";
        }
        private void StopDirectSession()
        {
            if(!Lifecycle.Active)return;
            File.WriteAllText(Path.Combine(CurrentControl,"stop-requested"),"owned offline stop",Encoding.ASCII);
            Lifecycle.StopOwned(25000);facadeProcess=null;if(ownedJob!=null){ownedJob.Dispose();ownedJob=null;}CloseConsole();directSession=false;
            Stage=Lifecycle.Record.HostTerminated?"已由启动器收束本局；不代表正常保存退出":"本局后台已停止";
        }
    }
}
