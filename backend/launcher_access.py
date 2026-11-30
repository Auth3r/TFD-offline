"""启动器本地账号：只有一个登录框，首次使用的账号自动创建。

开源版没有注册码、没有试玩码，也不再向授权服务器登记任何东西。
"""

import threading
import tkinter as tk
from tkinter import ttk


class LauncherAccess:
    def register_account(self):
        """创建本地账号：与登录等价，只是明确提示“首次使用即建号”。"""
        if self.busy or self.child or self.account or self.closing:
            return
        existing = getattr(self, 'registration_dialog', None)
        if existing is not None and existing.winfo_exists():
            existing.lift(); return
        dialog = tk.Toplevel(self.window); self.registration_dialog = dialog
        dialog.title('创建本地账号'); dialog.transient(self.window); dialog.resizable(False, False)
        form = ttk.Frame(dialog, padding=20); form.pack(fill='both', expand=True)
        ttk.Label(form, text='设置账号密码即可开始，账号只保存在这台电脑上。').grid(row=0, column=0, columnspan=2, pady=(0, 14))
        values = {name: tk.StringVar(value=self.username.get() if name == 'username' else '')
                  for name in ('username', 'password', 'confirm')}
        for row, (name, label) in enumerate((('username', '账号（3–32 位）'), ('password', '密码（8–128 位）'),
                                             ('confirm', '确认密码')), 1):
            ttk.Label(form, text=label).grid(row=row, column=0, padx=(0, 12), pady=8, sticky='w')
            ttk.Entry(form, textvariable=values[name], show='●' if name in ('password', 'confirm') else '',
                      width=42).grid(row=row, column=1, pady=8)
        feedback = tk.StringVar()
        ttk.Label(form, textvariable=feedback, wraplength=440).grid(row=4, column=0, columnspan=2, pady=8)

        def submit():
            if self.busy: return
            data = {name: var.get() for name, var in values.items()}
            if data['password'] != data['confirm']:
                feedback.set('两次密码输入不一致。'); return
            if not data['username'].strip() or not 8 <= len(data['password']) <= 128:
                feedback.set('请填写账号和 8–128 位密码。'); return
            dialog.grab_release(); dialog.destroy(); self.registration_dialog = None
            self.access_worker('create', data)

        ttk.Button(form, text='创建并登录', command=submit).grid(row=5, column=0, columnspan=2, sticky='ew', pady=(8, 0))
        dialog.grab_set()

    def access_worker(self, mode, values):
        if self.busy or self.child or self.closing: return
        self.busy = True
        self.login_button.configure(state='disabled')
        self.status.set('正在创建本地账号…' if mode == 'create' else '正在验证本地账号…')
        self.password.set('')

        def worker():
            client = None
            try:
                from local_licensing import LocalLicenseClient
                from runtime_content import bind_authorized
                client = LocalLicenseClient(ROOT, self.accounts.root)
                client.login(values['username'], values['password'])
                if self.closing:
                    client.close(); self.events.put(('login_error', '')); return
                bind_authorized(client).info()
                self.license_client = client
                self.events.put(('login', client.account))
            except Exception as exc:
                if client: client.close()
                self.events.put(('login_error', str(exc)))
            finally:
                values.clear()

        threading.Thread(target=worker, daemon=True).start()


from app_paths import APP_DIR as ROOT
