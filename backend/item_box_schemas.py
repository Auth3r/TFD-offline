"""M1ItemInfoBox tagged union, native 144df7020, inventory notice 150.

The tag is a signed int32 varint, unlike M1ItemUidBox's byte discriminator.
The native union occupies 40 bytes, followed by its tag at offset 40.
"""
from inventory_schemas import EQUIPMENT
from world_progress_schemas import CURRENCY

CONSUMABLE=[('Uid','i64'),('Tid','raw32'),('Count','i64')]
COLLECTIBLE=[('Uid','i64'),('Tid','raw32')]
RECORD=[('Tid','raw32')]
RUNE=[('Uid','i64'),('Tid','raw32'),('Enchant','i32'),('EquipCount','i16'),('StackCount','i16'),('WareHouseType','u8')]
CHARACTER=[('Uid','i64'),('Tid','raw32'),('Exp','i64'),('Level','i32'),('MaxLevel','i32'),('ResetCount','i32')]
CUSTOMIZE=[('Tid','raw32'),('EvolutionIdx','i32'),('EvolutionComplete','i32'),('StackCount','i32')]
MEDAL=[('Tid','raw32'),('Level','i32'),('bPeriod','bool'),('RemainTimeSec','i32'),('ExpireTime','ticks')]
VEHICLE=[('Tid','raw32'),('Level','i16')]
TYPES={0:[],1:CURRENCY,2:EQUIPMENT,3:CONSUMABLE,4:RUNE,5:CHARACTER,6:CURRENCY,
       7:CUSTOMIZE,8:RECORD,9:RECORD,13:MEDAL,15:COLLECTIBLE,16:VEHICLE}
MATERIAL_INVENTORY=[('Consumables',('array',CONSUMABLE)),('Collectibles',('array',COLLECTIBLE)),('RecordInfos',('array',RECORD))]
COMBAT_POWER=[('PlayerId','raw32'),('Revision','i32'),('Value','i32')]

def pack(value,dictionary=None):
    from wire_schemas import encode
    from protocol import ProtocolError,signed
    if not isinstance(value,dict) or set(value)!={'Type','Value'} or value['Type'] not in TYPES:
        raise ProtocolError('Unknown inventory union tag')
    return signed(value['Type'])+encode(TYPES[value['Type']],value['Value'],dictionary)

def unpack(reader):
    from wire_schemas import decode
    from protocol import ProtocolError
    tag=reader.signed()
    if tag not in TYPES:raise ProtocolError('Unknown inventory union tag')
    return {'Type':tag,'Value':decode(TYPES[tag],reader)}

def notice_schema():
    from network_expansion_schemas import schema
    return schema('M1InventoryUpdateNoti')

def box(kind,value):return {'Box':{'Type':kind,'Value':dict(value)}}
