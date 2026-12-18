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
        internal const string LegacyImportSha = "d07824e267502bf6fe527a186e5225f298b9b0d9938ec117952f47ca653f74b5";
        internal const string ActivityQueryProfileError = "每日玩法原生查询签名缺失、重复或不匹配。";
        internal const string ActivityServiceProfileError = "每日玩法原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> ActivityQuerySignatures = new Dictionary<long, string>
        {
            { 0x1a8c110, "488b42204533c04885c0410f95c04c03" },
            { 0x45aa290, "40554881eca0000000488be9e81f7906" },
            { 0x375a5c0, "48895c24084889742410574883ec4033" },
            { 0x45aa650, "48895c2408574883ec20488bda488bf9" },
            { 0x342b310, "488b42204533c04885c0410f95c04c03" },
            { 0x45aae50, "40554881eca0000000488be9e85f6d06" },
            { 0x375abd0, "48895c24084889742410574883ec4033" },
            { 0x45ab250, "48895c2420574883ec60488b05c70623" },
            { 0x45aae00, "40574883ec20488bf9e8b26d0600488b" },
            { 0x41523e0, "48895c24084889742410574883ec2048" }
        };
        internal static readonly Tuple<long, long, long>[] ActivityServiceSlots =
        {
            Tuple.Create(0x9ca4b80L, 0L, 0x375a870L), Tuple.Create(0x9ca4b80L, 8L, 0x1148c90L),
            Tuple.Create(0x9ca4b80L, 16L, 0x53d9730L), Tuple.Create(0x9ca4b80L, 24L, 0x191c970L),
            Tuple.Create(0x9ca4b80L, 32L, 0x11620e0L), Tuple.Create(0x9ca4b80L, 40L, 0x53df030L),
            Tuple.Create(0x9ca4b80L, 48L, 0x53df050L), Tuple.Create(0x9ca4b80L, 56L, 0x1148c90L),
            Tuple.Create(0x9ca3218L, 0L, 0x375af10L), Tuple.Create(0x9ca3218L, 8L, 0x1148c90L),
            Tuple.Create(0x9ca3218L, 16L, 0x53d9730L), Tuple.Create(0x9ca3218L, 24L, 0x191c970L),
            Tuple.Create(0x9ca3218L, 32L, 0x11620e0L), Tuple.Create(0x9ca3218L, 40L, 0x53df030L),
            Tuple.Create(0x9ca3218L, 48L, 0x53df050L), Tuple.Create(0x9ca3218L, 56L, 0x1148c90L)
        };
        internal const string EndgameQueryProfileError = "虚空玩法与世界难度原生签名缺失、重复或不匹配。";
        internal const string EndgameServiceProfileError = "虚空玩法原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> EndgameSignatures = new Dictionary<long, string>
        {
            { 0x461d1d0, "4c8bdc41564881ecb0000000488b8188" },
            { 0x44052f0, "e93b6bfdffcccccccccccccccccccccc" },
            { 0x43dbe30, "448b51044c8bda4c8bc94585d20f84a5" },
            { 0x43db010, "48895c24105556574154415541564157" },
            { 0x43dbb90, "4885c90f848702000048894c24085541" },
            { 0x3d7b810, "488d0559e92d0548894210488d4218f2" },
            { 0x1167c60, "488d4108c3cccccccccccccccccccccc" },
            { 0x1167c70, "488b0133d248ff6018cccccccccccccc" },
            { 0x11683f0, "40534883ec20488d05531def07488bd9" },
            { 0x374ec90, "488bc4534883ec5048897010488bda48" },
            { 0x4599d00, "48895c24084889742410574883ec2041" },
            { 0x374efb0, "48895c2420574883ec50488974246033" },
            { 0x4599770, "48896c24104889742418574883ec2049" },
            { 0x3788360, "488bc44889580848897010574883ec50" },
            { 0x46087d0, "488954241048894c24085341554883ec" },
            { 0x42cfea0, "48895c24104889742418574883ec7048" },
            { 0x42d10c0, "48895c2420574883ec20488b018bda48" },
            { 0x42cf9c0, "48895c24104889742418574883ec2048" },
            { 0x7b1ef10, "83b908020000007e54488b8100020000" },
            { 0x4f18be9, "e8d26d3bff488bcb8b10e8c8833bff48" },
        };
        internal static readonly Tuple<long, long, long>[] EndgameSlots =
        {
            Tuple.Create(0xa34ea70L, 0L, 0x3d7b810L),
            Tuple.Create(0xa34ea70L, 8L, 0x1167c60L),
            Tuple.Create(0xa34ea70L, 16L, 0x1167c70L),
            Tuple.Create(0xa34ea70L, 24L, 0x11683f0L),
            Tuple.Create(0x9c9ce28L, 0L, 0x3750090L),
            Tuple.Create(0x9c9ce28L, 8L, 0x1148c90L),
            Tuple.Create(0x9c9ce28L, 16L, 0x53d9730L),
            Tuple.Create(0x9c9ce28L, 24L, 0x191c970L),
            Tuple.Create(0x9c9ce28L, 32L, 0x11620e0L),
            Tuple.Create(0x9c9ce28L, 40L, 0x53df030L),
            Tuple.Create(0x9c9ce28L, 48L, 0x53df050L),
            Tuple.Create(0x9c9ce28L, 56L, 0x1148c90L),
            Tuple.Create(0x9cc6bd8L, 0L, 0x3788770L),
            Tuple.Create(0x9cc6bd8L, 8L, 0x1148c90L),
            Tuple.Create(0x9cc6bd8L, 16L, 0x53d9730L),
            Tuple.Create(0x9cc6bd8L, 24L, 0x191c970L),
            Tuple.Create(0x9cc6bd8L, 32L, 0x11620e0L),
            Tuple.Create(0x9cc6bd8L, 40L, 0x53df030L),
            Tuple.Create(0x9cc6bd8L, 48L, 0x53df050L),
            Tuple.Create(0x9cc6bd8L, 56L, 0x1148c90L),
        };
        internal const string ErosionReloginProfileError = "净化重登与世界难度原生签名缺失、重复或不匹配。";
        internal const string ErosionReloginSlotError = "净化重登原生服务槽缺失、重复或不匹配。";
        internal static readonly Dictionary<long, string> ErosionReloginSignatures = new Dictionary<long, string>
        {
            { 0x43fedd0, "48895c24084889742410574883ec2048" },
            { 0x4608380, "48895c2408574883ec20488bda488bf9" },
            { 0x46083e0, "405541544881ec980000004c8be2488b" },
            { 0x37884d0, "48895c24104889742418574883ec2048" },
            { 0x41b0f30, "8b41304c8bd1440fb60a3b415c743b48" },
            { 0x42d0fc0, "48895c2408574883ec20488b018bda48" },
            { 0x42d1190, "ff9018030000488bcee822582a008998" },
            { 0x4f18bd8, "807b6800751a41b001488d542430488b" },
            { 0x4f104fb, "e8c00a3cff498d8f600700008bd3488b" },
            { 0x48fa23b, "e8806d9dff488bd6488bcf488b5c2438" },
            { 0x48fb08d, "e82e5f9dff488d4c2440e804db84fc48" },
            { 0x4f2ad69, "e852623aff498b4500498bcd488b15fc" },
        };
        internal static readonly Tuple<long, long, long>[] ErosionReloginSlots =
        {
            Tuple.Create(0x9cc6bd8L, 616L, 0x53c0ca0L),
            Tuple.Create(0x9cc6bd8L, 800L, 0x46083e0L),
        };
        internal const string NativeScope = "786341-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras";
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
            Tuple.Create(0x4375030L, "4883ec28448b49044c8bd24c8bc14585"),
            Tuple.Create(0x439aad0L, "e95ba5fdffcccccccccccccccccccccc"),
            Tuple.Create(0x461a060L, "4c8bdc554156498dab58ffffff4881ec"),
            Tuple.Create(0x3747910L, "48895c24084889742410574883ec400f"),
            Tuple.Create(0x3747a00L, "48895c24084889742410574883ec400f"),
            Tuple.Create(0x3747af0L, "488bc44889580848897010574883ec40"),
            Tuple.Create(0x3747c60L, "48895c24084889742410574883ec400f"),
            Tuple.Create(0x3747dc0L, "48895c2408488974241048897c241855"),
            Tuple.Create(0x3748220L, "48895c24084889742410574883ec4033"),
            Tuple.Create(0x3748380L, "488bc44889580848897010574883ec50"),
            Tuple.Create(0x3779920L, "48895c24104889742418574883ec2033"),
            Tuple.Create(0x377a590L, "48895c24084889742410574883ec4033"),
            Tuple.Create(0x377a810L, "48895c2408488974241048897c241855"),
            Tuple.Create(0x45884a0L, "48895c241048896c2418574156415748"),
            Tuple.Create(0x4588690L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x45886e0L, "48895c2410488974241848897c242041"),
            Tuple.Create(0x458cd70L, "48895c2408574883ec20488bd9e83e4e"),
            Tuple.Create(0x4593ef0L, "48895c2418565741574883ec40450fb6"),
            Tuple.Create(0x4594000L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x4594930L, "48895c241848897c242041564883ec30"),
            Tuple.Create(0x4594a50L, "48895c2418564883ec30488bf2e85ed1"),
            Tuple.Create(0x4594b10L, "48895c24185556574154415541564157"),
            Tuple.Create(0x4595860L, "48894c2408555356574156488d6c24c9"),
            Tuple.Create(0x4595b90L, "48894c2408555356574156488d6c24c9"),
            Tuple.Create(0x45965f0L, "405553564157488d6c24c14881ecf800"),
            Tuple.Create(0x45968e0L, "48896c2420564883ec30488beae8ceb2"),
            Tuple.Create(0x45e9470L, "48895c2408574883ec20488bfa488bd9"),
            Tuple.Create(0x45ead90L, "48895c2408574883ec20488bfa488bd9"),
            Tuple.Create(0x45efc70L, "48895c241048896c2418488974242057"),
            Tuple.Create(0x45efe80L, "48895c24084889742410574883ec3048"),
            Tuple.Create(0x45f0040L, "48894c240855564156488d6c24b94881"),
            Tuple.Create(0x45f0990L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x45f0a00L, "405341574883ec38488bda4c8bf9e8ad"),
            Tuple.Create(0x51f6c30L, "48895c241848897c242055488bec4883"),
            Tuple.Create(0x7a63d00L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x4457c70L, "80b978020000000f95c004028802488b"),
            Tuple.Create(0x4099230L, "40574883ec2080b96004000003488bf9"),
            Tuple.Create(0x442f110L, "40534883ec20488b99500100004885db"),
            Tuple.Create(0x4358000L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x116a9e0L, "4c8bdc4883ec78488b05e27fd30a4885"),
            Tuple.Create(0x11852e0L, "4c8bdc4883ec78488b05d2efd80a4885"),
            Tuple.Create(0x116a9b0L, "4885d2741d486342384c8d42303b4138"),
            Tuple.Create(0x53e3b50L, "40555356574154415541564157488dac"),
            Tuple.Create(0x41d6720L, "4053574881ecb8000000488b05f75160"),
            Tuple.Create(0x6fc0e70L, "4055565741544157488dac24a0feffff"),
            Tuple.Create(0x6fc4500L, "440fb64160410fb6c0c0e8073ac27413"),
            Tuple.Create(0x6fc4530L, "4c8bdc564881ec00010000488b05e673"),
            Tuple.Create(0x723ee50L, "48895c2418555657415641574881ec00"),
            Tuple.Create(0x723f0d0L, "48895c2418555657415641574881ec00"),
            Tuple.Create(0x71b57c0L, "48895c2408574883ec30488b010f57c0"),
            Tuple.Create(0x6fbf030L, "4883ec28488b05f553f5044885c0751a"),
            Tuple.Create(0x442c390L, "405541564157488d6c24b94881ecd000"),
            Tuple.Create(0x442ddd0L, "405557488d6c24b14881ecf800000048"),
            Tuple.Create(0x438dd90L, "48895c2408574883ec20488b02488bf9"),
            Tuple.Create(0x349aca0L, "66c742010000488bc2c60203c3cccccc"),
            Tuple.Create(0x4429ad0L, "40534883ec20488bd9e8d248b802488b"),
        };
        internal static readonly Tuple<long,long,long>[] ThreeChainSlots =
        {
            Tuple.Create(0x91be4b8L, 0L, 0x1371b40L),
            Tuple.Create(0x91be4b8L, 8L, 0x1167c60L),
            Tuple.Create(0x91be4b8L, 16L, 0x1167c70L),
            Tuple.Create(0x91be4b8L, 24L, 0x11683f0L),
            Tuple.Create(0x9c92c78L, 0L, 0x374dc90L),
            Tuple.Create(0x9c92c78L, 616L, 0x53c0ca0L),
            Tuple.Create(0x9c973f0L, 0L, 0x37450e0L),
            Tuple.Create(0x9c973f0L, 616L, 0x53c0ca0L),
            Tuple.Create(0x9cb9050L, 0L, 0x377ba10L),
            Tuple.Create(0x9cb9050L, 616L, 0x53c0ca0L),
            Tuple.Create(0x9b300f0L, 0L, 0x362cb50L),
            Tuple.Create(0x9b300f0L, 8L, 0x1148c90L),
            Tuple.Create(0x9b300f0L, 16L, 0x53d9730L),
            Tuple.Create(0x9b300f0L, 24L, 0x191c970L),
            Tuple.Create(0x9b300f0L, 32L, 0x11620e0L),
            Tuple.Create(0x9b300f0L, 40L, 0x6fa8b70L),
            Tuple.Create(0x9b300f0L, 48L, 0x53df050L),
            Tuple.Create(0x9b300f0L, 56L, 0x1148c90L),
            Tuple.Create(0x9b300f0L, 64L, 0x1172150L),
            Tuple.Create(0x9b300f0L, 72L, 0x24e35f0L),
            Tuple.Create(0x9b300f0L, 80L, 0x1148c90L),
            Tuple.Create(0x9b300f0L, 88L, 0x1148c90L),
            Tuple.Create(0x9b3ec08L, 0L, 0x36355c0L),
            Tuple.Create(0x9b3ec08L, 8L, 0x1148c90L),
            Tuple.Create(0x9b3ec08L, 16L, 0x53d9730L),
            Tuple.Create(0x9b3ec08L, 24L, 0x191c970L),
            Tuple.Create(0x9b3ec08L, 32L, 0x11620e0L),
            Tuple.Create(0x9b3ec08L, 40L, 0x6fa8b70L),
            Tuple.Create(0x9b3ec08L, 48L, 0x53df050L),
            Tuple.Create(0x9b3ec08L, 56L, 0x1148c90L),
            Tuple.Create(0x9b3ec08L, 64L, 0x1172150L),
            Tuple.Create(0x9b3ec08L, 72L, 0x24e35f0L),
            Tuple.Create(0x9b3ec08L, 80L, 0x1148c90L),
            Tuple.Create(0x9b3ec08L, 88L, 0x1148c90L),
            Tuple.Create(0x9a8ea88L, 0L, 0x35cace0L),
            Tuple.Create(0x9a8ea88L, 8L, 0x1148c90L),
            Tuple.Create(0x9a8ea88L, 16L, 0x53d9730L),
            Tuple.Create(0x9a8ea88L, 24L, 0x191c970L),
            Tuple.Create(0x9a8ea88L, 32L, 0x11620e0L),
            Tuple.Create(0x9a8ea88L, 40L, 0x6fa8b70L),
            Tuple.Create(0x9a8ea88L, 48L, 0x53df050L),
            Tuple.Create(0x9a8ea88L, 56L, 0x1148c90L),
            Tuple.Create(0x9a8ea88L, 64L, 0x1172150L),
            Tuple.Create(0x9a8ea88L, 72L, 0x24e35f0L),
            Tuple.Create(0x9a8ea88L, 80L, 0x1148c90L),
            Tuple.Create(0x9a8ea88L, 88L, 0x1148c90L),
            Tuple.Create(0x9b300f0L, 1976L, 0x443a080L),
            Tuple.Create(0x9b300f0L, 2032L, 0x4451970L),
            Tuple.Create(0x9b300f0L, 2080L, 0x442d860L),
            Tuple.Create(0x9b300f0L, 2216L, 0x442c0b0L),
            Tuple.Create(0x9b3ec08L, 1976L, 0x442ba80L),
            Tuple.Create(0x9b3ec08L, 2032L, 0x442ba50L),
            Tuple.Create(0x9b3ec08L, 2080L, 0x442d860L),
            Tuple.Create(0x9b3ec08L, 2216L, 0x442c0b0L),
            Tuple.Create(0x9a8ea88L, 1296L, 0x436cf00L),
        };
        internal const string RemainingOfflineProfileError = "补充离线原生签名缺失、重复、顺序错误或不匹配。";
        internal const string RemainingOfflineSlotError = "补充离线原生槽缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] RemainingOfflineSignatures =
        {
            Tuple.Create(0x17c42e0L, "488d4128c3cccccccccccccccccccccc"),
            Tuple.Create(0x356fc60L, "4c8bdc4883ec78488b05b26c8c084885"),
            Tuple.Create(0x36d75f0L, "40534883ec20488b01488d5970ff90d0"),
            Tuple.Create(0x36d76e0L, "4c8bdc4883ec78488b0522b676084885"),
            Tuple.Create(0x3749e50L, "48895c2418555657415641574883ec40"),
            Tuple.Create(0x38e2d70L, "48895c24104889742418574883ec2033"),
            Tuple.Create(0x3904be0L, "4c8bdc4883ec78488b05eaf354084885"),
            Tuple.Create(0x3c6d840L, "4885d20f84d4090000488bc455564154"),
            Tuple.Create(0x4182150L, "48895c2420895424105556574883ec40"),
            Tuple.Create(0x4183d10L, "40534883ec204c63c2b207e8f0f1ffff"),
            Tuple.Create(0x4185e40L, "48895c2408574883ec308bda488bf9e8"),
            Tuple.Create(0x4590de0L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x4592900L, "48894c24085357415441554883ec3845"),
            Tuple.Create(0x4640d80L, "4883c128e9f7acb2fccccccccccccccc"),
            Tuple.Create(0x4d40eb0L, "48895c2408574883ec208bf9e86f6d81"),
            Tuple.Create(0x518aae0L, "48896c24184889742420574883ec2048"),
            Tuple.Create(0x45928f0L, "0fb644242888442428e902000000cccc"),
            Tuple.Create(0x36daaf0L, "40534883ec20488b194885db743ee87d"),
            Tuple.Create(0x3cf573fL, "488b1dca9f23084883bba00200000075"),
            Tuple.Create(0x1305ff0L, "448b0d4da7af0a4585c9744a488b053d"),
            Tuple.Create(0x13047c0L, "40534883ec20488bd9e8221800004885"),
            Tuple.Create(0x12fac80L, "48895c24088b81d800000033db4c8bd9"),
            Tuple.Create(0x12fadd0L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x124ac64L, "48895c2468488974247048897c2450e8"),
            Tuple.Create(0x12470d4L, "48895c2468488974247048897c2450e8"),
            Tuple.Create(0x33c1590L, "4c8bdc4883ec78488b056a31a8084885"),
            Tuple.Create(0x51f63e0L, "48895c2408574883ec30488bd9488954"),
            Tuple.Create(0x12af960L, "4055565741564883ec2844894108418b"),
            Tuple.Create(0x12af830L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x12aff00L, "48895c24084889742410574883ec3048"),
            Tuple.Create(0x12b0110L, "48895c240848896c2410488974241857"),
            Tuple.Create(0x12ade50L, "48895c24084889742410574883ec2048"),
            Tuple.Create(0x46eea20L, "4053555741564883ec5880b9e8010000"),
            Tuple.Create(0x46f04c0L, "48894c240855564155488d6c24b94881"),
            Tuple.Create(0x461cc50L, "4c8bdc5541564881ec88000000488b81"),
            Tuple.Create(0x461c7c0L, "4c8bdc5541564881ec88000000488b81"),
            Tuple.Create(0x46f0f50L, "40534883ec20488b8198000000488bd9"),
            Tuple.Create(0x41b35b0L, "4c8bc980fa010f859c0000008b818000"),
            Tuple.Create(0x41d6100L, "488bc44889581048897018574883ec70"),
            Tuple.Create(0x41b5670L, "48895c24105556574154415541564157"),
            Tuple.Create(0x41b6156L, "498b06498bceff90880100004885c00f"),
            Tuple.Create(0x41b698bL, "33c0488945f848894500488945084889"),
            Tuple.Create(0x41b69bcL, "4c8d45f8488d542430488bc8ffd3488d"),
            Tuple.Create(0x147cae0L, "40534883ec40488b0133d24c897c2420"),
            Tuple.Create(0x3602bf0L, "4c8bdc4883ec78488b05ea9183084885"),
            Tuple.Create(0x3604eb0L, "4c8bdc4883ec78488b05627583084885"),
            Tuple.Create(0x360a0c0L, "4c8bdc4883ec78488b05aa2583084885"),
            Tuple.Create(0x3617b30L, "4c8bdc4883ec78488b05da4c82084885"),
            Tuple.Create(0x363c590L, "4c8bdc4883ec78488b05d21980084885"),
            Tuple.Create(0x3a82710L, "4c8bdc4883ec78488b057a183e084885"),
            Tuple.Create(0x3a827c0L, "4c8bdc4883ec78488b05fa173e084885"),
            Tuple.Create(0x3b1d8f0L, "4883c1b0e927030000cccccccccccccc"),
            Tuple.Create(0x3b1e300L, "4056574883ec4880b9b2010000010fb6"),
            Tuple.Create(0x3b41140L, "488bc44c8948204c8940184889501048"),
            Tuple.Create(0x3b44370L, "488bc44c8948204c8940184889501048"),
            Tuple.Create(0x3b458f0L, "48895c24084488442418488954241055"),
            Tuple.Create(0x43ec8edL, "418b8638070000488d4c24484881c6f8"),
            Tuple.Create(0x43fd740L, "4883ec2880b96404000000740b8b8160"),
            Tuple.Create(0x441e8bdL, "488d059cf06d0548898798030000488d"),
            Tuple.Create(0x441f0f0L, "8b81b8040000c3cccccccccccccccccc"),
            Tuple.Create(0x4453d31L, "8982500800008b8f200a0000ffc04983"),
            Tuple.Create(0x446fe30L, "48895c2420555657488dac24b0fcffff"),
            Tuple.Create(0x4471700L, "40555356574154415541564157488bec"),
            Tuple.Create(0x4471e70L, "48895c2408574883ec20488bfa4c8bc1"),
            Tuple.Create(0x4760140L, "488bc441554883ec4080b98402000002"),
            Tuple.Create(0x48f0bf0L, "48895c24205556574881ecd000000048"),
            Tuple.Create(0x48f0df0L, "48895c2418488974242055574156488d"),
            Tuple.Create(0x48f12e0L, "48895c2418574881ecc0000000488b05"),
            Tuple.Create(0x48f1480L, "40555357488d6c24b94881ecf0000000"),
            Tuple.Create(0x6c22c50L, "40564883ec20448b894c020000488bf1"),
            Tuple.Create(0x7a77c90L, "4885d20f84a70200005553488d6c24b1"),
        };
        internal static readonly Tuple<long,long,long>[] RemainingOfflineSlots =
        {
            Tuple.Create(0x9c92c78L, 0L, 0x374dc90L),
            Tuple.Create(0x9c92c78L, 616L, 0x53c0ca0L),
            Tuple.Create(0x9c92c78L, 952L, 0x45928f0L),
            Tuple.Create(0x9c0ae58L, 712L, 0x4640d80L),
            Tuple.Create(0x9c0ae58L, 720L, 0x17c42e0L),
            Tuple.Create(0x9c0ae58L, 752L, 0x36d75f0L),
            Tuple.Create(0x91af1a0L, 0L, 0x12fb450L),
            Tuple.Create(0x91af1a0L, 8L, 0x1148c90L),
            Tuple.Create(0x91af1a0L, 16L, 0x53d9730L),
            Tuple.Create(0x91af1a0L, 24L, 0x191c970L),
            Tuple.Create(0x91af1a0L, 768L, 0x12fac80L),
            Tuple.Create(0x91aee80L, 0L, 0x12fb610L),
            Tuple.Create(0x91aee80L, 8L, 0x1148c90L),
            Tuple.Create(0x91aee80L, 16L, 0x53d9730L),
            Tuple.Create(0x91aee80L, 24L, 0x191c970L),
            Tuple.Create(0x91aee80L, 768L, 0x12fadd0L),
            Tuple.Create(0x9d0ca20L, 0L, 0x37b9cd0L),
            Tuple.Create(0x9d0ca20L, 8L, 0x1148c90L),
            Tuple.Create(0x9d0ca20L, 16L, 0x53d9730L),
            Tuple.Create(0x9d0ca20L, 24L, 0x191c970L),
            Tuple.Create(0x9d0ca20L, 392L, 0x13a2230L),
            Tuple.Create(0x91f3028L, 0L, 0x1478420L),
            Tuple.Create(0x91f3028L, 8L, 0x1148c90L),
            Tuple.Create(0x91f3028L, 16L, 0x53d9730L),
            Tuple.Create(0x91f3028L, 24L, 0x147ac00L),
            Tuple.Create(0x91f3028L, 32L, 0x11620e0L),
            Tuple.Create(0x91f3028L, 40L, 0x53df030L),
            Tuple.Create(0x91f3028L, 48L, 0x53df050L),
            Tuple.Create(0x91f3028L, 56L, 0x1148c90L),
            Tuple.Create(0x91f3028L, 64L, 0x1172150L),
            Tuple.Create(0x91f3028L, 72L, 0x7215030L),
            Tuple.Create(0x91f3028L, 80L, 0x1148c90L),
            Tuple.Create(0x91f3028L, 88L, 0x1148c90L),
            Tuple.Create(0x91f3028L, 1104L, 0x7236990L),
            Tuple.Create(0x9afd960L, 16L, 0x441f0f0L),
            Tuple.Create(0xa240de0L, 0L, 0x3a833d0L),
            Tuple.Create(0xa240de0L, 392L, 0x6c22c50L),
            Tuple.Create(0xa240de0L, 1360L, 0x48f1480L),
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
        internal const string FourUiCentralGateSha256 = "a3a9456868044069f4cf30899433a2e699ce327d5d90f946aef27a84798a9e88";
        internal sealed class FourUiProfile
        {
            internal readonly string Name; internal readonly Tuple<long,string>[] Codes; internal readonly Tuple<long,long,long>[] Slots;
            internal FourUiProfile(string name,Tuple<long,string>[] codes,Tuple<long,long,long>[] slots){Name=name;Codes=codes;Slots=slots;}
        }
        internal static readonly FourUiProfile[] FourUiProfiles =
        {
            new FourUiProfile("weapon_paint_preview_lookup",new Tuple<long,string>[] {
                Tuple.Create(0x497e810L,"405553564156488d6c24c14881ec8800"),
                Tuple.Create(0x497e915L,"e8c6b049ff4c8bf84885c074294863f7"),
            },null),
            new FourUiProfile("vault_exit",new Tuple<long,string>[] {
                Tuple.Create(0x4ed7450L,"48896c2418574883ec20488ba9c00300"),
                Tuple.Create(0x4ed75e0L,"48896c2410488974241848897c242041"),
                Tuple.Create(0x4bbb0d0L,"48895c2408574883ec20488b01488bd9"),
                Tuple.Create(0x45769c0L,"48895c2408574883ec20448b812c0200"),
                Tuple.Create(0x6fc4840L,"48895c2408574883ec20488bd9e8ce43"),
                Tuple.Create(0x4179150L,"48895c24084889742410574883ec308b"),
                Tuple.Create(0x4900a30L,"40574883ec204883b95807000000488b"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0xa29b488L, 1360L, 0x4ed5a70L),
                Tuple.Create(0x9f59be0L, 0L, 0x393b2a0L),
            }),
            new FourUiProfile("weapon_experience",new Tuple<long,string>[] {
                Tuple.Create(0x4616b60L,"40534883ec40488b8188010000488bda"),
                Tuple.Create(0x4578cf0L,"405641564883ec684c8bf2488bf1e8bd"),
                Tuple.Create(0x4578ce0L,"e90b000000cccccccccccccccccccccc"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0x9c85d40L, 1576L, 0x4578ce0L),
            }),
            new FourUiProfile("daily_challenge",new Tuple<long,string>[] {
                Tuple.Create(0x45442f0L,"405541544881ec980000004c8be2488b"),
                Tuple.Create(0x45446e0L,"48895c242041564883ec304c8bf2488b"),
                Tuple.Create(0x45db0d0L,"40535641574881ecd0000000410fb6d8"),
                Tuple.Create(0x3d73a40L,"48895c24084889742410574883ec2048"),
                Tuple.Create(0x4611bc0L,"48895c2408574883ec20488bd9e8ee36"),
                Tuple.Create(0x4611cc0L,"48895c2408574883ec20488bd9e8ee35"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0x9c7c2a0L, 760L, 0x45442f0L),
                Tuple.Create(0x9c7c2a0L, 752L, 0x45446b0L),
                Tuple.Create(0x9cb2750L, 1016L, 0x45db0d0L),
            }),
            new FourUiProfile("weapon_f_preview_purchase",new Tuple<long,string>[] {
                Tuple.Create(0x497f070L,"48895c2418488974242055574156488d"),
                Tuple.Create(0x497f12bL,"e8b0a849ff4885c07434488b8e780700"),
            },null),
            new FourUiProfile("vault_additional",new Tuple<long,string>[] {
                Tuple.Create(0x4bbd1a0L,"48895c24184889742420574883ec2048"),
            },null),
            new FourUiProfile("daily_challenge_ui",new Tuple<long,string>[] {
                Tuple.Create(0x45dcbe0L,"488954241048894c2408555356415548"),
                Tuple.Create(0x45dd840L,"488d91d000000048634a08488b0248c1"),
                Tuple.Create(0x3e18c70L,"48895c241848896c2420574883ec2048"),
                Tuple.Create(0x4bbb0d0L,"48895c2408574883ec20488b01488bd9"),
                Tuple.Create(0x4993910L,"48895c2410574883ec20488bd94885c9"),
                Tuple.Create(0x4ba6010L,"40534883ec20488b018bdaff50104885"),
                Tuple.Create(0x4900a30L,"40574883ec204883b95807000000488b"),
                Tuple.Create(0x45dc370L,"4055535641564157488dac24e0feffff"),
                Tuple.Create(0x45dd740L,"48895c2408574883ec20488bf9e86e7b"),
                Tuple.Create(0x47e9ea0L,"40555357488bec4881ec80000000488b"),
                Tuple.Create(0x47ea480L,"48895c2410574881ec80000000488b05"),
                Tuple.Create(0x41a5e90L,"40574883ec20488d7978448bc285d27f"),
                Tuple.Create(0x41a5f40L,"48895c2408574883ec308bda488bf9e8"),
                Tuple.Create(0x41a60b0L,"8b81e00000004c8bd13b810c01000074"),
                Tuple.Create(0x41a6120L,"48895c24084889742410574883ec308b"),
                Tuple.Create(0x41a62d0L,"48895c2408574883ec208b81e0000000"),
            },new Tuple<long,long,long>[] {
                Tuple.Create(0x9e33360L, 0L, 0x3889500L),
                Tuple.Create(0x9e33360L, 392L, 0x6c22c50L),
                Tuple.Create(0x9e33360L, 616L, 0x53c0ca0L),
                Tuple.Create(0x9ef03b0L, 0L, 0x38f3500L),
                Tuple.Create(0x9ef03b0L, 392L, 0x53627d0L),
                Tuple.Create(0x9ef03b0L, 616L, 0x53c0ca0L),
                Tuple.Create(0x9cb2750L, 0L, 0x3772860L),
                Tuple.Create(0x9cb2750L, 392L, 0x53627d0L),
                Tuple.Create(0x9cb2750L, 616L, 0x53c0ca0L),
                Tuple.Create(0x9cb2750L, 992L, 0x45dd840L),
            }),
            new FourUiProfile("outpost_explosion_marker",new Tuple<long,string>[] {
                Tuple.Create(0x3615460L,"4c8bdc4883ec78488b057a7482084885"),
                Tuple.Create(0x36492d0L,"4c8bdc4883ec78488b05d24e7f084885"),
                Tuple.Create(0x36307e0L,"4c8bdc4883ec78488b0532cb80084885"),
                Tuple.Create(0x448ce80L,"4885d20f84c901000056574883ec3848"),
                Tuple.Create(0x448cec0L,"4839380f84f10000004883c008483bc2"),
                Tuple.Create(0x448cf89L,"8b86900100008987b804000048636b08"),
                Tuple.Create(0x448cfbaL,"488bd6488d8f68040000e81755cdfc48"),
                Tuple.Create(0x441a76cL,"c783b8040000ffffffff4088b3d80400"),
                Tuple.Create(0x441c30cL,"448b8eb80400004c8d0506b6c30441ff"),
                Tuple.Create(0x445a346L,"488bb1000a00004885f60f84ab000000"),
                Tuple.Create(0x44817eaL,"488b9998000000488bf94885db0f84a8"),
            },null),
            new FourUiProfile("eta_schedule_bootstrap",new Tuple<long,string>[] {
                Tuple.Create(0x46ef060L,"40534883ec60488b05bbc80e074833c4"),
            },null),
            new FourUiProfile("vault_initial_result",new Tuple<long,string>[] {
                Tuple.Create(0x374fd80L,"4c8bdc534883ec4033c049896b084989"),
                Tuple.Create(0x4599140L,"44884c2420448844241848894c240855"),
                Tuple.Create(0x4a15920L,"4c8944241848894c2408535556574154"),
                Tuple.Create(0x4a16370L,"4885c90f841503000048895424105641"),
                Tuple.Create(0x4611cc0L,"48895c2408574883ec20488bd9e8ee35"),
                Tuple.Create(0x4081c30L,"48895c24084889742410574883ec2048"),
                Tuple.Create(0x6fa8c20L,"4883ec288b41084c8bc1c1e804a80175"),
            },null),
            new FourUiProfile("outpost_cached_marker",new Tuple<long,string>[] {
                Tuple.Create(0x4c135b0L,"4885d20f846f03000048895c24185648"),
                Tuple.Create(0x39d2200L,"4c8bdc4883ec78488b056ab248084885"),
                Tuple.Create(0x36df600L,"4c8bdc4883ec78488b05cadb76084885"),
                Tuple.Create(0x3cd14c0L,"40534883ec20e8f52ccdff488bd84883"),
                Tuple.Create(0x5085370L,"4c8bdc498953104d8943184d894b2053"),
                Tuple.Create(0x4e7b570L,"48895c240848896c2410488974241857"),
            },null),
        };

        internal const string PaintPreviewLookupProfileError = "染料预览列表原生签名缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] PaintPreviewLookupSignatures =
        {
            Tuple.Create(0x49512e0L, "4055535641564157488bec4883ec704c"),
            Tuple.Create(0x49513a5L, "e836864cff4c8bf84885c074294863f7"),
        };
        internal const string CosmeticShopProfileError = "服装与染色商城原生签名缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] CosmeticShopSignatures =
        {
            Tuple.Create(0x49708d0L, "4885d20f849d04000055564155488bec"),
            Tuple.Create(0x4970d80L, "4885d20f84990400005541564157488d"),
            Tuple.Create(0x4951e70L, "48895c2418488974242055574156488d"),
            Tuple.Create(0x41ae9b0L, "48895c24184c894c2420555657415441"),
            Tuple.Create(0x41aee8dL, "e88e40540084c00f859d000000488b06"),
            Tuple.Create(0x49709e1L, "e8cadf83ff8b5dd8eb0c8bdf48897dd0"),
            Tuple.Create(0x4970e40L, "e88b8a4aff4885c00f84a903000033c0"),
            Tuple.Create(0x4951f2bL, "e8b07a4cff4885c07434488b8e780700"),
        };
        internal const string ShopSlotProfileError = "礼包栏位原生签名缺失、重复、顺序错误或不匹配。";
        internal static readonly Tuple<long,string>[] ShopSlotSignatures =
        {
            Tuple.Create(0x4df8560L, "40555741544156488d6c24e84881ec18"),
            Tuple.Create(0x4176d00L, "48895c2408574883ec30488bb9180300"),
            Tuple.Create(0x4176490L, "48895c241848897c242041564883ec30"),
            Tuple.Create(0x418e1b0L, "8b81b00400004c8bd9440fb6d23b81dc"),
            Tuple.Create(0x17ba2c0L, "448b49044585c974448b0185c0783e3b"),
            Tuple.Create(0x4176a70L, "8b81980200004c8bc93b81c402000074"),
            Tuple.Create(0x4df8af1L, "e80ae237ff84c00f84980000004883c3"),
            Tuple.Create(0x4176d22L, "e869f7ffffb203488bcf488bd8e87c74"),
            Tuple.Create(0x4176d2fL, "e87c740100394308488d4c24200f9cc3"),
        };
        // Exact30 source hashes pin the reviewed578 byte guards,341 required
        // plus10 optional entries and209 raw/203 unique slots; never count-only.
        internal static readonly Dictionary<string,string> ReviewedNativeModuleHashes = new Dictionary<string,string>(StringComparer.Ordinal)
        {
            { "tools/launcher_exception_observer.js", "05e760d2bee7aba63399065e80d508391be1d4ea2b2ab8f8c4bcd6e8daaed114" },
            { "tools/launcher_event_router.js", "0513fedfa595c352649305798c77629ae7dae69a3ab8a1b7b13c41d88fc1471a" },
            { "tools/launcher_bridge.js", "3f87c76a198591477070df6c9dadf682696618bbcc3493496a706a252c86b430" },
            { "tools/launcher_name_display_bridge.js", "c61b0eddb82fabc19382d0285e57a360c5d015f0f6b11633a6d0c002c97ff0a0" },
            { "tools/launcher_title_creation_bridge.js", "488b66a951b09bbd6f3bbbf2d705eb95f039c9730b9edc76c1fbde273d77c990" },
            { "tools/launcher_progress_bridge.js", "9c2bcc7fc810723038acd75080d2025a142f6ddc3062fbcef60693437c6f571c" },
            { "tools/launcher_selection_bridge.js", "a17b097ad6f05c98ad41016d9c554543eb7c812b7da95249dcd43cd090087936" },
            { "tools/launcher_inventory_bridge.js", "5813cf0943589c0ca92189d80155746d3f32baf77252928f8b8c5abffda84a58" },
            { "tools/launcher_wheel_bridge.js", "24c9bfe2a1578759f84c7f088d64f89de237be561c441c1e5c8f4609a07edd01" },
            { "tools/launcher_boundary_bridge.js", "61df53a1011eb018f72cf90fd5e798d1b07a41fc71f1704858ff07e55c07f24c" },
            { "tools/launcher_mission_bridge.js", "2cdf5cf5a075c1258493803f434313d636706d39a6642a72737985d672bf364c" },
            { "tools/launcher_outpost_marker_bridge.js", "a6a1c80cf8bf337cbc9cf4fbf19a5ad53aa034517fb5aeec5e2de3100deca0ab" },
            { "tools/launcher_fortress_bridge.js", "c3010c553d07973ef2a2e587f60e6929b5e047a85f2f15e94655424288b64d7d" },
            { "tools/launcher_fortress_core_bridge.js", "89862984a78383b7bc1ca279097cc3836986abc8a27ef25ac72c1e1a03e96958" },
            { "tools/launcher_field_boss_bridge.js", "6ee94859c19331e0077a10f40ab5574a1815d05aead4a29239c1f66437c01599" },
            { "tools/launcher_wallcrasher_mode_bridge.js", "5871a71f22ed68ec66380812fa14942adb4e464099fe46e92e5d00d9452b1a2c" },
            { "tools/launcher_field_loot_bridge.js", "fce63b59649067403236b78593cf7d4343738e9a51bb47c73c9c3dd71a41013a" },
            { "tools/launcher_gameplay_observer.js", "31052dc9cf280c975eda47b5dcdc07f2572d8dd47f0d7231d077fc1b77bbf290" },
            { "tools/launcher_instance_bridge.js", "7014e83b53ab3dbc60cbe8c7828889e4b8cbb5713566ea077be6f0318a699eb4" },
            { "tools/launcher_instance_query_bridge.js", "c1d69b37989e7d52ee8aaaa421a3f6d25aedd897963626c8c9428cc10d10400c" },
            { "tools/launcher_session_bridge.js", "982bac7e46278b3466bad47ea7bfe19d6a261bda1a992326e851bc5046fe86d5" },
            { "tools/launcher_period_rewards_bridge.js", "7a0ef12ef8787d017389c59fdc0acf6c28517db953b8c75425bcbdcaa82e12a0" },
            { "tools/launcher_difficulty_bridge.js", "c8aed02411bd6cd2dc8422c428903ee6787eac371195ff29d1846a46091694b4" },
            { "tools/launcher_monet_bridge.js", "529b9e24e915e19945eb0afdeb962580d5db4d227be760e0aab8305c93e6227a" },
            { "tools/launcher_luna_bridge.js", "85ae94aaa8e16c27d5e308d1c260064276aa98c4b31739808ea3b0676f40c6c7" },
            { "tools/launcher_weapon_paint_bridge.js", "18c1c0a49f029285f14beb7fed66175eeb8d43108e2f060e18f797baa1e00388" },
            { "tools/launcher_void_vessel_bridge.js", "e003eaacf55811d02b919e91febe3f0224bcc99bcd8ca89ec6dd6c2c549d6af2" },
            { "tools/launcher_shop_bridge.js", "d17aee1c4af74b715005e0d7b7b9519471b066de86ab4af9f97a167fa701cff8" },
            { "tools/launcher_rotation_shop_bridge.js", "6a2dae22eb4b0e064428ba32cf46c03569d899218460fce2c7fd06fce9d3710b" },
            { "tools/launcher_world_observer.js", "fa72f4c969c649eda873c53741279cc90f7f703eee561c6e1c784537a53b5a28" },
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
            "backend/world_compat_786341.py", "backend/assets/native-entry-manifest-786341.json" };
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
                            ||new[]{"runtime.local.xml","update.local.xml","local-session.json","local-device.json","launcher-settings.json","world-profile-773919.json","world-profile-782063.json","world-profile-785335.json","world-profile-786341.json","migration-receipt.json","launcher-accounts.sqlite3","characters.sqlite3","accounts.sqlite3","m1-win64-shipping.exe"}.Contains(name)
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
            if (roster.Length != 307 || UpdateTrust.Number(input, "source_roster_count") != 307) throw new InvalidDataException("此版本要求完整307项源码锁。");
            foreach (object raw in roster)
            {
                var row = UpdateTrust.Object(raw); string relative = UpdateTrust.Text(row, "relative"), sha = UpdateTrust.Text(row, "sha256");
                string path = "backend/" + UpdatePaths.Relative(relative); UpdatePaths.ProgramPath(path);
                if (seen.ContainsKey(relative) || !UpdatePaths.IsHash(sha) || !files.ContainsKey(path) || files[path].Sha256 != sha) throw new InvalidDataException("源码成员缺失、重复或混入另一候选。");
                seen.Add(relative, sha);
            }
            string identity = SourceIdentity(seen);
            if (identity != UpdateTrust.Text(source, "final_source_identity_sha256") || identity != UpdateTrust.Text(input, "source_identity_sha256")) throw new InvalidDataException("完整源码身份与307项成员不一致。");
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
            var native = ReadObject(UpdatePaths.Child(candidate, "backend/assets/native-entry-manifest-786341.json"));
            ValidateReviewedNativeModules(native);
            var signatureContract = UpdateTrust.Object(native["signature_contract"]);
            if (UpdateTrust.Text(native, "target_client_sha256") != ReleaseIdentity.ClientSha256
                || UpdateTrust.Number(native,"target_client_revision") != 786341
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
                { "0x45af946", "488d55c0488bcee87edaffff41c68588" },
                { "0x7abdd60", "48894c24085355565741574883ec3048" }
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
                        candidate_kind="reviewed-independent-program-cohort",source_identity_sha256=UpdateTrust.Text(input,"source_identity_sha256"),source_members=307,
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
