using System;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

internal static class MemberProbe
{
    [STAThread]
    private static int Main(string[] args)
    {
        if(args.Length!=2)return 2;
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        Assembly assembly=Assembly.LoadFile(Path.GetFullPath(args[0]));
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
                Console.WriteLine("member-window-constructed-hidden; game-disabled; no adapter/game/input");
            }
        } finally { ((IDisposable)runtime).Dispose(); }
        return 0;
    }
}
