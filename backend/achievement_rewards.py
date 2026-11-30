"""Claim completed achievements without re-awarding a repeated request."""
from runtime_content import by_id
from interaction_inventory import Reject


def claim(tx,tid):
    definition=by_id('M1AchievementData').get(tid)
    quest=next((q for g in tx.read('quest_info')['QuestGroups'] if g['QuestType']==8 for q in g['QuestInfos'] if q['QuestId']==tid),None)
    if not definition or not quest or quest['CompleteState']==0:raise Reject(17,'Achievement is not complete')
    if quest['CompleteState']==2:return True
    if (len(quest['QuestParams'])!=len(definition['CompleteConditions']) or
        any(not p['Complete'] or p['Count']<c['Count'] for p,c in zip(quest['QuestParams'],definition['CompleteConditions']))):
        raise Reject(17,'Achievement objectives are incomplete')
    for k in ('RewardCharacterExp','RewardMasteryExp','RewardSeasonExp','RewardEigenfactorExp'):
        if int(definition[k]):raise Reject(3,'Unknown achievement experience reward')
    if definition['OutgoingMailId'] or definition['RewardAdvanced']:raise Reject(3,'Unknown achievement reward operation')
    for r in definition['RewardCurrencies']:
        if r['Amount']:tx.currency(r['Type'],r['Amount'])
    for r in definition['RewardItems']:
        tx.grant(r['Item']['Type'],r['Item']['Reference']['TemplateId'],r['Amount'],r['Level'])
    quest['CompleteState']=2
    return True
