using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Gpw.Client
{
    internal sealed class ModernLauncherView : UserControl
    {
        private const string Page = "https://tfd-launcher.invalid/index.html";
        private readonly WebView2 browser = new WebView2();
        private readonly JavaScriptSerializer json = new JavaScriptSerializer();
        internal event Action<string, string> ActionRequested;
        internal event Action<string> Failed;
        internal bool Ready { get; private set; }
        internal string LastError { get; private set; }
        internal Exception LastException { get; private set; }
        internal Func<string, byte[]> BackgroundRequested;

        internal ModernLauncherView()
        {
            Name = "modernLauncher"; Dock = DockStyle.Fill;
            browser.Dock = DockStyle.Fill; Controls.Add(browser);
        }

        internal async Task Initialize(string dataDirectory, double zoom)
        {
            CoreWebView2Environment environment = await CoreWebView2Environment.CreateAsync(null, Path.Combine(dataDirectory, "webview2"));
            if (IsDisposed) return;
            await browser.EnsureCoreWebView2Async(environment);
            if (IsDisposed) return;
            browser.ZoomFactor = zoom;
            CoreWebView2 core = browser.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += delegate(object sender, CoreWebView2WebResourceRequestedEventArgs e)
            {
                Uri uri;
                if (!Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out uri)) return;
                string resource = null, contentType = "text/plain";
                byte[] bytes = null;
                if (uri.GetLeftPart(UriPartial.Authority) == "https://tfd-launcher.invalid")
                {
                    if (uri.AbsolutePath == "/index.html") { resource = "index.html"; contentType = "text/html"; }
                    if (uri.AbsolutePath == "/styles.css") { resource = "styles.css"; contentType = "text/css"; }
                    if (uri.AbsolutePath == "/launcher.js") { resource = "launcher.js"; contentType = "application/javascript"; }
                    if (uri.AbsolutePath == "/assets/game-icon.png") { resource = "game-icon.png"; contentType = "image/png"; }
                    if (uri.AbsolutePath == "/assets/launcher-poster.jpg") { resource = "launcher-poster.jpg"; contentType = "image/jpeg"; }
                    const string prefix = "/appearance/background/";
                    if (uri.AbsolutePath.StartsWith(prefix, StringComparison.Ordinal) && uri.AbsolutePath.EndsWith(".png", StringComparison.Ordinal))
                    {
                        string id = uri.AbsolutePath.Substring(prefix.Length, uri.AbsolutePath.Length - prefix.Length - 4);
                        if (id.Length == 32 && BackgroundRequested != null)
                        {
                            bytes = BackgroundRequested(id);
                            if (bytes != null) { resource = "custom-background"; contentType = "image/png"; }
                        }
                    }
                }
                if (bytes == null) bytes = resource == null ? new byte[0] : WebViewRuntime.Read("TFD.Modern." + resource);
                e.Response = environment.CreateWebResourceResponse(new MemoryStream(bytes), resource == null ? 404 : 200,
                    resource == null ? "Not Found" : "OK", "Content-Type: " + contentType + "; charset=utf-8\r\nCache-Control: no-store\r\nContent-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'none'; connect-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'");
            };
            core.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs e)
            {
                if (e.Uri != Page && !e.Uri.StartsWith(Page + "#", StringComparison.Ordinal)) e.Cancel = true;
            };
            core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e) { e.Handled = true; };
            core.DownloadStarting += delegate(object sender, CoreWebView2DownloadStartingEventArgs e) { e.Cancel = true; };
            core.PermissionRequested += delegate(object sender, CoreWebView2PermissionRequestedEventArgs e) { e.State = CoreWebView2PermissionState.Deny; };
            core.ProcessFailed += delegate(object sender, CoreWebView2ProcessFailedEventArgs e) { Fail("新版界面连接中断，已返回经典界面；本局运行状态保留。"); };
            core.NavigationCompleted += delegate(object sender, CoreWebView2NavigationCompletedEventArgs e) { if (!e.IsSuccess) Fail("新版界面未能载入，已返回经典界面。"); };
            core.WebMessageReceived += delegate(object sender, CoreWebView2WebMessageReceivedEventArgs e)
            {
                if (e.Source != Page && !e.Source.StartsWith(Page + "#", StringComparison.Ordinal)) return;
                try
                {
                    string payload = e.WebMessageAsJson;
                    if (payload.Length > 32768) return;
                    Dictionary<string, object> message = json.Deserialize<Dictionary<string, object>>(payload);
                    object action, value;
                    if (!message.TryGetValue("action", out action) || !(action is string)) return;
                    string command = (string)action;
                    if (payload.Length > 4096 && command != "update-source-save") return;
                    if (command == "update-source-save" && (message.Count != 2 || !message.TryGetValue("value", out value) || !(value is string))) return;
                    if (command == "ready") Ready = true;
                    Action<string, string> handler = ActionRequested;
                    if (handler != null) handler(command, message.TryGetValue("value", out value) && value != null ? Convert.ToString(value, System.Globalization.CultureInfo.InvariantCulture) : "");
                }
                catch (ArgumentException) { Fail("新版界面消息无法读取，已返回经典界面。"); }
            };
            core.Navigate(Page);
        }

        private void Fail(string message)
        {
            Ready = false; LastError = message;
            Action<string> handler = Failed; if (handler != null) handler(message);
        }
        internal Task<string> Evaluate(string script) { return browser.ExecuteScriptAsync(script); }
        internal void Render(object state)
        {
            if (!Ready || IsDisposed) return;
            try { browser.CoreWebView2.PostWebMessageAsJson(json.Serialize(state)); }
            catch (Exception error) { LastException = error; Fail("新版界面状态连接中断，已返回经典界面；本局运行状态保留。"); }
        }
        internal void Suspend(string message) { Fail(message); }
        internal void SetZoom(double zoom) { if (browser.CoreWebView2 != null) browser.ZoomFactor = zoom; }
        internal new async Task Capture(string path)
        {
            using (FileStream output = File.Create(path)) await browser.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, output);
        }
    }
}
