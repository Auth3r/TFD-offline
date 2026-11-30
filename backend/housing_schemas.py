"""Housing wire layouts captured from the pinned client's serializers."""
from captured_schemas import load_contract, schema_resolver

DATA, NAMES = load_contract('housing.json', 'Housing schema version mismatch')
META = DATA['schemas']

schema, field_type = schema_resolver(DATA['schemas'])


def request_schema(proc):return [] if proc==3416 else schema('M1Request_'+NAMES[proc])
def response_schema(proc):return schema('M1Response_'+NAMES[proc])

def flatten(value):
    if isinstance(value,dict):
        if set(value)=={'Id'}:return value['Id']
        return {k:flatten(v) for k,v in value.items()}
    if isinstance(value,list):return [flatten(v) for v in value]
    return value
