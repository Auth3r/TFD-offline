using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace Gpw.Client.Tests
{
    // Compiled with the actual P8-derived application library in a new owned layout.
    internal static class ModernIntegrationTests
    {
        private static readonly List<string> checks = new List<string>();
        private static readonly List<HardwareSnapshot> hardwareSamples = new List<HardwareSnapshot>();
        private static void Check(bool value, string name)
        {
            if (!value) throw new InvalidOperationException(name);
            checks.Add(name);
        }
        private static void PumpUntil(Func<bool> done, string operation)
        {
            DateTime limit = DateTime.UtcNow.AddSeconds(30);
            while (!done())
            {
                if (DateTime.UtcNow >= limit) throw new TimeoutException(operation);
                Application.DoEvents(); Thread.Sleep(10);
            }
            Application.DoEvents();
        }
        private static void Wait(Task task)
        {
            PumpUntil(delegate { return task.IsCompleted; }, "UI task completion");
            task.GetAwaiter().GetResult();
        }
        private static string Script(ModernLauncherView view, string code)
        {
            Task<string> task = view.Evaluate(code); Wait(task); return task.GetAwaiter().GetResult();
        }
        private static Control Find(Control parent, string name)
        {
            Control[] found = parent.Controls.Find(name, true);
            if (found.Length != 1) throw new InvalidOperationException("Native control: " + name);
            return found[0];
        }
        private static void Click(ModernLauncherView view, string selector)
        {
            Script(view, "document.querySelector(" + new JavaScriptSerializer().Serialize(selector) + ").click()");
            Application.DoEvents();
        }
        private static void Capture(ModernLauncherView view, string output)
        {
            Script(view, "window.__painted=false;requestAnimationFrame(()=>requestAnimationFrame(()=>window.__painted=true))");
            PumpUntil(delegate { return Script(view, "window.__painted") == "true"; }, "WebView paint");
            Wait(view.Capture(output));
            using (Image image = Image.FromFile(output)) Check(image.Width >= 500 && image.Height >= 400 && new FileInfo(output).Length > 10000, "Real embedded WebView image: " + Path.GetFileName(output));
        }
        private static void ReturnModern(MainWindow window)
        {
            ((Button)Find(window, "settingsNavigation")).PerformClick();
            ((ComboBox)Find(window, "interfaceStyleSelector")).SelectedIndex = 0;
            PumpUntil(delegate { return window.ModernVisible && window.ModernView.Ready; }, "return to modern UI");
        }
        private static void CaptureNative(MainWindow window, string output)
        {
            Application.DoEvents(); window.Refresh();
            using (Bitmap image = new Bitmap(window.Width, window.Height))
            {
                window.DrawToBitmap(image, new Rectangle(Point.Empty, image.Size));
                image.Save(output, System.Drawing.Imaging.ImageFormat.Png);
            }
        }
        private static void BackgroundDecoded(ModernLauncherView view, string path)
        {
            string literal = new JavaScriptSerializer().Serialize(path);
            Script(view, "window.__image=null;(()=>{const i=new Image();i.onload=()=>window.__image=i.naturalWidth>0&&new URL(i.currentSrc).pathname===" + literal + ";i.onerror=()=>window.__image=false;i.src=" + literal + "})()");
            PumpUntil(delegate { return Script(view, "window.__image!==null") == "true"; }, "decode embedded background");
            Check(Script(view, "window.__image") == "true", "Actual background decodes: " + path);
        }
        private static void RunModern(string root, string results)
        {
            ClientApplication app = new ClientApplication(Path.Combine(root, "data", "desktop"));
            app.AcceptNotice(); app.SaveInterfaceStyle("modern");
            using (MainWindow window = new MainWindow(app, true))
            {
                window.Show(); CheckMode.KeepBehind(window);
                PumpUntil(delegate { return window.ModernView != null && window.ModernView.Ready; }, "default saved modern interface");
                ModernLauncherView view = window.ModernView;
                PumpUntil(delegate { return Script(view, "!document.querySelector('[data-action=inspect]').disabled") == "true"; }, "first host state");
                IntPtr handle = window.Handle; DirectLocalRuntime runtime = app.LocalRuntime;
                Check(window.Icon != null, "Original embedded application icon present");
                Check(Script(view, "document.querySelector('.brand-mark img').getAttribute('src')==='assets/game-icon.png'") == "true", "Original game logo retained");
                BackgroundDecoded(view, "/assets/launcher-poster.jpg");
                Check(Script(view, "document.documentElement.dataset.theme==='dark'") == "true", "Default dark appearance");
                Check(Script(view, "document.querySelector('#btn-launch').disabled && document.querySelector('#account-nickname').disabled && document.querySelector('#account-nickname-save').disabled") == "true", "Missing game/account disables launch and rename");
                Check(Script(view, "document.querySelector('[data-bind=accountDatabase]').textContent.endsWith('launcher-accounts.sqlite3') && !document.body.innerText.includes('unused-rust-account')") == "true", "Selected Python save path projected instead of obsolete Rust account");
                Check(Script(view, "document.body.innerText.includes('呵')&&document.body.innerText.includes('狗屁王')&&document.body.innerText.includes('星⭐空')") == "true", "Original credits preserved");
                // Exercise actual host projection and message routing at P8's pending-exit
                // boundary. The unstarted Task is only state; it performs no socket work.
                FieldInfo pending = typeof(DirectLocalRuntime).GetField("pythonExitCheck", BindingFlags.Instance | BindingFlags.NonPublic);
                MethodInfo render = typeof(MainWindow).GetMethod("RenderRuntime", BindingFlags.Instance | BindingFlags.NonPublic);
                pending.SetValue(runtime, new Task<bool>(delegate { return false; }));
                render.Invoke(window, null);
                PumpUntil(delegate { return Script(view, "document.querySelector('[data-action=inspect]').disabled") == "true"; }, "pending-exit host state");
                Check(Script(view, "document.querySelector('#btn-precheck').disabled && document.querySelector('[data-action=choose-client]').disabled && !!document.querySelector('#interface-style')") == "true", "Pending exit blocks gameplay mutation while style remains a settings control");
                string pendingStatus = Find(window, "runtimeStage").Text;
                Script(view, "window.chrome.webview.postMessage({action:'inspect'})"); Wait(Task.Delay(200));
                Check(Find(window, "runtimeStage").Text == pendingStatus && !window.RuntimeOperationBusy, "Direct page message cannot bypass pending-exit host guard");
                pending.SetValue(runtime, null); render.Invoke(window, null);
                PumpUntil(delegate { return Script(view, "!document.querySelector('[data-action=inspect]').disabled") == "true"; }, "restore idle host state");
                Capture(view, Path.Combine(results, "default-dark.png"));
                Click(view, "[data-action=theme][data-value=light]");
                PumpUntil(delegate { return app.Settings.ModernTheme == "light" && Script(view, "document.documentElement.dataset.theme==='light'") == "true"; }, "light theme");
                Check(new ClientApplication(app.DataDirectory).Settings.ModernTheme == "light", "Light appearance survives settings cold read");
                Capture(view, Path.Combine(results, "light.png"));
                string imagePath = Path.Combine(root, "chosen-background.png");
                using (Bitmap image = new Bitmap(640, 360))
                using (Graphics graphics = Graphics.FromImage(image)) { graphics.Clear(Color.Teal); image.Save(imagePath, System.Drawing.Imaging.ImageFormat.Png); }
                byte[] original = File.ReadAllBytes(imagePath);
                app.ImportModernBackground(imagePath); window.RefreshModernAppearance();
                string background = app.Settings.ModernBackgroundId;
                BackgroundDecoded(view, "/appearance/background/" + background + ".png");
                Check(Convert.ToBase64String(File.ReadAllBytes(imagePath)) == Convert.ToBase64String(original), "Background import preserves original image bytes");
                Check(new ClientApplication(app.DataDirectory).Settings.ModernBackgroundId == background, "Custom background selection survives cold read");
                Capture(view, Path.Combine(results, "custom-background.png"));
                Click(view, "[data-page=settings]");
                Click(view, "#page-settings [data-action=clear-background]");
                PumpUntil(delegate { return app.Settings.ModernBackgroundId == ""; }, "restore original poster");
                BackgroundDecoded(view, "/assets/launcher-poster.jpg");
                Click(view, "[data-page=saves]");
                CheckInlineEditor(window, app, view, root, results);
                Check(window.ModernVisible && Script(view, "!document.querySelector('#page-saves').hidden&&!!document.querySelector('#choose-save')&&!!document.querySelector('#open-save')") == "true", "Save management stays inside the modern page");
                Check(Find(window, "legacyConversionNavigation") != null && Find(window, "createTestSave") != null, "P8 import and independent test-save controls retained");
                Check(!Find(window, "accountNicknameInput").Enabled && !Find(window, "accountNicknameSave").Enabled, "Classic inline nickname inherits missing-account guard");
                Capture(view, Path.Combine(results, "modern-saves.png"));
                Click(view, "[data-page=versions]");
                PumpUntil(delegate { return window.ModernVisible && window.CurrentPageForCheck == "versions"; }, "modern signed update management");
                Check(Script(view, "!document.querySelector('#update-import').disabled&&document.querySelector('#update-install').disabled") == "true", "Real signed update import is available in modern UI with install disabled before verification");
                Check(typeof(Gpw.Updates.UpdateInstaller).GetMethod("PrepareRecoveryHandoff", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic) != null, "P8 transaction recovery implementation retained");
                Capture(view, Path.Combine(results, "modern-versions.png"));
                Click(view, "[data-page=settings]");
                PumpUntil(delegate { return window.ModernVisible && window.CurrentPageForCheck == "settings"; }, "modern compatibility settings");
                Script(view, "document.querySelector('#advanced-settings').open=true");
                Check(Script(view, "!!document.querySelector('#echo-compatibility')") == "true" && !Find(window, "observeMinimal").Enabled, "Supported advanced settings stay modern without enabling obsolete native options");
                Check(window.Controls.Find("modernNavigation", true).Length == 0 && Script(view, "document.querySelector('[data-action=classic]')===null") == "true", "Style shortcuts removed from sidebar and modern header");
                Capture(view, Path.Combine(results, "modern-settings.png"));
                Script(view, "document.querySelector('#interface-style').value='classic';document.querySelector('#interface-style').dispatchEvent(new Event('change',{bubbles:true}))");
                PumpUntil(delegate { return !window.ModernVisible; }, "classic chosen from settings");
                Check(window.CurrentPageForCheck == "settings" && new ClientApplication(app.DataDirectory).Settings.InterfaceStyle == "classic", "Settings-only style switch retains page and survives cold settings read");
                ReturnModern(window);
                Check(window.Handle == handle && Object.ReferenceEquals(runtime, app.LocalRuntime), "Switching interfaces retains the same native window and runtime");
                PumpUntil(delegate { return window.CurrentHardware != null && window.CurrentHardware.sequence >= 2 && window.CurrentHardware.cpuPercent.HasValue; }, "two actual hardware samples");
                Check(window.CurrentHardware.memoryPercent.HasValue && window.CurrentHardware.diskPercent.HasValue, "Actual CPU/memory/disk sampling retained");
                hardwareSamples.Add(window.CurrentHardware);
                int priorSequence = window.CurrentHardware.sequence;
                PumpUntil(delegate { return window.CurrentHardware.sequence > priorSequence; }, "next real hardware sample");
                hardwareSamples.Add(window.CurrentHardware);
                if (!String.IsNullOrEmpty(System.Environment.GetEnvironmentVariable("TFD_TEST_EXPECT_GPU")))
                    Check(window.CurrentHardware.gpuTemperature.HasValue && window.CurrentHardware.gpuName.IndexOf(System.Environment.GetEnvironmentVariable("TFD_TEST_EXPECT_GPU"), StringComparison.OrdinalIgnoreCase) >= 0, "Expected local GPU actual temperature available");
                Check(Script(view, "window.TFD.errors.length===0") == "true", "No WebView script errors");
                string sharedReadProbe = Path.Combine(root, "temp-xml-share.xml");
                XmlDisk.Save(sharedReadProbe, new OfflineRuntimeSettings { SaveDirectory = @"data\launcher", EchoCompatibility = true }, false);
                try
                {
                    using (FileStream sharedWriter = new FileStream(sharedReadProbe, FileMode.Open, FileAccess.ReadWrite, FileShare.ReadWrite | FileShare.Delete))
                    {
                        Check(XmlDisk.Read<OfflineRuntimeSettings>(sharedReadProbe).EchoCompatibility, "XmlDisk.Read succeeds alongside FileShare.ReadWrite writer");
                    }
                }
                finally { if (File.Exists(sharedReadProbe)) File.Delete(sharedReadProbe); }
                view.Suspend("Independent UI observation failure");
                PumpUntil(delegate { return !window.ModernVisible; }, "observer failure returns classic");
                Check(((ComboBox)Find(window, "interfaceStyleSelector")).SelectedIndex == 1 && app.Settings.InterfaceStyle == "modern", "Fallback to classic syncs interface selector while retaining modern setting");
                Check(Object.ReferenceEquals(runtime, app.LocalRuntime) && !runtime.Lifecycle.Active && runtime.Lifecycle.Record.Pid == 0, "UI failure preserves idle lifecycle and launches no process");
                Check(Gpw.Updates.ReleaseIdentity.Version == ProductInfo.Version && ProductInfo.Version != "0.2.0", "P8-derived release identity preserved");
                Check(!File.Exists(Path.Combine(root, "config", "runtime.local.xml")) && !File.Exists(Path.Combine(root, "data", "launcher", "launcher-accounts.sqlite3")), "Viewing UI does not initialize account or rewrite shared launch configuration");
                window.Close();
            }
        }
        private static void CheckInlineEditor(MainWindow window, ClientApplication app, ModernLauncherView view, string root, string results)
        {
            Check(Script(view, "document.querySelectorAll('#page-saves input[type=text]').length===1 && !document.querySelector('#account-nickname').readOnly") == "true", "Save page contains one editable nickname field");
            Check(typeof(MainWindow).Assembly.GetType("Gpw.Client.AccountRenameWindow") == null, "Old modal rename window removed");
            Check(Script(view, "document.querySelector('#account-nickname-reload').hidden") == "true", "Normal nickname editor has no extra reload action");
            int forms = Application.OpenForms.Count;
            string directory = app.LocalRuntime.SelectedSave;
            string marker = Path.Combine(directory, "launcher-accounts.sqlite3");
            string configuration = Path.Combine(root, "config", "runtime.local.xml");
            Check(!File.Exists(marker) && !File.Exists(configuration), "UI draft fixture owns new empty paths");
            byte[] markerBytes = Encoding.UTF8.GetBytes("Only an existence marker for UI state; not a database.");
            using (FileStream output = new FileStream(marker, FileMode.CreateNew, FileAccess.Write)) output.Write(markerBytes, 0, markerBytes.Length);
            Action<string, object> set = delegate(string name, object value) { typeof(MainWindow).GetField(name, BindingFlags.Instance | BindingFlags.NonPublic).SetValue(window, value); };
            MethodInfo render = typeof(MainWindow).GetMethod("RenderRuntime", BindingFlags.Instance | BindingFlags.NonPublic);
            try
            {
                // Only account-info state is supplied here. No successful persistence is
                // claimed from this marker; the real V15/Python/SQLite check is separate.
                set("nicknameAttempted", true);
                set("nicknameInfo", new AccountRenameInfo { Directory = directory, Uid = 991122, GameName = "示例原名" });
                set("nicknameDraft", "示例原名");
                set("nicknameVersion", (long)typeof(MainWindow).GetField("nicknameVersion", BindingFlags.Instance | BindingFlags.NonPublic).GetValue(window) + 1);
                render.Invoke(window, null);
                PumpUntil(delegate { return Script(view, "document.querySelector('#account-nickname').value==='示例原名'&&!document.querySelector('#account-nickname').disabled") == "true"; }, "inline loaded account-info state");
                Check(String.IsNullOrEmpty(app.LocalRuntime.ClientEntry), "Inline account editing has no M1 selection prerequisite");
                Script(view, "document.querySelector('#account-nickname').value='中文草稿🌟';document.querySelector('#account-nickname').dispatchEvent(new Event('input',{bubbles:true}))");
                PumpUntil(delegate { return Script(view, "!document.querySelector('#account-nickname-save').disabled") == "true"; }, "draft enables inline save");
                // The local composition has not reached the host yet. A real host poll
                // of the older value must not overwrite this in-progress input.
                Script(view, "document.querySelector('#account-nickname').value='中文草稿🌟继续输入'");
                render.Invoke(window, null); Wait(Task.Delay(1200));
                Check(Script(view, "document.querySelector('#account-nickname').value==='中文草稿🌟继续输入'") == "true", "Hardware and runtime polling preserve in-progress nickname draft");
                Script(view, "document.querySelector('#account-nickname').dispatchEvent(new Event('input',{bubbles:true}))");
                PumpUntil(delegate { return Script(view, "!document.querySelector('#account-nickname-save').disabled") == "true"; }, "host acknowledges newest draft");
                Capture(view, Path.Combine(results, "inline-nickname-draft.png"));
                VerifyLegacyFirstClick(window, app, view, "#page-saves [data-action=legacy]", results);
                ReturnModern(window);
                FieldInfo pending = typeof(DirectLocalRuntime).GetField("pythonExitCheck", BindingFlags.Instance | BindingFlags.NonPublic);
                pending.SetValue(app.LocalRuntime, new Task<bool>(delegate { return false; })); render.Invoke(window, null);
                PumpUntil(delegate { return Script(view, "document.querySelector('#account-nickname').disabled&&document.querySelector('#account-nickname-save').disabled") == "true"; }, "pending exit locks nickname field and save");
                Check(Script(view, "document.querySelector('#account-nickname').value==='中文草稿🌟继续输入'") == "true", "Pending exit preserves typed nickname");
                pending.SetValue(app.LocalRuntime, null); render.Invoke(window, null);
                PumpUntil(delegate { return Script(view, "!document.querySelector('#account-nickname-save').disabled") == "true"; }, "idle restores inline save");
                Click(view, "#account-nickname-save");
                PumpUntil(delegate { return Script(view, "document.querySelector('#account-nickname-status').textContent.includes('未保存')&&!document.querySelector('#account-nickname-reload').hidden") == "true"; }, "missing backend failure stays inline");
                Check(Script(view, "document.querySelector('#account-nickname').value==='中文草稿🌟继续输入'") == "true" && Application.OpenForms.Count == forms && window.ModernVisible, "Save error retains draft on the same page without a new modal");
                Capture(view, Path.Combine(results, "inline-nickname-error.png"));
                string oldContext = ((long)typeof(MainWindow).GetField("nicknameContext", BindingFlags.Instance | BindingFlags.NonPublic).GetValue(window)).ToString(System.Globalization.CultureInfo.InvariantCulture);
                OfflinePreferences.SaveFolder(Path.Combine(root, "data", "other-ui-save")); render.Invoke(window, null);
                PumpUntil(delegate { return Script(view, "document.querySelector('#account-nickname').value===''") == "true"; }, "selected-save change clears old-account field");
                string message = new JavaScriptSerializer().Serialize(new { context = oldContext, draft = "迟到旧档输入" });
                Script(view, "window.chrome.webview.postMessage({action:'nickname-draft',value:" + new JavaScriptSerializer().Serialize(message) + "});window.chrome.webview.postMessage({action:'nickname-save',value:" + new JavaScriptSerializer().Serialize(message) + "})"); Wait(Task.Delay(200));
                Check(Script(view, "document.querySelector('#account-nickname').value===''&&document.querySelector('#account-nickname-save').disabled") == "true" && Application.OpenForms.Count == forms, "Late draft and save from previous selected account are ignored");
                Check(Convert.ToBase64String(File.ReadAllBytes(marker)) == Convert.ToBase64String(markerBytes), "Rejected UI save and stale messages leave fixture bytes unchanged");
            }
            finally
            {
                File.Delete(marker);
                if (File.Exists(configuration)) File.Delete(configuration);
                render.Invoke(window, null);
            }
        }
        private static void VerifyLegacyFirstClick(MainWindow window, ClientApplication app, ModernLauncherView view, string selector, string results)
        {
            var observed = new List<string>();
            Control footer = Find(window, "footer");
            EventHandler changed = delegate { observed.Add(footer.Text); };
            footer.TextChanged += changed;
            string startingPage = window.CurrentPageForCheck;
            Click(view, selector);
            PumpUntil(delegate { return observed.Exists(text => text.Contains("请先在设置中选择已适配的 M1 程序。")) && !window.RuntimeOperationBusy; }, "legacy first-click completion");
            footer.TextChanged -= changed;
            File.WriteAllText(Path.Combine(results, "first-click-observed.json"), new JavaScriptSerializer().Serialize(new { statuses = observed, finalStatus = footer.Text, active = app.LocalRuntime.Lifecycle.Active, pid = app.LocalRuntime.Lifecycle.Record.Pid }), Encoding.UTF8);
            Check(observed.Exists(text => text.Contains("请先在设置中选择已适配的 M1 程序。"))
                && window.ModernVisible && window.CurrentPageForCheck == startingPage
                && !app.LocalRuntime.Lifecycle.Active && app.LocalRuntime.Lifecycle.Record.Pid == 0,
                "First modern legacy click reaches missing-M1 feedback and retains its modern page");
            Capture(view, Path.Combine(results, "legacy-first-click.png"));
        }
        private static void RunLegacyFirstClick(string root, string results)
        {
            ClientApplication app = new ClientApplication(Path.Combine(root, "data", "desktop"));
            string marker = Path.Combine(app.LocalRuntime.SelectedSave, "launcher-accounts.sqlite3");
            if (File.Exists(marker)) throw new InvalidOperationException("Fresh UI existence marker required");
            using (FileStream output = new FileStream(marker, FileMode.CreateNew, FileAccess.Write))
            {
                byte[] bytes = Encoding.UTF8.GetBytes("UI existing-profile state only, not a database."); output.Write(bytes, 0, bytes.Length);
            }
            try
            {
                using (MainWindow window = new MainWindow(app, true))
                {
                    window.Show(); CheckMode.KeepBehind(window);
                    PumpUntil(delegate { return window.ModernView != null && window.ModernView.Ready; }, "modern home page");
                    ModernLauncherView view = window.ModernView;
                    PumpUntil(delegate { return Script(view, "!document.querySelector('#page-home [data-action=legacy]').disabled") == "true"; }, "available legacy entry");
                    VerifyLegacyFirstClick(window, app, view, "#page-home [data-action=legacy]", results);
                    window.Close();
                }
            }
            finally { File.Delete(marker); }
        }
        private static void RunMissing(string root)
        {
            System.Environment.SetEnvironmentVariable("WEBVIEW2_BROWSER_EXECUTABLE_FOLDER", Path.Combine(root, "absent-browser-runtime"));
            ClientApplication app = new ClientApplication(Path.Combine(root, "data", "missing-runtime"));
            using (MainWindow window = new MainWindow(app))
            {
                window.Show(); CheckMode.KeepBehind(window); Wait(window.ShowModernInterface(false));
                Check(!window.ModernVisible && Find(window, "homeNavigation").Visible, "Missing WebView2 Runtime uses real classic fallback");
                Check(!app.LocalRuntime.Lifecycle.Active && app.LocalRuntime.Lifecycle.Record.Pid == 0, "Runtime load failure does not start a game or backend");
                window.Close();
            }
        }
        [STAThread]
        public static int Main(string[] args)
        {
            string root = Path.GetFullPath(PythonBackendSettings.DesktopRoot);
            string mode = args.Length == 1 && args[0] == "--webview-missing" ? "fallback" : args.Length == 1 && args[0] == "--legacy-first-click" ? "legacy" : "modern";
            string results = Path.Combine(root, "results", mode);
            try
            {
                if (!File.Exists(Path.Combine(root, ".isolated-ui-tests")) || File.Exists(Path.Combine(root, "config", "python-backend.local.xml")) || File.Exists(Path.Combine(root, "config", "runtime.local.xml"))) throw new InvalidOperationException("Fresh owned UI layout required");
                Directory.CreateDirectory(results);
                Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false); CheckMode.Passive = true; WebViewRuntime.Register();
                if (mode == "fallback") RunMissing(root); else if (mode == "legacy") RunLegacyFirstClick(root, results); else RunModern(root, results);
                File.WriteAllText(Path.Combine(results, "receipt.json"), new JavaScriptSerializer().Serialize(new { passed = true, checks = checks, hardware = hardwareSamples, mode = mode, gameStarted = false, backendStarted = false, originalDatabaseAccessed = false, root = root }), Encoding.UTF8);
                Console.WriteLine("UI " + mode + ": " + checks.Count + " passed"); return 0;
            }
            catch (Exception error)
            {
                if (Directory.Exists(results)) File.WriteAllText(Path.Combine(results, "failure.txt"), error.ToString(), Encoding.UTF8);
                Console.WriteLine(error); return 1;
            }
        }
    }
}
