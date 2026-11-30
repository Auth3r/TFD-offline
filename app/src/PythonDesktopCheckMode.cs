using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;
using System.Xml;

namespace Gpw.Client
{
    // Uses the delivered EXE's actual control/event path and fresh local UI
    // profile. There is no alternate service implementation or game action.
    internal static class PythonDesktopCheckMode
    {
        internal static int Run(string directory, bool stopLifecycle = false)
        {
            if (!PythonBackendSettings.OfflineCandidate) return 2;
            string output = SafePath.Data(Path.GetFullPath(directory)); Directory.CreateDirectory(output);
            string profile = SafePath.Data(Path.Combine(output, "ui-profile-" + Guid.NewGuid().ToString("N")));
            bool passed = false, clicked = false, stopClicked = false, timedOut = false, ownedPidExited = false, hostTerminated = false; string failure = ""; int pid = 0; string run = ""; long refresh = 0; string finalStage = "";
            CheckMode.Passive = true;
            Stopwatch elapsed = Stopwatch.StartNew();
            try
            {
                ClientApplication app = new ClientApplication(profile);
                using (MainWindow window = new MainWindow(app))
                using (Timer timer = new Timer { Interval = 100 })
                {
                    window.Shown += async delegate
                    {
                        CheckMode.KeepBehind(window); timer.Start();
                        if (stopLifecycle) { await window.StartOfflineServiceForCheck(); return; }
                        Button button = (Button)window.Controls.Find("preflightGame", true)[0];
                        if (button.Enabled) { clicked = true; button.PerformClick(); }
                        else { failure = "preflight_not_available"; timer.Stop(); window.Close(); }
                    };
                    timer.Tick += delegate
                    {
                        if (elapsed.ElapsedMilliseconds > 60000) { timedOut = true; failure = "offline_check_timeout"; timer.Stop(); window.Close(); return; }
                        if (stopLifecycle && !stopClicked && app.LocalRuntime.OfflineServiceReady && !window.RuntimeOperationBusy)
                        {
                            Button stop = (Button)window.Controls.Find("stopGame", true)[0];
                            if (stop.Enabled) { stopClicked = true; stop.PerformClick(); }
                        }
                        if (window.RuntimeOperationBusy || !app.LocalRuntime.Lifecycle.Record.HasExitCode || app.LocalRuntime.Lifecycle.Active || app.LocalRuntime.OfflineExitConfirmationPending) return;
                        timer.Stop();
                        pid = app.LocalRuntime.Lifecycle.Record.Pid; run = app.LocalRuntime.CurrentControl; refresh = app.LocalRuntime.MaximumUiRefreshMilliseconds; finalStage = window.Controls.Find("runtimeStage", true)[0].Text;
                        hostTerminated = app.LocalRuntime.Lifecycle.Record.HostTerminated;
                        try { using (Process observed = Process.GetProcessById(pid)) ownedPidExited = observed.HasExited; }
                        catch (ArgumentException) { ownedPidExited = true; }
                        passed = (stopLifecycle ? stopClicked && app.LocalRuntime.OfflineStopPassed : clicked && app.LocalRuntime.OfflinePreflightPassed) && ownedPidExited && !hostTerminated && window.Controls.Find("launchGame", true)[0].Text == "启动" && refresh < 250;
                        if (!passed) failure = "offline_check_not_passed";
                        using (Bitmap shot = new Bitmap(window.Width, window.Height)) { window.DrawToBitmap(shot, new Rectangle(0, 0, shot.Width, shot.Height)); shot.Save(Path.Combine(output, stopLifecycle ? "python-stop-window.png" : "python-preflight-window.png")); }
                        window.Close();
                    };
                    Application.Run(window);
                }
            }
            catch (Exception error) { failure = "desktop_check_" + error.GetType().Name; }
            finally { CheckMode.Passive = false; }
            using (XmlWriter result = XmlWriter.Create(Path.Combine(output, "desktop-check.xml"), new XmlWriterSettings { Indent = true, Encoding = new UTF8Encoding(false) }))
            {
                result.WriteStartElement("desktopCheck"); result.WriteAttributeString("passed", passed ? "true" : "false"); result.WriteAttributeString("gameStarted", "false"); result.WriteAttributeString("mode", "offline"); result.WriteAttributeString("actualControlClicked", clicked ? "true" : "false"); result.WriteAttributeString("timedOut", timedOut ? "true" : "false");
                result.WriteAttributeString("action", stopLifecycle ? "serve-stop" : "preflight"); result.WriteAttributeString("actualStopClicked", stopClicked ? "true" : "false"); result.WriteAttributeString("ownedPidExited", ownedPidExited ? "true" : "false"); result.WriteAttributeString("hostTerminated", hostTerminated ? "true" : "false");
                result.WriteAttributeString("pid", pid.ToString()); result.WriteAttributeString("maximumUiRefreshMilliseconds", refresh.ToString()); result.WriteAttributeString("elapsedMilliseconds", elapsed.ElapsedMilliseconds.ToString());
                result.WriteElementString("run", run); result.WriteElementString("stage", finalStage); result.WriteElementString("failure", failure); result.WriteElementString("scope", stopLifecycle ? "Delivered WinForms EXE -> owned serve -> actual stop button/StopRuntime -> stop-requested; no game, original account or Rust fallback." : "Delivered WinForms EXE -> actual preflight button -> owned Python adapter; no game, original account or Rust fallback."); result.WriteEndElement();
            }
            return passed ? 0 : 1;
        }
    }
}
