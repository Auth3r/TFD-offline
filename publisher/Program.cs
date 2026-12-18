using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using Gpw.Updates;

namespace Gpw.Publishing
{
    internal static class Publisher
    {
        internal const string LegacyImportSha = "8495add2b28ecb071826c936ca92b3a4243a7793f2eb4eb1f80028727e87090d";
        internal const string ActivityQueryProfileError = "每日玩法原生查询签名缺失、重复或不匹配。";
        internal const string ActivityServiceProfileError = "每日玩法原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> ActivityQuerySignatures = new Dictionary<long, string>
        {
            { 0x1a8c090, "488b42204533c04885c0410f95c04c03" },
            { 0x45aaab0, "40554881eca0000000488be9e81f7906" },
            { 0x375a9a0, "48895c24084889742410574883ec4033" },
            { 0x45aae70, "48895c2408574883ec20488bda488bf9" },
            { 0x342b6b0, "488b42204533c04885c0410f95c04c03" },
            { 0x45ab670, "40554881eca0000000488be9e85f6d06" },
            { 0x375afb0, "48895c24084889742410574883ec4033" },
            { 0x45aba70, "48895c2420574883ec60488b05a71e23" },
            { 0x45ab620, "40574883ec20488bf9e8b26d0600488b" },
            { 0x4152c30, "48895c24084889742410574883ec2048" }
        };
        internal static readonly Tuple<long, long, long>[] ActivityServiceSlots =
        {
            Tuple.Create(0x9ca5b60L, 0L, 0x375ac50L), Tuple.Create(0x9ca5b60L, 8L, 0x1148c90L),
            Tuple.Create(0x9ca5b60L, 16L, 0x53da180L), Tuple.Create(0x9ca5b60L, 24L, 0x191c8c0L),
            Tuple.Create(0x9ca5b60L, 32L, 0x11620e0L), Tuple.Create(0x9ca5b60L, 40L, 0x53dfa80L),
            Tuple.Create(0x9ca5b60L, 48L, 0x53dfaa0L), Tuple.Create(0x9ca5b60L, 56L, 0x1148c90L),
            Tuple.Create(0x9ca41f8L, 0L, 0x375b2f0L), Tuple.Create(0x9ca41f8L, 8L, 0x1148c90L),
            Tuple.Create(0x9ca41f8L, 16L, 0x53da180L), Tuple.Create(0x9ca41f8L, 24L, 0x191c8c0L),
            Tuple.Create(0x9ca41f8L, 32L, 0x11620e0L), Tuple.Create(0x9ca41f8L, 40L, 0x53dfa80L),
            Tuple.Create(0x9ca41f8L, 48L, 0x53dfaa0L), Tuple.Create(0x9ca41f8L, 56L, 0x1148c90L)
        };
        internal const string EndgameQueryProfileError = "虚空玩法与世界难度原生签名缺失、重复或不匹配。";
        internal const string EndgameServiceProfileError = "虚空玩法原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> EndgameSignatures = new Dictionary<long, string>
        {
            { 0x461d9f0, "4c8bdc41564881ecb0000000488b8188" },
            { 0x4405aa0, "e93b6bfdffcccccccccccccccccccccc" },
            { 0x43dc5e0, "448b51044c8bda4c8bc94585d20f84a5" },
            { 0x43db7c0, "48895c24105556574154415541564157" },
            { 0x43dc340, "4885c90f848702000048894c24085541" },
            { 0x3d7bff0, "488d0579f22d0548894210488d4218f2" },
            { 0x1167c60, "488d4108c3cccccccccccccccccccccc" },
            { 0x1167c70, "488b0133d248ff6018cccccccccccccc" },
            { 0x11683f0, "40534883ec20488d05532eef07488bd9" },
            { 0x374f070, "488bc4534883ec5048897010488bda48" },
            { 0x459a520, "48895c24084889742410574883ec2041" },
            { 0x374f390, "48895c2420574883ec50488974246033" },
            { 0x4599f90, "48896c24104889742418574883ec2049" },
            { 0x3788740, "488bc44889580848897010574883ec50" },
            { 0x4608ff0, "488954241048894c24085341554883ec" },
            { 0x42d0650, "48895c24104889742418574883ec7048" },
            { 0x42d1870, "48895c2420574883ec20488b018bda48" },
            { 0x42d0170, "48895c24104889742418574883ec2048" },
            { 0x7b205f0, "83b908020000007e54488b8100020000" },
            { 0x4f19529, "e8426c3bff488bcb8b10e838823bff48" },
        };
        internal static readonly Tuple<long, long, long>[] EndgameSlots =
        {
            Tuple.Create(0xa34fa80L, 0L, 0x3d7bff0L),
            Tuple.Create(0xa34fa80L, 8L, 0x1167c60L),
            Tuple.Create(0xa34fa80L, 16L, 0x1167c70L),
            Tuple.Create(0xa34fa80L, 24L, 0x11683f0L),
            Tuple.Create(0x9c9de08L, 0L, 0x3750470L),
            Tuple.Create(0x9c9de08L, 8L, 0x1148c90L),
            Tuple.Create(0x9c9de08L, 16L, 0x53da180L),
            Tuple.Create(0x9c9de08L, 24L, 0x191c8c0L),
            Tuple.Create(0x9c9de08L, 32L, 0x11620e0L),
            Tuple.Create(0x9c9de08L, 40L, 0x53dfa80L),
            Tuple.Create(0x9c9de08L, 48L, 0x53dfaa0L),
            Tuple.Create(0x9c9de08L, 56L, 0x1148c90L),
            Tuple.Create(0x9cc7bb8L, 0L, 0x3788b50L),
            Tuple.Create(0x9cc7bb8L, 8L, 0x1148c90L),
            Tuple.Create(0x9cc7bb8L, 16L, 0x53da180L),
            Tuple.Create(0x9cc7bb8L, 24L, 0x191c8c0L),
            Tuple.Create(0x9cc7bb8L, 32L, 0x11620e0L),
            Tuple.Create(0x9cc7bb8L, 40L, 0x53dfa80L),
            Tuple.Create(0x9cc7bb8L, 48L, 0x53dfaa0L),
            Tuple.Create(0x9cc7bb8L, 56L, 0x1148c90L),
        };
        internal const string ErosionReloginProfileError = "净化重登与世界难度原生签名缺失、重复或不匹配。";
        internal const string ErosionReloginSlotError = "净化重登原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> ErosionReloginSignatures = new Dictionary<long, string>
        {
            { 0x43ff580, "48895c24084889742410574883ec2048" },
            { 0x4608ba0, "48895c2408574883ec20488bda488bf9" },
            { 0x4608c00, "405541544881ec980000004c8be2488b" },
            { 0x37888b0, "48895c24104889742418574883ec2048" },
            { 0x41b17b0, "8b41304c8bd1440fb60a3b415c743b48" },
            { 0x42d1770, "48895c2408574883ec20488b018bda48" },
            { 0x42d1940, "ff9018030000488bcee852582a008998" },
            { 0x4f19518, "807b6800751a41b001488d542430488b" },
            { 0x4f10e3b, "e830093cff498d8f600700008bd3488b" },
            { 0x48faa8b, "e8e06c9dff488bd6488bcf488b5c2438" },
            { 0x48fb8dd, "e88e5e9dff488d4c2440e8b4d284fc48" },
            { 0x4f2b6a9, "e8c2603aff498b4500498bcd488b15bc" },
        };
        internal static readonly Tuple<long, long, long>[] ErosionReloginSlots =
        {
            Tuple.Create(0x9cc7bb8L, 616L, 0x53c16f0L),
            Tuple.Create(0x9cc7bb8L, 800L, 0x4608c00L),
        };
        internal const string NativeScope = "785335-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras";
        internal const string NativeScopeError = "原生组件清单与已审30模块、341签名及完整离线修复范围不一致。";
        internal const string NativeModuleProfileError = "原生启用组件必须按已审顺序精确匹配30项组件。";
        internal const string ThreeChainProfileError = "任务、背包与要塞原生签名缺失、重复、顺序错误或不匹配。";
        internal const string ThreeChainSlotError = "任务、背包与要塞原生槽缺失、重复、顺序错误或不匹配。";
        internal static readonly string[] ReviewedNativeModules =
        {
            "tools/launcher_exception_observer.js",
            "tools/launcher_event_router.js",
            "tools/launcher_bridge.js",
            "tools/launcher_name_display_bridge.js",
            "tools/launcher_title_creation_bridge.js",
            "tools/launcher_progress_bridge.js",
            "tools/launcher_selection_bridge.js",
            "tools/launcher_inventory_bridge.js",
            "tools/launcher_wheel_bridge.js",
            "tools/launcher_boundary_bridge.js",
            "tools/launcher_mission_bridge.js",
            "tools/launcher_outpost_marker_bridge.js",
            "tools/launcher_fortress_bridge.js",
            "tools/launcher_fortress_core_bridge.js",
            "tools/launcher_field_boss_bridge.js",
            "tools/launcher_wallcrasher_mode_bridge.js",
            "tools/launcher_field_loot_bridge.js",
            "tools/launcher_gameplay_observer.js",
            "tools/launcher_instance_bridge.js",
            "tools/launcher_instance_query_bridge.js",
            "tools/launcher_session_bridge.js",
            "tools/launcher_period_rewards_bridge.js",
            "tools/launcher_difficulty_bridge.js",
            "tools/launcher_monet_bridge.js",
            "tools/launcher_luna_bridge.js",
            "tools/launcher_weapon_paint_bridge.js",
            "tools/launcher_void_vessel_bridge.js",
            "tools/launcher_shop_bridge.js",
            "tools/launcher_rotation_shop_bridge.js",
            "tools/launcher_world_observer.js",
        };
        internal static readonly Tuple<long,string>[] ThreeChainSignatures =
        {
            Tuple.Create(0x43757e0L, "4883ec28448b49044c8bd24c8bc14585"),
            Tuple.Create(0x439b280L, "e95ba5fdffcccccccccccccccccccccc"),
            Tuple.Create(0x461a880L, "4c8bdc554156498dab58ffffff4881ec"),
            Tuple.Create(0x3747cf0L, "48895c24084889742410574883ec400f"),
            Tuple.Create(0x3747de0L, "48895c24084889742410574883ec400f"),
            Tuple.Create(0x3747ed0L, "488bc44889580848897010574883ec40"),
            Tuple.Create(0x3748040L, "48895c24084889742410574883ec400f"),
            Tuple.Create(0x37481a0L, "48895c2408488974241048897c241855"),
            Tuple.Create(0x3748600L, "48895c24084889742410574883ec4033"),
            Tuple.Create(0x3748760L, "488bc44889580848897010574883ec50"),
            Tuple.Create(0x3779d00L, "48895c24104889742418574883ec2033"),
            Tuple.Create(0x377a970L, "48895c24084889742410574883ec4033"),
            Tuple.Create(0x377abf0L, "48895c2408488974241048897c241855"),
            Tuple.Create(0x4588cc0L, "48895c241048896c2418574156415748"),
            Tuple.Create(0x4588eb0L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x4588f00L, "48895c2410488974241848897c242041"),
            Tuple.Create(0x458d590L, "48895c2408574883ec20488bd9e83e4e"),
            Tuple.Create(0x4594710L, "48895c2418565741574883ec40450fb6"),
            Tuple.Create(0x4594820L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x4595150L, "48895c241848897c242041564883ec30"),
            Tuple.Create(0x4595270L, "48895c2418564883ec30488bf2e85ed1"),
            Tuple.Create(0x4595330L, "48895c24185556574154415541564157"),
            Tuple.Create(0x4596080L, "48894c2408555356574156488d6c24c9"),
            Tuple.Create(0x45963b0L, "48894c2408555356574156488d6c24c9"),
            Tuple.Create(0x4596e10L, "405553564157488d6c24c14881ecf800"),
            Tuple.Create(0x4597100L, "48896c2420564883ec30488beae8ceb2"),
            Tuple.Create(0x45e9c90L, "48895c2408574883ec20488bfa488bd9"),
            Tuple.Create(0x45eb5b0L, "48895c2408574883ec20488bfa488bd9"),
            Tuple.Create(0x45f0490L, "48895c241048896c2418488974242057"),
            Tuple.Create(0x45f06a0L, "48895c24084889742410574883ec3048"),
            Tuple.Create(0x45f0860L, "48894c240855564156488d6c24b94881"),
            Tuple.Create(0x45f11b0L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x45f1220L, "405341574883ec38488bda4c8bf9e8ad"),
            Tuple.Create(0x51f7610L, "48895c241848897c242055488bec4883"),
            Tuple.Create(0x7a65250L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x4458420L, "80b978020000000f95c004028802488b"),
            Tuple.Create(0x4099a80L, "40574883ec2080b96004000003488bf9"),
            Tuple.Create(0x442f8c0L, "40534883ec20488b99500100004885db"),
            Tuple.Create(0x43587b0L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x116a9e0L, "4c8bdc4883ec78488b05e29fd30a4885"),
            Tuple.Create(0x11852e0L, "4c8bdc4883ec78488b05d20fd90a4885"),
            Tuple.Create(0x116a9b0L, "4885d2741d486342384c8d42303b4138"),
            Tuple.Create(0x53e45a0L, "40555356574154415541564157488dac"),
            Tuple.Create(0x41d6fa0L, "4053574881ecb8000000488b05776960"),
            Tuple.Create(0x6fc1f90L, "4055565741544157488dac24a0feffff"),
            Tuple.Create(0x6fc5620L, "440fb64160410fb6c0c0e8073ac27413"),
            Tuple.Create(0x6fc5650L, "4c8bdc564881ec00010000488b05c682"),
            Tuple.Create(0x723ff70L, "48895c2418555657415641574881ec00"),
            Tuple.Create(0x72401f0L, "48895c2418555657415641574881ec00"),
            Tuple.Create(0x71b68b0L, "48895c2408574883ec30488b010f57c0"),
            Tuple.Create(0x6fc0150L, "4883ec28488b05d562f5044885c0751a"),
            Tuple.Create(0x442cb40L, "405541564157488d6c24b94881ecd000"),
            Tuple.Create(0x442e580L, "405557488d6c24b14881ecf800000048"),
            Tuple.Create(0x438e540L, "48895c2408574883ec20488b02488bf9"),
            Tuple.Create(0x349b040L, "66c742010000488bc2c60203c3cccccc"),
            Tuple.Create(0x442a280L, "40534883ec20488bd9e84252b802488b"),
        };
        internal static readonly Tuple<long,long,long>[] ThreeChainSlots =
        {
            Tuple.Create(0x91bf5b8L, 0L, 0x1371b70L),
            Tuple.Create(0x91bf5b8L, 8L, 0x1167c60L),
            Tuple.Create(0x91bf5b8L, 16L, 0x1167c70L),
            Tuple.Create(0x91bf5b8L, 24L, 0x11683f0L),
            Tuple.Create(0x9c93c58L, 0L, 0x374e070L),
            Tuple.Create(0x9c93c58L, 616L, 0x53c16f0L),
            Tuple.Create(0x9c983d0L, 0L, 0x37454c0L),
            Tuple.Create(0x9c983d0L, 616L, 0x53c16f0L),
            Tuple.Create(0x9cba030L, 0L, 0x377bdf0L),
            Tuple.Create(0x9cba030L, 616L, 0x53c16f0L),
            Tuple.Create(0x9b310d0L, 0L, 0x362cef0L),
            Tuple.Create(0x9b310d0L, 8L, 0x1148c90L),
            Tuple.Create(0x9b310d0L, 16L, 0x53da180L),
            Tuple.Create(0x9b310d0L, 24L, 0x191c8c0L),
            Tuple.Create(0x9b310d0L, 32L, 0x11620e0L),
            Tuple.Create(0x9b310d0L, 40L, 0x6fa9c90L),
            Tuple.Create(0x9b310d0L, 48L, 0x53dfaa0L),
            Tuple.Create(0x9b310d0L, 56L, 0x1148c90L),
            Tuple.Create(0x9b310d0L, 64L, 0x1172150L),
            Tuple.Create(0x9b310d0L, 72L, 0x24e3890L),
            Tuple.Create(0x9b310d0L, 80L, 0x1148c90L),
            Tuple.Create(0x9b310d0L, 88L, 0x1148c90L),
            Tuple.Create(0x9b3fbe8L, 0L, 0x3635960L),
            Tuple.Create(0x9b3fbe8L, 8L, 0x1148c90L),
            Tuple.Create(0x9b3fbe8L, 16L, 0x53da180L),
            Tuple.Create(0x9b3fbe8L, 24L, 0x191c8c0L),
            Tuple.Create(0x9b3fbe8L, 32L, 0x11620e0L),
            Tuple.Create(0x9b3fbe8L, 40L, 0x6fa9c90L),
            Tuple.Create(0x9b3fbe8L, 48L, 0x53dfaa0L),
            Tuple.Create(0x9b3fbe8L, 56L, 0x1148c90L),
            Tuple.Create(0x9b3fbe8L, 64L, 0x1172150L),
            Tuple.Create(0x9b3fbe8L, 72L, 0x24e3890L),
            Tuple.Create(0x9b3fbe8L, 80L, 0x1148c90L),
            Tuple.Create(0x9b3fbe8L, 88L, 0x1148c90L),
            Tuple.Create(0x9a8fa68L, 0L, 0x35cb050L),
            Tuple.Create(0x9a8fa68L, 8L, 0x1148c90L),
            Tuple.Create(0x9a8fa68L, 16L, 0x53da180L),
            Tuple.Create(0x9a8fa68L, 24L, 0x191c8c0L),
            Tuple.Create(0x9a8fa68L, 32L, 0x11620e0L),
            Tuple.Create(0x9a8fa68L, 40L, 0x6fa9c90L),
            Tuple.Create(0x9a8fa68L, 48L, 0x53dfaa0L),
            Tuple.Create(0x9a8fa68L, 56L, 0x1148c90L),
            Tuple.Create(0x9a8fa68L, 64L, 0x1172150L),
            Tuple.Create(0x9a8fa68L, 72L, 0x24e3890L),
            Tuple.Create(0x9a8fa68L, 80L, 0x1148c90L),
            Tuple.Create(0x9a8fa68L, 88L, 0x1148c90L),
            Tuple.Create(0x9b310d0L, 1976L, 0x443a830L),
            Tuple.Create(0x9b310d0L, 2032L, 0x4452120L),
            Tuple.Create(0x9b310d0L, 2080L, 0x442e010L),
            Tuple.Create(0x9b310d0L, 2216L, 0x442c860L),
            Tuple.Create(0x9b3fbe8L, 1976L, 0x442c230L),
            Tuple.Create(0x9b3fbe8L, 2032L, 0x442c200L),
            Tuple.Create(0x9b3fbe8L, 2080L, 0x442e010L),
            Tuple.Create(0x9b3fbe8L, 2216L, 0x442c860L),
            Tuple.Create(0x9a8fa68L, 1296L, 0x436d6b0L),
        };
        internal const string RemainingOfflineProfileError = "补充离线原生签名缺失、重复、顺序错误或不匹配。";
        internal const string RemainingOfflineSlotError = "补充离线原生槽缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] RemainingOfflineSignatures =
        {
            Tuple.Create(0x17c41a0L, "488d4128c3cccccccccccccccccccccc"),
            Tuple.Create(0x356ffa0L, "4c8bdc4883ec78488b0572898c084885"),
            Tuple.Create(0x36d79d0L, "40534883ec20488b01488d5970ff90d0"),
            Tuple.Create(0x36d7ac0L, "4c8bdc4883ec78488b0542d276084885"),
            Tuple.Create(0x374a230L, "48895c2418555657415641574883ec40"),
            Tuple.Create(0x38e3240L, "48895c24104889742418574883ec2033"),
            Tuple.Create(0x39050e0L, "4c8bdc4883ec78488b05ea0e55084885"),
            Tuple.Create(0x3c6e020L, "4885d20f84d4090000488bc455564154"),
            Tuple.Create(0x41829d0L, "48895c2420895424105556574883ec40"),
            Tuple.Create(0x4184590L, "40534883ec204c63c2b207e8f0f1ffff"),
            Tuple.Create(0x41866c0L, "48895c2408574883ec308bda488bf9e8"),
            Tuple.Create(0x4591600L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x4593120L, "48894c24085357415441554883ec3845"),
            Tuple.Create(0x46415a0L, "4883c128e9d7a4b2fccccccccccccccc"),
            Tuple.Create(0x4d417c0L, "48895c2408574883ec208bf9e89f6781"),
            Tuple.Create(0x518b4c0L, "48896c24184889742420574883ec2048"),
            Tuple.Create(0x4593110L, "0fb644242888442428e902000000cccc"),
            Tuple.Create(0x36daed0L, "40534883ec20488b194885db743ee8ed"),
            Tuple.Create(0x3cf5f1fL, "488b1deab723084883bba00200000075"),
            Tuple.Create(0x1306020L, "448b0d1dc7af0a4585c9744a488b050d"),
            Tuple.Create(0x13047f0L, "40534883ec20488bd9e8221800004885"),
            Tuple.Create(0x12facb0L, "48895c24088b81d800000033db4c8bd9"),
            Tuple.Create(0x12fae00L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x124ac94L, "48895c2468488974247048897c2450e8"),
            Tuple.Create(0x1247104L, "48895c2468488974247048897c2450e8"),
            Tuple.Create(0x33c1930L, "4c8bdc4883ec78488b05ca4da8084885"),
            Tuple.Create(0x51f6dc0L, "48895c2408574883ec30488bd9488954"),
            Tuple.Create(0x12af990L, "4055565741564883ec2844894108418b"),
            Tuple.Create(0x12af860L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x12aff30L, "48895c24084889742410574883ec3048"),
            Tuple.Create(0x12b0140L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x12ade80L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x46ef270L, "4053555741564883ec5880b9e8010000"),
            Tuple.Create(0x46f0d10L, "48894c240855564155488d6c24b94881"),
            Tuple.Create(0x461d470L, "4c8bdc5541564881ec88000000488b81"),
            Tuple.Create(0x461cfe0L, "4c8bdc5541564881ec88000000488b81"),
            Tuple.Create(0x46f17a0L, "40534883ec20488b8198000000488bd9"),
            Tuple.Create(0x41b3e30L, "4c8bc980fa010f859c0000008b818000"),
            Tuple.Create(0x41d6980L, "488bc44889581048897018574883ec70"),
            Tuple.Create(0x41b5ef0L, "48895c24105556574154415541564157"),
            Tuple.Create(0x41b69d6L, "498b06498bceff90880100004885c00f"),
            Tuple.Create(0x41b720bL, "33c0488945f848894500488945084889"),
            Tuple.Create(0x41b723cL, "4c8d45f8488d542430488bc8ffd3488d"),
            Tuple.Create(0x147ca80L, "40534883ec40488b0133d24c897c2420"),
            Tuple.Create(0x3602f60L, "4c8bdc4883ec78488b057aae83084885"),
            Tuple.Create(0x3605220L, "4c8bdc4883ec78488b05f29183084885"),
            Tuple.Create(0x360a430L, "4c8bdc4883ec78488b053a4283084885"),
            Tuple.Create(0x3617ea0L, "4c8bdc4883ec78488b056a6982084885"),
            Tuple.Create(0x363c930L, "4c8bdc4883ec78488b05323680084885"),
            Tuple.Create(0x3a82eb0L, "4c8bdc4883ec78488b05da303e084885"),
            Tuple.Create(0x3a82f60L, "4c8bdc4883ec78488b055a303e084885"),
            Tuple.Create(0x3b1e0d0L, "4883c1b0e927030000cccccccccccccc"),
            Tuple.Create(0x3b1eae0L, "4056574883ec4880b9b2010000010fb6"),
            Tuple.Create(0x3b41920L, "488bc44c8948204c8940184889501048"),
            Tuple.Create(0x3b44b50L, "488bc44c8948204c8940184889501048"),
            Tuple.Create(0x3b460d0L, "48895c24084488442418488954241055"),
            Tuple.Create(0x43ed09dL, "418b8638070000488d4c24484881c6f8"),
            Tuple.Create(0x43fdef0L, "4883ec2880b96404000000740b8b8160"),
            Tuple.Create(0x441f06dL, "488d05ccf86d0548898798030000488d"),
            Tuple.Create(0x441f8a0L, "8b81b8040000c3cccccccccccccccccc"),
            Tuple.Create(0x44544e1L, "8982500800008b8f200a0000ffc04983"),
            Tuple.Create(0x44705e0L, "48895c2420555657488dac24b0fcffff"),
            Tuple.Create(0x4471eb0L, "40555356574154415541564157488bec"),
            Tuple.Create(0x4472620L, "48895c2408574883ec20488bfa4c8bc1"),
            Tuple.Create(0x4760990L, "488bc441554883ec4080b98402000002"),
            Tuple.Create(0x48f1440L, "48895c24205556574881ecd000000048"),
            Tuple.Create(0x48f1640L, "48895c2418488974242055574156488d"),
            Tuple.Create(0x48f1b30L, "48895c2418574881ecc0000000488b05"),
            Tuple.Create(0x48f1cd0L, "40555357488d6c24b94881ecf0000000"),
            Tuple.Create(0x6c23b90L, "40564883ec20448b894c020000488bf1"),
            Tuple.Create(0x7a79270L, "4885d20f84a70200005553488d6c24b1"),
        };
        internal static readonly Tuple<long,long,long>[] RemainingOfflineSlots =
        {
            Tuple.Create(0x9c93c58L, 0L, 0x374e070L),
            Tuple.Create(0x9c93c58L, 616L, 0x53c16f0L),
            Tuple.Create(0x9c93c58L, 952L, 0x4593110L),
            Tuple.Create(0x9c0be38L, 712L, 0x46415a0L),
            Tuple.Create(0x9c0be38L, 720L, 0x17c41a0L),
            Tuple.Create(0x9c0be38L, 752L, 0x36d79d0L),
            Tuple.Create(0x91b02a0L, 0L, 0x12fb480L),
            Tuple.Create(0x91b02a0L, 8L, 0x1148c90L),
            Tuple.Create(0x91b02a0L, 16L, 0x53da180L),
            Tuple.Create(0x91b02a0L, 24L, 0x191c8c0L),
            Tuple.Create(0x91b02a0L, 768L, 0x12facb0L),
            Tuple.Create(0x91aff80L, 0L, 0x12fb640L),
            Tuple.Create(0x91aff80L, 8L, 0x1148c90L),
            Tuple.Create(0x91aff80L, 16L, 0x53da180L),
            Tuple.Create(0x91aff80L, 24L, 0x191c8c0L),
            Tuple.Create(0x91aff80L, 768L, 0x12fae00L),
            Tuple.Create(0x9d0da00L, 0L, 0x37ba0e0L),
            Tuple.Create(0x9d0da00L, 8L, 0x1148c90L),
            Tuple.Create(0x9d0da00L, 16L, 0x53da180L),
            Tuple.Create(0x9d0da00L, 24L, 0x191c8c0L),
            Tuple.Create(0x9d0da00L, 392L, 0x13a2260L),
            Tuple.Create(0x91f4128L, 0L, 0x14783c0L),
            Tuple.Create(0x91f4128L, 8L, 0x1148c90L),
            Tuple.Create(0x91f4128L, 16L, 0x53da180L),
            Tuple.Create(0x91f4128L, 24L, 0x147aba0L),
            Tuple.Create(0x91f4128L, 32L, 0x11620e0L),
            Tuple.Create(0x91f4128L, 40L, 0x53dfa80L),
            Tuple.Create(0x91f4128L, 48L, 0x53dfaa0L),
            Tuple.Create(0x91f4128L, 56L, 0x1148c90L),
            Tuple.Create(0x91f4128L, 64L, 0x1172150L),
            Tuple.Create(0x91f4128L, 72L, 0x7216150L),
            Tuple.Create(0x91f4128L, 80L, 0x1148c90L),
            Tuple.Create(0x91f4128L, 88L, 0x1148c90L),
            Tuple.Create(0x91f4128L, 1104L, 0x7237ab0L),
            Tuple.Create(0x9afe940L, 16L, 0x441f8a0L),
            Tuple.Create(0xa241df0L, 0L, 0x3a83b70L),
            Tuple.Create(0xa241df0L, 392L, 0x6c23b90L),
            Tuple.Create(0xa241df0L, 1360L, 0x48f1cd0L),
        };
        internal static readonly string[] RemainingOfflineModules =
        {
            "tools/launcher_name_display_bridge.js",
            "tools/launcher_wheel_bridge.js",
            "tools/launcher_weapon_paint_bridge.js",
            "tools/launcher_luna_bridge.js",
            "tools/launcher_monet_bridge.js",
            "tools/launcher_outpost_marker_bridge.js",
            "tools/launcher_period_rewards_bridge.js",
            "tools/launcher_rotation_shop_bridge.js",
            "tools/launcher_gameplay_observer.js",
        };
        internal const int RequiredCodeEntries = 341;
        internal const string FourUiProfileError = "四项界面修复原生码槽合同缺失、重复、顺序错误或不匹配。";
        internal const string FourUiGateError = "四项界面修复中央原生签名门与已审341前缀、203槽不一致。";
        internal const string FourUiCentralGateSha256 = "da74b2ab929becce6a4e09499c22871b4c755e46b40660f7322a9f679ccb16ec";
        internal sealed class FourUiProfile
        {
            internal readonly string Name; internal readonly Tuple<long,string>[] Codes; internal readonly Tuple<long,long,long>[] Slots;
            internal FourUiProfile(string name,Tuple<long,string>[] codes,Tuple<long,long,long>[] slots){Name=name;Codes=codes;Slots=slots;}
        }
        internal static readonly FourUiProfile[] FourUiProfiles =
        {
            new FourUiProfile("weapon_paint_preview_lookup",new Tuple<long,string>[] {
                Tuple.Create(0x497f060L,"405553564156488d6c24c14881ec8800"),
                Tuple.Create(0x497f165L,"e856b049ff4c8bf84885c074294863f7"),
            },null),
            new FourUiProfile("vault_exit",new Tuple<long,string>[] {
                Tuple.Create(0x4ed7d90L,"48896c2418574883ec20488ba9c00300"),
                Tuple.Create(0x4ed7f20L,"48896c2410488974241848897c242041"),
                Tuple.Create(0x4bbb950L,"48895c2408574883ec20488b01488bd9"),
                Tuple.Create(0x45771a0L,"48895c2408574883ec20448b812c0200"),
                Tuple.Create(0x6fc5960L,"48895c2408574883ec20488bd9e8ce43"),
                Tuple.Create(0x41799d0L,"48895c24084889742410574883ec308b"),
                Tuple.Create(0x4901280L,"40574883ec204883b95807000000488b"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0xa29c498L, 1360L, 0x4ed63b0L),
                Tuple.Create(0x9f5abd0L, 0L, 0x393b900L),
            }),
            new FourUiProfile("weapon_experience",new Tuple<long,string>[] {
                Tuple.Create(0x4617380L,"40534883ec40488b8188010000488bda"),
                Tuple.Create(0x45794d0L,"405641564883ec684c8bf2488bf1e8bd"),
                Tuple.Create(0x45794c0L,"e90b000000cccccccccccccccccccccc"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0x9c86d20L, 1576L, 0x45794c0L),
            }),
            new FourUiProfile("daily_challenge",new Tuple<long,string>[] {
                Tuple.Create(0x4544aa0L,"405541544881ec980000004c8be2488b"),
                Tuple.Create(0x4544e90L,"48895c242041564883ec304c8bf2488b"),
                Tuple.Create(0x45db8f0L,"40535641574881ecd0000000410fb6d8"),
                Tuple.Create(0x3d74220L,"48895c24084889742410574883ec2048"),
                Tuple.Create(0x46123e0L,"48895c2408574883ec20488bd9e89e32"),
                Tuple.Create(0x46124e0L,"48895c2408574883ec20488bd9e89e31"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0x9c7d280L, 760L, 0x4544aa0L),
                Tuple.Create(0x9c7d280L, 752L, 0x4544e60L),
                Tuple.Create(0x9cb3730L, 1016L, 0x45db8f0L),
            }),
            new FourUiProfile("weapon_f_preview_purchase",new Tuple<long,string>[] {
                Tuple.Create(0x497f8c0L,"48895c2418488974242055574156488d"),
                Tuple.Create(0x497f97bL,"e840a849ff4885c07434488b8e780700"),
            },null),
            new FourUiProfile("vault_additional",new Tuple<long,string>[] {
                Tuple.Create(0x4bbda20L,"48895c24184889742420574883ec2048"),
            },null),
            new FourUiProfile("daily_challenge_ui",new Tuple<long,string>[] {
                Tuple.Create(0x45dd400L,"488954241048894c2408555356415548"),
                Tuple.Create(0x45de060L,"488d91d000000048634a08488b0248c1"),
                Tuple.Create(0x3e19450L,"48895c241848896c2420574883ec2048"),
                Tuple.Create(0x4bbb950L,"48895c2408574883ec20488b01488bd9"),
                Tuple.Create(0x4994160L,"48895c2410574883ec20488bd94885c9"),
                Tuple.Create(0x4ba6890L,"40534883ec20488b018bdaff50104885"),
                Tuple.Create(0x4901280L,"40574883ec204883b95807000000488b"),
                Tuple.Create(0x45dcb90L,"4055535641564157488dac24e0feffff"),
                Tuple.Create(0x45ddf60L,"48895c2408574883ec20488bf9e81e77"),
                Tuple.Create(0x47ea6f0L,"40555357488bec4881ec80000000488b"),
                Tuple.Create(0x47eacd0L,"48895c2410574881ec80000000488b05"),
                Tuple.Create(0x41a6710L,"40574883ec20488d7978448bc285d27f"),
                Tuple.Create(0x41a67c0L,"48895c2408574883ec308bda488bf9e8"),
                Tuple.Create(0x41a6930L,"8b81e00000004c8bd13b810c01000074"),
                Tuple.Create(0x41a69a0L,"48895c24084889742410574883ec308b"),
                Tuple.Create(0x41a6b50L,"48895c2408574883ec208b81e0000000"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0x9e34350L, 0L, 0x38899d0L),
                Tuple.Create(0x9e34350L, 392L, 0x6c23b90L),
                Tuple.Create(0x9e34350L, 616L, 0x53c16f0L),
                Tuple.Create(0x9ef13a0L, 0L, 0x38f39a0L),
                Tuple.Create(0x9ef13a0L, 392L, 0x5363220L),
                Tuple.Create(0x9ef13a0L, 616L, 0x53c16f0L),
                Tuple.Create(0x9cb3730L, 0L, 0x3772c40L),
                Tuple.Create(0x9cb3730L, 392L, 0x5363220L),
                Tuple.Create(0x9cb3730L, 616L, 0x53c16f0L),
                Tuple.Create(0x9cb3730L, 992L, 0x45de060L),
            }),
            new FourUiProfile("outpost_explosion_marker",new Tuple<long,string>[] {
                Tuple.Create(0x36157d0L,"4c8bdc4883ec78488b050a9182084885"),
                Tuple.Create(0x3649670L,"4c8bdc4883ec78488b05326b7f084885"),
                Tuple.Create(0x3630b80L,"4c8bdc4883ec78488b0592e780084885"),
                Tuple.Create(0x448d630L,"4885d20f84c901000056574883ec3848"),
                Tuple.Create(0x448d670L,"4839380f84f10000004883c008483bc2"),
                Tuple.Create(0x448d739L,"8b86900100008987b804000048636b08"),
                Tuple.Create(0x448d76aL,"488bd6488d8f68040000e8674dcdfc48"),
                Tuple.Create(0x441af1cL,"c783b8040000ffffffff4088b3d80400"),
                Tuple.Create(0x441cabcL,"448b8eb80400004c8d055ebfc30441ff"),
                Tuple.Create(0x445aaf6L,"488bb1000a00004885f60f84ab000000"),
                Tuple.Create(0x4481f9aL,"488b9998000000488bf94885db0f84a8"),
            },null),
            new FourUiProfile("eta_schedule_bootstrap",new Tuple<long,string>[] {
                Tuple.Create(0x46ef8b0L,"40534883ec60488b056be00e074833c4"),
            },null),
            new FourUiProfile("vault_initial_result",new Tuple<long,string>[] {
                Tuple.Create(0x3750160L,"4c8bdc534883ec4033c049896b084989"),
                Tuple.Create(0x4599960L,"44884c2420448844241848894c240855"),
                Tuple.Create(0x4a16170L,"4c8944241848894c2408535556574154"),
                Tuple.Create(0x4a16bc0L,"4885c90f841503000048895424105641"),
                Tuple.Create(0x46124e0L,"48895c2408574883ec20488bd9e89e31"),
                Tuple.Create(0x4082480L,"48895c24084889742410574883ec2048"),
                Tuple.Create(0x6fa9d40L,"4883ec288b41084c8bc1c1e804a80175"),
            },null),
            new FourUiProfile("outpost_cached_marker",new Tuple<long,string>[] {
                Tuple.Create(0x4c13e60L,"4885d20f846f03000048895c24185648"),
                Tuple.Create(0x39d29a0L,"4c8bdc4883ec78488b05caca48084885"),
                Tuple.Create(0x36df9e0L,"4c8bdc4883ec78488b05eaf776084885"),
                Tuple.Create(0x3cd1ca0L,"40534883ec20e8452ccdff488bd84883"),
                Tuple.Create(0x5085cb0L,"4c8bdc498953104d8943184d894b2053"),
                Tuple.Create(0x4e7beb0L,"48895c240848896c2410488974241857"),
            },null),
        };

        internal const string PaintPreviewLookupProfileError = "染料预览列表原生签名缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] PaintPreviewLookupSignatures =
        {
            Tuple.Create(0x4951b30L, "4055535641564157488bec4883ec704c"),
            Tuple.Create(0x4951bf5L, "e8c6854cff4c8bf84885c074294863f7"),
        };
        internal const string CosmeticShopProfileError = "服装与染色商城原生签名缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] CosmeticShopSignatures =
        {
            Tuple.Create(0x4971120L, "4885d20f849d04000055564155488bec"),
            Tuple.Create(0x49715d0L, "4885d20f84990400005541564157488d"),
            Tuple.Create(0x49526c0L, "48895c2418488974242055574156488d"),
            Tuple.Create(0x41af230L, "48895c24184c894c2420555657415441"),
            Tuple.Create(0x41af70dL, "e85e40540084c00f859d000000488b06"),
            Tuple.Create(0x4971231L, "e8fadf83ff8b5dd8eb0c8bdf48897dd0"),
            Tuple.Create(0x4971690L, "e81b8a4aff4885c00f84a903000033c0"),
            Tuple.Create(0x495277bL, "e8407a4cff4885c07434488b8e780700"),
        };
        internal const string ShopSlotProfileError = "礼包栏位原生签名缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] ShopSlotSignatures =
        {
            Tuple.Create(0x4df8e70L, "40555741544156488d6c24e84881ec18"),
            Tuple.Create(0x4177580L, "48895c2408574883ec30488bb9180300"),
            Tuple.Create(0x4176d10L, "48895c241848897c242041564883ec30"),
            Tuple.Create(0x418ea30L, "8b81b00400004c8bd9440fb6d23b81dc"),
            Tuple.Create(0x17ba180L, "448b49044585c974448b0185c0783e3b"),
            Tuple.Create(0x41772f0L, "8b81980200004c8bc93b81c402000074"),
            Tuple.Create(0x4df9401L, "e87ae137ff84c00f84980000004883c3"),
            Tuple.Create(0x41775a2L, "e869f7ffffb203488bcf488bd8e87c74"),
            Tuple.Create(0x41775afL, "e87c740100394308488d4c24200f9cc3"),
        };
        // Exact30 source hashes pin the reviewed578 byte guards,341 required
        // plus10 optional entries and209 raw/203 unique slots; never count-only.
        internal static readonly Dictionary<string,string> ReviewedNativeModuleHashes = new Dictionary<string,string>(StringComparer.Ordinal)
        {
            { "tools/launcher_exception_observer.js", "05e760d2bee7aba63399065e80d508391be1d4ea2b2ab8f8c4bcd6e8daaed114" },
            { "tools/launcher_event_router.js", "0cb93b529d0eb1adfe60af2f4f6b23a027873c431d6966a92c89c490a4f0df26" },
            { "tools/launcher_bridge.js", "fc4cc099349410fcee3e17f8da4dd64c25aa7bf66fe3891ce5e0f63b5502ac7b" },
            { "tools/launcher_name_display_bridge.js", "cc4cd35fea3c14c6820072b53a5f04eab6f89a0c60bc95d4b2983452acb64983" },
            { "tools/launcher_title_creation_bridge.js", "e1725dcfc012a17dfe2a2de96874f81b8b70ccfafdcb2b41749516dc6d091905" },
            { "tools/launcher_progress_bridge.js", "6c1af118095d703b69e9e1226460eee2d3045de8c3b823255fb43cbcf56a0473" },
            { "tools/launcher_selection_bridge.js", "636d575975e12f3782279296adbcb5d5fbdf7e1593528b2844d0e03afadc68d3" },
            { "tools/launcher_inventory_bridge.js", "21e6a1910d15a18766bc181503ac6fc54451bf4d3eafe4ad89899ee9bbf8d40a" },
            { "tools/launcher_wheel_bridge.js", "5ea049f8aa95ed530cc96daeea913150ae25d87155e111f2d5bc7873018626ae" },
            { "tools/launcher_boundary_bridge.js", "ea29e5600f205b0d6eb100629b90ebf626cbe609c9898c57bec0254cf0a6c899" },
            { "tools/launcher_mission_bridge.js", "9e002724a0429c5cf7025141e4706e87b24117190f9c9de66960e73654b07f62" },
            { "tools/launcher_outpost_marker_bridge.js", "a0ac22eff66b363c0199737807e7a1cc01ad541ce410f5ca0b50a38b1af58e41" },
            { "tools/launcher_fortress_bridge.js", "ae858c4eca7bbb73cd94d9e3bf26914bad78e607018117aa2075d5168d6346a7" },
            { "tools/launcher_fortress_core_bridge.js", "955adf228d995a81e648fa525558815e24160e9f4e0105266fbc75c5620c1dea" },
            { "tools/launcher_field_boss_bridge.js", "9f8da2b430283c2b472669d781d31198e5a9605e383c108aff1153243bd01230" },
            { "tools/launcher_wallcrasher_mode_bridge.js", "9928cca953370ebaf5e26f130b438e406fdff3dbdff833b21f3bd33de8e2f5e6" },
            { "tools/launcher_field_loot_bridge.js", "f147289cdf7546a58a9a351e219d140cdb3b42ea64ff590cf24a39bc6db783d0" },
            { "tools/launcher_gameplay_observer.js", "85c710bab2db266d0cc9d567c946533d3e0114687a562a3a75a1670ab090e1ba" },
            { "tools/launcher_instance_bridge.js", "b1a0102f07dfea458a80bd2a7e2808a4adcd2cb6f40ecd39131455d1aa5dc74e" },
            { "tools/launcher_instance_query_bridge.js", "8c04c64c3ef3c258ccec0b3898bb25ce892ec2c4c8600e2d57092d87dd8053c8" },
            { "tools/launcher_session_bridge.js", "29e0865d6fd7efd270f5a2ce03fbaadc05fd59975d94efc0931c45da7ce4bc6b" },
            { "tools/launcher_period_rewards_bridge.js", "f2fdf90f604a78fb197c2bced247816137ca297d11f2ab77d6a36e0c9fafa2e7" },
            { "tools/launcher_difficulty_bridge.js", "f0c92f7cb727e00514b92249228f3b11bfe60704559ff6094707cbafe4931070" },
            { "tools/launcher_monet_bridge.js", "24e255dc5bfb204fe5581bf7cb74fe0996972b4ebc67e67afb0125c6940dfcc5" },
            { "tools/launcher_luna_bridge.js", "ddd1a70140693935fa0d9fe568882d6e550de414c6b6ac6c141f767ef3c9ac72" },
            { "tools/launcher_weapon_paint_bridge.js", "cd942f82a4c97552ff070538bd069150d103baaaaf07be624f316b686a2557b8" },
            { "tools/launcher_void_vessel_bridge.js", "aa0a3fcd07df1c9b07cca61850f281f8c2942f1759d3be28eda523763c12c5c3" },
            { "tools/launcher_shop_bridge.js", "0c49d11f992a008967f88dd14fc66d2bcd95a6d38f9ec9b1e192550f574ea853" },
            { "tools/launcher_rotation_shop_bridge.js", "700bb145b188bc942f257306f664ef37d4fddc48afdebb1b15e7103cbd6310a2" },
            { "tools/launcher_world_observer.js", "011def4bfc64a1d73a69ca10f3fb4ac6542f305472f8c088c6eda593ff4f4803" },
        };
        internal static readonly string[] ReviewedDisabledNativeModules =
        {
            "tools/launcher_content_calendar_bridge.js",
            "tools/launcher_creation_trace.js",
            "tools/launcher_initialization_observer.js",
            "tools/launcher_luna_observer.js",
            "tools/launcher_multiplayer_matching_bridge.js",
            "tools/launcher_multiplayer_profile_bridge.js",
            "tools/launcher_multiplayer_room_bridge.js",
            "tools/launcher_multiplayer_social_bridge.js",
            "tools/launcher_zz_diag.js",
            "tools/launcher_zz_ints.js",
        };
        internal static void ValidateReviewedNativeModules(Dictionary<string,object> native)
        {
            object[] rows=UpdateTrust.Array(native,"enabled_modules");
            if(rows.Length!=ReviewedNativeModules.Length)throw new InvalidDataException(NativeModuleProfileError);
            for(int i=0;i<rows.Length;i++)
            {
                var row=UpdateTrust.Object(rows[i]);string relative=UpdateTrust.Text(row,"relative");string expected;
                if(relative!=ReviewedNativeModules[i]||!ReviewedNativeModuleHashes.TryGetValue(relative,out expected)
                    ||UpdateTrust.Text(row,"sha256")!=expected)throw new InvalidDataException(NativeModuleProfileError);
            }
            var disabled=UpdateTrust.Array(native,"disabled_modules").Select(x=>x as string).ToArray();
            var order=UpdateTrust.Array(native,"load_order").Select(x=>x as string).ToArray();
            if(!disabled.SequenceEqual(ReviewedDisabledNativeModules,StringComparer.Ordinal)
                ||!order.SequenceEqual(ReviewedNativeModules,StringComparer.Ordinal))throw new InvalidDataException(NativeModuleProfileError);
        }
        static readonly string[] Required = { "app/bin/GPW.Client.exe", "app/bin/GPW.Client.exe.config", "updater/TFD.Updater.exe",
            "offline_entry.py", "legacy_import.py", "client_state.py", "test_profile_copy.py", "adapter/python_desktop_adapter.py", "backend/source-manifest.json",
            "backend/world_compat_785335.py", "backend/assets/native-entry-manifest-785335.json" };
        internal static int Main(string[] args)
        {
            try
            {
                if (args.Length != 8 || args[0] != "--candidate" || args[2] != "--input" || args[4] != "--key" || args[6] != "--out")
                    throw new InvalidDataException("用法：TFD.Publish --candidate <干净独立程序候选> --input <发布输入JSON> --key <外部私钥XML> --out <新输出目录>");
                Generate(args[1], args[3], args[5], args[7]); Console.WriteLine("已生成并回读验证；未上传或发布。"); return 0;
            }
            catch (Exception error) { Console.Error.WriteLine(error.Message); return 2; }
        }
        static bool Within(string path, string root)
        { return path.Equals(root, StringComparison.OrdinalIgnoreCase) || path.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase); }
        static string Absolute(string path)
        {
            if (!Regex.IsMatch(path ?? "", @"^[A-Za-z]:[\\/]")) throw new InvalidDataException("需要明确的本机绝对路径。");
            return UpdatePaths.Root(path);
        }
        static Dictionary<string, object> ReadObject(string path)
        {
            UpdatePaths.NoLinks(path);
            if (new FileInfo(path).Length > UpdateTrust.EnvelopeLimit) throw new InvalidDataException("发布输入或组件清单过大。");
            return UpdateTrust.Object(UpdateTrust.Json.DeserializeObject(File.ReadAllText(path, new UTF8Encoding(false, true))));
        }
        static void RejectStateTree(string path)
        {
            if (!Directory.Exists(path)) return;
            UpdatePaths.NoLinks(path);
            // Stop on the first file. No data/log/cache contents are read.
            foreach (string child in Directory.EnumerateFileSystemEntries(path))
            {
                UpdatePaths.NoLinks(child);
                if (File.Exists(child)) throw new InvalidDataException("发布输入必须是干净程序候选；个人数据、日志或缓存仍在目录中。");
                RejectStateTree(child);
            }
        }
        static void CleanCandidate(string candidate)
        {
            foreach (string name in new[] { "data", "logs", "cache", "caches", "licensing", "profile", "saves", "accounts" }) RejectStateTree(UpdatePaths.Child(candidate, name));
            foreach (string name in new[] { "runtime.local.xml", "runtime.local.xml.bak", "update.local.xml", "update.local.xml.bak" })
                if (File.Exists(UpdatePaths.Child(candidate, "config/" + name))) throw new InvalidDataException("候选仍含本机配置，不能发布。");
            // Public config templates may remain in the clean source, but ProgramPath
            // forbids every config/ entry from the signed update payload.
        }
        static byte[] Bytes(object value) { return new UTF8Encoding(false).GetBytes(UpdateTrust.Json.Serialize(value)); }
        static string Hash(byte[] bytes) { using (var sha = SHA256.Create()) return UpdatePaths.Hex(sha.ComputeHash(bytes)); }
        static string StreamHash(Stream input) { input.Position = 0; using (var sha = SHA256.Create()) return UpdatePaths.Hex(sha.ComputeHash(input)); }
        sealed class IssuedArchive : IDisposable
        {
            readonly FileStream file;
            readonly ZipArchive archive;
            readonly Dictionary<string,ZipArchiveEntry> members=new Dictionary<string,ZipArchiveEntry>(StringComparer.OrdinalIgnoreCase);
            readonly Dictionary<string,Tuple<long,string>> declared=new Dictionary<string,Tuple<long,string>>(StringComparer.OrdinalIgnoreCase);
            internal readonly string Sha256;
            internal IssuedArchive(Dictionary<string,object> spec,string candidate,string output)
            {
                string path=Absolute(UpdateTrust.Text(spec,"path")),root=UpdateTrust.Text(spec,"root");Sha256=UpdateTrust.Text(spec,"sha256");
                if(Within(path,candidate)||Within(path,output)||!UpdatePaths.IsHash(Sha256)||!root.EndsWith("/",StringComparison.Ordinal))throw new InvalidDataException("基础发行ZIP须为外部固定干净归档。");
                UpdatePaths.Relative(root.Substring(0,root.Length-1));
                file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);
                try
                {
                    if(file.Length!=UpdateTrust.Number(spec,"size")||StreamHash(file)!=Sha256)throw new InvalidDataException("基础发行ZIP身份不一致。");
                    file.Position=0;archive=new ZipArchive(file,ZipArchiveMode.Read,true);var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    foreach(var entry in archive.Entries)
                    {
                        if(!entry.FullName.StartsWith(root,StringComparison.Ordinal))throw new InvalidDataException("基础发行ZIP根目录不一致。");
                        string relative=entry.FullName.Substring(root.Length);if(relative.Length==0&&entry.FullName.EndsWith("/",StringComparison.Ordinal))continue;
                        bool directory=relative.EndsWith("/",StringComparison.Ordinal);UpdatePaths.Relative(directory?relative.TrimEnd('/'):relative);
                        if(!seen.Add(relative)||((int)((uint)entry.ExternalAttributes>>16)&0xF000)==0xA000||(entry.ExternalAttributes&(int)FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("基础发行ZIP含重复或链接成员。");
                        if(directory)continue;
                        string low=relative.ToLowerInvariant();string[] parts=low.Split('/');string name=parts[parts.Length-1];
                        if(low.StartsWith("data/",StringComparison.Ordinal)||parts.Any(p=>new[]{"logs","cache","caches","__pycache__","licensing","saves","sessions","profiles","savegames"}.Contains(p))
                            ||low.EndsWith("-wal",StringComparison.Ordinal)||low.EndsWith("-shm",StringComparison.Ordinal)||new[]{".sav",".bak",".lock",".dmp",".pyc"}.Contains(Path.GetExtension(low))
                            ||new[]{"runtime.local.xml","update.local.xml","local-session.json","local-device.json","launcher-settings.json","world-profile-773919.json","world-profile-782063.json","world-profile-785335.json","migration-receipt.json","launcher-accounts.sqlite3","characters.sqlite3","accounts.sqlite3","m1-win64-shipping.exe"}.Contains(name)
                            ||(new[]{".sqlite3",".sqlite",".db"}.Contains(Path.GetExtension(low))&&relative!="backend/evidence/client-update-20261117/content-catalog.sqlite3"))throw new InvalidDataException("基础发行ZIP含个人数据或非内容数据库。");
                        members.Add(relative,entry);
                    }
                    ZipArchiveEntry manifest;if(!members.TryGetValue("发行清单.json",out manifest)||manifest.Length>8*1024*1024)throw new InvalidDataException("基础发行ZIP缺少发行清单。");
                    byte[] raw;using(var stream=manifest.Open())using(var bytes=new MemoryStream()){stream.CopyTo(bytes);raw=bytes.ToArray();}
                    if(Hash(raw)!=UpdateTrust.Text(spec,"manifest_sha256"))throw new InvalidDataException("基础发行清单身份不一致。");
                    var json=new System.Web.Script.Serialization.JavaScriptSerializer{MaxJsonLength=8*1024*1024};var record=UpdateTrust.Object(json.DeserializeObject(Encoding.UTF8.GetString(raw)));
                    foreach(object item in UpdateTrust.Array(record,"files"))
                    {
                        var row=UpdateTrust.Object(item);string name=UpdateTrust.Text(row,"path");UpdatePaths.Relative(name);
                        string sha=UpdateTrust.Text(row,"sha256");long size=UpdateTrust.Number(row,"bytes");ZipArchiveEntry entry;
                        if(declared.ContainsKey(name)||!UpdatePaths.IsHash(sha)||!members.TryGetValue(name,out entry)||entry.Length!=size)throw new InvalidDataException("基础发行清单与ZIP成员不一致。");
                        declared.Add(name,Tuple.Create(size,sha));
                    }
                    if(members.Keys.Any(x=>x!="发行清单.json"&&!declared.ContainsKey(x)))throw new InvalidDataException("基础发行ZIP含未登记文件。");
                }
                catch{if(archive!=null)archive.Dispose();file.Dispose();throw;}
            }
            internal Stream Open(UpdateFile program)
            {
                Tuple<long,string> row;
                if(!declared.TryGetValue(program.Path,out row)||row.Item1!=program.Size||row.Item2!=program.Sha256)throw new InvalidDataException("程序成员未由固定基础发行清单提供。");
                return members[program.Path].Open();
            }
            public void Dispose(){archive.Dispose();file.Dispose();}
        }
        internal static string SourceIdentity(IEnumerable<KeyValuePair<string, string>> entries)
        {
            var pairs = entries.OrderBy(x => x.Key, StringComparer.Ordinal).Select(x => new[] { x.Key, x.Value }).ToArray();
            return Hash(Bytes(pairs));
        }
        internal static void ValidateFourUiProfiles(Dictionary<string,object> contract)
        {
            foreach(var profile in FourUiProfiles)
            {
                try
                {
                    if(UpdateTrust.Number(contract,"required_"+profile.Name+"_code_entries")!=profile.Codes.Length)throw new InvalidDataException();
                    var codes=UpdateTrust.Array(contract,profile.Name+"_entry_signatures");
                    if(codes.Length!=profile.Codes.Length)throw new InvalidDataException();
                    for(int i=0;i<codes.Length;i++)
                    {
                        var row=UpdateTrust.Object(codes[i]);var expected=profile.Codes[i];
                        if(UpdateTrust.Number(row,"rva")!=expected.Item1||UpdateTrust.Text(row,"prefix16")!=expected.Item2)throw new InvalidDataException();
                    }
                    if(profile.Slots==null)
                    {
                        if(contract.ContainsKey(profile.Name+"_vtable_slots")||contract.ContainsKey("required_"+profile.Name+"_vtable_slots"))throw new InvalidDataException();
                    }
                    else
                    {
                        if(UpdateTrust.Number(contract,"required_"+profile.Name+"_vtable_slots")!=profile.Slots.Length)throw new InvalidDataException();
                        var slots=UpdateTrust.Array(contract,profile.Name+"_vtable_slots");
                        if(slots.Length!=profile.Slots.Length)throw new InvalidDataException();
                        for(int i=0;i<slots.Length;i++)
                        {
                            var row=slots[i] as object[];var expected=profile.Slots[i];
                            if(row==null||row.Length!=3)throw new InvalidDataException();
                            var values=row.Select(x=>{if(!(x is int||x is long))throw new InvalidDataException();return Convert.ToInt64(x);}).ToArray();
                            if(values[0]!=expected.Item1||values[1]!=expected.Item2||values[2]!=expected.Item3)throw new InvalidDataException();
                        }
                    }
                }
                catch(InvalidDataException){throw new InvalidDataException(FourUiProfileError);}
            }
        }
        static void ValidateFourUiGate(string candidate)
        {
            string text=File.ReadAllText(UpdatePaths.Child(candidate,"backend/tools/launcher_bridge.js"),new UTF8Encoding(false,true)).Replace("\r\n","\n").Replace("\r","\n");
            int end=text.IndexOf("})();",StringComparison.Ordinal);
            if(end<0||Hash(Encoding.UTF8.GetBytes(text.Substring(0,end+5)))!=FourUiCentralGateSha256)throw new InvalidDataException(FourUiGateError);
        }
        static void Cohort(string candidate, Dictionary<string, object> input, Dictionary<string, UpdateFile> files)
        {
            if (files.ContainsKey("README.md")) throw new InvalidDataException("README 是本机说明文件，不能纳入程序更新清单。请从 program_files 移除，避免旧更新器阻断跨版本升级。");
            foreach (string name in Required) if (!files.ContainsKey(name)) throw new InvalidDataException("完整程序候选缺少必要成员：" + name);
            foreach(string name in new[]{"app/bin/GPW.Client.exe","updater/TFD.Updater.exe"})
            {
                string path=UpdatePaths.Child(candidate,name);
                try
                {
                    // PE/CLR metadata only; no assembly is loaded for execution.
                    if(AssemblyName.GetAssemblyName(path).Version.ToString()!=ReleaseIdentity.AssemblyVersion || FileVersionInfo.GetVersionInfo(path).FileVersion!=ReleaseIdentity.FileVersion)
                        throw new InvalidDataException("桌面/更新器版本与统一版本登记不一致。");
                }
                catch(BadImageFormatException error){throw new InvalidDataException("桌面/更新器缺少可核验的程序版本。",error);}
            }
            string sourcePath = UpdatePaths.Child(candidate, "backend/source-manifest.json");
            if (files["backend/source-manifest.json"].Sha256 != UpdateTrust.Text(input, "source_manifest_sha256")) throw new InvalidDataException("源码锁摘要与发布输入不一致。");
            var source = ReadObject(sourcePath); var seen = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (UpdateTrust.Text(source, "target_client_sha256") != ReleaseIdentity.ClientSha256) throw new InvalidDataException("源码锁客户端身份不匹配。");
            object[] roster = UpdateTrust.Array(source, "files");
            if (roster.Length != 305 || UpdateTrust.Number(input, "source_roster_count") != 305) throw new InvalidDataException("此版本要求完整305项源码锁。");
            foreach (object raw in roster)
            {
                var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row, "relative"), sha = UpdateTrust.Text(row, "sha256");
                string path = "backend/" + UpdatePaths.Relative(relative); UpdatePaths.ProgramPath(path);
                if (seen.ContainsKey(relative) || !UpdatePaths.IsHash(sha) || !files.ContainsKey(path) || files[path].Sha256 != sha) throw new InvalidDataException("源码成员缺失、重复或混入另一候选。");
                seen.Add(relative, sha);
            }
            string identity = SourceIdentity(seen);
            if (identity != UpdateTrust.Text(source, "final_source_identity_sha256") || identity != UpdateTrust.Text(input, "source_identity_sha256")) throw new InvalidDataException("完整源码身份与305项成员不一致。");
            foreach (string path in files.Keys.Where(x => x.StartsWith("backend/", StringComparison.Ordinal)))
                if (path != "backend/source-manifest.json" && !seen.ContainsKey(path.Substring(8))) throw new InvalidDataException("程序清单包含源码锁之外的后台成员。");
            string adapter = File.ReadAllText(UpdatePaths.Child(candidate, "adapter/python_desktop_adapter.py"), Encoding.UTF8);
            var ids = Regex.Matches(adapter, @"^SOURCE_ID\s*=\s*['" + "\"" + @"]([0-9a-f]{64})['" + "\"" + @"]\s*$", RegexOptions.Multiline);
            if (ids.Count != 1 || ids[0].Groups[1].Value != identity) throw new InvalidDataException("适配器与完整源码身份不一致。");
            if (files["legacy_import.py"].Sha256 != LegacyImportSha) throw new InvalidDataException("当前发布必须保留已核选择导入及WAL一致性备份实现。");
            ValidateNativeCohort(candidate,seen);
        }
        internal static void ValidateNativeCohort(string candidate, Dictionary<string,string> seen)
        {
            var native = ReadObject(UpdatePaths.Child(candidate, "backend/assets/native-entry-manifest-785335.json"));
            ValidateReviewedNativeModules(native);
            var signatureContract = UpdateTrust.Object(native["signature_contract"]);
            if (UpdateTrust.Text(native, "target_client_sha256") != ReleaseIdentity.ClientSha256
                || UpdateTrust.Number(native,"target_client_revision") != 785335
                || !(native["offset_overrides_allowed"] is bool) || (bool)native["offset_overrides_allowed"]
                || UpdateTrust.Text(native, "scope") != NativeScope
                || UpdateTrust.Array(native, "enabled_modules").Length != ReviewedNativeModules.Length
                || UpdateTrust.Number(signatureContract, "required_code_entries") != RequiredCodeEntries
                || UpdateTrust.Number(signatureContract, "required_field_boss_scheduler_vtable_slots") != 4
                || UpdateTrust.Number(signatureContract, "required_shop_caller_entries") != 3
                || UpdateTrust.Number(signatureContract, "required_shop_predicates") != 2
                || UpdateTrust.Number(signatureContract, "required_wallcrasher_mode_code_entries") != 2)
                throw new InvalidDataException(NativeScopeError);
            var modeSignatures = new Dictionary<string, string>(StringComparer.Ordinal)
            {
                { "0x45b0166", "488d55c0488bcee87edaffff41c68588" },
                { "0x7abf3b0", "48894c24085355565741574883ec3048" }
            };
            object[] modeEntries = UpdateTrust.Array(signatureContract, "wallcrasher_mode_entry_signatures");
            if (modeEntries.Length != modeSignatures.Count) throw new InvalidDataException("破墙者模式缺少两项已核原生入口签名。");
            foreach (object raw in modeEntries)
            {
                var entry = UpdateTrust.Object(raw); string rva = UpdateTrust.Text(entry, "rva"), expected;
                if (!modeSignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(entry, "prefix16") != expected)
                    throw new InvalidDataException("破墙者模式原生入口签名缺失、重复或不匹配。");
                modeSignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_activity_query_code_entries")
                || !signatureContract.ContainsKey("activity_query_entry_signatures")
                || UpdateTrust.Number(signatureContract, "required_activity_query_code_entries") != 10)
                throw new InvalidDataException(ActivityQueryProfileError);
            var activitySignatures = new Dictionary<long, string>(ActivityQuerySignatures);
            object[] activityEntries = UpdateTrust.Array(signatureContract, "activity_query_entry_signatures");
            if (activityEntries.Length != activitySignatures.Count) throw new InvalidDataException(ActivityQueryProfileError);
            foreach (object raw in activityEntries)
            {
                var entry = UpdateTrust.Object(raw); long rva = UpdateTrust.Number(entry, "rva"); string expected;
                if (!activitySignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(entry, "prefix16") != expected)
                    throw new InvalidDataException(ActivityQueryProfileError);
                activitySignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_activity_service_vtable_slots")
                || !signatureContract.ContainsKey("activity_service_vtable_slots")
                || UpdateTrust.Number(signatureContract, "required_activity_service_vtable_slots") != 16)
                throw new InvalidDataException(ActivityServiceProfileError);
            var activitySlots = new HashSet<Tuple<long, long, long>>(ActivityServiceSlots);
            object[] slotEntries = UpdateTrust.Array(signatureContract, "activity_service_vtable_slots");
            if (slotEntries.Length != activitySlots.Count) throw new InvalidDataException(ActivityServiceProfileError);
            foreach (object raw in slotEntries)
            {
                var entry = UpdateTrust.Object(raw);
                var slot = Tuple.Create(UpdateTrust.Number(entry, "vtable_rva"), UpdateTrust.Number(entry, "offset"), UpdateTrust.Number(entry, "target_rva"));
                if (!activitySlots.Remove(slot)) throw new InvalidDataException(ActivityServiceProfileError);
            }
            if (!signatureContract.ContainsKey("required_endgame_code_entries")
                || !signatureContract.ContainsKey("endgame_entry_signatures")
                || UpdateTrust.Number(signatureContract, "required_endgame_code_entries") != 20)
                throw new InvalidDataException(EndgameQueryProfileError);
            var endgameSignatures = new Dictionary<long, string>(EndgameSignatures);
            object[] endgameEntries = UpdateTrust.Array(signatureContract, "endgame_entry_signatures");
            if (endgameEntries.Length != endgameSignatures.Count) throw new InvalidDataException(EndgameQueryProfileError);
            foreach (object raw in endgameEntries)
            {
                var entry = UpdateTrust.Object(raw); long rva = UpdateTrust.Number(entry, "rva"); string expected;
                if (!endgameSignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(entry, "prefix16") != expected)
                    throw new InvalidDataException(EndgameQueryProfileError);
                endgameSignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_endgame_vtable_slots")
                || !signatureContract.ContainsKey("endgame_vtable_slots")
                || UpdateTrust.Number(signatureContract, "required_endgame_vtable_slots") != 20)
                throw new InvalidDataException(EndgameServiceProfileError);
            var endgameSlots = new HashSet<Tuple<long, long, long>>(EndgameSlots);
            object[] endgameSlotEntries = UpdateTrust.Array(signatureContract, "endgame_vtable_slots");
            if (endgameSlotEntries.Length != endgameSlots.Count) throw new InvalidDataException(EndgameServiceProfileError);
            foreach (object raw in endgameSlotEntries)
            {
                var entry = UpdateTrust.Object(raw);
                var slot = Tuple.Create(UpdateTrust.Number(entry, "vtable_rva"), UpdateTrust.Number(entry, "offset"), UpdateTrust.Number(entry, "target_rva"));
                if (!endgameSlots.Remove(slot)) throw new InvalidDataException(EndgameServiceProfileError);
            }
            if (!signatureContract.ContainsKey("required_erosion_relogin_code_entries") || !signatureContract.ContainsKey("erosion_relogin_entry_signatures")
                || UpdateTrust.Number(signatureContract, "required_erosion_relogin_code_entries") != 12)
                throw new InvalidDataException(ErosionReloginProfileError);
            var reloginSignatures = new Dictionary<long, string>(ErosionReloginSignatures);
            object[] reloginEntries = UpdateTrust.Array(signatureContract, "erosion_relogin_entry_signatures");
            if (reloginEntries.Length != reloginSignatures.Count) throw new InvalidDataException(ErosionReloginProfileError);
            foreach (object raw in reloginEntries)
            {
                var row = UpdateTrust.Object(raw); long rva = UpdateTrust.Number(row, "rva"); string expected;
                if (!reloginSignatures.TryGetValue(rva, out expected) || UpdateTrust.Text(row, "prefix16") != expected)
                    throw new InvalidDataException(ErosionReloginProfileError);
                reloginSignatures.Remove(rva);
            }
            if (!signatureContract.ContainsKey("required_erosion_relogin_vtable_slots") || !signatureContract.ContainsKey("erosion_relogin_vtable_slots")
                || UpdateTrust.Number(signatureContract, "required_erosion_relogin_vtable_slots") != 2)
                throw new InvalidDataException(ErosionReloginSlotError);
            var reloginSlots = new HashSet<Tuple<long, long, long>>(ErosionReloginSlots);
            object[] reloginSlotEntries = UpdateTrust.Array(signatureContract, "erosion_relogin_vtable_slots");
            if (reloginSlotEntries.Length != reloginSlots.Count) throw new InvalidDataException(ErosionReloginSlotError);
            foreach (object raw in reloginSlotEntries)
            {
                var row = UpdateTrust.Object(raw);
                if (!reloginSlots.Remove(Tuple.Create(UpdateTrust.Number(row, "vtable_rva"), UpdateTrust.Number(row, "offset"), UpdateTrust.Number(row, "target_rva"))))
                    throw new InvalidDataException(ErosionReloginSlotError);
            }
            if (!signatureContract.ContainsKey("required_three_chain_code_entries") || !signatureContract.ContainsKey("three_chain_entry_signatures")
                || UpdateTrust.Number(signatureContract,"required_three_chain_code_entries") != ThreeChainSignatures.Length)
                throw new InvalidDataException(ThreeChainProfileError);
            object[] threeChainEntries=UpdateTrust.Array(signatureContract,"three_chain_entry_signatures");
            if(threeChainEntries.Length!=ThreeChainSignatures.Length)throw new InvalidDataException(ThreeChainProfileError);
            for(int i=0;i<ThreeChainSignatures.Length;i++)
            {
                var row=UpdateTrust.Object(threeChainEntries[i]);var expected=ThreeChainSignatures[i];
                if(UpdateTrust.Number(row,"rva")!=expected.Item1 || UpdateTrust.Text(row,"prefix16")!=expected.Item2)
                    throw new InvalidDataException(ThreeChainProfileError);
            }
            if (!signatureContract.ContainsKey("required_three_chain_vtable_slots") || !signatureContract.ContainsKey("three_chain_vtable_slots")
                || UpdateTrust.Number(signatureContract,"required_three_chain_vtable_slots") != ThreeChainSlots.Length)
                throw new InvalidDataException(ThreeChainSlotError);
            object[] threeChainSlots=UpdateTrust.Array(signatureContract,"three_chain_vtable_slots");
            if(threeChainSlots.Length!=ThreeChainSlots.Length)throw new InvalidDataException(ThreeChainSlotError);
            for(int i=0;i<ThreeChainSlots.Length;i++)
            {
                var row=UpdateTrust.Object(threeChainSlots[i]);var expected=ThreeChainSlots[i];
                if(UpdateTrust.Number(row,"vtable_rva")!=expected.Item1 || UpdateTrust.Number(row,"offset")!=expected.Item2
                    || UpdateTrust.Number(row,"target_rva")!=expected.Item3)throw new InvalidDataException(ThreeChainSlotError);
            }
            if (!signatureContract.ContainsKey("required_shop_slot_code_entries") || !signatureContract.ContainsKey("shop_slot_entry_signatures")
                || UpdateTrust.Number(signatureContract,"required_shop_slot_code_entries") != ShopSlotSignatures.Length
                || signatureContract.ContainsKey("required_shop_slot_vtable_slots") || signatureContract.ContainsKey("shop_slot_vtable_slots"))
                throw new InvalidDataException(ShopSlotProfileError);
            object[] shopSlotEntries=UpdateTrust.Array(signatureContract,"shop_slot_entry_signatures");
            if(shopSlotEntries.Length!=ShopSlotSignatures.Length)throw new InvalidDataException(ShopSlotProfileError);
            for(int i=0;i<ShopSlotSignatures.Length;i++)
            {
                var row=UpdateTrust.Object(shopSlotEntries[i]);var expected=ShopSlotSignatures[i];
                if(UpdateTrust.Number(row,"rva")!=expected.Item1 || UpdateTrust.Text(row,"prefix16")!=expected.Item2)
                    throw new InvalidDataException(ShopSlotProfileError);
            }
            if (!signatureContract.ContainsKey("required_remaining_offline_code_entries") || !signatureContract.ContainsKey("remaining_offline_entry_signatures")
                || UpdateTrust.Number(signatureContract,"required_remaining_offline_code_entries") != RemainingOfflineSignatures.Length)
                throw new InvalidDataException(RemainingOfflineProfileError);
            object[] remainingEntries=UpdateTrust.Array(signatureContract,"remaining_offline_entry_signatures");
            if(remainingEntries.Length!=RemainingOfflineSignatures.Length)throw new InvalidDataException(RemainingOfflineProfileError);
            for(int i=0;i<RemainingOfflineSignatures.Length;i++)
            {
                var row=UpdateTrust.Object(remainingEntries[i]);var expected=RemainingOfflineSignatures[i];
                if(UpdateTrust.Number(row,"rva")!=expected.Item1 || UpdateTrust.Text(row,"prefix16")!=expected.Item2)
                    throw new InvalidDataException(RemainingOfflineProfileError);
            }
            if (!signatureContract.ContainsKey("required_remaining_offline_vtable_slots") || !signatureContract.ContainsKey("remaining_offline_vtable_slots")
                || UpdateTrust.Number(signatureContract,"required_remaining_offline_vtable_slots") != RemainingOfflineSlots.Length)
                throw new InvalidDataException(RemainingOfflineSlotError);
            object[] remainingSlots=UpdateTrust.Array(signatureContract,"remaining_offline_vtable_slots");
            if(remainingSlots.Length!=RemainingOfflineSlots.Length)throw new InvalidDataException(RemainingOfflineSlotError);
            for(int i=0;i<RemainingOfflineSlots.Length;i++)
            {
                var row=UpdateTrust.Object(remainingSlots[i]);var expected=RemainingOfflineSlots[i];
                if(UpdateTrust.Number(row,"vtable_rva")!=expected.Item1 || UpdateTrust.Number(row,"offset")!=expected.Item2
                    || UpdateTrust.Number(row,"target_rva")!=expected.Item3)throw new InvalidDataException(RemainingOfflineSlotError);
            }
            if (!signatureContract.ContainsKey("required_cosmetic_shop_code_entries") || !signatureContract.ContainsKey("cosmetic_shop_entry_signatures")
                || UpdateTrust.Number(signatureContract,"required_cosmetic_shop_code_entries") != CosmeticShopSignatures.Length
                || signatureContract.ContainsKey("required_cosmetic_shop_vtable_slots") || signatureContract.ContainsKey("cosmetic_shop_vtable_slots")
                || !native.ContainsKey("cosmetic_shop_candidate"))
                throw new InvalidDataException(CosmeticShopProfileError);
            object[] cosmeticShopEntries=UpdateTrust.Array(signatureContract,"cosmetic_shop_entry_signatures");
            if(cosmeticShopEntries.Length!=CosmeticShopSignatures.Length)throw new InvalidDataException(CosmeticShopProfileError);
            for(int i=0;i<CosmeticShopSignatures.Length;i++)
            {
                var row=UpdateTrust.Object(cosmeticShopEntries[i]);var expected=CosmeticShopSignatures[i];
                if(UpdateTrust.Number(row,"rva")!=expected.Item1 || UpdateTrust.Text(row,"prefix16")!=expected.Item2)
                    throw new InvalidDataException(CosmeticShopProfileError);
            }
            var cosmeticShopCandidate=UpdateTrust.Object(native["cosmetic_shop_candidate"]);
            if(!cosmeticShopCandidate.ContainsKey("gate") || UpdateTrust.Text(cosmeticShopCandidate,"gate")!="cosmeticShopLookupVerified")
                throw new InvalidDataException(CosmeticShopProfileError);
            if (!signatureContract.ContainsKey("required_paint_preview_lookup_code_entries") || !signatureContract.ContainsKey("paint_preview_lookup_entry_signatures")
                || UpdateTrust.Number(signatureContract,"required_paint_preview_lookup_code_entries") != PaintPreviewLookupSignatures.Length
                || signatureContract.ContainsKey("required_paint_preview_lookup_vtable_slots") || signatureContract.ContainsKey("paint_preview_lookup_vtable_slots"))
                throw new InvalidDataException(PaintPreviewLookupProfileError);
            object[] paintPreviewEntries=UpdateTrust.Array(signatureContract,"paint_preview_lookup_entry_signatures");
            if(paintPreviewEntries.Length!=PaintPreviewLookupSignatures.Length)throw new InvalidDataException(PaintPreviewLookupProfileError);
            for(int i=0;i<PaintPreviewLookupSignatures.Length;i++)
            {
                var row=UpdateTrust.Object(paintPreviewEntries[i]);var expected=PaintPreviewLookupSignatures[i];
                if(UpdateTrust.Number(row,"rva")!=expected.Item1 || UpdateTrust.Text(row,"prefix16")!=expected.Item2)
                    throw new InvalidDataException(PaintPreviewLookupProfileError);
            }
            ValidateFourUiProfiles(signatureContract);
            ValidateFourUiGate(candidate);
            var nativeSeen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (object raw in UpdateTrust.Array(native, "enabled_modules"))
            {
                var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row, "relative"), sha = UpdateTrust.Text(row, "sha256");
                if (!nativeSeen.Add(relative) || !seen.ContainsKey(relative) || seen[relative] != sha) throw new InvalidDataException("原生启用模块与源码锁不一致。");
            }
            if (!new[] { "tools/launcher_void_vessel_bridge.js", "tools/launcher_difficulty_bridge.js", "tools/launcher_session_bridge.js" }.All(nativeSeen.Contains)) throw new InvalidDataException("缺少已审虚空舰、净化进度或世界难度组件。");
            if (!nativeSeen.Contains("tools/launcher_wallcrasher_mode_bridge.js")) throw new InvalidDataException("缺少已审破墙者专用地图模式组件。");
            string[] orderedModules=UpdateTrust.Array(native,"enabled_modules").Select(x=>UpdateTrust.Text(UpdateTrust.Object(x),"relative")).ToArray();
            if(!orderedModules.SequenceEqual(ReviewedNativeModules,StringComparer.Ordinal))throw new InvalidDataException(NativeModuleProfileError);
        }
        static Dictionary<string, object> Metadata(Dictionary<string, object> input, string schema)
        {
            string channel = UpdateTrust.Text(input, "channel");
            if ((channel != "stable" && channel != "test") || channel != ReleaseIdentity.Channel) throw new InvalidDataException("发布渠道与本次编译版本登记不一致。");
            return new Dictionary<string, object> { {"schema", schema}, {"version", ReleaseIdentity.Version}, {"build", ReleaseIdentity.Build}, {"channel", channel},
                {"steam_build", ReleaseIdentity.SteamBuild}, {"client_version", ReleaseIdentity.ClientRevision}, {"client_sha256", ReleaseIdentity.ClientSha256},
                {"notes", UpdateTrust.Text(input,"notes",true)}, {"test_focus", UpdateTrust.Text(input,"test_focus",true)}, {"known_issues",UpdateTrust.Text(input,"known_issues",true)},
                {"required_updater_version", ReleaseIdentity.UpdaterVersion}, {"data_compatibility", "tfd773919-schema23"},
                {"minimum_data_schema", 23}, {"maximum_data_schema", 23}, {"requires_migration", false} };
        }
        static byte[] Sign(Dictionary<string, object> payload, string keyId, RSACryptoServiceProvider rsa)
        {
            byte[] raw = Bytes(payload), signature = rsa.SignData(raw, CryptoConfig.MapNameToOID("SHA256"));
            return Bytes(new Dictionary<string, object> { {"schema","tfd.signed-update.v1"},{"key_id",keyId},
                {"payload",Convert.ToBase64String(raw)},{"signature",Convert.ToBase64String(signature)} });
        }
        internal static UpdateSettings SignerTrust(string keyId,string publicKey)
        {
            var trust=new UpdateSettings();string existing;
            if(trust.TrustedKeys.TryGetValue(keyId,out existing))
            {
                if(!UpdateTrust.SamePublicKey(existing,publicKey))throw new InvalidDataException("发布密钥与同编号内置信任锚不同，未创建产物。");
            }
            else trust.TrustedKeys.Add(keyId,publicKey);
            return trust;
        }
        static void NewBytes(string path, byte[] bytes)
        { using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None)) { output.Write(bytes, 0, bytes.Length); output.Flush(true); } }
        static void Readback(string path, byte[] envelope, UpdateManifest manifest)
        {
            using (var zip = ZipFile.OpenRead(path))
            {
                if (zip.Entries.Count != manifest.Files.Count + 1) throw new InvalidDataException("发布ZIP成员数量不一致。");
                var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach (var entry in zip.Entries)
                {
                    if (!seen.Add(entry.FullName)) throw new InvalidDataException("发布ZIP存在重复成员。");
                    using (var stream = entry.Open()) using (var sha = SHA256.Create())
                    {
                        string expected; long bytes;
                        if (entry.FullName == "update.manifest.json") { expected = Hash(envelope); bytes = envelope.Length; }
                        else { var file = manifest.Files.Single(x => x.Path == entry.FullName); expected = file.Sha256; bytes = file.Size; }
                        if (entry.Length != bytes || UpdatePaths.Hex(sha.ComputeHash(stream)) != expected) throw new InvalidDataException("发布ZIP回读摘要或大小不一致。");
                    }
                }
                if (!seen.Contains("update.manifest.json") || manifest.Files.Any(x => !seen.Contains(x.Path))) throw new InvalidDataException("发布ZIP缺少清单成员。");
            }
        }
        internal static void Generate(string candidatePath, string inputPath, string privateKeyPath, string outputPath)
        {
            string candidate = Absolute(candidatePath), output = Absolute(outputPath), keyPath = Absolute(privateKeyPath);
            inputPath = Absolute(inputPath);
            if (!Directory.Exists(candidate) || Directory.Exists(output) || File.Exists(output) || Within(output, candidate) || Within(candidate, output)
                || Within(keyPath, candidate) || Within(keyPath, output)) throw new InvalidDataException("候选、外部私钥与新输出目录必须分开；不覆盖已有输出。");
            var input = ReadObject(inputPath);
            if (UpdateTrust.Text(input,"schema") != "tfd.publish-input.v1" || UpdateTrust.Text(input,"candidate_kind") != "reviewed-independent-program-cohort"
                || !Absolute(UpdateTrust.Text(input,"candidate_root")).Equals(candidate,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("发布输入未绑定本次独立程序候选。");
            string keyId = UpdateTrust.Text(input,"key_id");
            if (!Regex.IsMatch(keyId,@"^[A-Za-z0-9_.-]{1,80}$")) throw new InvalidDataException("发布公钥编号无效。");
            string url = UpdateTrust.Text(input,"package_url"); UpdateClient.AllowedUri(url,new UpdateSettings());
            CleanCandidate(candidate);
            var files = new Dictionary<string, UpdateFile>(StringComparer.OrdinalIgnoreCase); var handles = new Dictionary<string, FileStream>(StringComparer.Ordinal);IssuedArchive issued=null;
            try
            {
                object archiveSpec;if(input.TryGetValue("base_archive",out archiveSpec))issued=new IssuedArchive(UpdateTrust.Object(archiveSpec),candidate,output);
                foreach (object raw in UpdateTrust.Array(input,"program_files"))
                {
                    var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row,"path"); UpdatePaths.ProgramPath(relative);
                    var file = new UpdateFile { Path=relative,Size=UpdateTrust.Number(row,"size"),Sha256=UpdateTrust.Text(row,"sha256"),
                        AllowMissing=UpdateTrust.Boolean(row,"allow_missing"),PreviousSha256=UpdateTrust.Array(row,"previous_sha256").Select(x=>x as string).ToArray() };
                    if (files.Count >= 4096 || files.ContainsKey(relative) || !UpdatePaths.IsHash(file.Sha256) || file.PreviousSha256.Length > 32 || file.PreviousSha256.Any(x=>!UpdatePaths.IsHash(x))) throw new InvalidDataException("发布成员或摘要无效/重复。");
                    string path = UpdatePaths.Child(candidate,relative);
                    if(File.Exists(path))
                    {
                        var guard = new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read); handles.Add(relative,guard);
                        if (guard.Length != file.Size || StreamHash(guard) != file.Sha256) throw new InvalidDataException("候选程序大小/摘要与明确清单不一致："+relative);
                    }
                    else
                    {
                        if(issued==null)throw new InvalidDataException("候选程序缺失，且没有固定的干净基础归档。");
                        using(var stream=issued.Open(file))using(var sha=SHA256.Create())if(UpdatePaths.Hex(sha.ComputeHash(stream))!=file.Sha256)throw new InvalidDataException("基础发行程序字节与清单不一致。");
                    }
                    files.Add(relative,file);
                }
                Cohort(candidate,input,files);
                if (new FileInfo(keyPath).Length > 32768) throw new InvalidDataException("发布私钥文件过大。");
                string privateKeySha=UpdatePaths.Hash(keyPath);
                if (files.Values.Any(x=>x.Sha256==privateKeySha)) throw new InvalidDataException("发布程序成员包含发布私钥副本，未签名或打包。");
                string keyXml;
                using (var keyFile = new FileStream(keyPath,FileMode.Open,FileAccess.Read,FileShare.Read))
                using (var reader = new StreamReader(keyFile,Encoding.UTF8,true)) keyXml=reader.ReadToEnd();
                using (var rsa = new RSACryptoServiceProvider())
                {
                    var keyDoc=new XmlDocument {XmlResolver=null};
                    using(var reader=XmlReader.Create(new StringReader(keyXml),new XmlReaderSettings {DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null}))keyDoc.Load(reader);
                    if(keyDoc.DocumentElement==null||keyDoc.DocumentElement.Name!="RSAKeyValue")throw new InvalidDataException("需要RSA私钥XML。");
                    rsa.PersistKeyInCsp=false; rsa.FromXmlString(keyDoc.OuterXml); keyXml=null;
                    if (rsa.KeySize < 2048 || rsa.PublicOnly) throw new InvalidDataException("需要外部2048位以上RSA发布私钥。");
                    string publicKey=rsa.ToXmlString(false);object expectedPublic;
                    if(input.TryGetValue("expected_public_key_sha256",out expectedPublic)
                        && (!UpdatePaths.IsHash(expectedPublic as string)||Hash(Encoding.UTF8.GetBytes(publicKey))!=(string)expectedPublic))throw new InvalidDataException("发布私钥与已冻结可信公钥不一致，未创建产物。");
                    var trust=SignerTrust(keyId,publicKey);
                    var payload=Metadata(input,"tfd.program-update.v1");
                    payload.Add("files",files.Values.Select(x=>new {path=x.Path,size=x.Size,sha256=x.Sha256,previous_sha256=x.PreviousSha256,allow_missing=x.AllowMissing}).ToArray());
                    byte[] envelope=Sign(payload,keyId,rsa);var manifest=UpdateTrust.Verify(envelope,trust);
                    UpdatePaths.MakeDirectory(output);string pending=Path.Combine(output,"program-update.zip.part"),package=Path.Combine(output,"program-update.zip");
                    using (var file = new FileStream(pending,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None))
                    using (var zip = new ZipArchive(file,ZipArchiveMode.Create))
                    {
                        foreach (var row in files.Values)
                        {
                            var entry=zip.CreateEntry(row.Path,CompressionLevel.Optimal);FileStream source;
                            using(var target=entry.Open())
                            {
                                if(handles.TryGetValue(row.Path,out source)){source.Position=0;source.CopyTo(target);}
                                else using(var inputFile=issued.Open(row))inputFile.CopyTo(target);
                            }
                        }
                        using(var target=zip.CreateEntry("update.manifest.json",CompressionLevel.Optimal).Open())target.Write(envelope,0,envelope.Length);
                    }
                    Readback(pending,envelope,manifest);File.Move(pending,package);
                    var index=Metadata(input,"tfd.update-index.v1");index.Add("package_url",url);index.Add("package_size",new FileInfo(package).Length);
                    index.Add("package_sha256",UpdatePaths.Hash(package));index.Add("release_manifest_sha256",Hash(envelope));
                    byte[] signedIndex=Sign(index,keyId,rsa);UpdateTrust.MatchIndex(UpdateTrust.Verify(signedIndex,trust),manifest,envelope);
                    NewBytes(Path.Combine(output,"update-index.json"),signedIndex);
                    NewBytes(Path.Combine(output,"publisher-public-key.xml"),Encoding.UTF8.GetBytes(publicKey));
                    NewBytes(Path.Combine(output,"publish-report.json"),Bytes(new { schema="tfd.publish-result.v1", version=ReleaseIdentity.Version,build=ReleaseIdentity.Build,
                        candidate_kind="reviewed-independent-program-cohort",source_identity_sha256=UpdateTrust.Text(input,"source_identity_sha256"),source_members=305,
                        program_members=files.Count, key_id=keyId, public_key_sha256=Hash(Encoding.UTF8.GetBytes(publicKey)),input_sha256=UpdatePaths.Hash(inputPath),
                        package_sha256=UpdatePaths.Hash(package),package_bytes=new FileInfo(package).Length,zip_entries=files.Count+1,
                        signed_envelope_sha256=Hash(envelope),signed_index_sha256=Hash(signedIndex),shared_verify=true,zip_readback=true,
                        private_key_included=false,personal_state_included=false,base_archive_sha256=issued==null?"":issued.Sha256,uploaded=false,online_service_validated=false }));
                }
            }
            finally { foreach(var stream in handles.Values)stream.Dispose();if(issued!=null)issued.Dispose(); }
        }
    }
}
