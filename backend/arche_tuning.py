"""Build-pinned Arche boards, shared by normal/ultimate descendant groups."""
from copy import deepcopy
from functools import lru_cache
from runtime_content import by_id
from interaction_inventory import Reject,singleton
from interaction_schemas import schema
from wire_schemas import encode

@lru_cache(maxsize=1)
def groups():
    return {v['TargetPlayerGroupId']['TemplateId']:v for v in by_id('M1TuningBoardGroupData').values()}

def owned_groups(tx):
    players=by_id('M1PlayerData')
    return {players[r[0]]['Group']['TemplateId'] for r in tx.db.execute(
        'SELECT template_id FROM characters WHERE account_uid=?',(tx.uid,)) if r[0] in players}&groups().keys()

def earned_points(tx,group):
    from arche_progress import normalize
    level=next((normalize(v)['Level'] for v in tx.read('eigenfactor_progress')['Infos'] if v['PlayerGroupId']==group),1)
    return sum(v['RewardSkillPoint'] for n,v in by_id('M1EigenfactorLevelData').items() if n<=level)

@lru_cache(maxsize=64)
def nodes(board_id):
    # Native lookup 14415e4f0 indexes NodeGroupList[Col].NodeList[Row].
    board=by_id('M1TuningBoardData')[board_id]['Board']['NodeGroupList'];defs=by_id('M1TuningBoardNodeData')
    return {(x,y):defs[v['TemplateId']] for y,line in enumerate(board) for x,v in enumerate(line['NodeList'])
        if defs[v['TemplateId']]['Category']!=0}

def roots(board_id):return {p for p,d in nodes(board_id).items() if d['Category']==1}
def coordinates(values):return {(v['Row'],v['Col']) for v in values}
def packed(values):return [dict(Row=x,Col=y) for x,y in sorted(values)]

def initialize(tx):
    state=tx.read('tuning_info');owned=owned_groups(tx);limit=singleton('M1TuningBoardMiscData')['MaxLoadoutSize']
    for group in sorted(owned):
        definition=groups()[group];board_id=definition['BoardId']['TemplateId']
        info=next((v for v in state['Infos'] if v['PlayerGroupTid']['Id']==group),None)
        if info is None:
            info=dict(PlayerGroupTid=dict(Id=group),TotalPoint=0,SelectedLoadoutIndex=0,Infos=[]);state['Infos'].append(info)
        info['TotalPoint']=earned_points(tx,group)
        for index in range(limit):
            slot=next((v for v in info['Infos'] if v['LoadoutIndex']==index),None)
            if slot is None:
                slot=dict(TemplateId=dict(Id=definition['TemplateId']),LoadoutIndex=index,LoadoutName='',Boards=[]);info['Infos'].append(slot)
            if not slot['Boards']:
                slot['Boards'].append(dict(TemplateId=dict(Id=board_id),ActivatedNodes=packed(roots(board_id)),EquippedJewels=[]))
        names=next((v for v in state['LoadoutGroupInfos'] if v['PlayerGroupTid']['Id']==group),None)
        if names is None:
            names=dict(PlayerGroupTid=dict(Id=group),LoadoutInfos=[]);state['LoadoutGroupInfos'].append(names)
        names['LoadoutInfos']=[dict(LoadoutIndex=v['LoadoutIndex'],LoadoutName=v['LoadoutName']) for v in info['Infos']]
    return state

def notification(tx,info):
    return 3207,encode(schema('M1TuningInfoUpdateNoti'),dict(AccountUid=tx.uid,Info=info))

def sync_points(tx,group):
    info=next((v for v in initialize(tx)['Infos'] if v['PlayerGroupTid']['Id']==group),None)
    if info is None:return []
    return [(3206,encode(schema('M1TuningPointAddNoti'),dict(AccountUid=tx.uid,
        PlayerGroupTid=dict(Id=group),TotalPoint=info['TotalPoint']))),notification(tx,info)]

def connected(active,start):
    reached=set(start)&active;pending=list(reached)
    while pending:
        x,y=pending.pop()
        for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if p in active and p not in reached:reached.add(p);pending.append(p)
    return reached==active

def select(tx,group,index=None):
    if group not in owned_groups(tx):raise Reject(0,'Arche descendant group not owned')
    info=next(v for v in initialize(tx)['Infos'] if v['PlayerGroupTid']['Id']==group)
    if index is None:index=info['SelectedLoadoutIndex']
    slot=next((v for v in info['Infos'] if v['LoadoutIndex']==index),None)
    if slot is None:raise Reject(0,'Arche loadout index outside configured range')
    return info,slot

def apply(tx,proc,req):
    group=req['PlayerGroup']['Id'];info,slot=select(tx,group,req.get('LoadoutIndex',0))
    if proc==3200:return deepcopy(info),[]
    from instance_completion import arche_exp_unlocked
    if not arche_exp_unlocked(tx):
        raise Reject(0,'Arche progression has not been unlocked')
    if proc==3204:
        name=req['Name'];maximum=singleton('M1TuningBoardMiscData')['LoadoutNameLimitLength']
        if len(name.encode('utf-16le'))//2>maximum or any(ord(c)<32 for c in name):raise Reject(0,'Invalid Arche loadout name')
        slot['LoadoutName']=name
    elif proc==3205:info['SelectedLoadoutIndex']=req['LoadoutIndex']
    elif proc==3203:
        for board in slot['Boards']:
            board.update(ActivatedNodes=packed(roots(board['TemplateId']['Id'])),EquippedJewels=[])
    elif proc in (3202,3208):
        # The request names a coordinate on the group's configured starting board.
        board_id=groups()[group]['BoardId']['TemplateId'];board=next(v for v in slot['Boards'] if v['TemplateId']['Id']==board_id)
        grid=nodes(board_id)
        if proc==3208:
            p=req['Row'],req['Col'];node=grid.get(p)
            if node is None:raise Reject(0,'Empty or out-of-range Arche node')
        active=coordinates(board['ActivatedNodes']);start=roots(board_id)
        if proc==3202:
            requested=req['Nodes']['Nodes'];selected=coordinates(requested)
            if not selected or len(selected)!=len(requested):raise Reject(0,'Arche node batch is empty or duplicated')
            if any(p not in grid for p in selected):raise Reject(0,'Empty or out-of-range Arche node')
            if any(grid[p]['Category']==1 for p in selected):raise Reject(0,'Arche starting node cannot be toggled')
            changed=active|selected if req['BActivate'] else active-selected
            if not connected(changed,start):raise Reject(0,'Arche nodes must remain connected to the start')
            if sum(grid[q]['NeedPoint'] for q in changed)>info['TotalPoint']:raise Reject(0,'Insufficient Arche points')
            board['ActivatedNodes']=packed(changed)
            board['EquippedJewels']=[v for v in board['EquippedJewels'] if (v['Row'],v['Col']) in changed]
        else:
            if node['Category']!=4 or p not in active:raise Reject(0,'Arche jewel requires an active socket')
            jewel=req['JewelTid']['Id']
            if jewel:
                d=by_id('M1TuningBoardJewelData').get(jewel)
                if not d or jewel not in {v['TemplateId'] for v in groups()[group]['EffectiveJewelList']} or d['SocketType'] not in node['AvailabeJewelSocketType']:
                    raise Reject(0,'Arche jewel is incompatible with descendant or socket')
                if any(v['JewelTid']['Id']==jewel and (v['Row'],v['Col'])!=p for b in slot['Boards'] for v in b['EquippedJewels']):
                    raise Reject(0,'Arche jewel already equipped in this loadout')
            board['EquippedJewels']=[v for v in board['EquippedJewels'] if (v['Row'],v['Col'])!=p]
            if jewel:board['EquippedJewels'].append(dict(Row=p[0],Col=p[1],JewelTid=dict(Id=jewel)))
    else:raise ValueError('Unknown Arche operation')
    initialize(tx)
    return (1 if proc==3204 else True),[notification(tx,info)]
