"""November feedback contracts, pinned to the captured client build."""
from captured_schemas import load_contract, schema_resolver

DATA, NAMES = load_contract('feedback-20261107.json', 'Feedback contract build mismatch')
ONEWAY={10807,10808,11401,11403}
schema, field = schema_resolver(DATA['schemas'], datetime_ticks=False)

def request_schema(p):return schema('M1Request_'+NAMES[p])
def response_schema(p):return None if p in ONEWAY else schema('M1Response_'+NAMES[p])[:1]
