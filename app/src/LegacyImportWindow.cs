using System;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Gpw.Client
{
    internal sealed class LegacySaveCandidate
    {
        public string path {get;set;}
        public string file_name {get;set;}
        public string source_fingerprint {get;set;}
        public string game_name {get;set;}
        public int character_count {get;set;}
        public int selected_level {get;set;}
        public long gold {get;set;}
    }
    internal sealed class LegacyImportWindow : DarkWindow
    {
        internal LegacyImportWindow(LegacySaveCandidate selected,Func<string,string,string,Task> import)
        {
            Text="导入旧存档";ClientSize=new Size(760,390);MinimumSize=Size;MaximizeBox=false;
            StartPosition=FormStartPosition.CenterParent;bool busy=false;
            Theme.Label(this,"导入角色存档","importTitle",24,20,710,36,18,true);
            Theme.Label(this,"先确认游戏内名字和进度。仅导入副本，原档与本包已有进度均保留。","importDescription",24,65,710,36,10,false);
            var location=Theme.Label(this,selected.path,"legacySource",24,105,710,30,10,false);location.AutoEllipsis=true;
            Theme.Label(this,"确认要继续的进度","candidateLabel",24,144,710,28,10,false);
            Theme.Label(this,"游戏内名字："+selected.game_name+"\r\n角色 "+selected.character_count+" 个；当前角色 "+selected.selected_level+" 级；金币 "+selected.gold.ToString("N0"),"confirmedIdentity",24,182,710,66,11,false);
            var status=Theme.Label(this,"账号自动处理，无需旧账号目录或密码。请先关闭正在使用这份存档的游戏和启动器。","importStatus",24,270,710,44,10,false);
            var start=Theme.Button(this,"确认这份进度，导入并继续","confirmLegacyImport",400,338,330,true);
            start.Click+=async delegate {
                if(busy)return;
                busy=true;start.Enabled=false;
                status.Text="正在校验并复制所选存档…";
                try {await import(selected.path,selected.source_fingerprint,selected.game_name);DialogResult=DialogResult.OK;}
                catch(Exception e){status.Text=e.Message;}
                finally{busy=false;start.Enabled=true;}
            };
            FormClosing+=delegate(object s,FormClosingEventArgs e){if(busy)e.Cancel=true;};AcceptButton=start;CompleteLayout();
        }
    }
}
