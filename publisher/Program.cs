using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using Gpw.Updates;

namespace Gpw.Publishing
{
    internal static class Publisher
    {
        internal const string LegacyImportSha = "e3f2c86f1d4ff7bf94dda3c1ddee67a1887d426fcdfd239236d9ae3fe1c83b4b";
        internal const string ActivityQueryProfileError = "每日玩法原生查询签名缺失、重复或不匹配。";
        internal const string ActivityServiceProfileError = "每日玩法原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> ActivityQuerySignatures = new Dictionary<long, string>
        {
            { 0x1a5b190, "488b42204533c04885c0410f95c04c03" },
            { 0x44f6990, "40554881eca0000000488be9e8ff6306" },
            { 0x3705300, "48895c24084889742410574883ec4033" },
            { 0x44f6d50, "48895c2408574883ec20488bda488bf9" },
            { 0x33edaf0, "488b42204533c04885c0410f95c04c03" },
            { 0x44f7550, "40554881eca0000000488be9e83f5806" },
            { 0x3705910, "48895c24084889742410574883ec4033" },
            { 0x44f7950, "48895c2420574883ec60488b05c7af16" },
            { 0x44f7500, "40574883ec20488bf9e892580600488b" },
            { 0x40e2000, "48895c24084889742410574883ec2048" }
        };
        internal static readonly Tuple<long, long, long>[] ActivityServiceSlots =
        {
            Tuple.Create(0x9b70a80L, 0L, 0x37055b0L), Tuple.Create(0x9b70a80L, 8L, 0x1125450L),
            Tuple.Create(0x9b70a80L, 16L, 0x52d35c0L), Tuple.Create(0x9b70a80L, 24L, 0x18eb9e0L),
            Tuple.Create(0x9b70a80L, 32L, 0x113e8a0L), Tuple.Create(0x9b70a80L, 40L, 0x52d8ec0L),
            Tuple.Create(0x9b70a80L, 48L, 0x52d8ee0L), Tuple.Create(0x9b70a80L, 56L, 0x1125450L),
            Tuple.Create(0x9b6f640L, 0L, 0x3705c50L), Tuple.Create(0x9b6f640L, 8L, 0x1125450L),
            Tuple.Create(0x9b6f640L, 16L, 0x52d35c0L), Tuple.Create(0x9b6f640L, 24L, 0x18eb9e0L),
            Tuple.Create(0x9b6f640L, 32L, 0x113e8a0L), Tuple.Create(0x9b6f640L, 40L, 0x52d8ec0L),
            Tuple.Create(0x9b6f640L, 48L, 0x52d8ee0L), Tuple.Create(0x9b6f640L, 56L, 0x1125450L)
        };
        internal const string EndgameQueryProfileError = "虚空玩法与世界难度原生签名缺失、重复或不匹配。";
        internal const string EndgameServiceProfileError = "虚空玩法原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> EndgameSignatures = new Dictionary<long, string>
        {
            { 0x4567fa0, "4c8bdc41564881ecb0000000488b8188" },
            { 0x433cd70, "e92b0affffcccccccccccccccccccccc" },
            { 0x432d7a0, "448b51044c8bda4c8bc94585d20f84a5" },
            { 0x432c980, "48895c24105556574154415541564157" },
            { 0x432d500, "4885c90f848702000048894c24085541" },
            { 0x3d07ae0, "488d0589cc240548894210488d4218f2" },
            { 0x1144420, "488d4108c3cccccccccccccccccccccc" },
            { 0x1144430, "488b0133d248ff6018cccccccccccccc" },
            { 0x1144bb0, "40534883ec20488d0593fbe007488bd9" },
            { 0x36fa570, "488bc4534883ec5048897010488bda48" },
            { 0x44e6840, "48895c24084889742410574883ec2041" },
            { 0x36fa890, "48895c2420574883ec50488974246033" },
            { 0x44e62b0, "48896c24104889742418574883ec2049" },
            { 0x3731210, "488bc44889580848897010574883ec50" },
            { 0x4553950, "488954241048894c24085341554883ec" },
            { 0x422a010, "48895c24104889742418574883ec7048" },
            { 0x422b250, "48895c2420574883ec20488b018bda48" },
            { 0x4229b70, "48895c24104889742418574883ec2048" },
            { 0x7a1a800, "83b908020000007e54488b8100020000" },
            { 0x4e1dea9, "e8c2bc40ff488bcb8b10e888d240ff48" },
        };
        internal static readonly Tuple<long, long, long>[] EndgameSlots =
        {
            Tuple.Create(0xa1e8b90L, 0L, 0x3d07ae0L),
            Tuple.Create(0xa1e8b90L, 8L, 0x1144420L),
            Tuple.Create(0xa1e8b90L, 16L, 0x1144430L),
            Tuple.Create(0xa1e8b90L, 24L, 0x1144bb0L),
            Tuple.Create(0x9b6dd10L, 0L, 0x36fb970L),
            Tuple.Create(0x9b6dd10L, 8L, 0x1125450L),
            Tuple.Create(0x9b6dd10L, 16L, 0x52d35c0L),
            Tuple.Create(0x9b6dd10L, 24L, 0x18eb9e0L),
            Tuple.Create(0x9b6dd10L, 32L, 0x113e8a0L),
            Tuple.Create(0x9b6dd10L, 40L, 0x52d8ec0L),
            Tuple.Create(0x9b6dd10L, 48L, 0x52d8ee0L),
            Tuple.Create(0x9b6dd10L, 56L, 0x1125450L),
            Tuple.Create(0x9b90cb0L, 0L, 0x3731620L),
            Tuple.Create(0x9b90cb0L, 8L, 0x1125450L),
            Tuple.Create(0x9b90cb0L, 16L, 0x52d35c0L),
            Tuple.Create(0x9b90cb0L, 24L, 0x18eb9e0L),
            Tuple.Create(0x9b90cb0L, 32L, 0x113e8a0L),
            Tuple.Create(0x9b90cb0L, 40L, 0x52d8ec0L),
            Tuple.Create(0x9b90cb0L, 48L, 0x52d8ee0L),
            Tuple.Create(0x9b90cb0L, 56L, 0x1125450L),
        };
        internal const string ErosionReloginProfileError = "净化重登与世界难度原生签名缺失、重复或不匹配。";
        internal const string ErosionReloginSlotError = "净化重登原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> ErosionReloginSignatures = new Dictionary<long, string>
        {
            { 0x4337c70, "48895c24084889742410574883ec2048" },
            { 0x4553500, "48895c2408574883ec20488bda488bf9" },
            { 0x4553560, "405541544881ec980000004c8be2488b" },
            { 0x3731380, "48895c24104889742418574883ec2048" },
            { 0x4133110, "8b41304c8bd1440fb60a3b415c743b48" },
            { 0x422b140, "48895c2408574883ec20488b018bda48" },
            { 0x422b320, "ff9018030000488bcee8f25b29008998" },
            { 0x4e1de98, "807b6800751a41b001488d542430488b" },
            { 0x4e161eb, "e8504f41ff498d8f600700008bd3488b" },
            { 0x481e913, "e828c8a0ff488b742438488bd5488bcf" },
            { 0x481f6c5, "e876baa0ff488d4c2440e88c5c90fc48" },
            { 0x4e2f499, "e8a2bc3fff498b4500498bcd488b150c" },
        };
        internal static readonly Tuple<long, long, long>[] ErosionReloginSlots =
        {
            Tuple.Create(0x9b90cb0L, 616L, 0x52bab30L),
            Tuple.Create(0x9b90cb0L, 800L, 0x4553560L),
        };
        static readonly string[] Required = { "app/bin/GPW.Client.exe", "app/bin/GPW.Client.exe.config", "updater/TFD.Updater.exe",
            "offline_entry.py", "legacy_import.py", "client_state.py", "test_profile_copy.py", "adapter/python_desktop_adapter.py", "backend/source-manifest.json" };
        internal static int Main(string[] args)
        {
            try
            {
                if (args.Length != 8 || args[0] != "--candidate" || args[2] != "--input" || args[4] != "--key" || args[6] != "--out")
                    throw new InvalidDataException("用法：TFD.Publish --candidate <干净独立程序候选> --input <发布输入JSON> --key <外部私钥XML> --out <新输出目录>");
                Generate(args[1], args[3], args[5], args[7]); Console.WriteLine("已生成并回读验证；未上传或发布。"); return 0;
            }
            catch (Exception error) { Console.Error.WriteLine(error.Message); return 2; }
        }
        static bool Within(string path, string root)
        { return path.Equals(root, StringComparison.OrdinalIgnoreCase) || path.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase); }
        static string Absolute(string path)
        {
            if (!Regex.IsMatch(path ?? "", @"^[A-Za-z]:[\\/]")) throw new InvalidDataException("需要明确的本机绝对路径。");
            return UpdatePaths.Root(path);
        }
        static Dictionary<string, object> ReadObject(string path)
        {
            UpdatePaths.NoLinks(path);
            if (new FileInfo(path).Length > UpdateTrust.EnvelopeLimit) throw new InvalidDataException("发布输入或组件清单过大。");
            return UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(path, new UTF8Encoding(false, true))));
        }
        static void RejectStateTree(string path)
        {
            if (!Directory.Exists(path)) return;
            UpdatePaths.NoLinks(path);
            // Stop on the first file. No data/log/cache contents are read.
            foreach (string child in Directory.EnumerateFileSystemEntries(path))
            {
                UpdatePaths.NoLinks(child);
                if (File.Exists(child)) throw new InvalidDataException("发布输入必须是干净程序候选；个人数据、日志或缓存仍在目录中。");
                RejectStateTree(child);
            }
        }
        static void CleanCandidate(string candidate)
        {
            foreach (string name in new[] { "data", "logs", "cache", "caches", "licensing", "profile", "saves", "accounts" }) RejectStateTree(UpdatePaths.Child(candidate, name));
            foreach (string name in new[] { "runtime.local.xml", "runtime.local.xml.bak", "update.local.xml", "update.local.xml.bak" })
                if (File.Exists(UpdatePaths.Child(candidate, "config/" + name))) throw new InvalidDataException("候选仍含本机配置，不能发布。");
            // Public config templates may remain in the clean source, but ProgramPath
            // forbids every config/ entry from the signed update payload.
        }
        static byte[] Bytes(object value) { return new UTF8Encoding(false).GetBytes(UpdateTrust.Json.Serialize(value)); }
        static string Hash(byte[] bytes) { using (var sha = SHA256.Create()) return UpdatePaths.Hex(sha.ComputeHash(bytes)); }
        static string StreamHash(Stream input) { input.Position = 0; using (var sha = SHA256.Create()) return UpdatePaths.Hex(sha.ComputeHash(input)); }
        sealed class IssuedArchive : IDisposable
        {
            readonly FileStream file;
            readonly ZipArchive archive;
            readonly Dictionary<string,ZipArchiveEntry> members=new Dictionary<string,ZipArchiveEntry>(StringComparer.OrdinalIgnoreCase);
            readonly Dictionary<string,Tuple<long,string>> declared=new Dictionary<string,Tuple<long,string>>(StringComparer.OrdinalIgnoreCase);
            internal readonly string Sha256;
            internal IssuedArchive(Dictionary<string,object> spec,string candidate,string output)
            {
                string path=Absolute(UpdateTrust.Text(spec,"path")),root=UpdateTrust.Text(spec,"root");Sha256=UpdateTrust.Text(spec,"sha256");
                if(Within(path,candidate)||Within(path,output)||!UpdatePaths.IsHash(Sha256)||!root.EndsWith("/",StringComparison.Ordinal))throw new InvalidDataException("基础发行ZIP须为外部固定干净归档。");
                UpdatePaths.Relative(root.Substring(0,root.Length-1));
                file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);
                try
                {
                    if(file.Length!=UpdateTrust.Number(spec,"size")||StreamHash(file)!=Sha256)throw new InvalidDataException("基础发行ZIP身份不一致。");
                    file.Position=0;archive=new ZipArchive(file,ZipArchiveMode.Read,true);var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    foreach(var entry in archive.Entries)
                    {
                        if(!entry.FullName.StartsWith(root,StringComparison.Ordinal))throw new InvalidDataException("基础发行ZIP根目录不一致。");
                        string relative=entry.FullName.Substring(root.Length);if(relative.Length==0&&entry.FullName.EndsWith("/",StringComparison.Ordinal))continue;
                        bool directory=relative.EndsWith("/",StringComparison.Ordinal);UpdatePaths.Relative(directory?relative.TrimEnd('/'):relative);
                        if(!seen.Add(relative)||((int)((uint)entry.ExternalAttributes>>16)&0xF000)==0xA000||(entry.ExternalAttributes&(int)FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("基础发行ZIP含重复或链接成员。");
                        if(directory)continue;
                        string low=relative.ToLowerInvariant();string[] parts=low.Split('/');string name=parts[parts.Length-1];
                        if(low.StartsWith("data/",StringComparison.Ordinal)||parts.Any(p=>new[]{"logs","cache","caches","__pycache__","licensing","saves","sessions","profiles","savegames"}.Contains(p))
                            ||low.EndsWith("-wal",StringComparison.Ordinal)||low.EndsWith("-shm",StringComparison.Ordinal)||new[]{".sav",".bak",".lock",".dmp",".pyc"}.Contains(Path.GetExtension(low))
                            ||new[]{"runtime.local.xml","update.local.xml","local-session.json","local-device.json","launcher-settings.json","world-profile-773919.json","migration-receipt.json","launcher-accounts.sqlite3","characters.sqlite3","accounts.sqlite3","m1-win64-shipping.exe"}.Contains(name)
                            ||(new[]{".sqlite3",".sqlite",".db"}.Contains(Path.GetExtension(low))&&relative!="backend/evidence/client-update-20261117/content-catalog.sqlite3"))throw new InvalidDataException("基础发行ZIP含个人数据或非内容数据库。");
                        members.Add(relative,entry);
                    }
                    ZipArchiveEntry manifest;if(!members.TryGetValue("发行清单.json",out manifest)||manifest.Length>8*1024*1024)throw new InvalidDataException("基础发行ZIP缺少发行清单。");
                    byte[] raw;using(var stream=manifest.Open())using(var bytes=new MemoryStream()){stream.CopyTo(bytes);raw=bytes.ToArray();}
                    if(Hash(raw)!=UpdateTrust.Text(spec,"manifest_sha256"))throw new InvalidDataException("基础发行清单身份不一致。");
                    var json=new System.Web.Script.Serialization.JavaScriptSerializer{MaxJsonLength=8*1024*1024};var record=UpdateTrust.Object(json.DeserializeObject(Encoding.UTF8.GetString(raw)));
                    foreach(object item in UpdateTrust.Array(record,"files"))
                    {
                        var row=UpdateTrust.Object(item);string name=UpdateTrust.Text(row,"path");UpdatePaths.Relative(name);
                        string sha=UpdateTrust.Text(row,"sha256");long size=UpdateTrust.Number(row,"bytes");ZipArchiveEntry entry;
                        if(declared.ContainsKey(name)||!UpdatePaths.IsHash(sha)||!members.TryGetValue(name,out entry)||entry.Length!=size)throw new InvalidDataException("基础发行清单与ZIP成员不一致。");
                        declared.Add(name,Tuple.Create(size,sha));
                    }
                    if(members.Keys.Any(x=>x!="发行清单.json"&&!declared.ContainsKey(x)))throw new InvalidDataException("基础发行ZIP含未登记文件。");
                }
                catch{if(archive!=null)archive.Dispose();file.Dispose();throw;}
            }
            internal Stream Open(UpdateFile program)
            {
                Tuple<long,string> row;
                if(!declared.TryGetValue(program.Path,out row)||row.Item1!=program.Size||row.Item2!=program.Sha256)throw new InvalidDataException("程序成员未由固定基础发行清单提供。");
                return members[program.Path].Open();
            }
            public void Dispose(){archive.Dispose();file.Dispose();}
        }
        internal static string SourceIdentity(IEnumerable<KeyValuePair<string, string>> entries)
        {
            var pairs = entries.OrderBy(x => x.Key, StringComparer.Ordinal).Select(x => new[] { x.Key, x.Value }).ToArray();
            return Hash(Bytes(pairs));
        }
        static void Cohort(string candidate, Dictionary<string, object> input, Dictionary<string, UpdateFile> files)
        {
            foreach (string name in Required) if (!files.ContainsKey(name)) throw new InvalidDataException("完整程序候选缺少必要成员：" + name);
            foreach(string name in new[]{"app/bin/GPW.Client.exe","updater/TFD.Updater.exe"})
            {
                string path=UpdatePaths.Child(candidate,name);
                try
                {
                    // PE/CLR metadata only; no assembly is loaded for execution.
                    if(AssemblyName.GetAssemblyName(path).Version.ToString()!=ReleaseIdentity.AssemblyVersion || FileVersionInfo.GetVersionInfo(path).FileVersion!=ReleaseIdentity.FileVersion)
                        throw new InvalidDataException("桌面/更新器版本与统一版本登记不一致。");
                }
                catch(BadImageFormatException error){throw new InvalidDataException("桌面/更新器缺少可核验的程序版本。",error);}
            }
            string sourcePath = UpdatePaths.Child(candidate, "backend/source-manifest.json");
            if (files["backend/source-manifest.json"].Sha256 != UpdateTrust.Text(input, "source_manifest_sha256")) throw new InvalidDataException("源码锁摘要与发布输入不一致。");
            var source = ReadObject(sourcePath); var seen = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (UpdateTrust.Text(source, "target_client_sha256") != ReleaseIdentity.ClientSha256) throw new InvalidDataException("源码锁客户端身份不匹配。");
            object[] roster = UpdateTrust.Array(source, "files");
            if (roster.Length != 301 || UpdateTrust.Number(input, "source_roster_count") != 301) throw new InvalidDataException("此版本要求完整301项源码锁。");
            foreach (object raw in roster)
            {
                var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row, "relative"), sha = UpdateTrust.Text(row, "sha256");
                string path = "backend/" + UpdatePaths.Relative(relative); UpdatePaths.ProgramPath(path);
                if (seen.ContainsKey(relative) || !UpdatePaths.IsHash(sha) || !files.ContainsKey(path) || files[path].Sha256 != sha) throw new InvalidDataException("源码成员缺失、重复或混入另一候选。");
                seen.Add(relative, sha);
            }
            string identity = SourceIdentity(seen);
            if (identity != UpdateTrust.Text(source, "final_source_identity_sha256") || identity != UpdateTrust.Text(input, "source_identity_sha256")) throw new InvalidDataException("完整源码身份与301项成员不一致。");
            foreach (string path in files.Keys.Where(x => x.StartsWith("backend/", StringComparison.Ordinal)))
                if (path != "backend/source-manifest.json" && !seen.ContainsKey(path.Substring(8))) throw new InvalidDataException("程序清单包含源码锁之外的后台成员。");
            string adapter = File.ReadAllText(UpdatePaths.Child(candidate, "adapter/python_desktop_adapter.py"), Encoding.UTF8);
            var ids = Regex.Matches(adapter, @"^SOURCE_ID\s*=\s*['" + "\"" + @"]([0-9a-f]{64})['" + "\"" + @"]\s*$", RegexOptions.Multiline);
            if (ids.Count != 1 || ids[0].Groups[1].Value != identity) throw new InvalidDataException("适配器与完整源码身份不一致。");
            if (files["legacy_import.py"].Sha256 != LegacyImportSha) throw new InvalidDataException("当前发布必须保留已核选择导入及WAL一致性备份实现。");
            var native = ReadObject(UpdatePaths.Child(candidate, "backend/assets/native-entry-manifest.json"));
            var signatureContract = UpdateTrust.Object(native["signature_contract"]);
            if (UpdateTrust.Text(native, "target_client_sha256") != ReleaseIdentity.ClientSha256
                || UpdateTrust.Text(native, "scope") != "773919-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin"
                || UpdateTrust.Array(native, "enabled_modules").Length != 17
                || UpdateTrust.Number(signatureContract, "required_code_entries") != 141
                || UpdateTrust.Number(signatureContract, "required_field_boss_scheduler_vtable_slots") != 4
                || UpdateTrust.Number(signatureContract, "required_shop_caller_entries") != 3
                || UpdateTrust.Number(signatureContract, "required_shop_predicates") != 2
                || UpdateTrust.Number(signatureContract, "required_wallcrasher_mode_code_entries") != 2)
                throw new InvalidDataException("原生组件清单与已审17模块、141签名及虚空玩法/世界难度/活动/破墙者/商店范围不一致。");
            var modeSignatures = new Dictionary<string, string>(StringComparer.Ordinal)
            {
                { "0x44fc046", "488d55c0488bcee87edaffff41c68588" },
                { "0x79b9680", "48894c24085355565741574883ec3048" }
            };
            object[] modeEntries = UpdateTrust.Array(signatureContract, "wallcrasher_mode_entry_signatures");
            if (modeEntries.Length != modeSignatures.Count) throw new InvalidDataException("破墙者模式缺少两项已核原生入口签名。");
            foreach (object raw in modeEntries)
            {
                var entry = UpdateTrust.Object(raw); string rva = UpdateTrust.Text(entry, "rva"), expected;
                if (!modeSignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(entry, "prefix16") != expected)
                    throw new InvalidDataException("破墙者模式原生入口签名缺失、重复或不匹配。");
                modeSignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_activity_query_code_entries")
                || !signatureContract.ContainsKey("activity_query_entry_signatures")
                || UpdateTrust.Number(signatureContract, "required_activity_query_code_entries") != 10)
                throw new InvalidDataException(ActivityQueryProfileError);
            var activitySignatures = new Dictionary<long, string>(ActivityQuerySignatures);
            object[] activityEntries = UpdateTrust.Array(signatureContract, "activity_query_entry_signatures");
            if (activityEntries.Length != activitySignatures.Count) throw new InvalidDataException(ActivityQueryProfileError);
            foreach (object raw in activityEntries)
            {
                var entry = UpdateTrust.Object(raw); long rva = UpdateTrust.Number(entry, "rva"); string expected;
                if (!activitySignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(entry, "prefix16") != expected)
                    throw new InvalidDataException(ActivityQueryProfileError);
                activitySignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_activity_service_vtable_slots")
                || !signatureContract.ContainsKey("activity_service_vtable_slots")
                || UpdateTrust.Number(signatureContract, "required_activity_service_vtable_slots") != 16)
                throw new InvalidDataException(ActivityServiceProfileError);
            var activitySlots = new HashSet<Tuple<long, long, long>>(ActivityServiceSlots);
            object[] slotEntries = UpdateTrust.Array(signatureContract, "activity_service_vtable_slots");
            if (slotEntries.Length != activitySlots.Count) throw new InvalidDataException(ActivityServiceProfileError);
            foreach (object raw in slotEntries)
            {
                var entry = UpdateTrust.Object(raw);
                var slot = Tuple.Create(UpdateTrust.Number(entry, "vtable_rva"), UpdateTrust.Number(entry, "offset"), UpdateTrust.Number(entry, "target_rva"));
                if (!activitySlots.Remove(slot)) throw new InvalidDataException(ActivityServiceProfileError);
            }
            if (!signatureContract.ContainsKey("required_endgame_code_entries")
                || !signatureContract.ContainsKey("endgame_entry_signatures")
                || UpdateTrust.Number(signatureContract, "required_endgame_code_entries") != 20)
                throw new InvalidDataException(EndgameQueryProfileError);
            var endgameSignatures = new Dictionary<long, string>(EndgameSignatures);
            object[] endgameEntries = UpdateTrust.Array(signatureContract, "endgame_entry_signatures");
            if (endgameEntries.Length != endgameSignatures.Count) throw new InvalidDataException(EndgameQueryProfileError);
            foreach (object raw in endgameEntries)
            {
                var entry = UpdateTrust.Object(raw); long rva = UpdateTrust.Number(entry, "rva"); string expected;
                if (!endgameSignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(entry, "prefix16") != expected)
                    throw new InvalidDataException(EndgameQueryProfileError);
                endgameSignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_endgame_vtable_slots")
                || !signatureContract.ContainsKey("endgame_vtable_slots")
                || UpdateTrust.Number(signatureContract, "required_endgame_vtable_slots") != 20)
                throw new InvalidDataException(EndgameServiceProfileError);
            var endgameSlots = new HashSet<Tuple<long, long, long>>(EndgameSlots);
            object[] endgameSlotEntries = UpdateTrust.Array(signatureContract, "endgame_vtable_slots");
            if (endgameSlotEntries.Length != endgameSlots.Count) throw new InvalidDataException(EndgameServiceProfileError);
            foreach (object raw in endgameSlotEntries)
            {
                var entry = UpdateTrust.Object(raw);
                var slot = Tuple.Create(UpdateTrust.Number(entry, "vtable_rva"), UpdateTrust.Number(entry, "offset"), UpdateTrust.Number(entry, "target_rva"));
                if (!endgameSlots.Remove(slot)) throw new InvalidDataException(EndgameServiceProfileError);
            }
            if (!signatureContract.ContainsKey("required_erosion_relogin_code_entries") || !signatureContract.ContainsKey("erosion_relogin_entry_signatures")
                || UpdateTrust.Number(signatureContract, "required_erosion_relogin_code_entries") != 12)
                throw new InvalidDataException(ErosionReloginProfileError);
            var reloginSignatures = new Dictionary<long, string>(ErosionReloginSignatures);
            object[] reloginEntries = UpdateTrust.Array(signatureContract, "erosion_relogin_entry_signatures");
            if (reloginEntries.Length != reloginSignatures.Count) throw new InvalidDataException(ErosionReloginProfileError);
            foreach (object raw in reloginEntries)
            {
                var row = UpdateTrust.Object(raw); long rva = UpdateTrust.Number(row, "rva"); string expected;
                if (!reloginSignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(row, "prefix16") != expected)
                    throw new InvalidDataException(ErosionReloginProfileError);
                reloginSignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_erosion_relogin_vtable_slots") || !signatureContract.ContainsKey("erosion_relogin_vtable_slots")
                || UpdateTrust.Number(signatureContract, "required_erosion_relogin_vtable_slots") != 2)
                throw new InvalidDataException(ErosionReloginSlotError);
            var reloginSlots = new HashSet<Tuple<long, long, long>>(ErosionReloginSlots);
            object[] reloginSlotEntries = UpdateTrust.Array(signatureContract, "erosion_relogin_vtable_slots");
            if (reloginSlotEntries.Length != reloginSlots.Count) throw new InvalidDataException(ErosionReloginSlotError);
            foreach (object raw in reloginSlotEntries)
            {
                var row = UpdateTrust.Object(raw);
                if (!reloginSlots.Remove(Tuple.Create(UpdateTrust.Number(row, "vtable_rva"), UpdateTrust.Number(row, "offset"), UpdateTrust.Number(row, "target_rva"))))
                    throw new InvalidDataException(ErosionReloginSlotError);
            }
            var nativeSeen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (object raw in UpdateTrust.Array(native, "enabled_modules"))
            {
                var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row, "relative"), sha = UpdateTrust.Text(row, "sha256");
                if (!nativeSeen.Add(relative) || !seen.ContainsKey(relative) || seen[relative] != sha) throw new InvalidDataException("原生启用模块与源码锁不一致。");
            }
            if (!new[] { "tools/launcher_void_vessel_bridge.js", "tools/launcher_difficulty_bridge.js", "tools/launcher_session_bridge.js" }.All(nativeSeen.Contains)) throw new InvalidDataException("缺少已审虚空舰、净化进度或世界难度组件。");
            if (!nativeSeen.Contains("tools/launcher_wallcrasher_mode_bridge.js")) throw new InvalidDataException("缺少已审破墙者专用地图模式组件。");
        }
        static Dictionary<string, object> Metadata(Dictionary<string, object> input, string schema)
        {
            string channel = UpdateTrust.Text(input, "channel");
            if ((channel != "stable" && channel != "test") || channel != ReleaseIdentity.Channel) throw new InvalidDataException("发布渠道与本次编译版本登记不一致。");
            return new Dictionary<string, object> { {"schema", schema}, {"version", ReleaseIdentity.Version}, {"build", ReleaseIdentity.Build}, {"channel", channel},
                {"steam_build", ReleaseIdentity.SteamBuild}, {"client_version", ReleaseIdentity.ClientRevision}, {"client_sha256", ReleaseIdentity.ClientSha256},
                {"notes", UpdateTrust.Text(input,"notes",true)}, {"test_focus", UpdateTrust.Text(input,"test_focus",true)}, {"known_issues",UpdateTrust.Text(input,"known_issues",true)},
                {"required_updater_version", ReleaseIdentity.UpdaterVersion}, {"data_compatibility", "tfd773919-schema23"},
                {"minimum_data_schema", 23}, {"maximum_data_schema", 23}, {"requires_migration", false} };
        }
        static byte[] Sign(Dictionary<string, object> payload, string keyId, RSACryptoServiceProvider rsa)
        {
            byte[] raw = Bytes(payload), signature = rsa.SignData(raw, CryptoConfig.MapNameToOID("SHA256"));
            return Bytes(new Dictionary<string, object> { {"schema","tfd.signed-update.v1"},{"key_id",keyId},
                {"payload",Convert.ToBase64String(raw)},{"signature",Convert.ToBase64String(signature)} });
        }
        internal static UpdateSettings SignerTrust(string keyId,string publicKey)
        {
            var trust=new UpdateSettings();string existing;
            if(trust.TrustedKeys.TryGetValue(keyId,out existing))
            {
                if(!UpdateTrust.SamePublicKey(existing,publicKey))throw new InvalidDataException("发布密钥与同编号内置信任锚不同，未创建产物。");
            }
            else trust.TrustedKeys.Add(keyId,publicKey);
            return trust;
        }
        static void NewBytes(string path, byte[] bytes)
        { using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { output.Write(bytes, 0, bytes.Length); output.Flush(true); } }
        static void Readback(string path, byte[] envelope, UpdateManifest manifest)
        {
            using (var zip = ZipFile.OpenRead(path))
            {
                if (zip.Entries.Count != manifest.Files.Count + 1) throw new InvalidDataException("发布ZIP成员数量不一致。");
                var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach (var entry in zip.Entries)
                {
                    if (!seen.Add(entry.FullName)) throw new InvalidDataException("发布ZIP存在重复成员。");
                    using (var stream = entry.Open()) using (var sha = SHA256.Create())
                    {
                        string expected; long bytes;
                        if (entry.FullName == "update.manifest.json") { expected = Hash(envelope); bytes = envelope.Length; }
                        else { var file = manifest.Files.Single(x => x.Path == entry.FullName); expected = file.Sha256; bytes = file.Size; }
                        if (entry.Length != bytes || UpdatePaths.Hex(sha.ComputeHash(stream)) != expected) throw new InvalidDataException("发布ZIP回读摘要或大小不一致。");
                    }
                }
                if (!seen.Contains("update.manifest.json") || manifest.Files.Any(x => !seen.Contains(x.Path))) throw new InvalidDataException("发布ZIP缺少清单成员。");
            }
        }
        internal static void Generate(string candidatePath, string inputPath, string privateKeyPath, string outputPath)
        {
            string candidate = Absolute(candidatePath), output = Absolute(outputPath), keyPath = Absolute(privateKeyPath);
            inputPath = Absolute(inputPath);
            if (!Directory.Exists(candidate) || Directory.Exists(output) || File.Exists(output) || Within(output, candidate) || Within(candidate, output)
                || Within(keyPath, candidate) || Within(keyPath, output)) throw new InvalidDataException("候选、外部私钥与新输出目录必须分开；不覆盖已有输出。");
            var input = ReadObject(inputPath);
            if (UpdateTrust.Text(input,"schema") != "tfd.publish-input.v1" || UpdateTrust.Text(input,"candidate_kind") != "reviewed-independent-program-cohort"
                || !Absolute(UpdateTrust.Text(input,"candidate_root")).Equals(candidate,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("发布输入未绑定本次独立程序候选。");
            string keyId = UpdateTrust.Text(input,"key_id");
            if (!Regex.IsMatch(keyId,@"^[A-Za-z0-9_.-]{1,80}$")) throw new InvalidDataException("发布公钥编号无效。");
            string url = UpdateTrust.Text(input,"package_url"); UpdateClient.AllowedUri(url,new UpdateSettings());
            CleanCandidate(candidate);
            var files = new Dictionary<string, UpdateFile>(StringComparer.OrdinalIgnoreCase); var handles = new Dictionary<string, FileStream>(StringComparer.Ordinal);IssuedArchive issued=null;
            try
            {
                object archiveSpec;if(input.TryGetValue("base_archive",out archiveSpec))issued=new IssuedArchive(UpdateTrust.Object(archiveSpec),candidate,output);
                foreach (object raw in UpdateTrust.Array(input,"program_files"))
                {
                    var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row,"path"); UpdatePaths.ProgramPath(relative);
                    var file = new UpdateFile { Path=relative,Size=UpdateTrust.Number(row,"size"),Sha256=UpdateTrust.Text(row,"sha256"),
                        AllowMissing=UpdateTrust.Boolean(row,"allow_missing"),PreviousSha256=UpdateTrust.Array(row,"previous_sha256").Select(x=>x as string).ToArray() };
                    if (files.Count >= 4096 || files.ContainsKey(relative) || !UpdatePaths.IsHash(file.Sha256) || file.PreviousSha256.Length > 32 || file.PreviousSha256.Any(x=>!UpdatePaths.IsHash(x))) throw new InvalidDataException("发布成员或摘要无效/重复。");
                    string path = UpdatePaths.Child(candidate,relative);
                    if(File.Exists(path))
                    {
                        var guard = new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read); handles.Add(relative,guard);
                        if (guard.Length != file.Size || StreamHash(guard) != file.Sha256) throw new InvalidDataException("候选程序大小/摘要与明确清单不一致："+relative);
                    }
                    else
                    {
                        if(issued==null)throw new InvalidDataException("候选程序缺失，且没有固定的干净基础归档。");
                        using(var stream=issued.Open(file))using(var sha=SHA256.Create())if(UpdatePaths.Hex(sha.ComputeHash(stream))!=file.Sha256)throw new InvalidDataException("基础发行程序字节与清单不一致。");
                    }
                    files.Add(relative,file);
                }
                Cohort(candidate,input,files);
                if (new FileInfo(keyPath).Length > 32768) throw new InvalidDataException("发布私钥文件过大。");
                string privateKeySha=UpdatePaths.Hash(keyPath);
                if (files.Values.Any(x=>x.Sha256==privateKeySha)) throw new InvalidDataException("发布程序成员包含发布私钥副本，未签名或打包。");
                string keyXml;
                using (var keyFile = new FileStream(keyPath,FileMode.Open,FileAccess.Read,FileShare.Read))
                using (var reader = new StreamReader(keyFile,Encoding.UTF8,true)) keyXml=reader.ReadToEnd();
                using (var rsa = new RSACryptoServiceProvider())
                {
                    var keyDoc=new XmlDocument {XmlResolver=null};
                    using(var reader=XmlReader.Create(new StringReader(keyXml),new XmlReaderSettings {DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null}))keyDoc.Load(reader);
                    if(keyDoc.DocumentElement==null||keyDoc.DocumentElement.Name!="RSAKeyValue")throw new InvalidDataException("需要RSA私钥XML。");
                    rsa.PersistKeyInCsp=false; rsa.FromXmlString(keyDoc.OuterXml); keyXml=null;
                    if (rsa.KeySize < 2048 || rsa.PublicOnly) throw new InvalidDataException("需要外部2048位以上RSA发布私钥。");
                    string publicKey=rsa.ToXmlString(false);object expectedPublic;
                    if(input.TryGetValue("expected_public_key_sha256",out expectedPublic)
                        && (!UpdatePaths.IsHash(expectedPublic as string)||Hash(Encoding.UTF8.GetBytes(publicKey))!=(string)expectedPublic))throw new InvalidDataException("发布私钥与已冻结可信公钥不一致，未创建产物。");
                    var trust=SignerTrust(keyId,publicKey);
                    var payload=Metadata(input,"tfd.program-update.v1");
                    payload.Add("files",files.Values.Select(x=>new {path=x.Path,size=x.Size,sha256=x.Sha256,previous_sha256=x.PreviousSha256,allow_missing=x.AllowMissing}).ToArray());
                    byte[] envelope=Sign(payload,keyId,rsa);var manifest=UpdateTrust.Verify(envelope,trust);
                    UpdatePaths.MakeDirectory(output);string pending=Path.Combine(output,"program-update.zip.part"),package=Path.Combine(output,"program-update.zip");
                    using (var file = new FileStream(pending,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None))
                    using (var zip = new ZipArchive(file,ZipArchiveMode.Create))
                    {
                        foreach (var row in files.Values)
                        {
                            var entry=zip.CreateEntry(row.Path,CompressionLevel.Optimal);FileStream source;
                            using(var target=entry.Open())
                            {
                                if(handles.TryGetValue(row.Path,out source)){source.Position=0;source.CopyTo(target);}
                                else using(var inputFile=issued.Open(row))inputFile.CopyTo(target);
                            }
                        }
                        using(var target=zip.CreateEntry("update.manifest.json",CompressionLevel.Optimal).Open())target.Write(envelope,0,envelope.Length);
                    }
                    Readback(pending,envelope,manifest);File.Move(pending,package);
                    var index=Metadata(input,"tfd.update-index.v1");index.Add("package_url",url);index.Add("package_size",new FileInfo(package).Length);
                    index.Add("package_sha256",UpdatePaths.Hash(package));index.Add("release_manifest_sha256",Hash(envelope));
                    byte[] signedIndex=Sign(index,keyId,rsa);UpdateTrust.MatchIndex(UpdateTrust.Verify(signedIndex,trust),manifest,envelope);
                    NewBytes(Path.Combine(output,"update-index.json"),signedIndex);
                    NewBytes(Path.Combine(output,"publisher-public-key.xml"),Encoding.UTF8.GetBytes(publicKey));
                    NewBytes(Path.Combine(output,"publish-report.json"),Bytes(new { schema="tfd.publish-result.v1", version=ReleaseIdentity.Version,build=ReleaseIdentity.Build,
                        candidate_kind="reviewed-independent-program-cohort",source_identity_sha256=UpdateTrust.Text(input,"source_identity_sha256"),source_members=301,
                        program_members=files.Count, key_id=keyId, public_key_sha256=Hash(Encoding.UTF8.GetBytes(publicKey)),input_sha256=UpdatePaths.Hash(inputPath),
                        package_sha256=UpdatePaths.Hash(package),package_bytes=new FileInfo(package).Length,zip_entries=files.Count+1,
                        signed_envelope_sha256=Hash(envelope),signed_index_sha256=Hash(signedIndex),shared_verify=true,zip_readback=true,
                        private_key_included=false,personal_state_included=false,base_archive_sha256=issued==null?"":issued.Sha256,uploaded=false,online_service_validated=false }));
                }
            }
            finally { foreach(var stream in handles.Values)stream.Dispose();if(issued!=null)issued.Dispose(); }
        }
    }
}
