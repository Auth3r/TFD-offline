"""Persist inversion reinforcement, including prerequisite and equip limits."""
from copy import deepcopy
from runtime_content import by_id
from interaction_inventory import Reject,singleton,tid
from instance_completion import season_at, season_state, season_unlocked
from network_expansion import ticks

EQUIPPED='EquippedNodeList'

def current_season():
    season = season_at(ticks())
    if season is None:
        raise Reject(3, 'No active reinforcement season')
    return season


def active(tx):
    definition=current_season()
    if not season_unlocked(tx, definition):raise Reject(17,'Reinforcement quest is not complete')
    return definition, season_state(tx, definition, check_consumables=True)


def reset_consumables(tx,season_id):
    from session_state import read,write
    from interaction_inventory import consume
    recorded=read(tx.db,tx.uid,'consumable-season',0,None)
    if recorded == season_id:
        return
    previous=recorded
    if previous is None:
        # Older saves have no cleanup marker. Only a known old SeasonId proves
        # these balances predate the current season; absence is not evidence.
        previous=tx.read('season_info')['SeasonId']
    if previous and previous!=season_id:
        definitions=by_id('M1ConsumableItemData')
        for item in list(tx.read('material_inventory')['Consumables']):
            if definitions[item['Tid']]['SeasonReset']:consume(tx,item['Tid'],item['Count'])
    write(tx.db,tx.uid,'consumable-season',0,season_id)


def base(tx,info,player):
    if not tx.db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,player)).fetchone():
        raise Reject(5,'Reinforcement descendant not owned')
    saved=next((b for b in info['SeasonReinforceLoadoutBaseInfos'] if tid(b['PlayerTid'])==player),None)
    if saved is None:
        saved=dict(PlayerTid=dict(Id=player),SelectedLoadoutIndex=0,BuyLoadoutSlotCount=0,SeasonReinforceLoadoutInfos=[])
        info['SeasonReinforceLoadoutBaseInfos'].append(saved)
    return saved

def loadout(b,index):
    balance=singleton('M1BalanceData')
    if not 0<=index<balance['BaseLoadOutSlot']+b['BuyLoadoutSlotCount']:raise Reject(3,'Reinforcement preset not unlocked')
    saved=next((s for s in b['SeasonReinforceLoadoutInfos'] if s['LoadoutIndex']==index),None)
    if saved is None:
        saved=dict(LoadoutIndex=index,LoadoutName='',EquippedNodeList=[])
        b['SeasonReinforceLoadoutInfos'].append(saved)
    return saved

def board_nodes(definition):
    board=by_id('M1SeasonReinforceBoardData')[definition['SeasonReinforceBoardId']['TemplateId']]
    definitions=by_id('M1SeasonReinforceData')
    return {(g,n):definitions[ref['TemplateId']]
        for g,group in enumerate(board['Board']['NodeGroupList']) for n,ref in enumerate(group['NodeList'])}

def validate_nodes(definition,info,values,*,requested=None):
    nodes = board_nodes(definition)
    if requested is not None and requested not in nodes:
        raise Reject(3, 'Unknown reinforcement node')
    selected={(v['GroupIndex'],v['NodeIndex']) for v in values}
    if len(selected)!=len(values) or not selected<=nodes.keys():raise Reject(3,'Unknown or duplicated reinforcement node')
    if len({g for g,n in selected})!=len(selected):raise Reject(3,'Only one reinforcement node per column')
    level=next((v for v in definition['SeasonLevelList'] if v['Level']==info['Level']),None)
    if not level or sum(nodes[p]['Point'] for p in selected)>level['SeasonReinforcePoint']:
        raise Reject(17,'Not enough reinforcement points')
    available={nodes[p]['TemplateId'] for p in selected}
    available.update(v['TemplateId'] for v in nodes.values() if v['Point']==0 and not v['RequireNodes'])
    for p in selected:
        required={ref['TemplateId'] for ref in nodes[p]['RequireNodes']}
        if required and not required.intersection(available):raise Reject(17,'Reinforcement prerequisite node missing')

def apply(tx,proc,req):
    if proc==2993:
        reset_consumables(tx,current_season()['TemplateId']);return True,[]
    definition,info=active(tx)
    if proc==2996:
        src=base(tx,info,tid(req['SrcPlayerTid']));dst=base(tx,info,tid(req['DstPlayerTid']))
        source=loadout(src,req['SrcLoadoutIndex']);target=loadout(dst,req['DstLoadoutIndex'])
        validate_nodes(definition,info,source[EQUIPPED])
        target[EQUIPPED]=deepcopy(source[EQUIPPED]);return True,[]
    b=base(tx,info,tid(req['PlayerTid']))
    if proc==2997:
        balance=singleton('M1BalanceData')
        if b['BuyLoadoutSlotCount']>=balance['LoadoutIncrementSlotByCash']:raise Reject(3,'All reinforcement presets purchased')
        from interaction_modules import charge
        charge(tx,singleton('M1SeasonMiscData')['LoadoutSlotExpandRequiredItem'])
        b['BuyLoadoutSlotCount']+=1
        loadout(b,balance['BaseLoadOutSlot']+b['BuyLoadoutSlotCount']-1);return True,[]
    out=loadout(b,req['LoadoutIndex'])
    if proc==2994:b['SelectedLoadoutIndex']=req['LoadoutIndex'];return True,[]
    if proc==2995:
        name=req['Name']
        if len(name.encode('utf-16le'))//2>singleton('M1SeasonMiscData')['LoadoutNameLimitLength'] or any(ord(c)<32 for c in name):raise Reject(3,'Invalid reinforcement preset name')
        out['LoadoutName']=name;return 1,[]
    if proc==2903:out[EQUIPPED]=[];return True,[]
    if proc!=2902:raise ValueError('Unhandled season action')
    slot=dict(GroupIndex=req['GroupIndex'],NodeIndex=req['NodeIndex'])
    values=deepcopy(out[EQUIPPED])
    if req['BEquip'] and slot not in values:values.append(slot)
    if not req['BEquip'] and slot in values:values.remove(slot)
    validate_nodes(definition, info, values, requested=(req['GroupIndex'], req['NodeIndex']))
    out[EQUIPPED]=values
    return True,[]
