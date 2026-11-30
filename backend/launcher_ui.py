"""Borderless cinematic presentation for the existing account launcher."""
import ctypes
import os
from functools import partial
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageTk


ASSETS = Path(__file__).resolve().parent / 'assets'
BASE_SIZE = (1080, 660)
PANEL = '#112533'
TEXT = '#eef6fa'
MUTED = '#a0b7c5'
ACCENT = '#7ddedc'
ACCENT_TEXT = '#9eeae7'
SECONDARY = '#203b4b'
SECONDARY_HOVER = '#2b4b5c'
INPUT = '#0a1b28'
LINE = '#304956'
FOOTER = '#0b1b27'
# The release notice imports these legacy palette names.
SOFT_YELLOW = SECONDARY
HOVER_YELLOW = SECONDARY_HOVER


def _compose_video(image, size, matte, shade):
    picture = ImageOps.fit(image, size, method=Image.Resampling.BILINEAR)
    return Image.composite(matte, picture, shade)


class _CanvasText:
    """Text control drawn on the video, retaining command/state/StringVar behavior."""
    def __init__(self, canvas, x, y, text, font, color=TEXT, command=None, variable=None,
                 anchor='w', width=0):
        self.canvas = canvas
        self.command = command
        self.variable = None
        self.trace = None
        self.item = canvas.create_text(x, y, text=text, anchor=anchor, width=width,
            font=font, fill=color, activefill=ACCENT_TEXT if command else color,
            disabledfill='#607c8c', justify='left', tags=('canvas-action',) if command else ())
        if command:
            canvas.tag_bind(self.item, '<Button-1>', self._clicked)
            canvas.tag_bind(self.item, '<Enter>', lambda event: canvas.configure(cursor='hand2'))
            canvas.tag_bind(self.item, '<Leave>', lambda event: canvas.configure(cursor=''))
        if variable is not None:
            self.configure(textvariable=variable)

    def _clicked(self, event):
        self.canvas.after_idle(self.invoke)
        return 'break'

    def invoke(self):
        if self.command and self.canvas.itemcget(self.item, 'state') not in ('hidden', 'disabled'):
            return self.command()

    def configure(self, **options):
        if 'textvariable' in options:
            if self.variable is not None and self.trace is not None:
                self.variable.trace_remove('write', self.trace)
            self.variable = options.pop('textvariable')
            self.trace = self.variable.trace_add('write', self._refresh)
            options['text'] = self.variable.get()
        if 'foreground' in options: options['fill'] = options.pop('foreground')
        if options: self.canvas.itemconfigure(self.item, **options)

    config = configure

    def _refresh(self, *args):
        self.canvas.itemconfigure(self.item, text=self.variable.get())


class _GlassSurface:
    """Video-backed ttk skin; the entry/button keeps its native editing and input."""
    def __init__(self, view, x, y, width, height, button=False, grey=False):
        self.view = view
        self.button = button
        self.widget = None
        self.box = (view.px(x), view.px(y), view.px(x) + view.px(width), view.px(y) + view.px(height))
        size = (view.px(width), view.px(height))
        self.layers = {}
        if grey:
            # 账号/密码输入框：实心灰底，不再让背景视频透出来。
            tones = {'normal': (60, 66, 73, 255), 'active': (69, 76, 84, 255),
                     'focus': (76, 84, 93, 255), 'pressed': (52, 58, 64, 255),
                     'disabled': (40, 45, 50, 255)}
            for state, fill in tones.items():
                layer = Image.new('RGBA', size)
                ImageDraw.Draw(layer).rounded_rectangle((0, 0, size[0]-1, size[1]-1),
                    radius=view.px(3), fill=fill,
                    outline=(255, 255, 255, 96 if state != 'disabled' else 36), width=view.px(1))
                self.layers[state] = layer
        else:
            for state, opacity, border in (
                ('normal', 28 if button else 16, 160 if button else 102),
                ('active', 46 if button else 25, 205),
                ('focus', 42 if button else 27, 230),
                ('pressed', 62, 255),
                ('disabled', 10, 50),
            ):
                layer = Image.new('RGBA', size)
                ImageDraw.Draw(layer).rounded_rectangle((0, 0, size[0]-1, size[1]-1),
                    radius=view.px(3), fill=(255, 255, 255, opacity),
                    outline=(255, 255, 255, border), width=view.px(1))
                self.layers[state] = layer
        self.image = ImageTk.PhotoImage(self._render(view._background, 'normal'), master=view.window)
        style = ttk.Style(view.window)
        identity = 'VideoGlass' + str(len(view._glass_controls))
        element = identity + ('.surface' if button else '.field')
        self.style = identity + ('.TButton' if button else '.TEntry')
        style.element_create(element, 'image', self.image, border=0, sticky='nsew')
        prefix = 'Button' if button else 'Entry'
        child = prefix + ('.label' if button else '.textarea')
        style.layout(self.style, [(element, {'sticky': 'nsew', 'children': [
            (prefix + '.padding', {'sticky': 'nsew', 'children': [(child, {'sticky': 'nsew'})]})]})])
        style.configure(self.style, padding=(view.px(14), view.px(6)),
            foreground='#ffffff', insertcolor='#ffffff', insertwidth=view.px(1),
            selectbackground='#527386', selectforeground='#ffffff', selectborderwidth=0,
            font=view.font(14, 'bold' if button else 'normal'), anchor='center')
        style.map(self.style, foreground=[('disabled', '#7f96a4')])
        view._glass_controls.append(self)

    def attach(self, widget):
        self.widget = widget
        for event in ('<Enter>', '<Leave>', '<FocusIn>', '<FocusOut>',
                      '<ButtonPress-1>', '<ButtonRelease-1>', '<KeyPress-space>', '<KeyRelease-space>'):
            widget.bind(event, self._state_changed, add='+')

    def _state_changed(self, event):
        # Run after ttk has updated focus/hover/pressed, also while video is paused.
        if not self.view._view_closed:
            self.view.window.after_idle(self._refresh_current)

    def _refresh_current(self):
        if not self.view._view_closed and self.widget.winfo_exists() and self.widget.winfo_ismapped():
            self.refresh(self.view._background)

    def _render(self, background, state):
        crop = background.crop(self.box).convert('RGBA')
        return Image.alpha_composite(crop, self.layers[state]).convert('RGB')

    def refresh(self, background):
        if self.widget is None or not self.widget.winfo_ismapped(): return
        flags = self.widget.state()
        state = next((s for s in ('disabled', 'pressed', 'focus', 'active') if s in flags), 'normal')
        self.image.paste(self._render(background, state))


class LauncherView:
    def build_ui(self):
        w = self.window
        w.title('第一后裔 · 本地启动器')
        w.configure(background=PANEL)
        self.ui_scale = min(1.0, (w.winfo_screenwidth() - 48) / BASE_SIZE[0],
                            (w.winfo_screenheight() - 90) / BASE_SIZE[1])
        self.ui_scale = max(0.5, self.ui_scale)
        width, height = (self.px(n) for n in BASE_SIZE)
        x = max(0, (w.winfo_screenwidth() - width) // 2)
        y = max(0, (w.winfo_screenheight() - height) // 2 - self.px(20))
        w.geometry(f'{width}x{height}+{x}+{y}')
        w.resizable(False, False)
        w.overrideredirect(True)
        w.bind('<Alt-F4>', lambda event: self.close())
        w.bind('<Map>', self._mapped, add='+')
        self._drag_origin = None
        self._window_style_ready = False
        self._settings_open = False
        self._login_items = []
        self._profile_items = []
        self._glass_controls = []
        self._view_closed = False

        style = ttk.Style(w)
        style.theme_use('clam')
        style.configure('.', font=self.font(13))
        style.configure('Launcher.TEntry', foreground=TEXT, fieldbackground=INPUT,
                        insertcolor=TEXT, bordercolor=LINE, lightcolor=LINE,
                        darkcolor=LINE, padding=(self.px(10), self.px(8)))
        style.map('Launcher.TEntry', bordercolor=[('focus', ACCENT)],
                  lightcolor=[('focus', ACCENT)], darkcolor=[('focus', ACCENT)],
                  fieldbackground=[('disabled', '#162a36')], foreground=[('disabled', '#667f8f')])
        for name, bg, fg, active, pressed in (
            ('Go.TButton', '#9be2e2', '#10303b', '#c1f2ed', '#7cd2d3'),
            ('Quiet.TButton', SECONDARY, TEXT, SECONDARY_HOVER, '#355867'),
        ):
            style.configure(name, background=bg, foreground=fg, borderwidth=0,
                            padding=self.px(7), font=self.font(13, 'bold' if name == 'Go.TButton' else 'normal'),
                            focusthickness=1, focuscolor=fg, anchor='center')
            style.map(name, background=[('disabled', '#1b303e'), ('pressed', pressed), ('active', active)],
                      foreground=[('disabled', '#6d8492')], bordercolor=[('focus', ACCENT)])
        style.configure('Launcher.Vertical.TScrollbar', background=SECONDARY,
                        troughcolor=PANEL, arrowcolor=MUTED, borderwidth=0)
        style.map('Launcher.Vertical.TScrollbar', background=[('active', SECONDARY_HOVER)])

        self.canvas = tk.Canvas(w, highlightthickness=0, borderwidth=0, background=PANEL)
        self.canvas.pack(fill='both', expand=True)
        self._background_size = self._video_size = (width, height)
        self._video_matte = Image.new('RGB', (width, height), '#071521')
        # A smooth edge vignette, with no rectangle behind the account controls.
        horizontal = Image.new('L', (width, 1))
        def horizontal_alpha(n):
            t = min(1.0, max(0.0, (n / width - 0.46) / 0.54))
            return round(255 * (0.08 + 0.60 * t * t * (3 - 2 * t)))
        horizontal.putdata([horizontal_alpha(n) for n in range(width)])
        vertical = Image.new('L', (1, height))
        vertical.putdata([round(255 * (0.08 + 0.43 * abs(2 * n / max(1, height - 1) - 1) ** 3)) for n in range(height)])
        self._video_shade = ImageChops.lighter(horizontal.resize((width, height)), vertical.resize((width, height)))
        try:
            with Image.open(ASSETS / 'launcher-poster.jpg') as source:
                self._background = self._video_surface(source.convert('RGB'))
        except OSError:
            self._background = self._video_matte.copy()
        self.background_image = ImageTk.PhotoImage(self._background, master=w)
        self.canvas.create_image(0, 0, image=self.background_image, anchor='nw')
        self._background_paused = False
        self._video_failed = False

        self.logo_image = None
        try:
            with Image.open(ASSETS / 'logo_v2.png') as source:
                logo = ImageOps.contain(source.convert('RGBA'), (self.px(228), self.px(58)),
                                        method=Image.Resampling.LANCZOS)
                white_logo = Image.new('RGBA', logo.size, TEXT)
                white_logo.putalpha(logo.getchannel('A'))
            self.logo_image = ImageTk.PhotoImage(white_logo, master=w)
            self.canvas.create_image(self.px(38), self.px(32), image=self.logo_image, anchor='nw')
        except OSError:
            self._canvas_text('第一后裔', 38, 50, 26, bold=True)
        self.minimize_button = self._canvas_text('−', 984, 36, 22, command=self.minimize, anchor='center')
        self.close_button = self._canvas_text('×', 1032, 36, 22, command=self.close, anchor='center')
        self.canvas.bind('<ButtonPress-1>', self._drag_start)
        self.canvas.bind('<B1-Motion>', self._drag_move)
        self.canvas.bind('<ButtonRelease-1>', lambda event: setattr(self, '_drag_origin', None))

        # Only the editable fields are native widgets; the form itself is transparent.
        left, form_width = 708, 308
        self._canvas_text('账号登录', left, 166, 24, bold=True, group=self._login_items)
        self._canvas_text('注册账号  ↗', 1016, 170, 11, color=MUTED,
                          command=self.register_account, anchor='e', group=self._login_items)
        self._canvas_text('账号', left, 216, 12, color=MUTED, group=self._login_items)
        user_surface = _GlassSurface(self, left, 237, form_width, 38, grey=True)
        self.user_entry = ttk.Entry(w, textvariable=self.username, style=user_surface.style, font=self.font(14))
        user_surface.attach(self.user_entry)
        self._canvas_widget(self.user_entry, left, 237, form_width, 38, self._login_items)
        self._canvas_text('密码', left, 305, 12, color=MUTED, group=self._login_items)
        password_surface = _GlassSurface(self, left, 326, form_width, 38, grey=True)
        self.pass_entry = ttk.Entry(w, textvariable=self.password, show='●', style=password_surface.style, font=self.font(14))
        password_surface.attach(self.pass_entry)
        self._canvas_widget(self.pass_entry, left, 326, form_width, 38, self._login_items)
        self.pass_entry.bind('<Return>', lambda event: self.login())
        login_surface = _GlassSurface(self, left, 389, form_width, 44, button=True)
        self.login_button = ttk.Button(w, text='登  录', style=login_surface.style, command=self.login, cursor='hand2')
        login_surface.attach(self.login_button)
        self._canvas_widget(self.login_button, left, 389, form_width, 44, self._login_items)
        self._canvas_text('首次使用？直接登录即创建账号  →', left + form_width / 2, 462, 12,
            color='#c3d6df', command=self.register_account, anchor='center', group=self._login_items)

        self._canvas_text('欢迎回来', left, 166, 24, bold=True, group=self._profile_items)
        self._canvas_text('', left, 226, 17, color=ACCENT_TEXT, variable=self.profile_text,
                          width=form_width, anchor='nw', group=self._profile_items)
        self._canvas_text('', left, 292, 12, color=MUTED, variable=self.save_text,
                          width=form_width, anchor='nw', group=self._profile_items)
        self._canvas_text('', left, 352, 11, color=ACCENT_TEXT, variable=self.access_text,
                          width=form_width, group=self._profile_items)
        start_surface = _GlassSurface(self, left, 389, form_width, 44, button=True)
        self.start_button = ttk.Button(w, text='启 动 游 戏', style=start_surface.style, command=self.start, cursor='hand2')
        start_surface.attach(self.start_button)
        self._canvas_widget(self.start_button, left, 389, form_width, 44, self._profile_items)
        self.stop_button = self._canvas_text('停止游戏与服务', left, 462, 12, color=MUTED,
            command=self.stop, group=self._profile_items)
        self.stop_button.configure(state='disabled')
        self.switch_button = self._canvas_text('退出登录', 1016, 462, 12, color=MUTED,
            command=self.logout, anchor='e', group=self._profile_items)

        self.status_label = self._canvas_text('', left, 495, 11, color='#b4c8d3',
            variable=self.status, command=self.show_status_details, width=form_width, anchor='nw')
        self.diagnostics_checkbox = self._canvas_text('', left, 550, 11, color='#9bb4c3',
            command=lambda: self.diagnostics_enabled.set(not self.diagnostics_enabled.get()))
        self.diagnostics_enabled.trace_add('write', self._refresh_diagnostics)
        self._refresh_diagnostics()
        from launcher_branding import GROUP_WATERMARK
        self.branding_label = self._canvas_text(GROUP_WATERMARK, 38, 622, 11,
            color='#9bb4c3', variable=self.branding_text)
        self.settings_button = self._canvas_text('游戏路径', 708, 622, 12, color=MUTED, command=self.toggle_settings)
        self.gm_button = self._canvas_text('GM 工具', 862, 622, 12, color=MUTED, command=self.open_gm, anchor='center')
        self.connection_button = self._canvas_text('连接检测', 1016, 622, 12, color=MUTED, command=self.check_connection, anchor='e')

        self.settings_panel = tk.Frame(w, background=PANEL, highlightbackground=LINE, highlightthickness=1)
        self.label(self.settings_panel, '游戏程序', 16, 14, 285, 24, 14, bold=True).configure(anchor='w')
        done = ttk.Button(self.settings_panel, text='完成', command=self.toggle_settings, style='Quiet.TButton')
        self.place(done, 352, 12, 60, 28)
        self.label(self.settings_panel, '选择 M1-Win64-Shipping.exe', 16, 45, 390, 18, 11, MUTED).configure(anchor='w')
        self.path_entry = ttk.Entry(self.settings_panel, textvariable=self.exe, style='Launcher.TEntry', font=self.font(13))
        self.place(self.path_entry, 16, 74, 310, 34)
        self.browse_button = ttk.Button(self.settings_panel, text='浏览', command=self.browse, style='Quiet.TButton')
        self.place(self.browse_button, 336, 74, 76, 34)
        self.details_panel = tk.Frame(w, background=PANEL, highlightbackground=LINE, highlightthickness=1)
        self.label(self.details_panel, '运行状态', 16, 14, 285, 24, 14, bold=True).configure(anchor='w')
        detail_close = ttk.Button(self.details_panel, text='收起', command=self.details_panel.place_forget, style='Quiet.TButton')
        self.place(detail_close, 352, 12, 60, 28)
        self.details_text = tk.Text(self.details_panel, background=PANEL, foreground=TEXT,
            font=self.font(12), wrap='char', relief='flat', borderwidth=0,
            selectbackground=SECONDARY, selectforeground=TEXT, state='disabled')
        self.place(self.details_text, 16, 54, 380, 207)
        scrollbar = ttk.Scrollbar(self.details_panel, command=self.details_text.yview, style='Launcher.Vertical.TScrollbar')
        self.place(scrollbar, 400, 54, 12, 207)
        self.details_text.configure(yscrollcommand=scrollbar.set)
        self.status.trace_add('write', self._refresh_status_details)
        self.show_account(False)
        self.user_entry.focus_set()
        w.after_idle(self._set_taskbar_style)

        # Distribution candidate uses the already rendered static poster.
        # No optional MP4 decoder or background worker is required.
        self._video_failed = True
        self.video_background = None
        w.bind('<Alt-g>', lambda event: self.open_gm())
        w.bind('<Alt-s>', lambda event: self.toggle_settings())
        w.bind('<Alt-r>', lambda event: self.register_account())

    def _canvas_text(self, text, x, y, size, color=TEXT, bold=False, command=None,
                     variable=None, anchor='w', width=0, group=None):
        control = _CanvasText(self.canvas, self.px(x), self.px(y), text,
            self.font(size, 'bold' if bold else 'normal'), color, command, variable,
            anchor, self.px(width))
        if group is not None: group.append(control.item)
        return control

    def _canvas_widget(self, widget, x, y, width, height, group):
        item = self.canvas.create_window(self.px(x), self.px(y), window=widget,
            width=self.px(width), height=self.px(height), anchor='nw')
        group.append(item)

    def _refresh_diagnostics(self, *args):
        mark = '☑' if self.diagnostics_enabled.get() else '□'
        self.diagnostics_checkbox.configure(text=mark + '  自动提交错误诊断（脱敏）')

    def _video_surface(self, image):
        picture = ImageOps.fit(image, self._video_size, method=Image.Resampling.BILINEAR)
        return Image.composite(self._video_matte, picture, self._video_shade)

    def _present_video(self, image):
        if self._view_closed: return
        self._background = image
        self.background_image.paste(image)
        for surface in self._glass_controls:
            surface.refresh(image)

    def _video_is_active(self):
        if self._background_paused or getattr(self, 'child', None) or not self.window.winfo_viewable():
            return False
        if os.name == 'nt':
            user32, handle = self._native_window()
            user32.IsIconic.argtypes = [ctypes.c_void_p]
            user32.IsIconic.restype = ctypes.c_bool
            if user32.IsIconic(handle): return False
        return True

    def toggle_video(self):
        if self._video_failed: return
        self._background_paused = not self._background_paused
        self.video_button.configure(text='▶  播放背景' if self._background_paused else 'Ⅱ  暂停背景')

    def _video_unavailable(self):
        self._video_failed = True
        self.video_button.configure(text='背景播放不可用', state='disabled')
        self.canvas.configure(cursor='')

    def destroy_view(self):
        if getattr(self, '_view_closed', False): return
        self._view_closed = True
        # A partially constructed UI must be just as closable as a complete UI.
        try:
            video = getattr(self, 'video_background', None)
            if video is not None: video.close()
            for job in self.window.tk.splitlist(self.window.tk.call('after', 'info')):
                try: self.window.after_cancel(job)
                except tk.TclError: pass
        finally:
            self.window.destroy()
        # Release PhotoImage references here on their owning UI thread.
        for surface in getattr(self, '_glass_controls', ()):
            surface.image = None
        self.background_image = None
        self.logo_image = None

    def px(self, number):
        return max(1, round(number * self.ui_scale)) if number else 0

    def font(self, size, weight='normal'):
        return ('Microsoft YaHei UI', -self.px(size), weight)

    def place(self, widget, x, y, width, height):
        widget.place(x=self.px(x), y=self.px(y), width=self.px(width), height=self.px(height))

    def artwork_frame(self, parent, x, y, width, height):
        frame = tk.Canvas(parent, background=PANEL, borderwidth=0, highlightthickness=0,
                          width=self.px(width), height=self.px(height), takefocus=False)
        origin = getattr(parent, '_artwork_origin', (0, 0))
        left, top = origin[0] + self.px(x), origin[1] + self.px(y)
        frame._artwork_origin = (left, top)
        crop = self._background.crop((left, top, left + self.px(width), top + self.px(height)))
        frame._artwork_image = ImageTk.PhotoImage(crop, master=self.window)
        frame.create_image(0, 0, image=frame._artwork_image, anchor='nw')
        return frame

    def label(self, parent, text, x, y, width, height, size=13, color=TEXT, bold=False):
        label = tk.Label(parent, text=text, background=PANEL, foreground=color, anchor='center',
                         font=self.font(size, 'bold' if bold else 'normal'), borderwidth=0)
        self.place(label, x, y, width, height)
        return label

    def show_account(self, logged_in):
        for item in self._login_items:
            self.canvas.itemconfigure(item, state='hidden' if logged_in else 'normal')
        for item in self._profile_items:
            self.canvas.itemconfigure(item, state='normal' if logged_in else 'hidden')
        if logged_in:
            self.stop_button.configure(state='normal' if getattr(self, 'child', None) else 'disabled')
        self.window.after_idle(self._refresh_glass_controls)

    def _refresh_glass_controls(self):
        if self._view_closed: return
        for surface in self._glass_controls:
            surface._refresh_current()

    def toggle_settings(self):
        self.details_panel.place_forget()
        self._settings_open = not self._settings_open
        if self._settings_open:
            self.place(self.settings_panel, (BASE_SIZE[0] - 428) // 2, (BASE_SIZE[1] - 150) // 2, 428, 150)
            self.settings_panel.lift()
            if not self.child: self.path_entry.focus_set()
        else:
            self.settings_panel.place_forget()

    def show_status_details(self, event=None):
        self.settings_panel.place_forget()
        self._settings_open = False
        self._refresh_status_details()
        self.place(self.details_panel, (BASE_SIZE[0] - 428) // 2, (BASE_SIZE[1] - 280) // 2, 428, 280)
        self.details_panel.lift()

    def _refresh_status_details(self, *args):
        self.details_text.configure(state='normal')
        self.details_text.delete('1.0', 'end')
        self.details_text.insert('1.0', self.status.get())
        self.details_text.configure(state='disabled')

    def _drag_start(self, event):
        if 'canvas-action' in self.canvas.gettags('current'):
            self._drag_origin = None
            return
        self._drag_origin = (event.x_root, event.y_root, self.window.winfo_x(), self.window.winfo_y())

    def _drag_move(self, event):
        if self._drag_origin:
            sx, sy, x, y = self._drag_origin
            self.window.geometry(f'{x + event.x_root - sx:+d}{y + event.y_root - sy:+d}')

    def _mapped(self, event):
        if event.widget is self.window:
            self.window.overrideredirect(True)
            self._window_style_ready = False
            self.window.after_idle(self._set_taskbar_style)

    def _native_window(self):
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.GetAncestor.restype = ctypes.c_void_p
        return user32, user32.GetAncestor(self.window.winfo_id(), 2)

    def _set_taskbar_style(self):
        if os.name != 'nt' or self._window_style_ready or not self.window.winfo_viewable():
            return
        user32, handle = self._native_window()
        user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        user32.SetWindowLongW.restype = ctypes.c_long
        # WS_EX_APPWINDOW exposes this borderless top level on the taskbar;
        # WS_EX_TOOLWINDOW would hide it there. No other process is touched.
        exstyle = user32.GetWindowLongW(handle, -20)
        user32.SetWindowLongW(handle, -20, (exstyle | 0x40000) & ~0x80)
        self._window_style_ready = True

    def minimize(self):
        if os.name == 'nt':
            user32, handle = self._native_window()
            user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.ShowWindow.restype = ctypes.c_bool
            user32.ShowWindow(handle, 6)  # SW_MINIMIZE; retain the borderless style.
        else:
            self.window.overrideredirect(False)
            self.window.iconify()
