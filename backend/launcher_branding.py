"""Fixed distributor identity, compiled with the launcher and integrity manifest."""
import tkinter as tk
from tkinter import ttk

DEFAULT_GROUP = '1131987001'
# 开源版界面不再展示加群信息：水印与更新提示只保留"同步更新版本"。
AUTHOR_NAME = '同步更新版本'
GROUP_WATERMARK = AUTHOR_NAME
RELEASE_STATEMENT = AUTHOR_NAME


def show_release_notice(view):
    """Show on every UI launch. No persisted skip or configurable text."""
    from launcher_ui import PANEL,TEXT,MUTED,ACCENT,SOFT_YELLOW
    parent=view.window
    existing=getattr(view,'release_notice',None)
    if existing is not None and existing.winfo_exists():
        existing.lift();return existing
    dialog=tk.Toplevel(parent)
    view.release_notice=dialog
    dialog.title('同步更新版本')
    dialog.configure(background=PANEL)
    dialog.transient(parent)
    dialog.resizable(False,False)
    pad=view.px(26)
    tk.Frame(dialog,background=ACCENT,height=view.px(5)).pack(fill='x')
    tk.Label(dialog,text='同步更新版本',background=PANEL,foreground=TEXT,
             font=view.font(24,'bold')).pack(padx=pad,pady=(pad,view.px(12)))
    tk.Label(dialog,text='本版本为本地离线版，账号数据保存在本机。',background=PANEL,foreground=MUTED,
             font=view.font(13)).pack(padx=pad,pady=(0,view.px(4)))
    def acknowledge():
        dialog.grab_release();dialog.destroy();view.release_notice=None
        parent.focus_set()
    button=ttk.Button(dialog,text='我已知晓，进入启动器',style='Go.TButton',command=acknowledge)
    button.pack(fill='x',padx=pad,pady=(view.px(12),pad))
    # Closing the notice exits the launcher; confirmation is never saved.
    dialog.protocol('WM_DELETE_WINDOW',view.close)
    dialog.bind('<Alt-F4>',lambda event:view.close())
    dialog.update_idletasks()
    width=max(view.px(550),dialog.winfo_reqwidth());height=dialog.winfo_reqheight()
    x=max(0,parent.winfo_rootx()+(parent.winfo_width()-width)//2)
    y=max(0,parent.winfo_rooty()+(parent.winfo_height()-height)//2)
    dialog.geometry(f'{width}x{height}+{x}+{y}')
    dialog.grab_set();button.focus_set()
    return dialog


class BrandingSync:
    def sync_branding(self):
        """开源本地版：群号固定为编译进启动器的常量，不再联网拉取签名设置。"""
        if getattr(self,'closing',False):return
        self.apply_branding({'group':DEFAULT_GROUP,'revision':1})

    def apply_branding(self,settings):
        group=settings['group']
        # 群号仍由服务端设置保留，但界面不再显示"加群"+号码。
        self.branding_text.set(AUTHOR_NAME)
        self.group_text.set('')
