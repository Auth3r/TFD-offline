using System;
using System.IO;
using System.Xml;
namespace Gpw.Client
{
    internal static class IntegrationCheck
    {
        // Independent GPW harness. Never passes --self-test to the game's executable.
        public static int Run(DirectLocalRuntime runtime, string output)
        {
            int exit = 2;
            using (XmlWriter writer = XmlWriter.Create(output, new XmlWriterSettings { Indent = true }))
            {
                writer.WriteStartElement("integration");
                writer.WriteAttributeString("version", "1");
                writer.WriteAttributeString("gameAttempted", "false");
                writer.WriteAttributeString("gameConnected", "false");
                writer.WriteAttributeString("gameAcceptance", "NOT_EXECUTED");
                writer.WriteElementString("firstMissingComponent", "GameLaunchConnectionAdapter");
                writer.WriteElementString("missingResponsibility", "Consume verified game launch parameters and game service endpoint; observe first required game request. Round4 healthPort is NOT a login port.");
                try
                {
                    runtime.Services.Start(); runtime.Services.Refresh();
                    OwnedServiceRecord r = runtime.Services.Record;
                    writer.WriteStartElement("ownedService");
                    writer.WriteAttributeString("instanceId", r.InstanceId);
                    writer.WriteAttributeString("pid", r.WorkerPid.ToString());
                    writer.WriteAttributeString("healthPort", r.HealthPort.ToString());
                    writer.WriteAttributeString("httpStatus", r.HttpStatus.ToString());
                    writer.WriteAttributeString("ready", r.Ready.ToString());
                    writer.WriteEndElement();
                }
                catch (Exception e) { exit = 1; writer.WriteElementString("ownedServiceError", e.ToString()); }
                finally
                {
                    try { runtime.Services.Stop(); }
                    catch (Exception e) { exit = 1; writer.WriteElementString("ownedServiceStopError", e.ToString()); }
                    writer.WriteElementString("ownedServiceFinalState", runtime.Services.Record.State);
                    writer.WriteElementString("ownedServiceHasExitCode", runtime.Services.Record.HasExitCode.ToString());
                    writer.WriteElementString("ownedServiceExitCode", runtime.Services.Record.ExitCode.ToString());
                }
                writer.WriteElementString("gameProcess", "NOT_EXECUTED");
                writer.WriteElementString("firstGameRequest", "NOT_OBSERVED");
                writer.WriteElementString("sessionAndProfile", "NOT_VERIFIED");
                writer.WriteElementString("sceneMoveActHudExitReentry", "NOT_VERIFIED");
                writer.WriteEndElement();
            }
            return exit;
        }
    }
}
