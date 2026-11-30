"""Compact exact-client rules for the local recommendation preview."""


def bridge_rules():
    from support_items import catalog
    spec = catalog()[0]
    return {
        'cost': spec['rune_rules'],
        'weapons': {tid: [r['RuneClassType'], r['WeaponClassType']] for tid, r in spec['weapons'].items()},
        'modules': {tid: dict(sub=r['SubClass'], kind=r['Kind'], tier=r['Tier'], rune_class=r['Class'], players=r['Players'],
            limited_class=r['LimitedClass'], socket=r['Socket'], group=r['Group'],
            levels={str(lv['Level']): [lv['Cost'], lv['Capacity'], lv['Mastery']]
                    for lv in r['Levels']}) for tid, r in spec['runes'].items()},
    }
