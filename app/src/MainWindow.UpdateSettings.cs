using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;
using System.Xml;
using Gpw.Updates;

namespace Gpw.Client
{
    internal sealed partial class MainWindow
    {
        private void OpenUpdateSettingsDialog()
        {
            if(updateBusy||maintenanceBusy)return;
            using(var dialog=new UpdateSettingsDialog {Text="更新源设置",Name="updateSettingsWindow",ClientSize=new Size(650,580),MinimumSize=new Size(670,620),MaximizeBox=false})
            {
                Theme.Label(dialog,"在线更新源","updateSettingsHeading",24,18,600,34,18,true);
                Theme.Label(dialog,"直接检查 GitHub Release，并从同一发布下载更新包。","updateSettingsHelp",24,62,600,45,10,false).ForeColor=Theme.Muted;
                Theme.Label(dialog,"GitHub 仓库（owner/repository）","githubRepositoryLabel",24,112,600,26,10,false);
                var repository=UpdateSourceInput(dialog,"githubRepository","GitHub仓库",updateSettings.GitHubRepository,24,143,600);
                Theme.Label(dialog,"高级：稳定版清单（留空使用 GitHub）","stableSourceLabel",24,189,600,26,10,false);
                var stable=UpdateSourceInput(dialog,"stableUpdateSource","稳定版清单地址",updateSettings.StableManifestUrl,24,219,600);
                Theme.Label(dialog,"高级：测试版清单（留空使用 GitHub）","testSourceLabel",24,262,600,26,10,false);
                var test=UpdateSourceInput(dialog,"testUpdateSource","测试版清单地址",updateSettings.TestManifestUrl,24,292,600);
                var keys=new Dictionary<string,string>(updateSettings.TrustedKeys,StringComparer.Ordinal);
                var keyStatus=Theme.Label(dialog,"可信发布公钥："+keys.Count+" 个","trustedKeyStatus",24,337,600,28,10,false);
                Theme.Label(dialog,"公钥编号","publisherKeyIdLabel",24,376,90,28,10,false);
                var keyId=UpdateSourceInput(dialog,"publisherKeyId","发布者提供的公钥编号","",120,372,164);
                var add=Theme.Button(dialog,"导入发布公钥…","importPublisherKey",300,367,206,false);
                var feedback=Theme.Label(dialog,"内置本项目发布公钥；其它公钥须来自你信任的发布者。","updateSettingsFeedback",24,428,600,54,10,false);feedback.ForeColor=Theme.Muted;
                add.Click+=delegate {
                    try {
                        string id=keyId.Text.Trim();ValidatePublisherKeyId(id);
                        using(var picker=new OpenFileDialog {Title="选择可信发布公钥",Filter="RSA 公钥 (*.xml)|*.xml",CheckFileExists=true}) {
                            if(picker.ShowDialog(dialog)!=DialogResult.OK)return;
                            AddPublisherPublicKey(keys,id,picker.FileName);
                            keyStatus.Text="可信发布公钥："+keys.Count+" 个";feedback.Text="已读取公钥，点击保存后生效。";
                        }
                    } catch(Exception error) {feedback.Text=error.Message;}
                };
                var save=Theme.Button(dialog,"保存","saveUpdateSettings",368,510,120,true);
                var cancel=Theme.Button(dialog,"取消","cancelUpdateSettings",504,510,120,false);cancel.Click+=delegate {dialog.DialogResult=DialogResult.Cancel;};
                save.Click+=delegate {
                    try {
                        SaveUpdateSourceConfiguration(UpdateRoot,updateSettings,repository.Text,stable.Text,test.Text,keys);
                        dialog.DialogResult=DialogResult.OK;
                    } catch(Exception error) {feedback.Text="设置未保存："+error.Message;}
                };
                dialog.AcceptButton=save;dialog.CancelButton=cancel;dialog.ApplyScale();
                if(dialog.ShowDialog(this)==DialogResult.OK)UpdateSourceConfigurationSaved();
            }
        }
        private static TextBox UpdateSourceInput(Control parent,string name,string accessible,string value,int x,int y,int width)
        {
            var input=new TextBox {Name=name,AccessibleName=accessible,Text=value??"",Location=new Point(x,y),Size=new Size(width,30),BackColor=Theme.Surface,ForeColor=Theme.Text,BorderStyle=BorderStyle.FixedSingle,Font=Theme.Font(10,false)};parent.Controls.Add(input);return input;
        }
        private sealed class UpdateSettingsDialog : DarkWindow
        {
            internal void ApplyScale() { CompleteLayout(); }
        }
        private void UpdateSourceConfigurationSaved()
        {
            offeredUpdate=null;preparedUpdate=null;LoadUpdateSettings();
            updateTarget.Text="尚未选择更新版本";
            updateNotes.Text="更新源已变更，请重新检查或导入更新包。";
            updateStatus.Text="更新源设置已保存，未安装或切换程序。";
            RefreshUpdateButtons();
        }
        private static void ValidatePublisherKeyId(string id)
        {
            if(id==null||!System.Text.RegularExpressions.Regex.IsMatch(id.Trim(),@"^[A-Za-z0-9_.-]{1,80}$"))
                throw new InvalidDataException("请先填写发布者提供的公钥编号。");
        }
        private static void AddPublisherPublicKey(Dictionary<string,string> keys,string id,string path)
        {
            ValidatePublisherKeyId(id);id=id.Trim();
            if(new FileInfo(path).Length>32768)throw new InvalidDataException("公钥文件过大。");
            string xml=File.ReadAllText(path,Encoding.UTF8);var doc=new XmlDocument {XmlResolver=null};
            using(var reader=XmlReader.Create(new StringReader(xml),new XmlReaderSettings {DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null}))doc.Load(reader);
            if(doc.DocumentElement==null||doc.DocumentElement.Name!="RSAKeyValue"||doc.SelectSingleNode("//D|//DP|//DQ|//InverseQ|//P|//Q")!=null)
                throw new InvalidDataException("请选择 RSA 公钥文件，不能导入私钥。");
            string canonical;
            using(var rsa=new RSACryptoServiceProvider())
            {
                rsa.PersistKeyInCsp=false;rsa.FromXmlString(xml);
                if(!rsa.PublicOnly)throw new InvalidDataException("请选择 RSA 公钥文件，不能导入私钥。");
                if(rsa.KeySize<2048)throw new InvalidDataException("公钥长度须至少为 2048 位。");
                canonical=rsa.ToXmlString(false);
            }
            string pinned;
            if(new UpdateSettings().TrustedKeys.TryGetValue(id,out pinned)&&pinned!=canonical)
                throw new InvalidDataException("不能替换内置发布公钥。");
            keys[id]=canonical;
        }
        private static void SaveUpdateSourceConfiguration(string root,UpdateSettings current,string repository,string stable,string test,Dictionary<string,string> keys)
        {
            ValidateUpdateSource(stable,current.AllowLoopbackHttpForFixture);ValidateUpdateSource(test,current.AllowLoopbackHttpForFixture);
            if(!String.IsNullOrWhiteSpace(repository))GitHubReleases.ValidateRepository(repository.Trim());
            var next=new UpdateSettings {Channel=current.Channel,AutoCheck=current.AutoCheck,GitHubRepository=repository.Trim(),StableManifestUrl=stable.Trim(),TestManifestUrl=test.Trim(),AllowLoopbackHttpForFixture=current.AllowLoopbackHttpForFixture};
            foreach(var pair in keys)
            {
                string pinned;
                if(next.TrustedKeys.TryGetValue(pair.Key,out pinned))
                {
                    if(pinned!=pair.Value)throw new InvalidDataException("不能替换内置发布公钥。");
                }
                else next.TrustedKeys.Add(pair.Key,pair.Value);
            }
            next.Save(root);
        }
        private static void ValidateUpdateSource(string value,bool allowFixture)
        {
            if(String.IsNullOrWhiteSpace(value))return;
            Uri uri;
            if(!Uri.TryCreate(value.Trim(),UriKind.Absolute,out uri)||!String.IsNullOrEmpty(uri.UserInfo)||(uri.Scheme!="https"&&!(allowFixture&&uri.Scheme=="http"&&uri.IsLoopback)))throw new InvalidDataException("请填写有效的 HTTPS 版本清单地址。");
        }
    }
}
