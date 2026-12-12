using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

namespace Gpw.Client
{
    internal sealed partial class DirectLocalRuntime
    {
        internal string TestProfileDirectory { get { return SafePath.Local(Path.Combine(PythonBackendSettings.DesktopRoot,"data","test-launcher")); } }
        internal bool HasIndependentTestProfile { get { return ValidIndependentTestProfile(); } }
        internal bool IsIndependentTestProfileSelected
        {
            get { return HasIndependentTestProfile && SafePath.Local(SelectedSave).Equals(TestProfileDirectory,StringComparison.OrdinalIgnoreCase); }
        }

        private bool ValidIndependentTestProfile()
        {
            try
            {
                string folder=TestProfileDirectory;
                string markerPath=SafePath.Local(Path.Combine(folder,"independent-test-profile.json"));
                string profilePath=SafePath.Local(Path.Combine(folder,"world-profile-782063.json"));
                if(!File.Exists(markerPath)||!File.Exists(profilePath)||new FileInfo(markerPath).Length>65536||new FileInfo(profilePath).Length>65536)return false;
                byte[] markerRaw=File.ReadAllBytes(markerPath),profileRaw=File.ReadAllBytes(profilePath);
                if(markerRaw.Length>65536||profileRaw.Length>65536)return false;
                var parser=new JavaScriptSerializer();
                var marker=parser.Deserialize<Dictionary<string,object>>(Encoding.UTF8.GetString(markerRaw));
                var profile=parser.Deserialize<Dictionary<string,object>>(Encoding.UTF8.GetString(profileRaw));
                if(marker==null||profile==null)return false;
                string aid=Convert.ToString(profile["account_id"]);
                if(!System.Text.RegularExpressions.Regex.IsMatch(aid,"^[0-9a-f]{32}$"))return false;
                string relative="saves/"+aid+"/characters.sqlite3",sha;
                using(var algorithm=SHA256.Create())sha=BitConverter.ToString(algorithm.ComputeHash(profileRaw)).Replace("-","").ToLowerInvariant();
                return Convert.ToString(marker["schema"])=="tfd.independent-test-profile.v1"
                    && marker["isolated"] is bool && (bool)marker["isolated"]
                    && Convert.ToString(marker["account_id"])==aid
                    && Convert.ToString(marker["store_path"])==relative
                    && Convert.ToString(marker["profile_manifest_sha256"])==sha
                    && Convert.ToString(profile["path_format"])=="relative-to-manifest-parent-v1"
                    && Convert.ToString(profile["data_root"])=="."
                    && Convert.ToString(profile["store_path"])==relative
                    && File.Exists(SafePath.Local(Path.Combine(folder,"launcher-accounts.sqlite3")))
                    && File.Exists(SafePath.Local(Path.Combine(folder,relative.Replace('/',Path.DirectorySeparatorChar))));
            }
            catch(IOException) { return false; }
            catch(UnauthorizedAccessException) { return false; }
            catch(ArgumentException) { return false; }
            catch(InvalidOperationException) { return false; }
            catch(KeyNotFoundException) { return false; }
        }

        internal void CreateTestProfileCopy()
        {
            if(Lifecycle.Active||OfflineExitConfirmationPending)throw new InvalidOperationException("请先结束本局，再创建独立测试档。");
            StartDirectCommand("prepare-test-profile",SelectedSave);
            CompleteProfileCommand(TestProfileDirectory);
            Stage="已切换到独立测试档；日常进度保留";
        }

        internal void UseIndependentTestProfile()
        {
            if(Lifecycle.Active||OfflineExitConfirmationPending)throw new InvalidOperationException("请先结束本局，再切换测试档。");
            if(!HasIndependentTestProfile)throw new InvalidOperationException("没有完整的独立测试档，请先创建；不会借用其他人的存档。");
            StartDirectCommand("use-test-profile",SelectedSave);
            CompleteProfileCommand(TestProfileDirectory);
            Stage="已选择独立测试档";
        }
    }
}
