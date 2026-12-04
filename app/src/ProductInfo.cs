using System;

namespace Gpw.Client
{
    internal static partial class ProductInfo
    {
        public const string ProjectName = "TFD Offline";
        public const string ProjectChineseName = "第一后裔离线项目";
        public const string AboutEnglishName = "TFD · First Descendant Client";
        public const string AboutChineseName = "TFD · 第一后裔独立客户端";
        public const string Name = "TFD Launcher";
        public const string ChineseName = "第一后裔离线启动器";
        public const string GameVersion = Gpw.Updates.ReleaseIdentity.ClientRevision;
        public const string OriginalAuthor = "呵";
        public const string LauncherDeveloper = "狗屁王";
        public const string Maintainer = "狗屁王";
        public const string Contributors = "星*空、~";
        public const string OfficialUrl = "https://space.bilibili.com/56553122";
        public const string GitHubUrl = "https://github.com/" + Gpw.Updates.UpdateDefaults.GitHubRepository;
        public const int NoticeRevision = 2;
        public const string Credits = "原始代码作者：" + OriginalAuthor + "\r\n项目维护者：" + Maintainer + "\r\n项目贡献者：" + Contributors;
        public const string ProjectDescription = "本项目基于原有代码开展后续维护、功能修复与版本适配，致力于游戏保存与游戏体验的延续。\r\n\r\n我们尊重每一位开发者的劳动成果，并保留真实、完整的项目贡献记录。";
        public const string NoticeTitle = "免费分享声明";
        public const string FreeSharing = "本项目维护团队发布的客户端版本免费提供，不收取下载及使用费用。";
        public const string RefundNotice = "如果你通过第三方付费购买了本团队免费发布的版本，请向收费方申请退款。";
        public const string ResaleNotice = "我们不认可未经授权的商业转售及收费分发行为。";
        public const string CommunityNotice = "本项目为非官方社区项目，与游戏官方不存在隶属关系。";
        public const string Notice = FreeSharing + "\r\n\r\n下载及后续更新渠道：\r\n" + OfficialUrl + "\r\n\r\n" + RefundNotice + "\r\n\r\n" + ResaleNotice + "\r\n\r\n" + CommunityNotice;
        public const string License = "本版本供本地使用与评审，免费分享不等同于授予开源许可。\r\n运行组件：Windows / Microsoft .NET Framework、CPython 与 Frida；各自许可随组件保留。\r\n不打包游戏资源或字体。";
    }
}
