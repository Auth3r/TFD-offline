"""Account-scoped offline GM commands; no listener or live-game writes."""
from copy import deepcopy
from functools import lru_cache
import json
from quest_catalog import quest_info_by_id
from runtime_content import by_id
from inventory_transactions import InventoryTransaction
from gm_bulk import grant as grant_selected,delete as delete_selected,rename as rename_player

ITEM_TABLES = {2:'M1EquipmentData',3:'M1ConsumableItemData',4:'M1RuneData',5:'M1PlayerData',
               7:'M1CustomizingItemData',8:'M1TitleData',9:'M1RecordData',12:'M1FellowData',
               13:'M1MedalData',15:'M1CollectibleItemData',16:'M1VehicleData'}


def name_key(row):
    candidates=[row.get('StringId'),row.get('StringIdName'),row.get('Title')]
    candidates.extend(v.get('StringId') for v in row.get('DetailDataList',row.get('Medal',[])))
    return next((v for v in candidates if isinstance(v,str) and v and v.casefold()!='none'),'')

# User-facing aliases for known essentials; unknown names retain captured text.
ALIASES = {101000001:'雷皮克',101000002:'阿贾克斯',101000003:'维艾莎',
           610002002:'金斯顿',262031001:'结晶催化剂',262031007:'能量活化剂'}


def number(value, label, low=0, high=9999999999):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label}须为 {low}～{high} 的整数')
    return value


@lru_cache(maxsize=16)
def catalog(table):
    from runtime_content import labels as content_labels
    definitions=by_id(table)
    keys={name_key(r) for r in definitions.values()}
    labels=content_labels(keys)
    from client_localization import labels as local_labels
    official=local_labels(keys);english=local_labels(keys,english=True)
    result=[]
    for tid,r in definitions.items():
        key=name_key(r)
        name=official.get(key) or ALIASES.get(tid,labels.get(key,r['RowName']))
        if table=='M1CurrencyData' and key not in official:name={1:'金币',4:'库伊伯碎片',5:'卡利伯'}.get(tid,name)
        if table=='M1ConsumableItemData' and key not in official and tid in by_id('M1ExpGrantItemData'):
            exp=by_id('M1ExpGrantItemData')[tid]
            name={1:'角色经验道具',2:'武器熟练度道具',3:'搭档经验道具'}.get(exp['GrantType'],'经验道具')+' · '+str(exp['GrantExpValue'])
        available=True
        if table=='M1EquipmentData':
            from full_gear import catalog as gear_catalog
            available=any(v['Tid']==tid for v in gear_catalog()[0]['items'])
        notes=[] if available else ['技能临时装备（不入永久背包）']
        if key not in official:notes.append('客户端未提供简体名称')
        result.append(dict(id=tid,name=name,code=r['RowName'],grantable=available,
                           note='；'.join(notes),name_source='client_zh_hans' if key in official else 'fallback',
                           search=' '.join(v for v in (english.get(key,''),ALIASES.get(tid,'')) if v)))
    return sorted(result,key=lambda v:v['id'])


class GMService:
    def __init__(self,store,uid,can_write):
        self.store,self.uid,self.can_write=store,uid,can_write
        with store.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():
                raise ValueError('当前账号不存在')

    def guard(self):
        if not self.can_write():
            raise ValueError('当前为只读状态：请停止游戏，并保持原账号登录后再操作。')

    def _log(self,db,action,params,result):
        db.execute("""CREATE TABLE IF NOT EXISTS local_gm_actions (
            id INTEGER PRIMARY KEY, account_uid INTEGER NOT NULL REFERENCES accounts(uid),
            action TEXT NOT NULL, params_json TEXT NOT NULL, result_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""")
        db.execute('INSERT INTO local_gm_actions(account_uid,action,params_json,result_json) VALUES(?,?,?,?)',
                   (self.uid,action,json.dumps(params,ensure_ascii=False),json.dumps(result,ensure_ascii=False)))

    def execute(self,action,**params):
        self.guard()
        from gm_safety import load,save,backup,numeric_state,validate_numbers,validate_login
        with self.store.connection() as db:
            settings=load(db,self.uid);before=numeric_state(db,self.uid)
        if action=='safety_settings':
            with self.store.connection() as db:
                db.execute('BEGIN IMMEDIATE');self.guard()
                if set(params)!={'values'}:raise ValueError('保护设置参数无效')
                result={'保护设置':save(db,self.uid,params['values'])}
                self._log(db,action,params,result)
            return result
        backup_path=backup(self.store,dict(settings,backup_before_edit=True) if action in ('delete_material','delete_selected','rename') else settings)
        def check(db):
            self.guard();validate_numbers(db,self.uid,before)
            validate_login(self.store,db,self.uid)
        if action in ('quest_start','quest_complete','quest_cancel'):
            result=self._quest(action,before_commit=check,**params)
            if backup_path:result['修改前备份']=backup_path
            # Quest methods own their transaction. Never present a committed
            # reward as failed merely because its audit log could not be saved.
            try:
                with self.store.connection() as db:self._log(db,action,params,result)
            except Exception as exc:result['日志提示']='进度已保存，但日志写入失败：'+str(exc)
            return result
        from gm_customization import unlock,progression,inventory_slots,sockets,validate_changes
        actions={'unlock_categories':lambda tx,**p:unlock(self,tx,**p),
                 'growth':lambda tx,**p:progression(self,tx,**p),
                 'inventory_slots':lambda tx,**p:inventory_slots(self,tx,**p),
                 'socket_set':lambda tx,**p:sockets(self,tx,**p),
                 'character':self._character,'mastery':self._mastery,'currency':self._currency,
                 'grant':self._grant,'grant_selected':lambda tx,**p:grant_selected(self,tx,**p),
                 'delete_selected':lambda tx,**p:delete_selected(tx,**p),
                 'rename':lambda tx,**p:rename_player(tx,**p),'delete_material':self._delete_material,'weapon_quality':self._weapon_quality,'mail_send':self._mail_send,'materials':self._materials,'socket':self._socket,
                 'capacity':self._capacity,'modules_max':self._modules_max,'presets':self._presets,
                 'unlock_map':self._unlock_map,'affixes':self._affixes,
                 'season_level':self._season_level,
                 'quests_complete_all':self._quests_complete_all,
                 'normalize_currencies':__import__('gm_safety').normalize_currencies}
        if action not in actions:raise ValueError('未知 GM 操作')
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');self.guard()
            if not db.execute('SELECT 1 FROM characters WHERE account_uid=?',(self.uid,)).fetchone():
                raise ValueError('请先在游戏内创建初始角色，再使用 GM 修改存档。')
            before=numeric_state(db,self.uid)
            tx=InventoryTransaction(db,self.uid)
            result=actions[action](tx,**params)
            if action in ('character','mastery'):
                from initial_profile import refresh_capacity
                for o in tx.read('rune_loadouts')['Values']:refresh_capacity(tx,o)
            validate_changes(self,tx)
            tx.flush(notify=False)
            if action=='quests_complete_all':
                # Read the just-written quests through the normal unlock path,
                # in this same transaction. Its mission inference is shared
                # with normal play; an audit failure rolls everything back.
                from world_progress import load
                load(db,self.uid)
                missions=InventoryTransaction(db,self.uid).read('mission_info')['MissionInfos']
                result['已完成关联关卡数']=sum(m['Complete'] for m in missions)
            check(db)
            if backup_path:result['修改前备份']=backup_path
            self._log(db,action,params,result)
            return result

    def _affixes(self,tx,kind,key,values,expected=None,allow_overflow=False):
        from custom_affixes import apply
        number(key,'装备 ID',1)
        return apply(tx,kind,key,values,expected,allow_overflow=allow_overflow)

    def season_level(self):
        from gm_season_extensions import season_snapshot
        with self.store.connection() as db:return season_snapshot(InventoryTransaction(db,self.uid))

    def _season_level(self,tx,**params):
        from gm_season_extensions import set_season_level
        return set_season_level(tx,**params)

    def _weapon_quality(self,tx,key,quality,expected=None):
        from gm_affix_extensions import set_quality
        number(key,'武器 UID',1)
        return set_quality(tx,key,quality,expected)

    def weapon_quality(self,key):
        from gm_affix_extensions import quality_snapshot
        with self.store.connection() as db:return quality_snapshot(InventoryTransaction(db,self.uid),key)

    def _delete_material(self,tx,tid,count,expected):
        from interaction_inventory import consume
        if type(tid) is not int or tid not in by_id('M1ConsumableItemData'):raise ValueError('请选择材料或消耗品')
        row=next((r for r in tx.read('material_inventory')['Consumables'] if r['Tid']==tid),None)
        if row is None:raise ValueError('当前账号没有该资源')
        if type(expected) is not int or row['Count']!=expected:raise ValueError('资源数量已改变，请刷新后重新删除')
        number(count,'删除数量',1,row['Count']);before=row['Count']
        consume(tx,tid,count)
        return {'资源 ID':tid,'原数量':before,'删除数量':count,'剩余数量':before-count}

    def safety_settings(self):
        from gm_safety import load
        with self.store.connection() as db:return load(db,self.uid)

    def overview(self):
        with self.store.connection() as db:
            tx=InventoryTransaction(db,self.uid)
            quests=[q for g in tx.read('quest_info')['QuestGroups'] for q in g['QuestInfos']]
            world=db.execute('SELECT value_json FROM account_world_state WHERE account_uid=?',(self.uid,)).fetchone()
            pending=sum(bool(json.loads(r[0]).get('DeferredRewards')) for r in db.execute(
                'SELECT result_json FROM local_mission_receipts WHERE account_uid=?',(self.uid,)))
            return {'账号 UID':self.uid,'游戏昵称':db.execute('SELECT name FROM accounts WHERE uid=?',(self.uid,)).fetchone()[0],'存档':str(self.store.path),
                    '角色数':db.execute('SELECT count(*) FROM characters WHERE account_uid=?',(self.uid,)).fetchone()[0],
                    '装备数':len(tx.read('equipment_inventory')['Equipments']),
                    '模块种类':len(tx.read('support_inventory')['Runes']),
                    '材料种类':len(tx.read('material_inventory')['Consumables']),
                    '外观种类':len(tx.read('customize_inventory')['GainItems']),
                    '进行中任务':sum(q['CompleteState']==0 for q in quests),
                    '已完成任务':sum(q['CompleteState']==2 for q in quests),
                    '已解锁地图':len(json.loads(world[0])['UnlockedFields']) if world else 0,
                    '待补发奖励记录':pending}

    def journal(self):
        with self.store.connection() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_gm_actions'").fetchone():return []
            return [dict(r) for r in db.execute(
                'SELECT id,action,params_json,result_json,created_at FROM local_gm_actions WHERE account_uid=? ORDER BY id DESC LIMIT 200',(self.uid,))]

    def diagnostics(self):
        errors=[]
        with self.store.connection() as db:
            integrity=[r[0] for r in db.execute('PRAGMA quick_check')]
            if integrity!=['ok']:errors.extend(integrity)
            errors.extend(str(tuple(r)) for r in db.execute('PRAGMA foreign_key_check'))
            for r in db.execute('SELECT collection_key,value_json FROM account_collections WHERE account_uid=?',(self.uid,)):
                try:self.store._collection_value(self.uid,r[0],json.loads(r[1]))
                except Exception as exc:errors.append(f'{r[0]}: {exc}')
            from gm_safety import validate_login,currency_limit
            try:validate_login(self.store,db,self.uid)
            except Exception as exc:errors.append('登录数据校验: '+str(exc))
            overlimits=[]
            for tid,amount in db.execute('SELECT currency_type,amount FROM account_currencies WHERE account_uid=?',(self.uid,)):
                try:
                    maximum=currency_limit(db,self.uid,tid)
                    if not 0<=amount<=maximum:overlimits.append(dict(Type=tid,Count=amount,Limit=maximum))
                except ValueError as exc:errors.append(str(exc))
            pending=[dict(MissionId=r[0],Awards=json.loads(r[1])['DeferredRewards'])
                     for r in db.execute('SELECT mission_tid,result_json FROM local_mission_receipts WHERE account_uid=?',(self.uid,))
                     if json.loads(r[1]).get('DeferredRewards')]
        return {'数据检查':'通过' if not errors else '发现问题','问题':errors,'待补发奖励':pending,
                '超出GM保护上限的旧余额':overlimits,'保护设置':self.safety_settings(),
                '账号概况':self.overview(),'实机验证':'此检查不代表任务实机通关。','GM操作记录':self.journal()}

    def _character(self,tx,character_uid,level,exp=0,select=False):
        from experience_rewards import levels
        number(character_uid,'角色 UID',1)
        row=tx.db.execute('SELECT * FROM characters WHERE uid=? AND account_uid=?',(character_uid,self.uid)).fetchone()
        if row is None:raise ValueError('角色不属于当前账号')
        number(level,'等级',1,max(levels()))
        number(exp,'当前等级经验',0,max(0,int(levels()[level]['RequiredExp'])-1))
        if type(select) is not bool:raise ValueError('选择角色参数无效')
        tx.db.execute("""UPDATE characters SET level=?,exp=?,max_level=max(max_level,?),
            revision=revision+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE uid=? AND account_uid=?""",
                      (level,exp,level,character_uid,self.uid))
        if select:
            tx.db.execute('INSERT INTO account_character_selection VALUES(?,?) ON CONFLICT(account_uid) DO UPDATE SET character_uid=excluded.character_uid',(self.uid,character_uid))
        return {'角色 UID':character_uid,'原等级':row['level'],'等级':level,'经验':exp,'设为出战角色':select}

    def _mastery(self,tx,level,exp=0):
        definitions=by_id('M1MasteryLevelData')
        number(level,'精通等级',1,min(40,max(definitions)))
        # Mastery XP can keep accumulating while rank-up awaits its NPC action.
        from gm_safety import load
        number(exp,'精通经验',0,load(tx.db,self.uid)['mastery_exp_max'])
        old=dict(tx.db.execute('SELECT level,exp FROM account_mastery WHERE account_uid=?',(self.uid,)).fetchone())
        tx.db.execute('UPDATE account_mastery SET level=?,exp=?,revision=revision+1 WHERE account_uid=?',(level,exp,self.uid))
        return {'原值':old,'精通等级':level,'经验':exp}

    def _currency(self,tx,tid,amount,mode='set'):
        from gm_safety import currency_limit
        limit=currency_limit(tx.db,self.uid,tid)
        number(amount,'金额',0,limit)
        if mode not in ('set','add'):raise ValueError('货币操作无效')
        old=tx.currency_balance(tid)
        target=amount if mode=='set' else old+amount
        number(target,'最终余额',0,limit);tx.currency(tid,target-old)
        return {'货币 ID':tid,'原余额':old,'余额':target}

    def _mail_send(self,tx,**params):
        from mailbox_actions import enqueue
        return enqueue(tx,**params)

    def _grant(self,tx,kind,tid,count=1,level=0,enhance=False):
        if kind not in ITEM_TABLES or tid not in by_id(ITEM_TABLES[kind]):raise ValueError('未知物品类型或 ID')
        from gm_safety import load
        limits=load(tx.db,self.uid)
        number(count,'数量',1,limits['equipment_count_max'] if kind==2 else limits['grant_count_max']);number(level,'装备等级',0,190)
        if kind in (5,8,12,13):
            from gm_inventory import unique
            unique(tx,kind,tid)
        elif kind==4:
            from support_items import catalog as support_catalog
            spec=support_catalog()[0]['runes'].get(str(tid))
            if not spec:raise ValueError('该模块尚无本地配置')
            if type(enhance) is not bool:raise ValueError('强化选项无效')
            tx.grant(kind,tid,count,enchant=max(v['Level'] for v in spec['Levels']) if enhance else 0)
        elif kind==2:
            from gm_inventory import equipment
            equipment(tx,tid,count,level)
        elif kind==7:
            from item_box_schemas import box
            maximum=by_id('M1CustomizingItemData')[tid]['MaxStackCount']
            row=next((r for r in tx.read('customize_inventory')['GainItems'] if r['Tid']==tid),None)
            if row is None:tx.grant(kind,tid,min(count,maximum))
            elif maximum>1:
                if row['StackCount']+count>maximum:raise ValueError('外观道具数量超过库存上限')
                row['StackCount']+=count;tx.updated.append(box(7,row))
        else:tx.grant(kind,tid,count,level)
        return {'物品 ID':tid,'申请数量':count,'说明':'已写入当前账号；继承者、称号、搭档、载具、奖章及收藏解锁不会重复生成。'}

    def item_counts(self,kind):
        if kind not in ITEM_TABLES:raise ValueError('未知物品分类')
        if kind==5:return {v['Tid']['Id']:1 for v in self.store.list_characters(self.uid)}
        key,field,idkey={2:('equipment_inventory','Equipments','Tid'),3:('material_inventory','Consumables','Tid'),
            4:('support_inventory','Runes','Tid'),7:('customize_inventory','GainItems','Tid'),8:('title_inventory','GainTitles','Id'),
            9:('material_inventory','RecordInfos','Tid'),12:('support_inventory','FellowInfos','Tid'),13:('medal_inventory','MedalInfos','Tid'),
            15:('material_inventory','Collectibles','Tid'),16:('support_inventory','Vehicles','Tid')}[kind]
        counts={}
        for row in self.store.load_collection(self.uid,key)['Value'][field]:
            amount=sum(v['StackCount'] for v in row['Items']) if kind==4 else row.get('Count',row.get('StackCount',1))
            counts[row[idkey]]=counts.get(row[idkey],0)+amount
        return counts

    def _materials(self,tx,target=9999):
        from interaction_inventory import singleton
        from gm_safety import load
        number(target,'材料目标库存',1,load(tx.db,self.uid)['material_target_max'])
        misc=singleton('M1RuneMiscData')
        ids={misc['RuneSocketGrantItem']['TemplateId'],misc['CharacterRuneCostIncreaseResource']['ItemData']['TemplateId']}
        ids.update(by_id('M1ExpGrantItemData'))
        owned={r['Tid']:r['Count'] for r in tx.read('material_inventory')['Consumables']};changed=0
        for tid in sorted(ids):
            if owned.get(tid,0)<target:tx.grant(3,tid,target-owned.get(tid,0));changed+=1
        return {'补足材料种类':changed,'目标库存':target,'范围':'催化剂、活化剂、角色/武器/搭档经验道具'}

    def _owner(self,tx,owner_type,tid):
        from interaction_inventory import owner
        return owner(tx,dict(Type=owner_type,TemplateId=tid))

    def _capacity(self,tx,owner_type,tid):
        o=self._owner(tx,owner_type,tid);o['HasAdditionalCapacity']=True
        from initial_profile import refresh_capacity
        refresh_capacity(tx,o)
        return {'对象':tid,'基础容量':o['MaxCapacityBase'],'活化剂状态':True,'说明':'容量按当前客户端等级、精通与活化剂配置计算，辅助槽容量另计。'}

    def _socket(self,tx,owner_type,tid,subclass,index,polarity):
        from interaction_modules import recost
        number(polarity,'极性',1,6);o=self._owner(tx,owner_type,tid)
        socket=next((s for s in o['RuneSockets'] if (s['SubClassType'],s['SocketIndex'])==(subclass,index)),None)
        if socket is None:raise ValueError('无效模块插槽')
        if subclass==3:raise ValueError('触发模块槽不能赋予极性')
        from initial_profile import socket_types
        before=sorted(socket_types(o)[(subclass,index)])
        if polarity not in before:o['RuneSockets'].append(dict(socket,RuneSocketType=polarity));recost(tx,o)
        return {'对象':tid,'槽':[subclass,index],'原极性':before,'极性':polarity,'说明':'追加所选极性，保留默认类型、已有类型、等级和材料。'}

    def _modules_max(self,tx):
        from support_items import catalog as support_catalog
        from interaction_modules import recost
        spec=support_catalog()[0]['runes'];changed=0
        for group in tx.read('support_inventory')['Runes']:
            definition=spec.get(str(group['Tid']))
            if not definition:continue
            maximum=max(r['Level'] for r in definition['Levels'])
            for item in group['Items']:
                if item['Enchant']!=maximum:item['Enchant']=maximum;changed+=1
        if changed:
            for o in tx.read('rune_loadouts')['Values']:recost(tx,o)
        return {'升满模块堆叠数':changed,'说明':'保留随机词条，并重算所有已保存配装的容量。'}

    def _presets(self,tx):
        from gm_customization import inventory_limits,inventory_slots
        maximum=inventory_limits(tx)[6]
        slots=tx.read('inventory_slots')['DataList'];row=next((r for r in slots if r['InventoryType']==6),None)
        if row is None or row['MaxCount']<maximum:inventory_slots(self,tx,6,maximum)
        row=next(r for r in slots if r['InventoryType']==6);row['ExpandSlotItem']=True
        return {'装备预设槽':row['MaxCount'],'说明':'按当前客户端容量配置扩展，保留已有预设内容。'}

    def _unlock_map(self,tx,tid):
        from world_progress import save
        selected=[r for r in by_id('M1MapData').values() if r['Type']==1 and not r['bForTest']]
        if tid!=0:selected=[r for r in selected if r['TemplateId']==tid]
        if not selected:raise ValueError('请选择有效的大地图')
        row=tx.db.execute('SELECT value_json,revision FROM account_world_state WHERE account_uid=?',(self.uid,)).fetchone()
        value,revision=(json.loads(row[0]),row[1]) if row else ({'UnlockedFields':[]},0)
        for m in selected:
            entry=next((f for f in value['UnlockedFields'] if f['MapTemplateId']==m['TemplateId']),None)
            if entry is None:
                entry=dict(MapTemplateId=m['TemplateId'],HasEntered=False,MapSubData=[],BattleZoneId=[],CampEntryPointId=[])
                value['UnlockedFields'].append(entry)
            for key,ids in (('BattleZoneId',[z['TemplateId'] for z in m['BattleZones'] if z]),
                            ('CampEntryPointId',[p['PointId'] for p in m['EntryPointInfos'] if p['PointId']])):
                existing={r['Id'] for r in entry[key]}
                entry[key].extend({'Id':item} for item in dict.fromkeys(ids) if item not in existing)
        save(tx.db,self.uid,value,revision+1)
        return {'解锁地图数':len(selected),'说明':'已开放地图、战区和营地；任务及通关奖励保持原进度。'}

    def _quests_complete_all(self,tx):
        from gameplay_catalog import quests
        from quest_catalog import initial_quest
        definitions=quests();value=tx.read('quest_info')
        saved=quest_info_by_id(value)
        groups={g['QuestType']:g for g in value['QuestGroups']}
        changed=0;types={}
        for tid,definition in sorted(definitions.items()):
            kind,row=initial_quest(tid);old=saved.get(tid)
            row.update(CompleteState=2,PlayCount=max(1,old['PlayCount'] if old else 0))
            row['QuestParams']=[dict(Count=max(0,c['Count']),Complete=True) for c in definition['CompleteConditions']]
            if old is None:
                if kind not in groups:
                    groups[kind]=dict(QuestType=kind,QuestInfos=[]);value['QuestGroups'].append(groups[kind])
                groups[kind]['QuestInfos'].append(row);changed+=1
            elif old!=row:
                old.update(row);changed+=1
            types[str(kind)]=types.get(str(kind),0)+1
        value['TracingQuestInfos']=[r for r in value['TracingQuestInfos'] if r['QuestTId'] not in definitions]
        unlocked=self._unlock_map(tx,0)
        return {'已完成任务总数':len(definitions),'本次更新任务数':changed,
                '任务分类数量':types,'解锁地图数':unlocked['解锁地图数'],
                '奖励':'不发放任务奖励','说明':'覆盖当前版本全部任务（含战令、成就、活动）；重新进入游戏加载。'}

    def _quest(self,action,tid,*,before_commit=None):
        from gameplay_catalog import quests
        from experience_rewards import supported
        if tid not in quests():raise ValueError('未知任务')
        if action=='quest_start':
            result=self.store.start_quests(self.uid,[tid],before_commit=before_commit)
            if not result['Accepted']:raise ValueError('前置条件未满足，或任务已接取/已完成。')
            return {'接取任务':tid,'新增':bool(result['Created'])}
        existing=quest_info_by_id(self.store.load_collection(self.uid,'quest_info')['Value'])
        q=existing.get(tid)
        if not q or q['CompleteState']!=0:raise ValueError('请选择已接取且未完成的任务')
        if action=='quest_cancel':
            result=self.store.cancel_quest(self.uid,tid,before_commit=before_commit)
            if not result['Changed']:raise ValueError('任务未能取消')
            return {'取消任务':tid}
        definition=quests()[tid]
        if definition['QuestType'] not in (0,3) or not supported(tid):raise ValueError('目前仅支持奖励已实现的主线/支线任务')
        conditions=definition['CompleteConditions']
        if not conditions:raise ValueError('该任务没有可提交的目标')
        result=self.store.advance_quests(self.uid,[dict(questTid=tid,paramIndex=i,incCount=max(0,c['Count']-q['QuestParams'][i]['Count'])) for i,c in enumerate(conditions)],rewards_enabled=True,before_commit=before_commit)
        if tid not in result['Completed']:raise ValueError('任务未完成，返回码：'+str([r['reason'] for r in result['Responses']]))
        return {'GM完成任务':tid,'奖励':'已结算一次','说明':'仅提交所选任务，不自动完成后续剧情。'}
