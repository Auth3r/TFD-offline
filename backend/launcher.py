"""Licensed desktop launcher with persistent local login and isolated saves."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from launcher_accounts import Accounts, InstanceLock
from launcher_ui import LauncherView
from launcher_access import LauncherAccess
from launcher_branding import BrandingSync, GROUP_WATERMARK, DEFAULT_GROUP

from app_paths import APP_DIR
ROOT = APP_DIR
CLIENT_EXE_ENV = 'TFD_CLIENT_EXE'
# Common Steam layouts, checked only when no path is configured or chosen yet.
CLIENT_EXE_CANDIDATES = ()


def default_client_exe():
    """Resolve a client path without pinning one machine's install layout into the code."""
    configured = os.environ.get(CLIENT_EXE_ENV, '').strip()
    if configured: return configured
    for candidate in CLIENT_EXE_CANDIDATES:
        if Path(candidate).is_file(): return candidate
    return ''


DEFAULT_EXE = default_client_exe()


class Launcher(LauncherAccess, BrandingSync, LauncherView):
    def __init__(self, window, data, exe=None):
        self.window = window
        self.accounts = Accounts(data)
        self.lock = InstanceLock(data)
        self.events = queue.Queue()
        self.account = None
        self.child = None
        self.busy = False
        self.closing = False
        self.gm_tool = None
        self.license_client = None
        self.diagnostics_uploading = False
        self.config_path = self.accounts.root / 'launcher-settings.json'
        self.config = {}
        if self.config_path.exists():
            try: self.config = json.loads(self.config_path.read_text(encoding='utf8'))
            except (ValueError, OSError): pass
        self.username = tk.StringVar(value=self.config.get('username', ''))
        self.password = tk.StringVar()
        self.exe = tk.StringVar(value=(exe or '').strip() or self.config.get('exe') or DEFAULT_EXE)
        self.status = tk.StringVar(value='输入账号密码登录；首次使用的新账号会自动创建。')
        self.profile_text = tk.StringVar(value='每个账号拥有独立存档')
        self.save_text = tk.StringVar()
        self.branding_text=tk.StringVar(value=GROUP_WATERMARK)
        self.group_text=tk.StringVar(value='')
        self.access_text=tk.StringVar(value='本地模式：公开、私人副本均为单人进入')
        self.diagnostics_enabled = tk.BooleanVar(value=bool(self.config.get('diagnostics_enabled', False)))
        self.diagnostics_enabled.trace_add('write', lambda *_: self.settings())
        try:
            self.build_ui()
        except Exception:
            self.lock.close()
            raise
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.window.after(80, self.poll)
        self.window.after(250, self.restore_authorization)
        self.window.after(300000, self.retry_diagnostics)
        self.window.after(1000,self.sync_branding)
        from app_process import watch_onefile_parent
        watch_onefile_parent(lambda: self.events.put(('parent_exit', None)))

    def settings(self):
        value = {'username': self.username.get().strip(), 'exe': self.exe.get().strip(),
                 'diagnostics_enabled': self.diagnostics_enabled.get()}
        if self.config_path.exists():
            backups = self.accounts.root / 'settings-backups'; backups.mkdir(exist_ok=True)
            shutil.copy2(self.config_path, backups / (datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.json'))
        temp = self.config_path.with_suffix('.json.tmp')
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        temp.replace(self.config_path)

    def login(self):
        if self.busy or self.child or self.closing: return
        self.busy = True; self.login_button.configure(state='disabled')
        self.status.set('正在验证账号…')
        username, password = self.username.get(), self.password.get()
        self.password.set('')
        def worker():
            client=None
            try:
                from local_licensing import LocalLicenseClient
                client = LocalLicenseClient(ROOT, self.accounts.root)
                client.login(username, password)
                if self.closing:
                    client.close(); self.events.put(('login_error', '')); return
                from runtime_content import bind_authorized
                bind_authorized(client).info()
                self.license_client = client
                self.events.put(('login', client.account))
            except Exception as exc:
                if client:client.close()
                self.events.put(('login_error', str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def restore_authorization(self):
        if self.busy or self.closing or not (self.accounts.root/'licensing/local-session.json').exists(): return
        self.busy=True; self.login_button.configure(state='disabled'); self.status.set('正在恢复本地登录记录…')
        def worker():
            client=None
            try:
                from local_licensing import LocalLicenseClient
                client=LocalLicenseClient(ROOT,self.accounts.root); claims=client.restore()
                if self.closing:
                    client.close(); self.events.put(('login_error','')); return
                if not claims: raise ValueError('请输入账号和密码。')
                from runtime_content import bind_authorized
                bind_authorized(client)
                self.license_client=client; self.events.put(('login',client.account))
            except Exception as exc:
                if client:client.close()
                self.events.put(('login_error',str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def logged_in(self, account):
        self.account = account; self.username.set(account.username)
        self.settings()
        store = self.accounts.open_save(account,repair=False)
        with store.connection() as db: count = db.execute('SELECT count(*) FROM characters').fetchone()[0]
        self.profile_text.set(account.username)
        self.save_text.set('新存档：请在游戏内创建角色。' if count == 0 else f'已有 {count} 个角色，继续此账号的存档。')
        self.status.set('已登录。游戏数据已内置，可直接启动。')
        self.show_account(True)
        self.release_content_memory()

    def release_content_memory(self):
        # This is the UI process only. The game's separate runtime keeps its
        # hot caches; clearing those on a timer would make equipment slower.
        from runtime_content import clear_caches
        clear_caches()
        import gc
        gc.collect()

    def gm_closed(self):
        self.gm_tool=None
        self.release_content_memory()
        # Run once more after GMTool.close() has returned and released self.
        import gc
        self.window.after_idle(gc.collect)

    def browse(self):
        result = filedialog.askopenfilename(title='选择 M1-Win64-Shipping.exe', filetypes=[('游戏程序', '*.exe')], parent=self.window)
        if result: self.exe.set(result)

    def open_multiplayer(self):
        try:
            from multiplayer_ui import open_settings
            open_settings(self)
        except Exception as exc:
            self.status.set('联机设置打开失败：' + str(exc))

    def open_gm(self):
        if not self.account:
            self.status.set('请先登录账号，再打开 GM 工具。'); return
        if self.gm_tool and not self.gm_tool.closed:
            self.gm_tool.window.deiconify(); self.gm_tool.window.lift(); return
        if self.child:
            self.status.set('请先停止游戏，再打开 GM 工具。'); return
        try:
            from runtime_content import check_connection
            check_connection()
            from gm_tool import GMTool
            account = self.account
            from storage import Store
            # Opening a viewer must not run grants/repairs against a live game.
            store = Store(self.accounts.save_path(account))
            with store.connection() as db: uid = db.execute('SELECT uid FROM accounts').fetchone()[0]
            from save_migration import SaveMigration
            def writable():
                if self.child or self.busy or self.account!=account or self.closing:return False
                try:self.license_client.validate_local();return True
                except Exception:return False
            migration=SaveMigration(self.accounts,ROOT,writable)
            self.gm_tool = GMTool(self.window, store, uid, account.username,writable,
                                 on_closed=self.gm_closed,migration=migration,on_migrated=self.migration_completed)
        except Exception as exc:
            self.status.set('GM 工具打开失败：' + str(exc))

    def migration_completed(self,result):
        if self.account and self.accounts.save_path(self.account)==Path(result['目标存档']):
            count=result['角色数']
            self.save_text.set('新存档：请在游戏内创建角色。' if count==0 else f'已有 {count} 个角色，继续此账号的存档。')
        self.status.set('存档已迁入账号 '+result['目标账号']+'，下次进入游戏生效。')

    def start(self):
        if not self.account or self.child or self.busy: return
        if not self.license_client:
            self.status.set('请先登录本地账号。'); return
        self.busy = True; self.start_button.configure(state='disabled')
        self.switch_button.configure(state='disabled')
        self.status.set('正在校验本地账号和内置游戏数据…')
        def authorize():
            try:
                self.license_client.validate_local()
                from runtime_content import check_connection
                check_connection()
                self.events.put(('authorized_start', None))
            except Exception as exc: self.events.put(('authorization_error', str(exc)))
        threading.Thread(target=authorize, daemon=True).start()

    def start_authorized(self):
        if self.closing or not self.account or self.child or not self.license_client: return
        exe = Path(self.exe.get().strip())
        if not exe.is_file() or exe.name.lower() != 'm1-win64-shipping.exe':
            self.status.set('请先选择正确的 M1-Win64-Shipping.exe。'); return
        try:
            import frida  # Fail before creating a child or opening the game.
            self.settings()
            self.release_content_memory()
            config = {'exe': str(exe), 'data': str(self.accounts.root), 'account_id': self.account.account_id,
                      'username': self.account.username, 'ticket': secrets.token_urlsafe(36),
                      'authorization': self.license_client.runtime_session()}
            from app_process import child_command, child_environment
            self.child = subprocess.Popen(child_command('runtime'),
                cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding='utf8', env=child_environment(), creationflags=subprocess.CREATE_NO_WINDOW)
            self.child.stdin.write(json.dumps(config, ensure_ascii=False) + '\n'); self.child.stdin.flush()
            child = self.child
            def read():
                for line in child.stdout:
                    try: self.events.put(('runtime', json.loads(line)))
                    except ValueError: pass
                code = child.wait(); self.events.put(('exit', code))
            def drain_errors():
                # stderr is drained to avoid pipe deadlocks. Never contains a password.
                for line in child.stderr:
                    self.events.put(('runtime_error', line.strip()[-500:]))
            threading.Thread(target=read, daemon=True).start()
            threading.Thread(target=drain_errors, daemon=True).start()
            self.start_button.configure(state='disabled'); self.switch_button.configure(state='disabled')
            self.stop_button.configure(state='normal'); self.browse_button.configure(state='disabled')
            self.path_entry.configure(state='disabled')
            self.status.set('正在启动本地服务与游戏…')
        except ImportError:
            self.status.set('缺少 Frida。请先运行服务端目录内的 install-launcher.bat。')
        except Exception as exc:
            if self.child and self.child.stdin: self.child.stdin.close()
            self.child = None; self.status.set(str(exc))

    def stop(self):
        if self.child and self.child.poll() is None:
            self.stop_button.configure(state='disabled'); self.status.set('正在关闭游戏与服务，保留已提交的存档…')
            child = self.child
            if getattr(self, '_stop_requested_child', None) is child: return
            self._stop_requested_child = child
            def request_stop():
                try: child.stdin.write('stop\n'); child.stdin.flush()
                except (BrokenPipeError, OSError, ValueError): pass
            threading.Thread(target=request_stop, daemon=True, name='launcher-stop').start()

    def logout(self):
        if self.child or self.busy: return
        if self.gm_tool and not self.gm_tool.closed: self.gm_tool.close()
        self.gm_tool = None
        if self.license_client: self.license_client.forget()
        from runtime_content import unbind
        unbind()
        self.license_client = None
        self.account = None; self.show_account(False)
        self.status.set('输入另一个账号和密码。'); self.pass_entry.focus_set()

    def upload_diagnostics(self):
        if self.diagnostics_uploading or not self.diagnostics_enabled.get() or not self.license_client: return
        self.diagnostics_uploading = True
        client = self.license_client
        def upload():
            try:
                from launcher_bug_reports import upload_pending
                upload_pending(client)
            except Exception:
                pass  # Keep the bounded queue for the next successful login/run.
            finally: self.events.put(('diagnostics_upload_complete',None))
        threading.Thread(target=upload, daemon=True).start()

    def retry_diagnostics(self):
        if self.closing: return
        self.upload_diagnostics()
        self.window.after(300000,self.retry_diagnostics)

    def check_connection(self):
        if self.busy:return
        self.busy=True;self.connection_button.configure(state='disabled');self.login_button.configure(state='disabled')
        self.status.set('正在检查本地账号与内置数据…')
        def worker():
            try:
                from local_licensing import LocalLicenseClient
                client=self.license_client or LocalLicenseClient(ROOT,self.accounts.root)
                client.connection_check(force=True)
                self.events.put(('connection_result','本地模式：无需联网，账号与数据均在本机。'))
            except Exception as exc:self.events.put(('connection_result',str(exc)))
        threading.Thread(target=worker,daemon=True).start()



    def close(self):
        if self.closing: return
        self.closing = True
        # Hide every launcher-owned window immediately, including modal dialogs.
        # The event loop continues draining the runtime until it has saved/exited.
        for widget in self.window.winfo_children():
            if isinstance(widget, tk.Toplevel): widget.withdraw()
        self.window.withdraw()
        video = getattr(self, 'video_background', None)
        if video is not None: video.close()
        clients = tuple({id(c): c for c in (self.license_client,
                        getattr(self, 'branding_client', None)) if c is not None}.values())
        hub = getattr(self, 'multiplayer_host', None)
        def cleanup():
            for client in clients:
                try: client.close()
                except Exception: pass
            if hub is not None:
                try: hub.stop()
                except Exception: pass
        threading.Thread(target=cleanup, daemon=True, name='launcher-cleanup').start()
        if self.child: self.stop()
        elif not self.busy: self.lock.close(); self.destroy_view()

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind=='branding':self.apply_branding(value)
                elif kind=='branding_done':self.branding_sync_busy=False
                elif kind=='connection_result':
                    self.busy=False;self.connection_button.configure(state='normal');self.login_button.configure(state='normal')
                    self.status.set(value)
                    if not self.closing:self.show_status_details()
                elif kind in ('login', 'login_error'):
                    self.busy = False; self.login_button.configure(state='normal')
                    if not self.closing:
                        if kind == 'login': self.logged_in(value); self.upload_diagnostics()
                        else: self.status.set(value)
                elif kind == 'runtime':
                    if value['event'] in ('status', 'error'): self.status.set(value['text'])
                    elif value['event'] == 'started': self.status.set('游戏已启动，正在连接当前账号的本地服务…')
                    elif value['event'] == 'stopped' and self.diagnostics_enabled.get():
                        from build_info import OFFLINE_REVISION
                        from launcher_bug_reports import enqueue
                        enqueue(self.accounts.root, value['log'], OFFLINE_REVISION)
                        self.upload_diagnostics()
                elif kind in ('authorized_start','authorization_error'):
                    self.busy=False; self.start_button.configure(state='normal')
                    self.switch_button.configure(state='normal')
                    if not self.closing:
                        if kind=='authorized_start': self.start_authorized()
                        elif kind=='authorization_error': self.status.set(value)
                elif kind=='diagnostics_upload_complete': self.diagnostics_uploading=False
                elif kind == 'parent_exit':
                    self.close()
                    if not self.child and not self.busy: return
                elif kind == 'runtime_error': self.status.set('启动失败：' + value)
                elif kind == 'exit':
                    self.child = None
                    self.trial_notice=None
                    self.start_button.configure(state='normal'); self.switch_button.configure(state='normal')
                    self.stop_button.configure(state='disabled'); self.browse_button.configure(state='normal')
                    self.path_entry.configure(state='normal')
                    if value == 0: self.status.set('游戏已退出。存档保存在当前账号目录，可以重新启动或切换账号。')
        except queue.Empty: pass
        except Exception as exc: self.status.set('启动器错误：' + str(exc))
        if self.closing and not self.child and not self.busy:
            self.lock.close(); self.destroy_view(); return
        self.window.after(80, self.poll)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'data/launcher')
    parser.add_argument('--exe', metavar='PATH', help='M1-Win64-Shipping.exe 路径；也可用环境变量 TFD_CLIENT_EXE 预设')
    args = parser.parse_args()
    root = tk.Tk()
    # Never expose the undecorated background before all controls exist.
    root.withdraw()
    try: app = Launcher(root, args.data, exe=args.exe)
    except Exception as exc:
        try: messagebox.showerror('启动器', str(exc), parent=root)
        finally: root.destroy()
        return 1
    root.deiconify()
    root.mainloop(); return 0


if __name__ == '__main__': sys.exit(main())
