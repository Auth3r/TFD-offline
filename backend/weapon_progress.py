"""Account-scoped highest obtained weapon level for native level transmission."""
from functools import lru_cache
from runtime_content import by_id
from session_state import read,write

FEATURE='highest-obtained-weapon-level'


@lru_cache(maxsize=1)
def weapon_levels():
    # Reactors/components must not increase the weapon transmission ceiling.
    return {tid:frozenset(v['Level'] for v in data['Lv'])
            for tid,data in by_id('M1EquipmentData').items()
            if data['CategoryType'] in (1,2)}


def highest_weapon_level(tx):
    """Observe current and pre-transaction weapons, including the warehouse.

    Keeping the original inventory preserves the record when its highest
    weapon is consumed or dismantled. Writes share the caller's transaction,
    so rejected crafting/reward requests cannot raise the saved ceiling.
    Old saves start with their surviving weapons; no level is invented.
    """
    current=tx.read('equipment_inventory')
    old=tx.original.get('equipment_inventory',{})
    levels=weapon_levels()
    saved=read(tx.db,tx.uid,FEATURE,0,0)
    if type(saved) is not int or saved<0:
        raise ValueError('Invalid highest obtained weapon level')
    observed=max((item['Level'] for inventory in (old,current)
                  for item in inventory.get('Equipments',[])
                  if type(item.get('Level')) is int
                  and item['Level'] in levels.get(item.get('Tid'),())),default=0)
    highest=max(saved,observed)
    if highest!=saved:write(tx.db,tx.uid,FEATURE,0,highest)
    return highest
