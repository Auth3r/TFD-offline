using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;

namespace Gpw.Client
{
    public sealed class LegacyRequest { public string Operation = "convert", Source = ""; }
    public sealed class LegacyResult { public bool Success; public string Profile = "", Message = ""; }
    internal sealed class LegacySaveService : IDisposable
    {
        private OwnedFacadeJob job;
        public string ControlDirectory { get; private set; }
        public static string ProfilesRoot { get { return SafePath.Data(Path.Combine(RuntimePaths.ProjectRoot, "data", "imports")); } }
        public Task<LegacyResult> Convert(string source)
        {
            source = SafePath.Local(source);
            if (!File.Exists(source)) throw new FileNotFoundException("所选旧存档不存在。", source);
            ControlDirectory = SafePath.Data(Path.Combine(RuntimePaths.ProjectRoot, "data", "legacy-controls", Guid.NewGuid().ToString("N")));
            Directory.CreateDirectory(ControlDirectory);
            string requestFile = Path.Combine(ControlDirectory, "request.xml");
            XmlDisk.Save(requestFile, new LegacyRequest { Source = source }, true);
            return Task.Run(delegate
            {
                string python = ResolvePython();
                string script = Path.Combine(RuntimePaths.ProjectRoot, "tools", "legacy-save-manager.py");
                if (!File.Exists(script)) throw new FileNotFoundException("缺少旧存档转换工具，请恢复完整成员包。", script);
                ProcessStartInfo info = new ProcessStartInfo(python) { Arguments = "", WorkingDirectory = ControlDirectory, UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
                info.EnvironmentVariables["PYTHONUTF8"] = "1";
                info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
                string windows = System.Environment.GetFolderPath(System.Environment.SpecialFolder.Windows);
                info.EnvironmentVariables["PATH"] = Path.Combine(windows, "System32") + ";" + windows + ";" + info.EnvironmentVariables["PATH"];
                job = new OwnedFacadeJob();
                using (Process process = Process.Start(info))
                {
                    try
                    {
                        job.Add(process);
                        var output = process.StandardOutput.ReadToEndAsync(); var error = process.StandardError.ReadToEndAsync();
                        string bootstrap = "import sys,runpy;sys.path.insert(0," + LaunchSnapshot.PythonString(Path.GetDirectoryName(script)) + ");sys.argv=[" + LaunchSnapshot.PythonString(script) + ",'--request'," + LaunchSnapshot.PythonString(requestFile) + "];runpy.run_path(" + LaunchSnapshot.PythonString(script) + ",run_name='__main__')";
                        process.StandardInput.WriteLine(bootstrap); process.StandardInput.Close();
                        if (!process.WaitForExit(90000)) { job.Dispose(); job = null; process.WaitForExit(); throw new IOException("旧存档转换超时，原档没有被覆盖。详情：" + ControlDirectory); }
                        File.WriteAllText(Path.Combine(ControlDirectory, "console.txt"), output.Result + error.Result, new UTF8Encoding(false));
                        string resultFile = Path.Combine(ControlDirectory, "result.xml");
                        if (!File.Exists(resultFile)) throw new IOException("转换未返回结果，请查看：" + ControlDirectory);
                        LegacyResult result = XmlDisk.Read<LegacyResult>(resultFile);
                        if (process.ExitCode != 0) result.Success = false;
                        return result;
                    }
                    finally { if (!process.HasExited) process.Kill(); if (job != null) { job.Dispose(); job = null; } }
                }
            });
        }
        private static bool UsablePython(string path)
        {
            if (!File.Exists(path)) return false;
            ProcessStartInfo info = new ProcessStartInfo(SafePath.Local(path), "-I -B -X utf8 -c \"import sys;sys.exit(0 if sys.version_info >= (3,12) else 2)\"") { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
            try { using (Process process = Process.Start(info)) { var output = process.StandardOutput.ReadToEndAsync(); var error = process.StandardError.ReadToEndAsync(); if (!process.WaitForExit(5000)) { process.Kill(); process.WaitForExit(); return false; } return process.ExitCode == 0 && output.Result.Length < 4096 && error.Result.Length < 4096; } }
            catch (System.ComponentModel.Win32Exception) { return false; }
        }
        internal static string ResolvePython()
        {
            string configured = RuntimePaths.Python;
            if (UsablePython(configured)) return configured;
            string script = Path.Combine(RuntimePaths.ProjectRoot, "tools", "member-environment.ps1");
            if (File.Exists(script))
            {
                string command = "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); . '" + script.Replace("'", "''") + "'; Get-MemberPythonCandidates '" + RuntimePaths.ProjectRoot.Replace("'", "''") + "'";
                string powershell = Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe");
                ProcessStartInfo info = new ProcessStartInfo(powershell, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand " + System.Convert.ToBase64String(Encoding.Unicode.GetBytes(command))) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8 };
                using (Process process = Process.Start(info))
                {
                    var output = process.StandardOutput.ReadToEndAsync(); var error = process.StandardError.ReadToEndAsync();
                    if (!process.WaitForExit(15000)) { process.Kill(); process.WaitForExit(); throw new IOException("环境自动检测超时，原档未修改。"); }
                    foreach (string line in output.Result.Split(new[] {'\r','\n'}, StringSplitOptions.RemoveEmptyEntries))
                        if (UsablePython(line.Trim())) return SafePath.Local(line.Trim());
                    if (error.Result.Length > 65536) throw new IOException("环境自动检测失败。");
                }
            }
            throw new InvalidOperationException("未找到现有的 Python 3.12 或以上环境。请先运行启动器已有的环境配置，再重新转换；不需要选择游戏。");
        }
        public static void OpenResult(string directory)
        {
            directory = SafePath.Data(directory);
            if (!SafePath.Within(directory, ProfilesRoot) || !File.Exists(Path.Combine(directory, "accounts.sqlite3"))) throw new IOException("转换结果不存在。");
            Process.Start(new ProcessStartInfo(directory) { UseShellExecute = true });
        }
        public void Dispose() { if (job != null) { job.Dispose(); job = null; } }
    }
}
