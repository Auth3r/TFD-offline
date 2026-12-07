using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Xml;

namespace Gpw.Updates
{
    internal static class UpdateProcesses
    {
        [DllImport("kernel32.dll", SetLastError = true)] static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool QueryFullProcessImageName(IntPtr process, int flags, StringBuilder text, ref int size);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr value);
        internal static string Image(int pid)
        {
            IntPtr handle = OpenProcess(0x1000, false, pid); if (handle == IntPtr.Zero) return "";
            try { int size = 32768; var text = new StringBuilder(size); return QueryFullProcessImageName(handle, 0, text, ref size) ? Path.GetFullPath(text.ToString()) : ""; }
            finally { CloseHandle(handle); }
        }
        internal static string BlockReason(string root)
        {
            string game = "", config = UpdatePaths.Child(root, "config/runtime.local.xml");
            if (File.Exists(config))
            {
                if (new FileInfo(config).Length > 65536) throw new InvalidDataException("游戏配置过大，无法确认安装等待条件。");
                var doc = new XmlDocument { XmlResolver = null };
                using (var reader = XmlReader.Create(config, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null })) doc.Load(reader);
                var value = doc.SelectSingleNode("/OfflineRuntimeSettings/ClientExecutable");
                if (value != null && value.InnerText.Trim().Length != 0) game = UpdatePaths.ResolveFinalPath(Path.IsPathRooted(value.InnerText.Trim()) ? value.InnerText.Trim() : Path.Combine(root, value.InnerText.Trim()));
            }
            int self = Process.GetCurrentProcess().Id;
            string runtime = UpdatePaths.Child(root, "runtime/python.exe"), runtimeW = UpdatePaths.Child(root, "runtime/pythonw.exe"), launcher = UpdatePaths.Child(root, "app/bin/GPW.Client.exe");
            foreach (var process in Process.GetProcesses())
            {
                using (process)
                {
                    if (process.Id == self) continue;
                    string image = Image(process.Id); if (image.Length == 0) continue;
                    if (String.Equals(image, runtime, StringComparison.OrdinalIgnoreCase) || String.Equals(image, runtimeW, StringComparison.OrdinalIgnoreCase)) return "本目录的本地服务仍在运行，正在等待其正常结束。";
                    if (String.Equals(image, launcher, StringComparison.OrdinalIgnoreCase)) return "本目录的启动器仍在运行，正在等待其关闭。";
                    if (game.Length != 0 && String.Equals(image, game, StringComparison.OrdinalIgnoreCase)) return "所选游戏仍在运行，正在等待用户正常退出。";
                }
            }
            return "";
        }
        internal static void WaitParent(int pid, long createdTicks, string image, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            bool reported = false;
            while (true)
            {
                cancellation.ThrowIfCancellationRequested();
                try
                {
                    using (var process = Process.GetProcessById(pid))
                    {
                        if (process.HasExited || process.StartTime.ToUniversalTime().Ticks != createdTicks) return;
                        string current = Image(pid);
                        if (current.Length == 0) throw new IOException("无法确认交接启动器的进程身份，尚未安装。");
                        if (!String.Equals(current, image, StringComparison.OrdinalIgnoreCase)) return;
                    }
                }
                catch (ArgumentException) { return; }
                if (!reported) { UpdatePaths.Report(progress, "Waiting", "等待交接的启动器正常退出；不会终止任何进程。"); reported = true; }
                Thread.Sleep(200);
            }
        }
        internal static void WaitIdle(string root, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            string last = null;
            while (true)
            {
                cancellation.ThrowIfCancellationRequested(); string reason = BlockReason(root); if (reason.Length == 0) return;
                if (reason != last) { UpdatePaths.Report(progress, "Waiting", reason); last = reason; }
                Thread.Sleep(250);
            }
        }
    }
}
