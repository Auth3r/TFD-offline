using System;
using System.IO;
using System.Xml;
using System.Xml.Serialization;

namespace Gpw.Client
{
    public sealed class ClientSettings
    {
        public int SchemaVersion = 1;
        public int AcceptedNoticeRevision;
        public string AcceptedAtUtc = "";
        public string GameDirectory = "";
        public string M1Program = "";
        public string AccountDirectory = "";
        public string ThemeId = "classic";
        public string InterfaceStyle = "modern";
        public string ModernTheme = "dark";
        public double ModernZoom = 1.0;
        public string ModernBackgroundId = "";
    }

    internal sealed class SettingsStore
    {
        private readonly string file;
        public string Warning { get; private set; }
        public SettingsStore(string directory) { file = Path.Combine(directory, "settings.xml"); }
        private ClientSettings Read(string path)
        {
            if (new FileInfo(path).Length > 65536) throw new InvalidDataException("设置文件过大。");
            using (XmlReader reader = XmlReader.Create(path, new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null, MaxCharactersInDocument = 65536 }))
            {
                ClientSettings settings = (ClientSettings)new XmlSerializer(typeof(ClientSettings)).Deserialize(reader);
                if (settings.SchemaVersion != 1) throw new NotSupportedException("设置由其他版本创建，请保留数据并使用对应客户端。");
                return settings;
            }
        }
        private static string Category(Exception ex)
        {
            if (ex is InvalidDataException) return "容量超限";
            if (ex is InvalidOperationException || ex is XmlException) return "格式损坏";
            if (ex is UnauthorizedAccessException) return "权限拒绝";
            if (ex is FileNotFoundException || ex is DirectoryNotFoundException) return "文件不存在";
            return "I/O 错误";
        }
        public ClientSettings Load()
        {
            try { return Read(file); }
            catch (FileNotFoundException) { return new ClientSettings(); }
            catch (DirectoryNotFoundException) { return new ClientSettings(); }
            catch (NotSupportedException) { throw; }
            catch (Exception ex)
            {
                if (!(ex is InvalidDataException || ex is InvalidOperationException || ex is XmlException))
                    throw new IOException("设置读取失败（" + Category(ex) + "）。原件保留；请检查访问权限，或使用 --data-dir 指定独立可写目录重试。", ex);
                string reason = Category(ex), backupReason = "文件不存在";
                ClientSettings backup = null;
                try { backup = Read(file + ".bak"); }
                catch (NotSupportedException) { throw; }
                catch (Exception other)
                {
                    if (!(other is IOException || other is InvalidDataException || other is InvalidOperationException || other is XmlException || other is UnauthorizedAccessException)) throw;
                    backupReason = Category(other);
                    if (other is UnauthorizedAccessException || (other is IOException && !(other is FileNotFoundException || other is DirectoryNotFoundException || other is InvalidDataException)))
                        throw new IOException("备份读取失败（" + backupReason + "）；原件保留，请恢复权限后重试。", other);
                    if (!(other is FileNotFoundException || other is DirectoryNotFoundException))
                        File.Move(file + ".bak", file + ".bak.damaged-" + Guid.NewGuid().ToString("N"));
                }
                PreserveDamaged();
                if (backup != null)
                {
                    Warning = "主设置" + reason + "，已从备份恢复，损坏原件保留。请核对历史目录。";
                    Save(backup); return backup;
                }
                Warning = "主设置" + reason + "；备份" + backupReason + "。原件保留。请重新确认声明并保存设置；可关闭程序后从保留文件恢复。";
                return new ClientSettings();
            }
        }
        private void PreserveDamaged()
        {
            File.Move(file, file + ".damaged-" + DateTime.UtcNow.ToString("yyyyMMddHHmmssfff") + "-" + Guid.NewGuid().ToString("N"));
        }
        public void Save(ClientSettings settings)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string temporary = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                using (FileStream stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    new XmlSerializer(typeof(ClientSettings)).Serialize(stream, settings);
                    stream.Flush(true);
                }
                if (File.Exists(file)) File.Replace(temporary, file, file + ".bak");
                else File.Move(temporary, file);
            }
            finally { if (File.Exists(temporary)) File.Delete(temporary); }
        }
    }
}
