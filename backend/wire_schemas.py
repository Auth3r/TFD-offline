"""Explicit wire layouts traced in native serializers; not UHT memory layouts.

Raw enum bytes differ from int32 enum varints. Unnamed nested fields retain
their native offsets until their semantics are established.
"""
from copy import deepcopy
import math
import struct
from protocol import ProtocolError, Reader, signed, string, object_id
from inventory_schemas import EQUIPMENT, WEARING, WEAPON_PROFICIENCY
from gear_growth_schemas import PERK,REACTOR,RANDOM_OPTIONS,T4_ADDITIONAL
from support_schemas import RUNE_GROUP,RUNE_ADDITIONAL,FELLOW,VEHICLE,VEHICLE_OPTION,VEHICLE_PARTS,SELECTED_RUNE_SLOT
from support_schemas import TRIGGER_INFO,ANCESTOR_INFO,ANCESTOR_OPTIONS
from support_schemas import VEHICLE_PARTS_773919, VEHICLE_PART
from item_box_schemas import CONSUMABLE,COLLECTIBLE,RECORD,COMBAT_POWER,MEDAL
from lobby_schemas import SKIN_SIMPLE,CUSTOMIZE_OPTION_SIMPLE,CHARACTER_PAINT_SIMPLE,WEARING_SIMPLE,FELLOW_SIMPLE,VEHICLE_SIMPLE

REGION = [('name', 'string'), ('latency', 'float')]
CROSS_PLAY = [('PCEnabled', 'bool'), ('PSEnabled', 'bool'),
              ('XboxEnabled', 'bool'), ('XboxValue08', 'i32'), ('XboxValue0C', 'i32')]
PARTICIPATE = [('ParticipateUserName', 'string'), ('ServerIndex', 'i32'),
               ('ServerVersion', 'string')]
CHECKSUM = [('ChecksumClientService', 'string'), ('ChecksumGameService', 'string'),
            ('ChecksumDediService', 'string')]
LOGIN_REQUEST = [
    ('name', 'string'), ('ExternalLinkerType', 'u8'), ('ExternalLinkerData', 'string'),
    ('CountryName', 'string'), ('SignCountry', 'string'), ('DeviceName', 'string'),
    ('OsType', 'i32'), ('OsName', 'string'), ('OsLanguage', 'string'), ('Locale', 'u8'),
    ('LoginPlatformId', 'string'), ('LoginPlatformUid', 'i64'), ('LoginPlatform', 'u8'),
    ('RegionLatencyInfos', ('array', REGION)), ('CrossPlayOptionData', CROSS_PLAY),
    ('ParticipateInfo', PARTICIPATE), ('Boosting', 'bool'), ('Revision', 'i32'),
    ('IsCreator', 'bool'), ('Checksum', CHECKSUM), ('XBoxAdditionalInfo', 'i32'),
]
HANDSHAKE = [('Signature', 'string'), ('Value', 'i32')]
# 1443c3500 passes Request_LoginToGameServer +0x10 (Token) and
# +0x38 (AccountLinkInfo), not LoginId. Confirmed by original flow probe 19.
CLIENT_LOGIN = [('Token', 'string'), ('AccountLinkInfo', 'string')]
# ClientService 1110 -> asynchronous notice 1120. Original serializers
# 144dcd160 and 144dcd700; 1120 is a delegate broadcast, not an RPC callback.
from world_progress_schemas import MAP_SUB_DATA,CURRENCY,UNLOCKED_FIELD
DEDI_OID = [('Value','i64'),('ExtraInfo','string')]
JOIN_DEDICATED = [('MapTemplateId','raw32'),('MapSubData',MAP_SUB_DATA),
                  ('CheckUnlock','bool'),('PrivateField','bool'),
                  ('Modifiers',('array',[('Id','raw32')]))]
DEDICATED_SERVER_INFO = [
    ('IpAddr','string'),('Port','i32'),('NetworkVersion','i64'),('MapName','string'),
    ('Oid',DEDI_OID),('MwIndex','i32'),('MapTemplateId','raw32'),('MapSubData',MAP_SUB_DATA),
    ('Private','bool'),('Standalone','bool'),('Checksum',CHECKSUM),
]
JOIN_DEDICATED_RESULT = [('Reason','i32'),('SelectedDedicatedServerInfo',DEDICATED_SERVER_INFO),
                         ('ForcedOverWrite','bool'),('MovePosition','bool')]
# Private-world initialization: 1400; native 144dc6260 -> 144dcd860 ->
# 144dcfa00. Character/equipment/proficiency entries are implemented here.
CHARACTER_FULL = [('Uid','i64'),('Tid','raw32'),('Exp','i64'),('Level','i32'),
                  ('MaxLevel','i32'),('ResetCount','i32')]
INVENTORY_COLLECTIONS = (
    'Equipments','Consumables','Collectibles','Runes','RuneAdditionalInfos',
    'TriggerRuneOptionInfos','AncestorRuneInfos','AncestorRuneOptionInfos',
    'Characters','Currencies','WeaponProficiencies','RandomOptions','T4AdditionalInfo',
    'Perks','ReactorInfos','TitleInfos','MedalInfos','RecordInfos','FellowInfos',
    'CoreOpens','CoreOptions','Vehicles','VehicleRandomOptions','ExpirationItemInfoList',
    'VehiclePartsInfos','BindItemList',
)
_INVENTORY_ROWS = {'Currencies':CURRENCY,'Characters':CHARACTER_FULL,'Equipments':EQUIPMENT,'WeaponProficiencies':WEAPON_PROFICIENCY,
                   'Perks':PERK,'ReactorInfos':REACTOR,'RandomOptions':RANDOM_OPTIONS,'T4AdditionalInfo':T4_ADDITIONAL,
                   'Runes':RUNE_GROUP,'RuneAdditionalInfos':RUNE_ADDITIONAL,'FellowInfos':FELLOW,'Vehicles':VEHICLE,
                   'VehicleRandomOptions':VEHICLE_OPTION,'VehiclePartsInfos':VEHICLE_PARTS,
                   'TriggerRuneOptionInfos':TRIGGER_INFO,'AncestorRuneInfos':ANCESTOR_INFO,'AncestorRuneOptionInfos':ANCESTOR_OPTIONS,
                   'Consumables':CONSUMABLE,'Collectibles':COLLECTIBLE,'RecordInfos':RECORD,'MedalInfos':MEDAL,
                   'CoreOpens':[('Id','raw32')],'CoreOptions':RANDOM_OPTIONS,
                   'TitleInfos':[('Tid','raw32')]}
INVENTORY = [(name,('array',_INVENTORY_ROWS[name]) if name in _INVENTORY_ROWS else 'empty_array')
             for name in INVENTORY_COLLECTIONS]
QUEST_FLAGS = [('GroupIndex','i32'),('CompleteFlags',('array',[('Value','u8')]))]
# Current-client account extension, captured on 2026-11-17.
GRAPPLING_PART=[('Tid','raw32'),('Slot','u8'),('PartsId','raw32')]
GRAPPLING_INFO=[('Level','i32'),('MaxLoadoutSlotCount','i32'),('BuyLoadoutSlotCount','u8'),('SelectedLoadoutIndex','u8')]
GRAPPLING_LOADOUT=[('LoadoutIndex','u8'),('LoadoutName','string'),('SelectedTid','raw32'),('Parts',('array',GRAPPLING_PART))]
GRAPPLING_INVENTORY=[('GrapplingHookInfo',GRAPPLING_INFO),('GrapplingHookPartsInfos',('array',GRAPPLING_LOADOUT))]
ACCOUNT_FULL = [
    ('AccountUid','i64'),('Name','string'),('MasteryLevel','i32'),('MasteryExp','i64'),
    ('Inventory',INVENTORY),('WearingList',('array',WEARING)),('UnlockedFields',('array',UNLOCKED_FIELD)),
    ('VoidBattleClearCounts',('array',[('Tid','raw32'),('ClearCount','i32')])),
    ('InstanceDungeonClearCounts',('array',[('Tid','raw32'),('ClearCount','i32')])),
    ('SelectedCharacterUid','i64'),('SelectedFellowTid','i32'),('SelectedVehicleTid','i32'),
    ('LastMapTemplateId','raw32'),('LastBattleZoneId','raw32'),('LastMaxWeaponLevel','i32'),
    ('LoginPlatformId','string'),('LoginPlatformUid','i64'),('LoginPlatformType','u8'),
    ('UnequipPeriodMedal','bool'),('EquippedNameCardTid','raw32'),('EquippedMedalTid','raw32'),
    ('EquippedMedalLevel','i32'),('Npsn','i64'),('CountryName','string'),('DeviceName','string'),
    ('OsType','string'),('OsName','string'),('TeamAssignmentID','string'),('IsCreator','bool'),
    ('IsInstantAccount','bool'),('InstantAccountReason','i32'),
    ('EigenfactorInfos',('array',[('PlayerGroupId','i32'),('Exp','i64'),('Level','i32')])),
    ('PeriodRewardInfo',('array',[('PoolDataTid',[('Id','raw32')]),('RewardCount','i32')])),
    ('SelectedLoadoutInfo',('array',SELECTED_RUNE_SLOT)),
    ('EventPromotionInfos',('array',[('TemplateId',[('Id','raw32')]),('Count','i32')])),('CompletedQuestFlags',('array',QUEST_FLAGS)),
    ('VoidVaultCeilingInfos',('array',[('TemplateId',[('Id','raw32')]),('OpenCnt','i32')])),('CombatPowerInfos',('array',COMBAT_POWER)),
    ('WeaponStandardQuality',[('Exp','i64'),('Level','i32')]),
    ('PenaltyInfo',[('PenaltyCount','i32'),('PenaltyRemainTimeSec','i32'),('NextResetRemainTimeSec','i32')]),
    ('GrapplingHook',GRAPPLING_INVENTORY),
]
PRIVATE_WORLD_RESPONSE = [('Result','bool'),('ServiceId','string'),('RegionId','string'),
                          ('ServerTimeSync','ticks'),('CheatTime','ticks'),('Account',ACCOUNT_FULL)]
# Target wire shape is separate from the canonical old storage shape. In
# particular, encode still rejects missing Native18Groups on nonempty rows.
INVENTORY_773919=[(name,('array',VEHICLE_PARTS_773919)) if name=='VehiclePartsInfos' else (name,kind)
                 for name,kind in INVENTORY]
ACCOUNT_FULL_773919=[(name,INVENTORY_773919) if name=='Inventory' else (name,kind)
                    for name,kind in ACCOUNT_FULL]
PRIVATE_WORLD_RESPONSE_773919=[(name,ACCOUNT_FULL_773919) if name=='Account' else (name,kind)
                             for name,kind in PRIVATE_WORLD_RESPONSE]
# Dedicated782063 layout, built from the canonical storage view and the actual
# paired1400/Account/Inventory/Vehicle serializers. Never alias the773919 graph.
VEHICLE_PARTS_GROUP_782063=[('Native00','u8'),('Native08','string'),
                         ('Native18Parts',('array',deepcopy(VEHICLE_PART)))]
VEHICLE_PARTS_782063=deepcopy(VEHICLE_PARTS)+[('Native18Groups',('array',VEHICLE_PARTS_GROUP_782063))]
INVENTORY_782063=[(name,('array',VEHICLE_PARTS_782063) if name=='VehiclePartsInfos' else deepcopy(kind))
                 for name,kind in INVENTORY]
ACCOUNT_FULL_782063=[(name,INVENTORY_782063 if name=='Inventory' else deepcopy(kind))
                    for name,kind in ACCOUNT_FULL]
PRIVATE_WORLD_RESPONSE_782063=[(name,ACCOUNT_FULL_782063 if name=='Account' else deepcopy(kind))
                             for name,kind in PRIVATE_WORLD_RESPONSE]
PRIVATE_WORLD_782063_CLIENT_SHA256='afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919'
PRIVATE_WORLD_785335_CLIENT_SHA256='f1a9fa4b17c133f404cbaffa8f9499e343104472e08186ede3aa023e27509b43'
PRIVATE_WORLD_RESPONSE_785335=deepcopy(PRIVATE_WORLD_RESPONSE_782063)
PRIVATE_WORLD_786341_CLIENT_SHA256='efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9'
PRIVATE_WORLD_RESPONSE_786341=deepcopy(PRIVATE_WORLD_RESPONSE_782063)
PRIVATE_WORLD_770349_CLIENT_SHA256='a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316'
PRIVATE_WORLD_773919_CLIENT_SHA256='59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896'


def private_world_response_schema(*, protocol_revision=770349, client_sha256=None):
    """Select only the pinned client layout; old callers retain their default."""
    if type(protocol_revision) is not int:
        raise ProtocolError('unsupported private-world client profile')
    fingerprint=client_sha256.lower() if isinstance(client_sha256,str) else client_sha256
    if protocol_revision==770349 and fingerprint in (None,PRIVATE_WORLD_770349_CLIENT_SHA256):
        return PRIVATE_WORLD_RESPONSE
    if protocol_revision==773919 and fingerprint==PRIVATE_WORLD_773919_CLIENT_SHA256:
        return PRIVATE_WORLD_RESPONSE_773919
    if protocol_revision==782063 and fingerprint==PRIVATE_WORLD_782063_CLIENT_SHA256:
        return PRIVATE_WORLD_RESPONSE_782063
    if protocol_revision==785335 and fingerprint==PRIVATE_WORLD_785335_CLIENT_SHA256:
        return PRIVATE_WORLD_RESPONSE_785335
    if protocol_revision==786341 and fingerprint==PRIVATE_WORLD_786341_CLIENT_SHA256:
        return PRIVATE_WORLD_RESPONSE_786341
    raise ProtocolError('unsupported private-world client profile')


# GameService is nested under ClientService 20000. These identifiers are
# independent of the DedicatedServerService identifier namespace.
GAME_ACCOUNT_REQUEST = [('AccountUid','i64')]
INVENTORY_SLOT_REQUEST = GAME_ACCOUNT_REQUEST+[('InventoryType','u8')]
INVENTORY_SLOTS = [('DataList',('array',[
    ('AccountUid','i64'),('InventoryType','u8'),('MaxCount','i32'),('ExpandSlotItem','bool'),('ExpandCountByBattlePass','i32')]))]
BOOST_EFFECTS = [('DataList',('array',[
    ('AccountUid','i64'),('BuffType','u8'),('BoostGroupId','i64'),('BoostValue','i32'),
    ('EndTime','ticks'),('newBoostItemTid','raw32'),('RemainCount','i32')]))]
TITLE_INVENTORY = [('Reason','i32'),('GainTitles',('array',[('Id','raw32')])),
                   ('PrefixTitle','raw32'),('SuffixTitle','raw32')]
CHARACTER_SIMPLE = [
    ('Uid','i64'), ('CharacterTid','raw32'), ('Level','i32'), ('MaxLevel','i32'),
    ('EigenFactorLevel','i32'), ('Favorites','bool'), ('SelectedLoadoutSlotIndex','i32'),
    ('Customizes',('array',SKIN_SIMPLE)), ('CustomizeOptions',('array',CUSTOMIZE_OPTION_SIMPLE)), ('Paints',('array',CHARACTER_PAINT_SIMPLE)),
]
# ClientService 1010/1011 and 1012/1013. Native serializers 144dcb860/144dcb9f0.
JUNK_ITEM_FILTER = [
    ('HasSavedJunkFilter','bool'),
    ('KeyValues',('array',[('Key1','u8'),('Key2','i16'),('Value','string')])),
]
JUNK_ANCESTOR_FILTER = [
    ('HasSavedJunkFilter','bool'),
    ('KeyValues',('array',[('PlayerGroupId','raw32'),('JunkFilterOption','u8'),('StatType','i16'),('Value','string')])),
]
# 3451/3452 responses; features are serialized by 144dcca80.
OPTION_PRESET = [('LoadoutIndex','i32'),('PrologueFinished','bool'),
                 ('FeatureList',('array',[('Type','i32'),('Value','string')]))]
ACCOUNT_SIMPLE = [
    ('Uid','i64'), ('Name','string'), ('LoginPlatformId','string'), ('LoginPlatformUid','i64'),
    ('LoginPlatformType','u8'), ('UnequipPeriodMedal','bool'), ('EquippedMedalTid','raw32'),
    ('EquippedMedalLevel','i32'), ('WearingList',('array',WEARING_SIMPLE)), ('CombatPower','i64'),
    ('CreatedTime','ticks'), ('PlayTime','i64'), ('CharacterList',('array',CHARACTER_SIMPLE)),
    ('SelectedCharacter','i64'), ('MasteryRankLevel','i64'), ('MasteryRankExp','i64'),
    ('Region','string'), ('LastMapTemplateId','raw32'), ('LastBattleZoneId','raw32'),
    ('LastPlayFieldDifficulty',[('Value00','i16'),('Value02','i16'),('Value04','i16'),('Value06','i16')]),
    ('CityStartLocationString','string'), ('EquippedNameCardTid','raw32'),
    ('CustomizeList',('array',[('Id','raw32')])), ('SelectedFellow','raw32'), ('FellowList',('array',FELLOW_SIMPLE)),
    ('SelectedVehicle','raw32'), ('VehicleList',('array',VEHICLE_SIMPLE)), ('CompletedQuestFlags',('array',QUEST_FLAGS)),
]


def defaults(schema):
    out = {}
    for name, kind in schema:
        if isinstance(kind, list): value = defaults(kind)
        elif isinstance(kind, tuple): value = []
        elif kind == 'string': value = ''
        elif kind == 'empty_array': value = []
        elif kind == 'bool': value = False
        elif kind == 'item_box': value = {'Type':0,'Value':{}}
        elif kind == 'float': value = 0.0
        else: value = 0
        out[name] = value
    return out


def encode(schema, obj, dictionary=None, *, context='$'):
    if not isinstance(obj, dict) or set(obj) != {name for name, _ in schema}:
        expected={name for name,_ in schema}
        missing=sorted(expected-set(obj)) if isinstance(obj,dict) else sorted(expected)
        extra=len(set(obj)-expected) if isinstance(obj,dict) else 0
        # Log schema-owned field names only, never unknown keys or values.
        raise ProtocolError(f'wire object has missing or unexpected fields at {context}: '
                            f'missing={missing}; unexpected_count={extra}; object={isinstance(obj,dict)}')
    parts = []
    for name, kind in schema:
        v = obj[name]
        if isinstance(kind, list): parts.append(encode(kind, v, dictionary, context=f'{context}.{name}'))
        elif isinstance(kind, tuple):
            if not isinstance(v, list) or len(v) > (kind[2] if len(kind)>2 else 4096):
                raise ProtocolError('array count exceeds local limit')
            parts.append(signed(len(v)))
            parts.extend(encode(kind[1], item, dictionary, context=f'{context}.{name}[{i}]') for i,item in enumerate(v))
        elif kind == 'string': parts.append(string(v))
        elif kind == 'empty_array':
            if v != []: raise ProtocolError(f'{name}: nonempty entries not implemented')
            parts.append(signed(0))
        elif kind == 'raw32':
            if type(v) is not int or not -(1<<31) <= v < (1<<31): raise ProtocolError('raw32 range')
            parts.append(struct.pack('<i',v))
        elif kind == 'bool':
            if type(v) is not bool: raise ProtocolError('expected boolean')
            parts.append(bytes([v]))
        elif kind == 'u8':
            if type(v) is not int or not 0 <= v <= 255: raise ProtocolError('byte range')
            parts.append(bytes([v]))
        elif kind == 's8':
            if type(v) is not int or not -128 <= v <= 127: raise ProtocolError('signed byte range')
            parts.append(struct.pack('<b',v))
        elif kind == 'float':
            if type(v) not in (float, int) or not math.isfinite(v):
                raise ProtocolError('expected finite float')
            try: parts.append(struct.pack('<f', v))
            except (OverflowError, struct.error) as exc: raise ProtocolError('float range') from exc
        elif kind == 'i64': parts.append(object_id(v,dictionary))
        elif kind == 'item_box':
            from item_box_schemas import pack
            parts.append(pack(v,dictionary))
        elif kind == 'ticks': parts.append(signed(v,64))
        elif kind.startswith('i'): parts.append(signed(v, int(kind[1:])))
        else: raise ProtocolError('unknown schema primitive')
    return b''.join(parts)


def decode(schema, reader):
    out = {}
    for name, kind in schema:
        if isinstance(kind, list): value = decode(kind, reader)
        elif isinstance(kind, tuple):
            count = reader.signed()
            if not 0 <= count <= (kind[2] if len(kind)>2 else 4096): raise ProtocolError('array count exceeds local limit')
            value = [decode(kind[1], reader) for _ in range(count)]
        elif kind == 'string': value = reader.string()
        elif kind == 'empty_array':
            if reader.signed() != 0: raise ProtocolError(f'{name}: nonempty entries not implemented')
            value = []
        elif kind == 'raw32': value = struct.unpack('<i',reader.take(4))[0]
        elif kind == 'bool': value = reader.boolean()
        elif kind == 'u8': value = reader.take(1)[0]
        elif kind == 's8': value = struct.unpack('<b',reader.take(1))[0]
        elif kind == 'float':
            value = struct.unpack('<f', reader.take(4))[0]
            if not math.isfinite(value): raise ProtocolError('nonfinite float')
        elif kind == 'i64': value = reader.object_id()
        elif kind == 'item_box':
            from item_box_schemas import unpack
            value=unpack(reader)
        elif kind == 'ticks': value = reader.signed(64)
        elif kind.startswith('i'): value = reader.signed(int(kind[1:]))
        else: raise ProtocolError('unknown schema primitive')
        out[name] = value
    return out


def parse(schema, body):
    reader = body if isinstance(body, Reader) else Reader(body)
    out = decode(schema, reader)
    reader.finish()
    return out


def account_snapshot(account, characters, selected_character=0, mastery=None, *, cosmetics=None, equipment=None, support=None, eigenfactor=None, city_start=''):
    """Character-selection snapshot using this account's saved display choices."""
    obj=defaults(ACCOUNT_SIMPLE)
    if selected_character and selected_character not in {row['Uid'] for row in characters}:
        raise ProtocolError('selected character is not in the account snapshot')
    obj.update(Uid=account['AccountUid'],Name=account['Name'],SelectedCharacter=selected_character)
    obj['CityStartLocationString']=city_start
    if mastery is not None:
        obj.update(MasteryRankLevel=mastery['Level'],MasteryRankExp=mastery['Exp'])
    from arche_progress import wire_state as arche_wire_state
    levels={v['PlayerGroupId']:arche_wire_state(v)['Level'] for v in (eigenfactor or {}).get('Infos',[])}
    if levels:
        from runtime_content import by_id
        players=by_id('M1PlayerData')
    for row in characters:
        char=defaults(CHARACTER_SIMPLE)
        char.update(Uid=row['Uid'],CharacterTid=row['Tid']['Id'],Level=row['Level'],MaxLevel=row['MaxLevel'])
        char['Favorites']=bool(row.get('State',{}).get('Favorites',False))
        if levels and row['Tid']['Id'] in players:
            char['EigenFactorLevel']=levels.get(players[row['Tid']['Id']]['Group']['TemplateId'],0)
        obj['CharacterList'].append(char)
    if cosmetics is not None:
        from lobby_appearance import populate
        populate(obj,cosmetics,equipment or {},support or {})
    return obj


def private_world_snapshot(account, characters, selected_character, map_template_id, ticks, equipment=None, mastery=None):
    """SQL character and equipment data for 1400; remaining lists explicit."""
    if selected_character not in {row['Uid'] for row in characters}:
        raise ProtocolError('private world requires an owned selected character')
    result=defaults(PRIVATE_WORLD_RESPONSE)
    result.update(Result=True,ServiceId='local',RegionId='local',ServerTimeSync=ticks)
    obj=result['Account']
    obj.update(AccountUid=account['AccountUid'],Name=account['Name'],
               SelectedCharacterUid=selected_character,LastMapTemplateId=map_template_id)
    if mastery is not None:
        obj.update(MasteryLevel=mastery['Level'],MasteryExp=mastery['Exp'])
    for row in characters:
        value={name:row[name] for name,_ in CHARACTER_FULL if name!='Tid'}
        value['Tid']=row['Tid']['Id']
        obj['Inventory']['Characters'].append(value)
    if equipment is not None:
        import copy
        from inventory_schemas import validate_inventory
        validate_inventory(account['AccountUid'],'equipment_inventory',equipment)
        for key in ('Equipments','WeaponProficiencies'):obj['Inventory'][key]=copy.deepcopy(equipment[key])
        obj['WearingList']=copy.deepcopy(equipment['WearingList'])
    return result
