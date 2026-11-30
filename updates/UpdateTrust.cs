using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Xml;

namespace Gpw.Updates
{
    internal static class UpdateTrust
    {
        internal const int EnvelopeLimit = 1048576;
        internal const long PackageLimit = 2147483648L;
        internal static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = EnvelopeLimit, RecursionLimit = 32 };
        internal static Dictionary<string, object> Object(object raw)
        { var value = raw as Dictionary<string, object>; if (value == null) throw new InvalidDataException("更新清单对象格式无效。"); return value; }
        internal static string Text(Dictionary<string, object> obj, string key, bool optional = false, int limit = 32768)
        {
            object raw; if (!obj.TryGetValue(key, out raw) && optional) return "";
            string value = raw as string;
            if (value == null || value.Length > limit || (!optional && value.Length == 0)) throw new InvalidDataException("更新清单字段无效：" + key);
            return value;
        }
        internal static long Number(Dictionary<string, object> obj, string key)
        {
            object raw; if (!obj.TryGetValue(key, out raw) || !(raw is int || raw is long || raw is decimal)) throw new InvalidDataException("更新清单数值无效：" + key);
            decimal n = Convert.ToDecimal(raw); if (n < 0 || n != Decimal.Truncate(n) || n > Int64.MaxValue) throw new InvalidDataException("更新清单数值越界。"); return (long)n;
        }
        internal static bool Boolean(Dictionary<string, object> obj, string key)
        { object raw; if (!obj.TryGetValue(key, out raw) || !(raw is bool)) throw new InvalidDataException("更新清单布尔字段无效：" + key); return (bool)raw; }
        internal static object[] Array(Dictionary<string, object> obj, string key)
        { object raw; if (!obj.TryGetValue(key, out raw) || !(raw is object[])) throw new InvalidDataException("更新清单数组无效：" + key); return (object[])raw; }
        internal static RSAParameters PublicKey(string key)
        {
            if (key == null || key.Length > 16384) throw new InvalidDataException("可信更新公钥无效。");
            var doc = new XmlDocument { XmlResolver = null };
            using (var reader = XmlReader.Create(new StringReader(key), new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null })) doc.Load(reader);
            if (doc.DocumentElement == null || doc.DocumentElement.Name != "RSAKeyValue" || doc.DocumentElement.ChildNodes.Count != 2
                || doc.SelectSingleNode("/RSAKeyValue/Modulus") == null || doc.SelectSingleNode("/RSAKeyValue/Exponent") == null)
                throw new InvalidDataException("可信配置必须只包含RSA公钥，不能包含私钥或额外字段。");
            var parameters = new RSAParameters { Modulus = Convert.FromBase64String(doc.SelectSingleNode("/RSAKeyValue/Modulus").InnerText),
                Exponent = Convert.FromBase64String(doc.SelectSingleNode("/RSAKeyValue/Exponent").InnerText) };
            if (parameters.Modulus.Length < 256 || parameters.Modulus.Length > 1024 || parameters.Exponent.Length == 0 || parameters.Exponent.Length > 8) throw new InvalidDataException("更新公钥长度无效。");
            return parameters;
        }
        internal static bool SamePublicKey(string first, string second)
        { var a = PublicKey(first); var b = PublicKey(second); return a.Modulus.SequenceEqual(b.Modulus) && a.Exponent.SequenceEqual(b.Exponent); }
        internal static UpdateManifest Verify(byte[] envelope, UpdateSettings settings)
        {
            if (envelope == null || envelope.Length > EnvelopeLimit) throw new InvalidDataException("签名更新清单过大或缺失。");
            var signed = Object(Json.DeserializeObject(new UTF8Encoding(false, true).GetString(envelope)));
            if (signed.Count != 4 || Text(signed, "schema") != "tfd.signed-update.v1") throw new InvalidDataException("更新签名格式不匹配。");
            string keyId = Text(signed, "key_id"), key;
            if (!settings.TrustedKeys.TryGetValue(keyId, out key)) throw new InvalidDataException("未配置此发布者的可信更新公钥；没有安装任何文件。");
            byte[] payload, signature;
            try { payload = Convert.FromBase64String(Text(signed, "payload", false, EnvelopeLimit)); signature = Convert.FromBase64String(Text(signed, "signature")); }
            catch (FormatException ex) { throw new InvalidDataException("更新签名字节无效。", ex); }
            var parameters = PublicKey(key);
            if (parameters.Modulus.Length < 256 || parameters.Modulus.Length > 1024 || signature.Length != parameters.Modulus.Length) throw new InvalidDataException("更新发布签名或公钥长度无效。");
            using (var rsa = new RSACryptoServiceProvider())
            {
                rsa.PersistKeyInCsp = false; rsa.ImportParameters(parameters);
                if (!rsa.VerifyData(payload, CryptoConfig.MapNameToOID("SHA256"), signature)) throw new InvalidDataException("更新发布签名校验失败，未安装。");
            }
            var data = Object(Json.DeserializeObject(new UTF8Encoding(false, true).GetString(payload)));
            string schema = Text(data, "schema"); bool index = schema == "tfd.update-index.v1";
            if (!index && schema != "tfd.program-update.v1") throw new InvalidDataException("更新清单版本不支持。");
            var manifest = new UpdateManifest { Version = Text(data, "version"), Build = Text(data, "build"), Channel = Text(data, "channel"),
                SteamBuild = Text(data, "steam_build", true), ClientVersion = Text(data, "client_version"), ClientSha256 = Text(data, "client_sha256"),
                Notes = Text(data, "notes", true), TestFocus = Text(data, "test_focus", true), KnownIssues = Text(data, "known_issues", true),
                RequiredUpdaterVersion = Text(data, "required_updater_version"), DataCompatibility = Text(data, "data_compatibility"),
                MinimumDataSchema = checked((int)Number(data, "minimum_data_schema")), MaximumDataSchema = checked((int)Number(data, "maximum_data_schema")),
                SignedEnvelope = (byte[])envelope.Clone(), IsIndex = index, Files = new List<UpdateFile>(), PackageUrl = "", PackageSha256 = "" };
            if (!Regex.IsMatch(manifest.Version, @"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$") || !Regex.IsMatch(manifest.Build, @"^[0-9]+(?:\.[0-9]+)*$")) throw new InvalidDataException("更新版本号无效。");
            settings.ManifestUrl(manifest.Channel);
            Version minimum; if (!Version.TryParse(manifest.RequiredUpdaterVersion, out minimum) || minimum > new Version(ReleaseIdentity.UpdaterVersion))
                throw new InvalidDataException("此更新需要更新的独立更新器，请先使用维护者提供的新版更新器。");
            if (manifest.ClientSha256 != ReleaseIdentity.ClientSha256 || manifest.ClientVersion != ReleaseIdentity.ClientRevision
                || manifest.DataCompatibility != "tfd773919-schema23" || manifest.MinimumDataSchema != 23 || manifest.MaximumDataSchema != 23 || Boolean(data, "requires_migration"))
                throw new InvalidDataException("更新与当前773919/schema23数据不兼容；没有迁移或回滚存档。");
            if (index)
            {
                manifest.PackageUrl = Text(data, "package_url"); manifest.PackageSize = Number(data, "package_size");
                manifest.PackageSha256 = Text(data, "package_sha256"); manifest.ReleaseManifestSha256 = Text(data, "release_manifest_sha256");
                if (manifest.PackageSize <= 0 || manifest.PackageSize > PackageLimit || !UpdatePaths.IsHash(manifest.PackageSha256) || !UpdatePaths.IsHash(manifest.ReleaseManifestSha256)) throw new InvalidDataException("更新包大小或摘要无效。");
            }
            else
            {
                object[] files = Array(data, "files"); if (files.Length == 0 || files.Length > 4096) throw new InvalidDataException("更新文件清单数量无效。");
                var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase); long size = 0;
                foreach (object item in files)
                {
                    var row = Object(item); string path = Text(row, "path"); UpdatePaths.ProgramPath(path);
                    if (!seen.Add(path)) throw new InvalidDataException("更新包声明了重复路径。");
                    var file = new UpdateFile { Path = path, Size = Number(row, "size"), Sha256 = Text(row, "sha256"), AllowMissing = Boolean(row, "allow_missing") };
                    file.PreviousSha256 = Array(row, "previous_sha256").Select(x => x as string).ToArray();
                    if (!UpdatePaths.IsHash(file.Sha256) || file.Size > PackageLimit || file.PreviousSha256.Length > 32 || file.PreviousSha256.Any(x => !UpdatePaths.IsHash(x))) throw new InvalidDataException("更新文件摘要或大小无效。");
                    size = checked(size + file.Size); if (size > 4L * 1024 * 1024 * 1024) throw new InvalidDataException("更新解包大小超限。");
                    manifest.Files.Add(file);
                }
            }
            return manifest;
        }
        internal static void MatchIndex(UpdateManifest index, UpdateManifest embedded, byte[] bytes)
        {
            using (var sha = SHA256.Create()) if (UpdatePaths.Hex(sha.ComputeHash(bytes)) != index.ReleaseManifestSha256) throw new InvalidDataException("下载包内的发布清单与在线签名索引不一致。");
            if (index.Version != embedded.Version || index.Build != embedded.Build || index.Channel != embedded.Channel || index.SteamBuild != embedded.SteamBuild
                || index.ClientVersion != embedded.ClientVersion || index.ClientSha256 != embedded.ClientSha256 || index.Notes != embedded.Notes || index.TestFocus != embedded.TestFocus
                || index.KnownIssues != embedded.KnownIssues || index.DataCompatibility != embedded.DataCompatibility || index.RequiredUpdaterVersion != embedded.RequiredUpdaterVersion)
                throw new InvalidDataException("在线与包内的发布信息不一致。");
        }
    }
}
