using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace Gpw.Client
{
    // Keep the classic launcher usable even when the browser runtime is unavailable.
    internal static class WebViewRuntime
    {
        private static bool registered;
        private static IntPtr loader;
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr LoadLibraryEx(string path, IntPtr file, uint flags);

        internal static void Register()
        {
            if (registered) return;
            registered = true;
            AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs args)
            {
                string name = new AssemblyName(args.Name).Name;
                if (name != "Microsoft.Web.WebView2.Core" && name != "Microsoft.Web.WebView2.WinForms") return null;
                return Assembly.Load(Read("TFD.WebView2." + name + ".dll"));
            };
        }

        internal static byte[] Read(string resource)
        {
            using (Stream input = typeof(WebViewRuntime).Assembly.GetManifestResourceStream(resource))
            {
                if (input == null) throw new FileNotFoundException("启动器界面组件缺失：" + resource);
                using (MemoryStream output = new MemoryStream()) { input.CopyTo(output); return output.ToArray(); }
            }
        }

        internal static void Prepare(string dataDirectory)
        {
            Register();
            if (loader != IntPtr.Zero) return;
            byte[] bytes = Read("TFD.WebView2.WebView2Loader.dll");
            string directory = SafePath.Data(Path.Combine(dataDirectory, "webview2-sdk-1.0.4370.26"));
            Directory.CreateDirectory(directory);
            string path = Path.Combine(directory, "WebView2Loader.dll");
            bool matches = false;
            if (File.Exists(path))
                using (SHA256 sha = SHA256.Create()) matches = Convert.ToBase64String(sha.ComputeHash(File.ReadAllBytes(path))) == Convert.ToBase64String(sha.ComputeHash(bytes));
            if (!matches)
            {
                string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try { File.WriteAllBytes(temporary, bytes); if (File.Exists(path)) File.Replace(temporary, path, null); else File.Move(temporary, path); }
                finally { if (File.Exists(temporary)) File.Delete(temporary); }
            }
            loader = LoadLibraryEx(path, IntPtr.Zero, 0x00000100 | 0x00000800);
            if (loader == IntPtr.Zero) throw new IOException("无法载入界面组件（" + Marshal.GetLastWin32Error() + "）。");
        }
    }
}
