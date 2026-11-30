using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;

namespace Gpw.Updates
{
    public sealed class UpdateClient
    {
        readonly string root;
        readonly UpdateSettings settings;
        public UpdateClient(string installationRoot, UpdateSettings configuration)
        { root = UpdatePaths.Root(installationRoot); if (configuration == null) throw new ArgumentNullException("configuration"); settings = configuration; }
        internal static Uri AllowedUri(string value, UpdateSettings settings)
        {
            Uri uri;
            if (!Uri.TryCreate(value, UriKind.Absolute, out uri) || uri.UserInfo.Length != 0 || uri.Fragment.Length != 0) throw new InvalidDataException("更新地址无效。");
            bool fixture = settings.AllowLoopbackHttpForFixture && uri.Scheme == "http" &&
                (uri.Host == "127.0.0.1" || uri.Host == "localhost" || uri.Host == "[::1]" || uri.Host == "::1");
            if (uri.Scheme != "https" && !fixture) throw new InvalidDataException("更新地址必须使用HTTPS；HTTP只允许显式启用的本机测试。");
            return uri;
        }
        public async Task<UpdateManifest> CheckAsync(string channel, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            string address = settings.ManifestUrl(channel);
            if (String.IsNullOrWhiteSpace(address)) throw new InvalidOperationException("未配置在线更新源。仍可从本地导入已签名更新包。");
            UpdatePaths.Report(progress, "Checking", "正在检查所选渠道的更新…");
            Uri source = AllowedUri(address, settings);
            if (GitHubReleases.IsFeed(source, settings)) return await GitHubReleases.CheckAsync(source, channel, settings, progress, cancellation).ConfigureAwait(false);
            byte[] raw = await UpdateHttp.ReadSmallAsync(source, settings, UpdateRequestKind.Direct, UpdateTrust.EnvelopeLimit, cancellation).ConfigureAwait(false);
            var release = UpdateTrust.Verify(raw, settings);
            if (!release.IsIndex || release.Channel != channel) throw new InvalidDataException("更新源返回了错误渠道或错误类型的清单。");
            AllowedUri(release.PackageUrl, settings);
            UpdatePaths.Report(progress, "Completed", "更新清单及发布签名已验证；尚未安装。", 100);
            return release;
        }
        string NewCache()
        { string path = UpdatePaths.Child(root, "logs/updates/cache/" + Guid.NewGuid().ToString("N").Substring(0, 12)); UpdatePaths.MakeDirectory(path); return path; }
        public async Task<VerifiedUpdate> DownloadAsync(UpdateManifest release, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            if (release == null || release.SignedEnvelope == null) throw new InvalidDataException("请先检查可信更新清单。");
            // Display objects are never an authority: reparse the signed bytes.
            var index = UpdateTrust.Verify(release.SignedEnvelope, settings);
            if (!index.IsIndex) throw new InvalidDataException("下载需要有效的在线签名索引。");
            Uri uri = AllowedUri(index.PackageUrl, settings); string directory = NewCache();
            string package = Path.Combine(directory, "package.zip");
            UpdatePaths.AtomicText(Path.Combine(directory, "index.json"), System.Text.Encoding.UTF8.GetString(index.SignedEnvelope));
            var kind = UpdateHttp.GitHubBrowserAsset(uri) || GitHubReleases.FixtureAsset(uri, settings) ? UpdateRequestKind.GitHubAsset : UpdateRequestKind.Direct;
            using (var lease = await UpdateHttp.OpenAsync(uri, settings, kind, TimeSpan.FromMinutes(20), cancellation).ConfigureAwait(false))
            {
                var response = lease.Response;
                if (response.Content.Headers.ContentLength.HasValue && response.Content.Headers.ContentLength.Value != index.PackageSize) throw new InvalidDataException("下载大小与签名清单不一致。");
                using (var input = await response.Content.ReadAsStreamAsync().ConfigureAwait(false))
                using (var output = new FileStream(package + ".part", FileMode.CreateNew, FileAccess.Write, FileShare.None, 65536, true))
                {
                    byte[] buffer = new byte[65536]; long count = 0; int read;
                    while ((read = await input.ReadAsync(buffer, 0, buffer.Length, cancellation).ConfigureAwait(false)) != 0)
                    {
                        count += read; if (count > index.PackageSize) throw new InvalidDataException("下载超出签名声明的大小。");
                        await output.WriteAsync(buffer, 0, read, cancellation).ConfigureAwait(false);
                        UpdatePaths.Report(progress, "Downloading", "正在下载程序更新；个人数据不参与下载。", (int)(count * 100 / index.PackageSize), count, index.PackageSize);
                    }
                    if (count != index.PackageSize) throw new InvalidDataException("更新下载被截断，未安装。"); output.Flush(true);
                }
            }
            File.Move(package + ".part", package);
            if (UpdatePaths.Hash(package) != index.PackageSha256) throw new InvalidDataException("下载更新包摘要不匹配，未安装。");
            return await Task.Run(() => VerifyAndStage(directory, index, progress, cancellation), cancellation).ConfigureAwait(false);
        }
        public Task<VerifiedUpdate> ImportLocalAsync(string packagePath, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            return Task.Run(() => {
                string path = Path.GetFullPath(packagePath); UpdatePaths.NoLinks(path);
                var info = new FileInfo(path); if (!info.Exists || info.Length <= 0 || info.Length > UpdateTrust.PackageLimit) throw new InvalidDataException("本地更新包不存在或大小不支持。");
                string directory = NewCache(), copied = Path.Combine(directory, "package.zip");
                using (var input = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
                using (var output = new FileStream(copied, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    byte[] buffer = new byte[65536]; int read; long total = 0;
                    while ((read = input.Read(buffer, 0, buffer.Length)) != 0)
                    { cancellation.ThrowIfCancellationRequested(); total += read; if (total > info.Length) throw new InvalidDataException("本地更新包在读取期间发生变化。"); output.Write(buffer, 0, read); }
                    if (total != info.Length) throw new InvalidDataException("本地更新包读取不完整。"); output.Flush(true);
                }
                return VerifyAndStage(directory, null, progress, cancellation);
            }, cancellation);
        }
        internal VerifiedUpdate VerifyAndStage(string directory, UpdateManifest index, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            UpdatePaths.NoLinks(directory); string package = Path.Combine(directory, "package.zip");
            UpdatePaths.Report(progress, "Verifying", "正在验证发布签名及全部程序文件…");
            using (var archive = ZipFile.OpenRead(package))
            {
                if (archive.Entries.Count == 0 || archive.Entries.Count > 10000) throw new InvalidDataException("更新包成员数量无效。");
                var signatures = archive.Entries.Where(x => x.FullName == "update.manifest.json").ToArray();
                if (signatures.Length != 1 || signatures[0].Length > UpdateTrust.EnvelopeLimit) throw new InvalidDataException("更新包缺少唯一的发布签名清单。");
                byte[] envelope; using (var input = signatures[0].Open()) using (var output = new MemoryStream())
                {
                    byte[] buffer = new byte[32768]; int read;
                    while ((read = input.Read(buffer, 0, buffer.Length)) != 0)
                    { if (output.Length + read > UpdateTrust.EnvelopeLimit) throw new InvalidDataException("包内签名清单超出限制。"); output.Write(buffer, 0, read); }
                    envelope = output.ToArray();
                }
                var manifest = UpdateTrust.Verify(envelope, settings);
                if (manifest.IsIndex) throw new InvalidDataException("包内必须是签名程序清单，不能用在线索引代替。");
                if (index != null) UpdateTrust.MatchIndex(index, manifest, envelope);
                var declarations = manifest.Files.ToDictionary(x => x.Path, StringComparer.OrdinalIgnoreCase);
                var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase); int fileIndex = 0;
                foreach (var entry in archive.Entries)
                {
                    cancellation.ThrowIfCancellationRequested();
                    int unixType = (int)((uint)entry.ExternalAttributes >> 16) & 0xF000;
                    if (unixType == 0xA000 || (entry.ExternalAttributes & (int)FileAttributes.ReparsePoint) != 0) throw new InvalidDataException("更新包包含链接文件。");
                    string name = entry.FullName;
                    bool folder = name.EndsWith("/", StringComparison.Ordinal); UpdatePaths.Relative(folder ? name.TrimEnd('/') : name);
                    if (!seen.Add(name)) throw new InvalidDataException("更新包中有重复路径。");
                    if (folder) { if (!declarations.Keys.Any(x => x.StartsWith(name, StringComparison.Ordinal))) throw new InvalidDataException("更新包包含未声明目录。"); continue; }
                    if (name == "update.manifest.json") continue;
                    UpdateFile declaration;
                    if (!declarations.TryGetValue(name, out declaration) || declaration.Path != name || entry.Length != declaration.Size) throw new InvalidDataException("更新包成员与签名清单不一致。");
                    int row = manifest.Files.IndexOf(declaration); string staged = Path.Combine(directory, "p" + row.ToString("D4") + ".new");
                    if (File.Exists(staged)) { if (new FileInfo(staged).Length != declaration.Size || UpdatePaths.Hash(staged) != declaration.Sha256) throw new InvalidDataException("暂存更新文件发生变化。"); }
                    else using (var input = entry.Open()) using (var output = new FileStream(staged, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    {
                        byte[] buffer = new byte[65536]; long count = 0; int read;
                        while ((read = input.Read(buffer, 0, buffer.Length)) != 0) { cancellation.ThrowIfCancellationRequested(); count += read; if (count > declaration.Size) throw new InvalidDataException("更新文件解压超出声明大小。"); output.Write(buffer, 0, read); }
                        if (count != declaration.Size) throw new InvalidDataException("更新文件被截断。"); output.Flush(true);
                    }
                    if (UpdatePaths.Hash(staged) != declaration.Sha256) throw new InvalidDataException("更新文件SHA256不匹配。");
                    UpdatePaths.Report(progress, "Staging", "已校验并暂存 " + (++fileIndex) + "/" + manifest.Files.Count + " 个程序文件。", fileIndex * 100 / manifest.Files.Count);
                }
                if (manifest.Files.Any(x => !seen.Contains(x.Path))) throw new InvalidDataException("更新包缺少已声明的程序文件。");
                string envelopePath = Path.Combine(directory, "envelope.json");
                if (File.Exists(envelopePath)) { if (!File.ReadAllBytes(envelopePath).SequenceEqual(envelope)) throw new InvalidDataException("暂存签名清单发生变化。"); }
                else UpdatePaths.AtomicText(envelopePath, System.Text.Encoding.UTF8.GetString(envelope));
                manifest.PackageSize = new FileInfo(package).Length; manifest.PackageSha256 = UpdatePaths.Hash(package);
                UpdatePaths.Report(progress, "Completed", "更新已完整校验并暂存，尚未安装。", 100);
                return new VerifiedUpdate { Directory = directory, PackagePath = package, EnvelopePath = envelopePath, Manifest = manifest };
            }
        }
        internal static VerifiedUpdate VerifyCached(string root, string directory, IProgress<UpdateProgress> progress)
        {
            string cache = UpdatePaths.Child(root, "logs/updates/cache"); directory = UpdatePaths.Root(directory);
            if (Path.GetDirectoryName(directory) != cache || Path.GetFileName(directory).Length != 12) throw new InvalidDataException("更新暂存目录不属于本次安装。");
            var settings = UpdateSettings.Load(root); UpdateManifest index = null;
            string outer = Path.Combine(directory, "index.json");
            if (File.Exists(outer))
            {
                index = UpdateTrust.Verify(File.ReadAllBytes(outer), settings);
                string package = Path.Combine(directory, "package.zip");
                if (!index.IsIndex || new FileInfo(package).Length != index.PackageSize || UpdatePaths.Hash(package) != index.PackageSha256) throw new InvalidDataException("下载暂存内容与在线签名索引不一致。");
            }
            return new UpdateClient(root, settings).VerifyAndStage(directory, index, progress, CancellationToken.None);
        }
    }
}
