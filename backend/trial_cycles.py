"""Trial cycle rewards and records, bound to the authenticated instance run."""
import json, random
from experience_rewards import notify_character_progress
from protocol import ProtocolError
from wire_schemas import parse, encode
from trial_cycle_schemas import request_schema, response_schema, ONEWAY
from observed_rpc import ensure_runs, get_run, world_context
from inventory_transactions import InventoryTransaction
from interaction_inventory import Reject
from runtime_content import by_name, by_id
from world_progress import GameReply
from mission_settlement import award_character, award_proficiency
from boost_effects import boosted_rewards, settlement_rates, weapon_reward_rows
from instance_completion import add_progress, grant_stage_loot
from experience_rewards import award_mastery, MasteryOverflow


def prepare(tx, context):
    ensure_runs(tx.db)
    run = get_run(tx.db, tx.uid, context)
    definition = by_id('M1TrialModeData').get(context['map_sub_data']['Id'])
    if (not run or context['map_sub_data']['Type'] != 13 or not definition or
            definition['MapId']['TemplateId'] != run['map_tid']):
        raise Reject(2, 'No matching trial run')
    tx.db.execute('''CREATE TABLE IF NOT EXISTS local_trial_cycles (
        account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
        run_id TEXT NOT NULL, cycle INTEGER NOT NULL, character_tid INTEGER NOT NULL,
        battle_task INTEGER NOT NULL DEFAULT 0, request_json TEXT, rewards_json TEXT,
        PRIMARY KEY(account_uid,run_id,cycle))''')
    return run, definition


def record(tx, tid, character, cycle, task):
    entrances = tx.read('trial_entrance')['EntranceInfos']
    entrance = next((r for r in entrances if r['Tid']['Id'] == tid), None)
    if entrance is None:
        entrance = dict(Tid=dict(Id=tid), Entrance=False, BestCycleInfos=[])
        entrances.append(entrance)
    best = next((r for r in entrance['BestCycleInfos'] if r['CharacterTid'] == character), None)
    if best is None:
        best = dict(CharacterTid=character, Cycle=0, BattleTask=0)
        entrance['BestCycleInfos'].append(best)
    if (cycle, task) > (best['Cycle'], best['BattleTask']):
        best.update(Cycle=cycle, BattleTask=task)


def grant_cycle(tx, reward, progress_ready, definition):
    from boost_effects import ticks
    now = ticks()
    name, map_id = definition['RowName'], definition['MapId']['TemplateId']
    rates = settlement_rates(tx, 11, name, map_id, now)
    reward = boosted_rewards(tx, reward, rates=rates)
    items = weapon_reward_rows(tx, reward['Item'], 11, name, map_id, now, rates)
    changes, mastery = award_character(tx.db, tx.uid, reward['CharacterExp'])
    tx.progress_capacity_dirty = bool(changes)
    if changes and not progress_ready:
        raise Reject(2, 'Character progress delivery is not ready')
    mastery += award_proficiency(tx, reward['ProficiencyExp'])
    add_progress(tx, reward['EigenfactorExp'], reward['SeasonExp'])
    notices = list(getattr(tx, 'progress_notices', []))
    if mastery:
        try:
            notices.append(award_mastery(tx.db, tx.uid, mastery))
        except MasteryOverflow as exc:
            raise Reject(2, 'Trial mastery overflow') from exc
    parts = grant_stage_loot(tx, reward['Currency'], items, random.SystemRandom(), rates=rates,
                            invalid_ratio=(2, 'Invalid trial drop probability'))
    return parts, notices, changes


def apply(tx, proc, request, context, progress_ready):
    run, definition = prepare(tx, context)
    req = request if proc == 10133 else request['Request']
    cycle = req['Cycle']; tid = definition['TemplateId']
    if cycle < 1: raise Reject(3, 'Invalid trial cycle')
    if proc == 11332 and (req['Type'] != 1 or req['Tid'] != tid or req['ProficiencySlotType'] not in range(4)):
        raise Reject(2, 'Trial completion does not match the current instance')
    if proc == 11333 and req['Tid']['Id'] != tid:
        raise Reject(2, 'Trial progress does not match the current instance')
    key = (tx.uid, run['run_id'], cycle)
    saved = tx.db.execute('SELECT * FROM local_trial_cycles WHERE account_uid=? AND run_id=? AND cycle=?', key).fetchone()
    raw = json.dumps(req, sort_keys=True, separators=(',', ':'))
    if proc == 11332 and saved and saved['request_json']:
        if raw != saved['request_json']: raise Reject(3, 'Conflicting trial completion')
        return True, [], []
    if run['ended_at'] is not None: raise Reject(3, 'Trial run has ended')
    if proc == 10133:
        if saved: return True, [], []
        previous = tx.db.execute('SELECT cycle,request_json FROM local_trial_cycles WHERE account_uid=? AND run_id=? ORDER BY cycle DESC LIMIT 1', key[:2]).fetchone()
        if cycle != (previous['cycle'] + 1 if previous else 1) or (previous and not previous['request_json']):
            raise Reject(3, 'Trial cycle started out of order')
        from storage import selected_player
        selected = selected_player(tx.db, tx.uid)
        if not selected: raise Reject(2, 'No selected trial character')
        tx.db.execute('INSERT INTO local_trial_cycles(account_uid,run_id,cycle,character_tid) VALUES(?,?,?,?)', (*key,selected['template_id']))
        return False, [], []
    if not saved: raise Reject(3, 'Trial cycle has not started')
    if proc == 11333:
        task = req['BattleTask']
        if task < 1: raise Reject(3, 'Invalid trial battle task')
        # This telemetry updates the best record; only 11332 authorizes rewards.
        if task <= saved['battle_task'] or saved['request_json']: return True, [], []
        if task != saved['battle_task'] + 1: raise Reject(3, 'Trial battle task out of order')
        tx.db.execute('UPDATE local_trial_cycles SET battle_task=? WHERE account_uid=? AND run_id=? AND cycle=?', (task,*key))
        record(tx, tid, saved['character_tid'], cycle, task)
        return False, [], []
    if saved['battle_task'] < 1: raise Reject(3, 'Trial cycle has no completed battles')
    table = by_name('M1TrialModeCycleRewardData', False).get(definition['CycleRewardID']['RowName'])
    if table is None:raise Reject(2, 'Trial reward definition is unavailable')
    parts=[]; notices=[]; changes=[]
    # The client continues tracking progress beyond the configured reward count.
    if cycle <= table['MaxCycleRewardCount']:
        rewards = [r for r in table['CycleReward'] if r['CycleCount'] == cycle]
        if len(rewards) != 1: raise Reject(2, 'Missing trial cycle reward')
        attrs = context.get('instance_attributes', {})
        preset = any(p.get('presetGroup', {}).get('Id', 0) for p in attrs.get('playerAttributes', []) if p.get('accountUid') == tx.uid)
        parts, notices, changes = grant_cycle(tx, rewards[0]['TrialPresetMode' if preset else 'Reward'], progress_ready, definition)
    from interaction_research import apply_clear_bonus
    apply_clear_bonus(tx, 11, definition, run['map_tid'])
    tx.db.execute('UPDATE local_trial_cycles SET request_json=?,rewards_json=? WHERE account_uid=? AND run_id=? AND cycle=?',
                  (raw,json.dumps(parts,separators=(',', ':')),*key))
    record(tx, tid, saved['character_tid'], cycle, saved['battle_task'])
    return False, notices, changes


def handle(service, account, proc, body, context=None):
    request = parse(request_schema(proc), body)
    uid = account['AccountUid']
    accounts = [r['Value'] for r in request['AccountList']['accounts']] if proc == 10133 else [request['AccountUid']]
    if accounts != [uid]: raise ProtocolError('Trial account mismatch')
    context=world_context(service,uid,context)
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            replayed, notices, changes=apply(tx,proc,request,context,service.progress_bridge_ready and service.on_character_progress is not None)
            notices=tx.flush()+notices
    except Reject as exc:
        service.event('GameService','trial_cycle_rejected',procedure=proc,reason=exc.reason,detail=str(exc))
        return None if proc in ONEWAY else GameReply(encode(response_schema(proc),dict(Notification=dict(Reason=exc.reason))))
    if changes and service.on_character_progress:
        notify_character_progress(service, uid, changes)
    service.event('GameService','trial_cycle_saved',procedure=proc,cycle=(request if proc==10133 else request['Request'])['Cycle'],replayed=replayed,notifications=[p for p,_ in notices])
    if proc in ONEWAY: return None
    reply=GameReply(encode(response_schema(proc),dict(Notification=dict(Reason=1))),notices)
    reply.notices_before_reply=True
    return reply
