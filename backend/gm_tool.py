"""Independent GM desktop window bound to the launcher's authenticated account."""
import json
import os
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from gm_service import GMService, catalog, ITEM_TABLES
from runtime_content import by_id
from gm_images import GMImages

BG='#f4f8f7';PANEL='#ffffff';TEXT='#243b38';MUTED='#5c746f';ACCENT='#197c6d';NAV='#eaf4f0'
KINDS={'材料 / 经验道具':3,'武器 / 反应堆 / 组件':2,'模块':4,'继承者':5,'外观 / 染色':7,
       '称号':8,'记录':9,'搭档 / 宠物':12,'奖章':13,'收藏品':15,'载具':16}


class GMTool:
    def __init__(self,parent,store,uid,account_name,can_write,on_closed=None,*,migration=None,on_migrated=None):
        self.service=GMService(store,uid,can_write);self.store=store;self.uid=uid
        self._on_closed=on_closed
        self.migration=migration;self._on_migrated=on_migrated
        self.window=tk.Toplevel(parent)
        self.window.title(f'第一后裔 · GM 工具 · {account_name}')
        width=min(1380,self.window.winfo_screenwidth()-60)
        height=min(900,self.window.winfo_screenheight()-90)
        self.window.geometry(f'{width}x{height}')
        self.window.minsize(min(1200,width),min(760,height))
        self.window.configure(bg=BG);self.window.protocol('WM_DELETE_WINDOW',self.close)
        self.window.columnconfigure(1,weight=1);self.window.rowconfigure(0,weight=1)
        self.closed=False;self._search_job=None;self._poll_job=None;self.write_buttons=[]
        self._styles()
        self.images=GMImages(self.window);self._thumbnail_job=None
        self._visible_item_images={};self._character_images={};self._detail_image=None
        sidebar=tk.Frame(self.window,bg=NAV,width=186);sidebar.grid(row=0,column=0,sticky='ns');sidebar.pack_propagate(False)
        brand=tk.Frame(sidebar,bg=NAV);brand.pack(fill='x',padx=22,pady=(27,30))
        tk.Label(brand,text='TFD / GM',bg=NAV,fg=ACCENT,font=('Segoe UI',20,'bold')).pack(anchor='w')
        tk.Label(brand,text='第一后裔 · 管理工具',bg=NAV,fg=MUTED,font=('Microsoft YaHei UI',9)).pack(anchor='w',pady=(6,0))
        self.nav_buttons={}
        pages=('账号概况','角色与货币','物品仓库','解锁与成长','装备与模块','任务与地图','数值保护','操作记录')
        for i,name in enumerate(pages):
            button=tk.Button(sidebar,text=f'{i+1:02d}   {name}',command=lambda n=name:self.notebook.select(self.tabs[n]),
                bg=NAV,fg=MUTED,activebackground=PANEL,activeforeground=TEXT,relief='flat',bd=0,
                anchor='w',padx=17,pady=12,cursor='hand2',font=('Microsoft YaHei UI',10),takefocus=True)
            button.pack(fill='x',padx=10,pady=3);self.nav_buttons[name]=button
        lower=tk.Frame(sidebar,bg=NAV);lower.pack(side='bottom',fill='x',padx=22,pady=24)
        tk.Label(lower,text='LOCAL SAVE',bg=NAV,fg=ACCENT,font=('Segoe UI',9,'bold')).pack(anchor='w')
        tk.Label(lower,text=account_name,bg=NAV,fg=TEXT,font=('Microsoft YaHei UI',10),wraplength=142,justify='left').pack(anchor='w',pady=(8,5))
        tk.Label(lower,text='修改随下次登录加载',bg=NAV,fg=MUTED,font=('Microsoft YaHei UI',8)).pack(anchor='w')
        main=ttk.Frame(self.window,style='GM.TFrame');main.grid(row=0,column=1,sticky='nsew')
        main.columnconfigure(0,weight=1);main.rowconfigure(1,weight=1)
        head=ttk.Frame(main,style='GM.TFrame',padding=(26,22,26,10));head.grid(row=0,column=0,sticky='ew')
        line=ttk.Frame(head,style='GM.TFrame');line.pack(fill='x')
        self.page_title=tk.StringVar(value=pages[0]);self.page_description=tk.StringVar()
        ttk.Label(line,textvariable=self.page_title,style='GM.Title.TLabel').pack(side='left')
        self.mode=tk.StringVar()
        ttk.Label(line,textvariable=self.mode,style='GM.Accent.TLabel').pack(side='right')
        ttk.Label(head,textvariable=self.page_description,style='GM.Muted.TLabel').pack(anchor='w',pady=(7,0))
        self.notebook=ttk.Notebook(main,style='GM.Main.TNotebook');self.notebook.grid(row=1,column=0,sticky='nsew',padx=24)
        self.tabs={}
        for name in pages:
            frame=ttk.Frame(self.notebook,style='GM.TFrame',padding=(0,12,0,4))
            self.tabs[name]=frame;self.notebook.add(frame,text=name)
        self._overview_tab();self._characters_tab();self._items_tab()
        self._equipment_tab();self._unlock_tab();self._quests_tab();self._safety_tab();self._log_tab()
        footer=ttk.Frame(main,style='GM.TFrame',padding=(24,8,24,14));footer.grid(row=2,column=0,sticky='ew')
        line=ttk.Frame(footer,style='GM.TFrame');line.pack(fill='x')
        self.status=tk.StringVar(value='读取存档中…')
        ttk.Label(line,textvariable=self.status,style='GM.Accent.TLabel',wraplength=720).pack(side='left',fill='x',expand=True)
        self.result_button=ttk.Button(line,text='操作结果  ▾',style='GM.TButton',command=self._toggle_result);self.result_button.pack(side='right')
        self.result=tk.Text(footer,height=4,bg=PANEL,fg=TEXT,insertbackground=TEXT,wrap='word',relief='flat',
                            font=('Microsoft YaHei UI',9),state='disabled',padx=12,pady=8)
        self.notebook.bind('<<NotebookTabChanged>>',self._page_changed)
        self.window.bind('<Control-f>',self._focus_search)
        self.refresh();self._mode_tick();self._page_changed()
        self.window.lift();self.window.focus_set()

    def _styles(self):
        s=ttk.Style(self.window)
        s.configure('GM.TFrame',background=BG)
        s.configure('GM.Card.TFrame',background=PANEL)
        s.configure('GM.TLabel',background=BG,foreground=TEXT,font=('Microsoft YaHei UI',10))
        s.configure('GM.Muted.TLabel',background=BG,foreground=MUTED,font=('Microsoft YaHei UI',9))
        s.configure('GM.Accent.TLabel',background=BG,foreground=ACCENT,font=('Microsoft YaHei UI',9))
        s.configure('GM.Title.TLabel',background=BG,foreground=TEXT,font=('Microsoft YaHei UI',23,'bold'))
        s.configure('GM.Card.TLabel',background=PANEL,foreground=MUTED,font=('Microsoft YaHei UI',9))
        s.configure('GM.Metric.TLabel',background=PANEL,foreground=TEXT,font=('Segoe UI',25,'bold'))
        s.configure('GM.TButton',padding=(12,8),background='#e3eee9',foreground=TEXT,font=('Microsoft YaHei UI',9))
        s.map('GM.TButton',background=[('active','#d2e7dd'),('disabled','#eef2f0')],foreground=[('disabled','#8b9a95')])
        s.configure('GM.Primary.TButton',background='#88d8bd',foreground='#174b3f',font=('Microsoft YaHei UI',10,'bold'),padding=(14,10))
        s.map('GM.Primary.TButton',background=[('disabled','#e6efea'),('active','#72cdae')],foreground=[('disabled','#8b9a95')])
        s.configure('GM.Danger.TButton',foreground='#a44850',padding=(8,7))
        s.configure('GM.TNotebook',background=BG,borderwidth=0)
        s.configure('GM.TNotebook.Tab',background=PANEL,foreground=MUTED,padding=(14,10),font=('Microsoft YaHei UI',9))
        s.map('GM.TNotebook.Tab',background=[('selected','#dcefe6')],foreground=[('selected',ACCENT)])
        s.layout('GM.Main.TNotebook.Tab',[])
        s.configure('GM.Main.TNotebook',background=BG,borderwidth=0,tabmargins=0)
        s.configure('GM.Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=34,
                    borderwidth=0,font=('Microsoft YaHei UI',10))
        s.configure('GM.Treeview.Heading',background='#e8f2ee',foreground=MUTED,font=('Microsoft YaHei UI',9),padding=(8,10),relief='flat')
        s.map('GM.Treeview',background=[('selected','#d4efe4')],foreground=[('selected','#155c4b')])
        s.configure('Avatar.GM.Treeview',rowheight=52)
        s.configure('GM.TEntry',fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT,padding=7)
        s.configure('GM.TCombobox',fieldbackground=PANEL,background=PANEL,foreground=TEXT,arrowcolor=ACCENT,padding=6)
        s.map('GM.TCombobox', fieldbackground=[('readonly', PANEL)], foreground=[('readonly', TEXT)],
              selectbackground=[('readonly', '#d4efe4')], selectforeground=[('readonly', TEXT)])
        s.configure('GM.TCheckbutton',background=BG,foreground=TEXT,font=('Microsoft YaHei UI',9))
        # Flat GM-only styles, shared by embedded editors without changing the launcher theme.
        for style,color in (('GM.TButton','#e3eee9'),('GM.Primary.TButton','#88d8bd'),('GM.Danger.TButton','#faeeee')):
            s.configure(style,background=color,borderwidth=0,relief='flat',bordercolor=color,lightcolor=color,darkcolor=color,
                        padding=(12,9),font=('Microsoft YaHei UI',9))
            s.layout(style,[('Button.border',{'sticky':'nswe','children':[('Button.padding',{'sticky':'nswe','children':[('Button.label',{'sticky':'nswe'})]})]})])
            hover='#72cdae' if style=='GM.Primary.TButton' else '#f4dfe1' if style=='GM.Danger.TButton' else '#d2e7dd'
            for option in ('background','bordercolor','lightcolor','darkcolor'):
                s.map(style,**{option:[('disabled','#eef2f0'),('pressed',hover),('active',hover),('focus',hover)]})
            s.map(style,foreground=[('disabled','#8b9a95'),('!disabled','#174b3f' if style=='GM.Primary.TButton' else '#a44850' if style=='GM.Danger.TButton' else TEXT)])
        for style in ('GM.TNotebook','GM.Main.TNotebook'):
            s.configure(style,borderwidth=0,bordercolor=BG,lightcolor=BG,darkcolor=BG)
        s.configure('GM.TNotebook.Tab',borderwidth=0,bordercolor=BG,lightcolor=BG,darkcolor=BG)
        s.layout('GM.TNotebook.Tab',[('Notebook.tab',{'sticky':'nswe','children':[('Notebook.padding',{'sticky':'nswe','children':[('Notebook.label',{'sticky':'nswe'})]})]})])
        for option in ('bordercolor','lightcolor','darkcolor'):
            s.map('GM.TNotebook.Tab',**{option:[('selected',BG),('!selected',BG)]})
        for style in ('GM.TEntry','GM.TCombobox'):
            s.configure(style,borderwidth=0,bordercolor=PANEL,lightcolor=PANEL,darkcolor=PANEL,arrowsize=12)
            s.map(style,bordercolor=[('focus','#69b59d'),('!focus',PANEL)],lightcolor=[('focus',PANEL),('!focus',PANEL)])
        s.configure('GM.Treeview',bordercolor=PANEL,lightcolor=PANEL,darkcolor=PANEL)
        s.configure('GM.Treeview.Heading',borderwidth=0,bordercolor='#e8f2ee',lightcolor='#e8f2ee',darkcolor='#e8f2ee')
        s.configure('GM.TCheckbutton',indicatorbackground='#e3eee9',indicatorforeground=ACCENT,upperbordercolor='#e3eee9',lowerbordercolor='#e3eee9')
        s.map('GM.TCheckbutton',indicatorbackground=[('selected','#cce9dc'),('!selected','#e3eee9')],background=[('active',BG)])
        s.layout('GM.Vertical.TScrollbar',[('Vertical.Scrollbar.trough',{'sticky':'ns','children':[('Vertical.Scrollbar.thumb',{'sticky':'nswe'})]})])
        s.configure('GM.Vertical.TScrollbar',background='#bed5cb',troughcolor=BG,bordercolor=BG,lightcolor='#bed5cb',darkcolor='#bed5cb',arrowsize=8,gripsize=0,borderwidth=0)
        s.map('GM.Vertical.TScrollbar',background=[('active','#8cad9f')])
        self.window.option_add('*TCombobox*Listbox.background',PANEL)
        self.window.option_add('*TCombobox*Listbox.foreground',TEXT)
        self.window.option_add('*TCombobox*Listbox.selectBackground','#d4efe4')
        self.window.option_add('*TCombobox*Listbox.selectForeground',TEXT)

    def _page_changed(self,event=None):
        current=self.notebook.select()
        descriptions={'账号概况':'查看当前存档，快速进入常用操作。','角色与货币':'角色成长、出战选择与账号余额。',
            '物品仓库':'搜索当前客户端物品，查看库存并批量发放。  Ctrl + F 快速搜索',
            '解锁与成长':'按需解锁内容，使用当前客户端成长与容量配置。','装备与模块':'调整装备词条、模块插槽与配装容量。',
            '任务与地图':'管理任务进度和已解锁区域。','数值保护':'设置修改范围与存档备份选项。','操作记录':'查看当前账号的修改记录和结果。'}
        for name,button in self.nav_buttons.items():
            selected=str(self.tabs[name])==current
            button.configure(bg='#ccece2' if selected else NAV,fg=ACCENT if selected else MUTED)
            if selected:self.page_title.set(name);self.page_description.set(descriptions[name])

    def _toggle_result(self):
        if self.result.winfo_manager():self.result.pack_forget();self.result_button.configure(text='操作结果  ▾')
        else:self.result.pack(fill='x',pady=(8,0));self.result_button.configure(text='收起结果  ▴')

    def _focus_search(self,event=None):
        if self.notebook.select()==str(self.tabs['装备与模块']):
            if self.equipment_tabs.select()==str(self.module_page):field=self.owner_search
            else:
                self.equipment_tabs.select(self.affix_page);field=self.affix_editor.item_search
        else:
            self.notebook.select(self.tabs['物品仓库']);field=self.search_entry
        field.focus_set();field.selection_range(0,'end')
        return 'break'

    def label(self,parent,text,muted=False):
        w=ttk.Label(parent,text=text,style='GM.Muted.TLabel' if muted else 'GM.TLabel',wraplength=850)
        w.pack(anchor='w',fill='x',pady=(0,8))
        w.bind('<Configure>',lambda e:w.configure(wraplength=max(100,e.width)))
        return w

    def row(self,parent):
        w=ttk.Frame(parent,style='GM.TFrame');w.pack(fill='x',pady=6);return w

    def button(self,parent,text,command,write=False):
        w=ttk.Button(parent,text=text,command=lambda:self.safe(command),style='GM.TButton')
        w.pack(side='left',padx=(0,8))
        if write:self.write_buttons.append(w)
        return w

    def entry(self,parent,label,value,width=10):
        ttk.Label(parent,text=label,style='GM.TLabel').pack(side='left',padx=(0,6))
        var=tk.StringVar(value=str(value))
        ttk.Entry(parent,textvariable=var,width=width,style='GM.TEntry').pack(side='left',padx=(0,16))
        return var

    def combo(self,parent,width=30,values=()):
        w=ttk.Combobox(parent,values=values,width=width,state='readonly',style='GM.TCombobox')
        w.pack(side='left',padx=(0,10),fill='x',expand=True)
        if values:w.current(0)
        return w

    def tree(self,parent,columns,widths,height=8):
        frame=ttk.Frame(parent,style='GM.TFrame');frame.pack(fill='both',expand=True,pady=8)
        tree=ttk.Treeview(frame,columns=columns,show='headings',selectmode='browse',height=min(height,3),style='GM.Treeview')
        for c,w in zip(columns,widths):tree.heading(c,text=c);tree.column(c,width=w,minwidth=60,stretch=True)
        bar=ttk.Scrollbar(frame,orient='vertical',command=tree.yview,style='GM.Vertical.TScrollbar');tree.configure(yscrollcommand=bar.set)
        tree.pack(side='left',fill='both',expand=True);bar.pack(side='right',fill='y')
        return tree

    @staticmethod
    def selection(tree):
        values=tree.selection()
        if not values:raise ValueError('请先在列表中选择一项。')
        return int(values[0])

    def safe(self,fn):
        try:return fn()
        except Exception as exc:
            self.status.set('操作未完成：'+str(exc))
            self.show_result({'错误':str(exc)})

    def show_result(self,result):
        self.result.configure(state='normal');self.result.delete('1.0','end')
        self.result.insert('end',json.dumps(result,ensure_ascii=False,indent=2));self.result.configure(state='disabled')

    def run(self,action,**params):
        result=self.service.execute(action,**params)
        self.refresh()
        if action in ('grant','grant_selected','delete_selected','unlock_categories','growth') and not self.affix_editor.dirty:self.affix_editor.reload_items()
        self.status.set('已保存到当前账号，下次进入游戏生效。')
        self.show_result(result)
        return result

    def _overview_tab(self):
        p=self.tabs['账号概况'];self.metrics={}
        cards=ttk.Frame(p,style='GM.TFrame');cards.pack(fill='x',pady=(2,20))
        for i,label in enumerate(('角色数','装备数','模块种类','已完成任务')):
            cards.columnconfigure(i,weight=1,uniform='metric')
            card=ttk.Frame(cards,style='GM.Card.TFrame',padding=(18,15));card.grid(row=0,column=i,sticky='ew',padx=(0,10 if i<3 else 0))
            var=tk.StringVar(value='—');self.metrics[label]=var
            ttk.Label(card,text=label,style='GM.Card.TLabel').pack(anchor='w')
            ttk.Label(card,textvariable=var,style='GM.Metric.TLabel').pack(anchor='w',pady=(8,0))
        self.label(p,'账号资料')
        row=self.row(p);self.game_name=self.entry(row,'游戏昵称',self.service.overview()['游戏昵称'],28)
        self.button(row,'保存昵称',lambda:self.run('rename',name=self.game_name.get()),write=True)
        self.overview_text=tk.Text(p,bg=PANEL,fg=TEXT,relief='flat',font=('Microsoft YaHei UI',10),
                                   height=6,wrap='word',padx=20,pady=16,state='disabled')
        self.overview_text.pack(fill='both',expand=True,pady=(8,14))
        self.label(p,'常用操作')
        row=self.row(p);self.button(row,'打开物品仓库',lambda:self.notebook.select(self.tabs['物品仓库']))
        self.button(row,'编辑装备词条',lambda:self.notebook.select(self.tabs['装备与模块']))
        self.button(row,'刷新数据',self.refresh)
        self.button(row,'检查存档',lambda:self.show_result(self.service.diagnostics()))
        row=self.row(p);self.button(row,'导出诊断报告',self.export_report)
        self.button(row,'打开存档目录',lambda:os.startfile(str(self.store.path.parent)))
        self.migrate_button=self.button(row,'存档迁移',self.open_migration,write=True)
        self.label(p,'保持游戏停止后编辑。所有操作只作用于当前账号，修改记录可在左侧查看。',True)

    def open_migration(self):
        if self.migration is None:raise ValueError('请从启动器打开 GM 工具后使用存档迁移。')
        if not self.service.can_write():raise ValueError('请先停止游戏再迁移存档。')
        from save_migration_ui import SaveMigrationDialog
        return SaveMigrationDialog(self,self.migration,self._on_migrated)

    def _characters_tab(self):
        p=self.tabs['角色与货币']
        self.characters=self.tree(p,('UID','继承者','等级','经验','历史最高'),(80,300,70,100,90),5)
        self.characters.configure(show='tree headings',style='Avatar.GM.Treeview')
        self.characters.heading('#0',text='头像');self.characters.column('#0',width=60,minwidth=60,stretch=False)
        self.characters.bind('<<TreeviewSelect>>',lambda _:self.safe(self._read_character))
        row=self.row(p);self.charlevel=self.entry(row,'等级',40);self.charexp=self.entry(row,'经验',0)
        self.charselected=tk.BooleanVar(value=False)
        ttk.Checkbutton(row,text='设为出战角色',variable=self.charselected,style='GM.TCheckbutton').pack(side='left',padx=8)
        self.button(row,'保存角色',lambda:self.run('character',character_uid=self.selection(self.characters),
                    level=int(self.charlevel.get()),exp=int(self.charexp.get()),select=self.charselected.get()),write=True)
        row=self.row(p);self.masterylevel=self.entry(row,'账号精通等级',40);self.masteryexp=self.entry(row,'经验',0)
        self.button(row,'保存精通',lambda:self.run('mastery',level=int(self.masterylevel.get()),exp=int(self.masteryexp.get())),write=True)
        self.label(p,'精通是账号等级。角色历史最高等级保留，修改等级不会重复发精通奖励。',True)
        row=self.row(p);self.coins=self.combo(row,42)
        self.coinamount=self.entry(row,'金额',1000000,14)
        self.button(row,'设为指定余额',lambda:self._coin('set'),write=True)
        self.button(row,'增加金额',lambda:self._coin('add'),write=True)
        self.coinlimit=tk.StringVar()
        ttk.Label(p,textvariable=self.coinlimit,style='GM.Muted.TLabel',wraplength=850).pack(anchor='w')
        self.coins.bind('<<ComboboxSelected>>',lambda _:self._coin_limit())

    def _read_character(self):
        if not self.characters.selection():return
        uid=self.selection(self.characters);r=next(r for r in self.character_rows if r['Uid']==uid)
        self.charlevel.set(str(r['Level']));self.charexp.set(str(r['Exp']))
        selected=self.store.selected_character(self.uid)
        self.charselected.set(selected==r['Uid'])

    def _coin(self,mode):
        if self.coins.current()<0:raise ValueError('请选择货币')
        self.run('currency',tid=self.coin_rows[self.coins.current()]['id'],amount=int(self.coinamount.get()),mode=mode)

    def _coin_limit(self):
        if self.coins.current()<0:return
        tid=self.coin_rows[self.coins.current()]['id']
        from gm_safety import currency_limit
        with self.store.connection() as db:maximum=currency_limit(db,self.uid,tid)
        self.coinlimit.set(f'当前货币保护上限：{maximum:,}。设定余额和增加后的总余额均须在范围内；可在“数值保护”页调低或调整。')

    def _safety_tab(self):
        from gm_safety import FIELDS
        outer=self.tabs['数值保护'];self.limit_vars={}
        _, p = self._scroll_frame(outer)
        self.label(p,'数值保护始终启用：输入越界或登录数据校验失败时，本次修改整体回滚。',True)
        self.label(p,'货币默认上限 10 亿；可调整至 1～2,147,483,647。这是 GM 的保守保护值，低于当前客户端的货币堆叠上限。',True)
        settings=self.service.safety_settings()
        for key,(label,default,maximum) in FIELDS.items():
            row=self.row(p);self.limit_vars[key]=self.entry(row,label,settings[key],16)
            ttk.Label(row,text=f'可设范围 1～{maximum:,}',style='GM.Muted.TLabel').pack(side='left')
        self.gmbackup=tk.BooleanVar(value=settings['backup_before_edit'])
        row=self.row(p);ttk.Checkbutton(row,text='每次 GM 修改前备份当前存档（写入失败则取消修改）',variable=self.gmbackup,style='GM.TCheckbutton').pack(side='left')
        row=self.row(p);self.button(row,'保存保护设置',self._save_limits,write=True)
        self.button(row,'恢复默认保护值',self._default_limits,write=True)
        self.button(row,'检查现有存档',lambda:self.show_result(self.service.diagnostics()))
        self.button(row,'修复超限货币',self._normalize_coins,write=True)
        self.label(p,'等级、材料库存和背包容量使用各自配置。红卡和普通武器的 GM 自定义词条数值不受掉落范围限制。',True)
        self.label(p,'降低保护上限不会自动削减旧存档。检查可列出超限余额；“修复超限货币”仅把这些余额降到当前上限。备份位于存档目录的 gm-backups 中。',True)

    def _save_limits(self):
        values={k:int(v.get()) for k,v in self.limit_vars.items()}
        values['backup_before_edit']=self.gmbackup.get()
        self.run('safety_settings',values=values)

    def _default_limits(self):
        from gm_safety import DEFAULTS
        self.run('safety_settings',values=dict(DEFAULTS))

    def _normalize_coins(self):
        if messagebox.askokcancel('修复超限货币','把当前账号超过保护上限的货币余额降低至上限？修改前备份按本页开关执行。',parent=self.window):
            self.run('normalize_currencies')

    def _items_tab(self):
        p=self.tabs['物品仓库']
        top=self.row(p)
        self.kind=self.combo(top,21,tuple(KINDS));self.kind.pack_configure(expand=False)
        self.query=tk.StringVar()
        self.search_entry=ttk.Entry(top,textvariable=self.query,style='GM.TEntry',width=28)
        self.search_entry.pack(side='left',fill='x',expand=True,padx=(0,10))
        self.search_entry.bind('<Return>',lambda _:self.safe(self.filter_items))
        self.button(top,'搜索',self.filter_items)
        self.item_filter=self.combo(top,12,('全部物品','已拥有','未拥有','可发放'));self.item_filter.pack_configure(expand=False)
        self.item_filter.bind('<<ComboboxSelected>>',lambda _:self.safe(self.filter_items))
        self.kind.bind('<<ComboboxSelected>>',lambda _:self.safe(self.filter_items))
        self._query_trace=self.query.trace_add('write',lambda *_:self._defer_search())
        body=ttk.Frame(p,style='GM.TFrame');body.pack(fill='both',expand=True,pady=(10,0))
        body.columnconfigure(0,weight=1);body.rowconfigure(0,weight=1)
        listing=ttk.Frame(body,style='GM.TFrame');listing.grid(row=0,column=0,sticky='nsew',padx=(0,20))
        self.items=self.tree(listing,('ID','名称','数据名','已拥有','说明'),(105,260,200,85,160),10)
        self.items.configure(selectmode='extended',show='tree headings',displaycolumns=('名称','ID','已拥有'))
        self.items.heading('#0',text='选择 / 图标');self.items.column('#0',width=88,minwidth=88,stretch=False)
        self.items.column('ID',width=105,minwidth=105,stretch=False);self.items.column('已拥有',width=80,minwidth=70,stretch=False)
        self.items.tag_configure('muted',foreground='#7d9088');self.items.tag_configure('alternate',background='#f6faf8')
        self.checked_tids=set();self.item_lookup={}
        scroll_command=self.items.cget('yscrollcommand')
        def on_scroll(first,last):
            self.items.tk.call(scroll_command,first,last)
            self._defer_thumbnails()
        self.items.configure(yscrollcommand=on_scroll)
        self.items.bind('<Configure>',lambda _:self._defer_thumbnails(),add='+')
        self.items.bind('<Map>',lambda _:self._defer_thumbnails(),add='+')
        self.items.bind('<Button-1>',self._toggle_item_check,add='+')
        self.items.bind('<<TreeviewSelect>>',lambda _:self._item_details())
        line=self.row(listing);self.item_count=tk.StringVar()
        ttk.Label(line,textvariable=self.item_count,style='GM.Muted.TLabel').pack(side='left',fill='x',expand=True)
        self.button(line,'全选',lambda:self._check_all_items(True));self.button(line,'取消',lambda:self._check_all_items(False))
        self.label(listing,'名称 / ID / 数据名均可搜索。Ctrl、Shift 或勾选可多选。',True)
        side=ttk.Frame(body,style='GM.TFrame',width=286);side.grid(row=0,column=1,sticky='ns');side.grid_propagate(False)
        side.columnconfigure(0,weight=1);side.rowconfigure(1,weight=1)
        detail=ttk.Frame(side,style='GM.Card.TFrame',padding=16);detail.grid(row=0,column=0,sticky='ew',pady=(8,14))
        ttk.Label(detail,text='当前物品',style='GM.Card.TLabel').pack(anchor='w')
        self.item_image=ttk.Label(detail,background=PANEL,anchor='center')
        self.item_image.pack(fill='x',pady=(10,2))
        self.image_note=tk.StringVar(value='选择物品查看图片')
        ttk.Label(detail,textvariable=self.image_note,style='GM.Card.TLabel',anchor='center').pack(fill='x',pady=(0,4))
        self.item_name=tk.StringVar(value='选择物品查看详情');self.item_description=tk.StringVar()
        ttk.Label(detail,textvariable=self.item_name,background=PANEL,foreground=TEXT,font=('Microsoft YaHei UI',12,'bold'),wraplength=250).pack(anchor='w',pady=(8,10))
        ttk.Label(detail,textvariable=self.item_description,style='GM.Card.TLabel',wraplength=250,justify='left').pack(anchor='w')
        tabs=ttk.Notebook(side,style='GM.TNotebook');tabs.grid(row=1,column=0,sticky='nsew')
        edit_page=ttk.Frame(tabs,style='GM.TFrame');mail=ttk.Frame(tabs,style='GM.TFrame',padding=(0,14))
        edit=self._scroll_panel(edit_page)
        tabs.add(edit_page,text='物品操作');tabs.add(mail,text='邮件发放')
        row=self.row(edit);self.quantity=self.entry(row,'每种数量',1,10)
        row=self.row(edit);self.itemlevel=self.entry(row,'装备等级',0,10)
        self.label(edit,'等级填 0，沿用已有装备等级或默认值。',True)
        self.module_enhance=tk.BooleanVar(value=False)
        ttk.Checkbutton(edit,text='发放满级模块',variable=self.module_enhance,style='GM.TCheckbutton').pack(anchor='w',pady=(4,12))
        def action(parent,text,command,style='GM.TButton'):
            button=ttk.Button(parent,text=text,command=lambda:self.safe(command),style=style)
            button.pack(fill='x',pady=(0,8));self.write_buttons.append(button);return button
        self.grant_button=action(edit,'发放所选物品',lambda:self.run('grant_selected',kind=KINDS[self.kind.get()],
            tids=self._selected_item_ids(),count=int(self.quantity.get()),level=int(self.itemlevel.get()),enhance=self.module_enhance.get()),'GM.Primary.TButton')
        action(edit,'补足催化剂 / 活化剂 / 经验药',lambda:self.run('materials'))
        self.label(edit,'删除操作会自动备份存档。',True)
        self.delete_item_button=action(edit,'删除所选 · 按填写数量',lambda:self.delete_resource(False),'GM.Danger.TButton')
        self.clear_item_button=action(edit,'清空所选库存',lambda:self.delete_resource(True),'GM.Danger.TButton')
        self.label(edit,'已穿戴、已收藏和出战角色受保护。',True)
        self.mail_title=tk.StringVar(value='GM 物品邮件');self.mail_content=tk.StringVar(value='请领取本邮件附件。')
        for label,var in (('邮件标题',self.mail_title),('邮件正文',self.mail_content)):
            self.label(mail,label);ttk.Entry(mail,textvariable=var,style='GM.TEntry',width=20).pack(fill='x',pady=(0,12))
        self.label(mail,'附件使用当前高亮物品；数量、装备等级沿用“物品操作”的输入。',True)
        action(mail,'发送到游戏邮箱',lambda:self.run('mail_send',kind=KINDS[self.kind.get()],
            tid=self.selection(self.items),count=int(self.quantity.get()),level=int(self.itemlevel.get()),
            title=self.mail_title.get(),content=self.mail_content.get()))

    @staticmethod
    def _scroll_frame(parent, *, padding=(), **canvas_options):
        canvas = tk.Canvas(parent, bg=BG, highlightthickness=0, **canvas_options)
        bar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview, style='GM.Vertical.TScrollbar')
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        content = ttk.Frame(canvas, style='GM.TFrame', padding=padding)
        item = canvas.create_window((0, 0), window=content, anchor='nw')
        content.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure(item, width=event.width))
        return canvas, content

    def _scroll_panel(self,parent):
        canvas, content = self._scroll_frame(parent, padding=(0, 14, 8, 4), borderwidth=0, width=1, height=1)
        def wheel(event):
            target=self.window.winfo_containing(event.x_root,event.y_root)
            while target is not None:
                if target==parent:
                    if content.winfo_height()>canvas.winfo_height():canvas.yview_scroll(-int(event.delta/120),'units')
                    return 'break'
                target=getattr(target,'master',None)
        self.window.bind('<MouseWheel>',wheel,add='+')
        self.item_edit_canvas=canvas
        return content

    def _item_details(self):
        selected=self.items.selection();self.item_name.set('选择物品查看详情');self.item_description.set('可按名称、ID 或数据名查找。')
        tid=int(selected[0]) if selected else 0;kind=KINDS[self.kind.get()]
        self._detail_image=self.images.photo(kind,tid,(160,112))
        self.item_image.configure(image=self._detail_image)
        self.image_note.set('游戏原生图标' if self.images.has(kind,tid) else '此条目暂无图片' if selected else '选择物品查看图片')
        if selected and int(selected[0]) in self.item_lookup:
            row=self.item_lookup[int(selected[0])];owned=self._item_owned.get(row['id'],0)
            self.item_name.set(row['name'])
            self.item_description.set(f"ID  {row['id']}\n已拥有  {owned:,}\n{row['code']}\n"+(row['note'] or '当前客户端内容 · 可发放'))
        self._item_action_state()

    def _defer_thumbnails(self):
        if self.closed or self._thumbnail_job is not None:return
        self._thumbnail_job=self.window.after_idle(self._load_visible_thumbnails)

    def _load_visible_thumbnails(self):
        self._thumbnail_job=None
        if self.closed or not self.items.winfo_ismapped():return
        visible={self.items.identify_row(y) for y in range(0,self.items.winfo_height(),16)}-{''}
        for iid in self._visible_item_images.keys()-visible:
            if self.items.exists(iid):self.items.item(iid,image='')
        kind=KINDS[self.kind.get()];current={}
        for iid in visible:
            photo=self.images.photo(kind,int(iid))
            self.items.item(iid,image=photo);current[iid]=photo
        # Keep visible photos alive independently of the bounded reuse cache.
        self._visible_item_images=current

    def _item_action_state(self):
        allowed=bool(self.service.can_write());kind=KINDS[self.kind.get()]
        chosen=self.checked_tids or {int(v) for v in self.items.selection()}
        grantable=bool(chosen) and all(self.item_lookup.get(t,{}).get('grantable',False) for t in chosen)
        self.grant_button.configure(state='normal' if allowed and grantable else 'disabled')
        for button in (self.delete_item_button,self.clear_item_button):
            button.configure(state='normal' if allowed and chosen and kind in (2,3,4,5,7,12,15) else 'disabled')

    def _selected_item_ids(self):
        values=sorted(self.checked_tids) if self.checked_tids else [int(v) for v in self.items.selection()]
        if not values:raise ValueError('请勾选或选择物品')
        return values

    def _toggle_item_check(self,event):
        if self.items.identify_column(event.x)!='#0':return
        item=self.items.identify_row(event.y)
        if not item:return
        tid=int(item)
        if tid in self.checked_tids:self.checked_tids.remove(tid)
        else:self.checked_tids.add(tid)
        self.items.item(item,text='☑' if tid in self.checked_tids else '☐')
        self._item_action_state()
        return 'break'

    def _check_all_items(self,checked):
        self.checked_tids={int(i) for i in self.items.get_children()} if checked else set()
        for i in self.items.get_children():self.items.item(i,text='☑' if checked else '☐')
        if not checked:self.items.selection_remove(self.items.selection())
        self._item_action_state()

    def delete_resource(self,all_owned=False):
        self.service.guard();kind=KINDS[self.kind.get()]
        if kind not in (2,3,4,5,7,12,15):raise ValueError('此物品类型暂不支持删除')
        owned=self.service.item_counts(kind);names={r['id']:r['name'] for r in catalog(ITEM_TABLES[kind])}
        items=[];lines=[]
        for tid in self._selected_item_ids():
            amount=owned.get(tid,0);count=amount if all_owned else int(self.quantity.get())
            if all_owned and not amount:continue
            if not 0<count<=amount:raise ValueError(f'{names[tid]}：删除数量超过库存')
            items.append(dict(tid=tid,count=count,expected=amount));lines.append(f'{names[tid]} × {count}')
        if not items:raise ValueError('所选项目没有可删除的库存')
        summary='\n'.join(lines[:12])+(f'\n……共 {len(items)} 种' if len(items)>12 else '')
        if not messagebox.askyesno('删除所选数据',summary+'\n\n修改前自动备份；任一项目无法删除时整批取消。',parent=self.window):return
        return self.run('delete_selected',kind=kind,items=items)

    def _defer_search(self):
        if self._search_job:self.window.after_cancel(self._search_job)
        self._search_job=self.window.after(250,lambda:self.safe(self.filter_items))

    def filter_items(self):
        if self._search_job:self.window.after_cancel(self._search_job)
        self._search_job=None
        kind=KINDS[self.kind.get()];query=self.query.get().strip().casefold()
        catalog_rows=catalog(ITEM_TABLES[kind]);owned=self.service.item_counts(kind);scope=self.item_filter.get()
        rows=[r for r in catalog_rows if query in f"{r['id']} {r['name']} {r['code']} {r.get('search','')}".casefold()
              and (scope!='已拥有' or owned.get(r['id'],0)>0)
              and (scope!='未拥有' or not owned.get(r['id'],0)) and (scope!='可发放' or r['grantable'])]
        selected=self.items.selection();self.items.delete(*self.items.get_children());self.checked_tids.clear()
        self._visible_item_images.clear()
        self.item_lookup={r['id']:r for r in rows};self._item_owned=owned
        for i,r in enumerate(rows):
            self.items.insert('', 'end',iid=str(r['id']),text='☐',values=(r['id'],r['name'],r['code'],owned.get(r['id'],0),r['note']),
                tags=('muted',) if not r['grantable'] else ('alternate',) if i%2 else ())
        if selected and self.items.exists(selected[0]):self.items.selection_set(selected[0]);self.items.see(selected[0])
        self.item_count.set(f'{len(rows):,} 项 / 本类 {len(catalog_rows):,} 项')
        self._defer_thumbnails()
        self._item_details()

    def _unlock_tab(self):
        from gm_customization import CATEGORIES
        outer=self.tabs['解锁与成长']
        _, p = self._scroll_frame(outer)
        self.label(p,'新账号默认按初始配置创建。这里按需补足物品，已有装备和角色等级保留。',True)
        self.unlock_vars={}
        for i,(key,(_,label)) in enumerate(CATEGORIES.items()):
            if i%4==0:row=self.row(p)
            var=tk.BooleanVar(value=False);self.unlock_vars[key]=var
            ttk.Checkbutton(row,text=label,variable=var,style='GM.TCheckbutton',width=19).pack(side='left')
        row=self.row(p)
        self.unlocklevel=self.entry(row,'新角色/搭档等级',1,5)
        self.unlockgearlevel=self.entry(row,'新装备等级',1,5)
        self.unlockcount=self.entry(row,'材料/染色目标数量',1,6)
        row=self.row(p);self.unlockenhance=tk.BooleanVar(value=False);self.unlockevolution=tk.BooleanVar(value=False)
        ttk.Checkbutton(row,text='所选模块全部强化',variable=self.unlockenhance,style='GM.TCheckbutton').pack(side='left',padx=(0,20))
        ttk.Checkbutton(row,text='解锁所选皮肤进化',variable=self.unlockevolution,style='GM.TCheckbutton').pack(side='left')
        self.button(row,'执行勾选解锁',lambda:self.run('unlock_categories',categories=[k for k,v in self.unlock_vars.items() if v.get()],
            level=int(self.unlocklevel.get()),equipment_level=int(self.unlockgearlevel.get()),count=int(self.unlockcount.get()),
            enhance=self.unlockenhance.get(),evolution=self.unlockevolution.get()),write=True)
        self.label(p,'已有对象成长：ID 填 0 表示全部已拥有对象。抓钩为账号共用，ID 和经验均填 0，等级按当前客户端配置校验。',True)
        row=self.row(p)
        kinds={'继承者等级':'character','武器熟练度':'weapon','搭档等级':'fellow','载具等级':'vehicle','抓钩等级':'grappling'}
        self.growthkind=self.combo(row,18,tuple(kinds));self.growthtid=self.entry(row,'目标 ID',0,12)
        self.growthlevel=self.entry(row,'等级',1,5);self.growthexp=self.entry(row,'经验',0,8)
        self.button(row,'保存成长',lambda:self.run('growth',kind=kinds[self.growthkind.get()],tid=int(self.growthtid.get()),
            level=int(self.growthlevel.get()),exp=int(self.growthexp.get())),write=True)
        self.label(p,'背包容量按客户端上限校验，不允许缩小到已拥有数量以下。任务和地图在“任务与地图”页独立设置。',True)
        row=self.row(p);types={'装备背包':1,'仓库':2,'继承者名额':3,'普通模块':5,'装备预设':6,'触发模块':7,'先觉者模块':8}
        self.bagkind=self.combo(row,20,tuple(types));self.bagsize=self.entry(row,'槽位数量',100,8)
        self.button(row,'保存容量',lambda:self.run('inventory_slots',kind=types[self.bagkind.get()],count=int(self.bagsize.get())),write=True)

    def _equipment_tab(self):
        from affix_editor import AffixEditor
        self.equipment_tabs=ttk.Notebook(self.tabs['装备与模块'],style='GM.TNotebook')
        self.equipment_tabs.pack(fill='both',expand=True)
        self.affix_page=ttk.Frame(self.equipment_tabs,style='GM.TFrame')
        module_page=ttk.Frame(self.equipment_tabs,style='GM.TFrame',padding=(0,10))
        self.module_page=module_page
        self.equipment_tabs.add(self.affix_page,text='装备词条')
        self.equipment_tabs.add(module_page,text='模块配置')
        self.affix_editor=AffixEditor(self.affix_page,self.service,self.affixes_saved)
        self.affix_editor.pack(fill='both',expand=True)
        from gm_season_editor import SeasonEditor
        self.season_editor=SeasonEditor(self.equipment_tabs,self.service,self.affixes_saved)
        self.equipment_tabs.add(self.season_editor,text='逆向排列等级')
        p=module_page
        row=self.row(p)
        self.button(row,'已有模块全部升满',lambda:self.run('modules_max'),write=True)
        self.button(row,'扩展装备预设至当前上限',lambda:self.run('presets'),write=True)
        self.label(p,'模块容量与插槽',False)
        row=self.row(p);ttk.Label(row,text='搜索名称 / ID',style='GM.TLabel').pack(side='left',padx=(0,8))
        self.owner_query=tk.StringVar()
        self.owner_search=ttk.Entry(row,textvariable=self.owner_query,style='GM.TEntry',width=35);self.owner_search.pack(side='left',fill='x',expand=True)
        self._owner_trace=self.owner_query.trace_add('write',lambda *_:self.safe(self.filter_owners))
        row=self.row(p);self.owners=self.combo(row,65)
        self.owners.bind('<<ComboboxSelected>>',lambda _:self.safe(self._read_owner))
        self.button(row,'应用活化剂',lambda:self.run('capacity',**self.owner_params()),write=True)
        self.sockets=self.tree(p,('子类','插槽','极性'),(150,150,150),5)
        self.sockets.bind('<<TreeviewSelect>>',lambda _:self.safe(self._read_socket))
        row=self.row(p);self.polarity=self.combo(row,28,('1 · 无极性','2 · 极性 2','3 · 极性 3','4 · 极性 4','5 · 极性 5','6 · 极性 6'))
        self.button(row,'追加所选插槽极性',self.set_socket,write=True)
        row=self.row(p)
        self.button(row,'此对象解锁全部槽类型',lambda:self.run('socket_set',**self.owner_params(),mode='all'),write=True)
        self.button(row,'此对象恢复默认槽类型',lambda:self.run('socket_set',**self.owner_params(),mode='default'),write=True)
        self.label(p,'极性可累积，保留默认类型；触发槽不能极化。恢复默认若导致配装超容则拒绝。活化剂容量按当前客户端的等级与精通配置计算。',True)

    def filter_owners(self):
        old=self.owner_rows[self.owners.current()]['OwnerTid'] if 0<=self.owners.current()<len(getattr(self,'owner_rows',[])) else None
        query=self.owner_query.get().strip().casefold()
        self.owner_rows=[r for r in getattr(self,'_all_owner_rows',[]) if query in r['_label'].casefold()]
        self.owners.configure(values=[r['_label'] for r in self.owner_rows])
        if self.owner_rows:self.owners.current(next((i for i,r in enumerate(self.owner_rows) if r['OwnerTid']==old),0))
        else:self.owners.set('')
        self._read_owner()

    def owner_params(self):
        if self.owners.current()<0:raise ValueError('此账号没有可修改的模块配装')
        o=self.owner_rows[self.owners.current()]['OwnerTid']
        return dict(owner_type=o['Type'],tid=o['TemplateId'])

    def _read_owner(self):
        self.sockets.delete(*self.sockets.get_children())
        if self.owners.current()<0:return
        from initial_profile import socket_types
        self.socket_rows=[dict(SubClassType=k[0],SocketIndex=k[1],Types=sorted(v)) for k,v in socket_types(self.owner_rows[self.owners.current()]).items()]
        for i,s in enumerate(self.socket_rows):
            self.sockets.insert('','end',iid=str(i),values=(s['SubClassType'],s['SocketIndex'],' / '.join(map(str,s['Types']))))

    def _read_socket(self):
        if self.owners.current()<0:return
        s=self.socket_rows[self.selection(self.sockets)]
        self.polarity.current(s['Types'][0]-1)

    def set_socket(self):
        s=self.socket_rows[self.selection(self.sockets)]
        self.run('socket',**self.owner_params(),subclass=s['SubClassType'],index=s['SocketIndex'],polarity=self.polarity.current()+1)

    def affixes_saved(self,result):
        self.refresh_logs()
        self.status.set('修改已保存，操作记录已更新。')
        self.show_result(result)

    def _quests_tab(self):
        p=self.tabs['任务与地图']
        row=self.row(p);self.questquery=self.entry(row,'任务搜索','',24)
        self.questfilter=self.combo(row,14,('进行中','主线任务','支线任务','全部任务'))
        self.questfilter.bind('<<ComboboxSelected>>',lambda _:self.safe(self.filter_quests))
        self.button(row,'筛选',self.filter_quests)
        self.quests=self.tree(p,('ID','任务','数据名','状态 / 目标进度'),(110,290,250,200),8)
        row=self.row(p);self.button(row,'按前置条件接取',lambda:self.quest_action('quest_start'),write=True)
        self.button(row,'GM 完成选中任务',lambda:self.quest_action('quest_complete'),write=True)
        self.button(row,'取消选中任务',lambda:self.quest_action('quest_cancel'),write=True)
        self.complete_all_button=self.button(row,'一键完成全部任务',lambda:self.run('quests_complete_all'),write=True)
        self.label(p,'选中任务：结算一次主线 / 支线奖励。全部任务：含战令、成就、活动，同步解锁地图，不发奖励。',True)
        row=self.row(p);self.maps=self.combo(row,52)
        self.button(row,'解锁所选地图及战区',lambda:self.run('unlock_map',tid=self.map_rows[self.maps.current()]['id']),write=True)
        self.button(row,'解锁全部大地图',self.unlock_all,write=True)
        self.label(p,'地图解锁只开放地图、战区与营地，不跳过主线，也不发通关奖励。',True)

    def filter_quests(self):
        from gameplay_catalog import quests
        from quest_catalog import quest_info_by_id
        definitions=quests()
        saved=quest_info_by_id(self.store.load_collection(self.uid,'quest_info')['Value'])
        query=self.questquery.get().strip().casefold();mode=self.questfilter.get()
        self.quests.delete(*self.quests.get_children())
        for r in catalog('M1QuestData'):
            tid=r['id'];q=saved.get(tid);kind=definitions[tid]['QuestType']
            if mode=='进行中' and (not q or q['CompleteState']!=0):continue
            if mode=='主线任务' and kind!=0:continue
            if mode=='支线任务' and kind!=3:continue
            if query not in f"{tid} {r['name']} {r['code']}".casefold():continue
            state='未接取' if not q else {0:'进行中',1:'待领奖',2:'已完成'}.get(q['CompleteState'],'未知')
            if q and q['CompleteState']==0:
                state+='  '+', '.join(str(p['Count'])+'/'+str(c['Count']) for p,c in zip(q['QuestParams'],definitions[tid]['CompleteConditions']))
            self.quests.insert('','end',iid=str(tid),values=(tid,r['name'],r['code'],state))

    def quest_action(self,action):
        tid=self.selection(self.quests)
        if action!='quest_start' and not messagebox.askokcancel('修改任务进度',
            f'对任务 {tid} 执行“'+('GM 完成并结算奖励' if action=='quest_complete' else '取消接取')+'”？',parent=self.window):return
        self.run(action,tid=tid)

    def unlock_all(self):
        if messagebox.askokcancel('解锁地图','开放全部大地图的战区与营地？剧情进度保持不变。',parent=self.window):
            self.run('unlock_map',tid=0)

    def _log_tab(self):
        p=self.tabs['操作记录']
        self.label(p,'当前账号最近 200 条 GM 操作。只保存操作参数与结果，不记录密码或登录凭据。',True)
        self.logs=self.tree(p,('序号','时间（UTC）','操作','结果'),(65,200,130,560),12)
        self.logs.bind('<<TreeviewSelect>>',lambda _:self.safe(self.log_details))
        row=self.row(p);self.button(row,'刷新记录',self.refresh_logs)
        self.button(row,'导出诊断与记录',self.export_report)

    def refresh_logs(self):
        self.log_rows=self.service.journal();self.logs.delete(*self.logs.get_children())
        for r in self.log_rows:self.logs.insert('','end',iid=str(r['id']),values=(r['id'],r['created_at'],r['action'],r['result_json']))

    def log_details(self):
        r=next(r for r in self.log_rows if r['id']==self.selection(self.logs))
        self.show_result({'操作':r['action'],'参数':json.loads(r['params_json']),'结果':json.loads(r['result_json'])})

    def export_report(self):
        path=filedialog.asksaveasfilename(parent=self.window,title='导出 GM 诊断报告',
                defaultextension='.json',filetypes=[('JSON 报告','*.json')],
                initialfile='GM诊断-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.json')
        if not path:return
        from pathlib import Path
        target=Path(path)
        if target.suffix.lower()!='.json':raise ValueError('诊断报告请使用 .json 扩展名')
        if self.store.path.parent.resolve() in target.resolve().parents:raise ValueError('请将诊断报告导出到存档目录之外')
        temporary=target.with_suffix('.json.tmp')
        temporary.write_text(json.dumps(self.service.diagnostics(),ensure_ascii=False,indent=2),encoding='utf8')
        temporary.replace(target)
        self.status.set('报告已导出：'+str(target))

    def refresh(self):
        info=self.service.overview()
        self.overview_text.configure(state='normal');self.overview_text.delete('1.0','end')
        for key,var in self.metrics.items():var.set(f'{info[key]:,}')
        self.overview_text.insert('end','\n\n'.join(f'{k}    {v}' for k,v in info.items() if k not in self.metrics))
        self.overview_text.configure(state='disabled')
        char_names={r['id']:r['name'] for r in catalog('M1PlayerData')}
        equip_names={r['id']:r['name'] for r in catalog('M1EquipmentData')}
        selected=self.characters.selection()
        self.character_rows=self.store.list_characters(self.uid);self.characters.delete(*self.characters.get_children())
        self._character_images.clear()
        for r in self.character_rows:
            photo=self.images.photo(5,r['Tid']['Id'],(42,42));self._character_images[r['Uid']]=photo
            self.characters.insert('','end',iid=str(r['Uid']),image=photo,values=(r['Uid'],char_names.get(r['Tid']['Id'],r['Tid']['Id']),r['Level'],r['Exp'],r['MaxLevel']))
        if selected and self.characters.exists(selected[0]):self.characters.selection_set(selected[0])
        mastery=self.store.load_mastery(self.uid);self.masterylevel.set(mastery['Level']);self.masteryexp.set(mastery['Exp'])
        old=self.coins.current();balances={r['Type']:r['Count'] for r in self.store.load_currencies(self.uid)}
        self.coin_rows=catalog('M1CurrencyData')
        self.coins.configure(values=[f"{r['name']} · {r['id']} · 余额 {balances.get(r['id'],0)}" for r in self.coin_rows])
        if self.coin_rows:self.coins.current(min(max(0,old),len(self.coin_rows)-1))
        self._coin_limit()
        settings=self.service.safety_settings()
        for key,var in self.limit_vars.items():var.set(str(settings[key]))
        self.gmbackup.set(settings['backup_before_edit'])
        self._all_owner_rows=self.store.load_collection(self.uid,'rune_loadouts')['Value']['Values']
        for r in self._all_owner_rows:
            owner=r['OwnerTid'];tid=owner['TemplateId'];is_player=owner['Type']==5
            r['_label']=f"{'继承者' if is_player else '武器'} · {(char_names if is_player else equip_names).get(tid,tid)} · {tid}"
        self.filter_owners()
        self.season_editor.refresh()
        maps=by_id('M1MapData');self.map_rows=[r for r in catalog('M1MapData') if maps[r['id']]['Type']==1 and not maps[r['id']]['bForTest']]
        old=self.maps.current();self.maps.configure(values=[f"{r['name']} · {r['code']}" for r in self.map_rows])
        if self.map_rows:self.maps.current(min(max(0,old),len(self.map_rows)-1))
        self.filter_items();self.filter_quests();self.refresh_logs()
        self.status.set('当前账号数据已刷新。')

    def _mode_tick(self):
        if self.closed:return
        allowed=bool(self.service.can_write())
        self.mode.set('● 可编辑 · 下次进游戏生效' if allowed else '● 只读 · 游戏运行中或账号已切换')
        for button in self.write_buttons:button.configure(state='normal' if allowed else 'disabled')
        self._item_action_state()
        self.affix_editor.update_mode()
        self.season_editor.update_mode()
        self._poll_job=self.window.after(600,self._mode_tick)

    def close(self):
        if self.closed:return
        self.closed=True
        for job in (self._poll_job,self._search_job,self._thumbnail_job):
            if job:
                try:self.window.after_cancel(job)
                except tk.TclError:pass
        self._poll_job=self._search_job=self._thumbnail_job=None
        self.query.trace_remove('write',self._query_trace)
        self.owner_query.trace_remove('write',self._owner_trace)
        self._visible_item_images.clear();self._character_images.clear();self._detail_image=None;self.images.close()
        self.window.destroy()
        callback,self._on_closed=self._on_closed,None
        if callback:callback()
