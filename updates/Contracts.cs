using System;
using System.Collections.Generic;
using System.IO;
using System.Xml;

namespace Gpw.Updates
{
    public sealed class UpdateProgress
    {
        public string State { get; set; }
        public string Message { get; set; }
        public int Percent { get; set; }
        public long BytesReceived { get; set; }
        public long TotalBytes { get; set; }
        public UpdateProgress(string state, string message, int percent = -1, long received = 0, long total = 0)
        { State = state; Message = message; Percent = percent; BytesReceived = received; TotalBytes = total; }
    }

    public sealed class UpdateSettings
    {
        public string Channel { get; set; }
        public string StableManifestUrl { get; set; }
        public string TestManifestUrl { get; set; }
        public string GitHubRepository { get; set; }
        public bool AutoCheck { get; set; }
        public bool AllowLoopbackHttpForFixture { get; set; }
        public Dictionary<string, string> TrustedKeys { get; private set; }
        internal string GitHubApiBaseForFixture { get; set; }
        public UpdateSettings()
        {
            Channel = "stable"; StableManifestUrl = ""; TestManifestUrl = ""; GitHubRepository = UpdateDefaults.GitHubRepository;
            TrustedKeys = new Dictionary<string, string>(StringComparer.Ordinal);
            if (UpdateDefaults.PublisherKeyId.Length != 0 && UpdateDefaults.PublisherPublicKeyXml.Length != 0)
                TrustedKeys.Add(UpdateDefaults.PublisherKeyId, UpdateDefaults.PublisherPublicKeyXml);
        }
        public string ManifestUrl(string channel)
        {
            string configured;
            if (channel == "stable") configured = StableManifestUrl;
            else if (channel == "test") configured = TestManifestUrl;
            else throw new InvalidDataException("更新渠道无效。请选择稳定或测试渠道。");
            if (!String.IsNullOrWhiteSpace(configured)) return configured;
            return String.IsNullOrWhiteSpace(GitHubRepository) ? "" : GitHubReleases.ApiUrl(this, 1);
        }
        public static UpdateSettings Load(string root)
        {
            string path = UpdatePaths.Child(root, "config/update.local.xml");
            var result = new UpdateSettings();
            if (!File.Exists(path)) return result;
            byte[] raw = File.ReadAllBytes(path);
            if (raw.Length > 131072) throw new InvalidDataException("更新配置过大。");
            var doc = new XmlDocument { XmlResolver = null };
            using (var reader = XmlReader.Create(new MemoryStream(raw), new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null })) doc.Load(reader);
            if (doc.DocumentElement == null || doc.DocumentElement.Name != "UpdateSettings") throw new InvalidDataException("更新配置格式不匹配。");
            var element = doc.DocumentElement;
            result.Channel = Text(element, "Channel", "stable");
            result.GitHubRepository = Text(element, "GitHubRepository", UpdateDefaults.GitHubRepository);
            result.ManifestUrl(result.Channel);
            result.StableManifestUrl = Text(element, "StableManifestUrl", "");
            result.TestManifestUrl = Text(element, "TestManifestUrl", "");
            result.AutoCheck = Text(element, "AutoCheck", "false") == "true";
            result.AllowLoopbackHttpForFixture = Text(element, "AllowLoopbackHttpForFixture", "false") == "true";
            var declaredKeys = new HashSet<string>(StringComparer.Ordinal);
            foreach (XmlNode node in element.SelectNodes("TrustedKeys/Key"))
            {
                string id = node.Attributes["id"] == null ? "" : node.Attributes["id"].Value;
                if (String.IsNullOrWhiteSpace(id) || !declaredKeys.Add(id)) throw new InvalidDataException("可信更新公钥编号无效或重复。");
                string existing;
                if (result.TrustedKeys.TryGetValue(id, out existing))
                { if (!UpdateTrust.SamePublicKey(existing, node.InnerText)) throw new InvalidDataException("本机更新公钥与已内置信任锚冲突。"); }
                else result.TrustedKeys.Add(id, node.InnerText);
            }
            return result;
        }
        static string Text(XmlNode node, string name, string fallback)
        { var found = node.SelectSingleNode(name); return found == null ? fallback : found.InnerText.Trim(); }
        public void Save(string root)
        {
            ManifestUrl(Channel);
            if (!String.IsNullOrWhiteSpace(GitHubRepository)) GitHubReleases.ValidateRepository(GitHubRepository);
            if (!String.IsNullOrWhiteSpace(StableManifestUrl)) UpdateClient.AllowedUri(StableManifestUrl, this);
            if (!String.IsNullOrWhiteSpace(TestManifestUrl)) UpdateClient.AllowedUri(TestManifestUrl, this);
            foreach (var pair in TrustedKeys) { if (String.IsNullOrWhiteSpace(pair.Key)) throw new InvalidDataException("可信更新公钥编号无效。"); UpdateTrust.PublicKey(pair.Value); }
            string pinned;
            if (UpdateDefaults.PublisherKeyId.Length != 0 && TrustedKeys.TryGetValue(UpdateDefaults.PublisherKeyId, out pinned) && !UpdateTrust.SamePublicKey(pinned, UpdateDefaults.PublisherPublicKeyXml))
                throw new InvalidDataException("不能以本机配置替换内置发布公钥。");
            var doc = new XmlDocument { XmlResolver = null };
            var top = doc.CreateElement("UpdateSettings"); doc.AppendChild(top);
            Action<string, string> add = (n, v) => { var x = doc.CreateElement(n); x.InnerText = v ?? ""; top.AppendChild(x); };
            add("Channel", Channel); add("StableManifestUrl", StableManifestUrl); add("TestManifestUrl", TestManifestUrl);
            add("GitHubRepository", GitHubRepository);
            add("AutoCheck", AutoCheck ? "true" : "false");
            add("AllowLoopbackHttpForFixture", AllowLoopbackHttpForFixture ? "true" : "false");
            var keys = doc.CreateElement("TrustedKeys"); top.AppendChild(keys);
            foreach (var pair in TrustedKeys) { var key = doc.CreateElement("Key"); key.SetAttribute("id", pair.Key); key.InnerText = pair.Value; keys.AppendChild(key); }
            UpdatePaths.AtomicText(UpdatePaths.Child(root, "config/update.local.xml"), doc.OuterXml);
        }
    }

    public sealed class UpdateFile
    {
        public string Path { get; internal set; }
        public long Size { get; internal set; }
        public string Sha256 { get; internal set; }
        public string[] PreviousSha256 { get; internal set; }
        public bool AllowMissing { get; internal set; }
    }
    public sealed class UpdateManifest
    {
        public string Version { get; internal set; }
        public string Build { get; internal set; }
        public string Channel { get; internal set; }
        public string SteamBuild { get; internal set; }
        public string ClientVersion { get; internal set; }
        public string ClientSha256 { get; internal set; }
        public string ClientRevision { get { return ClientVersion; } }
        public string SupportedBuild { get { return SteamBuild; } }
        public string Notes { get; internal set; }
        public string TestFocus { get; internal set; }
        public string KnownIssues { get; internal set; }
        public string RequiredUpdaterVersion { get; internal set; }
        public string MinUpdaterVersion { get { return RequiredUpdaterVersion; } }
        public string DataCompatibility { get; internal set; }
        public int MinimumDataSchema { get; internal set; }
        public int MaximumDataSchema { get; internal set; }
        public string PackageUrl { get; internal set; }
        public long PackageSize { get; internal set; }
        public string PackageSha256 { get; internal set; }
        internal string ReleaseManifestSha256;
        internal bool IsIndex;
        public IList<UpdateFile> Files { get; internal set; }
        internal byte[] SignedEnvelope;
    }
    public sealed class VerifiedUpdate
    {
        public UpdateManifest Manifest { get; internal set; }
        public string Directory { get; internal set; }
        public string PackagePath { get; internal set; }
        public string EnvelopePath { get; internal set; }
    }
}
