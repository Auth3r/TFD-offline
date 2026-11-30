"""Native first-character sets, recovered from the supported client's data table.

Only an authenticated ClientService 2006 request may apply one of these sets.
Opening a launcher profile never calls this module to create a character.
"""

CREATE_DEFAULT_PLAYER_SET = [('DefaultPlayerSetId', 'raw32')]
STARTER_WEAPONS = (211061001, 211081001, 211031001)
STARTER_SETS = {
    106100001: {'character_tid': 101000001, 'reactor_tid': 245001103},
    106100002: {'character_tid': 101000002, 'reactor_tid': 245001107},
    106100003: {'character_tid': 101000003, 'reactor_tid': 245001108},
}


def starter_inventory(default_set_id):
    spec = STARTER_SETS[default_set_id]
    items = [dict(Uid=1001+i, Tid=tid, CreateDate=0, Level=1, TagStatus=0,
                  WareHouseType=0, Quality=0)
             for i, tid in enumerate((*STARTER_WEAPONS, spec['reactor_tid']))]
    return {
        'Equipments': items,
        'WearingList': [dict(SocketIndex=slot, EquipmentUid=item['Uid'])
                        for slot, item in zip((0, 1, 2, 9), items)],
        'WeaponProficiencies': [dict(Tid=tid, Level=1, Exp=0, IsReset=False)
                                for tid in STARTER_WEAPONS],
    }
