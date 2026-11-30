"""Account-owned descendant dismissal within the inventory SQL transaction."""
from collections import Counter
from runtime_content import by_id
from item_box_schemas import box
from support_items import equipped_rune_ids, rune_items
from session_state import read,write


class DismissRejected(ValueError):
    def __init__(self,reason,detail):
        super().__init__(detail);self.reason=reason


def recorded_level(db,uid,tid):
    value=read(db,uid,'dismissed-descendant',tid,{})
    return max(1,min(40,int(value.get('MaxLevel',1))))


def dismiss(tx,item_uid,count,*,refund=True):
    if count!=1:raise DismissRejected(14,'Dismissal requires one descendant')
    char=tx.db.execute('SELECT * FROM characters WHERE account_uid=? AND uid=?',(tx.uid,item_uid)).fetchone()
    if char is None:raise DismissRejected(3,'Descendant is not owned')
    tid=char['template_id']
    selected=tx.db.execute('SELECT character_uid FROM account_character_selection WHERE account_uid=?',(tx.uid,)).fetchone()
    total=tx.db.execute('SELECT count(*) FROM characters WHERE account_uid=?',(tx.uid,)).fetchone()[0]
    if total<=1 or selected is None or selected[0]==item_uid:
        raise DismissRejected(7,'Cannot dismiss the active or last descendant')
    data=by_id('M1PlayerData').get(tid)
    if not data:raise DismissRejected(5,'Descendant definition is unavailable')
    rewards=Counter()
    for reward in (data.get('SellRewards',[]) if refund else []):
        item=reward['RewardItem'];ref=item.get('Reference')
        if item['Type']!=1 or not ref or ref['TemplateId'] not in by_id('M1CurrencyData') or reward['Count']<=0:
            raise DismissRejected(21,'Invalid descendant dismissal reward')
        rewards[ref['TemplateId']]+=reward['Count']
    if refund and not rewards:raise DismissRejected(7,'This descendant cannot be dismissed')

    # Preserve the achieved mastery record across reacquisition, but do not
    # retain the dismissed instance's level, catalysts, activator or loadouts.
    write(tx.db,tx.uid,'dismissed-descendant',tid,
          dict(MaxLevel=max(recorded_level(tx.db,tx.uid,tid),char['max_level'],char['level'])))
    owners=tx.read('rune_loadouts')['Values']
    removed=[o for o in owners if o['OwnerTid']==dict(Type=5,TemplateId=tid)]
    affected = set(equipped_rune_ids(removed))
    owners[:]=[o for o in owners if o not in removed]
    counts = Counter(equipped_rune_ids(owners))
    support=tx.read('support_inventory')
    for rune_tid, rune in rune_items(support):
        if rune['Uid'] in affected:
            rune['EquipCount'] = counts[rune['Uid']]
            tx.updated.append(box(4, dict(rune, Tid=rune_tid)))
    support['SelectedLoadoutInfo']=[r for r in support['SelectedLoadoutInfo']
        if r['Uid']!=dict(Type=5,Uid=item_uid)]
    cosmetics=tx.read('customize_inventory')
    cosmetics['CustomizeCharacters']=[r for r in cosmetics['CustomizeCharacters'] if r['PlayerTid']!=tid]
    # Keep preset names and equipment. Clearing only this descendant's entry
    # avoids leaving a dangling UID or deleting unrelated player equipment.
    for preset in tx.read('equipment_presets')['Presets']:
        preset['WearingList']=[r for r in preset['WearingList'] if not
            (r['ItemTid']==dict(Type=5,TemplateId=tid) or
             r['ItemTid']['Type']==5 and r['ItemUid']==item_uid)]
    init=tx.read('item_initialization')
    init['InitializationDataList']=[r for r in init['InitializationDataList']
        if not (r['ItemType']==5 and r['TemplateId']==tid)]
    # Discovery is historical ownership, and must survive removal.
    discovery=tx.read('codex_discoveries');discovery['AccountUid']=tx.uid
    if not any(r==dict(Type=5,TemplateId=tid) for r in discovery['ItemInfoList']):
        discovery['ItemInfoList'].append(dict(Type=5,TemplateId=tid))
    tx.db.execute('DELETE FROM characters WHERE account_uid=? AND uid=?',(tx.uid,item_uid))
    tx.deleted.append(dict(Type=5,Uid=item_uid))
    for currency,amount in rewards.items():tx.currency(currency,amount)
