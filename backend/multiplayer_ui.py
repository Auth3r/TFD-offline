"""Local pairing and hub administration dialog. Never launches the game."""
import asyncio
import threading
import tkinter as tk
from tkinter import ttk
from multiplayer_config import decode_pairing, encode_pairing, load, save, disable
from multiplayer_host import HubInstallation


def open_settings(launcher):
    if not launcher.account or launcher.child or launcher.busy:
        launcher.status.set('请先登录，并在停止游戏后设置联机。')
        return
    existing = getattr(launcher, 'multiplayer_window', None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        return
    account = launcher.account
    stored = load(launcher.accounts.root, account.account_id)
    window = tk.Toplevel(launcher.window)
    launcher.multiplayer_window = window
    window.title('联机设置'); window.geometry('660x540'); window.transient(launcher.window)
    window.resizable(False, False)
    book = ttk.Notebook(window); book.pack(fill='both', expand=True, padx=16, pady=16)
    join = ttk.Frame(book, padding=14); host = ttk.Frame(book, padding=14)
    book.add(join, text='连接联机服务'); book.add(host, text='本机联机服务')
    message = tk.StringVar(value='配对后，在游戏原有的组队和聊天界面操作。')
    ttk.Label(window, textvariable=message, wraplength=620).pack(fill='x', padx=20, pady=(0,16))
    code = tk.StringVar(value=encode_pairing(stored['pairing']) if stored else '')
    enabled = tk.BooleanVar(value=bool(stored and stored['enabled']))
    advertise = tk.StringVar(value=stored['advertise_address'] if stored else '')
    game_port = tk.StringVar(value=str(stored['game_port'] if stored else 17777))
    ttk.Checkbutton(join, text='启动游戏时连接已配对的服务', variable=enabled).pack(anchor='w', pady=(0,12))
    ttk.Label(join, text='管理员提供的配对码').pack(anchor='w')
    ttk.Entry(join, textvariable=code, show='●').pack(fill='x', pady=(4,12))
    ttk.Label(join, text='本机作为房主时，其他玩家能连接的地址（IP 或域名）').pack(anchor='w')
    ttk.Entry(join, textvariable=advertise).pack(fill='x', pady=(4,12))
    ttk.Label(join, text='本机游戏端口（UDP）').pack(anchor='w')
    ttk.Entry(join, textvariable=game_port).pack(fill='x', pady=(4,12))
    ttk.Label(join, text='同一服务内的玩家才能组队和聊天。单人入口仍保持单人。', wraplength=570).pack(anchor='w', pady=8)

    def writable():
        if launcher.account != account or launcher.child or launcher.busy or launcher.closing:
            raise ValueError('账号或游戏状态已改变，请停止游戏后重新打开设置。')

    def guarded(action):
        def run():
            try:
                writable(); action()
            except Exception as exc:
                message.set(str(exc))
        return run

    def commit():
        if not enabled.get():
            disable(launcher.accounts.root, account.account_id)
        else:
            save(launcher.accounts.root, account.account_id, code.get(), enabled=True,
                 advertise_address=advertise.get().strip(), game_port=int(game_port.get()))
        message.set('联机设置已保存，下次启动游戏生效。')

    buttons = ttk.Frame(join); buttons.pack(fill='x', pady=8)
    ttk.Button(buttons, text='保存设置', command=guarded(commit)).pack(side='left')
    testing = False
    outcomes = []
    def test():
        nonlocal testing
        if testing:
            return
        pairing = decode_pairing(code.get()); testing = True; message.set('正在验证联机服务和配对身份…')
        async def probe():
            from multiplayer_transport import HubClient
            from build_info import CLIENT_SHA256, OFFLINE_REVISION
            client = HubClient()
            try:
                welcome = await client.connect(pairing['host'], pairing['port'], pairing['fingerprint'],
                    pairing['credential'], CLIENT_SHA256 + ':' + OFFLINE_REVISION)
                return '配对成功，联机昵称：' + welcome['name']
            finally:
                await client.close()
        def worker():
            try: outcomes.append(asyncio.run(probe()))
            except Exception as exc:
                outcomes.append('联机协议版本不一致，请将联机服务和所有玩家启动器一起升级。'
                    if getattr(exc, 'code', None) == 'protocol_mismatch'
                    else '连接失败，请核对配对码、服务状态及网络。')
        threading.Thread(target=worker, daemon=True).start()
    ttk.Button(buttons, text='验证配对', command=guarded(test)).pack(side='left', padx=10)

    installation = HubInstallation(launcher.accounts.root / 'multiplayer-hub')
    value = installation.read() if installation.path.exists() else {}
    address = tk.StringVar(value=value.get('address', ''))
    listen_port = tk.StringVar(value=str(value.get('port', 17443)))
    nickname = tk.StringVar(value=account.username[:40])
    ttk.Label(host, text='服务地址（局域网填本机局域网 IP；公网填外部可达地址）').pack(anchor='w')
    ttk.Entry(host, textvariable=address).pack(fill='x', pady=(4,10))
    ttk.Label(host, text='服务端口（TCP）').pack(anchor='w')
    ttk.Entry(host, textvariable=listen_port).pack(fill='x', pady=(4,10))
    ttk.Label(host, text='签发配对码的玩家昵称（每位玩家各用一个）').pack(anchor='w')
    ttk.Entry(host, textvariable=nickname).pack(fill='x', pady=(4,10))
    output = tk.StringVar()
    ttk.Entry(host, textvariable=output, state='readonly').pack(fill='x', pady=(4,10))
    ttk.Label(host, text='配对码需由你交给对应玩家。公网服务需放行所选 TCP 端口；房主需放行游戏 UDP 端口。', wraplength=570).pack(anchor='w')
    host_buttons = ttk.Frame(host); host_buttons.pack(fill='x', pady=12)
    def initialize():
        installation.initialize(address.get().strip(), int(listen_port.get()))
        message.set('本机联机服务已创建，可以为玩家签发配对码。')
    def issue(rotate=False):
        output.set(installation.issue(nickname.get(), rotate=rotate))
        message.set('配对码已生成，请复制交给对应玩家。')
    ttk.Button(host_buttons, text='创建服务', command=guarded(initialize)).pack(side='left')
    ttk.Button(host_buttons, text='签发配对码', command=guarded(issue)).pack(side='left', padx=6)
    ttk.Button(host_buttons, text='重新签发', command=guarded(lambda: issue(True))).pack(side='left')
    def use_local():
        p = decode_pairing(output.get()); p['host'] = '127.0.0.1'
        code.set(encode_pairing(p)); enabled.set(True)
        advertise.set(address.get().strip()); commit(); book.select(join)
    ttk.Button(host_buttons, text='本机使用此码', command=guarded(use_local)).pack(side='left', padx=6)
    controls = ttk.Frame(host); controls.pack(fill='x')
    def start_host():
        if not installation.path.exists():
            raise ValueError('请先创建本机联机服务。')
        from multiplayer_host import HubProcess
        process = getattr(launcher, 'multiplayer_host', None)
        if process is not None and process.running:
            message.set('本机联机服务已在运行。'); return
        launcher.multiplayer_host = HubProcess(installation.folder)
        launcher.multiplayer_host.start()
        message.set('正在启动本机联机服务…')
    def stop_host():
        process = getattr(launcher, 'multiplayer_host', None)
        if process is not None:
            process.stop()
        message.set('已请求停止本机联机服务。')
    ttk.Button(controls, text='启动服务', command=guarded(start_host)).pack(side='left')
    ttk.Button(controls, text='停止服务', command=guarded(stop_host)).pack(side='left', padx=6)
    def revoke():
        installation.revoke(nickname.get()); output.set(''); message.set('此玩家的联机凭据已撤销。')
    ttk.Button(controls, text='撤销此玩家配对', command=guarded(revoke)).pack(side='left')
    last_host = None
    def poll():
        nonlocal testing, last_host
        if not window.winfo_exists():
            return
        if outcomes:
            message.set(outcomes.pop()); testing = False
        process = getattr(launcher, 'multiplayer_host', None)
        if process is not None and process.state != last_host:
            last_host = process.state
            if process.state == 'ready': message.set('本机联机服务已启动。')
            elif process.state == 'error': message.set('本机联机服务启动失败，请检查配置和端口占用。')
        window.after(200, poll)
    window.after(200, poll)
