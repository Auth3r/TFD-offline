"""Durable experience for an authenticated native monster-death receipt."""
from functools import lru_cache
import json
from runtime_content import rows, transient_by_id
from inventory_transactions import InventoryTransaction
from mission_settlement import award_character, award_proficiency
from experience_rewards import award_mastery
from boost_effects import CURRENCY_BUFF_TYPES, combined_rates, earned, event_bonuses


@lru_cache(maxsize=1)
def reward_catalog():
    def levels(values):return {v['Level']:(int(v['RewardCharacterExp']),int(v['RewardProficiencyExp'])) for v in values}
    # Most monsters share five groups. Reuse each group's level map rather
    # than retaining hundreds of duplicate 400-level dictionaries.
    groups={v['RowName']:levels(v['Lv']) for v in rows('M1MonsterExpGroupData',False)}
    result={}
    for tid,monster in transient_by_id('M1MonsterData').items():
        group=groups.get(monster.get('ExpGroupId'))
        result[tid]=group if group is not None else levels(monster['Lv'])
    return result


def ensure_receipts(db):
    db.execute('CREATE TABLE IF NOT EXISTS local_monster_exp_receipts(account_uid INTEGER NOT NULL,receipt TEXT NOT NULL,request_json TEXT NOT NULL,result_json TEXT NOT NULL,PRIMARY KEY(account_uid,receipt))')


def death_bonus(tx, receipt, death, *, pickup=False, has_currency=False):
    """Store the event decision on the XP receipt, or temporarily on an earlier pickup."""
    if death is None:
        return None
    from session_state import read, write
    kind, map_id, when = death
    saved = None
    if pickup:
        ensure_receipts(tx.db)
        xp = tx.db.execute('SELECT result_json FROM local_monster_exp_receipts WHERE account_uid=? AND receipt=?',
                           (tx.uid, receipt)).fetchone()
        if xp:
            saved = json.loads(xp[0]).get('event_bonus')
            if saved is None:
                return None  # A previously committed kill without an event decision.
    if saved is None:
        feature = 'monster-event:' + receipt
        if has_currency or pickup:
            saved = read(tx.db, tx.uid, feature, 0, None)
        if saved is None:
            bonuses = event_bonuses(tx, kind, None, map_id, when)
            saved = dict(kind=kind, map=map_id, bonuses=list(bonuses.items()))
            if pickup:
                write(tx.db, tx.uid, feature, 0, saved)
        elif not pickup:
            # This transaction also commits the XP receipt that takes over the decision.
            tx.db.execute('DELETE FROM local_feature_state WHERE account_uid=? AND feature=? AND item_tid=0',
                          (tx.uid, feature))
    if (saved['kind'], saved['map']) != (kind, map_id):
        raise ValueError('Monster reward context changed')
    return saved


def settle(store,uid,receipt,request,world,*,drops=(),death=None):
    if request.get('kill_event') is not True or not receipt.endswith(':whole'):
        return dict(changes=[],notices=[],replayed=False)
    tid=request['monster_tid'];level=request['monster_level']
    definition=reward_catalog().get(tid)
    if definition is None:raise ValueError('Unknown monster experience template')
    reward=definition.get(level)
    if reward is None:raise ValueError('Monster experience level is not configured')
    if reward==(0,0) and not request.get('boss_kill') and not request.get('drop_tids'):return dict(changes=[],notices=[],replayed=False)
    raw=json.dumps([tid,level,world],separators=(',',':'))
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        ensure_receipts(db)
        old=db.execute('SELECT request_json,result_json FROM local_monster_exp_receipts WHERE account_uid=? AND receipt=?',(uid,receipt)).fetchone()
        if old:
            if old['request_json']!=raw:raise ValueError('Monster experience receipt mismatch')
            result=json.loads(old['result_json']);result['replayed']=True
        else:
            tx=InventoryTransaction(db,uid,1)
            has_currency = any(r['kind'] == 1 and r['tid'] in CURRENCY_BUFF_TYPES for r in drops)
            bonus = death_bonus(tx, receipt, death, has_currency=has_currency)
            rates = combined_rates(tx, dict(bonus['bonuses']) if bonus else {})
            changes,mastery=award_character(db,uid,earned(tx,reward[0],1,rates=rates))
            mastery+=award_proficiency(tx,earned(tx,reward[1],2,rates=rates),notice_type=0)
            tx.progress_capacity_dirty=bool(changes)
            if mastery:
                tx.effect_notices.append(award_mastery(db, uid, mastery))
            if tx.read('focus_goals')['FocusGoalInfoList']:
                from focus_rewards import monster_chances,settle as focus_settle
                drop_tids=request.get('drop_tids',[])
                if request.get('boss_kill'):
                    from monster_loot import boss_kill_rule
                    drop_tid,_,_=boss_kill_rule(tid,level)
                    drop_tids=[drop_tid] if drop_tid else []
                focus_settle(tx,monster_chances(drop_tids),{r['tid'] for r in drops if r['kind']==3})
            result=dict(changes=changes,notices=[(p,b.hex()) for p,b in tx.flush()],replayed=False)
            if bonus is not None:
                result['event_bonus'] = bonus
            db.execute('INSERT INTO local_monster_exp_receipts VALUES(?,?,?,?)',(uid,receipt,raw,json.dumps(result,separators=(',',':'))))
        result.pop('event_bonus', None)
        from mission_settlement import PROFICIENCY_EXP_PROCEDURE
        result['notices']=[(p,bytes.fromhex(b)) for p,b in result['notices']
                           if not result['replayed'] or p != PROFICIENCY_EXP_PROCEDURE]
        return result
