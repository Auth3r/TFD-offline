"""Build-pinned ownership splitting for game RPCs in a shared room.

No item UID is used to infer an account. Separate saves may legitimately contain
the same item/character IDs. Every routed body keeps its original owner UID.
"""
from copy import deepcopy
from functools import lru_cache
import importlib

from protocol import ProtocolError, Reader
from wire_schemas import encode, parse
from world_progress import GameReply

MAX_BODY = 2 * 1024 * 1024
LOCAL_QUERIES = frozenset((608, 3416, 3601, 3700))
MATCHING = frozenset((1310, 1311, 3300))
PARTICIPANTS = {
    10133: (('AccountList', 'accounts'), 'Value'),
    10800: (('Request', 'AccountInfoList'), 'AccountUid'),
    10802: (('AccountMissionGradePairs',), 'AccountUid'),
    10803: (('Request', 'AccountInfoList'), 'AccountUid'),
    10807: (('Request', 'AccountUidList'), 'Value'),
    10808: (('Request', 'AccountUidList'), 'Value'),
    11312: (('AccountList', 'accounts'), 'Value'),
    11313: (('AccountList', 'accounts'), 'Value'),
}
GROUP_ONEWAY = frozenset((10133, 10807, 10808, 11312, 11313))


@lru_cache(maxsize=None, typed=True)
def contracts(protocol_revision=None):
    if protocol_revision is not None and (
            type(protocol_revision) is not int or protocol_revision not in (770349, 773919, 782063, 785335, 786341)):
        raise ValueError('Unsupported multiplayer protocol revision')
    result = {}
    def add(proc, name, layout):
        result[proc] = dict(procedure=proc, name=name, schema=layout)
    from collection_schemas import GAME_COLLECTIONS, GAME_MUTATIONS, GAME_ONEWAY
    from progression_schemas import PROGRESSION_REQUESTS
    from inventory_schemas import INITIALIZATION_REQUEST
    from wire_schemas import INVENTORY_SLOT_REQUEST, GAME_ACCOUNT_REQUEST
    for proc, (name, _) in GAME_COLLECTIONS.items():
        add(proc, name, PROGRESSION_REQUESTS.get(proc, INVENTORY_SLOT_REQUEST if proc==117
            else INITIALIZATION_REQUEST if proc==121 else [] if proc==608 else GAME_ACCOUNT_REQUEST))
    for proc, (layout, _) in GAME_MUTATIONS.items():add(proc, 'collection mutation', layout)
    for proc, layout in GAME_ONEWAY.items():add(proc, 'collection notification', layout)
    from quest_action_schemas import QUEST_ACTIONS
    for proc, (layout, _) in QUEST_ACTIONS.items():add(proc, 'quest action', layout)
    from switching_schemas import SWITCH_MUTATIONS
    from support_schemas import SUPPORT_MUTATIONS
    for source, label in ((SWITCH_MUTATIONS,'selection'),(SUPPORT_MUTATIONS,'support')):
        for proc, (layout, _) in source.items():add(proc,label,layout)
    for module in ('network_expansion_schemas','interaction_schemas','matching_schemas',
                   'instance_query_schemas','observed_rpc_schemas','session_rpc_schemas',
                   'gameplay_action_schemas','housing_schemas','player_feedback_schemas',
                   'feedback_schemas','trial_cycle_schemas'):
        source = importlib.import_module(module)
        for proc, name in source.NAMES.items():
            if module == 'observed_rpc_schemas':
                add(proc, name, source.request_schema(proc, protocol_revision=protocol_revision))
            elif module == 'matching_schemas' and protocol_revision in (773919, 782063, 785335, 786341):
                add(proc, name, source.request_schema(proc, protocol_revision=protocol_revision))
            else:
                add(proc, name, source.request_schema(proc))
    from interactions import layouts
    add(422,'GetRuneEquippedOwner',layouts(422)[0])
    add(701,'ResearchStatus',layouts(701)[0])
    add(713,'GetActiveEventResearchInfoList',layouts(713)[0])
    from mission_protocol import request_schema as mission_request_schema
    add(10802,'SuccessMission',mission_request_schema(protocol_revision=protocol_revision))
    from profile_progress import REQUEST
    for proc in (2250,3101,3102):add(proc,'profile action',REQUEST)
    from battle_pass_rewards import REQUEST
    add(2110,'battle pass reward',REQUEST)
    from home_exit import REQUEST
    add(3415,'home exit',REQUEST)
    return result


def layout(proc, *, protocol_revision=None):
    table = contracts(protocol_revision)
    if type(proc) is not int or proc not in table:
        raise ProtocolError('Unknown multiplayer game request')
    return table[proc]['schema']


def _at(value, path):
    for name in path:
        value = value[name]
    return value


def decode(proc, body, *, protocol_revision=None):
    reader = Reader(body.data, body.dictionary) if isinstance(body, Reader) else Reader(body)
    if isinstance(body, Reader):reader.pos = body.pos
    if len(reader.data)-reader.pos > MAX_BODY:
        raise ProtocolError('Multiplayer game request exceeds its limit')
    return parse(layout(proc, protocol_revision=protocol_revision), reader)


def split(proc, body, local_uid, members, *, protocol_revision=None):
    """Return (owner, canonical wire body) pairs, leaving the input reader intact.

    Call only for the authenticated room host or for the local standalone owner.
    The transport and caller separately prove room membership and host identity.
    """
    members = tuple(members)
    if (not 1 <= len(members) <= 4 or len(set(members)) != len(members)
            or any(type(u) is not int or not 0 < u < 2**63 for u in members)
            or local_uid not in members):
        raise ProtocolError('Invalid game request membership')
    schema = layout(proc, protocol_revision=protocol_revision)
    request = decode(proc, body, protocol_revision=protocol_revision)
    if proc in MATCHING:
        raise ProtocolError('Matching requests use the authenticated queue adapter')
    if 'AccountUid' in request:
        uid = request['AccountUid']
        if uid not in members:
            raise ProtocolError('Game request targets an unassigned account')
        return [(uid, encode(schema, request))]
    if proc in LOCAL_QUERIES:
        return [(local_uid, encode(schema, request))]
    if proc == 1329:
        # Closing hot join is a room event, not a request inferred from an item.
        return [(uid, encode(schema, request)) for uid in members]
    if proc not in PARTICIPANTS:
        raise ProtocolError('Game request has no established account ownership')
    path, field = PARTICIPANTS[proc]
    rows = _at(request, path)
    owners = [row[field] for row in rows]
    if not owners or len(set(owners)) != len(owners) or not set(owners) <= set(members):
        raise ProtocolError('Game participant list contains duplicate or foreign accounts')
    if proc == 11313:
        attrs = request['Req_2']['playerAttributes']
        attr_ids = [row['accountUid'] for row in attrs]
        if len(attr_ids) != len(set(attr_ids)) or not set(attr_ids) <= set(owners):
            raise ProtocolError('Match statistics belong to an unlisted participant')
    result = []
    for row, uid in zip(rows, owners):
        value = deepcopy(request)
        _at(value,path[:-1])[path[-1]] = [deepcopy(row)]
        if proc == 11313:
            value['Req_2']['playerAttributes'] = [deepcopy(a) for a in attrs if a['accountUid']==uid]
        result.append((uid, encode(schema, value)))
    return result


def require_owner(proc, body, uid, *, protocol_revision=None):
    """Validate again at the receiving save before executing any operation."""
    plan = split(proc, body, uid, [uid], protocol_revision=protocol_revision)
    if len(plan) != 1 or plan[0][0] != uid:
        raise ProtocolError('Relayed request does not belong to this save')
    if plan[0][1] != body:
        raise ProtocolError('Relayed game request must use canonical wire encoding')


def merge(proc, results):
    """Reassemble only documented multi-player responses after every commit."""
    if not results or len(results)>4 or len({uid for uid,_ in results})!=len(results):
        raise ProtocolError('Invalid member response set')
    if len(results)==1:
        return results[0][1]
    if proc in GROUP_ONEWAY:
        if any(reply is not None for _,reply in results):
            raise ProtocolError('One-way request unexpectedly produced a reply')
        return None
    if proc in (10800,10803):
        source=importlib.import_module('gameplay_action_schemas' if proc==10800 else 'feedback_schemas')
        schema=source.response_schema(proc)
        value={'Notification':{'AccountList':[]}}
        for uid,reply in results:
            if reply is None:raise ProtocolError('Member reward response is missing')
            row=parse(schema,reply)['Notification']['AccountList']
            if len(row)!=1 or row[0]['AccountUid']!=uid:
                raise ProtocolError('Member reward response is rejected or has the wrong owner')
            value['Notification']['AccountList'].extend(row)
    elif proc==10802:
        from mission_protocol import SUCCESS_RESPONSE
        schema=SUCCESS_RESPONSE;value=None
        for uid,reply in results:
            if reply is None:raise ProtocolError('Member mission response is missing')
            part=parse(schema,reply)
            if part['PlayerCount']!=1 or len(part['AccountList'])!=1 or part['AccountList'][0]['AccountUid']!=uid:
                raise ProtocolError('Member mission response ownership mismatch')
            if value is None:value=dict(PlayerCount=0,AccountList=[],RotationMissionId=part['RotationMissionId'])
            if value['RotationMissionId']!=part['RotationMissionId']:
                raise ProtocolError('Member mission rotation mismatch')
            value['PlayerCount']+=1;value['AccountList'].extend(part['AccountList'])
    elif proc==1329:
        # The native callback carries a single bool. Never turn one member's
        # rejection into a successful room-wide closure.
        from session_rpc_schemas import response_schema
        schema=response_schema(proc)
        values=[parse(schema,reply) for _,reply in results]
        value=deepcopy(values[0])
        if any(v!=value for v in values):raise ProtocolError('Members disagree on hot-join closure')
    else:
        raise ProtocolError('No response merger is defined for this operation')
    reply=GameReply(encode(schema,value),[(p,b) for _,r in results for p,b in getattr(r,'notices',())])
    reply.notices_before_reply=any(getattr(r,'notices_before_reply',False) for _,r in results)
    reply.member_metadata={uid:{k:getattr(r,k) for k in ('mission_id','mission_receipt') if hasattr(r,k)} for uid,r in results}
    return reply
