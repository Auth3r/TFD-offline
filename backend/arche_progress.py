"""Cumulative saved Arche experience and level-local native wire values."""
from bisect import bisect_right
from functools import lru_cache

from runtime_content import by_id


@lru_cache(maxsize=1)
def rules():
    levels=by_id('M1EigenfactorLevelData')
    maximum=max(levels)
    if sorted(levels)!=list(range(1,maximum+1)):
        raise ValueError('Incomplete Arche level table')
    thresholds=tuple(int(levels[n]['TotalRequiredExpToNextLv']) for n in range(1,maximum))
    floors=(0,)+thresholds
    if any(int(levels[n]['RequiredExpToNextLv'])!=thresholds[n-1]-floors[n-1]
           or thresholds[n-1]<=floors[n-1] for n in range(1,maximum)):
        raise ValueError('Invalid Arche experience thresholds')
    return thresholds,floors


def normalize(saved):
    """Repair stale levels without discarding cumulative EXP or an imported level."""
    thresholds,floors=rules();maximum=len(floors)
    level=min(maximum,max(1,int(saved['Level'])))
    total=min(floors[-1],max(floors[level-1],int(saved['Exp'])))
    saved.update(Exp=total,Level=bisect_right(thresholds,total)+1)
    return saved


def level_exp(normalized):
    # The client displays progress within the current level. Saves contain cumulative EXP.
    _, floors = rules()
    level = normalized['Level']
    return 0 if level == len(floors) else normalized['Exp'] - floors[level - 1]


def wire_state(saved):
    value = normalize(dict(saved))
    value['Exp'] = level_exp(value)
    return value


def snapshot(tx):
    result = []
    for row in tx.read('eigenfactor_progress')['Infos']:
        normalize(row)
        result.append(dict(row, Exp=level_exp(row)))
    return result
