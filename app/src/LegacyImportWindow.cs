using System;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Collections.Generic;

namespace Gpw.Client
{
    internal sealed class LegacySaveCandidate
    {
        public string path {get;set;}
        public string file_name {get;set;}
        public string account_username {get;set;}
        public string game_name {get;set;}
        public int character_count {get;set;}
        public int selected_level {get;set;}
        public long gold {get;set;}
        public override string ToString() {return game_name+"  ·  "+character_count+"角色  ·  当前"+selected_level+"级  ·  金币"+gold.ToString("N0")+"  ·  "+file_name;}
    }
    internal sealed class LegacyImportWindow : DarkWindow
    {
        internal LegacyImportWindow(string source,List<LegacySaveCandidate> choices,Func<string,string,string,Task> import)
        {
            Text="导入旧存档";ClientSize=new Size(760,390);MinimumSize=Size;MaximizeBox=false;
            StartPosition=FormStartPosition.CenterParent;bool busy=false;
            Theme.Label(this,"导入 V71 旧存档","importTitle",24,20,710,36,18,true);
            Theme.Label(this,"先确认游戏内名字和进度。仅导入副本，原档与本包已有进度均保留。","importDescription",24,65,710,36,10,false);
            var location=Theme.Label(this,source,"legacySource",24,105,710,30,10,false);location.AutoEllipsis=true;
            Theme.Label(this,"选择要继续的进度","candidateLabel",24,144,710,28,10,false);
            var candidates=new ComboBox {Name="legacyCandidates",DropDownStyle=ComboBoxStyle.DropDownList,Bounds=new Rectangle(24,176,710,30),Font=Theme.Font(10,false),DropDownWidth=1000};
            foreach(var choice in choices)candidates.Items.Add(choice);Controls.Add(candidates);
            var detail=Theme.Label(this,"请选择并核对目标存档。","confirmedIdentity",24,216,710,42,10,false);
            var status=Theme.Label(this,"选择并核对进度后直接导入，无需旧账号或密码。请先关闭旧版游戏和启动器。","importStatus",24,270,710,44,10,false);
            var start=Theme.Button(this,"确认这份进度，导入并继续","confirmLegacyImport",400,338,330,true);start.Enabled=false;
            candidates.SelectedIndexChanged+=delegate {
                var selected=candidates.SelectedItem as LegacySaveCandidate;
                if(selected!=null){detail.Text="游戏内名字："+selected.game_name+"；当前角色 "+selected.selected_level+" 级；金币 "+selected.gold.ToString("N0")+"\r\n源文件："+selected.file_name;}
                start.Enabled=!busy&&selected!=null;
            };
            if(choices.Count==1)candidates.SelectedIndex=0;
            start.Click+=async delegate {
                var selected=candidates.SelectedItem as LegacySaveCandidate;if(busy||selected==null)return;
                busy=true;start.Enabled=false;candidates.Enabled=false;
                status.Text="正在校验并复制所选旧存档…";
                try {await import(source,selected.path,selected.game_name);DialogResult=DialogResult.OK;}
                catch(Exception e){status.Text=e.Message;}
                finally{busy=false;candidates.Enabled=true;start.Enabled=candidates.SelectedItem!=null;}
            };
            FormClosing+=delegate(object s,FormClosingEventArgs e){if(busy)e.Cancel=true;};AcceptButton=start;CompleteLayout();
        }
    }
}
