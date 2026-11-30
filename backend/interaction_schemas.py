"""Interaction request layouts and native callback wire projections."""
from captured_schemas import load_contract
from network_expansion_schemas import META, schema

DATA, NAMES = load_contract('interaction-schemas.json', 'Interaction build mismatch')
META.update(DATA['schemas'])

def request_schema(proc):
    if proc==4000:
        # 144e381d0 writes FName using stream vtable +48 -> 143429ad0:
        # FName::ToString followed by the native string serializer. Keep the
        # reflected 8-byte FName layout intact; project only its wire value.
        return [('AccountUid','i64'),('Rune',schema('M1ItemUidBox')),
                ('OptionTierFixItems',[('requiredItems',('array',[
                    ('ItemType','u8'),('Id','string'),('Amount','i64')]))])]
    return schema('M1Request_'+NAMES[proc])

def response_schema(proc):
    full=schema('M1Response_'+NAMES[proc])
    # The native dispatcher reads the result only; echoed request fields in
    # reflected callbacks are retained by its client-side pending request.
    return full[:1]

CUSTOMIZE_NOTICE=[('AccountUid','i64'),('SourceType','u8'),('SourceTid','i32'),
    ('Customizes',('array',[('LoadoutSlot','i32'),('EvolutionIdx','i32'),('SkinTid','raw32')]))]
