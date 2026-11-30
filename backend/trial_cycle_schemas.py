"""Exact-build contracts captured from the native trial cycle requests."""
from captured_schemas import load_contract, schema_resolver

DATA, NAMES = load_contract('trial-cycles-20261103.json', 'Feedback schema build mismatch')
schema, field = schema_resolver(DATA['schemas'])

def request_schema(p):return schema('M1Request_'+NAMES[p])
def response_schema(p):return schema('M1Response_'+NAMES[p])[:1]

ONEWAY={10133,11333}
