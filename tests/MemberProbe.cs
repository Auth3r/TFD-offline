using System;
using System.IO;
using System.Net;
using System.Reflection;
using System.Windows.Forms;

internal static class MemberProbe
{
    private static void RequireFramework(Assembly assembly)
    {
        string target=null;
        foreach(CustomAttributeData attribute in CustomAttributeData.GetCustomAttributes(assembly))
            if(attribute.AttributeType.FullName=="System.Runtime.Versioning.TargetFrameworkAttribute")target=(string)attribute.ConstructorArguments[0].Value;
        if(target!=".NETFramework,Version=v4.8")throw new Exception("Missing actual managed net48 target: "+assembly.GetName().Name);
    }
    [STAThread]
    private static int Main(string[] args)
    {
        if(args.Length!=3)return 2;
        RequireFramework(Assembly.GetExecutingAssembly());
        if(ServicePointManager.SecurityProtocol!=SecurityProtocolType.SystemDefault)throw new Exception("Probe process did not use OS-selected TLS defaults.");
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        Assembly assembly=Assembly.LoadFile(Path.GetFullPath(args[0]));
        RequireFramework(assembly);
        RequireFramework(Assembly.ReflectionOnlyLoadFrom(Path.GetFullPath(args[2])));
        assembly.GetType("Gpw.Client.CheckMode",true).GetField("Passive").SetValue(null,true);
        Type appType=assembly.GetType("Gpw.Client.ClientApplication",true);
        object app=Activator.CreateInstance(appType,new object[]{Path.GetFullPath(args[1])});
        object runtime=appType.GetField("LocalRuntime").GetValue(app);
        try {
            using(Form form=(Form)Activator.CreateInstance(assembly.GetType("Gpw.Client.MainWindow",true),new object[]{app})) {
                string[] names={"homeNavigation","savesNavigation","versionsNavigation","logsNavigation","settingsNavigation","aboutNavigation","legacyConversionNavigation","createTestSave","useTestSave","directoryInput","runtimeLog","echoCompatibility"};
                foreach(string name in names)if(form.Controls.Find(name,true).Length!=1)throw new Exception("Missing UI contract: "+name);
                if(form.Visible||form.Controls.Find("launchGame",true)[0].Enabled)throw new Exception("Unconfigured member must open without enabling a game.");
                if((bool)runtime.GetType().GetProperty("DirectAvailable",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(runtime,null))throw new Exception("Unexpected configured runtime.");
                Console.WriteLine("managed-net48-app-worker; SystemDefault-probe; member-window-hidden; game-disabled; no HTTP/adapter/game/input");
            }
        } finally { ((IDisposable)runtime).Dispose(); }
        return 0;
    }
}
