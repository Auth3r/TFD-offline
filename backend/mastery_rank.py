"""One explicit mastery promotion, committed with its dependent capacities."""
from runtime_content import by_id,rows
from gameplay_catalog import quest_names
from quest_catalog import quest_info_by_id
from interaction_inventory import Reject
from session_rpc_schemas import schema
from wire_schemas import encode

SLOT_FIELDS={1:'EquipInventorySlot',2:'WareHouseSlot',6:'PresetSlot',
             8:'AncestorRuneInventorySlot',9:'TradeNFTFStorageSlot'}


def snapshot(db,uid):
    saved=db.execute('SELECT level,exp FROM account_mastery WHERE account_uid=?',(uid,)).fetchone()
    if saved is None:raise ValueError('Missing account mastery')
    return dict(Level=dict(Id=saved['level']),Exp=saved['exp'])


def unlocked(tx):
    quests=by_id('M1QuestData');names=quest_names()
    saved=quest_info_by_id(tx.read('quest_info'))
    def completed(tid,count=1):
        q=saved.get(tid,{})
        return q.get('CompleteState')==2 and q.get('PlayCount',0)>=count
    gates=[g for g in rows('M1NpcServiceUnlockData',False) if g['ServiceType']==15]
    if len(gates)!=1:return False
    for condition in gates[0]['UnlockConditions']:
        if condition['Type']!=1:return False
        for name in condition['Values']:
            tid=names.get(name)
            if completed(tid):continue
            # Unlock-marker quests can be reported after their prerequisite.
            # Accept its exact recorded completion, without changing quests.
            q=quests.get(tid,{})
            conditions=q.get('CompleteConditions',[])
            if not conditions:return False
            for c in conditions:
                p=c['Params']
                if c['Type']!=1 or len(p)!=2 or p[0]!='Id' or c['SubConditions'] or not completed(names.get(p[1]),c['Count']):return False
    return True


def apply(tx):
    current=snapshot(tx.db,tx.uid);level=current['Level']['Id'];exp=current['Exp']
    levels=by_id('M1MasteryLevelData');old=levels.get(level)
    if old is None or exp<0:raise Reject(3,'Invalid saved mastery state')
    if level==max(levels):return current,[]
    if not unlocked(tx):raise Reject(3,'Mastery promotion service is not unlocked')
    cost=int(old['RequiredExpToNextLv']);new=levels.get(level+1)
    if cost<=0 or new is None:raise Reject(3,'Mastery promotion threshold is unavailable')
    if exp<cost:raise Reject(3,'Insufficient mastery experience')
    tx.db.execute('UPDATE account_mastery SET level=?,exp=?,revision=revision+1 WHERE account_uid=?',
                  (level+1,exp-cost,tx.uid))
    notices=[];slots=tx.read('inventory_slots')['DataList']
    for kind,field in SLOT_FIELDS.items():
        delta=new[field]-old[field]
        if delta<0:raise ValueError('Mastery capacity must not shrink')
        row=next((s for s in slots if s['InventoryType']==kind),None)
        if row is None:
            row=dict(AccountUid=tx.uid,InventoryType=kind,MaxCount=new[field],ExpandCountByBattlePass=0,ExpandSlotItem=False)
            slots.append(row)
        elif delta:
            # Stored capacity includes purchased slots. Preserve that excess.
            row['MaxCount']=max(old[field],row['MaxCount'])+delta
        else:continue
        notices.append((155,encode(schema('M1InventorySlotCount'),row)))
    tx.progress_capacity_dirty=True
    return dict(Level=dict(Id=level+1),Exp=exp-cost),notices
