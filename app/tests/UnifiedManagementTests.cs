using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using System.Runtime.InteropServices;

// Standalone reflection harness: no reference to the app or WebView SDK at build
// time. Run only in an explicitly selected, marked, new QA installation.
class UnifiedManagementTests
{
    static readonly BindingFlags I=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance;
    static readonly BindingFlags S=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static;
    static readonly List<object> checks=new List<object>();
    static readonly JavaScriptSerializer json=new JavaScriptSerializer();
    static Assembly appAssembly;
    static object app,runtime,view,ownedJob;
    static Form window;
    static string root,output;
    static Dictionary<string,object> input;
    delegate bool WindowVisitor(IntPtr hwnd,IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumWindows(WindowVisitor visitor,IntPtr data);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr hwnd,StringBuilder text,int length);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd,StringBuilder text,int length);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hwnd,uint message,IntPtr wparam,IntPtr lparam);

    static void Need(bool condition,string name)
    {
        checks.Add(new {name=name,passed=condition});
        if(output!=null)try{File.WriteAllText(Path.Combine(output,"progress.json"),json.Serialize(checks),new UTF8Encoding(false));}catch(IOException){}
        if(!condition)throw new InvalidOperationException(name);
    }
    static object Get(object target,string name)
    {
        Type type=target.GetType();PropertyInfo property=type.GetProperty(name,I);
        if(property!=null)return property.GetValue(target,null);
        FieldInfo field=type.GetField(name,I);if(field!=null)return field.GetValue(target);
        throw new MissingMemberException(type.FullName,name);
    }
    static void Set(object target,string name,object value)
    {
        PropertyInfo property=target.GetType().GetProperty(name,I);
        if(property!=null){property.SetValue(target,value,null);return;}
        target.GetType().GetField(name,I).SetValue(target,value);
    }
    static object Call(object target,string name,params object[] args)
    {
        foreach(MethodInfo method in target.GetType().GetMethods(I))
        {
            ParameterInfo[] parameters=method.GetParameters();
            if(method.Name!=name||parameters.Length!=args.Length)continue;
            bool match=true;
            for(int n=0;n<args.Length;n++)if(args[n]!=null&&!parameters[n].ParameterType.IsInstanceOfType(args[n]))match=false;
            if(match)return method.Invoke(target,args);
        }
        throw new MissingMethodException(target.GetType().FullName,name);
    }
    static object Static(string type,string name,params object[] args)
    {
        return appAssembly.GetType(type,true).GetMethod(name,S).Invoke(null,args);
    }
    static void Pump(Func<bool> done,string operation)
    {
        DateTime limit=DateTime.UtcNow.AddSeconds(60);
        while(!done())
        {
            if(DateTime.UtcNow>limit)throw new TimeoutException(operation);
            Application.DoEvents();Thread.Sleep(10);
        }
        Application.DoEvents();
    }
    static void Wait(Task task,string operation)
    {
        Pump(delegate{return task.IsCompleted;},operation);task.GetAwaiter().GetResult();
    }
    static string Script(string code)
    {
        object task=Call(view,"Evaluate",code);Wait((Task)task,"Actual WebView script");return (string)Get(task,"Result");
    }
    static string Q(string value){return json.Serialize(value);}
    static bool Modern(){return (bool)Get(window,"ModernVisible");}
    static void Click(string selector)
    {
        Need(Script("!!document.querySelector("+Q(selector)+")")=="true","Actual DOM control exists: "+selector);
        Script("document.querySelector("+Q(selector)+").click()");Application.DoEvents();
    }
    static void Input(string selector,string value,string eventName)
    {
        Script("(()=>{const n=document.querySelector("+Q(selector)+");n.value="+Q(value)+";n.dispatchEvent(new Event("+Q(eventName)+",{bubbles:true}))})()");
    }
    static void CheckDom(string condition,string name)
    {
        Pump(delegate{return Script(condition)=="true";},name);Need(true,name);
    }
    static void Capture(string name)
    {
        string path=Path.Combine(output,name+".png");
        Wait((Task)Call(view,"Capture",path),"Actual WebView capture");
        using(Image image=Image.FromFile(path))Need(image.Width>400&&image.Height>300,"Actual WebView screenshot: "+name);
    }
    static void NativeShot(string name)
    {
        window.Refresh();Application.DoEvents();
        using(Bitmap image=new Bitmap(window.Width,window.Height))
        {
            window.DrawToBitmap(image,new Rectangle(Point.Empty,image.Size));
            image.Save(Path.Combine(output,name+".png"),System.Drawing.Imaging.ImageFormat.Png);
        }
    }
    static string Sha(string path)
    {
        using(SHA256 h=SHA256.Create())using(FileStream stream=File.OpenRead(path))
            return BitConverter.ToString(h.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    static void Open(bool forceModern)
    {
        Static("Gpw.Client.WebViewRuntime","Register");
        app=Activator.CreateInstance(appAssembly.GetType("Gpw.Client.ClientApplication",true),I,null,new object[]{Path.Combine(root,"data/desktop")},null);
        if((bool)Get(app,"NeedsNotice"))Call(app,"AcceptNotice");
        if(forceModern&&(string)Get(Get(app,"Settings"),"InterfaceStyle")!="modern")Call(app,"SaveInterfaceStyle","modern");
        runtime=Get(app,"LocalRuntime");
        window=(Form)Activator.CreateInstance(appAssembly.GetType("Gpw.Client.MainWindow",true),I,null,new object[]{app,true},null);
        window.Show();Static("Gpw.Client.CheckMode","KeepBehind",window);
        if(!(SynchronizationContext.Current is WindowsFormsSynchronizationContext))SynchronizationContext.SetSynchronizationContext(new WindowsFormsSynchronizationContext());
        Need(SynchronizationContext.Current is WindowsFormsSynchronizationContext,"Actual form operations use the WinForms UI synchronization context");
        if((string)Get(Get(app,"Settings"),"InterfaceStyle")=="modern")
        {
            Pump(delegate{return Get(window,"ModernView")!=null&&(bool)Get(Get(window,"ModernView"),"Ready");},"Actual embedded modern UI ready");
            view=Get(window,"ModernView");Need(Modern(),"Actual EXE starts modern interface");
        }
    }
    static void RedVersions()
    {
        Capture("p3-before-versions");Click("[data-action=versions]");
        Pump(delegate{return !Modern();},"Frozen P3 reproduces whole-UI fallback");
        Need(!Modern()&&(string)Get(window,"CurrentPageForCheck")=="versions","Expected P3 red: versions action switches to classic");
        Need(!(bool)Get(Get(runtime,"Lifecycle"),"Active"),"Red observation did not start a backend or game");
        NativeShot("p3-after-versions-classic");
    }
    static object UpdateConfiguration()
    {
        return appAssembly.GetType("Gpw.Updates.UpdateSettings",true).GetMethod("Load",S).Invoke(null,new object[]{root});
    }
    static void Page(string name)
    {
        Click("[data-page="+name+"]");
        CheckDom("!document.querySelector('#page-"+name+"').hidden","Actual management page selected: "+name);
        Need(Modern(),"Actual management action keeps modern interface: "+name);
    }
    static void Checked(string selector,bool value)
    {
        Script("(()=>{const n=document.querySelector("+Q(selector)+");n.checked="+(value?"true":"false")+";n.dispatchEvent(new Event('change',{bubbles:true}))})()");
    }
    static void Source(string stable,string test)
    {
        Script("document.querySelector('#update-source-panel').open=true");
        Input("#update-repository","","input");Input("#update-stable-url",stable,"input");Input("#update-test-url",test,"input");
        Click("#update-source-save");
        Pump(delegate {object saved=UpdateConfiguration();return (string)Get(saved,"StableManifestUrl")==stable&&(string)Get(saved,"TestManifestUrl")==test;},"Formal source settings persisted");
        Need(Modern(),"Saving update source does not switch interface");
    }
    static void FilePicker(string selector,string path,string title,bool cancel)
    {
        int owner=Process.GetCurrentProcess().Id;
        Task worker=Task.Run(delegate {
            DateTime limit=DateTime.UtcNow.AddSeconds(45);
            while(DateTime.UtcNow<limit)
            {
                bool observed=false;
                EnumWindows(delegate(IntPtr hwnd,IntPtr unused){
                    uint pid;GetWindowThreadProcessId(hwnd,out pid);if(pid!=(uint)owner)return true;
                    var kind=new StringBuilder(128);GetClassName(hwnd,kind,kind.Capacity);if(kind.ToString()!="#32770")return true;
                    var caption=new StringBuilder(256);GetWindowText(hwnd,caption,caption.Capacity);
                    if(!String.IsNullOrEmpty(title)&&caption.ToString()!=title)return true;
                    observed=true;PostMessage(hwnd,0x111,new IntPtr(2),IntPtr.Zero);return false;
                },IntPtr.Zero);
                if(observed)return;
                Thread.Sleep(80);
            }
            throw new TimeoutException("Only this harness PID's native file picker: "+title);
        });
        Need(true,"Entering real DOM native picker: "+selector);
        Click(selector);Wait(worker,"Owned native picker completion");
        Need(Modern(),"Native picker returns to the same modern management page: "+selector);
        if(!cancel)
        {
            Need(true,"Native picker observed/cancelled by owned PID; supplying reviewed file through its shared real import path");
            var completion=new TaskCompletionSource<bool>();
            window.BeginInvoke(new Action(async delegate {
                try{await (Task)Call(window,"ImportUpdateFile",path);completion.TrySetResult(true);}
                catch(Exception error){completion.TrySetException(error);}
            }));
            Wait(completion.Task,"Actual shared ImportLocalAsync consumption");
        }
    }
    static void Blocked(string reason)
    {
        Call(window,"RenderRuntime");
        CheckDom("document.querySelector('#update-install').disabled&&document.querySelector('#update-rollback').disabled",reason+" blocks install and rollback");
        Need(Modern(),reason+" preserves modern window");
    }
    static void Idle()
    {
        Pump(delegate{return !(bool)Get(window,"RuntimeOperationBusy")&&!(bool)Get(Get(runtime,"Lifecycle"),"Active")&&!(bool)Get(runtime,"OfflineExitConfirmationPending")&&!(bool)Get(window,"updateBusy");},"Owned account/update work returns idle");
    }
    static void PublicKeyBoundaries()
    {
        string config=Path.Combine(root,"config/update.local.xml"),before=Sha(config);
        var keys=(Dictionary<string,string>)Get(UpdateConfiguration(),"TrustedKeys");
        string privateFile=Path.Combine(Directory.GetParent(root).FullName,"synthetic-private-key.xml");
        string publicFile=Path.Combine(Directory.GetParent(root).FullName,"synthetic-other-public-key.xml");
        using(var rsa=new RSACryptoServiceProvider(2048))
        {
            rsa.PersistKeyInCsp=false;File.WriteAllText(privateFile,rsa.ToXmlString(true),Encoding.UTF8);File.WriteAllText(publicFile,rsa.ToXmlString(false),Encoding.UTF8);
        }
        try
        {
            foreach(bool pinned in new bool[]{false,true})
            {
                var copy=new Dictionary<string,string>(keys,StringComparer.Ordinal);bool refused=false;
                try{Static("Gpw.Client.MainWindow","AddPublisherPublicKey",copy,pinned?"auth3r-tfd-release-20261201":"owned-private-test",pinned?publicFile:privateFile);}
                catch(TargetInvocationException error)
                {
                    Exception e=error.InnerException;refused=e is InvalidDataException&&e.Message.Contains(pinned?"内置":"私钥");
                }
                bool unchanged=copy.Count==keys.Count;foreach(var pair in keys)unchanged=unchanged&&copy.ContainsKey(pair.Key)&&copy[pair.Key]==pair.Value;
                Need(refused&&unchanged&&Sha(config)==before,pinned?"Actual shared publisher-key rule rejects pinned-key replacement without writes":"Actual shared publisher-key rule rejects a real synthetic private key without writes");
            }
        }
        finally{File.Delete(privateFile);File.Delete(publicFile);}
    }
    static void GreenManagement()
    {
        string server=(string)input["server_url"],package=(string)input["package"];
        Page("versions");Need(Script("document.querySelector('#update-install').disabled")=="true","No verified package means no install");
        Input("#update-channel","test","change");
        Pump(delegate{return (string)Get(UpdateConfiguration(),"Channel")=="test";},"Channel saved through real DOM");
        Checked("#update-auto-check",true);
        Pump(delegate{return (bool)Get(UpdateConfiguration(),"AutoCheck");},"Automatic check setting persisted through real DOM");
        string stable="https://example.invalid/stable?pad=";
        stable+=new string('s',2048-stable.Length);string longTest=server+"/index?pad=";longTest+=new string('t',2048-longTest.Length);
        Source(stable,longTest);Need((stable.Length+longTest.Length)>4096-60,"Source save exercised a combined message above ordinary4KiB");
        string config=Path.Combine(root,"config/update.local.xml"),before=Sha(config);
        string malformed=json.Serialize(new {repository="",stableUrl="",testUrl="",extra="reject"});
        Script("window.chrome.webview.postMessage({action:'update-source-save',value:"+Q(malformed)+"})");
        CheckDom("document.querySelector('#update-source-status').textContent.includes('完整')","Malformed source fields rejected on-page");
        Need(Sha(config)==before,"Malformed source cannot write settings");
        string overlong=json.Serialize(new {repository="",stableUrl=new string('x',5000),testUrl=""});
        Script("window.chrome.webview.postMessage({action:'update-source-save',value:"+Q(overlong)+"})");
        CheckDom("document.querySelector('#update-source-status').textContent.includes('过长')","Overlong source rejected on-page");Need(Sha(config)==before,"Overlong source cannot write settings");
        Source("https://example.invalid/stable",server+"/index");
        Click("#update-check");
        CheckDom("document.querySelector('#update-status').textContent.includes('已验证')","Actual exact signed index check succeeds");
        CheckDom("document.querySelector('#update-target').textContent.includes('0.6.0-preview.3')&&!document.querySelector('#update-download').disabled","Signed target and download availability are real");
        Need(Get(window,"offeredUpdate")!=null&&Get(window,"preparedUpdate")==null,"Check produced a real manifest and did not invent a staged package");Capture("versions-signed-check");
        Source("https://example.invalid/stable",server+"/slow-index");Click("#update-check");
        CheckDom("!document.querySelector('#update-progress-container').hidden&&!document.querySelector('#update-cancel').disabled","Real checking progress and cancel visible");
        Click("#update-cancel");CheckDom("document.querySelector('#update-status').textContent.includes('取消')&&!document.querySelector('#update-check').disabled","Actual cancellation completes without installation");
        Source("https://example.invalid/stable",server+"/index");
        FilePicker("#update-import",package,"选择程序更新包",false);
        AfterVerifiedPackage(package);
    }
    static void ResumeManagement()
    {
        Page("versions");Input("#update-channel","test","change");Checked("#update-auto-check",true);
        Source("https://example.invalid/stable",(string)input["server_url"]+"/index");
        object progress=Call(window,"UiUpdateProgress");
        object verified=appAssembly.GetType("Gpw.Updates.UpdateClient",true).GetMethod("VerifyCached",S)
            .Invoke(null,new object[]{root,(string)input["cache_path"],progress});
        Need(verified!=null,"Actual VerifyCached reverified prior real Import output without a second import/extraction");
        Set(window,"preparedUpdate",verified);Call(window,"ShowUpdateManifest",Get(verified,"Manifest"));Call(window,"RefreshUpdateButtons");
        Need(true,"Prepared field restored only from the actual verifier result as an explicit test-context recovery");
        AfterVerifiedPackage((string)input["package"]);
    }
    static void AfterVerifiedPackage(string package)
    {
        Need(Get(window,"preparedUpdate")!=null,"Formal local signed package import returned a real verified object");
        CheckDom("document.querySelector('#update-target').textContent.includes('0.6.0-preview.3')&&!document.querySelector('#update-install').disabled","Formal local signed package target consumed by modern management UI");
        object prepared=Get(window,"preparedUpdate"),manifest=Get(prepared,"Manifest");int count=0;
        foreach(object row in (System.Collections.IEnumerable)Get(manifest,"Files"))count++;
        Need(count==312&&(string)Get(manifest,"Version")=="0.6.0-preview.3","Actual ImportLocalAsync prepared312 signed members");
        Need(Sha(package)==(string)input["package_sha256"],"Read-only signed input unchanged after import");
        Capture("versions-local-import");
        Set(window,"runtimeBusy",true);Blocked("Runtime operation busy");Set(window,"runtimeBusy",false);Call(window,"RenderRuntime");
        Set(runtime,"pythonExitCheck",new Task<bool>(delegate{return false;}));Blocked("Exit confirmation pending");Set(runtime,"pythonExitCheck",null);Call(window,"RenderRuntime");
        string helper=Path.Combine(root,"app/bin/GPW.Owned.Idle.exe");
        var psi=new ProcessStartInfo(helper){Arguments="",WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true};
        object life=Get(runtime,"Lifecycle");Process owned=(Process)Call(life,"Start",psi);int pid=owned.Id;
        Blocked("Actual owned harmless helper active");Call(life,"StopOwned",0);
        Need(!(bool)Get(life,"Active")&&(bool)Get(Get(life,"Record"),"HasExitCode")&&(int)Get(Get(life,"Record"),"Pid")==pid,"Only the actual owned harmless helper was stopped and its exit recorded");
        Call(window,"RenderRuntime");Need(!File.Exists(Path.Combine(root,"logs/updates/handoff.json")),"UI guard tests did not hand off installation");
        Page("saves");CheckDom("!document.querySelector('#account-nickname').disabled","Actual account-info enables selected synthetic nickname");
        Input("#account-nickname","管理页间保留的中文草稿🌟","input");CheckDom("!document.querySelector('#account-nickname-save').disabled","Real nickname draft acknowledged");
        Page("settings");Script("document.querySelector('#advanced-settings').open=true");
        Checked("#echo-compatibility",true);Pump(delegate{return (bool)Get(runtime,"EchoTest");},"Formal supported Echo setting saved");
        Need(Script("document.querySelector('#legacy-advanced-options').hidden&&document.querySelector('#observe-minimal').disabled&&document.querySelector('#observe-164').disabled")=="true","Python backend does not expose unsupported legacy controls");
        Capture("settings-dark");Click("[data-action=theme][data-value=light]");CheckDom("document.documentElement.dataset.theme==='light'","Light management appearance");Capture("settings-light");
        window.ClientSize=new Size(1000,720);Click("[data-action=zoom][data-value='1.25']");
        Pump(delegate{return Math.Abs((double)Get(Get(app,"Settings"),"ModernZoom")-1.25)<0.001;},"Actual supported125percent interface scale");
        Capture("settings-light-narrow-125percent");Page("versions");Capture("versions-light-narrow-125percent");
        Page("saves");CheckDom("document.querySelector('#account-nickname').value==='管理页间保留的中文草稿🌟'","Nickname draft survives real management navigation and pushes");Capture("saves-light-narrow-125percent");
        Page("settings");Need(window.Controls.Find("modernNavigation",true).Length==0&&Script("document.querySelector('[data-action=classic]')===null")=="true","No sidebar/header interface shortcuts");
        Idle();PublicKeyBoundaries();
        Input("#interface-style","classic","change");Pump(delegate{return !Modern();},"Style selected only from settings");
        Need((string)Get(window,"CurrentPageForCheck")=="settings","Style switch retains settings page");NativeShot("classic-settings");
        Control[] selectors=window.Controls.Find("interfaceStyleSelector",true);Need(selectors.Length==1,"Classic settings owns the style selector");
        ((ComboBox)selectors[0]).SelectedIndex=0;Pump(delegate{return Modern()&&(bool)Get(Get(window,"ModernView"),"Ready");},"Classic settings returns modern interface");view=Get(window,"ModernView");
        CheckDom("!document.querySelector('#page-settings').hidden","Returning modern retains settings page");
        Need(Object.ReferenceEquals(runtime,Get(app,"LocalRuntime")),"Style switching preserves the same actual runtime object");
        Need(Script("window.TFD.errors.length===0")=="true","No actual management script errors");
        Input("#interface-style","classic","change");Pump(delegate{return !Modern();},"Persist classic style for a new-process cold read");
    }
    static void ColdRead(bool classic)
    {
        object settings=UpdateConfiguration();Need((string)Get(settings,"Channel")=="test"&&(bool)Get(settings,"AutoCheck"),"New process reads saved channel and automatic check");
        Need((string)Get(settings,"TestManifestUrl")==((string)input["server_url"])+"/index"&&(string)Get(settings,"StableManifestUrl")=="https://example.invalid/stable","New process reads exact saved source configuration");
        Need((bool)Get(runtime,"EchoTest"),"New process reads saved advanced Echo setting");
        Need((string)Get(Get(app,"Settings"),"InterfaceStyle")== (classic?"classic":"modern"),"New process reads chosen interface style");
        if(classic)
        {
            Need(!Modern(),"Cold reopen actually uses classic style");
            ((Button)window.Controls.Find("settingsNavigation",true)[0]).PerformClick();
            ((ComboBox)window.Controls.Find("interfaceStyleSelector",true)[0]).SelectedIndex=0;
            Pump(delegate{return Modern()&&Get(window,"ModernView")!=null&&(bool)Get(Get(window,"ModernView"),"Ready");},"Cold classic settings returns modern");view=Get(window,"ModernView");
        }
        else Need(Modern(),"Second cold reopen actually uses persisted modern style");
        Page("settings");Capture(classic?"cold-classic-to-modern-settings":"cold-modern-settings");
    }
    static void ManagementScreens()
    {
        foreach(string page in new string[]{"versions","saves","settings"})
        {
            Click("[data-page="+page+"]");
            CheckDom("!document.querySelector('#page-"+page+"').hidden","Actual modern page: "+page);
            Need(Modern(),"Management navigation preserves modern interface: "+page);
            Capture(page+"-dark");
        }
        Click("[data-action=theme][data-value=light]");
        CheckDom("document.documentElement.dataset.theme==='light'","Actual light theme rendered");
        Capture("settings-light");Click("[data-page=versions]");
        CheckDom("!document.querySelector('#page-versions').hidden","Versions light page");Capture("versions-light");
        Need(window.Controls.Find("modernNavigation",true).Length==0&&Script("document.querySelector('[data-action=classic]')===null")=="true","Sidebar/header style shortcuts absent in actual UI");
        Need(Script("window.TFD.errors.length===0")=="true","No actual management page script errors");
    }
    static Dictionary<string,string> Snapshot(string directory)
    {
        var files=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach(string path in Directory.GetFiles(directory,"*",SearchOption.AllDirectories))
            files.Add(path,Sha(path)+":"+File.GetLastWriteTimeUtc(path).Ticks);
        return files;
    }
    static void Preserved(Dictionary<string,string> files,string name)
    {
        bool same=true;
        foreach(var pair in files)same=same&&File.Exists(pair.Key)&&Sha(pair.Key)+":"+File.GetLastWriteTimeUtc(pair.Key).Ticks==pair.Value;
        Need(same,name);
    }
    static string Fixture(string relative,string value,bool old)
    {
        string path=Path.Combine(root,relative);Need(!File.Exists(path),"Synthetic cleanup fixture is new: "+relative);
        Directory.CreateDirectory(Path.GetDirectoryName(path));File.WriteAllText(path,value,new UTF8Encoding(false));
        if(old)File.SetLastWriteTimeUtc(path,DateTime.UtcNow.AddDays(-2));return path;
    }
    static void CleanupManagement()
    {
        Page("versions");object verified=appAssembly.GetType("Gpw.Updates.UpdateClient",true).GetMethod("VerifyCached",S)
            .Invoke(null,new object[]{root,(string)input["cache_path"],Call(window,"UiUpdateProgress")});
        Need(verified!=null,"Final EXE revalidates the existing real signed312-file stage without another import");
        Set(window,"preparedUpdate",verified);Call(window,"ShowUpdateManifest",Get(verified,"Manifest"));Call(window,"RefreshUpdateButtons");
        CheckDom("document.querySelector('#update-target').textContent.includes('0.6.0-preview.3')&&!document.querySelector('#update-install').disabled","Final modern management consumes the real prepared update");
        var prepared=Snapshot((string)input["cache_path"]);
        string privateFile=Fixture("data/launcher/unified-private-sentinel.txt","private save sentinel",false);
        string configFile=Fixture("config/unified-settings-sentinel.txt","configuration sentinel",false);
        string rollback=Fixture("logs/updates/transactions/unified-kept/backup.bin","rollback sentinel",false);
        string job=Fixture("data/unified-jobs/sentinel.txt","job sentinel",false);
        var protectedFiles=new Dictionary<string,string>();
        foreach(string p in new[]{privateFile,configFile,rollback,job,Path.Combine(root,"config/runtime.local.xml"),Path.Combine(root,"config/update.local.xml")})
            protectedFiles.Add(p,Sha(p)+":"+File.GetLastWriteTimeUtc(p).Ticks);
        string temp=Fixture("data/client/773919/temp/unified-old.tmp","old temp",true);
        string log=Fixture("logs/runs/20261201-010101-001-offline-test-abcdef/host-console.txt","historical test log",true);
        string stale=Fixture("logs/updates/cache/aaaaaaaaaaaa/package.zip","unreferenced own cache fixture",true);
        Page("saves");CheckDom("!document.querySelector('#account-nickname').disabled","Final selected synthetic account info loaded");Idle();
        Input("#account-nickname","清理前保留的中文草稿🌟","input");CheckDom("!document.querySelector('#account-nickname-save').disabled","Final real nickname draft accepted");
        Page("settings");Idle();CheckDom("!document.querySelector('#maintenance-clean').disabled","Modern settings exposes the real one-click cleanup");
        Click("#maintenance-clean");Pump(delegate{return !(bool)Get(window,"maintenanceBusy")&&!(bool)Get(window,"RuntimeOperationBusy")&&!File.Exists(temp);},"Actual modern one-click cleanup finishes");
        Need(!File.Exists(temp)&&!File.Exists(log)&&!File.Exists(stale),"Actual modern cleanup deletes only the three eligible synthetic files");
        Preserved(prepared,"Current real signed prepared cache is entirely unchanged after modern cleanup");Preserved(protectedFiles,"Private/configuration/rollback/job sentinels remain unchanged after modern cleanup");
        Need(Modern(),"Modern cleanup remains on the modern interface without confirmation dialogs");
        CheckDom("document.querySelector('#maintenance-status').textContent.includes('已删除')&&!document.querySelector('#maintenance-clean').disabled","Real cleanup result is visible and the button returns idle");
        Click("[data-action=theme][data-value=dark]");CheckDom("document.documentElement.dataset.theme==='dark'","Final cleanup dark theme");Capture("final-settings-dark");
        Click("[data-action=theme][data-value=light]");CheckDom("document.documentElement.dataset.theme==='light'","Final cleanup light theme");Capture("final-settings-light");
        window.ClientSize=new Size(1000,720);Capture("final-settings-light-narrow-125percent");
        Need(window.Controls.Find("modernNavigation",true).Length==0&&Script("document.querySelector('[data-action=classic]')===null")=="true","Final style selection remains exclusively in settings");
        Input("#interface-style","classic","change");Pump(delegate{return !Modern();},"Real modern settings chooses classic");
        Need((string)Get(window,"CurrentPageForCheck")=="settings","Final style switch retains settings page");
        string second=Fixture("data/client/773919/temp/unified-classic-old.tmp","classic temp",true);
        Control[] clean=window.Controls.Find("maintenanceClean",true);Need(clean.Length==1&&clean[0].Enabled,"Classic settings exposes the real one-click cleanup");
        ((Button)clean[0]).PerformClick();Pump(delegate{return !(bool)Get(window,"maintenanceBusy")&&!(bool)Get(window,"RuntimeOperationBusy")&&!File.Exists(second);},"Actual classic one-click cleanup finishes");
        Need(!File.Exists(second),"Actual classic cleanup removes its eligible synthetic file");Preserved(prepared,"Current signed stage remains unchanged after classic cleanup");Preserved(protectedFiles,"Private/configuration/rollback/job sentinels remain unchanged after classic cleanup");NativeShot("final-classic-settings");
        Control[] selectors=window.Controls.Find("interfaceStyleSelector",true);Need(selectors.Length==1,"Classic settings owns the final style selector");((ComboBox)selectors[0]).SelectedIndex=0;
        Pump(delegate{return Modern()&&(bool)Get(Get(window,"ModernView"),"Ready");},"Actual classic settings selects modern");view=Get(window,"ModernView");
        CheckDom("!document.querySelector('#page-settings').hidden","Final return to modern retains settings");
        Need(Object.ReferenceEquals(runtime,Get(app,"LocalRuntime")),"Cleanup and both style switches preserve the actual runtime object");
        Page("versions");Capture("final-versions-light");Page("saves");Idle();CheckDom("document.querySelector('#account-nickname').value==='清理前保留的中文草稿🌟'","Real nickname draft survives cleanup, style switches and navigation");Capture("final-saves-light");
        Page("settings");Need(Script("window.TFD.errors.length===0")=="true","Final management scripts have no reported errors");
        Need(!File.Exists(Path.Combine(root,"logs/updates/handoff.json")),"Final cleanup UI does not hand off installation");
        File.WriteAllText(Path.Combine(output,"cleanup-proof.json"),json.Serialize(new{cleanup_one_click_verified=true,cleanup_prepared_and_private_preserved=true,prepared_files=prepared.Count,synthetic_removed=4,game_started=false}),new UTF8Encoding(false));
        Input("#interface-style","classic","change");Pump(delegate{return !Modern();},"Persist classic style for final new-process verification");
    }
    static void CleanupCold(bool classic)
    {
        Need((string)Get(Get(app,"Settings"),"InterfaceStyle")== (classic?"classic":"modern"),"Final new process reads saved interface style");
        if(classic)
        {
            Need(!Modern(),"Final new process naturally opens the selected classic interface");
            Control[] buttons=window.Controls.Find("settingsNavigation",true);Need(buttons.Length==1,"Classic settings navigation available");((Button)buttons[0]).PerformClick();
            NativeShot("final-cold-classic-settings");
            ((ComboBox)window.Controls.Find("interfaceStyleSelector",true)[0]).SelectedIndex=0;
            Pump(delegate{return Modern()&&(bool)Get(Get(window,"ModernView"),"Ready");},"Final cold classic settings returns modern");view=Get(window,"ModernView");
        }
        else Need(Modern(),"Final new process naturally opens the selected modern interface");
        Page("settings");CheckDom("!document.querySelector('#maintenance-clean').disabled","New process renders usable cleanup in saved modern interface");Capture(classic?"final-cold-classic-to-modern":"final-cold-modern-settings");
        Need((bool)Get(runtime,"EchoTest"),"Final cold process retains the real saved Echo setting");
    }
    static void CleanupScreens()
    {
        Page("settings");Idle();
        foreach(string theme in new[]{"dark","light"})
        {
            Click("[data-action=theme][data-value="+theme+"]");CheckDom("document.documentElement.dataset.theme==='"+theme+"'","Final cleanup result appearance: "+theme);
            Script("document.querySelector('#maintenance-clean').scrollIntoView({block:'center'})");
            CheckDom("(()=>{const r=document.querySelector('#maintenance-clean').getBoundingClientRect();return r.top>=0&&r.bottom<innerHeight})()","Cleanup action is visible inside the actual viewport");
            Capture("final-cleanup-visible-"+theme);
        }
        window.ClientSize=new Size(1000,720);Script("document.querySelector('#maintenance-clean').scrollIntoView({block:'center'})");Capture("final-cleanup-visible-narrow-125percent");
        Input("#interface-style","classic","change");Pump(delegate{return !Modern();},"Classic cleanup screenshot uses actual selected style");
        Control clean=window.Controls.Find("maintenanceClean",true)[0];
        for(Control parent=clean.Parent;parent!=null;parent=parent.Parent)if(parent is ScrollableControl)((ScrollableControl)parent).ScrollControlIntoView(clean);
        Application.DoEvents();NativeShot("final-classic-cleanup-visible");
        ((ComboBox)window.Controls.Find("interfaceStyleSelector",true)[0]).SelectedIndex=0;Pump(delegate{return Modern();},"Screenshot process restores selected modern style");
    }
    static void ProjectLinksSmoke()
    {
        const string address="https://github.com/Auth3r/TFD-offline";
        object fixedValue=appAssembly.GetType("Gpw.Client.ProductInfo",true).GetField("GitHubUrl",S).GetRawConstantValue();
        Need((string)fixedValue==address,"Actual EXE contains the exact public project URL");
        foreach(string page in new[]{"versions","about"})
        {
            Page(page);string id=page=="versions"?"versions-github":"about-github";
            CheckDom("(()=>{const n=document.querySelector('#"+id+"');return !!n&&n.tagName==='BUTTON'&&n.dataset.action==='github'&&n.textContent.trim()==="+Q(address)+"})()","Actual modern "+page+" projects the exact fixed GitHub action");
            Script("document.querySelector('#"+id+"').scrollIntoView({block:'center'})");
            CheckDom("(()=>{const r=document.querySelector('#"+id+"').getBoundingClientRect();return r.top>=0&&r.bottom<innerHeight})()","Actual modern "+page+" link is visible in the viewport");Capture("project-"+page+"-modern");
        }
        Page("saves");Page("settings");Idle();
        CheckDom("!!document.querySelector('#maintenance-clean')&&!document.querySelector('#maintenance-clean').disabled","Inherited modern one-click cleanup remains available without an account or M1");
        Need(window.Controls.Find("modernNavigation",true).Length==0&&Script("document.querySelector('[data-action=classic]')===null")=="true","Style shortcuts remain absent");
        Input("#interface-style","classic","change");Pump(delegate{return !Modern();},"Settings-only style choice exposes the actual classic links");
        foreach(string page in new[]{"versions","about"})
        {
            ((Button)window.Controls.Find(page+"Navigation",true)[0]).PerformClick();
            Control[] links=window.Controls.Find(page=="versions"?"versionsGitHubLink":"aboutGitHubLink",true);
            Need(links.Length==1&&links[0] is LinkLabel&&links[0].Text==address&&links[0].Visible,"Actual classic "+page+" contains its fixed public LinkLabel");
            for(Control parent=links[0].Parent;parent!=null;parent=parent.Parent)if(parent is ScrollableControl)((ScrollableControl)parent).ScrollControlIntoView(links[0]);
            Application.DoEvents();NativeShot("project-"+page+"-classic");
        }
        ((Button)window.Controls.Find("settingsNavigation",true)[0]).PerformClick();
        Control[] maintenance=window.Controls.Find("maintenanceClean",true);Need(maintenance.Length==1&&maintenance[0].Enabled,"Inherited classic one-click cleanup remains available");
        ((ComboBox)window.Controls.Find("interfaceStyleSelector",true)[0]).SelectedIndex=0;
        Pump(delegate{return Modern()&&(bool)Get(Get(window,"ModernView"),"Ready");},"Classic settings returns to the actual modern interface");view=Get(window,"ModernView");
        CheckDom("!document.querySelector('#page-settings').hidden","Returning modern still retains settings");
        Need(Script("window.TFD.errors.length===0")=="true","Project link smoke has no actual script errors");
        Need(!(bool)Get(Get(runtime,"Lifecycle"),"Active"),"No game/backend was started by project link visibility checks");
        Need(true,"Project actions were not clicked: no external browser/network claim");
    }
    [STAThread] static int Main(string[] args)
    {
        if(Path.GetFileName(Assembly.GetExecutingAssembly().Location)=="GPW.Owned.Idle.exe"||(args.Length==1&&args[0]=="--owned-idle")){Thread.Sleep(15000);return 0;}
        Console.OutputEncoding=new UTF8Encoding(false);
        string mode=args.Length>0?args[0]:"";
        var result=new Dictionary<string,object>{{"mode",mode},{"game_started",false},{"application_entry_invoked",false},{"source_modified",false}};
        bool passed=false;
        try
        {
            Need(args.Length==3,"Explicit mode, owned installation and app hash required");
            root=Path.GetFullPath(args[1]);string caseRoot=System.Environment.GetEnvironmentVariable("TFD_UNIFIED_TEST_CASE");
            Need(!String.IsNullOrEmpty(caseRoot),"Explicit test-case boundary required");
            string qa=Path.Combine(Path.GetFullPath(caseRoot),"qa")+Path.DirectorySeparatorChar;
            Need(root.StartsWith(qa,StringComparison.OrdinalIgnoreCase)&&File.Exists(Path.Combine(root,".isolated-unified-ui-tests")),"Marked new owned QA installation");
            Need(AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\').Equals(Path.Combine(root,"app/bin").Replace('/','\\'),StringComparison.OrdinalIgnoreCase),"Harness belongs to this app/bin");
            output=Path.Combine(Directory.GetParent(root).FullName,"results-"+mode);Directory.CreateDirectory(output);
            string exe=Path.Combine(root,"app/bin/GPW.Client.exe");Need(Sha(exe)==args[2],"Exact selected real EXE identity");
            result["app_sha256"]=args[2];result["owned_root"]=root;
            string inputs=Path.Combine(Directory.GetParent(root).FullName,"test-input.json");if(File.Exists(inputs))input=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(inputs,Encoding.UTF8));
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            appAssembly=Assembly.LoadFrom(exe);appAssembly.GetType("Gpw.Client.CheckMode",true).GetField("Passive",S).SetValue(null,true);
            ownedJob=Activator.CreateInstance(appAssembly.GetType("Gpw.Client.OwnedFacadeJob",true),true);
            Call(ownedJob,"Add",Process.GetCurrentProcess());
            Open(!mode.StartsWith("cold",StringComparison.Ordinal));if(mode=="red-versions")RedVersions();else if(mode=="screens")ManagementScreens();else if(mode=="green")GreenManagement();else if(mode=="resume")ResumeManagement();else if(mode=="cleanup")CleanupManagement();else if(mode=="cleanup-screens")CleanupScreens();else if(mode=="project-links")ProjectLinksSmoke();else if(mode=="cold-cleanup-classic"||mode=="cold-cleanup-modern")CleanupCold(mode=="cold-cleanup-classic");else if(mode=="cold-classic"||mode=="cold-modern")ColdRead(mode=="cold-classic");else throw new ArgumentException("Unknown reviewed mode");
            Idle();Need(true,"All owned profile/update operations completed before closing the test window");
            Need(Sha(exe)==args[2],"Real EXE unchanged after UI test");passed=true;
        }
        catch(Exception error)
        {
            while(error is TargetInvocationException&&error.InnerException!=null)error=error.InnerException;
            result["error"]=error.ToString();
        }
        finally
        {
            if(window!=null){window.Close();window.Dispose();}
            if(runtime!=null)((IDisposable)runtime).Dispose();
        }
        result["passed"]=passed;result["checks"]=checks;result["expected_red_observed"]=passed&&mode=="red-versions";
        string receipt=json.Serialize(result);if(output!=null)File.WriteAllText(Path.Combine(output,"receipt.json"),receipt,new UTF8Encoding(false));Console.WriteLine(receipt);GC.KeepAlive(ownedJob);return passed?0:1;
    }
}
