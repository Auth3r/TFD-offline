"""GM save-import dialog; all sources are discovered in this installation."""
import tkinter as tk
from tkinter import ttk,messagebox


class SaveMigrationDialog:
    def __init__(self,gm,migration,on_complete=None):
        self.gm=gm;self.migration=migration;self.on_complete=on_complete
        self.window=tk.Toplevel(gm.window);self.window.title('存档迁移')
        self.window.geometry('860x490');self.window.minsize(700,430);self.window.transient(gm.window)
        self.window.columnconfigure(0,weight=1);self.window.rowconfigure(1,weight=1)
        ttk.Label(self.window,text='自动识别当前目录内的存档，整份迁入指定账号。来源存档保留；目标已有存档需确认替换。',wraplength=810).grid(row=0,column=0,sticky='w',padx=18,pady=14)
        frame=ttk.Frame(self.window);frame.grid(row=1,column=0,sticky='nsew',padx=18)
        self.tree=ttk.Treeview(frame,columns=('name','characters','path'),show='headings',selectmode='browse')
        for key,label,width in (('name','来源名称',150),('characters','角色数',65),('path','文件位置 / 状态',550)):
            self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=50)
        bar=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        row=ttk.Frame(self.window);row.grid(row=2,column=0,sticky='ew',padx=18,pady=14)
        ttk.Label(row,text='迁入账号').pack(side='left')
        self.target=ttk.Combobox(row,state='readonly',width=45);self.target.pack(side='left',padx=10)
        ttk.Button(row,text='刷新扫描',command=self.refresh).pack(side='right')
        ttk.Label(self.window,text='目标账号需先在本启动器登录一次。迁移包含角色、任务、装备、模块与预设；不会转移授权。',wraplength=810).grid(row=3,column=0,sticky='w',padx=18)
        self.status=tk.StringVar();ttk.Label(self.window,textvariable=self.status,wraplength=810).grid(row=4,column=0,sticky='w',padx=18,pady=10)
        buttons=ttk.Frame(self.window);buttons.grid(row=5,column=0,sticky='e',padx=18,pady=(0,14))
        ttk.Button(buttons,text='取消',command=self.window.destroy).pack(side='left',padx=8)
        self.submit=ttk.Button(buttons,text='迁移到所选账号',command=self.execute);self.submit.pack(side='left')
        self.refresh();self.window.grab_set()

    def refresh(self):
        try:
            self.sources=self.migration.sources();self.targets=self.migration.targets()
            self.tree.delete(*self.tree.get_children())
            for i,source in enumerate(self.sources):
                display=str(source.path.relative_to(self.migration.application_dir)) if source.path.is_relative_to(self.migration.application_dir) else str(source.path)
                self.tree.insert('','end',iid=str(i),values=(source.name or '无法读取',source.characters,source.error or display))
            self.target.configure(values=[f'{a.username}  [{a.account_id[:8]}]' for a in self.targets])
            if self.targets:
                selected=next((i for i,a in enumerate(self.targets) if self.migration.accounts.save_path(a)==self.gm.store.path),0)
                self.target.current(selected)
            self.status.set(f'找到 {len(self.sources)} 份存档。请选择来源和目标账号。')
        except Exception as exc:self.status.set('扫描失败：'+str(exc))

    def execute(self):
        try:
            chosen=self.tree.selection();index=self.target.current()
            if not chosen or index<0:raise ValueError('请选择来源存档和目标账号。')
            plan=self.migration.plan(self.sources[int(chosen[0])],self.targets[index])
            warning='目标已有存档，本次将整份替换，无法合并。\n' if plan.replaces_existing else ''
            message=f'来源：{plan.source.name}（{plan.source.characters} 个角色）\n目标账号：{plan.target.username}\n\n{warning}来源文件会保留。确认迁移？'
            if not messagebox.askyesno('确认存档迁移',message,parent=self.window):return
            self.submit.configure(state='disabled');self.status.set('正在校验并迁移存档，请稍候…');self.window.update_idletasks()
            result=self.migration.execute(plan,replace=plan.replaces_existing)
            messagebox.showinfo('迁移完成',f'已迁入 {plan.target.username}，共 {result["角色数"]} 个角色。\n下次登录该账号进入游戏即可读取。',parent=self.window)
            self.window.destroy();self.gm.close()
            if self.on_complete:self.on_complete(result)
        except Exception as exc:
            self.status.set('迁移未完成：'+str(exc));self.submit.configure(state='normal')
