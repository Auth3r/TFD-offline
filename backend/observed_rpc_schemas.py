"""Exact-build contracts for requests observed on 2026-10-30."""
from copy import deepcopy
from functools import lru_cache
from captured_schemas import load_contract, schema_resolver

DATA, NAMES = load_contract('observed-rpc-20261030.json', 'Observed RPC schema build mismatch')
META = DATA['schemas']
ONEWAY=frozenset((11312,11313))

schema, field_type = schema_resolver(DATA['schemas'])

TEAM_RANK_ATTRIBUTE_782063 = [('teamNo', 'i32'), ('victory', 'bool')]


@lru_cache(maxsize=None, typed=True)
def request_schema(proc, *, protocol_revision=None):
    legacy = schema('M1Request_'+NAMES[proc])
    if protocol_revision is None or (type(protocol_revision) is int and protocol_revision in (770349, 773919)):
        return legacy
    if type(protocol_revision) is not int or protocol_revision not in (782063, 785335, 786341):
        raise ValueError('Unsupported observed RPC protocol revision')
    if proc != 11313:
        return legacy
    # 782063 M1MatchingGameEndAttribute (@14b8091b0, serializer 1450149f0 -> 144fb1800)
    # appends teamRankAttributes after playerAttributes.
    target = deepcopy(legacy)
    attributes = next(kind for name, kind in target if name == 'Req_2')
    attributes.append(('teamRankAttributes', ('array', deepcopy(TEAM_RANK_ATTRIBUTE_782063))))
    return target


def response_schema(proc):
    if proc in ONEWAY:return None
    fields=schema('M1Response_'+NAMES[proc])
    # These IDs/flags are retained by the client's request closure, not sent
    # by the server. The original 144df7520 dispatcher decodes one i32 only.
    return fields[:1] if proc in (2103,2104,2111) else fields
