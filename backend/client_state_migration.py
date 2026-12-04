"""Explicit additive save migration for the November 17 client."""
from copy import deepcopy

def with_customization_defaults(value):
    """Add the legacy skin-options field without modifying the input tree."""
    if not isinstance(value, dict):
        raise ValueError('Invalid customization inventory')
    if 'CustomizeSkinOptions' in value:
        return value
    return dict(value, CustomizeSkinOptions=[])

def migrate(key,value,*,db=None,uid=None):
    out=deepcopy(value)
    if key=='inventory_slots':
        for row in out['DataList']:row.setdefault('ExpandCountByBattlePass',0)
    elif key == 'support_inventory':
        from support_items import select_first_fellow
        select_first_fellow(out)
    elif key == 'gear_growth':
        from gear_growth_schemas import consecutive_option_flags
        for row in out['RandomOptions']:
            # Older preset grants stored consecutive options with a zero mask.
            # A nonzero mask identifies the actual slots, including gaps.
            options = row['Options']
            if row['OptionIndexBitFlags'] == 0 and 0 < len(options) <= 15:
                row['OptionIndexBitFlags'] = consecutive_option_flags(options)
    elif key=='boost_effects':
        # Existing timed boosters retain their original expiry and multiplier.
        for row in out['DataList']:row.setdefault('RemainCount',0)
    elif key=='customize_inventory':return with_customization_defaults(out)
    elif key=='battle_pass_seasons':
        for row in out['Bundles']:
            old=row.pop('Premium',False)
            row.setdefault('PremiumGrade',int(bool(old)))
    elif key=='equipment_presets':
        def visit(obj):
            if isinstance(obj,dict):
                if 'VehiclePartsLoadoutIndex' in obj:obj.setdefault('GrapplingHookLoadoutIndex',0)
                for v in obj.values():visit(v)
            elif isinstance(obj,list):
                for v in obj:visit(v)
        visit(out)
    elif key=='season_info':
        legacy=set(out)=={'Level','Exp'}
        if legacy:
            if any(type(out[name]) is not int or out[name]<0 for name in ('Level','Exp')):
                raise ValueError('Invalid legacy season progress')
            if db is not None:
                from session_state import read,write
                if read(db,uid,'legacy-season-before-20261117',0,None) is None:
                    write(db,uid,'legacy-season-before-20261117',0,value)
            out.update(SeasonId=0,SeasonReinforceLoadoutBaseInfos=[])
        elif set(out)!={'SeasonId','Level','Exp','SeasonReinforceLoadoutBaseInfos'}:
            raise ValueError('Invalid season info layout')
        unassigned=legacy
        if not unassigned and db is not None and out['SeasonId']==0 and out['SeasonReinforceLoadoutBaseInfos']==[]:
            from session_state import read
            archived=read(db,uid,'legacy-season-before-20261117',0,None)
            unassigned=isinstance(archived,dict) and set(archived)=={'Level','Exp'}
        if unassigned:
            # The old singleton meant implicit current-season progress. Bind it
            # once without interpreting a missing ID as an expired season.
            # The archive also identifies a deferred binding after no active season.
            from instance_completion import season_at
            from network_expansion import ticks
            season=season_at(ticks())
            if season is not None:out['SeasonId']=season['TemplateId']
        old_layout=any('UnlockedSeasonReinforceList' in v or 'EquippedSeasonReinforceList' in v
            for b in out['SeasonReinforceLoadoutBaseInfos'] for v in b['SeasonReinforceLoadoutInfos'])
        if old_layout and db is not None:
            from session_state import read,write
            if read(db,uid,'legacy-season-before-20261117',out['SeasonId'],None) is None:
                write(db,uid,'legacy-season-before-20261117',out['SeasonId'],value)
        for b in out['SeasonReinforceLoadoutBaseInfos']:
            for v in b['SeasonReinforceLoadoutInfos']:
                # The old columns do not identify nodes on the replacement board.
                # Retain the old assignment in the archive; preserve level and names.
                v.pop('UnlockedSeasonReinforceList',None)
                v.pop('EquippedSeasonReinforceList',None)
                v.setdefault('EquippedNodeList',[])
    return out
