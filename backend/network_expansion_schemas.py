"""Explicit expansion schemas; verified against the pinned native serializers.

The captured descriptors provide memory layouts. Only procedures listed here
are eligible; adding a descriptor does not register a server handler.
"""
from captured_schemas import field_decoder, load_contract
from functools import lru_cache

DATA, NAMES = load_contract('network-expansion.json', 'Network schema version mismatch')
NAMES = {**NAMES, 603: 'SellJunkItemRequest', 2502: 'SetCodexTracker', 2503: 'UnSetCodexTracker'}
META = DATA['schemas']
ONEWAY=frozenset((1410,3920))
SEASON_TRACK_INFO = [
    ('ContentsId', 'i32'),
    ('Category', 'u8'),
    ('Score', 'i32'),
    ('RewardedId', 'i64'),
]

# Only the two Notification payloads vary. The base descriptors are also
# SQLite schemas and must never be extended in place.
_REPLY_TAILS = {
    773919: {2900: [], 1328: []},
    782063: {
        # GetSeasonInfo 0x144fd94b0 -> 0x14500f040
        2900: [('SeasonTrackInfos', ('array', SEASON_TRACK_INFO))],
        # GetTrialModeEntranceInfo 0x144fd8980 -> 0x144ff5ae0
        1328: [('TrialPresetRemainTimeSec', 'i32'), ('TrialPrestGroupTid', [('Id', 'raw32')])],
    },
}
_REPLY_TAILS[785335] = _REPLY_TAILS[782063]
_REPLY_TAILS[786341] = _REPLY_TAILS[782063]

@lru_cache(maxsize=None)
def schema(name):
    if name=='M1TemplateId':return [('Id','raw32')]
    if name=='M1ItemInfoBox':return [('Box','item_box')]
    if name=='M1TradeNFTFItemInfoBundle':
        return [('Result','bool'),('AccountUid','i64'),('RegisterCount','i32'),('datas','empty_array')]
    fields=META[name]['fields']
    if not fields and META[name]['size']>1:raise ValueError('Opaque native network type: '+name)
    result=[(f['name'],field_type(f)) for f in fields]
    if any(k=='ItemInfoList' for k,_ in result):
        result=[(key,('array',kind[1],16384) if key=='ItemInfoList' else kind) for key,kind in result]
    return result

field_type = field_decoder(schema, scalar_kinds={'i16', 'i32', 'i64', 'u8', 'bool', 'float', 'string'})

def request_schema(proc):
    # 773919 keeps the template list in the caller; 603 sends only the account and item type.
    if proc==603:return [('AccountUid','i64'),('ItemType','u8')]
    # 773919 writers 4f08080 and 4ef0940 use the same entry layout as 2504.
    if proc==2502:return [('AccountUid','i64'),('Info',schema('M1CodexTrackingData'))]
    if proc==2503:return [('AccountUid','i64'),('SlotIndex','s8')]
    return [] if proc==3601 else schema('M1Request_'+NAMES[proc])

def response_tail(proc, revision=None):
    if revision is None:
        revision = 782063
    if type(revision) is not int or revision not in _REPLY_TAILS:
        raise ValueError('Unsupported season/trial response revision')
    return _REPLY_TAILS[revision][proc]


def response_schema(proc, revision=None):
    if proc in ONEWAY:return None
    if proc==603:return [('Notification','i32')]
    # 4edd35d/4edd3c3 deserialize only the bool. The native callbacks
    # reconstruct Info or SlotIndex from their own pending request.
    if proc in (2502,2503):return [('Notification','bool')]
    # The native 409 dispatcher consumes only the result integer. RuneUidsInfo
    # exists in the reflected callback structure but is not sent on the wire.
    if proc==409:return [('Notification','i32')]
    # Native mail dispatchers reconstruct the remaining fields from the pending
    # request; serializing those callback-only echoes corrupts the next packet.
    if proc in (1403,1406,1414,1415):return schema('M1Response_'+NAMES[proc])[:1]
    if proc in (2900, 1328):
        base = schema('M1SeasonInfo' if proc == 2900 else 'M1TrialModeEntranceInfoList')
        return [('Notification', base + response_tail(proc, revision))]
    return schema('M1Response_'+NAMES[proc])
