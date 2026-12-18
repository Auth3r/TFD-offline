"""Native RequestMatching 1310 / GroupIdRequestMatching 3300 / cancellation 1311."""
from copy import deepcopy
from functools import lru_cache
from captured_schemas import load_contract
from network_expansion_schemas import META, schema

DATA, NAMES = load_contract('matching-schemas.json', 'Matching schema build mismatch')
META.update(DATA['schemas'])


@lru_cache(maxsize=None, typed=True)
def request_schema(proc, *, protocol_revision=None):
    legacy = schema('M1Request_'+NAMES[proc])
    if protocol_revision is None:
        return legacy
    if type(protocol_revision) is not int or protocol_revision not in (773919, 782063, 785335, 786341):
        raise ValueError('Unsupported matching protocol revision')
    if proc not in (1310, 3300):
        return legacy
    # 773919 adds a serialized bool to the shared matching attributes,
    # before the outer IsPrivateMatching and IsRandomMatching fields.
    target = deepcopy(legacy)
    attribute_name = 'Req_4' if proc == 1310 else 'Attrs'
    attributes = next(kind for name, kind in target if name == attribute_name)
    attributes.append(('PassCondition', 'bool'))
    return target


def response_schema(proc):
    # 144df7520 -> 144de8ec0 -> 144dea3e0 reads only Notification.
    # SubMapDataId and MatchType in 1310's reflected callback are local state.
    return schema('M1Response_'+NAMES[proc])[:1]
