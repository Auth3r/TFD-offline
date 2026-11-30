using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Xml;

namespace Gpw.Client
{
    internal static class PureOfflineCheckMode
    {
        internal static int Run(string directory)
        {
            string output=SafePath.Data(Path.GetFullPath(directory));Directory.CreateDirectory(output);
            bool passed=false,clicked=false;string error="",run="";DateTime started=DateTime.UtcNow;
            CheckMode.Passive=true;
            try
            {
                ClientApplication app=new ClientApplication(Path.Combine(output,"ui-profile"));
                using(MainWindow window=new MainWindow(app))
                using(Timer timer=new Timer { Interval=100 })
                {
                    window.Shown+=async delegate {
                        CheckMode.KeepBehind(window);
                        try {
                            string game=File.ReadAllText(Path.Combine(output,"game-reference.txt")).Trim();
                            await window.SelectClientForCheck(game);
                            string a=Path.Combine(output,"save-A"),b=Path.Combine(output,"save-B");Directory.CreateDirectory(a);Directory.CreateDirectory(b);
                            await window.SelectOfflineSaveDirectory(a);await window.SelectOfflineSaveDirectory(b);
                            CheckBox echo=(CheckBox)window.Controls.Find("echoCompatibility",true)[0];echo.Checked=true;
                            if(!OfflinePreferences.Load().EchoCompatibility)throw new Exception("Echo on was not persisted");
                            echo.Checked=false;
                            if(OfflinePreferences.Load().EchoCompatibility)throw new Exception("Echo off was not persisted");
                            Button launch=(Button)window.Controls.Find("launchGame",true)[0];
                            if(!launch.Enabled||launch.Text!="启动")throw new Exception("Direct launch unavailable");
                            if(!window.Controls.Find("browseDirectory",true)[0].Enabled)throw new Exception("M1 picker disabled");
                            if(window.Controls.Find("advancedToggle",true)[0].Visible||window.Controls.Find("captureFrames",true)[0].Visible)throw new Exception("Removed settings visible");
                            clicked=true;launch.PerformClick();timer.Start();
                        } catch(Exception failure) { error=failure.ToString();window.Close(); }
                    };
                    timer.Tick+=delegate {
                        if((DateTime.UtcNow-started).TotalSeconds>90){error="Direct offline UI timeout";timer.Stop();window.Close();return;}
                        if(window.RuntimeOperationBusy||app.LocalRuntime.Lifecycle.Active||!app.LocalRuntime.Lifecycle.Record.HasExitCode)return;
                        timer.Stop();run=app.LocalRuntime.CurrentControl;
                        string receipt=Path.Combine(run,"offline-result.xml");
                        if(File.Exists(receipt)){
                            XmlDocument doc=new XmlDocument { XmlResolver=null };doc.Load(receipt);XmlElement root=doc.DocumentElement;
                            passed=clicked&&root.GetAttribute("action")=="launch-plan"&&root.GetAttribute("success")=="true"&&root.GetAttribute("gameStarted")=="false"&&app.LocalRuntime.Lifecycle.Record.ExitCode==0&&!app.LocalRuntime.Lifecycle.Record.HostTerminated;
                        }
                        using(Bitmap shot=new Bitmap(window.Width,window.Height)){window.DrawToBitmap(shot,new Rectangle(0,0,shot.Width,shot.Height));shot.Save(Path.Combine(output,"single-window.png"));}
                        window.Close();
                    };
                    Application.Run(window);
                }
            }
            catch(Exception failure){error=failure.ToString();}
            finally{CheckMode.Passive=false;}
            using(XmlWriter writer=XmlWriter.Create(Path.Combine(output,"pure-offline-check.xml"))){writer.WriteStartElement("pureOfflineCheck");writer.WriteAttributeString("passed",passed?"true":"false");writer.WriteAttributeString("actualLaunchClicked",clicked?"true":"false");writer.WriteAttributeString("gameStarted","false");writer.WriteElementString("run",run);writer.WriteElementString("error",error);writer.WriteEndElement();}
            return passed?0:1;
        }
    }
}
