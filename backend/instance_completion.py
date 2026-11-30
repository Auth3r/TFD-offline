"""Mode rewards committed once after the mission's ordinary rewards."""
from collections import Counter
from datetime import date,datetime,timedelta
import hashlib,random
from runtime_content import by_id,rows
from interaction_inventory import singleton
from observed_rpc_schemas import schema,response_schema
from wire_schemas import defaults,encode
from network_expansion import ticks
from quest_catalog import completed_quest
from period_rewards import effective_pools


def grant_stage_loot(tx, coin, drops, rng, *, invalid_ratio, equipment_levels=None, rates=None):
    from boost_effects import currency_amount, roll_drop, spend_weapon_box_boosts
    from interaction_inventory import Reject
    granted = []
    if coin['Amount']:
        tx.currency(coin['Type'], coin['Amount'])
        granted.append(dict(Type=1, Tid=coin['Type'], Count=coin['Amount']))
    for drop in drops:
        ratio = drop['Ratio']
        if not 0 <= ratio <= 10000:
            raise Reject(*invalid_ratio)
        if not roll_drop(rng, ratio):
            continue
        item = drop['Item']
        kind, tid = item['Type'], item['Reference']['TemplateId']
        level = rng.randint(*equipment_levels) if kind == 2 and equipment_levels is not None else 0
        count = currency_amount(tx, kind, tid, int(drop['Amount']), rates=rates)
        tx.grant(kind, tid, count, level)
        granted.append(dict(Type=kind, Tid=tid, Count=count))
    spend_weapon_box_boosts(tx, granted)
    return granted


def acquired_items(grants):
    return [dict(ItemInfo=dict(Type=kind, TemplateId=tid), Count=count)
            for (kind, tid), count in sorted(grants.items())]


def account_reward_notice(uid, grants):
    return dict(AccountList=[dict(AccountUid=uid, ExpBoost=0, Acquires=acquired_items(grants))])


def period_key(pool,now=None):
    from offline_calendar import reset_day
    from protocol import saved_utc_ticks
    if isinstance(now, datetime):
        now = saved_utc_ticks(now.isoformat())
    now = ticks() if now is None else now
    misc=singleton('M1PeriodRewardPoolMiscData')
    day=date.fromordinal(1 + reset_day(now, misc['ResetTime']))
    if pool['ResetType']==1:return day.isoformat()
    if pool['ResetType']==2:
        day-=timedelta(days=(day.weekday()-(misc['WeeklyResetDate']+6)%7)%7)
        return day.isoformat()
    raise ValueError('Unknown periodic reward reset type')


def period_snapshot(tx):
    now = ticks()
    pools={pool['TemplateId']: pool for pool in effective_pools()}
    return [dict(PoolDataTid=dict(Id=r['Tid']),RewardCount=r['Count'])
        for r in tx.read('instance_period_rewards')['Pools']
        if r['Tid'] in pools and r['Period']==period_key(pools[r['Tid']], now)]


def season_at(now):
    active = [row for row in rows('M1SeasonData') if int(row['StartTime']) <= now < int(row['EndTime'])]
    if len(active) > 1:
        raise ValueError('Overlapping season definitions')
    return active[0] if active else None


def season_unlocked(tx, season, *, quest_snapshot=None):
    return completed_quest(tx, season['SeasonUnlockQuestId']['TemplateId'], snapshot=quest_snapshot)


def season_state(tx, season, *, check_consumables=False):
    info = tx.read('season_info')
    changed = info['SeasonId'] != season['TemplateId']
    if changed or check_consumables:
        from season_actions import reset_consumables
        reset_consumables(tx, season['TemplateId'])
    if changed:
        info.update(SeasonId=season['TemplateId'], Level=1, Exp=0, SeasonReinforceLoadoutBaseInfos=[])
    return info


def grant_season_exp(tx, season, season_exp):
    info = season_state(tx, season)
    levels={r['Level']:r for r in season['SeasonLevelList']};maximum=max(levels)
    if info['Level']<maximum:
        info['Exp']+=season_exp
        while info['Level']<maximum:
            need=int(levels[info['Level']]['RequiredSeasonExpToNextLv'])
            if need<=0:raise ValueError('Invalid season experience threshold')
            if info['Exp']<need:break
            info['Exp']-=need;info['Level']+=1
    if info['Level']==maximum:info['Exp']=0
    value=dict(AccountUid=tx.uid,SeasonId=info['SeasonId'],Level=info['Level'],Exp=info['Exp'])
    return (2904, encode(schema('M1SeasonExpNoti'), value))


def arche_exp_unlocked(tx):
    return completed_quest(tx, singleton('M1EigenfactorLevelMiscData')['ExpUnlockQuestTemplateId'])


def grant_arche_exp(tx, group, amount, *, reject_at_cap=False):
    from arche_progress import level_exp, normalize
    from arche_tuning import sync_points
    from interaction_inventory import Reject
    info = tx.read('eigenfactor_progress')['Infos']
    saved = next((row for row in info if row['PlayerGroupId'] == group), None)
    levels = by_id('M1EigenfactorLevelData')
    maximum = max(levels)
    if saved is not None:
        normalize(saved)
        if reject_at_cap and saved['Level'] >= maximum:
            raise Reject(17, 'Adaptation already at maximum level')
    if not amount:
        return []
    if saved is None:
        saved = dict(PlayerGroupId=group, Exp=0, Level=1)
        info.append(saved)
    before = saved['Exp']
    saved['Exp'] = min(int(levels[maximum]['TotalRequiredExpToNextLv']), before + amount)
    normalize(saved)
    value = defaults(schema('M1EigenfactorExpNoti'))
    value.update(AccountUid=tx.uid, CharacterGroupId=dict(Id=group), Level=saved['Level'],
                 CalculatedLevel=saved['Level'], OwnExp=level_exp(saved), AcquireExp=saved['Exp'] - before)
    notices = [(3302, encode(schema('M1EigenfactorExpNoti'), value))]
    notices.extend(sync_points(tx, group))
    return notices


def add_progress(tx,eigen_exp,season_exp,now=None,*,character_tid=None):
    now=ticks() if now is None else now;notices=[]
    from storage import selected_player
    if eigen_exp and arche_exp_unlocked(tx):
        selected=(tx.db.execute('SELECT template_id FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,character_tid)).fetchone()
            if character_tid is not None else selected_player(tx.db, tx.uid))
        if not selected:raise ValueError('No selected character for adaptation experience')
        group=by_id('M1PlayerData')[selected['template_id']]['Group']['TemplateId']
        notices.extend(grant_arche_exp(tx, group, eigen_exp))
    if season_exp:
        season = season_at(now)
        if season and season_unlocked(tx, season):
            notices.append(grant_season_exp(tx, season, season_exp))
    tx.progress_notices=getattr(tx,'progress_notices',[])+notices


def settle(tx,definition,request,context):
    answer=defaults(response_schema(11322))['Notification'];answer['Reason']=2
    rng=random.Random(int.from_bytes(hashlib.sha256((str(tx.uid)+':'+context['run_id']).encode()).digest(),'big'))
    groups={r['TemplateId'] for r in definition.get('RewardGroups',[])}
    attrs=context.get('instance_attributes',{})
    group=attrs.get('InstanceDungeonRewardTid',{}).get('Id',0)
    personal=next((r for r in attrs.get('InstanceDungeonAttributes',[]) if r['AccountUid']==tx.uid),None)
    if personal and personal['InstanceDungeonRewardTid']['Id']:group=personal['InstanceDungeonRewardTid']['Id']
    if not group and len(groups)==1:group=next(iter(groups))
    if group and group not in groups:raise ValueError('Invalid saved dungeon reward selection')
    if groups and not group:raise ValueError('Ambiguous dungeon reward selection')
    chances={};acquired=set()
    from focus_rewards import add_chance,settle as focus_settle
    if group:
        for reward in by_id('M1InstanceDungeonRewardData')[group]['Rewards']:
            eligible=[r for r in reward['ScoreSection'] if r['Score']<=request['Score']]
            ratio=max(eligible,key=lambda r:r['Score'])['Ratio'] if eligible else 0
            if not 0<=ratio<=10000:raise ValueError('Invalid dungeon reward probability')
            candidate=reward['Item']['RewardItem']
            if candidate['Type']==3:add_chance(chances,candidate['Reference']['TemplateId'],ratio/10000)
            if rng.randrange(10000)<ratio:
                item=reward['Item'];ref=item['RewardItem']
                tx.grant(ref['Type'],ref['Reference']['TemplateId'],item['Count'],item['Level'])
                if ref['Type']==3:acquired.add(ref['Reference']['TemplateId'])
    focus_settle(tx,chances,acquired)
    answer['PeriodReward']=apply_period(tx,definition,run_id=context['run_id'])
    return answer


def apply_period(tx,definition,*,run_id=None):
    # A derived mode can emit both its own completion and the base callback.
    # Both must see the same period result without granting that reward twice.
    if run_id:
        from session_state import read,write
        feature='instance-period:'+run_id
        saved=read(tx.db,tx.uid,feature,definition['TemplateId'],None)
        if saved is not None:return saved
    result=_apply_period(tx,definition)
    if run_id:write(tx.db,tx.uid,feature,definition['TemplateId'],result)
    return result


def _apply_period(tx,definition):
    reward_result=defaults(schema('M1PeriodRewardResult'))
    pools=[r for r in effective_pools() if any(c['Reference']['TemplateId']==definition['TemplateId'] for c in r['ContentList'])]
    if len(pools)>1:raise ValueError('Ambiguous periodic dungeon reward')
    if not pools:return reward_result
    now = ticks()
    pool=pools[0];period=period_key(pool, now);state=tx.read('instance_period_rewards')['Pools']
    saved=next((r for r in state if r['Tid']==pool['TemplateId']),None)
    if saved is None:saved=dict(Tid=pool['TemplateId'],Period=period,Count=0);state.append(saved)
    if saved['Period']!=period:saved.update(Period=period,Count=0)
    extra=next((r['RewardCountMagnification'] for r in pool['RewardCountMagnificationList'] if r['PeriodContentName']==definition['RowName']),1)
    count=min(extra,max(0,pool['MaxRewardCount']-saved['Count']))
    reward_result.update(PoolDataTid=dict(Id=pool['TemplateId']),RewardedCount=saved['Count'])
    if count==0:return reward_result
    from ancestor_reroll import reward_sections
    from boost_effects import currency_amount
    ancestor_sections = reward_sections(definition)
    grants=Counter()
    for item in pool['Reward']['Items']:
        ref=item['RewardItem'];kind,tid=ref['Type'],ref['Reference']['TemplateId'];amount=item['Count']*count
        amount = currency_amount(tx, kind, tid, amount, now)
        tx.grant(kind,tid,amount,item['Level'],ancestor_sections=ancestor_sections);grants[kind,tid]+=amount
    add_progress(tx,int(pool['Reward']['EigenfactorExp'])*count,int(pool['Reward']['SeasonExp'])*count, now)
    saved['Count']+=count;reward_result['RewardedCount']=saved['Count']
    reward_result['Acquires']=acquired_items(grants)
    return reward_result
