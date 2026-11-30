"""Account-wide T4 acquisition progress and native notification 304.

Rewards own the SQL transaction: experience is committed with the new item.
Transfers, option changes, login snapshots and receipt replay do not grant EXP.
"""
from bisect import bisect_right
from functools import lru_cache

from interaction_inventory import singleton
from runtime_content import rows,by_id
from wire_schemas import encode

# Current client dispatcher 144df0901 -> 144df7070 -> delegate +0x1c0.
# M1T4WeaponStandardQualityAddNoti contains absolute progress, not an EXP delta.
QUALITY_NOTICE_ID=304
QUALITY_NOTICE=[('AccountUid','i64'),('Exp','i64'),('Level','i32')]


@lru_cache(maxsize=1)
def rules():
    levels=sorted(rows('M1T4WeaponStandardQualityData'),key=lambda r:r['StandardQuality'])
    maximum=len(levels)
    if not levels or [r['StandardQuality'] for r in levels]!=list(range(1,maximum+1)):
        raise ValueError('Incomplete standard-quality level table')
    thresholds=tuple(int(r['TotalRequiredExpToNextLv']) for r in levels)
    gain=int(singleton('M1T4WeaponStandardQualityMiscData')['StandardQualityExp'])
    if thresholds[0]<=0 or any(a>=b for a,b in zip(thresholds,thresholds[1:])) or gain<=0:
        raise ValueError('Invalid standard-quality experience rules')
    return thresholds,gain


def standard_level(tx):
    thresholds,_=rules()
    state=tx.read('gear_growth')['WeaponStandardQuality']
    # Never lower an imported/GM floor just because its EXP was not populated.
    level=max(int(state['Level']),bisect_right(thresholds,max(0,int(state['Exp'])))+1)
    return min(len(thresholds),max(1,level))


def wire_state(state):
    """SQL keeps cumulative EXP; the client widget consumes EXP within Level."""
    thresholds,_=rules()
    level=min(len(thresholds),max(1,int(state['Level']),bisect_right(thresholds,max(0,int(state['Exp'])))+1))
    floor=thresholds[level-2] if level>1 else 0
    return dict(Level=level,Exp=0 if level==len(thresholds) else max(0,int(state['Exp'])-floor))


def acquired(tx,tid):
    weapon=by_id('M1WeaponData').get(tid)
    if not weapon or not weapon['T4DetailData']:return
    thresholds,gain=rules()
    state=tx.read('gear_growth')['WeaponStandardQuality']
    level=standard_level(tx)
    minimum=thresholds[level-2] if level>1 else 0
    exp=min(thresholds[-1],max(minimum,int(state['Exp']),0)+gain)
    updated=dict(Exp=exp,Level=min(len(thresholds),bisect_right(thresholds,exp)+1))
    if state==updated:return
    state.update(updated)
    # One final absolute-state notification per transaction, even for bulk boxes.
    notice=(QUALITY_NOTICE_ID,encode(QUALITY_NOTICE,dict(AccountUid=tx.uid,**wire_state(state))))
    tx.effect_notices[:]=[v for v in tx.effect_notices if v[0]!=QUALITY_NOTICE_ID]
    tx.effect_notices.append(notice)
