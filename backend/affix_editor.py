"""Embedded equipment editor. GMService owns all writes and audit records."""
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog
from custom_affixes import list_items,describe
from gm_affix_extensions import choices,snapshot,PANEL_SCALES,WEAPON_OPTION_LIMIT


class AffixEditor(ttk.Frame):
    KINDS={'普通武器':'gun','超越武器':'weapon','反应堆':'reactor',
           '外部组件':'component','红色模块':'module','核词条':'core','移动工具':'vehicle'}
    UNITS=('属性数值','文档面板值','原始整数')

    def __init__(self,parent,service,on_saved):
        super().__init__(parent,style='GM.TFrame',padding=(0,10))
        self.service=service;self.store=service.store;self.uid=service.uid;self.on_saved=on_saved
        self.widgets=[];self.entries=[];self.items=[];self.slots=[];self.row_buttons=[]
        self.dirty=False;self._loading=False;self._value_traces=[];self.kind_key=None;self.key=None
        ttk.Label(self,text='红卡可增删词条；普通武器最多 15 条，支持跨武器词条。红卡与普通武器可输入掉落范围以外的数值。',
                  style='GM.Muted.TLabel',wraplength=930).pack(anchor='w',pady=(0,8))
        top=ttk.Frame(self,style='GM.TFrame');top.pack(fill='x')
        self.kind=tk.StringVar(value='普通武器')
        self.category=ttk.Combobox(top,textvariable=self.kind,values=list(self.KINDS),state='readonly',width=12,style='GM.TCombobox')
        self.category.pack(side='left');self.category.bind('<<ComboboxSelected>>',lambda _:self.reload_items())
        self.item=tk.StringVar()
        self.choose=ttk.Combobox(top,textvariable=self.item,state='readonly',width=48,style='GM.TCombobox')
        self.choose.pack(side='left',fill='x',expand=True,padx=(12,0));self.choose.bind('<<ComboboxSelected>>',lambda _:self.load())
        item_filter=ttk.Frame(self,style='GM.TFrame');item_filter.pack(fill='x',pady=(6,0))
        ttk.Label(item_filter,text='搜索装备 / 模块名称、ID、UID',style='GM.TLabel').pack(side='left')
        self.item_query=tk.StringVar()
        self.item_search=ttk.Entry(item_filter,textvariable=self.item_query,style='GM.TEntry',width=32)
        self.item_search.pack(side='left',fill='x',expand=True,padx=6)
        self._item_trace=self.item_query.trace_add('write',lambda *_:self.filter_items())
        self.tools=ttk.Frame(self,style='GM.TFrame');self.tools.pack(fill='x',pady=(6,0))
        ttk.Label(self.tools,text='搜索词条',style='GM.TLabel').pack(side='left')
        self.search=tk.StringVar()
        search=ttk.Entry(self.tools,textvariable=self.search,width=24,style='GM.TEntry');search.pack(side='left',padx=6)
        search.bind('<KeyRelease>',lambda _:self.filter_choices())
        self.unit=tk.StringVar(value='属性数值');self._unit='属性数值'
        self.units=ttk.Combobox(self.tools,textvariable=self.unit,values=self.UNITS,state='readonly',width=14,style='GM.TCombobox')
        self.units.pack(side='left',padx=6);self.units.bind('<<ComboboxSelected>>',lambda _:self.change_unit())
        self.add_button=ttk.Button(self.tools,text='增加词条',style='GM.TButton',command=lambda:self.add(False));self.add_button.pack(side='left',padx=4)
        self.penalty_button=ttk.Button(self.tools,text='增加减益槽',style='GM.TButton',command=lambda:self.add(True));self.penalty_button.pack(side='left',padx=4)
        self.extra=ttk.Frame(self,style='GM.TFrame');self.extra.pack(fill='x',pady=(6,0))
        self.import_button=ttk.Button(self.extra,text='导入武器方案',style='GM.TButton',command=self.import_plan);self.import_button.pack(side='left')
        self.export_button=ttk.Button(self.extra,text='导出武器方案',style='GM.TButton',command=self.export_plan);self.export_button.pack(side='left',padx=6)
        ttk.Label(self.extra,text='红武品质（1～400）',style='GM.TLabel').pack(side='left',padx=(12,4))
        self.quality=tk.StringVar();self.quality_entry=ttk.Entry(self.extra,textvariable=self.quality,width=6,style='GM.TEntry');self.quality_entry.pack(side='left')
        self.quality_button=ttk.Button(self.extra,text='保存品质',style='GM.TButton',command=self.save_quality);self.quality_button.pack(side='left',padx=6)
        self.allow_overflow=tk.BooleanVar(value=False)
        self.overflow_button=ttk.Checkbutton(self,text='GM 核数值允许超出参考区间（仍受存储范围限制）',variable=self.allow_overflow,style='GM.TCheckbutton',command=self.overflow_changed)
        self.overflow_button.pack(anchor='w',pady=(6,0))
        actions=ttk.Frame(self,style='GM.TFrame');actions.pack(side='bottom',fill='x',pady=(8,0))
        self.save_button=ttk.Button(actions,text='保存装备词条',style='GM.TButton',command=self.submit);self.save_button.pack(side='right')
        self.reload_button=ttk.Button(actions,text='重新读取',style='GM.TButton',command=self.reload_items);self.reload_button.pack(side='right',padx=8)
        self.status=tk.StringVar()
        ttk.Label(actions,textvariable=self.status,style='GM.Muted.TLabel',wraplength=530).pack(side='left',fill='x',expand=True)
        body=ttk.Frame(self,style='GM.TFrame');body.pack(fill='both',expand=True,pady=(8,0))
        self.canvas=tk.Canvas(body,background=ttk.Style(self).lookup('GM.TFrame','background'),highlightthickness=0,borderwidth=0)
        bar=ttk.Scrollbar(body,orient='vertical',command=self.canvas.yview,style='GM.Vertical.TScrollbar');bar.pack(side='right',fill='y');self.canvas.pack(side='left',fill='both',expand=True)
        self.canvas.configure(yscrollcommand=bar.set)
        self.form=ttk.Frame(self.canvas,style='GM.TFrame');self._form_id=self.canvas.create_window(0,0,window=self.form,anchor='nw')
        self.form.bind('<Configure>',lambda _:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self._form_id,width=e.width))
        self.reload_items()

    def factor(self,slot,choice,mode=None):
        if slot.get('point') or slot.get('perk'):return 1
        mode=mode or self._unit
        if mode=='原始整数':return 1
        if mode=='文档面板值':return choice.get('panel_scale') or 1
        return 10000

    def display(self,value,slot,choice=None,mode=None):
        choice=choice or {}
        return format(Decimal(value)/self.factor(slot,choice,mode),'f')

    def raw(self,text,slot,choice,mode=None):
        n=Decimal(text)
        if not n.is_finite():raise ValueError('数值必须为有限数字')
        factor=self.factor(slot,choice,mode)
        if factor==1 and n!=n.to_integral_value():raise ValueError('点数或原始数值须为整数')
        n*=factor
        if not -(1<<63)<=n<(1<<63):raise ValueError('数值超过存储范围')
        return int(n.to_integral_value(rounding=ROUND_HALF_UP))

    def reload_items(self):
        try:
            self._all_items=list_items(self.store,self.uid,self.KINDS[self.kind.get()])
            self.filter_items(preserve_dirty=False)
        except Exception as exc:self.status.set('读取失败：'+str(exc))

    def filter_items(self,*,preserve_dirty=True):
        query=self.item_query.get().strip().casefold();old=self.key
        self.items=[r for r in self._all_items if query in f"{r['id']} {r.get('tid','')} {r['label']}".casefold()]
        self.choose.configure(values=[r['label'] for r in self.items])
        if self.items:self.choose.current(next((i for i,r in enumerate(self.items) if r['id']==old),0))
        else:self.item.set('')
        same=self.items and self.items[self.choose.current()]['id']==old and self.kind_key==self.KINDS[self.kind.get()]
        if not same:self.load()
        elif not self.dirty or not preserve_dirty:self.load()

    def overflow_changed(self):
        for i in range(len(self.widgets)):self.changed(i,False)
        self.mark_dirty()

    def load(self):
        self._loading=True;self.slots=[];self.expected=[];self.dirty=False;self.key=None;self.quality.set('');self.allow_overflow.set(False)
        self.search.set('');self.kind_key=self.KINDS[self.kind.get()]
        self._unit='文档面板值' if self.kind_key=='gun' else '属性数值';self.unit.set(self._unit)
        try:
            i=self.choose.current()
            if not 0<=i<len(self.items):self.status.set('当前账号没有可编辑的此类装备。');return
            self.key=self.items[i]['id'];self.slots=describe(self.store,self.uid,self.kind_key,self.key)
            self.expected=snapshot(self.slots)
            if self.kind_key=='weapon':
                self.quality_expected=self.service.weapon_quality(self.key);self.quality.set(str(self.quality_expected['Quality']))
            self.status.set(self.hint())
        except Exception as exc:self.key=None;self.slots=[];self.status.set('读取失败：'+str(exc))
        finally:self.render();self._loading=False;self.update_mode();self.canvas.yview_moveto(0)

    def hint(self):
        if self.kind_key=='gun':return '文档未确认单位的词条显示原始整数；支持原始值方案导入导出。'
        if self.kind_key=='module':return '参考范围不限制保存；数值 1 表示属性值 1，百分比效果通常对应 100%。'
        if self.kind_key=='weapon':
            points=[s for s in self.slots if s.get('point')]
            return 'GM 品质点：每组最多 '+str(points[0]['choices'][0]['max'])+'pt，共 '+str(sum(s['choices'][0]['max'] for s in points))+'pt。' if points else '读取品质点配置。'
        if self.kind_key=='core':return '只列当前装备核槽允许的词条；填入时开启此型号核槽，支持显式 GM 超限。'
        return '选择词条并填写范围内数值。'

    def render(self):
        before=self._loading;self._loading=True;self._clear_value_traces()
        for w in self.form.winfo_children():w.destroy()
        self.widgets=[];self.entries=[];self.row_buttons=[]
        for i,slot in enumerate(self.slots):
            row=ttk.Frame(self.form,style='GM.TFrame');row.pack(fill='x',pady=(4,1))
            ttk.Label(row,text=slot['label'],width=17,style='GM.TLabel').pack(side='left')
            choice=ttk.Combobox(row,state='readonly',width=30,style='GM.TCombobox');choice.pack(side='left',fill='x',expand=True)
            selected=next((c for c in slot['choices'] if c['id']==slot['current']['Tid']),{})
            value=tk.StringVar(value=self.display(slot['current']['StatValue'],slot,selected))
            self._value_traces.append((value,value.trace_add('write',self.mark_dirty)))
            entry=ttk.Entry(row,textvariable=value,width=14,style='GM.TEntry');entry.pack(side='left',padx=6);self.entries.append((entry,bool(slot.get('perk'))))
            if slot.get('dynamic'):
                button=ttk.Button(row,text='移除',style='GM.TButton',command=lambda j=i:self.remove(j));button.pack(side='left');self.row_buttons.append(button)
            limit=tk.StringVar();ttk.Label(self.form,textvariable=limit,style='GM.Muted.TLabel',wraplength=820).pack(anchor='w',padx=(135,0))
            self.widgets.append((choice,value,limit));choice.bind('<<ComboboxSelected>>',lambda _,j=i:self.changed(j,True))
        self.filter_choices();self._loading=before;self.update_mode()

    def filter_choices(self):
        query=self.search.get().strip().casefold()
        for i,(slot,(combo,_,_)) in enumerate(zip(self.slots,self.widgets)):
            selected=self.selected(i,required=False)
            tid=selected['id'] if selected else slot['current']['Tid']
            visible=[c for c in slot['choices'] if c['id']==tid or query in f"{c['id']} {c['label']} {c.get('code','')}".casefold()]
            slot['_visible']=visible
            combo.configure(values=[c['label']+' · '+str(c['id']) for c in visible])
            index=next((j for j,c in enumerate(visible) if c['id']==tid),-1)
            if index>=0:combo.current(index)
            else:combo.set('')
            self.changed(i,False)

    def selected(self,i,required=True):
        slot=self.slots[i];index=self.widgets[i][0].current();available=slot.get('_visible',[])
        if 0<=index<len(available):return available[index]
        if required:raise ValueError('请为每个槽位选择当前版本存在的词条')
        return None

    def changed(self,i,reset):
        _,value,limit=self.widgets[i];slot=self.slots[i];c=self.selected(i,False)
        if c is None:limit.set('当前词条代码未在本版本数据中找到，请重新选择。');return
        if slot.get('optional') and c['id']==0:limit.set('此槽位为空，选择属性可填入词条。')
        elif slot.get('perk'):limit.set('')
        else:
            suffix='（仅供参考，可超出）' if slot.get('unbounded') or (slot.get('core') and self.allow_overflow.get()) else ''
            unit='原始整数' if self._unit=='原始整数' else '属性值' if self._unit=='属性数值' else '文档面板值' if c.get('panel_scale') else '原始整数（面板单位未确认）'
            limit.set(f"{unit} · {'参考范围' if suffix else '范围'}：{self.display(c['min'],slot,c)} ～ {self.display(c['max'],slot,c)}{suffix}")
            if slot.get('core') and c.get('spans'):
                spans=' / '.join(self.display(lo,slot,c)+'～'+self.display(hi,slot,c) for lo,hi in c['spans'])
                limit.set(f"{unit} · 核区间：{spans}；步长 {self.display(c['step'],slot,c)}{suffix}")
        if reset:value.set(self.display(c['max'],slot,c));self.mark_dirty()

    def collect(self):
        values=[]
        for i,(slot,(_,value,_)) in enumerate(zip(self.slots,self.widgets)):
            c=self.selected(i);v=dict(Tid=c['id'],StatValue=self.raw(value.get(),slot,c))
            if 'index' in slot:v['Index']=slot['index']
            values.append(v)
        return values

    def capture(self):
        for slot,v in zip(self.slots,self.collect()):slot['current']=v

    def change_unit(self):
        previous=self._unit
        try:
            self.capture();self._unit=self.unit.get();self.render()
        except Exception as exc:self.unit.set(previous);self.status.set(str(exc))

    def renumber(self):
        if self.kind_key=='module':
            self.slots.sort(key=lambda s:s['index'])
            counts={False:0,True:0}
            for s in self.slots:
                negative=s['index']>=11;counts[negative]+=1
                s['index']=(10 if negative else -1)+counts[negative]
                s['label']=('减益' if negative else '增益')+f'词条 {counts[negative]}'
                s['current']['Index']=s['index']
        else:
            self.slots.sort(key=lambda slot: slot['index'])
            for slot in self.slots:slot['label']=f"武器词条 {slot['index']+1}"

    def add(self,negative=False):
        try:
            self.service.guard()
            if self.key is None or self.kind_key not in ('module','gun'):return
            self.capture()
            if self.kind_key=='gun' and len(self.slots)>=WEAPON_OPTION_LIMIT:raise ValueError('武器最多 15 条词条')
            n=sum((s['index']>=11)==negative for s in self.slots) if self.kind_key=='module' else len(self.slots)
            if self.kind_key=='module' and n>=(9 if negative else 10):raise ValueError('此类红卡槽位已用完（增益 10 个、减益 9 个）')
            available=list(choices(self.kind_key));used={s['current']['Tid'] for s in self.slots}
            candidates=[c for c in available if c['id'] not in used]
            c=next((c for c in candidates if ('_Panelty_' in c.get('code',''))==negative),None)
            if c is None:raise ValueError('没有更多可添加的词条代码')
            s=dict(label='',choices=available,current=dict(Tid=c['id'],StatValue=c['max']),dynamic=True,unbounded=True)
            if self.kind_key=='module':s['index']=11+n if negative else n
            else:
                used_indices = {slot.setdefault('index', i) for i, slot in enumerate(self.slots)}
                s['index'] = next(i for i in range(WEAPON_OPTION_LIMIT) if i not in used_indices)
            self.slots.append(s);self.renumber();self.render();self.mark_dirty()
        except Exception as exc:self.status.set(str(exc))

    def remove(self,index):
        try:
            self.service.guard();self.capture()
            if self.kind_key=='module' and self.slots[index]['index']<10 and sum(s['index']<10 for s in self.slots)==1:
                raise ValueError('红卡至少保留一个增益槽')
            if self.kind_key == 'gun':
                for i, slot in enumerate(self.slots):slot.setdefault('index', i)
            self.slots.pop(index);self.renumber();self.render();self.mark_dirty()
        except Exception as exc:self.status.set(str(exc))

    def import_plan(self):
        try:
            self.service.guard()
            if self.kind_key!='gun' or self.key is None:return
            path=filedialog.askopenfilename(parent=self,title='导入武器词条方案',filetypes=[('JSON 方案','*.json')])
            if not path:return
            file=Path(path)
            if file.stat().st_size>131072:raise ValueError('方案文件过大')
            plan=json.loads(file.read_text(encoding='utf-8-sig'));values=plan.get('options')
            if not isinstance(values,list) or len(values)>WEAPON_OPTION_LIMIT:raise ValueError('方案须包含最多 15 条 options')
            available=list(choices('gun'));lookup={c['id']:c for c in available};slots=[];seen=set()
            for i,v in enumerate(values):
                tid=v.get('tid')
                if type(tid) is not int or tid not in lookup or tid in seen:raise ValueError('方案有未知或重复词条代码')
                seen.add(tid);c=lookup[tid]
                if 'raw' in v:
                    raw=v['raw']
                    if type(raw) is not int:raise ValueError('raw 须为整数')
                elif 'value' in v and tid in PANEL_SCALES:
                    raw=self.raw(str(v['value']),{},c,'文档面板值')
                else:raise ValueError(f'{tid} 未确认面板单位，请在方案中提供 raw 原始整数')
                if not -(1<<31)<=raw<(1<<31):raise ValueError('武器词条原始数值须在有符号 32 位范围内')
                index = v.get('index', i)
                if type(index) is not int or not 0 <= index < WEAPON_OPTION_LIMIT or any(s['index'] == index for s in slots):
                    raise ValueError('方案含无效或重复的武器槽位')
                slots.append(dict(index=index,choices=available,current=dict(Tid=tid,StatValue=raw),dynamic=True,unbounded=True))
            self.slots=slots;self.renumber();self.render();self.mark_dirty()
            self.status.set(f'已导入 {len(slots)} 条到当前选中武器 {self.key}；点击保存后生效。')
        except Exception as exc:self.status.set('导入失败：'+str(exc))

    def export_plan(self):
        try:
            if self.kind_key!='gun' or self.key is None:return
            values=self.collect()
            path=filedialog.asksaveasfilename(parent=self,title='导出武器词条方案',defaultextension='.json',initialfile=f'武器词条-{self.key}.json',filetypes=[('JSON 方案','*.json')])
            if not path:return
            target=Path(path)
            if target.suffix.lower()!='.json':raise ValueError('方案文件须为 .json')
            plan=dict(equipment_uid=self.key,format='tfd-gm-raw-v1',options=[dict(tid=v['Tid'],raw=v['StatValue'],**({'index':v['Index']} if 'Index' in v else {})) for v in values])
            temporary=target.with_name(target.name+'.tmp');temporary.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(target)
            self.status.set('已导出原始数值方案。')
        except Exception as exc:self.status.set('导出失败：'+str(exc))

    def save_quality(self):
        try:
            self.service.guard()
            if self.kind_key!='weapon' or self.key is None:return
            if self.dirty:raise ValueError('请先保存或重新读取未保存的词条，再修改品质')
            result=self.service.execute('weapon_quality',key=self.key,quality=int(self.quality.get()),expected=self.quality_expected)
            self.load();self.status.set('红武品质及对应词条已保存。');self.on_saved(result)
        except Exception as exc:self.status.set('品质未保存：'+str(exc))

    def mark_dirty(self,*_):
        if not self._loading:self.dirty=True;self.status.set('有未保存的装备词条修改。')

    def _clear_value_traces(self):
        for value,token in self._value_traces:value.trace_remove('write',token)
        self._value_traces.clear()

    def destroy(self):
        self.item_query.trace_remove('write',self._item_trace)
        self._clear_value_traces();super().destroy()

    def update_mode(self):
        allowed=bool(self.service.can_write());exists=self.key is not None;dynamic=self.kind_key in ('module','gun')
        self.save_button.configure(state='normal' if allowed and exists and (self.widgets or dynamic) else 'disabled')
        for choice,_,_ in self.widgets:choice.configure(state='readonly' if allowed else 'disabled')
        for entry,perk in self.entries:entry.configure(state='normal' if allowed and not perk else 'disabled')
        for button in self.row_buttons:button.configure(state='normal' if allowed else 'disabled')
        self.units.configure(state='readonly' if (dynamic or self.kind_key=='core') and allowed else 'disabled')
        self.overflow_button.configure(state='normal' if self.kind_key=='core' and exists and allowed else 'disabled')
        self.add_button.configure(state='normal' if dynamic and exists and allowed else 'disabled')
        self.penalty_button.configure(state='normal' if self.kind_key=='module' and exists and allowed else 'disabled')
        self.import_button.configure(state='normal' if self.kind_key=='gun' and exists and allowed else 'disabled')
        self.export_button.configure(state='normal' if self.kind_key=='gun' and exists else 'disabled')
        for widget in (self.quality_entry,self.quality_button):widget.configure(state='normal' if self.kind_key=='weapon' and exists and allowed else 'disabled')
        if not allowed:self.status.set('当前为只读状态；停止游戏并保持原账号登录后可编辑。')

    def submit(self):
        try:
            self.service.guard()
            if self.key is None:raise ValueError('没有可保存的装备')
            result=self.service.execute('affixes',kind=self.kind_key,key=self.key,values=self.collect(),expected=self.expected,allow_overflow=self.allow_overflow.get() if self.kind_key=='core' else False)
            self.load();self.status.set('装备词条已保存，下次进游戏生效。');self.on_saved(result)
            return result
        except (ValueError,InvalidOperation) as exc:self.status.set(str(exc))
        except Exception as exc:self.status.set('保存未完成：'+str(exc))
