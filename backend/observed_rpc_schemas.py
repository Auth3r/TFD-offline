"""Exact-build contracts for requests observed on 2026-10-30."""
from captured_schemas import load_contract, schema_resolver

DATA, NAMES = load_contract('observed-rpc-20261030.json', 'Observed RPC schema build mismatch')
META = DATA['schemas']
ONEWAY=frozenset((11312,11313))

schema, field_type = schema_resolver(DATA['schemas'])


def request_schema(proc):return schema('M1Request_'+NAMES[proc])
def response_schema(proc):
    if proc in ONEWAY:return None
    fields=schema('M1Response_'+NAMES[proc])
    # These IDs/flags are retained by the client's request closure, not sent
    # by the server. The original 144df7520 dispatcher decodes one i32 only.
    return fields[:1] if proc in (2103,2104,2111) else fields
