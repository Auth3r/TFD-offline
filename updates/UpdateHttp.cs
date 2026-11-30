using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;

namespace Gpw.Updates
{
    internal enum UpdateRequestKind { Direct, GitHubApi, GitHubAsset }
    internal sealed class UpdateResponse : IDisposable
    {
        internal HttpResponseMessage Response;
        internal HttpClient Client;
        public void Dispose() { if (Response != null) Response.Dispose(); if (Client != null) Client.Dispose(); }
    }
    internal static class UpdateHttp
    {
        internal static bool Fixture(Uri uri, UpdateSettings settings)
        { return settings.AllowLoopbackHttpForFixture && uri.Scheme == "http" && (uri.Host == "127.0.0.1" || uri.Host == "localhost" || uri.Host == "::1" || uri.Host == "[::1]"); }
        internal static bool GitHubBrowserAsset(Uri uri)
        { return uri.Scheme == "https" && uri.Port == 443 && uri.Host == "github.com" && uri.UserInfo.Length == 0 && uri.Fragment.Length == 0 && uri.Query.Length == 0 && uri.AbsolutePath.Contains("/releases/download/"); }
        internal static void Redirect(Uri initial, Uri current, Uri next, UpdateSettings settings, UpdateRequestKind kind)
        {
            UpdateClient.AllowedUri(next.AbsoluteUri, settings);
            if (kind != UpdateRequestKind.GitHubAsset) throw new IOException("更新源返回重定向，未跟随非资产跳转。");
            if (Fixture(initial, settings) && !String.IsNullOrEmpty(settings.GitHubApiBaseForFixture))
            { if (Fixture(next, settings)) return; throw new InvalidDataException("本机GitHub测试资产跳转越界。"); }
            if (!GitHubBrowserAsset(initial) || next.Scheme != "https" || next.Port != 443) throw new InvalidDataException("GitHub资产跳转必须保持HTTPS。");
            if (next.Host == "github.com" && next.AbsolutePath == initial.AbsolutePath && next.Query.Length == 0) return;
            // Exact official release-asset CDN, not a githubusercontent.com wildcard.
            if (next.Host == "release-assets.githubusercontent.com" && next.AbsolutePath.StartsWith("/github-production-release-asset/", StringComparison.Ordinal)) return;
            throw new InvalidDataException("GitHub资产跳转目标不在官方发布下载范围内。");
        }
        internal static async Task<UpdateResponse> OpenAsync(Uri initial, UpdateSettings settings, UpdateRequestKind kind, TimeSpan timeout, CancellationToken cancellation)
        {
            UpdateClient.AllowedUri(initial.AbsoluteUri, settings);
            var handler = new HttpClientHandler { AllowAutoRedirect = false, UseCookies = false, UseDefaultCredentials = false, PreAuthenticate = false };
            if (Fixture(initial, settings)) handler.UseProxy = false;
            var client = new HttpClient(handler) { Timeout = timeout };
            var visited = new HashSet<string>(StringComparer.Ordinal); Uri current = initial;
            try
            {
                for (int hop = 0; hop < 6; hop++)
                {
                    cancellation.ThrowIfCancellationRequested();
                    if (!visited.Add(current.AbsoluteUri)) throw new IOException("更新资产重定向形成循环。");
                    using (var request = new HttpRequestMessage(HttpMethod.Get, current))
                    {
                        request.Headers.UserAgent.ParseAdd("TFDLauncher/" + ReleaseIdentity.Version);
                        request.Headers.Accept.ParseAdd(kind == UpdateRequestKind.GitHubApi ? "application/vnd.github+json" : "application/octet-stream");
                        if (current.Host == "api.github.com" || (kind == UpdateRequestKind.GitHubApi && Fixture(current, settings))) request.Headers.TryAddWithoutValidation("X-GitHub-Api-Version", "2022-11-28");
                        var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation).ConfigureAwait(false);
                        int status = (int)response.StatusCode;
                        if (status >= 300 && status < 400)
                        {
                            try
                            {
                                if (response.Headers.Location == null) throw new IOException("更新下载跳转缺少目标。");
                                Uri next = new Uri(current, response.Headers.Location); Redirect(initial, current, next, settings, kind); current = next;
                            }
                            finally { response.Dispose(); }
                            continue;
                        }
                        if (!response.IsSuccessStatusCode)
                        {
                            response.Dispose();
                            throw new IOException(status == 403 || status == 429 ? "GitHub检查暂受访问频率或权限限制，已装版本仍可使用。" : "更新源暂不可用（HTTP " + status + "），已装版本仍可使用。");
                        }
                        return new UpdateResponse { Client = client, Response = response };
                    }
                }
                throw new IOException("更新资产跳转次数过多，未继续下载。");
            }
            catch { client.Dispose(); throw; }
        }
        internal static async Task<byte[]> ReadSmallAsync(Uri uri, UpdateSettings settings, UpdateRequestKind kind, int limit, CancellationToken cancellation)
        {
            using (var lease = await OpenAsync(uri, settings, kind, TimeSpan.FromSeconds(30), cancellation).ConfigureAwait(false))
            using (var input = await lease.Response.Content.ReadAsStreamAsync().ConfigureAwait(false))
            using (var output = new MemoryStream())
            {
                byte[] buffer = new byte[32768]; int read;
                while ((read = await input.ReadAsync(buffer, 0, buffer.Length, cancellation).ConfigureAwait(false)) != 0)
                { if (output.Length + read > limit) throw new InvalidDataException("更新查询内容过大，检查尚未完成。"); output.Write(buffer, 0, read); }
                return output.ToArray();
            }
        }
    }
}
