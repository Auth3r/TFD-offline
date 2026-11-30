"""Offline GM reinforcement level editing, sharing the season state and board rules."""
from copy import deepcopy
from runtime_content import by_id
from interaction_inventory import Reject
from season_actions import current_season, validate_nodes
from instance_completion import season_state


def season_snapshot(tx):
    from custom_affixes import names
    definition=current_season()
    return dict(SeasonId=definition['TemplateId'],Name=names(definition),
                Levels=deepcopy(definition['SeasonLevelList']),Saved=deepcopy(tx.read('season_info')))


def set_season_level(tx,level,exp=0,expected=None,*,replace_season=False,clear_invalid_loadouts=False):
    if type(replace_season) is not bool or type(clear_invalid_loadouts) is not bool:raise Reject(3,'赛季编辑开关无效')
    current=season_snapshot(tx)
    if expected is not None and current!=expected:raise Reject(3,'赛季或配装已改变，请重新读取')
    definition=by_id('M1SeasonData')[current['SeasonId']];levels={r['Level']:r for r in definition['SeasonLevelList']}
    if type(level) is not int or level not in levels:raise Reject(3,'等级不在当前赛季配置内')
    limit=0 if level==max(levels) else int(levels[level]['RequiredSeasonExpToNextLv'])-1
    if type(exp) is not int or not 0<=exp<=limit:raise Reject(3,f'此等级经验须为 0～{limit} 的整数')
    old=current['Saved'];changed=old['SeasonId'] not in (0,definition['TemplateId'])
    if changed and not replace_season:raise Reject(3,'存档属于旧赛季；切换会按原规则重置旧赛季配装及赛季材料，请显式选择切换')
    candidate=deepcopy(old);candidate.update(Level=level,Exp=exp)
    cleared=[]
    if not changed:
        for base in candidate['SeasonReinforceLoadoutBaseInfos']:
            for loadout in base['SeasonReinforceLoadoutInfos']:
                try:validate_nodes(definition,candidate,loadout['EquippedNodeList'])
                except Reject:
                    if not clear_invalid_loadouts:raise Reject(3,'目标等级不能维持已有赛季配装；请先卸下节点，或显式选择清空不兼容配装')
                    loadout['EquippedNodeList']=[]
                    cleared.append(dict(PlayerTid=base['PlayerTid'],LoadoutIndex=loadout['LoadoutIndex']))
    info=season_state(tx,definition)
    if not changed and old['SeasonId']==definition['TemplateId']:
        info['SeasonReinforceLoadoutBaseInfos']=candidate['SeasonReinforceLoadoutBaseInfos']
    info.update(Level=level,Exp=exp)
    return {'赛季':definition['TemplateId'],'原等级':old['Level'],'等级':level,'经验':exp,
            '强化点数':levels[level]['SeasonReinforcePoint'],'清空的不兼容配装':cleared,
            '说明':'解锁任务状态保留；等级与经验使用当前客户端赛季配置。'}
