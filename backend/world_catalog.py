"""Build-bound world topology from complete client map and zone tables."""
from functools import lru_cache
import json
from pathlib import Path
from build_info import CATALOG_SHA256 as CLIENT_SHA256

@lru_cache(maxsize=1)
def catalog():
    from runtime_content import by_id
    maps=by_id('M1MapData');zones=by_id('M1MapBattleZoneData')
    return maps,zones

def initial_access(map_id):
    """Grant only zones whose sole native condition is opening this field.

    BattleZone prerequisites refer to completed zone objectives, not simply
    visiting/unlocking a zone. Their reward/mission settlement is separate.
    """
    maps,zones=catalog();m=maps[map_id]
    ids=[r['TemplateId'] for r in m['BattleZones'] if r and
         zones[r['TemplateId']]['BattleZoneOpenCondition']==[{'Type':2,'Params':[]}]]
    camps=[p['PointId'] for p in m['EntryPointInfos'] if
        p['UnlockType']==0 or (p['UnlockType']==1 and p['BattleZone'] and p['BattleZone']['TemplateId'] in ids)]
    return {'CampEntryPointId':[{'Id':name} for name in camps],'BattleZoneId':[{'Id':tid} for tid in ids]}
