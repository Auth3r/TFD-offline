"""Exact-build selection mutations; verified against original native writers."""
ACCOUNT=[('AccountUid','i64')]
BOOL_RESULT=[('Notification','bool')]
CUSTOMIZE_RESULT=[('Notification','i32')]
CHARACTER_SKIN=[('LoadoutSlotIndex','i32'),('PlayerTid','raw32'),('CustomizeTid','raw32')]
CHARACTER_OPTION=[('LoadoutSlotIndex','i32'),('PlayerTid','raw32'),('VisiblePartsOff','bool')]
CHARACTER_LOADOUT=CHARACTER_SKIN[:2]
WEAPON_SKIN=[('WeaponTid','raw32'),('CustomizeTid','raw32')]
RING_SLOT=[('CustomizeTid','raw32'),('Page','i32'),('Slot','i32')]
ETC_SKIN=[('CustomizeType','u8'),('CustomizeTid','raw32')]

SWITCH_MUTATIONS={
    104:(ACCOUNT+[('EquipmentUid','i64'),('SlotIndex','i32')],BOOL_RESULT),
    106:(ACCOUNT+[('SlotIndex','i32')],BOOL_RESULT),
    107:(ACCOUNT+[('TemplateId','raw32')],BOOL_RESULT),
    **{p:(ACCOUNT+[('Request',schema)],CUSTOMIZE_RESULT) for p,schema in (
        (1550,CHARACTER_SKIN),(1552,CHARACTER_OPTION),(1553,CHARACTER_LOADOUT),
        (1554,WEAPON_SKIN),(1556,RING_SLOT),(1557,ETC_SKIN),
        (1559,CHARACTER_SKIN),(1560,RING_SLOT),(1561,ETC_SKIN))},
}
