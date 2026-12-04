"""Offline daily selection and pass challenges from the installed client's tables.

Daily selection is an explicit local policy: stable per account/UTC day, using
the catalog's difficulty and short/medium/long quotas. No live service schedule
or randomness is claimed. Inactive daily history is archived separately from the native active quest list.
"""
from copy import deepcopy
from functools import lru_cache
import hashlib,random
from runtime_content import rows,by_id,by_name
from network_expansion import ticks,period_active
from session_state import read as read_state,write as write_state
from inventory_transactions import InventoryTransaction
from quest_catalog import initial_quest, quest_info_by_id
from offline_calendar import day_key, reset_day
from protocol import TICKS_PER_DAY as DAY
from experience_rewards import UnsupportedReward

KINDS=frozenset((5,6,15,16))
FEATURE='pass-challenges-v1'


def available(c,now):
    return (not int(c['OpenTime']) or int(c['OpenTime'])<=now) and (not int(c['CloseTime']) or now<=int(c['CloseTime']))


def challenge_quest_ids(data):
    name = data['QuestTargetId']
    if data['IsGroup']:
        group = by_name('M1ChallengeQuestGroupData', require_lookup=False)[name]
        return tuple(ref['TemplateId'] for ref in group['QuestList'])
    return (by_name('M1QuestData')[name]['TemplateId'],)


def day_number(now):
    from local_settings import CHALLENGE_RESET_HOUR_UTC
    return reset_day(now, CHALLENGE_RESET_HOUR_UTC)


def choose_daily(tx,now,previous):
    rank=tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()[0]
    rules=rows('M1BattlePassChallengeMiscData',False)[0]
    difficulty=next((r['Difficulty'] for r in rules['DifficultyBoundary'] if r['MinValue']<=rank<=r['MaxValue']),1)
    pool=[c for c in by_id('M1BattlePassChallengeData').values() if c['Type']==5 and c['Difficulty']==difficulty and available(c,now)]
    if not pool:return None,[]
    c=max(pool,key=lambda c:(int(c['OpenTime']),c['TemplateId']))
    day=day_number(now)
    old_daily=by_id('M1BattlePassChallengeData').get(previous.get('daily_id'))
    if previous.get('day')==day and old_daily and available(old_daily,now):c=old_daily
    if previous.get('day')==day and previous.get('daily_id')==c['TemplateId']:
        selected=previous.get('daily_names',[])
        options={d['ChallengeData']['QuestTargetId']:d for d in c['DetailDataList']}
        chosen=[options[n] for n in selected if n in options]
        if len(chosen)==len(selected) and chosen:return c,chosen
    seed=hashlib.sha256(f'{tx.uid}:{day}:{c["TemplateId"]}'.encode()).digest()
    rng=random.Random(seed);chosen=[]
    for quota in rules['CountsPerPlayTime']:
        options=[d for d in c['DetailDataList'] if d['RequestPlayTime']==quota['Group']]
        chosen.extend(rng.sample(options,min(quota['Value'],len(options))))
    return c,chosen


def cumulative_tiers(definitions):
    """Only remove ordering for identical objectives with increasing targets."""
    if len(definitions)<2:return False
    objectives=[];targets=[]
    for definition in definitions:
        conditions=definition['CompleteConditions']
        if not conditions:return False
        # Keep nested subconditions and every other condition attribute intact.
        objectives.append([{k:v for k,v in c.items() if k!='Count'} for c in conditions])
        counts=tuple(c['Count'] for c in conditions)
        if any(type(n) is not int or n<0 for n in counts):return False
        targets.append(counts)
    if any(objective!=objectives[0] for objective in objectives[1:]):return False
    return all(all(b>=a for a,b in zip(before,after)) and before!=after
               for before,after in zip(targets,targets[1:]))


def refresh(tx,now=None):
    now=ticks() if now is None else now
    from offline_calendar import enabled
    if enabled():return False
    previous=read_state(tx.db,tx.uid,FEATURE,0,{})
    # Preserve an already-issued daily set even if mastery changes mid-day.
    daily,chosen=choose_daily(tx,now,previous)
    passes=[p for p in by_id('M1BattlePassData').values() if period_active(p['PeriodAdminData'],now)]
    main=next((p for p in passes if p['Type']==1),None)
    if main is None:daily=None;chosen=[]
    value=tx.read('quest_info');qgroups={g['QuestType']:g for g in value['QuestGroups']}
    existing=quest_info_by_id(value)
    bindings={};weekly=[];day=day_number(now)
    def include(p,c,detail):
        ids=challenge_quest_ids(detail['ChallengeData']);reset=detail['ChallengeData']['ResetType']
        if reset not in (0,1):raise ValueError('Unsupported challenge reset interval')
        epoch=f'{p["TemplateId"]}:{c["TemplateId"]}:'+str(day if reset==1 else 0)
        ladder=cumulative_tiers([by_id('M1QuestData')[tid] for tid in ids])
        for index,tid in enumerate(ids):
            definition=by_id('M1QuestData')[tid]
            if definition['Type'] not in KINDS:raise ValueError('Unexpected challenge quest category')
            key=str(tid);old=previous.get('bindings',{}).get(key)
            entry=dict(pass_id=p['TemplateId'],challenge_id=c['TemplateId'],epoch=epoch,
                previous=0 if ladder or not index else ids[index-1],exp=detail['RewardBattlePassEXP'],rewards=detail['Rewards'])
            if key in bindings and bindings[key]!=entry:raise ValueError(f'Ambiguous challenge reward owner: {tid}, {bindings[key]["challenge_id"]}, {c["TemplateId"]}')
            bindings[key]=entry
            kind,initial=initial_quest(tid)
            if kind not in qgroups:qgroups[kind]=dict(QuestType=kind,QuestInfos=[]);value['QuestGroups'].append(qgroups[kind])
            if tid not in existing:
                qgroups[kind]['QuestInfos'].append(initial);existing[tid]=initial
            elif (old and old['epoch']!=epoch) or (reset==1 and not old):
                existing[tid].clear();existing[tid].update(initial)
    for p in passes:
        for ref in p['ChallengeData']:
            c=by_id('M1BattlePassChallengeData')[ref['TemplateId']]
            if c['Type']==5 or not available(c,now):continue
            if p is main and c['Type']==4:weekly.append(c)
            for detail in c['DetailDataList']:include(p,c,detail)
    if daily:
        for d in chosen:include(main,daily,d)
    info=dict(DailyChallengeId=daily['TemplateId'] if daily else 0,
        WeeklyChallengeId=max(weekly,key=lambda c:int(c['OpenTime']))['TemplateId'] if weekly else 0,
        ReshuffleCount=previous.get('reshuffle_count',0) if previous.get('day')==day else 0,
        ChallengeDatas=[dict(PlayTime=d['RequestPlayTime'],QuestId=challenge_quest_ids(d['ChallengeData'])[0],BattlePassExp=d['RewardBattlePassEXP'],
            Reward=[dict(ItemTid=dict(Type=r['Item']['Type'],TemplateId=r['Item']['Reference']['TemplateId']),Count=r['Count'],Level=r['Level']) for r in d['Rewards']]) for d in chosen])
    value['ChallengeInfo']=info
    state=dict(day=day,daily_id=info['DailyChallengeId'],daily_names=[d['ChallengeData']['QuestTargetId'] for d in chosen],
        reshuffle_count=info['ReshuffleCount'],bindings=bindings)
    state['daily_issued_names'] = (previous.get('daily_issued_names', previous.get('daily_names', []))
        if previous.get('day') == day and previous.get('daily_id') == info['DailyChallengeId']
        else list(state['daily_names']))
    if state!=previous:write_state(tx.db,tx.uid,FEATURE,0,state)
    repaired = reconcile_daily(value, tx.db, tx.uid)
    return state!=previous or repaired


def reshuffle_daily(tx, target, now=None):
    """Replace one issued daily in its native play-time quota, atomically.

    A replaced objective cannot return on the same day. This also makes a
    repeated request for its old template harmless to progress and rewards.
    """
    from interaction_inventory import Reject
    now = ticks() if now is None else now
    refresh(tx, now=now)
    previous = read_state(tx.db, tx.uid, FEATURE, 0, {})
    daily = by_id('M1BattlePassChallengeData').get(previous.get('daily_id'))
    if not daily or previous.get('day') != day_number(now) or not available(daily, now):
        raise Reject(3, 'No active daily challenges')
    selected = previous['daily_names']
    options = {d['ChallengeData']['QuestTargetId']: d for d in daily['DetailDataList']}
    source = next((options[n] for n in selected if challenge_quest_ids(options[n]['ChallengeData']) == (target,)), None)
    value = tx.read('quest_info')
    quest = quest_info_by_id(value).get(target)
    if source is None or quest is None or quest['CompleteState'] != 0 or (quest['QuestParams'] and all(p['Complete'] for p in quest['QuestParams'])):
        raise Reject(3, 'Only an unfinished issued daily can be replaced')
    maximum = int(rows('M1BattlePassChallengeMiscData', False)[0]['ReshuffleCountMax'])
    count = previous['reshuffle_count']
    if not 0 <= count < min(maximum, 255):
        raise Reject(3, 'Daily reshuffle limit reached')
    issued = set(previous['daily_issued_names']) | set(selected)
    alternatives = [d for name, d in options.items() if name not in issued
        and d['RequestPlayTime'] == source['RequestPlayTime']
        and not d['ChallengeData']['IsGroup'] and d['ChallengeData']['ResetType'] == 1
        and by_id('M1QuestData')[challenge_quest_ids(d['ChallengeData'])[0]]['Type'] == 5]
    if not alternatives:
        raise Reject(3, 'No unused daily in the same play-time quota')
    seed = hashlib.sha256(f'{tx.uid}:{previous["day"]}:{daily["TemplateId"]}:{target}:{count}'.encode()).digest()
    replacement = random.Random(seed).choice(alternatives)
    name = replacement['ChallengeData']['QuestTargetId']
    selected[selected.index(source['ChallengeData']['QuestTargetId'])] = name
    previous['reshuffle_count'] = count + 1
    previous['daily_issued_names'] = sorted(issued | {name})
    write_state(tx.db, tx.uid, FEATURE, 0, previous)
    refresh(tx, now=now)
    new_tid = challenge_quest_ids(replacement['ChallengeData'])[0]
    return dict(beforeTid=dict(Id=target), AfterQuestInfo=deepcopy(quest_info_by_id(tx.read('quest_info'))[new_tid]))


def daily_context(db, uid):
    """Resolve today's issued dailies and cumulative targets from native tables."""
    state = read_state(db, uid, FEATURE, 0, {})
    if not state:
        return state, set(), {}
    definitions = by_id('M1QuestData')
    selected, bonuses = set(), {}
    for text, owner in state.get('bindings', {}).items():
        if owner['epoch'].rsplit(':', 1)[-1] != str(state['day']):
            continue
        tid = int(text)
        definition = definitions[tid]
        if definition['Type'] == 5:
            selected.add(tid)
        elif definition['Type'] == 16:
            conditions = definition['CompleteConditions']
            if (len(conditions) == 1 and conditions[0]['Type'] == 1 and
                    conditions[0]['Params'] == ['Type', 'PassChallengeDaily']):
                target = conditions[0]['Count']
                if type(target) is not int or target <= 0:
                    raise ValueError('Invalid daily cumulative target')
                bonuses[tid] = target
    return state, selected, bonuses


def daily_completed(quests, selected):
    return sum(quests.get(tid, {}).get('CompleteState') == 2 for tid in selected)


def reconcile_daily(value, db, uid):
    """Keep inactive history off the native daily list without deleting receipts.

    The caller owns the quest transaction. This migration only lowers invalid
    cumulative state; it never completes objectives or grants rewards on read.
    """
    state, selected, bonuses = daily_context(db, uid)
    info = value.get('ChallengeInfo', {})
    if not state or info.get('DailyChallengeId') != state.get('daily_id'):
        return False
    if {row['QuestId'] for row in info.get('ChallengeDatas', [])} != selected:
        raise ValueError('Daily selection and current bindings disagree')
    changed, removed = False, set()
    for group in value['QuestGroups']:
        if group['QuestType'] != 5:
            continue
        keep = []
        for quest in group['QuestInfos']:
            tid = quest['QuestId']
            if tid in selected:
                keep.append(quest)
            else:
                # One latest snapshot per template, compatible with the supplied
                # migration package; neither rewards nor receipts are rewritten.
                write_state(db, uid, 'daily-bonus-history-v1', tid,
                            dict(archived_on_day=state['day'], quest=deepcopy(quest)))
                removed.add(tid)
        group['QuestInfos'] = keep
    if removed:
        changed = True
        value['TracingQuestInfos'] = [row for row in value['TracingQuestInfos']
                                     if row['QuestTId'] not in removed]
    quests = quest_info_by_id(value)
    count = daily_completed(quests, selected)
    for tid, target in bonuses.items():
        quest = quests.get(tid)
        if quest is None:
            continue
        if len(quest['QuestParams']) != 1:
            raise ValueError('Unexpected daily cumulative objective layout')
        before = deepcopy(quest)
        param = quest['QuestParams'][0]
        param['Count'] = min(param['Count'], count, target)
        param['Complete'] = param['Count'] >= target
        if count < target:
            quest['CompleteState'] = 0
            quest['PlayCount'] = 0
        changed |= quest != before
    return changed


def daily_bonus_progress(db, uid, tid, quests):
    """Return the authoritative limit for a current daily cumulative objective."""
    state, selected, bonuses = daily_context(db, uid)
    if tid not in bonuses:
        return None
    if state['day'] != day_number(ticks()):
        raise UnsupportedReward('Daily cumulative challenge period has changed')
    return min(bonuses[tid], daily_completed(quests, selected))


@lru_cache(maxsize=128)
def event_targets(event_id):
    result = []
    catalog = by_id('M1QuestData')
    for detail in by_id('M1EventData')[event_id]['ChallengeDataList']:
        for tid in challenge_quest_ids(detail):
            if catalog[tid]['Type'] != 2:
                raise ValueError('Expected an event quest in the challenge definition')
            result.append((tid, detail['ResetType'], detail['EventRewardMailId']))
    return tuple(result)


@lru_cache(maxsize=1)
def unique_event_owners():
    owners = {}
    for event in rows('M1EventData'):
        event_id = event['TemplateId']
        for detail in event['ChallengeDataList']:
            for tid in challenge_quest_ids(detail):
                if tid not in owners:
                    owners[tid] = event_id
                elif owners[tid] != event_id:
                    owners[tid] = None
    return owners


def joined_event(tx, event):
    event_id = event['TemplateId']
    identity = [int(event['StartTime']), event_id]
    periods = read_state(tx.db, tx.uid, 'event-quest-periods', 0, {})
    if any(epoch[:2] == identity for epoch in periods.values()):
        return True
    # An unambiguous quest in an older save also proves this account started the event.
    group = next((g for g in tx.read('quest_info')['QuestGroups'] if g['QuestType'] == 2), None)
    return bool(group and any(str(q['QuestId']) not in periods and unique_event_owners().get(q['QuestId']) == event_id
                              for q in group['QuestInfos']))


def event_periods(now):
    day = day_key(now)
    weekday = rows('M1EventMiscData', False)[0]['WeeklyResetDate']
    if not 0 <= weekday < 7:
        raise ValueError('Invalid weekly event reset day')
    return (0, day, day - (day + 1 - weekday) % 7)


def refresh_event_quests(tx, value, now, *, requested=None, create=True):
    """Issue current event quests and reset their objectives once per configured period."""
    from offline_calendar import eligible_events
    periods = event_periods(now)
    active = {}
    for event in eligible_events(tx, 'M1EventData', now):
        if event['Type'] != 0:
            continue
        for tid, reset, _ in event_targets(event['TemplateId']):
            if requested is not None and tid not in requested:
                continue
            if reset not in (0, 1, 2):
                continue
            epoch = [int(event['StartTime']), event['TemplateId'], periods[reset]]
            if tid in active and active[tid] != epoch:
                active[tid] = None  # Multiple simultaneous owners cannot award one quest independently.
            else:
                active[tid] = epoch
    if not active:
        return set(), set()
    group = next((g for g in value['QuestGroups'] if g['QuestType'] == 2), None)
    existing = {q['QuestId']: q for q in group['QuestInfos']} if group is not None else {}
    history = read_state(tx.db, tx.uid, 'event-quest-periods', 0, {})
    allowed, issued = set(), set()
    changed = False
    for tid, epoch in active.items():
        key = str(tid)
        previous = history.get(key)
        if epoch is None or (previous is not None and epoch < previous):
            continue
        entry = existing.get(tid)
        if entry is None:
            if not create:
                continue
            if group is None:
                group = {'QuestType': 2, 'QuestInfos': []}
                value['QuestGroups'].append(group)
            _, entry = initial_quest(tid)
            group['QuestInfos'].append(entry)
            issued.add(tid)
        elif previous is not None and previous != epoch:
            _, fresh = initial_quest(tid)
            fresh['PlayCount'] = entry['PlayCount']
            entry.update(fresh)
            issued.add(tid)
        # Keep legacy progress on the first observation of an existing save.
        if previous != epoch:
            history[key] = epoch
            changed = True
        allowed.add(tid)
    if changed:
        write_state(tx.db, tx.uid, 'event-quest-periods', 0, history)
    return allowed, issued


def deliver_event_reward(tx, quest):
    from offline_calendar import eligible_events
    from mailbox_actions import append_attachment, store_mail
    from network_expansion_schemas import schema
    from wire_schemas import defaults
    tid = quest['TemplateId']
    period = read_state(tx.db, tx.uid, 'event-quest-periods', 0, {}).get(str(tid))
    if period is None:
        raise UnsupportedReward('Event quest was never issued')
    now = ticks()
    event = next(eligible_events(tx, 'M1EventData', now, event_id=period[1]), None)
    if event is None or int(event['StartTime']) != period[0]:
        raise UnsupportedReward('Event quest is no longer eligible')
    if read_state(tx.db, tx.uid, 'event-quest-mail', tid, None) == period:
        return
    target = next((target for target in event_targets(event['TemplateId']) if target[0] == tid), None)
    if target is None or target[1] not in (0, 1, 2) or event_periods(now)[target[1]] != period[2]:
        raise UnsupportedReward('Event quest period changed during settlement')
    ref = target[2]
    template = by_id('M1MailData').get(ref['TemplateId']) if ref and ref.get('lookup_verified') else None
    if not template or ref['RowName'] != template['RowName'] or template['PlatformTypes'] or not template['MailStringId']:
        raise UnsupportedReward('Unresolved event reward mail')
    mail = defaults(schema('M1MailInfo'))
    mail.update(mailType=template['MailType'], mailTemplateId={'Id':template['TemplateId']}, startDate=now)
    for reward in quest['RewardItems']:
        item = reward['Item']
        try:
            append_attachment(mail, item['Type'], item['Reference']['TemplateId'], reward['Amount'], reward['Level'])
        except ValueError as exc:
            raise UnsupportedReward('Invalid event reward attachment') from exc
    store_mail(tx, mail)
    write_state(tx.db, tx.uid, 'event-quest-mail', tid, period)


def sync_requested_events(db, uid, value, tids, *, create):
    tx = InventoryTransaction(db, uid)
    return refresh_event_quests(tx, value, ticks(), requested=tids, create=create)


def initialize(store,uid,now=None,*,include_events=True):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
        now=ticks() if now is None else now
        refresh(tx,now)
        active_events = None
        if include_events:
            active_events, _ = refresh_event_quests(tx,tx.read('quest_info'),now)
        tx.flush(notify=False)
        return active_events


def binding(db,uid,tid):
    return read_state(db,uid,FEATURE,0,{}).get('bindings',{}).get(str(tid))


def allowed(db,uid,tid,quests):
    b=binding(db,uid,tid)
    if not b:return False
    c=by_id('M1BattlePassChallengeData')[b['challenge_id']]
    if not available(c,ticks()) or not period_active(by_id('M1BattlePassData')[b['pass_id']]['PeriodAdminData'],ticks()):return False
    if b['epoch'].rsplit(':',1)[1]!='0' and b['epoch'].rsplit(':',1)[1]!=str(day_number(ticks())):return False
    previous=b['previous']
    return not previous or quests.get(previous,{}).get('CompleteState')==2


def settle(db,uid,tid,quests):
    """Award once inside Store's quest transaction; failures roll everything back."""
    if not allowed(db,uid,tid,quests):raise UnsupportedReward('Challenge is inactive or previous stage is incomplete')
    b=binding(db,uid,tid)
    if by_id('M1QuestData')[tid]['Type'] == 16:
        progress = daily_bonus_progress(db, uid, tid, quests)
        if progress is not None and progress < by_id('M1QuestData')[tid]['CompleteConditions'][0]['Count']:
            raise UnsupportedReward("Daily bonus requires today's selected completed quests")
    if read_state(db,uid,'challenge-reward-v1',tid,None)==b['epoch']:return []
    tx=InventoryTransaction(db,uid)
    for r in b['rewards']:
        ref=r['Item'].get('Reference')
        if not ref or not ref.get('lookup_verified'):raise UnsupportedReward('Unresolved challenge reward')
        tx.grant(r['Item']['Type'],ref['TemplateId'],r['Count'],r['Level'])
    from observed_rpc import battle_pass
    from battle_pass_rewards import level_notice, levels, ordinary_level_cap, total_exp
    battle_pass(tx,ticks())
    state=next((p for p in tx.read('battle_pass_seasons')['Bundles'] if p['BattlePassId']['Id']==b['pass_id']),None)
    if state is None:raise UnsupportedReward('Challenge pass is inactive')
    level_rows = levels(b['pass_id'])
    ceiling=max(r['TotalRequiredExp'] for r in level_rows)
    before=deepcopy(state)
    state['Exp']=min(ceiling,total_exp(state)+b['exp'])
    state['Level']=max(state['Level'],max(r['Level'] for r in level_rows if r['TotalRequiredExp']<=state['Exp']))
    ordinary = ordinary_level_cap(level_rows)
    state['RewardMaxLevel']=max(state['RewardMaxLevel'],min(ordinary,state['Level']))
    notices=tx.flush()
    if before!=state:
        notices.append(level_notice(uid, state, reason=0))
    write_state(db,uid,'challenge-reward-v1',tid,b['epoch'])
    return notices
