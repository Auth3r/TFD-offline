"""Commit a selected command reward exactly once, alongside quest claim state."""
from inventory_transactions import InventoryTransaction
from runtime_content import by_id


def claim(store,uid,tid,reward_id):
    definition=by_id('M1CommandQuestData').get(tid)
    if not definition:return {'Notification':False,'Notices':[]}
    def change(value,db):
        q=next((q for g in value['QuestGroups'] if g['QuestType'] in (17,18) for q in g['QuestInfos'] if q['QuestId']==tid),None)
        if not q or q['CompleteState']!=1 or not all(p['Complete'] for p in q['QuestParams']):return {'Notification':False,'Notices':[]}
        rewards=definition['RewardItems']
        if definition['IsRewardSelectable']:
            # Native 0x455f7e5 compares the chosen reward's template ID.
            selected=next((r for r in rewards if r['Item']['Reference']['TemplateId']==reward_id),None)
            if selected is None:return {'Notification':False,'Notices':[]}
            rewards=[selected]
        if any(int(definition[k]) for k in ('RewardCharacterExp','RewardMasteryExp','RewardSeasonExp','RewardEigenfactorExp')) or definition['RewardAdvanced'] or definition['OutgoingMailId']:
            raise ValueError('Unsupported future command reward schema')
        tx=InventoryTransaction(db,uid,2)
        for r in rewards:tx.grant(r['Item']['Type'],r['Item']['Reference']['TemplateId'],r['Amount'],r['Level'])
        for r in definition['RewardCurrencies']:
            if r['Amount']:tx.currency(r['Type'],r['Amount'])
        notices=tx.flush();q['CompleteState']=2
        q['Restartable']=q['PlayCount']<definition['PlayableMaxCount']
        if definition['Type'] == 18:
            from command_orders import sync
            sync(db, uid, value)
        return {'Notification':True,'Notices':notices}
    return store._change_quests(uid,change)
