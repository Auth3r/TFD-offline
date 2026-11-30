"""GM view for the current client's inversion reinforcement season."""
import tkinter as tk
from tkinter import ttk


class SeasonEditor(ttk.Frame):
    def __init__(self,parent,service,on_saved):
        super().__init__(parent,style='GM.TFrame',padding=(0,10))
        self.service=service;self.on_saved=on_saved;self.expected=None
        self.title=tk.StringVar();self.status=tk.StringVar();self.level=tk.StringVar();self.exp=tk.StringVar()
        self.replace=tk.BooleanVar(value=False);self.clear=tk.BooleanVar(value=False)
        ttk.Label(self,textvariable=self.title,style='GM.TLabel').pack(anchor='w',pady=8)
        row=ttk.Frame(self,style='GM.TFrame');row.pack(fill='x',pady=8)
        ttk.Label(row,text='逆向排列等级',style='GM.TLabel').pack(side='left')
        self.levels=ttk.Combobox(row,textvariable=self.level,width=8,state='readonly',style='GM.TCombobox')
        self.levels.pack(side='left',padx=8);self.levels.bind('<<ComboboxSelected>>',lambda _:self.describe())
        ttk.Label(row,text='本级经验',style='GM.TLabel').pack(side='left')
        self.experience=ttk.Entry(row,textvariable=self.exp,width=16,style='GM.TEntry');self.experience.pack(side='left',padx=8)
        self.limits=tk.StringVar();ttk.Label(self,textvariable=self.limits,style='GM.Muted.TLabel').pack(anchor='w',pady=8)
        self.replace_box=ttk.Checkbutton(self,text='存档为旧赛季时切换到当前赛季（按原规则重置旧配装及赛季材料）',
                    variable=self.replace,style='GM.TCheckbutton');self.replace_box.pack(anchor='w',pady=8)
        self.clear_box=ttk.Checkbutton(self,text='清空目标等级无法维持的赛季配装，其余配装保留',
                    variable=self.clear,style='GM.TCheckbutton');self.clear_box.pack(anchor='w',pady=8)
        ttk.Label(self,text='使用当前客户端的赛季、等级、经验和强化点数配置。解锁任务保持原状态；重新进入游戏后加载。',
                  style='GM.Muted.TLabel',wraplength=850).pack(anchor='w',pady=12)
        row=ttk.Frame(self,style='GM.TFrame');row.pack(fill='x')
        self.save_button=ttk.Button(row,text='保存逆向等级',style='GM.TButton',command=self.save);self.save_button.pack(side='left')
        ttk.Button(row,text='重新读取',style='GM.TButton',command=self.refresh).pack(side='left',padx=10)
        ttk.Label(self,textvariable=self.status,style='GM.Muted.TLabel',wraplength=850).pack(anchor='w',pady=12)
        self.refresh()

    def refresh(self):
        try:
            self.expected=self.service.season_level();state=self.expected;self.replace.set(False);self.clear.set(False)
            self.title.set(f"{state['Name']} · 当前赛季 {state['SeasonId']} · 存档赛季 {state['Saved']['SeasonId']}")
            self.levels.configure(values=[str(r['Level']) for r in state['Levels']])
            self.level.set(str(state['Saved']['Level'] if state['Saved']['SeasonId']==state['SeasonId'] else min(r['Level'] for r in state['Levels'])))
            self.exp.set(str(state['Saved']['Exp'] if state['Saved']['SeasonId']==state['SeasonId'] else 0))
            self.describe();self.status.set('已读取当前存档。')
        except Exception as exc:
            self.expected=None;self.status.set('读取失败：'+str(exc))
        self.update_mode()

    def describe(self):
        if self.expected is None:return
        levels=self.expected['Levels'];row=next((r for r in levels if str(r['Level'])==self.level.get()),None)
        if row is None:self.limits.set('请选择当前赛季已有等级。');return
        cap=0 if row['Level']==max(r['Level'] for r in levels) else int(row['RequiredSeasonExpToNextLv'])-1
        self.limits.set(f"强化点数：{row['SeasonReinforcePoint']}；本级经验范围：0～{cap}")

    def update_mode(self):
        allowed=bool(self.service.can_write()) and self.expected is not None
        self.levels.configure(state='readonly' if allowed else 'disabled')
        for widget in (self.experience,self.replace_box,self.clear_box,self.save_button):widget.configure(state='normal' if allowed else 'disabled')

    def save(self):
        try:
            result=self.service.execute('season_level',level=int(self.level.get()),exp=int(self.exp.get()),expected=self.expected,
                                        replace_season=self.replace.get(),clear_invalid_loadouts=self.clear.get())
            self.refresh();self.status.set('逆向等级已保存，下次进入游戏生效。');self.on_saved(result)
        except Exception as exc:self.status.set('未保存：'+str(exc))
