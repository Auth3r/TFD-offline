using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Gpw.Updates;

namespace Gpw.Publishing
{
    internal static class PublisherFixture
    {
        static string Run, Candidate, Input, Key, GoodOutput;
        static readonly List<object> Results = new List<object>();
        static Dictionary<string, object> Plan;
        static string Hash(string path) { return UpdatePaths.Hash(path); }
        static void Write(string path, object value)
        { Directory.CreateDirectory(Path.GetDirectoryName(path)); File.WriteAllText(path, UpdateTrust.Json.Serialize(value), new UTF8Encoding(false)); }
        static void FileText(string root, string relative, string text)
        { string path=UpdatePaths.Child(root,relative);Directory.CreateDirectory(Path.GetDirectoryName(path));File.WriteAllText(path,text,new UTF8Encoding(false)); }
        static object Row(string root, string relative)
        { string path=UpdatePaths.Child(root,relative);return new { path=relative,size=new FileInfo(path).Length,sha256=Hash(path),previous_sha256=new string[0],allow_missing=true }; }
        static void Check(string name, Action action)
        {
            try { action(); Results.Add(new {name=name,passed=true}); }
            catch(Exception error) { Results.Add(new {name=name,passed=false,error_type=error.GetType().Name,error=error.Message}); throw; }
        }
        static string WriteInput(Dictionary<string,object> plan, string name)
        { string path=Path.Combine(Run,name+".json");Write(path,plan);return path; }
        static Dictionary<string,object> Clone()
        { return UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(UpdateTrust.Json.Serialize(Plan))); }
        static void Reject(string name, Dictionary<string,object> plan, string key=null, string candidate=null)
        {
            string path=WriteInput(plan,name),output=Path.Combine(Run,"reject-"+name);bool rejected=false;
            try { Publisher.Generate(candidate??Candidate,path,key??Key,output); }
            catch(InvalidDataException) { rejected=true; }
            if(!rejected||Directory.Exists(output))throw new Exception("negative input was not rejected before output creation");
        }
        static void RefreshRow(Dictionary<string,object> plan, string name)
        {
            var rows=UpdateTrust.Array(plan,"program_files").Select(UpdateTrust.Object).ToArray();
            var row=rows.Single(x=>(string)x["path"]==name);string path=UpdatePaths.Child(Candidate,name);
            row["sha256"]=Hash(path);row["size"]=new FileInfo(path).Length;plan["program_files"]=rows;
        }
        static void ResealSyntheticCohort(Dictionary<string,object> plan)
        {
            string path=UpdatePaths.Child(Candidate,"backend/source-manifest.json");
            var source=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(path)));
            var roster=UpdateTrust.Array(source,"files").Select(UpdateTrust.Object)
                .Select(x=>new KeyValuePair<string,string>((string)x["relative"],Hash(UpdatePaths.Child(Candidate,"backend/"+(string)x["relative"])))).ToArray();
            if(roster.Length!=301)throw new Exception("causal negative must retain301 rows");
            string identity=Publisher.SourceIdentity(roster);
            source["final_source_identity_sha256"]=identity;
            source["files"]=roster.Select(x=>new {relative=x.Key,sha256=x.Value}).ToArray();Write(path,source);
            FileText(Candidate,"adapter/python_desktop_adapter.py","SOURCE_ID = \""+identity+"\"\n");
            foreach(string relative in new[]{"backend/assets/native-entry-manifest.json","backend/source-manifest.json","adapter/python_desktop_adapter.py"})RefreshRow(plan,relative);
            plan["source_identity_sha256"]=identity;plan["source_manifest_sha256"]=Hash(path);
        }
        static void RejectResealedNative(string name, Action<Dictionary<string,object>> mutate, string expectedReason)
        {
            string nativePath=UpdatePaths.Child(Candidate,"backend/assets/native-entry-manifest.json");
            string sourcePath=UpdatePaths.Child(Candidate,"backend/source-manifest.json"),adapterPath=UpdatePaths.Child(Candidate,"adapter/python_desktop_adapter.py");
            byte[] nativeBefore=File.ReadAllBytes(nativePath),sourceBefore=File.ReadAllBytes(sourcePath),adapterBefore=File.ReadAllBytes(adapterPath);
            try
            {
                var native=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(Encoding.UTF8.GetString(nativeBefore)));
                mutate(native);Write(nativePath,native);var plan=Clone();ResealSyntheticCohort(plan);
                string input=WriteInput(plan,name),output=Path.Combine(Run,"reject-"+name);bool rejected=false;
                try{Publisher.Generate(Candidate,input,Key,output);}
                catch(InvalidDataException error)
                {
                    if(error.Message!=expectedReason)throw new Exception("negative stopped outside its intended native-profile gate",error);
                    rejected=true;
                }
                if(!rejected||Directory.Exists(output))throw new Exception("self-consistent wrong native profile was signed or created output");
            }
            finally{File.WriteAllBytes(nativePath,nativeBefore);File.WriteAllBytes(sourcePath,sourceBefore);File.WriteAllBytes(adapterPath,adapterBefore);}
        }
        static Dictionary<string,object> StreamPlan(out string metadata, bool privateEntry=false)
        {
            string suffix=privateEntry?"private":"clean",basePath=Path.Combine(Run,"synthetic-base-"+suffix+".zip"),root="issued-clean/";
            metadata=Path.Combine(Run,"metadata-"+suffix);Directory.CreateDirectory(metadata);
            string[] physical={"app/bin/GPW.Client.exe","app/bin/GPW.Client.exe.config","updater/TFD.Updater.exe","offline_entry.py","legacy_import.py","client_state.py","test_profile_copy.py","adapter/python_desktop_adapter.py","backend/source-manifest.json","backend/assets/native-entry-manifest.json","backend/tools/launcher_bridge.js"};
            foreach(string relative in physical){string to=UpdatePaths.Child(metadata,relative);Directory.CreateDirectory(Path.GetDirectoryName(to));File.Copy(UpdatePaths.Child(Candidate,relative),to);}
            var members=new List<object>();byte[] manifest;
            using(var zip=ZipFile.Open(basePath,ZipArchiveMode.Create))
            {
                foreach(var row in UpdateTrust.Array(Clone(),"program_files").Select(UpdateTrust.Object))
                {
                    string relative=(string)row["path"],path=UpdatePaths.Child(Candidate,relative);
                    using(var stream=zip.CreateEntry(root+relative).Open())using(var input=File.OpenRead(path))input.CopyTo(stream);
                    members.Add(new {path=relative,bytes=new FileInfo(path).Length,sha256=Hash(path)});
                }
                if(privateEntry)
                {
                    byte[] bytes=Encoding.UTF8.GetBytes("synthetic-private-not-db");using(var stream=zip.CreateEntry(root+"data/launcher/characters.sqlite3").Open())stream.Write(bytes,0,bytes.Length);
                    using(var sha=SHA256.Create())members.Add(new {path="data/launcher/characters.sqlite3",bytes=bytes.Length,sha256=UpdatePaths.Hex(sha.ComputeHash(bytes))});
                }
                manifest=Encoding.UTF8.GetBytes(UpdateTrust.Json.Serialize(new {files=members}));
                using(var stream=zip.CreateEntry(root+"发行清单.json").Open())stream.Write(manifest,0,manifest.Length);
            }
            var plan=Clone();plan["candidate_root"]=metadata;
            using(var sha=SHA256.Create())plan["base_archive"]=new Dictionary<string,object>{{"path",basePath},{"sha256",Hash(basePath)},{"size",new FileInfo(basePath).Length},{"root",root},{"manifest_sha256",UpdatePaths.Hex(sha.ComputeHash(manifest))}};
            return plan;
        }
        static void Setup(string work)
        {
            Run=UpdatePaths.Root(Path.Combine(work,"evidence","publisher-"+DateTime.UtcNow.ToString("yyyyMMddTHHmmss")+"-"+Guid.NewGuid().ToString("N").Substring(0,6)));
            Directory.CreateDirectory(Run);Candidate=Path.Combine(Run,"clean-candidate");Directory.CreateDirectory(Candidate);
            Key=Path.Combine(Run,"external-signing-private.xml");GoodOutput=Path.Combine(Run,"synthetic-release");
            using(var rsa=new RSACryptoServiceProvider(2048)){rsa.PersistKeyInCsp=false;File.WriteAllText(Key,rsa.ToXmlString(true),new UTF8Encoding(false));}
            var roster=new List<KeyValuePair<string,string>>();var nativeRows=new List<object>();
            for(int i=0;i<Publisher.ReviewedNativeModules.Length;i++)
            {
                string relative=Publisher.ReviewedNativeModules[i];FileText(Candidate,"backend/"+relative,"// synthetic bytes, never native execution\n"+i);
                if(relative=="tools/launcher_bridge.js")File.Copy(UpdatePaths.Child(work,"backend/"+relative),UpdatePaths.Child(Candidate,"backend/"+relative),true);
                string sha=Hash(UpdatePaths.Child(Candidate,"backend/"+relative));roster.Add(new KeyValuePair<string,string>(relative,sha));nativeRows.Add(new {relative=relative,sha256=sha});
            }
            foreach(string relative in new[]{"assets/gm-images.zip","assets/launcher-poster.jpg","assets/logo_v2.png"})
            { FileText(Candidate,"backend/"+relative,"synthetic-public-asset");roster.Add(new KeyValuePair<string,string>(relative,Hash(UpdatePaths.Child(Candidate,"backend/"+relative)))); }
            string nativePath=UpdatePaths.Child(Candidate,"backend/assets/native-entry-manifest.json");
            Write(nativePath,new {target_client_sha256=ReleaseIdentity.ClientSha256,scope=Publisher.NativeScope,enabled_modules=nativeRows,
                cosmetic_shop_candidate=new {gate="cosmeticShopLookupVerified"},
                signature_contract=new {required_code_entries=Publisher.RequiredCodeEntries,
                    required_paint_preview_lookup_code_entries=Publisher.PaintPreviewLookupSignatures.Length,
                    paint_preview_lookup_entry_signatures=Publisher.PaintPreviewLookupSignatures.Select(x=>new {rva=x.Item1,prefix16=x.Item2}).ToArray(),
                    required_cosmetic_shop_code_entries=Publisher.CosmeticShopSignatures.Length,
                    cosmetic_shop_entry_signatures=Publisher.CosmeticShopSignatures.Select(x=>new {rva=x.Item1,prefix16=x.Item2}).ToArray(),
                    required_remaining_offline_code_entries=Publisher.RemainingOfflineSignatures.Length,
                    remaining_offline_entry_signatures=Publisher.RemainingOfflineSignatures.Select(x=>new {rva=x.Item1,prefix16=x.Item2}).ToArray(),
                    required_remaining_offline_vtable_slots=Publisher.RemainingOfflineSlots.Length,
                    remaining_offline_vtable_slots=Publisher.RemainingOfflineSlots.Select(x=>new {vtable_rva=x.Item1,offset=x.Item2,target_rva=x.Item3}).ToArray(),
                    required_shop_slot_code_entries=Publisher.ShopSlotSignatures.Length,
                    shop_slot_entry_signatures=Publisher.ShopSlotSignatures.Select(x=>new {rva=x.Item1,prefix16=x.Item2}).ToArray(),
                    required_three_chain_code_entries=Publisher.ThreeChainSignatures.Length,
                    three_chain_entry_signatures=Publisher.ThreeChainSignatures.Select(x=>new {rva=x.Item1,prefix16=x.Item2}).ToArray(),
                    required_three_chain_vtable_slots=Publisher.ThreeChainSlots.Length,
                    three_chain_vtable_slots=Publisher.ThreeChainSlots.Select(x=>new {vtable_rva=x.Item1,offset=x.Item2,target_rva=x.Item3}).ToArray(),required_field_boss_scheduler_vtable_slots=4,required_shop_caller_entries=3,required_shop_predicates=2,
                    required_activity_query_code_entries=10,
                    activity_query_entry_signatures=Publisher.ActivityQuerySignatures.Select(x=>new {rva=x.Key,prefix16=x.Value}).ToArray(),
                    required_activity_service_vtable_slots=16,
                    activity_service_vtable_slots=Publisher.ActivityServiceSlots.Select(x=>new {vtable_rva=x.Item1,offset=x.Item2,target_rva=x.Item3}).ToArray(),
                    required_erosion_relogin_code_entries=12,
                    erosion_relogin_entry_signatures=Publisher.ErosionReloginSignatures.Select(x=>new {rva=x.Key,prefix16=x.Value}).ToArray(),
                    required_erosion_relogin_vtable_slots=2,
                    erosion_relogin_vtable_slots=Publisher.ErosionReloginSlots.Select(x=>new {vtable_rva=x.Item1,offset=x.Item2,target_rva=x.Item3}).ToArray(),
                    required_endgame_code_entries=20,
                    endgame_entry_signatures=Publisher.EndgameSignatures.Select(x=>new {rva=x.Key,prefix16=x.Value}).ToArray(),
                    required_endgame_vtable_slots=20,
                    endgame_vtable_slots=Publisher.EndgameSlots.Select(x=>new {vtable_rva=x.Item1,offset=x.Item2,target_rva=x.Item3}).ToArray(),
                    required_wallcrasher_mode_code_entries=2,wallcrasher_mode_entry_signatures=new[]{
                        new{rva="0x44fc046",prefix16="488d55c0488bcee87edaffff41c68588"},
                        new{rva="0x79b9680",prefix16="48894c24085355565741574883ec3048"}}}});
            var fourUiNative=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(nativePath)));
            var fourUiContract=UpdateTrust.Object(fourUiNative["signature_contract"]);
            foreach(var profile in Publisher.FourUiProfiles)
            {
                fourUiContract["required_"+profile.Name+"_code_entries"]=profile.Codes.Length;
                fourUiContract[profile.Name+"_entry_signatures"]=profile.Codes.Select(x=>new {rva=x.Item1,prefix16=x.Item2}).ToArray();
                if(profile.Slots!=null)
                {
                    fourUiContract["required_"+profile.Name+"_vtable_slots"]=profile.Slots.Length;
                    fourUiContract[profile.Name+"_vtable_slots"]=profile.Slots.Select(x=>new object[]{x.Item1,x.Item2,x.Item3}).ToArray();
                }
            }
            Write(nativePath,fourUiNative);
            roster.Add(new KeyValuePair<string,string>("assets/native-entry-manifest.json",Hash(nativePath)));
            for(int i=0;i<267;i++)
            { string relative=i==266?"tools/synthetic_spare_disabled_mode.js":"synthetic_"+i.ToString("D3")+".py";FileText(Candidate,"backend/"+relative,"# synthetic program bytes\n"+i);roster.Add(new KeyValuePair<string,string>(relative,Hash(UpdatePaths.Child(Candidate,"backend/"+relative)))); }
            if(roster.Count!=301)throw new Exception("fixture roster count");
            string identity=Publisher.SourceIdentity(roster),sourceManifest=UpdatePaths.Child(Candidate,"backend/source-manifest.json");
            Write(sourceManifest,new {final_source_identity_sha256=identity,target_client_sha256=ReleaseIdentity.ClientSha256,files=roster.Select(x=>new {relative=x.Key,sha256=x.Value}).ToArray()});
            var controls=new[]{"app/bin/GPW.Client.exe","app/bin/GPW.Client.exe.config","updater/TFD.Updater.exe","offline_entry.py","client_state.py","test_profile_copy.py"};
            foreach(string relative in controls)FileText(Candidate,relative,"synthetic-control-"+relative);
            // Borrow only the two already-built small candidate binaries to
            // verify actual PE/CLR version metadata. Neither is executed here.
            File.Copy(Path.Combine(work,"app/bin/GPW.Client.exe"),UpdatePaths.Child(Candidate,"app/bin/GPW.Client.exe"),true);
            string worker=Path.Combine(work,"updater/bin/TFD.Updater.exe");if(!File.Exists(worker))worker=Path.Combine(work,"updater/TFD.Updater.exe");
            File.Copy(worker,UpdatePaths.Child(Candidate,"updater/TFD.Updater.exe"),true);
            FileText(Candidate,"adapter/python_desktop_adapter.py","SOURCE_ID = \""+identity+"\"\n");
            string legacy=Path.Combine(work,"program-source","legacy_import.py");if(!File.Exists(legacy))legacy=Path.Combine(work,"legacy_import.py");
            if(Hash(legacy)!=Publisher.LegacyImportSha)throw new Exception("Selected-import fixture source unavailable");
            File.Copy(legacy,UpdatePaths.Child(Candidate,"legacy_import.py"));
            // The original public template is not a personal credential, and is
            // intentionally outside the signed payload.
            FileText(Candidate,"config/python-backend.local.xml","<PublicTemplate />");
            var names=controls.Concat(new[]{"adapter/python_desktop_adapter.py","legacy_import.py","backend/source-manifest.json"}).Concat(roster.Select(x=>"backend/"+x.Key)).ToArray();
            Plan=new Dictionary<string,object>{{"schema","tfd.publish-input.v1"},{"candidate_kind","reviewed-independent-program-cohort"},{"candidate_root",Candidate},
                {"source_identity_sha256",identity},{"source_manifest_sha256",Hash(sourceManifest)},{"source_roster_count",301},
                {"key_id","synthetic-publisher-key"},{"channel",ReleaseIdentity.Channel},{"package_url","https://updates.invalid/fixture-program.zip"},
                {"notes","Synthetic release only"},{"test_focus","Shared verifier and cohort consistency"},{"known_issues","No actual client or real release generated"},
                {"program_files",names.Select(x=>Row(Candidate,x)).ToArray()}};
            Input=WriteInput(Plan,"release-input");
        }
        static void ShopSlotChecks(bool generate)
        {
            if(generate)Check("shop_slot_complete_profile_generates_and_reads_back_complete_signed_synthetic_cohort",()=>{
                Publisher.Generate(Candidate,Input,Key,GoodOutput);
                var report=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(Path.Combine(GoodOutput,"publish-report.json"))));
                if(Convert.ToInt32(report["source_members"])!=301 || Convert.ToInt32(report["program_members"])!=310 || !(bool)report["zip_readback"])
                    throw new Exception("incremental positive report mismatch");
            });
            Check("all_nine_shop_slot_function_and_caller_entries_reject_missing_changed_prefix_and_rva_after_consistent301_reseal",()=>{
                for(int index=0;index<Publisher.ShopSlotSignatures.Length;index++)
                {
                    int selected=index;
                    RejectResealedNative("shop-slot-missing-"+index,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["shop_slot_entry_signatures"]=UpdateTrust.Array(contract,"shop_slot_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                    },Publisher.ShopSlotProfileError);
                    foreach(string field in new[]{"rva","prefix16"})
                    {
                        string selectedField=field;
                        RejectResealedNative("shop-slot-changed-"+index+"-"+field,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            var row=UpdateTrust.Object(UpdateTrust.Array(contract,"shop_slot_entry_signatures")[selected]);
                            if(selectedField=="rva")row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            else row[selectedField]=new string('0',32);
                        },Publisher.ShopSlotProfileError);
                    }
                }
            });
            Check("shop_slot_profile_rejects_absent_count_duplicate_order_legacy_total_and_unreviewed_slots",()=>{
                foreach(string field in new[]{"required_shop_slot_code_entries","shop_slot_entry_signatures"})
                    RejectResealedNative("shop-slot-absent-"+field,native=>UpdateTrust.Object(native["signature_contract"]).Remove(field),Publisher.ShopSlotProfileError);
                RejectResealedNative("shop-slot-count",native=>UpdateTrust.Object(native["signature_contract"])["required_shop_slot_code_entries"]=8,Publisher.ShopSlotProfileError);
                foreach(bool duplicate in new[]{true,false})
                    RejectResealedNative("shop-slot-"+(duplicate?"duplicate":"order"),native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"shop_slot_entry_signatures");
                        object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["shop_slot_entry_signatures"]=rows;
                    },Publisher.ShopSlotProfileError);
                foreach(int oldTotal in new[]{197,203})
                {
                    int selected=oldTotal;
                    RejectResealedNative("shop-slot-legacy-total-"+oldTotal,native=>UpdateTrust.Object(native["signature_contract"])["required_code_entries"]=selected,Publisher.NativeScopeError);
                }
                foreach(string field in new[]{"required_shop_slot_vtable_slots","shop_slot_vtable_slots"})
                    RejectResealedNative("shop-slot-unreviewed-"+field,native=>UpdateTrust.Object(native["signature_contract"])[field]=field=="shop_slot_vtable_slots"?(object)new object[0]:0,Publisher.ShopSlotProfileError);
            });
        }
        static void RemainingOfflineChecks()
        {
            Check("remaining_offline_prefix_representatives_missing_changed_after_consistent301_reseal",()=>{
                foreach(int index in new[]{0,18,19,42,43,70})
                {
                    int selected=index;
                    RejectResealedNative("remaining-prefix-missing-"+index,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["remaining_offline_entry_signatures"]=UpdateTrust.Array(contract,"remaining_offline_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                    },Publisher.RemainingOfflineProfileError);
                    foreach(string field in new[]{"rva","prefix16"})
                    {
                        string selectedField=field;
                        RejectResealedNative("remaining-prefix-changed-"+index+"-"+field,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            var row=UpdateTrust.Object(UpdateTrust.Array(contract,"remaining_offline_entry_signatures")[selected]);
                            if(selectedField=="rva")row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            else row[selectedField]=new string('0',32);
                        },Publisher.RemainingOfflineProfileError);
                    }
                }
            });
            Check("remaining_offline_prefix_absent_count_duplicate_order_and_forged_count_rejected",()=>{
                foreach(string field in new[]{"required_remaining_offline_code_entries","remaining_offline_entry_signatures"})
                    RejectResealedNative("remaining-prefix-absent-"+field,native=>UpdateTrust.Object(native["signature_contract"]).Remove(field),Publisher.RemainingOfflineProfileError);
                RejectResealedNative("remaining-prefix-count",native=>UpdateTrust.Object(native["signature_contract"])["required_remaining_offline_code_entries"]=70,Publisher.RemainingOfflineProfileError);
                foreach(bool duplicate in new[]{true,false})
                    RejectResealedNative("remaining-prefix-"+(duplicate?"duplicate":"order"),native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"remaining_offline_entry_signatures");
                        object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["remaining_offline_entry_signatures"]=rows;
                    },Publisher.RemainingOfflineProfileError);
                RejectResealedNative("remaining-prefix-forged-count",native=>{
                    var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"remaining_offline_entry_signatures").Skip(1).ToArray();
                    contract["remaining_offline_entry_signatures"]=rows;contract["required_remaining_offline_code_entries"]=rows.Length;
                },Publisher.RemainingOfflineProfileError);
            });
            Check("remaining_offline_slot_representatives_missing_changed_after_consistent301_reseal",()=>{
                foreach(int index in new[]{0,5,6,20,21,37})
                {
                    int selected=index;
                    RejectResealedNative("remaining-slot-missing-"+index,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["remaining_offline_vtable_slots"]=UpdateTrust.Array(contract,"remaining_offline_vtable_slots").Where((x,i)=>i!=selected).ToArray();
                    },Publisher.RemainingOfflineSlotError);
                    foreach(string field in new[]{"vtable_rva","offset","target_rva"})
                    {
                        string selectedField=field;
                        RejectResealedNative("remaining-slot-changed-"+index+"-"+field,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            var row=UpdateTrust.Object(UpdateTrust.Array(contract,"remaining_offline_vtable_slots")[selected]);
                            row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                        },Publisher.RemainingOfflineSlotError);
                    }
                }
            });
            Check("remaining_offline_slot_absent_count_duplicate_order_and_forged_count_rejected",()=>{
                foreach(string field in new[]{"required_remaining_offline_vtable_slots","remaining_offline_vtable_slots"})
                    RejectResealedNative("remaining-slot-absent-"+field,native=>UpdateTrust.Object(native["signature_contract"]).Remove(field),Publisher.RemainingOfflineSlotError);
                RejectResealedNative("remaining-slot-count",native=>UpdateTrust.Object(native["signature_contract"])["required_remaining_offline_vtable_slots"]=37,Publisher.RemainingOfflineSlotError);
                foreach(bool duplicate in new[]{true,false})
                    RejectResealedNative("remaining-slot-"+(duplicate?"duplicate":"order"),native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"remaining_offline_vtable_slots");
                        object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["remaining_offline_vtable_slots"]=rows;
                    },Publisher.RemainingOfflineSlotError);
                RejectResealedNative("remaining-slot-forged-count",native=>{
                    var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"remaining_offline_vtable_slots").Skip(1).ToArray();
                    contract["remaining_offline_vtable_slots"]=rows;contract["required_remaining_offline_vtable_slots"]=rows.Length;
                },Publisher.RemainingOfflineSlotError);
            });
            Check("each_of_nine_added_modules_disabled_rejected_after_consistent301_reseal",()=>{
                foreach(string relative in Publisher.RemainingOfflineModules)
                    RejectResealedNative("remaining-module-disabled-"+Path.GetFileName(relative),native=>{
                        native["enabled_modules"]=UpdateTrust.Array(native,"enabled_modules").Where(x=>UpdateTrust.Text(UpdateTrust.Object(x),"relative")!=relative).ToArray();
                    },Publisher.NativeScopeError);
            });
            Check("remaining_offline_old_scope_or_206_total_rejected_after_consistent301_reseal",()=>{
                RejectResealedNative("remaining-old-scope",native=>native["scope"]=Publisher.NativeScope.Substring(0,Publisher.NativeScope.Length-"-offline-extras".Length),Publisher.NativeScopeError);
                RejectResealedNative("remaining-old-206-total",native=>UpdateTrust.Object(native["signature_contract"])["required_code_entries"]=206,Publisher.NativeScopeError);
            });
        }
        static void CosmeticShopChecks()
        {
            Check("all_eight_cosmetic_shop_entries_reject_missing_changed_rva_or_prefix_after_consistent301_reseal",()=>{
                for(int index=0;index<Publisher.CosmeticShopSignatures.Length;index++)
                {
                    int selected=index;
                    RejectResealedNative("cosmetic-shop-missing-"+index,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["cosmetic_shop_entry_signatures"]=UpdateTrust.Array(contract,"cosmetic_shop_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                    },Publisher.CosmeticShopProfileError);
                    foreach(string field in new[]{"rva","prefix16"})
                    {
                        string selectedField=field;
                        RejectResealedNative("cosmetic-shop-changed-"+index+"-"+field,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            var row=UpdateTrust.Object(UpdateTrust.Array(contract,"cosmetic_shop_entry_signatures")[selected]);
                            if(selectedField=="rva")row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            else row[selectedField]=new string('0',32);
                        },Publisher.CosmeticShopProfileError);
                    }
                }
            });
            Check("cosmetic_shop_profile_rejects_absent_fields_wrong_counts_and_self_reported_short_list",()=>{
                foreach(string field in new[]{"required_cosmetic_shop_code_entries","cosmetic_shop_entry_signatures"})
                    RejectResealedNative("cosmetic-shop-absent-"+field,native=>UpdateTrust.Object(native["signature_contract"]).Remove(field),Publisher.CosmeticShopProfileError);
                foreach(int count in new[]{0,7,9,277,285})
                {
                    int selected=count;
                    RejectResealedNative("cosmetic-shop-count-"+count,native=>UpdateTrust.Object(native["signature_contract"])["required_cosmetic_shop_code_entries"]=selected,Publisher.CosmeticShopProfileError);
                }
                RejectResealedNative("cosmetic-shop-self-reported-short-list",native=>{
                    var contract=UpdateTrust.Object(native["signature_contract"]);
                    contract["cosmetic_shop_entry_signatures"]=UpdateTrust.Array(contract,"cosmetic_shop_entry_signatures").Skip(1).ToArray();
                    contract["required_cosmetic_shop_code_entries"]=7;
                },Publisher.CosmeticShopProfileError);
                RejectResealedNative("cosmetic-shop-old277-total",native=>UpdateTrust.Object(native["signature_contract"])["required_code_entries"]=277,Publisher.NativeScopeError);
            });
            Check("cosmetic_shop_profile_rejects_duplicate_order_and_extra_entry_even_with_adjusted_count",()=>{
                foreach(bool duplicate in new[]{true,false})
                    RejectResealedNative("cosmetic-shop-"+(duplicate?"duplicate":"order"),native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"cosmetic_shop_entry_signatures");
                        object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["cosmetic_shop_entry_signatures"]=rows;
                    },Publisher.CosmeticShopProfileError);
                foreach(bool adjusted in new[]{false,true})
                    RejectResealedNative("cosmetic-shop-extra-"+adjusted,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"cosmetic_shop_entry_signatures");
                        contract["cosmetic_shop_entry_signatures"]=rows.Concat(new[]{rows[0]}).ToArray();
                        if(adjusted)contract["required_cosmetic_shop_code_entries"]=9;
                    },Publisher.CosmeticShopProfileError);
                foreach(string field in new[]{"required_cosmetic_shop_vtable_slots","cosmetic_shop_vtable_slots"})
                    RejectResealedNative("cosmetic-shop-unreviewed-"+field,native=>UpdateTrust.Object(native["signature_contract"])[field]=field=="cosmetic_shop_vtable_slots"?(object)new object[0]:0,Publisher.CosmeticShopProfileError);
            });
            Check("cosmetic_shop_profile_requires_exact_reviewed_gate",()=>{
                RejectResealedNative("cosmetic-shop-candidate-absent",native=>native.Remove("cosmetic_shop_candidate"),Publisher.CosmeticShopProfileError);
                RejectResealedNative("cosmetic-shop-gate-absent",native=>UpdateTrust.Object(native["cosmetic_shop_candidate"]).Remove("gate"),Publisher.CosmeticShopProfileError);
                RejectResealedNative("cosmetic-shop-gate-wrong",native=>UpdateTrust.Object(native["cosmetic_shop_candidate"])["gate"]="shopVisibilityVerified",Publisher.CosmeticShopProfileError);
            });
        }
        static void RejectResealedBridge(string name,Func<string,string> mutate)
        {
            string[] names={"backend/tools/launcher_bridge.js","backend/assets/native-entry-manifest.json","backend/source-manifest.json","adapter/python_desktop_adapter.py"};
            var old=names.Select(x=>File.ReadAllBytes(UpdatePaths.Child(Candidate,x))).ToArray();
            try
            {
                string text=Encoding.UTF8.GetString(old[0]),changed=mutate(text);
                if(text==changed)throw new Exception("central-gate negative did not change bytes");
                FileText(Candidate,names[0],changed);
                var native=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(Encoding.UTF8.GetString(old[1])));
                foreach(var row in UpdateTrust.Array(native,"enabled_modules").Select(UpdateTrust.Object))
                    if((string)row["relative"]=="tools/launcher_bridge.js")row["sha256"]=Hash(UpdatePaths.Child(Candidate,names[0]));
                Write(UpdatePaths.Child(Candidate,names[1]),native);var plan=Clone();RefreshRow(plan,names[0]);ResealSyntheticCohort(plan);
                string input=WriteInput(plan,name),output=Path.Combine(Run,"reject-"+name);bool rejected=false;
                try{Publisher.Generate(Candidate,input,Key,output);}
                catch(InvalidDataException error){if(error.Message!=Publisher.FourUiGateError)throw new Exception("central gate bypass stopped at a different gate",error);rejected=true;}
                if(!rejected||Directory.Exists(output))throw new Exception("resealed wrong central gate was signed or created output");
            }
            finally{for(int i=0;i<names.Length;i++)File.WriteAllBytes(UpdatePaths.Child(Candidate,names[i]),old[i]);}
        }
        static void FourUiChecks()
        {
            Check("four_ui_each_code_and_profile_defect_rejected_after_coherent_reseal",()=>{
                foreach(var profile in Publisher.FourUiProfiles)
                {
                    string name=profile.Name;
                    for(int index=0;index<profile.Codes.Length;index++)
                    {
                        int selected=index;
                        RejectResealedNative("four-ui-missing-code-"+name+"-"+index,native=>{
                            var c=UpdateTrust.Object(native["signature_contract"]);c[name+"_entry_signatures"]=UpdateTrust.Array(c,name+"_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.FourUiProfileError);
                    }
                    foreach(string defect in new[]{"missing count","wrong count","boolean count","missing group","changed rva","changed bytes","duplicate","reordered","adjusted short list"})
                    {
                        if(profile.Codes.Length<2&&(defect=="duplicate"||defect=="reordered"))continue;
                        string selected=defect;
                        RejectResealedNative("four-ui-code-"+name+"-"+defect.Replace(' ','-'),native=>{
                            var c=UpdateTrust.Object(native["signature_contract"]);var rows=UpdateTrust.Array(c,name+"_entry_signatures");
                            if(selected=="missing count")c.Remove("required_"+name+"_code_entries");
                            else if(selected=="wrong count")c["required_"+name+"_code_entries"]=999;
                            else if(selected=="boolean count")c["required_"+name+"_code_entries"]=true;
                            else if(selected=="missing group")c.Remove(name+"_entry_signatures");
                            else if(selected=="changed rva")UpdateTrust.Object(rows[0])["rva"]=profile.Codes[0].Item1+1;
                            else if(selected=="changed bytes")UpdateTrust.Object(rows[0])["prefix16"]=new string('0',32);
                            else if(selected=="duplicate")rows[rows.Length-1]=rows[0];
                            else if(selected=="reordered")c[name+"_entry_signatures"]=rows.Reverse().ToArray();
                            else{c[name+"_entry_signatures"]=rows.Skip(1).ToArray();c["required_"+name+"_code_entries"]=rows.Length-1;}
                        },Publisher.FourUiProfileError);
                    }
                }
            });
            Check("four_ui_each_slot_and_profile_defect_rejected_after_coherent_reseal",()=>{
                foreach(var profile in Publisher.FourUiProfiles)
                {
                    string name=profile.Name;
                    if(profile.Slots==null)
                    {
                        RejectResealedNative("four-ui-unreviewed-slots-"+name,native=>UpdateTrust.Object(native["signature_contract"])[name+"_vtable_slots"]=new object[0],Publisher.FourUiProfileError);continue;
                    }
                    foreach(string defect in new[]{"missing group","missing count","missing slot","changed target","duplicate","reordered","fake count","boolean count","bad row","adjusted short list"})
                    {
                        string selected=defect;
                        RejectResealedNative("four-ui-slots-"+name+"-"+defect.Replace(' ','-'),native=>{
                            var c=UpdateTrust.Object(native["signature_contract"]);var rows=UpdateTrust.Array(c,name+"_vtable_slots");
                            if(selected=="missing group")c.Remove(name+"_vtable_slots");
                            else if(selected=="missing count")c.Remove("required_"+name+"_vtable_slots");
                            else if(selected=="missing slot")c[name+"_vtable_slots"]=rows.Skip(1).ToArray();
                            else if(selected=="changed target")((object[])rows[0])[2]=profile.Slots[0].Item3+1;
                            else if(selected=="duplicate")c[name+"_vtable_slots"]=rows.Concat(new[]{rows[0]}).ToArray();
                            else if(selected=="reordered"){if(rows.Length>1)c[name+"_vtable_slots"]=rows.Reverse().ToArray();else ((object[])rows[0])[1]=profile.Slots[0].Item2+8;}
                            else if(selected=="fake count")c["required_"+name+"_vtable_slots"]=999;
                            else if(selected=="boolean count")c["required_"+name+"_vtable_slots"]=true;
                            else if(selected=="bad row")rows[0]=new Dictionary<string,object>();
                            else{c[name+"_vtable_slots"]=rows.Skip(1).ToArray();c["required_"+name+"_vtable_slots"]=rows.Length-1;}
                        },Publisher.FourUiProfileError);
                    }
                }
            });
            Check("four_ui_old287_and_resealed_central_bypass_rejected",()=>{
                foreach(int oldTotal in new[]{287,301,313,318,329,330,335})
                { int selected=oldTotal;RejectResealedNative("four-ui-old-total-"+oldTotal,native=>UpdateTrust.Object(native["signature_contract"])["required_code_entries"]=selected,Publisher.NativeScopeError); }
                RejectResealedBridge("four-ui-conditional-check",text=>text.Replace("if(actual!==expected)throw Error(","if(false)throw Error("));
                RejectResealedBridge("four-ui-missing-flag",text=>text.Replace("weaponExperienceVerified:true,",""));
                RejectResealedBridge("outpost-explosion-missing-flag",text=>text.Replace("outpostExplosionMarkerVerified:true,",""));
                RejectResealedBridge("outpost-cached-marker-missing-flag",text=>text.Replace("outpostCachedMarkerVerified:true,",""));
                RejectResealedBridge("outpost-cached-marker-conditional-check",text=>text.Replace(" check([[78812256,\"4885d20f846f03000048895c24185648\"],[60217152,\"4c8bdc4883ec78488b0582ac36084885\"],[57192864,\"4c8bdc4883ec78488b0562d463084885\"],[63311424,\"40534883ec20e8b50aceff488bd84883\"],[83358272,\"4c8bdc498953104d8943184d894b2053\"],[81278640,\"48895c240848896c2410488974241857\"]]);"," if(false) check([[78812256,\"4885d20f846f03000048895c24185648\"],[60217152,\"4c8bdc4883ec78488b0582ac36084885\"],[57192864,\"4c8bdc4883ec78488b0562d463084885\"],[63311424,\"40534883ec20e8b50aceff488bd84883\"],[83358272,\"4c8bdc498953104d8943184d894b2053\"],[81278640,\"48895c240848896c2410488974241857\"]]);"));
                RejectResealedBridge("vault-initial-result-missing-flag",text=>text.Replace("vaultInitialResultVerified:true,",""));
                RejectResealedBridge("vault-initial-result-conditional-check",text=>text.Replace(" check([[57652832,\"4c8bdc534883ec4033c049896b084989\"],[72244352,\"44884c2420448844241848894c240855\"],[76763008,\"4c8944241848894c2408535556574154\"],[76765648,\"4885c90f841503000048895424105641\"],[67167200,\"48895c24084889742410574883ec2048\"]]);"," if(false) check([[57652832,\"4c8bdc534883ec4033c049896b084989\"],[72244352,\"44884c2420448844241848894c240855\"],[76763008,\"4c8944241848894c2408535556574154\"],[76765648,\"4885c90f841503000048895424105641\"],[67167200,\"48895c24084889742410574883ec2048\"]]);"));
                RejectResealedBridge("eta-schedule-bootstrap-missing-flag",text=>text.Replace("etaScheduleBootstrapVerified:true,",""));
                RejectResealedBridge("eta-schedule-bootstrap-conditional-check",text=>text.Replace(" check([[73618992,\"40534883ec60488b05ebd202074833c4\"]]);"," if(false) check([[73618992,\"40534883ec60488b05ebd202074833c4\"]]);"));
                RejectResealedBridge("four-ui-missing-slot-loop",text=>text.Replace("for(const [table,offset,target] of dailyChallengeVtableSlots)","if(false)for(const [table,offset,target] of dailyChallengeVtableSlots)"));
            });
        }
        static void PaintPreviewLookupChecks()
        {
            Check("both_paint_preview_entries_reject_missing_changed_rva_or_prefix_after_consistent301_reseal",()=>{
                for(int index=0;index<Publisher.PaintPreviewLookupSignatures.Length;index++)
                {
                    int selected=index;
                    RejectResealedNative("paint-preview-missing-"+index,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["paint_preview_lookup_entry_signatures"]=UpdateTrust.Array(contract,"paint_preview_lookup_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                    },Publisher.PaintPreviewLookupProfileError);
                    foreach(string field in new[]{"rva","prefix16"})
                    {
                        string selectedField=field;
                        RejectResealedNative("paint-preview-changed-"+index+"-"+field,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            var row=UpdateTrust.Object(UpdateTrust.Array(contract,"paint_preview_lookup_entry_signatures")[selected]);
                            if(selectedField=="rva")row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            else row[selectedField]=new string('0',32);
                        },Publisher.PaintPreviewLookupProfileError);
                    }
                }
            });
            Check("paint_preview_profile_rejects_absent_fields_wrong_counts_and_self_reported_short_list",()=>{
                foreach(string field in new[]{"required_paint_preview_lookup_code_entries","paint_preview_lookup_entry_signatures"})
                    RejectResealedNative("paint-preview-absent-"+field,native=>UpdateTrust.Object(native["signature_contract"]).Remove(field),Publisher.PaintPreviewLookupProfileError);
                foreach(int count in new[]{0,1,3,285,287})
                {
                    int selected=count;
                    RejectResealedNative("paint-preview-count-"+count,native=>UpdateTrust.Object(native["signature_contract"])["required_paint_preview_lookup_code_entries"]=selected,Publisher.PaintPreviewLookupProfileError);
                }
                RejectResealedNative("paint-preview-self-reported-short-list",native=>{
                    var contract=UpdateTrust.Object(native["signature_contract"]);
                    contract["paint_preview_lookup_entry_signatures"]=UpdateTrust.Array(contract,"paint_preview_lookup_entry_signatures").Skip(1).ToArray();
                    contract["required_paint_preview_lookup_code_entries"]=1;
                },Publisher.PaintPreviewLookupProfileError);
                RejectResealedNative("paint-preview-old285-total",native=>UpdateTrust.Object(native["signature_contract"])["required_code_entries"]=285,Publisher.NativeScopeError);
            });
            Check("paint_preview_profile_rejects_duplicate_reordered_or_extra_entries_and_unreviewed_slots",()=>{
                foreach(bool duplicate in new[]{true,false})
                    RejectResealedNative("paint-preview-"+(duplicate?"duplicate":"order"),native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"paint_preview_lookup_entry_signatures");
                        object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["paint_preview_lookup_entry_signatures"]=rows;
                    },Publisher.PaintPreviewLookupProfileError);
                foreach(bool adjusted in new[]{false,true})
                    RejectResealedNative("paint-preview-extra-"+adjusted,native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"paint_preview_lookup_entry_signatures");
                        contract["paint_preview_lookup_entry_signatures"]=rows.Concat(new[]{rows[0]}).ToArray();
                        if(adjusted)contract["required_paint_preview_lookup_code_entries"]=3;
                    },Publisher.PaintPreviewLookupProfileError);
                foreach(string field in new[]{"required_paint_preview_lookup_vtable_slots","paint_preview_lookup_vtable_slots"})
                    RejectResealedNative("paint-preview-unreviewed-"+field,native=>UpdateTrust.Object(native["signature_contract"])[field]=field=="paint_preview_lookup_vtable_slots"?(object)new object[0]:0,Publisher.PaintPreviewLookupProfileError);
            });
        }
        static int Main(string[] args)
        {
            try
            {
                if(args.Length<1 || args.Length>2 || (args.Length==2 && args[1]!="--shop-slot-only" && args[1]!="--four-ui-only"))throw new ArgumentException("provide ui-update-work absolute path [--shop-slot-only|--four-ui-only]");Setup(args[0]);
                if(args.Length==2 && args[1]=="--four-ui-only")
                {
                    Check("reviewed341_prefix203_slot_cohort_signs_and_reads_back",()=>Publisher.Generate(Candidate,Input,Key,GoodOutput));
                    FourUiChecks();
                    Write(Path.Combine(Run,"results.json"),new {synthetic_only=true,incremental_four_ui_only=true,actual_backend_301_not_packaged=true,
                        game_started=false,frida_used=false,uploaded=false,passed=Results.Count,failed=0,checks=Results});
                    Console.WriteLine(Path.Combine(Run,"results.json"));return 0;
                }
                if(args.Length==2)
                {
                    ShopSlotChecks(true);
                    Write(Path.Combine(Run,"results.json"),new {synthetic_only=true,incremental_shop_slot_only=true,prior_full_profile_groups=50,actual_backend_301_not_packaged=true,
                        game_started=false,frida_used=false,uploaded=false,passed=Results.Count,failed=0,checks=Results});
                    Console.WriteLine(Path.Combine(Run,"results.json"));return 0;
                }
                Check("source_identity_encoding_matches_candidate_adapter_without_packaging_real_roster",()=>{
                    string path=Path.Combine(args[0],"backend","source-manifest.json");
                    var source=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(path)));
                    var roster=UpdateTrust.Array(source,"files").Select(UpdateTrust.Object).Select(x=>new KeyValuePair<string,string>((string)x["relative"],(string)x["sha256"]));
                    string adapter=File.ReadAllText(Path.Combine(args[0],"adapter","python_desktop_adapter.py"));
                    var match=Regex.Match(adapter,@"^SOURCE_ID\s*=\s*['"+"\""+@"]([0-9a-f]{64})['"+"\""+@"]\s*$",RegexOptions.Multiline);
                    if(!match.Success||Publisher.SourceIdentity(roster)!=(string)source["final_source_identity_sha256"]||(string)source["final_source_identity_sha256"]!=match.Groups[1].Value)throw new Exception("candidate adapter/source identity encoding mismatch");
                });
                Check("generate_301_member_synthetic_cohort_and_signed_index",()=>{
                    Publisher.Generate(Candidate,Input,Key,GoodOutput);
                    var report=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(Path.Combine(GoodOutput,"publish-report.json"))));
                    if(Convert.ToInt32(report["source_members"])!=301||Convert.ToInt32(report["program_members"])!=310||!(bool)report["zip_readback"])throw new Exception("report mismatch");
                });
                Check("actual_shared_local_import_accepts_signed_full_synthetic_package",()=>{
                    string root=Path.Combine(Run,"consumer");Directory.CreateDirectory(root);var settings=new UpdateSettings();
                    settings.TrustedKeys.Add("synthetic-publisher-key",File.ReadAllText(Path.Combine(GoodOutput,"publisher-public-key.xml")));settings.Save(root);
                    var imported=new UpdateClient(root,settings).ImportLocalAsync(Path.Combine(GoodOutput,"program-update.zip"),null,CancellationToken.None).GetAwaiter().GetResult();
                    var index=UpdateTrust.Verify(File.ReadAllBytes(Path.Combine(GoodOutput,"update-index.json")),settings);
                    UpdateTrust.MatchIndex(index,imported.Manifest,File.ReadAllBytes(imported.EnvelopePath));
                    if(imported.Manifest.Files.Count!=310||imported.Manifest.Version!=ReleaseIdentity.Version)throw new Exception("shared import mismatch");
                });
                Check("unknown_source_member_bytes_reject_before_signing",()=>{
                    string path=UpdatePaths.Child(Candidate,"backend/synthetic_000.py");byte[] old=File.ReadAllBytes(path);
                    try{File.AppendAllText(path,"\nchanged");Reject("changed-bytes",Clone());}finally{File.WriteAllBytes(path,old);}
                });
                Check("mixed_cohort_rejected_even_when_explicit_row_hash_is_updated",()=>{
                    string path=UpdatePaths.Child(Candidate,"backend/synthetic_001.py");byte[] old=File.ReadAllBytes(path);
                    try{File.AppendAllText(path,"\nother-cohort");var plan=Clone();RefreshRow(plan,"backend/synthetic_001.py");Reject("mixed-source",plan);}finally{File.WriteAllBytes(path,old);}
                });
                Check("wrong_native_scope_or_signature_rejected_after_consistent301_reseal",()=>{
                    const string reason=Publisher.NativeScopeError;
                    RejectResealedNative("wrong-profile-scope",native=>native["scope"]="773919-unreviewed-scope",reason);
                    RejectResealedNative("wrong-profile-signature",native=>UpdateTrust.Object(native["signature_contract"])["required_shop_predicates"]=1,reason);
                });
                Check("each_endgame_prefix_missing_or_changed_rejected_after_consistent301_reseal",()=>{
                    for(int index=0;index<Publisher.EndgameSignatures.Count;index++)
                    {
                        int selected=index;
                        RejectResealedNative("endgame-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["endgame_entry_signatures"]=UpdateTrust.Array(contract,"endgame_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.EndgameQueryProfileError);
                        RejectResealedNative("endgame-changed-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            UpdateTrust.Object(UpdateTrust.Array(contract,"endgame_entry_signatures")[selected])["prefix16"]=new string('0',32);
                        },Publisher.EndgameQueryProfileError);
                    }
                    RejectResealedNative("endgame-count",native=>UpdateTrust.Object(native["signature_contract"])["required_endgame_code_entries"]=19,Publisher.EndgameQueryProfileError);
                    RejectResealedNative("endgame-duplicate",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] entries=UpdateTrust.Array(contract,"endgame_entry_signatures");
                        entries[entries.Length-1]=entries[0];contract["endgame_entry_signatures"]=entries;
                    },Publisher.EndgameQueryProfileError);
                });
                Check("each_endgame_slot_missing_or_changed_rejected_after_consistent301_reseal",()=>{
                    for(int index=0;index<Publisher.EndgameSlots.Length;index++)
                    {
                        int selected=index;
                        RejectResealedNative("endgame-slot-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["endgame_vtable_slots"]=UpdateTrust.Array(contract,"endgame_vtable_slots").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.EndgameServiceProfileError);
                        foreach(string field in new[]{"vtable_rva","offset","target_rva"})
                        {
                            string selectedField=field;
                            RejectResealedNative("endgame-slot-changed-"+index+"-"+field,native=>{
                                var contract=UpdateTrust.Object(native["signature_contract"]);
                                var row=UpdateTrust.Object(UpdateTrust.Array(contract,"endgame_vtable_slots")[selected]);
                                row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            },Publisher.EndgameServiceProfileError);
                        }
                    }
                    RejectResealedNative("endgame-slot-count",native=>UpdateTrust.Object(native["signature_contract"])["required_endgame_vtable_slots"]=19,Publisher.EndgameServiceProfileError);
                    RejectResealedNative("endgame-slot-duplicate",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] entries=UpdateTrust.Array(contract,"endgame_vtable_slots");
                        entries[entries.Length-1]=entries[0];contract["endgame_vtable_slots"]=entries;
                    },Publisher.EndgameServiceProfileError);
                });
                Check("new_instance_module_disabled_despite277_and30_rejected_after_consistent301_reseal",()=>{
                    foreach(string relative in new[]{"tools/launcher_void_vessel_bridge.js","tools/launcher_difficulty_bridge.js","tools/launcher_session_bridge.js"})
                    {
                        RejectResealedNative("endgame-module-"+Path.GetFileName(relative),native=>{
                            var rows=UpdateTrust.Array(native,"enabled_modules").Select(UpdateTrust.Object).ToArray();
                            var row=rows.Single(x=>(string)x["relative"]==relative);
                            row["relative"]="tools/synthetic_spare_disabled_mode.js";
                            row["sha256"]=Hash(UpdatePaths.Child(Candidate,"backend/tools/synthetic_spare_disabled_mode.js"));
                            native["enabled_modules"]=rows;
                        },"缺少已审虚空舰、净化进度或世界难度组件。");
                    }
                });
                Check("relogin_prefix_profile_rejects_missing_changed_duplicate_and_count_only",()=>{
                    for(int index=0;index<Publisher.ErosionReloginSignatures.Count;index++)
                    {
                        int selected=index;
                        RejectResealedNative("relogin-prefix-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["erosion_relogin_entry_signatures"]=UpdateTrust.Array(contract,"erosion_relogin_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.ErosionReloginProfileError);
                        RejectResealedNative("relogin-prefix-changed-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            UpdateTrust.Object(UpdateTrust.Array(contract,"erosion_relogin_entry_signatures")[selected])["prefix16"]=new string('0',32);
                        },Publisher.ErosionReloginProfileError);
                    }
                    RejectResealedNative("relogin-prefix-count",native=>UpdateTrust.Object(native["signature_contract"])["required_erosion_relogin_code_entries"]=11,Publisher.ErosionReloginProfileError);
                    RejectResealedNative("relogin-prefix-duplicate",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"erosion_relogin_entry_signatures");
                        rows[rows.Length-1]=rows[0];contract["erosion_relogin_entry_signatures"]=rows;
                    },Publisher.ErosionReloginProfileError);
                });
                Check("relogin_slot_profile_rejects_missing_changed_duplicate_and_count_only",()=>{
                    for(int index=0;index<Publisher.ErosionReloginSlots.Length;index++)
                    {
                        int selected=index;
                        RejectResealedNative("relogin-slot-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["erosion_relogin_vtable_slots"]=UpdateTrust.Array(contract,"erosion_relogin_vtable_slots").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.ErosionReloginSlotError);
                        foreach(string field in new[]{"vtable_rva","offset","target_rva"})
                        {
                            string selectedField=field;
                            RejectResealedNative("relogin-slot-changed-"+index+"-"+field,native=>{
                                var contract=UpdateTrust.Object(native["signature_contract"]);
                                var row=UpdateTrust.Object(UpdateTrust.Array(contract,"erosion_relogin_vtable_slots")[selected]);
                                row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            },Publisher.ErosionReloginSlotError);
                        }
                    }
                    RejectResealedNative("relogin-slot-count",native=>UpdateTrust.Object(native["signature_contract"])["required_erosion_relogin_vtable_slots"]=1,Publisher.ErosionReloginSlotError);
                    RejectResealedNative("relogin-slot-duplicate",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"erosion_relogin_vtable_slots");
                        rows[rows.Length-1]=rows[0];contract["erosion_relogin_vtable_slots"]=rows;
                    },Publisher.ErosionReloginSlotError);
                });
                Check("mode_first_entry_missing_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("mode-missing-44fc046",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["wallcrasher_mode_entry_signatures"]=UpdateTrust.Array(contract,"wallcrasher_mode_entry_signatures")
                            .Where(x=>(string)UpdateTrust.Object(x)["rva"]!="0x44fc046").ToArray();
                    },"破墙者模式缺少两项已核原生入口签名。");
                });
                Check("mode_second_entry_missing_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("mode-missing-79b9680",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        contract["wallcrasher_mode_entry_signatures"]=UpdateTrust.Array(contract,"wallcrasher_mode_entry_signatures")
                            .Where(x=>(string)UpdateTrust.Object(x)["rva"]!="0x79b9680").ToArray();
                    },"破墙者模式缺少两项已核原生入口签名。");
                });
                Check("mode_duplicate_entry_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("mode-duplicate-entry",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        object first=UpdateTrust.Array(contract,"wallcrasher_mode_entry_signatures")[0];
                        contract["wallcrasher_mode_entry_signatures"]=new[]{first,first};
                    },"破墙者模式原生入口签名缺失、重复或不匹配。");
                });
                Check("mode_wrong_prefix_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("mode-wrong-prefix",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);
                        UpdateTrust.Object(UpdateTrust.Array(contract,"wallcrasher_mode_entry_signatures")[0])["prefix16"]=new string('0',32);
                    },"破墙者模式原生入口签名缺失、重复或不匹配。");
                });
                Check("mode_disabled_despite277_and30_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("mode-disabled-with129",native=>{
                        var rows=UpdateTrust.Array(native,"enabled_modules").Select(UpdateTrust.Object).ToArray();
                        var mode=rows.Single(x=>(string)x["relative"]=="tools/launcher_wallcrasher_mode_bridge.js");
                        mode["relative"]="tools/synthetic_spare_disabled_mode.js";
                        mode["sha256"]=Hash(UpdatePaths.Child(Candidate,"backend/tools/synthetic_spare_disabled_mode.js"));
                        native["enabled_modules"]=rows;
                    },"缺少已审破墙者专用地图模式组件。");
                });
                Check("each_activity_query_prefix_missing_rejected_after_consistent301_reseal",()=>{
                    for(int index=0;index<Publisher.ActivityQuerySignatures.Count;index++)
                    {
                        int selected=index;
                        RejectResealedNative("activity-query-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["activity_query_entry_signatures"]=UpdateTrust.Array(contract,"activity_query_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.ActivityQueryProfileError);
                    }
                    RejectResealedNative("activity-query-count",native=>UpdateTrust.Object(native["signature_contract"])["required_activity_query_code_entries"]=9,Publisher.ActivityQueryProfileError);
                });
                Check("wrong_or_duplicate_activity_prefix_rejected_after_consistent301_reseal",()=>{
                    for(int index=0;index<Publisher.ActivityQuerySignatures.Count;index++)
                    {
                        int selected=index;
                        RejectResealedNative("activity-query-prefix-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            UpdateTrust.Object(UpdateTrust.Array(contract,"activity_query_entry_signatures")[selected])["prefix16"]=new string('0',32);
                        },Publisher.ActivityQueryProfileError);
                    }
                    RejectResealedNative("activity-query-duplicate",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] entries=UpdateTrust.Array(contract,"activity_query_entry_signatures");
                        entries[entries.Length-1]=entries[0];contract["activity_query_entry_signatures"]=entries;
                    },Publisher.ActivityQueryProfileError);
                });
                Check("each_activity_service_slot_missing_rejected_after_consistent301_reseal",()=>{
                    for(int index=0;index<Publisher.ActivityServiceSlots.Length;index++)
                    {
                        int selected=index;
                        RejectResealedNative("activity-slot-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["activity_service_vtable_slots"]=UpdateTrust.Array(contract,"activity_service_vtable_slots").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.ActivityServiceProfileError);
                    }
                    RejectResealedNative("activity-slot-count",native=>UpdateTrust.Object(native["signature_contract"])["required_activity_service_vtable_slots"]=15,Publisher.ActivityServiceProfileError);
                });
                Check("wrong_or_duplicate_activity_slot_rejected_after_consistent301_reseal",()=>{
                    for(int index=0;index<Publisher.ActivityServiceSlots.Length;index++)
                    {
                        int selected=index;
                        RejectResealedNative("activity-slot-target-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);var entry=UpdateTrust.Object(UpdateTrust.Array(contract,"activity_service_vtable_slots")[selected]);
                            entry["target_rva"]=UpdateTrust.Number(entry,"target_rva")+8;
                        },Publisher.ActivityServiceProfileError);
                    }
                    foreach(string field in new[]{"vtable_rva","offset"})
                        RejectResealedNative("activity-slot-wrong-"+field,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);var entry=UpdateTrust.Object(UpdateTrust.Array(contract,"activity_service_vtable_slots")[0]);
                            entry[field]=UpdateTrust.Number(entry,field)+8;
                        },Publisher.ActivityServiceProfileError);
                    RejectResealedNative("activity-slot-duplicate",native=>{
                        var contract=UpdateTrust.Object(native["signature_contract"]);object[] entries=UpdateTrust.Array(contract,"activity_service_vtable_slots");
                        entries[entries.Length-1]=entries[0];contract["activity_service_vtable_slots"]=entries;
                    },Publisher.ActivityServiceProfileError);
                });
                Check("all_four_added_modules_are_required_after_consistent301_reseal",()=>{
                    foreach(string relative in new[]{"tools/launcher_inventory_bridge.js","tools/launcher_mission_bridge.js","tools/launcher_fortress_bridge.js","tools/launcher_fortress_core_bridge.js"})
                        RejectResealedNative("three-chain-module-"+Path.GetFileName(relative),native=>{
                            var rows=UpdateTrust.Array(native,"enabled_modules").Select(UpdateTrust.Object).ToArray();
                            var row=rows.Single(x=>(string)x["relative"]==relative);
                            row["relative"]="tools/synthetic_spare_disabled_mode.js";
                            row["sha256"]=Hash(UpdatePaths.Child(Candidate,"backend/tools/synthetic_spare_disabled_mode.js"));
                            native["enabled_modules"]=rows;
                        },Publisher.NativeModuleProfileError);
                });
                Check("three_chain_code_missing_prefix_rva_rejected_for_each_chain_after_consistent301_reseal",()=>{
                    foreach(int index in new[]{0,3,Publisher.ThreeChainSignatures.Length-1})
                    {
                        int selected=index;
                        RejectResealedNative("three-chain-code-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["three_chain_entry_signatures"]=UpdateTrust.Array(contract,"three_chain_entry_signatures").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.ThreeChainProfileError);
                        foreach(string field in new[]{"rva","prefix16"})
                        {
                            string selectedField=field;
                            RejectResealedNative("three-chain-code-changed-"+index+"-"+field,native=>{
                                var contract=UpdateTrust.Object(native["signature_contract"]);
                                var row=UpdateTrust.Object(UpdateTrust.Array(contract,"three_chain_entry_signatures")[selected]);
                                if(selectedField=="rva")row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                                else row[selectedField]=new string('0',32);
                            },Publisher.ThreeChainProfileError);
                        }
                    }
                });
                Check("three_chain_code_count_duplicate_and_order_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("three-chain-code-count",native=>UpdateTrust.Object(native["signature_contract"])["required_three_chain_code_entries"]=55,Publisher.ThreeChainProfileError);
                    foreach(bool duplicate in new[]{true,false})
                        RejectResealedNative("three-chain-code-"+(duplicate?"duplicate":"order"),native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"three_chain_entry_signatures");
                            object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["three_chain_entry_signatures"]=rows;
                        },Publisher.ThreeChainProfileError);
                });
                Check("three_chain_slot_missing_or_changed_rejected_for_each_chain_after_consistent301_reseal",()=>{
                    foreach(int index in new[]{0,4,Publisher.ThreeChainSlots.Length-1})
                    {
                        int selected=index;
                        RejectResealedNative("three-chain-slot-missing-"+index,native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);
                            contract["three_chain_vtable_slots"]=UpdateTrust.Array(contract,"three_chain_vtable_slots").Where((x,i)=>i!=selected).ToArray();
                        },Publisher.ThreeChainSlotError);
                        foreach(string field in new[]{"vtable_rva","offset","target_rva"})
                        {
                            string selectedField=field;
                            RejectResealedNative("three-chain-slot-changed-"+index+"-"+field,native=>{
                                var contract=UpdateTrust.Object(native["signature_contract"]);
                                var row=UpdateTrust.Object(UpdateTrust.Array(contract,"three_chain_vtable_slots")[selected]);
                                row[selectedField]=UpdateTrust.Number(row,selectedField)+8;
                            },Publisher.ThreeChainSlotError);
                        }
                    }
                });
                Check("three_chain_slot_count_duplicate_and_order_rejected_after_consistent301_reseal",()=>{
                    RejectResealedNative("three-chain-slot-count",native=>UpdateTrust.Object(native["signature_contract"])["required_three_chain_vtable_slots"]=54,Publisher.ThreeChainSlotError);
                    foreach(bool duplicate in new[]{true,false})
                        RejectResealedNative("three-chain-slot-"+(duplicate?"duplicate":"order"),native=>{
                            var contract=UpdateTrust.Object(native["signature_contract"]);object[] rows=UpdateTrust.Array(contract,"three_chain_vtable_slots");
                            object first=rows[0];rows[0]=rows[1];rows[1]=duplicate?rows[0]:first;contract["three_chain_vtable_slots"]=rows;
                        },Publisher.ThreeChainSlotError);
                });
                Check("all30_real_module_names_and_reviewed_order_are_fixed",()=>{
                    foreach(string relative in Publisher.ReviewedNativeModules)
                    {
                        string expected=relative=="tools/launcher_wallcrasher_mode_bridge.js"?"缺少已审破墙者专用地图模式组件。":
                            new[]{"tools/launcher_void_vessel_bridge.js","tools/launcher_difficulty_bridge.js","tools/launcher_session_bridge.js"}.Contains(relative)?"缺少已审虚空舰、净化进度或世界难度组件。":Publisher.NativeModuleProfileError;
                        RejectResealedNative("exact30-module-"+Path.GetFileName(relative),native=>{
                            var rows=UpdateTrust.Array(native,"enabled_modules").Select(UpdateTrust.Object).ToArray();
                            var row=rows.Single(x=>(string)x["relative"]==relative);row["relative"]="tools/synthetic_spare_disabled_mode.js";
                            row["sha256"]=Hash(UpdatePaths.Child(Candidate,"backend/tools/synthetic_spare_disabled_mode.js"));native["enabled_modules"]=rows;
                        },expected);
                    }
                    RejectResealedNative("exact30-module-order",native=>{
                        object[] rows=UpdateTrust.Array(native,"enabled_modules");object first=rows[0];rows[0]=rows[1];rows[1]=first;native["enabled_modules"]=rows;
                    },Publisher.NativeModuleProfileError);
                });
                Check("missing_backend_roster_member_rejects_partial_package",()=>{
                    var plan=Clone();plan["program_files"]=UpdateTrust.Array(plan,"program_files").Where(x=>(string)UpdateTrust.Object(x)["path"]!="backend/synthetic_002.py").ToArray();Reject("missing-roster",plan);
                });
                Check("missing_source_control_file_rejected",()=>{
                    var plan=Clone();plan["program_files"]=UpdateTrust.Array(plan,"program_files").Where(x=>(string)UpdateTrust.Object(x)["path"]!="backend/source-manifest.json").ToArray();Reject("missing-control",plan);
                });
                Check("unversioned_frontend_cannot_be_signed_as_current_release",()=>{
                    string path=UpdatePaths.Child(Candidate,"app/bin/GPW.Client.exe");byte[] old=File.ReadAllBytes(path);
                    try{File.WriteAllText(path,"unversioned bytes");var plan=Clone();RefreshRow(plan,"app/bin/GPW.Client.exe");Reject("unversioned-frontend",plan);}finally{File.WriteAllBytes(path,old);}
                });
                Check("adapter_wrong_source_identity_rejected",()=>{
                    string path=UpdatePaths.Child(Candidate,"adapter/python_desktop_adapter.py");byte[] old=File.ReadAllBytes(path);
                    try{File.WriteAllText(path,"SOURCE_ID = \""+new string('0',64)+"\"\n");var plan=Clone();RefreshRow(plan,"adapter/python_desktop_adapter.py");Reject("wrong-adapter",plan);}finally{File.WriteAllBytes(path,old);}
                });
                Check("source_identity_field_does_not_replace_recomputed_301_identity",()=>{
                    var plan=Clone();plan["source_identity_sha256"]=new string('0',64);Reject("wrong-identity",plan);
                });
                Check("personal_config_rejected_without_reading_it",()=>{
                    string path=UpdatePaths.Child(Candidate,"config/runtime.local.xml");File.WriteAllText(path,"synthetic-private");try{Reject("personal-config",Clone());}finally{File.Delete(path);}
                });
                Check("nonempty_personal_data_tree_rejected_without_reading_db",()=>{
                    string path=UpdatePaths.Child(Candidate,"data/launcher/launcher-accounts.sqlite3");Directory.CreateDirectory(Path.GetDirectoryName(path));File.WriteAllText(path,"synthetic-state-not-a-database");try{Reject("private-data",Clone());}finally{File.Delete(path);}
                });
                Check("private_key_inside_candidate_rejected",()=>{
                    string key=UpdatePaths.Child(Candidate,"inside-private-key.xml");File.Copy(Key,key);try{Reject("in-tree-key",Clone(),key);}finally{File.Delete(key);}
                });
                Check("private_key_bytes_cannot_be_disguised_as_program_entry",()=>{
                    string path=UpdatePaths.Child(Candidate,"offline_entry.py");byte[] old=File.ReadAllBytes(path);
                    try{File.WriteAllBytes(path,File.ReadAllBytes(Key));var plan=Clone();RefreshRow(plan,"offline_entry.py");Reject("private-key-in-entry",plan);}finally{File.WriteAllBytes(path,old);}
                });
                Check("data_path_cannot_be_declared_as_program",()=>{
                    var plan=Clone();var rows=UpdateTrust.Array(plan,"program_files").ToList();rows.Add(new Dictionary<string,object>{{"path","data/launcher/fake.json"},{"size",0},{"sha256",new string('0',64)},{"previous_sha256",new string[0]},{"allow_missing",true}});plan["program_files"]=rows.ToArray();Reject("private-payload",plan);
                });
                Check("backend_wal_sidecar_cannot_be_declared_as_program",()=>{
                    var plan=Clone();var rows=UpdateTrust.Array(plan,"program_files").ToList();rows.Add(new Dictionary<string,object>{{"path","backend/evidence/client-update-20261117/content-catalog.sqlite3-wal"},{"size",0},{"sha256",new string('0',64)},{"previous_sha256",new string[0]},{"allow_missing",true}});plan["program_files"]=rows.ToArray();Reject("sidecar",plan);
                });
                Check("older_importer_cannot_replace_selected_importer",()=>{
                    string path=UpdatePaths.Child(Candidate,"legacy_import.py");byte[] old=File.ReadAllBytes(path);
                    try{File.WriteAllText(path,"# older main-only backup");var plan=Clone();RefreshRow(plan,"legacy_import.py");Reject("old-importer",plan);}finally{File.WriteAllBytes(path,old);}
                });
                Check("wrong_candidate_binding_rejected",()=>{var plan=Clone();plan["candidate_root"]=Run;Reject("wrong-candidate",plan);});
                Check("http_production_package_url_rejected",()=>{var plan=Clone();plan["package_url"]="http://127.0.0.1/not-production.zip";Reject("http-url",plan);});
                Check("compiled_channel_cannot_be_mislabeled_other_channel",()=>{var plan=Clone();plan["channel"]=ReleaseIdentity.Channel=="stable"?"test":"stable";Reject("wrong-release-channel",plan);});
                Check("existing_output_not_overwritten",()=>{
                    string package=Path.Combine(GoodOutput,"program-update.zip"),before=Hash(package);bool rejected=false;
                    try{Publisher.Generate(Candidate,Input,Key,GoodOutput);}catch(InvalidDataException){rejected=true;}
                    if(!rejected||Hash(package)!=before)throw new Exception("existing output was changed");
                });
                string metadata;var streamed=StreamPlan(out metadata);
                Check("streamed_clean_base_with_small_metadata_passes_shared_import",()=>{
                    string output=Path.Combine(Run,"streamed-release");Publisher.Generate(metadata,WriteInput(streamed,"streamed-input"),Key,output);
                    string root=Path.Combine(Run,"streamed-consumer");Directory.CreateDirectory(root);var settings=new UpdateSettings();settings.TrustedKeys.Add("synthetic-publisher-key",File.ReadAllText(Path.Combine(output,"publisher-public-key.xml")));settings.Save(root);
                    var imported=new UpdateClient(root,settings).ImportLocalAsync(Path.Combine(output,"program-update.zip"),null,CancellationToken.None).GetAwaiter().GetResult();
                    if(imported.Manifest.Files.Count!=310||Directory.GetFiles(metadata,"*",SearchOption.AllDirectories).Length!=10)throw new Exception("streaming metadata was expanded or incomplete");
                });
                Check("streamed_base_wrong_archive_hash_rejected",()=>{
                    var plan=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(UpdateTrust.Json.Serialize(streamed)));UpdateTrust.Object(plan["base_archive"])["sha256"]=new string('0',64);Reject("streamed-wrong-hash",plan,null,metadata);
                });
                Check("streamed_base_wrong_manifest_hash_rejected",()=>{
                    var plan=UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(UpdateTrust.Json.Serialize(streamed)));UpdateTrust.Object(plan["base_archive"])["manifest_sha256"]=new string('0',64);Reject("streamed-wrong-manifest",plan,null,metadata);
                });
                Check("streamed_base_does_not_bypass_bad_overlay_bytes",()=>{
                    string path=UpdatePaths.Child(metadata,"offline_entry.py");byte[] old=File.ReadAllBytes(path);try{File.WriteAllText(path,"bad overlay");Reject("streamed-bad-overlay",streamed,null,metadata);}finally{File.WriteAllBytes(path,old);}
                });
                Check("streamed_base_with_consistent_manifest_still_rejects_private_db",()=>{
                    string privateMetadata;var plan=StreamPlan(out privateMetadata,true);Reject("streamed-private-db",plan,null,privateMetadata);
                });
                Check("signing_key_must_match_explicit_frozen_public_key",()=>{
                    var plan=Clone();plan["expected_public_key_sha256"]=new string('0',64);Reject("wrong-frozen-public-key",plan);
                });
                Check("already_pinned_identical_production_public_key_is_reused",()=>{
                    var installed=new UpdateSettings();string id="auth3r-tfd-release-20261201";string key=installed.TrustedKeys[id];
                    var same=Publisher.SignerTrust(id,key);
                    if(same.TrustedKeys.Count!=installed.TrustedKeys.Count||!UpdateTrust.SamePublicKey(same.TrustedKeys[id],key))throw new Exception("identical pinned key was not reused");
                });
                Check("same_production_key_id_with_different_public_key_is_rejected",()=>{
                    using(var other=new RSACryptoServiceProvider(2048))
                    {
                        other.PersistKeyInCsp=false;bool rejected=false;
                        try{Publisher.SignerTrust("auth3r-tfd-release-20261201",other.ToXmlString(false));}catch(InvalidDataException){rejected=true;}
                        if(!rejected)throw new Exception("different key was accepted over built-in trust");
                    }
                });
                ShopSlotChecks(false);
                RemainingOfflineChecks();
                CosmeticShopChecks();
                PaintPreviewLookupChecks();
                FourUiChecks();
                Write(Path.Combine(Run,"results.json"),new {synthetic_only=true,actual_backend_301_not_packaged=true,small_existing_control_binaries_copied_not_executed=true,game_started=false,frida_used=false,uploaded=false,passed=Results.Count,failed=0,checks=Results});
                Console.WriteLine(Path.Combine(Run,"results.json"));return 0;
            }
            catch(Exception error)
            {
                if(Run!=null){Write(Path.Combine(Run,"results.json"),new {synthetic_only=true,game_started=false,frida_used=false,checks=Results,error=error.ToString()});Console.WriteLine(Path.Combine(Run,"results.json"));}
                else Console.Error.WriteLine(error.ToString());return 1;
            }
        }
    }
}
