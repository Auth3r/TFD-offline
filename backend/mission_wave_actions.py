"""Account/world-scoped wave lifecycle and once-only intermediate rewards."""
from collections import Counter
import random
from runtime_content import by_id
from instance_catalog import entries, instance_from_context, wave_missions
from interaction_inventory import Reject
from inventory_transactions import InventoryTransaction
from mission_settlement import award_character,award_proficiency
from session_state import read,write
from storage import selected_player
from boost_effects import boosted_rewards, currency_amount, settlement_rates
from instance_completion import account_reward_notice, add_progress
from experience_rewards import award_mastery, MasteryOverflow
from wire_schemas import encode,defaults
from feedback_schemas import response_schema
from experience_rewards import notify_character_progress
from protocol import ProtocolError
from world_progress import GameReply

def validate(context, uid, wave, mission=None):
    if not context or context.get('account_uid') != uid or not context.get('world_id'):
        raise Reject(17, 'Wave requires an authenticated world')
    owner = wave_missions().get(wave)
    if owner is None or (mission is not None and mission != owner):
        raise Reject(3, 'Wave does not belong to this world mission')
    entry = instance_from_context(context)
    if 'map_sub_data' not in context and owner == 620800201:
        # The original White-night Normal capture predates the instance descriptor.
        entry = entries()[2, owner]
    if not entry or entry['type'] != 2 or entry['id'] != owner or entry['map_id'] != context.get('map_template_id'):
        raise Reject(3, 'Wave does not match the entered special operation')
    return by_id('M1MissionWaveData')[wave]


def reward(tx, definition, map_id=None):
    rates = settlement_rates(tx, 5, definition['RowName'], map_id)
    r = boosted_rewards(tx, definition['WaveRewards'], rates=rates)
    rng=random.SystemRandom();acquired=Counter()
    changes,mastery=award_character(tx.db,tx.uid,int(r['CharacterExp']))
    tx.progress_capacity_dirty=bool(changes)
    mastery+=int(r['MasteryExp'])+award_proficiency(tx,int(r['ProficiencyExp']))
    add_progress(tx,int(r['EigenfactorExp']),int(r['SeasonExp']))
    coin=r['Currency'];amount=coin['Amount']
    if amount:tx.currency(coin['Type'],amount);acquired[1,coin['Type']]+=amount
    drops=[]
    for v in r['Items']:
        if not 0<=v['Ratio']<=10000:raise Reject(3,'Invalid wave drop probability')
        if rng.randrange(10000)<v['Ratio']:drops.append(v)
    for group in r['ItemBundles']:
        if not 0<=group['Ratio']<=10000:raise Reject(3,'Invalid wave bundle probability')
        if rng.randrange(10000)>=group['Ratio']:continue
        pool=[v for v in group['Items'] if v['Ratio']>0]
        if not pool:raise Reject(3,'Empty wave reward bundle')
        drops.append(rng.choices(pool,weights=[v['Ratio'] for v in pool],k=1)[0])
    if r['ItemsByGrade']:raise Reject(3,'Wave reward requires a performance grade')
    for v in drops:
        item=v['Item'];ref=item['Reference']
        if not ref or not ref['lookup_verified']:raise Reject(3,'Unknown wave reward')
        kind=item['Type'];tid=ref['TemplateId'];amount=currency_amount(tx,kind,tid,int(v['Amount']),rates=rates)
        level=rng.randint(r['LevelMin'],r['LevelMax']) if kind==2 else 0
        tx.grant(kind,tid,amount,level);acquired[kind,tid]+=amount
    from focus_rewards import mission_chances, add_weighted_group, settle as focus_settle
    chances=mission_chances(r['Items'])
    for bundle in r['ItemBundles']:
        add_weighted_group(chances, bundle['Ratio'], [row for row in bundle['Items'] if row['Ratio'] > 0])
    for tid in focus_settle(tx,chances,{t for (k,t),n in acquired.items() if k==3 and n>0}):acquired[3,tid]+=1
    if mastery:
        try:
            tx.effect_notices.append(award_mastery(tx.db, tx.uid, mastery))
        except MasteryOverflow as exc:
            raise Reject(3, 'Wave mastery overflow') from exc
    tx.effect_notices+=getattr(tx,'progress_notices',[])
    return account_reward_notice(tx.uid, acquired),changes

def handle(service,account,proc,req,context):
    uid=account['AccountUid'];r=req['Request'];wave=r['MissionWaveTId']['Id']
    ids=[v['Value'] for v in r['AccountUidList']] if proc!=10803 else [v['AccountUid'] for v in r['AccountInfoList']]
    if ids!=[uid]:raise ProtocolError('Wave account list does not match authenticated player')
    schema = response_schema(10803)
    changes = []
    reply = None
    replayed = False
    try:
        definition = validate(context, uid, wave, r['WorldMissionTid']['Id'] if proc == 10803 else None)
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            key = 'mission-wave:' + context['world_id']
            if context.get('wave_restart_id'):
                key += ':run:' + context['wave_restart_id']
            state = read(db, uid, key, wave, None)
            if proc == 10807:
                if state is None:
                    selected = selected_player(db, uid)
                    write(db, uid, key, wave, dict(phase='started', character_uid=selected['uid'] if selected else None))
            elif proc == 10808:
                if state is None:
                    raise Reject(17, 'Wave end without a matching start')
                if state['phase'] == 'started':
                    state['phase'] = 'ended'
                    write(db, uid, key, wave, state)
            else:
                if r['AccountInfoList'][0]['ProficiencySlotType'] not in range(4):
                    raise Reject(3, 'Invalid wave proficiency slot')
                if state is None or state['phase'] == 'started':
                    raise Reject(17, 'Wave rewards require its completed wave')
                notices = []
                replayed = state['phase'] == 'rewarded'
                if replayed:
                    result = state['result']
                else:
                    tx = InventoryTransaction(db, uid, 1)
                    result, changes = reward(tx, definition, context['map_template_id'])
                    if changes and not (service.progress_bridge_ready and service.on_character_progress):
                        # The next world snapshot also delivers committed XP. Older waves lack a bound character.
                        if state.get('character_uid') != changes[0]['Uid']:
                            raise Reject(17, 'Cannot confirm the wave experience recipient')
                    notices = tx.flush()
                    state.update(phase='rewarded', result=result)
                    write(db, uid, key, wave, state)
                reply = GameReply(encode(schema, dict(Notification=result)), notices)
                reply.notices_before_reply = True
    except Reject as exc:
        service.event('GameService', 'wave_request_rejected', procedure=proc, reason=exc.reason, detail=str(exc))
        return GameReply(encode(schema, defaults(schema))) if proc == 10803 else None
    if changes and service.progress_bridge_ready and service.on_character_progress:
        notify_character_progress(service, uid, changes)
    service.event('GameService', 'wave_request_saved', procedure=proc, wave_id=wave, replayed=replayed)
    return reply
