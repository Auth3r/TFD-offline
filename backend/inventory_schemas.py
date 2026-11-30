"""Recovered equipment and initialization fields for this exact client build."""
EQUIPMENT = [('Uid','i64'),('Tid','raw32'),('CreateDate','i32'),('Level','i32'),
             ('TagStatus','u8'),('WareHouseType','u8'),('Quality','i32')]
WEARING = [('SocketIndex','i32'),('EquipmentUid','i64')]
WEAPON_PROFICIENCY = [('Tid','raw32'),('Level','i32'),('Exp','i64'),('IsReset','bool')]
EQUIPMENT_INVENTORY = [('Equipments',('array',EQUIPMENT)),('WearingList',('array',WEARING)),
                       ('WeaponProficiencies',('array',WEAPON_PROFICIENCY))]
INITIALIZATION_DATA = [('AccountUid','i64'),('ItemType','u8'),('TemplateId','i32'),('Count','i32')]
INITIALIZATION_BUNDLE = [('InitializationDataList',('array',INITIALIZATION_DATA))]
INITIALIZATION_REQUEST = [('AccountUid','i64'),('ItemType','u8')]
ITEM_TYPES = frozenset(range(11)) | {12,13,15,16}
EQUIPMENT_SLOTS = frozenset((0,1,2,9,10,11,12,13,20,21,90,91))


def validate_inventory(account_uid,key,value):
    def unique(rows,fields):
        values=[tuple(row[f] for f in fields) for row in rows]
        if len(values)!=len(set(values)):raise ValueError('Duplicate inventory identifier')
    if key=='item_initialization':
        rows=value['InitializationDataList'];unique(rows,('ItemType','TemplateId'))
        for row in rows:
            if row['AccountUid']!=account_uid:raise ValueError('Initialization entry belongs to another account')
            if row['ItemType'] not in ITEM_TYPES or row['TemplateId']<=0 or row['Count']<0:
                raise ValueError('Invalid initialization entry')
    elif key=='equipment_inventory':
        items=value['Equipments'];wear=value['WearingList'];profs=value['WeaponProficiencies']
        unique(items,('Uid',));unique(wear,('SocketIndex',));unique(wear,('EquipmentUid',));unique(profs,('Tid',))
        by_uid={row['Uid']:row for row in items}
        for row in items:
            if (row['Uid']<=0 or row['Tid']<=0 or row['CreateDate']<0 or row['Level']<=0
                or row['Quality']<0 or row['TagStatus'] not in range(10) or row['WareHouseType'] not in (0,1,2)):
                raise ValueError('Invalid equipment entry')
        for row in wear:
            if row['SocketIndex'] not in EQUIPMENT_SLOTS or row['EquipmentUid'] not in by_uid:
                raise ValueError('Equipment slot must reference an owned item')
            if by_uid[row['EquipmentUid']]['WareHouseType']!=0:raise ValueError('Stored equipment cannot be worn')
        for row in profs:
            if row['Tid']<=0 or row['Level']<0 or row['Exp']<0:raise ValueError('Invalid weapon proficiency')
