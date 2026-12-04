"""Persist native mission-success events before resuming the native callback.

This interface is bound to one authenticated launch and has no public HTTP
endpoint. Receipt replay returns the original result, never a second reward.
Story objective events are emitted by the original mission callback afterward.
"""
from copy import deepcopy
import hashlib
import json
import random
import re

from experience_rewards import award_character, award_mastery, MAX_I64
from inventory_transactions import InventoryTransaction
from runtime_content import by_id


class UnsupportedMission(ValueError):
    pass


PROFICIENCY_EXP_PROCEDURE = 1102
# 773919: 144edc3a4 dispatches 1102 -> 144ee2b30 -> 144f19f90.
# Enum/level/count are signed varints; EquipmentId is a fixed template ID.
PROFICIENCY_EXP_RESULT = [('EquipmentId','raw32'),('OriginExp','i64'),('BoostedExp','i64'),
    ('BoostExpDatas',('array',[('Type','u8'),('Exp','i64')])),('Level','i32'),('Exp','i64')]
PROFICIENCY_EXP_NOTICE = [('NotiType','i32'),('AccountUid','i64'),
    ('ResultList',('array',PROFICIENCY_EXP_RESULT))]


def award_proficiency(tx, amount, *, notice_type=1):
    """Apply the mission award to equipped, distinct weapon templates."""
    if type(amount) is not int or not 0 <= amount <= MAX_I64 or notice_type not in (0,1):
        raise ValueError('Invalid weapon proficiency award')
    inv=tx.read('equipment_inventory');items={r['Uid']:r for r in inv['Equipments']}
    equipped={items[w['EquipmentUid']]['Tid'] for w in inv['WearingList'] if w['SocketIndex'] in (0,1,2)}
    levels=by_id('M1ProficiencyData');mastery=0;changed=[];earned=[]
    for row in inv['WeaponProficiencies']:
        if row['Tid'] not in equipped:continue
        original=deepcopy(row);level=row['Level'];exp=row['Exp']
        if level not in levels or exp<0 or level<max(levels) and exp>=levels[level]['RequiredProficiency']:
            raise ValueError('Invalid saved weapon proficiency')
        exp+=amount
        while level<max(levels) and exp>=levels[level]['RequiredProficiency']:
            exp-=levels[level]['RequiredProficiency'];level+=1
            if not row['IsReset']:mastery+=levels[level]['RewardMasteryExp']
        row.update(Level=level,Exp=0 if level==max(levels) else exp)
        if row!=original:
            changed.append(row)
            accepted = row['Exp'] - original['Exp'] + sum(
                int(levels[n]['RequiredProficiency']) for n in range(original['Level'],level))
            if accepted > 0:
                earned.append(dict(EquipmentId=row['Tid'],OriginExp=accepted,BoostedExp=accepted,
                    BoostExpDatas=[],Level=level,Exp=row['Exp']))
    if changed:
        updated = {row['Tid']: row for row in tx.extra.get('WeaponProficiencies', [])}
        updated.update((row['Tid'], row) for row in changed)
        tx.extra['WeaponProficiencies'] = list(updated.values())
    if earned:
        from wire_schemas import encode
        # The existing callers supply effective (already boosted) EXP. Forward
        # that actual accepted credit once; the inventory delta alone does not
        # emit the native experience event used by condition 168.
        tx.effect_notices.append((PROFICIENCY_EXP_PROCEDURE,encode(PROFICIENCY_EXP_NOTICE,
            dict(NotiType=notice_type,AccountUid=tx.uid,ResultList=earned))))
    return mastery


def reward_rows(definition,first,grade=-1):
    r=definition['Rewards']
    if r['ItemBundles'] or definition['OutgoingMailId']:
        raise UnsupportedMission('Mission needs its mode-specific reward adapter')
    result=list(r['FirstItems'] if first and r['FirstItems'] else r['Items'])
    # Grade rewards supplement the ordinary drops. A missing grade must not
    # discard ordinary/first-clear rewards or guess the player's performance.
    if r['ItemsByGrade']:
        grades=r['ItemsByGrade']
        index=0 if len(grades)==1 and grade==-1 else grade
        if 0<=index<len(grades):
            chosen=grades[index]
            outer=int(chosen['Ratio'])
            if not 0<=outer<=10000:raise ValueError('Invalid mission grade ratio')
            if outer!=10000:raise UnsupportedMission('Mission grade group lottery is not implemented')
            result.extend(chosen['Items'])
    return result


def deferred_rewards(rewards,grade):
    """Keep unimplemented optional awards in the durable receipt, never drop them.

    These entries are not presented to the client as awarded. They can be
    delivered by a future verified adapter without replaying mission rewards.
    """
    r=rewards;pending=[]
    for key in ('SeasonExp','EigenfactorExp'):
        amount=int(r[key])
        if not 0<=amount<=MAX_I64:raise ValueError('Invalid mission '+key)
        if amount:pending.append(dict(Kind=key,Amount=amount,Reason='progress_track_locked'))
    grades=r['ItemsByGrade']
    if grades and not (0<=grade<len(grades) or grade==-1 and len(grades)==1):
        pending.append(dict(Kind='GradeItems',Grade=grade,Groups=deepcopy(grades),Reason='native_grade_unavailable'))
    return pending


def settle(store,uid,receipt,request,*,progress_ready,map_id=None,redeliver=False):
    if not isinstance(receipt,str) or not re.fullmatch(r'[A-Za-z0-9:._-]{1,200}',receipt):raise ValueError('Invalid mission receipt')
    expected={'mission_id','clear_time_ms','unique_entry_count','clear_score','grade','account_uid'}
    if set(request)!=expected or str(uid)!=request['account_uid']:raise ValueError('Mission account/envelope mismatch')
    for name,low,high in (('mission_id',1,2**31-1),('clear_time_ms',0,2**31-1),('unique_entry_count',0,255),('clear_score',0,2**31-1),('grade',-1,2**31-1)):
        v=request[name]
        if type(v) is not int or not low<=v<=high:raise ValueError('Invalid mission '+name)
    definition=by_id('M1MissionData').get(request['mission_id'])
    if not definition:raise ValueError('Unknown mission')
    raw=json.dumps(request,sort_keys=True,separators=(',',':'))
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT request_json,result_json FROM local_mission_receipts WHERE account_uid=? AND receipt_id=?',(uid,receipt)).fetchone()
        if old:
            if raw!=old['request_json']:raise ValueError('Receipt reused for a different mission result')
            result=json.loads(old['result_json']);result['Replayed']=True
            notices = []
            for procedure, payload in result['Notices']:
                if procedure == PROFICIENCY_EXP_PROCEDURE:
                    # An EXP event is a delta, unlike an inventory snapshot.
                    # Retrying a durable settlement must not emit it again.
                    continue
                if redeliver and procedure == 711:
                    # The player can claim, cancel or start jobs between delivery attempts.
                    from interaction_research import refresh, status_notice
                    research = InventoryTransaction(db, uid)
                    notices.append(status_notice(refresh(research)))
                    research.flush(notify=False)
                elif redeliver and procedure == 154:
                    from boost_effects import current_boost_notice
                    notices.append((procedure, current_boost_notice(InventoryTransaction(db, uid), bytes.fromhex(payload))))
                else:
                    notices.append((procedure, bytes.fromhex(payload)))
            result['Notices'] = notices
            return result
        tx=InventoryTransaction(db,uid,1);info=tx.read('mission_info')
        mission=next((r for r in info['MissionInfos'] if r['MissionId']==request['mission_id']),None)
        from boost_effects import boosted_rewards, currency_amount, roll_drop, settlement_rates, ticks, weapon_reward_rows
        first = mission is None or not mission['Complete']
        now = ticks()
        rates = settlement_rates(tx, 3, definition['RowName'], map_id, now)
        rewards = boosted_rewards(tx, definition['Rewards'], rates=rates)
        drops = weapon_reward_rows(tx, reward_rows(definition, first, request['grade']),
                                 3, definition['RowName'], map_id, now, rates)
        changes,mastery=award_character(db,uid,int(rewards['CharacterExp']))
        tx.progress_capacity_dirty=bool(changes)
        if changes and not progress_ready:raise UnsupportedMission('Native character delivery is not ready')
        mastery+=award_proficiency(tx,int(rewards['ProficiencyExp']))
        if first:mastery+=int(rewards['MasteryExp'])
        notices=[]
        if mastery:
            notices.append(award_mastery(db, uid, mastery))
        coin=rewards['Currency']
        if coin['Amount']:tx.currency(coin['Type'],int(coin['Amount']))
        rng=random.Random(int.from_bytes(hashlib.sha256((str(uid)+':'+receipt).encode()).digest(),'big'))
        granted=[]
        for drop in drops:
            if not 0<=drop['Ratio']<=10000:raise ValueError('Invalid mission reward ratio')
            ref=drop['Item']['Reference'];kind=drop['Item']['Type']
            if not ref or not ref.get('lookup_verified'):raise UnsupportedMission('Unresolved mission reward')
            if not roll_drop(rng, drop['Ratio']):continue
            level=rng.randint(rewards['LevelMin'],rewards['LevelMax']) if kind==2 else 0
            amount=currency_amount(tx,kind,ref['TemplateId'],int(drop['Amount']),rates=rates)
            tx.grant(kind,ref['TemplateId'],amount,level)
            granted.append(dict(Type=kind,Tid=ref['TemplateId'],Count=amount,Level=level))
        from focus_rewards import settle as focus_settle,mission_chances
        for tid in focus_settle(tx,mission_chances(drops),{r['Tid'] for r in granted if r['Type']==3}):
            granted.append(dict(Type=3,Tid=tid,Count=1,Level=0))
        from boost_effects import spend_weapon_box_boosts
        spend_weapon_box_boosts(tx, granted)
        if mission is None:
            mission=dict(MissionId=request['mission_id'],Complete=True,CompleteCnt=0);info['MissionInfos'].append(mission)
        mission.update(Complete=True,CompleteCnt=mission['CompleteCnt']+1);info['LastPlayMissionId']=request['mission_id']
        from instance_completion import add_progress
        add_progress(tx,int(rewards['EigenfactorExp']),int(rewards['SeasonExp']))
        notices.extend(getattr(tx,'progress_notices',[]))
        awarded={3302:'EigenfactorExp',2904:'SeasonExp'}
        delivered={awarded[p] for p,_ in notices if p in awarded}
        from interaction_research import apply_clear_bonus
        apply_clear_bonus(tx, 3, definition, map_id)
        notices.extend(tx.flush())
        result=dict(MissionId=request['mission_id'],CompleteCnt=mission['CompleteCnt'],First=first,CharacterChanges=changes,
            Granted=granted,DeferredRewards=[r for r in deferred_rewards(rewards,request['grade']) if r['Kind'] not in delivered],
            Notices=[(p,b.hex()) for p,b in notices],Replayed=False)
        db.execute('INSERT INTO local_mission_receipts(account_uid,receipt_id,mission_tid,request_json,result_json) VALUES(?,?,?,?,?)',
            (uid,receipt,request['mission_id'],raw,json.dumps(result,separators=(',',':'))))
        result['Notices']=notices
        return result
