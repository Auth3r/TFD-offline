using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace Gpw.Client
{
    // The nine-key file is shared with launcher.py. No environment gate is a setting.
    internal sealed class SharedLaunchOptions
    {
        private static readonly string[] Keys = { "core", "observe_minimal", "observe_164_minimal", "gateway_fallback_scan", "gateway_fallback_client_scan", "gateway_fallback_tier", "shop602_structure_only", "shop602_ledger", "label" };
        private static readonly string[] BooleanKeys = { "observe_minimal", "observe_164_minimal", "gateway_fallback_scan", "gateway_fallback_client_scan", "shop602_structure_only", "shop602_ledger" };
        private readonly Dictionary<string, string> values;
        private readonly string original;
        public readonly string Path, Sha256;
        public bool ObserveMinimal { get { return Flag("observe_minimal"); } }
        public bool Observe164 { get { return Flag("observe_164_minimal"); } }
        public bool Game { get { return Flag("gateway_fallback_scan"); } }
        public bool Client { get { return Flag("gateway_fallback_client_scan"); } }
        public int Tier { get { return Int32.Parse(values["gateway_fallback_tier"]); } }
        public bool ShopStructure { get { return Flag("shop602_structure_only"); } }
        public bool ShopLedger { get { return Flag("shop602_ledger"); } }
        public bool CustomEcho { get { return (Game || Client) && !(Game && Client && Tier == 2); } }
        public string EchoDescription { get { return CustomEcho ? "自定义（Game=" + (Game ? "开" : "关") + "，Client=" + (Client ? "开" : "关") + "，档" + Tier + "）" : (Game && Client ? "开" : "关"); } }
        private bool Flag(string key) { return values[key] == "1"; }
        private SharedLaunchOptions(string path, string text)
        {
            Path = System.IO.Path.GetFullPath(path); original = text;
            values = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (string raw in text.Split('\n'))
            {
                string line = raw.Trim();
                if (line.Length == 0 || line.StartsWith("#") || line.StartsWith(";")) continue;
                int at = line.IndexOf('=');
                if (at < 0) throw new InvalidDataException("启动配置需要 键=值。");
                string key = line.Substring(0, at).Trim(), value = line.Substring(at + 1).Trim();
                if (Array.IndexOf(Keys, key) < 0 || values.ContainsKey(key)) throw new InvalidDataException("启动配置存在未知或重复键：" + key);
                values.Add(key, value);
            }
            foreach (string key in Keys) if (!values.ContainsKey(key)) throw new InvalidDataException("启动配置缺少：" + key);
            foreach (string key in BooleanKeys) if (values[key] != "0" && values[key] != "1") throw new InvalidDataException(key + " 只能填 0 或 1。");
            if (values["gateway_fallback_tier"] != "1" && values["gateway_fallback_tier"] != "2" && values["gateway_fallback_tier"] != "3") throw new InvalidDataException("gateway_fallback_tier 只能填 1、2、3。");
            using (SHA256 sha = SHA256.Create()) Sha256 = BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(text))).Replace("-", "").ToLowerInvariant();
        }
        public static SharedLaunchOptions Load(string path) { return new SharedLaunchOptions(path, File.ReadAllText(path, new UTF8Encoding(false, true)).TrimStart('\uFEFF')); }
        public SharedLaunchOptions Save(bool? echo, bool? observe, bool? observe164)
        {
            // Never replace another writer's edits with a stale UI copy.
            if (Load(Path).original != original) throw new IOException("共享启动配置已被其它入口更改，请重开启动器读取后再调整。");
            Dictionary<string, string> next = new Dictionary<string, string>(values);
            if (echo.HasValue) { next["gateway_fallback_scan"] = next["gateway_fallback_client_scan"] = echo.Value ? "1" : "0"; next["gateway_fallback_tier"] = "2"; }
            if (observe.HasValue) next["observe_minimal"] = observe.Value ? "1" : "0";
            if (observe164.HasValue) next["observe_164_minimal"] = observe164.Value ? "1" : "0";
            string[] lines = original.Split('\n');
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim(); int at = line.IndexOf('=');
                if (line.StartsWith("#") || line.StartsWith(";") || at < 0) continue;
                string key = line.Substring(0, at).Trim();
                lines[i] = key + "=" + next[key] + (lines[i].EndsWith("\r") ? "\r" : "");
            }
            string text = String.Join("\n", lines), temp = Path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            SharedLaunchOptions result = new SharedLaunchOptions(Path, text);
            try { File.WriteAllText(temp, text, new UTF8Encoding(false)); File.Replace(temp, Path, null); }
            finally { if (File.Exists(temp)) File.Delete(temp); }
            return result;
        }
        public void AppendArguments(List<string> args)
        {
            foreach (string key in BooleanKeys) args.Add("--" + (Flag(key) ? "" : "no-") + key.Replace('_', '-'));
            args.Add("--gateway-fallback-tier"); args.Add(Tier.ToString());
        }
    }

    internal sealed class LaunchSnapshot
    {
        public readonly SharedLaunchOptions Options;
        public readonly string Core, Facade, Client, Runs, Variant, Account;
        public readonly bool Capture;
        public LaunchSnapshot(SharedLaunchOptions options, string client, string variant, bool capture)
        {
            if (options == null) throw new InvalidDataException("启动配置无效，请修正 core/facade/启动配置.ini 后重开启动器。");
            if (variant != "1400-b" && variant != "1400-a") throw new InvalidOperationException("未知世界资料版本。");
            Options = options; Client = client; Variant = variant; Capture = capture;
            Core = RuntimePaths.Core; Facade = RuntimePaths.Facade; Runs = RuntimePaths.Runs; Account = RuntimePaths.AccountDatabase;
        }
        public string Source { get { return "desktop snapshot; shared=" + Options.Path + "; sha256=" + Options.Sha256 + "; account=" + Account + "; explicit full snapshot overrides shared/parent gates"; } }
        public string BuildBootstrap(bool check, bool dryRun)
        {
            List<string> args = new List<string> { "--core", Core, "--runs-root", Runs, "--client", Client, "--world-variant", Variant, "--label", "shell-session" };
            Options.AppendArguments(args);
            if (check) args.Add("--preflight");
            if (Capture) args.Add("--capture");
            if (dryRun) args.Add("--dry-run");
            string rendered = String.Join(",", args.ConvertAll(PythonString).ToArray());
            return "import sys,os;os.environ['GPW_ACCOUNT_SAVE_PATH']=" + PythonString(Account) + ";sys.path.insert(0," + PythonString(System.IO.Path.GetDirectoryName(Facade)) + ");from facade2 import main;sys.exit(main([" + rendered + "],configured_launch=True,configuration_source=" + PythonString(Source) + "))";
        }
        internal static string PythonString(string value)
        {
            // Process.StandardInput uses the system code page on .NET 4.8.
            // ASCII source preserves Unicode paths under every Windows locale.
            StringBuilder result = new StringBuilder("\"");
            for (int i = 0; i < value.Length; i++)
            {
                char c = value[i];
                if (c == '\\' || c == '"') result.Append('\\').Append(c);
                else if (Char.IsHighSurrogate(c) && i + 1 < value.Length && Char.IsLowSurrogate(value[i + 1])) { result.Append("\\U").Append(Char.ConvertToUtf32(c, value[++i]).ToString("x8")); }
                else if (c < 32 || c > 126) result.Append("\\u").Append(((int)c).ToString("x4"));
                else result.Append(c);
            }
            return result.Append('"').ToString();
        }
    }
}
