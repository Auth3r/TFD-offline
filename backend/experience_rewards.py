"""Atomic offline XP settlement using this build's recovered quest/level rows.

Character EXP is within the current level (native callback 144427240), while
MaxLevel is historical progress. Mastery rank remains an explicit NPC action.
Main/side item and currency rewards share this transaction and native notices.
"""
from functools import lru_cache
from gameplay_catalog import quests,table
from wire_schemas import encode
from storage import selected_player

MASTERY_EXP_PROCEDURE=1201
MASTERY_EXP_NOTICE=[('AccountUid','i64'),('Level','raw32'),('Exp','i64')]
MAX_I64=(1<<63)-1

def notify_character_progress(service, account_uid, changes):
    """Deliver committed character state. A failed callback is recovered on login."""
    try:
        service.on_character_progress(account_uid, changes)
    except Exception as exc:
        service.progress_bridge_ready = False
        service.event('GameService', 'character_progress_sync_failed', error=str(exc))


class UnsupportedReward(ValueError):
    pass

@lru_cache(maxsize=1)
def levels():
    rows=table('character-level-catalog.json')
    if sorted(rows)!=list(range(1,len(rows)+1)):raise ValueError('Noncontiguous character levels')
    accumulated=0
    for level,row in rows.items():
        needed=int(row['RequiredExp']);accumulated+=needed
        if needed<0 or (needed==0)!=(level==len(rows)) or accumulated!=int(row['AccumulatedExp']):
            raise ValueError('Invalid native experience thresholds')
    return rows

def supported(tid):
    from inventory_transactions import supported_quest
    return supported_quest(quests()[tid])

def advance_character(row,amount):
    """Return the full native state and first-time level mastery contribution."""
    if type(amount) is not int or not 0<=amount<=MAX_I64:raise ValueError('Invalid EXP award')
    rows=levels();level=row['level'];exp=row['exp'];maximum=row['max_level'];reset=row['reset_count']
    if level not in rows or not 0<=maximum<=len(rows) or exp<0 or reset<0:
        raise ValueError('Invalid saved character progression')
    if (level<len(rows) and exp>=int(rows[level]['RequiredExp'])) or (level==len(rows) and exp!=0):
        raise ValueError('Saved EXP is outside the current level')
    mastery=0;historical=max(level,maximum);exp+=amount
    while level<len(rows) and exp>=int(rows[level]['RequiredExp']):
        exp-=int(rows[level]['RequiredExp']);level+=1
        if reset==0 and level>historical:mastery+=int(rows[level]['RewardMasteryExp'])
    if level==len(rows):exp=0
    return {'Uid':row['uid'],'Tid':row['template_id'],'Exp':exp,'Level':level,
            'MaxLevel':max(historical,level),'ResetCount':reset},mastery

def award_character(db, uid, amount):
    row = selected_player(db, uid)
    if row is None:raise UnsupportedReward('No selected character for experience')
    state,mastery=advance_character(row,amount)
    changes=[]
    if any(state[k]!=row[c] for k,c in (('Level','level'),('Exp','exp'),('MaxLevel','max_level'))):
        db.execute("UPDATE characters SET level=?,exp=?,max_level=?,revision=revision+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE uid=? AND account_uid=?",
            (state['Level'],state['Exp'],state['MaxLevel'],row['uid'],uid))
        changes.append(dict(state,AccountUid=uid,Revision=row['revision']+1))
    return changes,mastery


class MasteryOverflow(ValueError):
    pass


def award_mastery(db, account_uid, amount, *, saturate=False):
    """Credit one grant in the caller's transaction and return its native notice."""
    current = db.execute('SELECT level,exp FROM account_mastery WHERE account_uid=?',
                         (account_uid,)).fetchone()
    if current is None:
        raise ValueError('Missing account mastery')
    if type(amount) is not int or amount < 0:
        raise ValueError('Invalid mastery EXP award')
    total = current['exp'] + amount
    if saturate:
        total = min(total, MAX_I64)
    if not 0 <= total <= MAX_I64:
        raise MasteryOverflow('Mastery EXP overflow')
    db.execute('UPDATE account_mastery SET exp=?,revision=revision+1 WHERE account_uid=?',
               (total, account_uid))
    return MASTERY_EXP_PROCEDURE, encode(MASTERY_EXP_NOTICE, {
        'AccountUid': account_uid, 'Level': current['level'], 'Exp': total})


def settle(db,account_uid,tid,*,quest_snapshot=None):
    """Called only inside the quest completion transaction; never commits itself."""
    if not supported(tid):raise UnsupportedReward('Reward category is not implemented')
    from quest_catalog import REDUCED_BATTLEFIELDS
    from session_state import read, write
    record_payment = tid in REDUCED_BATTLEFIELDS
    if record_payment and read(db, account_uid, 'main-battlefield-reward', tid, False):
        return [], []
    q=quests()[tid];amount=int(q['RewardCharacterExp']);mastery_award=int(q['RewardMasteryExp'])
    if not 0<=amount<=MAX_I64 or not 0<=mastery_award<=MAX_I64:raise ValueError('Invalid quest reward')
    changes=[];notices=[]
    if amount:
        changes, first_level_mastery = award_character(db, account_uid, amount)
        mastery_award += first_level_mastery
    if mastery_award:
        notices.append(award_mastery(db, account_uid, mastery_award))
    from inventory_transactions import settle_items
    notices.extend(settle_items(db,account_uid,q,quest_snapshot=quest_snapshot))
    if record_payment:
        write(db, account_uid, 'main-battlefield-reward', tid, True)
    return changes,notices
