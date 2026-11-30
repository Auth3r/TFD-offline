using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace Gpw.Client
{
    // Bounded inspection modes. Never start a game, accept a real user's notice, or reuse a production profile.
    internal static class CheckMode
    {
        public static bool Passive;
        [DllImport("user32.dll")] private static extern bool ShowWindow(IntPtr hwnd, int command);
        [DllImport("user32.dll")] private static extern bool SetWindowPos(IntPtr hwnd, IntPtr insertAfter, int x, int y, int cx, int cy, uint flags);
        [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
        public static void KeepBehind(Form form) { SetWindowPos(form.Handle, new IntPtr(1), 0, 0, 0, 0, 0x13); }
        public static int Run(string option, string output)
        {
            try
            {
                if (String.IsNullOrWhiteSpace(output)) throw new ArgumentException("An output file is required.");
                string full = SafePath.Local(Path.GetFullPath(output));
                // A requested check result is an export, not a settings directory. Keep the
                // isolated profile inside app even when the checker exports elsewhere.
                string profile = SafePath.Data(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,
                    "temp", "check-profile-" + Guid.NewGuid().ToString("N")));
                Directory.CreateDirectory(Path.GetDirectoryName(full));
                Passive = true;
                ClientApplication app = new ClientApplication(profile);
                if (option == "--integration-check") return IntegrationCheck.Run(app.LocalRuntime, full);
                if (option == "--self-test" || option == "--desktop-self-test") return SelfTest(app, profile, full, option == "--desktop-self-test");
                Passive = true;
                int exit = 0, frames = 0;
                IntPtr priorForeground = GetForegroundWindow();
                bool tookFocus = false;
                using (Form form = app.NeedsNotice ? (Form)new NoticeWindow(app) : new MainWindow(app))
                using (Timer timer = new Timer { Interval = 16 })
                {
                    form.Shown += delegate { ShowWindow(form.Handle, 4); KeepBehind(form); timer.Start(); };
                    timer.Tick += delegate
                    {
                        try
                        {
                            tookFocus |= GetForegroundWindow() == form.Handle;
                            KeepBehind(form);
                            form.Refresh();
                            if (++frames < 120) return;
                            timer.Stop();
                            using (Bitmap shot = new Bitmap(form.Width, form.Height))
                            {
                                form.DrawToBitmap(shot, new Rectangle(0, 0, form.Width, form.Height));
                                int bright = 0;
                                for (int y = 80; y < shot.Height - 100; y += 8)
                                    for (int x = 60; x < shot.Width - 60; x += 8)
                                    { Color c = shot.GetPixel(x, y); if (c.R > 140 && c.G > 140 && c.B > 100) bright++; }
                                if (bright < 100) throw new IOException("Rendered window content is blank or incomplete.");
                                shot.Save(full, ImageFormat.Png);
                            }
                            File.WriteAllText(full + ".json", "{\"scope\":\"GPW WinForms rendered window image, not desktop capture or gameplay\",\"frames\":" + frames + ",\"tookFocus\":" + (tookFocus ? "true" : "false") + ",\"foregroundUnchanged\":" + (GetForegroundWindow() == priorForeground ? "true" : "false") + ",\"noticeAccepted\":false}");
                            if (tookFocus) exit = 1;
                            form.Close();
                        }
                        catch (Exception ex)
                        {
                            timer.Stop(); exit = 1;
                            File.WriteAllText(full + ".error.txt", ex.ToString());
                            form.Close();
                        }
                    };
                    Application.Run(form);
                }
                return exit;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine(ex.ToString());
                try { File.WriteAllText(SafePath.Data(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "temp", "check-failure-" + Guid.NewGuid().ToString("N") + ".txt")), option + " " + output + Environment.NewLine + ex); }
                catch (IOException) { } catch (UnauthorizedAccessException) { }
                return 1;
            }
            finally { Passive = false; }
        }
        private static int SelfTest(ClientApplication app, string profile, string output, bool desktopOnly)
        {
            bool initiallyRequired = app.NeedsNotice;
            app.AcceptNotice(); // Only this fresh check profile.
            bool persistence = initiallyRequired && !new ClientApplication(profile).NeedsNotice;
            bool refused = false;
            try { app.LaunchManager.Launch(DirectLocalRuntime.Entry); }
            catch (NotSupportedException) { refused = true; }
            if (desktopOnly)
            {
                File.WriteAllText(output, "{\"version\":1,\"scope\":\"GPW desktop only\",\"gameAttempted\":false,\"passed\":" + (persistence && refused ? "true" : "false") + "}");
                return persistence && refused ? 0 : 1;
            }
            File.WriteAllText(output, "{\"version\":1,\"scope\":\"GPW desktop only; game runtime BLOCKED\",\"gameConnected\":false,\"gameAttempted\":false,\"resultKind\":\"implementation_gap_not_runtime_failure\",\"steps\":[" +
                "{\"step\":\"notice persistence\",\"passed\":" + (persistence ? "true" : "false") + ",\"detail\":\"Fresh dedicated test profile was confirmed and reloaded\"}," +
                "{\"step\":\"unimplemented launch refused\",\"passed\":" + (refused ? "true" : "false") + ",\"detail\":\"No game or Steam process was started by this test\"}," +
                "{\"step\":\"move\",\"passed\":false,\"detail\":\"NOT_EXECUTED: game launch/connection adapter not implemented; no connection attempted\"}," +
                "{\"step\":\"act\",\"passed\":false,\"detail\":\"NOT_EXECUTED: game launch/connection adapter not implemented; no connection attempted\"}," +
                "{\"step\":\"hud\",\"passed\":false,\"detail\":\"NOT_EXECUTED: no real game launch; no scene observed\"}]}");
            return persistence && refused ? 2 : 1; // 2 means unfinished game acceptance, never Ready.
        }
    }
}
