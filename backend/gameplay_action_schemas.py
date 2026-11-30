"""Build-pinned contracts recovered from the actual native send functions."""
from captured_schemas import load_contract
from network_expansion_schemas import META, schema

DATA, NAMES = load_contract('gameplay-actions-20261031.json', 'Gameplay action build mismatch')
META.update(DATA['schemas'])
def request_schema(proc):return schema('M1Request_'+NAMES[proc])
def response_schema(proc):return schema('M1Response_'+NAMES[proc])[:1]
