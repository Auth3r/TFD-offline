"""GameService 411: original rune-loadout snapshot serializers."""
RUNE_OWNER=[('Type','u8'),('TemplateId','i32')]
RUNE_EQUIP=[('SubClassType','u8'),('SocketIndex','u8'),('RuneUid','i64'),('RuneCost','i32')]
RUNE_SLOT_NAME=[('LoadoutSlotIndex','u8'),('Name','string')]
RUNE_SLOT=[('LoadoutSlotIndex','u8'),('Version','i32'),('RuneEquips',('array',RUNE_EQUIP))]
RUNE_SOCKET=[('SubClassType','u8'),('SocketIndex','u8'),('RuneSocketType','u8')]
RUNE_LOADOUT=[('AccountUid','i64'),('OwnerTid',RUNE_OWNER),('MaxCapacityBase','i32'),
 ('HasAdditionalCapacity','bool'),('LoadoutSlotNames',('array',RUNE_SLOT_NAME)),
 ('LoadoutSlots',('array',RUNE_SLOT)),('RuneSockets',('array',RUNE_SOCKET)),('bOpenTriggerSlot','bool')]
RUNE_BUNDLE=[('AccountUid','i64'),('Values',('array',RUNE_LOADOUT))]
RUNE_EQUIPPED_OWNER_REQ=[('AccountUid','i64'),('RuneUid',[('Type','u8'),('Uid','i64')])]
RUNE_EQUIPPED_OWNER_RES=[('OwnerList',('array',RUNE_OWNER))]
RUNE_LOADOUT_NOTICE=450


def loadout_notice(owner):
    from wire_schemas import encode
    return RUNE_LOADOUT_NOTICE, encode(RUNE_LOADOUT, loadout_notification(owner))


def loadout_notification(owner):
    """Full socket state for the native incremental cache updater (450).

    SQL stores occupied sockets only. Native 14416ddd0 updates only rows it
    receives: an omitted socket is NOT cleared. Zero-UID wire rows explicitly
    remove modules, including the last module and changes in other presets.
    """
    from copy import deepcopy
    value=deepcopy(owner)
    for slot in value['LoadoutSlots']:
        equipped={(r['SubClassType'],r['SocketIndex']):r for r in slot['RuneEquips']}
        slot['RuneEquips']=[equipped.get((s['SubClassType'],s['SocketIndex']),
            dict(SubClassType=s['SubClassType'],SocketIndex=s['SocketIndex'],RuneUid=0,RuneCost=0))
            for sub,index in dict.fromkeys((v['SubClassType'],v['SocketIndex']) for v in value['RuneSockets'])
            for s in [dict(SubClassType=sub,SocketIndex=index)]]
    return value


def validate_runes(account_uid,key,value):
    """Local snapshot invariants; not a claim of official equip/cost rules."""
    if key!='rune_loadouts':return
    if value['AccountUid']!=account_uid:raise ValueError('Rune bundle belongs to another account')
    def unique(rows,fields,label):
        keys=[tuple(row[k] for k in fields) for row in rows]
        if len(keys)!=len(set(keys)):raise ValueError('Duplicate '+label)
    def nonnegative(value,name):
        if value<0:raise ValueError(name+' must be nonnegative')
    unique([row['OwnerTid'] for row in value['Values']],('Type','TemplateId'),'rune owner')
    for row in value['Values']:
        if row['AccountUid']!=account_uid:raise ValueError('Rune loadout belongs to another account')
        if row['OwnerTid']['Type'] not in (2,5) or row['OwnerTid']['TemplateId']<=0:
            raise ValueError('Rune owner must be a weapon or character template')
        nonnegative(row['MaxCapacityBase'],'MaxCapacityBase')
        unique(row['LoadoutSlotNames'],('LoadoutSlotIndex',),'slot name')
        unique(row['LoadoutSlots'],('LoadoutSlotIndex',),'loadout slot')
        unique(row['RuneSockets'],('SubClassType','SocketIndex','RuneSocketType'),'rune socket type')
        if any(v['RuneSocketType'] not in range(1,7) for v in row['RuneSockets']):raise ValueError('Invalid rune socket type')
        for slot in row['LoadoutSlots']:
            nonnegative(slot['Version'],'Version')
            unique(slot['RuneEquips'],('SubClassType','SocketIndex'),'equipped socket')
            unique(slot['RuneEquips'],('RuneUid',),'equipped rune')
            for rune in slot['RuneEquips']:
                if rune['RuneUid']<=0:raise ValueError('RuneUid must be positive')
                # The signed native field encodes capacity grants as negatives.
                # The schema already enforces the int32 range.
