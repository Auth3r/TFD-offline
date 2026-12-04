using System;
using System.Diagnostics;
using System.Drawing;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Gpw.Updates;

namespace Gpw.Client
{
    internal sealed partial class MainWindow
    {
        private UpdateSettings updateSettings;
        private UpdateClient updateClient;
        private UpdateManifest offeredUpdate;
        private VerifiedUpdate preparedUpdate;
        private Label updateStatus, updateTarget, updateScope, updateSource;
        private TextBox updateNotes;
        private ComboBox updateChannel;
        private CheckBox autoUpdateCheck;
        private Button checkUpdateButton, downloadUpdateButton, importUpdateButton, installUpdateButton, rollbackUpdateButton, cancelUpdateButton;
        private ProgressBar updateProgress;
        private CancellationTokenSource updateCancellation;
        private System.Windows.Forms.Timer updateStateTimer;
        private bool updateBusy, loadingUpdateControls;
        private bool updateProgressRequestedVisible;
        private string UpdateRoot { get { return PythonBackendSettings.DesktopRoot; } }

        private void BuildUpdatesPage(Panel page)
        {
            page.AutoScroll=true;page.AutoScrollMinSize=new Size(0,598);
            Theme.Label(page,"版本更新","updatesHeading",0,0,700,38,18,true);
            Theme.Label(page,"当前版本","currentUpdateLabel",0,53,95,28,10,false).ForeColor=Theme.Muted;
            Theme.Label(page,"v"+ReleaseIdentity.Version+" · "+ReleaseIdentity.Build,"installedUpdateVersion",100,53,610,28,12,true);
            Theme.Label(page,"更新渠道","updateChannelLabel",0,96,96,28,10,false);
            updateChannel=new ComboBox {Name="updateChannel",AccessibleName="更新渠道",DropDownStyle=ComboBoxStyle.DropDownList,Location=new Point(100,93),Size=new Size(146,30),Font=Theme.Font(10,false),BackColor=Theme.Surface,ForeColor=Theme.Text};
            updateChannel.Items.AddRange(new object[]{"稳定版","测试版"});page.Controls.Add(updateChannel);
            updateChannel.DrawMode=DrawMode.OwnerDrawFixed;updateChannel.ItemHeight=23;
            updateChannel.DrawItem+=delegate(object sender,DrawItemEventArgs e) {
                using(var brush=new SolidBrush((e.State&DrawItemState.Selected)!=0?Theme.AccentSurface:Theme.Surface))e.Graphics.FillRectangle(brush,e.Bounds);
                if(e.Index>=0)TextRenderer.DrawText(e.Graphics,updateChannel.Items[e.Index].ToString(),updateChannel.Font,e.Bounds,Theme.Text,TextFormatFlags.Left|TextFormatFlags.VerticalCenter);
                e.DrawFocusRectangle();
            };
            autoUpdateCheck=new CheckBox {Name="autoUpdateCheck",Text="启动时检查更新",Location=new Point(270,92),Size=new Size(220,32),Font=Theme.Font(10,false),ForeColor=Theme.Text};page.Controls.Add(autoUpdateCheck);
            var sources=Theme.Button(page,"更新源设置…","updateSourceSettings",500,89,180,false);sources.Click+=delegate {OpenUpdateSettingsDialog();};
            updateSource=Theme.Label(page,"未配置在线更新源","updateSourceSummary",0,136,710,42,10,false);updateSource.ForeColor=Theme.Muted;
            checkUpdateButton=Theme.Button(page,"检查更新","checkUpdates",0,192,132,false);
            downloadUpdateButton=Theme.Button(page,"下载更新包","downloadUpdate",148,192,152,false);
            importUpdateButton=Theme.Button(page,"导入本地更新包","importLocalUpdate",316,192,184,false);
            cancelUpdateButton=Theme.Button(page,"取消","cancelUpdate",516,192,150,false);
            checkUpdateButton.Click+=async delegate {await CheckUpdates(false);};downloadUpdateButton.Click+=async delegate {await DownloadUpdate();};importUpdateButton.Click+=async delegate {await ImportUpdate();};
            cancelUpdateButton.Click+=delegate {if(updateCancellation!=null)updateCancellation.Cancel();};
            updateTarget=Theme.Label(page,"尚未选择更新版本","targetUpdateVersion",0,252,710,34,12,true);
            updateScope=Theme.Label(page,"客户端 "+ReleaseIdentity.ClientRevision+" · Steam Build "+ReleaseIdentity.SteamBuild,"updateCompatibility",0,291,710,48,10,false);updateScope.ForeColor=Theme.Muted;
            updateNotes=new TextBox {Name="updateReleaseNotes",AccessibleName="更新说明、测试重点与已知问题",Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.None,Location=new Point(0,345),Size=new Size(710,74),Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right,BackColor=Theme.Background,ForeColor=Theme.Text,BorderStyle=BorderStyle.None,Font=Theme.Font(10,false),Text="检查更新，或导入已经下载的程序更新包。",TabStop=false};page.Controls.Add(updateNotes);
            updateProgress=new ProgressBar {Name="updateProgress",AccessibleName="更新进度",Location=new Point(0,437),Size=new Size(710,6),Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right,Visible=false};page.Controls.Add(updateProgress);
            updateStatus=Theme.Label(page,"就绪","updateState",0,457,710,36,10,false);updateStatus.ForeColor=Theme.Muted;
            installUpdateButton=Theme.Button(page,"安装并重开启动器","installUpdate",0,510,206,true);rollbackUpdateButton=Theme.Button(page,"切回上一版程序","rollbackUpdate",222,510,190,false);
            var testSave=Theme.Button(page,"管理测试存档","updateTestSave",428,510,180,false);testSave.Click+=delegate {NavigatePage("saves");};
            installUpdateButton.Click+=delegate {HandoffUpdate(false);};rollbackUpdateButton.Click+=delegate {HandoffUpdate(true);};
            foreach(Control child in page.Controls)if(child is Label&&child.Width>500)child.Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right;
            foreach(Control child in page.Controls)if(child.Top>=89)child.Top+=38;
            Theme.Label(page,"GitHub 项目地址","updateProjectLabel",0,91,110,28,10,false).ForeColor=Theme.Muted;
            LinkLabel project=Theme.Link(page,ProductInfo.GitHubUrl,"versionsGitHubLink",116,91,594);
            project.Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right;
            project.LinkClicked+=delegate {OpenProjectPage();};
            LoadUpdateSettings();
            updateChannel.SelectedIndexChanged+=delegate {if(loadingUpdateControls||updateBusy||maintenanceBusy)return;updateSettings.Channel=updateChannel.SelectedIndex==1?"test":"stable";offeredUpdate=null;preparedUpdate=null;updateTarget.Text="尚未选择更新版本";updateNotes.Text=updateSettings.Channel=="test"?"测试版请使用独立测试存档。切换渠道只改变查询，不会安装程序。":"稳定版更新由发布者提供，安装前可查看说明。";SaveUpdateSettings();RefreshUpdateSource();RefreshUpdateButtons();};
            autoUpdateCheck.CheckedChanged+=delegate {if(!loadingUpdateControls&&!maintenanceBusy){updateSettings.AutoCheck=autoUpdateCheck.Checked;SaveUpdateSettings();}};
            updateStateTimer=new System.Windows.Forms.Timer {Interval=1000};updateStateTimer.Tick+=delegate {RefreshUpdateButtons();};updateStateTimer.Start();
            Shown+=async delegate {if(updateSettings.AutoCheck&&!String.IsNullOrWhiteSpace(updateSettings.ManifestUrl(updateSettings.Channel)))await CheckUpdates(true);};
            FormClosed+=delegate {if(updateCancellation!=null)updateCancellation.Cancel();updateStateTimer.Stop();updateStateTimer.Dispose();};
        }
        private void LoadUpdateSettings()
        {
            loadingUpdateControls=true;
            try {updateSettings=UpdateSettings.Load(UpdateRoot);}catch(Exception error){updateSettings=new UpdateSettings();updateStatus.Text="更新配置读取失败："+error.Message;}
            updateClient=new UpdateClient(UpdateRoot,updateSettings);updateChannel.SelectedIndex=updateSettings.Channel=="test"?1:0;autoUpdateCheck.Checked=updateSettings.AutoCheck;
            ResetModernUpdateSourceDraft();
            loadingUpdateControls=false;RefreshUpdateSource();RefreshUpdateButtons();
        }
        private void SaveUpdateSettings()
        {
            try {updateSettings.Save(UpdateRoot);updateClient=new UpdateClient(UpdateRoot,updateSettings);}catch(Exception error){updateStatus.Text="更新设置未保存："+error.Message;}
        }
        private void RefreshUpdateSource()
        {
            string url=updateSettings.ManifestUrl(updateSettings.Channel);
            bool github=!String.IsNullOrWhiteSpace(updateSettings.GitHubRepository)&&String.IsNullOrWhiteSpace(updateSettings.Channel=="test"?updateSettings.TestManifestUrl:updateSettings.StableManifestUrl);
            updateSource.Text=github?"GitHub Release · "+updateSettings.GitHubRepository+(updateSettings.Channel=="test"?" · 测试版":" · 稳定版"):String.IsNullOrWhiteSpace(url)?"未配置在线更新源；可独立导入本地程序更新包。":"在线更新源："+url;
            if(updateSettings.TrustedKeys.Count==0)updateSource.Text+="\r\n尚未配置发布公钥，安装前需验证发布来源。";
        }
        private bool CanHandoffUpdate {get {return !maintenanceBusy&&!runtimeBusy&&!app.LocalRuntime.Lifecycle.Active&&!app.LocalRuntime.OfflineExitConfirmationPending;}}
        private void RefreshUpdateButtons()
        {
            if(checkUpdateButton==null||IsDisposed)return;
            checkUpdateButton.Enabled=!updateBusy&&!maintenanceBusy;importUpdateButton.Enabled=!updateBusy&&!maintenanceBusy;downloadUpdateButton.Enabled=!updateBusy&&!maintenanceBusy&&offeredUpdate!=null;
            installUpdateButton.Enabled=!updateBusy&&preparedUpdate!=null&&CanHandoffUpdate;
            try {rollbackUpdateButton.Enabled=!updateBusy&&CanHandoffUpdate&&UpdateInstaller.HasPrevious(UpdateRoot);}catch {rollbackUpdateButton.Enabled=false;}
            cancelUpdateButton.Enabled=updateBusy;updateChannel.Enabled=!updateBusy&&!maintenanceBusy;autoUpdateCheck.Enabled=!updateBusy&&!maintenanceBusy;
            foreach(Control button in Controls.Find("updateSourceSettings",true))button.Enabled=!updateBusy&&!maintenanceBusy;
            if(!updateBusy&&preparedUpdate!=null&&!CanHandoffUpdate)updateStatus.Text="本局操作仍在运行，正常结束后可安装；更新不会关闭游戏。";
            RefreshMaintenanceControls();
            PushModernState();
        }
        private IProgress<UpdateProgress> UiUpdateProgress()
        {
            return new Progress<UpdateProgress>(value=>{if(IsDisposed||Disposing)return;updateProgressRequestedVisible=true;updateProgress.Visible=true;updateStatus.Text=value.Message;if(value.Percent<0)updateProgress.Style=ProgressBarStyle.Marquee;else {updateProgress.Style=ProgressBarStyle.Continuous;updateProgress.Value=Math.Max(0,Math.Min(100,value.Percent));}PushModernState();});
        }
        private async Task UpdateOperation(Func<CancellationToken,Task> operation)
        {
            if(updateBusy||maintenanceBusy)return;updateBusy=true;updateCancellation=new CancellationTokenSource();RefreshUpdateButtons();
            try {await operation(updateCancellation.Token);}
            catch(OperationCanceledException){if(!IsDisposed)updateStatus.Text="操作已取消，已安装程序保持不变。";}
            catch(Exception error){if(!IsDisposed)updateStatus.Text=error.Message;app.Log.Write("update-operation",error);}
            finally {updateCancellation.Dispose();updateCancellation=null;updateBusy=false;if(!IsDisposed){updateProgress.Style=ProgressBarStyle.Continuous;RefreshUpdateButtons();}}
        }
        private async Task CheckUpdates(bool background)
        {
            await UpdateOperation(async token=>{offeredUpdate=await updateClient.CheckAsync(updateSettings.Channel,UiUpdateProgress(),token);preparedUpdate=null;ShowUpdateManifest(offeredUpdate);updateStatus.Text="已验证更新清单，查看说明后可下载。";if(!background)NavigatePage("versions");});
        }
        private async Task DownloadUpdate()
        {
            if(offeredUpdate==null)return;await UpdateOperation(async token=>{preparedUpdate=await updateClient.DownloadAsync(offeredUpdate,UiUpdateProgress(),token);ShowUpdateManifest(preparedUpdate.Manifest);updateStatus.Text="更新包校验完成，尚未安装。";});
        }
        private async Task ImportUpdate()
        {
            using(var picker=new OpenFileDialog {Title="选择程序更新包",Filter="TFD 程序更新包 (*.zip)|*.zip",CheckFileExists=true,Multiselect=false}){if(picker.ShowDialog(this)!=DialogResult.OK)return;await ImportUpdateFile(picker.FileName);}
        }
        internal async Task ImportUpdateFile(string selected)
        {
            await UpdateOperation(async token=>{preparedUpdate=await updateClient.ImportLocalAsync(selected,UiUpdateProgress(),token);offeredUpdate=null;ShowUpdateManifest(preparedUpdate.Manifest);updateStatus.Text="本地更新包校验完成，尚未安装。";});
        }
        private void ShowUpdateManifest(UpdateManifest value)
        {
            updateTarget.Text="v"+value.Version+" · "+(value.Channel=="test"?"测试版":"稳定版")+" · "+value.Build;
            updateScope.Text="客户端 "+value.ClientRevision+" · Steam Build "+(String.IsNullOrWhiteSpace(value.SupportedBuild)?"未登记":value.SupportedBuild)+"\r\n数据兼容："+value.DataCompatibility+" · 更新器要求 "+value.MinUpdaterVersion;
            updateNotes.ScrollBars=ScrollBars.Vertical;updateNotes.Text="更新说明\r\n"+value.Notes+"\r\n\r\n测试重点\r\n"+value.TestFocus+"\r\n\r\n已知问题\r\n"+value.KnownIssues;
        }
        private void HandoffUpdate(bool rollback)
        {
            if(updateBusy||!CanHandoffUpdate){updateStatus.Text="请先正常结束本局操作，更新不会关闭游戏。";return;}
            try {string plan=rollback?UpdateInstaller.PrepareRollbackHandoff(UpdateRoot,Process.GetCurrentProcess().Id,true):UpdateInstaller.PrepareHandoff(UpdateRoot,preparedUpdate,Process.GetCurrentProcess().Id,true);UpdateInstaller.StartUpdater(UpdateRoot,plan);Close();}
            catch(Exception error){updateStatus.Text="未交接更新："+error.Message;app.Log.Write("update-handoff",error);}
        }
    }
}
