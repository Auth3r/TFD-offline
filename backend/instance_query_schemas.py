"""Pinned native void-battle entrance and risk-configuration queries."""
from captured_schemas import load_contract
from network_expansion_schemas import META, schema

DATA, NAMES = load_contract('instance-queries.json', 'Instance query schema build mismatch')
META.update(DATA['schemas'])
def request_schema(proc):return schema('M1Request_'+NAMES[proc])
def response_schema(proc):return schema('M1Response_'+NAMES[proc])
