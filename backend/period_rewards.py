"""Effective dashboard bindings shared by settlement and the native display.

The captured pool still names Lava Citadel. The offline weekly critical-point
activity uses Ice Maiden; its reward, reset and saved pool ID remain unchanged.
"""
from copy import deepcopy

from runtime_content import by_id, rows


POOL_ID = 104009999
OLD_CONTENT = 'VoidBattle_LavaCitadel_VeryHard'
NEW_CONTENT = 'VoidBattle_IceMaiden_VeryHard'
OLD_TID = 653000008
NEW_TID = 653000004


def binding():
    pool = by_id('M1PeriodRewardPoolData')[POOL_ID]
    content = pool['ContentList']
    multipliers = pool['RewardCountMagnificationList']
    target = by_id('M1VoidBattleDataBase')[NEW_TID]
    if (target['RowName'] != NEW_CONTENT or len(content) != 1 or
            content[0]['Type'] != 5 or
            (content[0]['Id'], content[0]['Reference']['TemplateId']) not in
            ((OLD_CONTENT, OLD_TID), (NEW_CONTENT, NEW_TID)) or
            len(multipliers) != 1 or
            multipliers[0]['PeriodContentName'] != content[0]['Id']):
        raise ValueError('Weekly critical-point pool differs from the verified content binding')
    return dict(pool_id=POOL_ID, old_name=OLD_CONTENT, old_tid=OLD_TID,
                name=NEW_CONTENT, tid=NEW_TID,
                multiplier=multipliers[0]['RewardCountMagnification'])


def effective_pools():
    correction = binding()
    result = []
    for original in rows('M1PeriodRewardPoolData'):
        if original['TemplateId'] != correction['pool_id']:
            result.append(original)
            continue
        pool = deepcopy(original)
        content = pool['ContentList'][0]
        content['Id'] = correction['name']
        content['Reference'].update(RowName=correction['name'], TemplateId=correction['tid'])
        pool['RewardCountMagnificationList'][0]['PeriodContentName'] = correction['name']
        result.append(pool)
    return result
