using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace Gpw.Updates
{
    internal static class GitHubReleases
    {
        const int ListLimit = 8 * 1024 * 1024;
        internal static void ValidateRepository(string repository)
        {
            if (repository == null || !Regex.IsMatch(repository, @"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}$")
                || repository.EndsWith("/.", StringComparison.Ordinal) || repository.EndsWith("/..", StringComparison.Ordinal)) throw new InvalidDataException("GitHub仓库需填写 owner/repository。");
        }
        internal static string ApiUrl(UpdateSettings settings, int page)
        {
            ValidateRepository(settings.GitHubRepository);
            string basis = "https://api.github.com";
            if (!String.IsNullOrEmpty(settings.GitHubApiBaseForFixture))
            {
                var test = new Uri(settings.GitHubApiBaseForFixture);
                if (!UpdateHttp.Fixture(test, settings) || test.AbsolutePath != "/" || test.Query.Length != 0) throw new InvalidDataException("GitHub模拟源只能是显式本机HTTP测试。");
                basis = test.GetLeftPart(UriPartial.Authority);
            }
            return basis + "/repos/" + settings.GitHubRepository + "/releases?per_page=100&page=" + page;
        }
        internal static bool IsFeed(Uri uri, UpdateSettings settings)
        {
            return Regex.IsMatch(uri.AbsolutePath, @"^/repos/[^/]+/[^/]+/releases/?$") &&
                ((uri.Scheme == "https" && uri.Host == "api.github.com" && uri.Port == 443) ||
                 (!String.IsNullOrEmpty(settings.GitHubApiBaseForFixture) && UpdateHttp.Fixture(uri, settings) && uri.GetLeftPart(UriPartial.Authority) == new Uri(settings.GitHubApiBaseForFixture).GetLeftPart(UriPartial.Authority)));
        }
        internal static bool FixtureAsset(Uri uri, UpdateSettings settings)
        { return !String.IsNullOrEmpty(settings.GitHubApiBaseForFixture) && UpdateHttp.Fixture(uri, settings) && uri.AbsolutePath.Contains("/releases/download/"); }
        sealed class Release
        { internal Dictionary<string, object> Data; internal DateTimeOffset Published; internal long Id; internal bool Prerelease; }
        static Uri AssetUri(Dictionary<string, object> asset, string repository, string tag, string name, Uri feed, UpdateSettings settings)
        {
            string value = UpdateTrust.Text(asset, "browser_download_url"); var uri = UpdateClient.AllowedUri(value, settings);
            string expected = "/" + repository + "/releases/download/" + Uri.EscapeDataString(tag) + "/" + name;
            bool production = uri.Host == "github.com" && uri.Scheme == "https" && uri.Port == 443;
            bool fixture = UpdateHttp.Fixture(uri, settings) && !String.IsNullOrEmpty(settings.GitHubApiBaseForFixture) && uri.GetLeftPart(UriPartial.Authority) == feed.GetLeftPart(UriPartial.Authority);
            string prefix = "/" + repository;
            bool samePath = uri.AbsolutePath.StartsWith(prefix + "/", StringComparison.OrdinalIgnoreCase) && uri.AbsolutePath.Substring(prefix.Length) == expected.Substring(prefix.Length);
            if ((!production && !fixture) || !samePath || uri.Query.Length != 0 || UpdateTrust.Text(asset, "state") != "uploaded")
                throw new InvalidDataException("GitHub更新资产不属于同一仓库/发布，或尚未上传完成。");
            return uri;
        }
        internal static async Task<UpdateManifest> CheckAsync(Uri feed, string channel, UpdateSettings settings, IProgress<UpdateProgress> progress, CancellationToken cancellation)
        {
            string[] parts = feed.AbsolutePath.Trim('/').Split('/'); string repository = parts[1] + "/" + parts[2]; ValidateRepository(repository);
            var releases = new List<Release>(); bool complete = false;
            var json = new JavaScriptSerializer { MaxJsonLength = ListLimit, RecursionLimit = 32 };
            for (int page = 1; page <= 10; page++)
            {
                var pageUri = new Uri(feed.GetLeftPart(UriPartial.Path).TrimEnd('/') + "?per_page=100&page=" + page);
                byte[] raw = await UpdateHttp.ReadSmallAsync(pageUri, settings, UpdateRequestKind.GitHubApi, ListLimit, cancellation).ConfigureAwait(false);
                var rows = json.DeserializeObject(new UTF8Encoding(false, true).GetString(raw)) as object[];
                if (rows == null) throw new InvalidDataException("GitHub发布列表格式不匹配，检查尚未完成。");
                foreach (object item in rows)
                {
                    var row = UpdateTrust.Object(item); if (UpdateTrust.Boolean(row, "draft")) continue;
                    bool prerelease = UpdateTrust.Boolean(row, "prerelease"); if (channel == "stable" && prerelease) continue;
                    DateTimeOffset published;
                    if (!DateTimeOffset.TryParse(UpdateTrust.Text(row, "published_at"), CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out published)) throw new InvalidDataException("GitHub发布日期无法读取，检查尚未完成。");
                    releases.Add(new Release { Data = row, Prerelease = prerelease, Published = published, Id = UpdateTrust.Number(row, "id") });
                }
                if (rows.Length < 100) { complete = true; break; }
            }
            if (!complete) throw new IOException("GitHub发布记录较多，本次未完成完整查询；已装版本仍可使用。");
            foreach (var release in releases.OrderByDescending(x => x.Published).ThenByDescending(x => x.Id))
            {
                var assets = UpdateTrust.Array(release.Data, "assets").Select(UpdateTrust.Object).ToArray();
                var indexes = assets.Where(x => String.Equals(UpdateTrust.Text(x, "name"), UpdateDefaults.IndexAssetName, StringComparison.OrdinalIgnoreCase)).ToArray();
                if (indexes.Length == 0) continue; // Other releases may only contain a portable installer.
                var packages = assets.Where(x => String.Equals(UpdateTrust.Text(x, "name"), UpdateDefaults.PackageAssetName, StringComparison.OrdinalIgnoreCase)).ToArray();
                if (indexes.Length != 1 || packages.Length != 1 || UpdateTrust.Text(indexes[0], "name") != UpdateDefaults.IndexAssetName || UpdateTrust.Text(packages[0], "name") != UpdateDefaults.PackageAssetName)
                    throw new InvalidDataException("GitHub发布需包含唯一的update-index.json和program-update.zip。");
                string tag = UpdateTrust.Text(release.Data, "tag_name");
                Uri indexUri = AssetUri(indexes[0], repository, tag, UpdateDefaults.IndexAssetName, feed, settings);
                Uri packageUri = AssetUri(packages[0], repository, tag, UpdateDefaults.PackageAssetName, feed, settings);
                long indexSize = UpdateTrust.Number(indexes[0], "size"), packageSize = UpdateTrust.Number(packages[0], "size");
                if (indexSize <= 0 || indexSize > UpdateTrust.EnvelopeLimit || packageSize <= 0 || packageSize > UpdateTrust.PackageLimit) throw new InvalidDataException("GitHub资产大小不支持，未下载程序包。");
                UpdatePaths.Report(progress, "Checking", "正在校验GitHub发布资产和发布者签名…");
                byte[] envelope = await UpdateHttp.ReadSmallAsync(indexUri, settings, UpdateRequestKind.GitHubAsset, UpdateTrust.EnvelopeLimit, cancellation).ConfigureAwait(false);
                if (envelope.LongLength != indexSize) throw new InvalidDataException("GitHub签名索引大小与发布资产不一致。");
                var manifest = UpdateTrust.Verify(envelope, settings);
                string expectedChannel = release.Prerelease ? "test" : "stable";
                if (!manifest.IsIndex || manifest.Channel != expectedChannel || (channel == "stable" && manifest.Channel != "stable") || tag != "v" + manifest.Version
                    || manifest.PackageUrl != packageUri.AbsoluteUri || manifest.PackageSize != packageSize)
                    throw new InvalidDataException("GitHub发布标签/渠道/程序资产与签名索引不一致。");
                object digest;
                if (packages[0].TryGetValue("digest", out digest) && digest != null && !String.IsNullOrEmpty(digest as string)
                    && !String.Equals(digest as string, "sha256:" + manifest.PackageSha256, StringComparison.Ordinal)) throw new InvalidDataException("GitHub资产摘要与发布者签名索引不一致。");
                UpdatePaths.Report(progress, "Completed", "GitHub发布及发布者签名已校验；尚未下载或安装。", 100);
                return manifest;
            }
            throw new InvalidOperationException(channel == "stable" ? "GitHub当前暂无稳定渠道更新。测试版可切换测试渠道查看，已装版本仍可使用。" : "GitHub当前暂无此程序的已发布更新，已装版本仍可使用。");
        }
    }
}
