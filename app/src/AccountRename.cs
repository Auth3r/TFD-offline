using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using System.Xml;

namespace Gpw.Client
{
    internal sealed class AccountRenameInfo
    {
        internal string Directory, GameName;
        internal long Uid;
    }
    internal sealed class AccountRenameResult
    {
        internal string GameName, Backup;
        internal bool Changed;
    }

    internal sealed partial class DirectLocalRuntime
    {
        private static string RenameField(XmlElement result, string name)
        {
            XmlNode node = result.SelectSingleNode(name);
            if (node == null) throw new IOException("昵称操作未返回完整结果，请查看本轮日志。");
            return node.InnerText;
        }
        internal AccountRenameInfo ReadSelectedAccountInfo()
        {
            string directory = SafePath.Local(SelectedSave);
            StartDirectCommand("account-info", directory);
            XmlElement result = AwaitProfileReceipt();
            long uid;
            if (!SafePath.Local(RenameField(result, "directory")).Equals(directory, StringComparison.OrdinalIgnoreCase)
                || !Int64.TryParse(RenameField(result, "uid"), NumberStyles.None, CultureInfo.InvariantCulture, out uid) || uid <= 0)
                throw new IOException("所选存档归属回读不一致，没有修改昵称。");
            return new AccountRenameInfo { Directory = directory, Uid = uid, GameName = RenameField(result, "game_name") };
        }
        internal AccountRenameResult RenameSelectedAccount(AccountRenameInfo expected, string name)
        {
            if (expected == null || !SafePath.Local(SelectedSave).Equals(expected.Directory, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("所选存档已变化，请重新读取当前存档。");
            var request = new Dictionary<string, object> {
                { "directory", expected.Directory }, { "expected_uid", expected.Uid },
                { "expected_name", expected.GameName }, { "new_name", name }
            };
            StartDirectCommand("rename-profile", new JavaScriptSerializer().Serialize(request));
            XmlElement result = AwaitProfileReceipt();
            bool changed;
            if (!SafePath.Local(RenameField(result, "directory")).Equals(expected.Directory, StringComparison.OrdinalIgnoreCase)
                || RenameField(result, "uid") != expected.Uid.ToString(CultureInfo.InvariantCulture)
                || RenameField(result, "old_game_name") != expected.GameName
                || !Boolean.TryParse(RenameField(result, "changed"), out changed))
                throw new IOException("昵称操作结果归属不一致，请重新读取当前存档并查看本轮日志。");
            string backup = RenameField(result, "backup");
            if (changed && (String.IsNullOrEmpty(backup) || !File.Exists(backup) || !SafePath.Within(SafePath.Local(backup), expected.Directory)))
                throw new IOException("昵称操作缺少有效的修改前备份，请查看本轮日志后再继续。");
            return new AccountRenameResult { GameName = RenameField(result, "game_name"), Backup = backup, Changed = changed };
        }
    }

    internal sealed partial class MainWindow
    {
        private TextBox nicknameInput;
        private Button nicknameSave, nicknameReload;
        private Label nicknameStatus;
        private AccountRenameInfo nicknameInfo;
        private string nicknameDirectory = "", nicknameDraft = "", nicknameMessage = "选择存档后可直接修改游戏昵称。";
        private long nicknameContext, nicknameVersion;
        private bool nicknameLoading, nicknameSaving, nicknameAttempted, projectingNickname, modernNicknamePage, nicknameNeedsReload;

        internal bool CanRenameSelectedAccount
        {
            get
            {
                try { return !runtimeBusy && !updateBusy && app.LocalRuntime.PythonBackendSelected
                    && !app.LocalRuntime.Lifecycle.Active && !app.LocalRuntime.OfflineExitConfirmationPending
                    && File.Exists(Path.Combine(app.LocalRuntime.SelectedSave, "launcher-accounts.sqlite3")); }
                catch (IOException) { return false; }
                catch (ArgumentException) { return false; }
            }
        }
        private bool CanEditNickname { get { return CanRenameSelectedAccount && !nicknameLoading && !nicknameSaving; } }
        private bool CanSaveNickname { get { return CanEditNickname && nicknameInfo != null && !String.IsNullOrWhiteSpace(nicknameDraft) && nicknameDraft != nicknameInfo.GameName; } }
        private void ObserveNicknameDirectory()
        {
            string directory = app.LocalRuntime.SelectedSave;
            if (String.Equals(directory, nicknameDirectory, StringComparison.OrdinalIgnoreCase)) return;
            nicknameDirectory = directory; nicknameContext++; nicknameVersion++;
            nicknameInfo = null; nicknameDraft = ""; nicknameAttempted = false; nicknameNeedsReload = false;
            nicknameMessage = "正在等待读取当前存档…";
        }
        private bool NicknameScopeMatches(long context, string directory)
        {
            return !IsDisposed && context == nicknameContext && String.Equals(directory, app.LocalRuntime.SelectedSave, StringComparison.OrdinalIgnoreCase);
        }
        private void InstallRenameControls()
        {
            Theme.Label(savesPage, "游戏昵称", "accountNicknameLabel", 0, 181, 780, 30, 12, true);
            nicknameInput = new TextBox { Name = "accountNicknameInput", AccessibleName = "游戏昵称，支持中文", MaxLength = 256,
                Location = new Point(0, 220), Size = new Size(420, 30), Font = Theme.Font(11, false),
                BackColor = Theme.Surface, ForeColor = Theme.Text, BorderStyle = BorderStyle.FixedSingle };
            savesPage.Controls.Add(nicknameInput);
            nicknameSave = Theme.Button(savesPage, "保存昵称", "accountNicknameSave", 436, 216, 128, true);
            nicknameReload = Theme.Button(savesPage, "重新读取当前存档", "accountNicknameReload", 580, 216, 216, false);
            nicknameStatus = Theme.Label(savesPage, nicknameMessage, "accountNicknameStatus", 0, 267, 796, 42, 10, false);
            nicknameStatus.ForeColor = Theme.Muted;
            nicknameInput.TextChanged += delegate { if (!projectingNickname) SetNicknameDraft(nicknameContext.ToString(CultureInfo.InvariantCulture), nicknameInput.Text); };
            nicknameSave.Click += async delegate { await SaveInlineNickname(nicknameContext.ToString(CultureInfo.InvariantCulture), nicknameInput.Text); };
            nicknameReload.Click += delegate { RequestNicknameLoad(true); };
            RefreshRenameControls();
        }
        private void RefreshRenameControls()
        {
            ObserveNicknameDirectory();
            if (nicknameInput != null)
            {
                projectingNickname = true;
                try { if (nicknameInput.Text != nicknameDraft) nicknameInput.Text = nicknameDraft; }
                finally { projectingNickname = false; }
                nicknameInput.Enabled = CanEditNickname;
                nicknameSave.Enabled = CanSaveNickname;
                nicknameReload.Visible = nicknameNeedsReload;
                nicknameReload.Enabled = CanRenameSelectedAccount && !nicknameLoading && !nicknameSaving;
                nicknameStatus.Text = nicknameMessage;
            }
            bool visible = ModernVisible ? modernNicknamePage : currentPage == "saves";
            if (visible && !nicknameAttempted && !nicknameLoading && !nicknameSaving && CanRenameSelectedAccount) RequestNicknameLoad(false);
        }
        private async void RequestNicknameLoad(bool force)
        {
            await LoadInlineNickname(force);
        }
        internal async Task LoadInlineNickname(bool force)
        {
            ObserveNicknameDirectory();
            if (nicknameLoading || nicknameSaving || !CanRenameSelectedAccount || (!force && nicknameAttempted)) return;
            long context = nicknameContext; string directory = nicknameDirectory;
            nicknameAttempted = true; nicknameLoading = true; nicknameNeedsReload = false; runtimeBusy = true;
            nicknameMessage = "正在读取当前游戏昵称…"; RenderRuntime();
            try
            {
                AccountRenameInfo info = await Task.Run(() => app.LocalRuntime.ReadSelectedAccountInfo());
                if (!NicknameScopeMatches(context, directory)) return;
                if (info == null || info.Uid <= 0 || !String.Equals(info.Directory, directory, StringComparison.OrdinalIgnoreCase))
                    throw new IOException("当前存档归属已变化，请重新读取当前存档。");
                bool sameAccount = nicknameInfo == null || nicknameInfo.Uid == info.Uid;
                bool keepDraft = sameAccount && nicknameDraft.Length > 0 && (nicknameInfo == null || nicknameDraft != nicknameInfo.GameName);
                if (!sameAccount) nicknameContext++;
                nicknameInfo = info; nicknameNeedsReload = false;
                if (!keepDraft) nicknameDraft = info.GameName;
                nicknameVersion++;
                nicknameMessage = keepDraft ? "已重新读取当前存档，正在编辑的昵称保留。" : "直接修改昵称后保存；保存前会自动备份。";
            }
            catch (Exception error)
            {
                if (NicknameScopeMatches(context, directory)) { nicknameNeedsReload = true; nicknameMessage = "读取未完成：" + error.Message; }
            }
            finally { nicknameLoading = false; runtimeBusy = false; if (!IsDisposed) RenderRuntime(); }
        }
        private void SetNicknameDraft(string context, string value)
        {
            ObserveNicknameDirectory();
            if (context != nicknameContext.ToString(CultureInfo.InvariantCulture) || !CanEditNickname || value == null || value.Length > 256) return;
            nicknameDraft = value;
            nicknameMessage = nicknameInfo != null && value == nicknameInfo.GameName ? "昵称没有变化。" : "尚未保存；保存前会自动备份。";
            RefreshRenameControls(); PushModernState();
        }
        internal async Task SaveInlineNickname(string context, string value)
        {
            ObserveNicknameDirectory();
            if (context != nicknameContext.ToString(CultureInfo.InvariantCulture) || !CanEditNickname || nicknameInfo == null || value == null || value.Length > 256) return;
            nicknameDraft = value;
            if (String.IsNullOrWhiteSpace(value)) { nicknameMessage = "请输入游戏昵称。"; RefreshRenameControls(); PushModernState(); return; }
            AccountRenameInfo expected = nicknameInfo;
            long generation = nicknameContext; string directory = nicknameDirectory;
            nicknameSaving = true; nicknameMessage = "正在备份并保存昵称…"; RefreshRenameControls(); PushModernState();
            try
            {
                AccountRenameResult result = await SaveSelectedAccountName(expected, value);
                if (!NicknameScopeMatches(generation, directory)) return;
                nicknameInfo = new AccountRenameInfo { Directory = expected.Directory, Uid = expected.Uid, GameName = result.GameName };
                nicknameDraft = result.GameName; nicknameVersion++;
                nicknameMessage = result.Changed ? "昵称已保存，下次进入游戏时生效。" : "昵称没有变化。";
            }
            catch (Exception error)
            {
                if (NicknameScopeMatches(generation, directory))
                {
                    nicknameInfo = null; nicknameNeedsReload = true;
                    nicknameMessage = "未保存：" + error.Message + " 请重新读取当前存档后再保存；输入内容已保留。";
                }
            }
            finally { nicknameSaving = false; if (!IsDisposed) RenderRuntime(); }
        }
        private object InlineNicknameState()
        {
            return new { context = nicknameContext.ToString(CultureInfo.InvariantCulture), version = nicknameVersion,
                value = nicknameDraft, status = nicknameMessage, loading = nicknameLoading, saving = nicknameSaving,
                canEdit = CanEditNickname, canSave = CanSaveNickname,
                showReload = nicknameNeedsReload, canReload = nicknameNeedsReload && CanRenameSelectedAccount && !nicknameLoading && !nicknameSaving };
        }
        internal async Task<AccountRenameResult> SaveSelectedAccountName(AccountRenameInfo expected, string name)
        {
            if (!CanRenameSelectedAccount) throw new InvalidOperationException("当前还有运行中的操作，请结束后再保存昵称。");
            runtimeBusy = true; RenderRuntime();
            try { return await Task.Run(() => app.LocalRuntime.RenameSelectedAccount(expected, name)); }
            finally { runtimeBusy = false; RenderRuntime(); }
        }
    }
}
