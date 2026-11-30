"""Native Standalone SuccessMission (GameService 10802).

The Standalone client creates a DedicatedToGS proxy and sends its ordinary RPC
over ClientService. A non-null proxy does not imply an external game server.
"""
from mission_settlement import settle
from experience_rewards import notify_character_progress
from protocol import ProtocolError
from wire_schemas import defaults, encode, parse
from world_progress import GameReply

# Original sender 144e2c180, account serializer 144e37410; receiver 144e011d0.
ACCOUNT_GRADE = [('AccountUid','i64'),('MissionGrade','i32'),
                 ('ProficiencySlotType','u8'),('ClearScore','i64'),('ClearTimeMs','i32')]
SUCCESS_REQUEST = [('MissionId','raw32'),('AccountMissionGradePairs',('array',ACCOUNT_GRADE)),
                   ('ControllerType','string'),('ClearScore','i32'),
                   ('ClearTimeMs','i32'),('UniqueEntryCount','u8')]
# 144e357c0: currency boost and rotation reward UID arrays both use 144ddb410.
SUCCESS_ACCOUNT = [('AccountUid','i64'),('CurrencyBoost',('array',[('Type','u8'),('Value','i64')])),
                   ('ExpBoost','i32'),('ExpBoostByEvent','i32'),('MasteryBoost','i32'),
                   ('BoardRecord','u8'),('RotationMissionRewardUids',('array',[('Type','u8'),('Value','i64')]))]
SUCCESS_RESPONSE = [('PlayerCount','i32'),('AccountList',('array',SUCCESS_ACCOUNT)),
                    ('RotationMissionId','raw32')]


def handle(service, account, body, receipt, *, map_id=None):
    request=parse(SUCCESS_REQUEST,body)
    players=request['AccountMissionGradePairs'];uid=account['AccountUid']
    if len(players)!=1 or players[0]['AccountUid']!=uid:
        raise ProtocolError('Mission result must contain the authenticated local player')
    player=players[0]
    if player['ProficiencySlotType'] not in range(4) or player['ClearScore']<0 or player['ClearTimeMs']<0:
        raise ProtocolError('Invalid mission player statistics')
    result=settle(service.store,uid,receipt,dict(account_uid=str(uid),mission_id=request['MissionId'],
        clear_time_ms=request['ClearTimeMs'],unique_entry_count=request['UniqueEntryCount'],
        clear_score=request['ClearScore'],grade=player['MissionGrade']),
        map_id=map_id, progress_ready=service.progress_bridge_ready and service.on_character_progress is not None)
    if result['CharacterChanges'] and not result['Replayed']:
        notify_character_progress(service, uid, result['CharacterChanges'])
    value=defaults(SUCCESS_RESPONSE);row=defaults(SUCCESS_ACCOUNT);row['AccountUid']=uid
    value.update(PlayerCount=1,AccountList=[row])
    reply=GameReply(encode(SUCCESS_RESPONSE,value),() if result['Replayed'] else result['Notices'])
    # The native callback updates mission history and emits quest requests. Send
    # committed inventory notices before that callback, without pre-completing quests.
    reply.notices_before_reply=True
    reply.mission_id=result['MissionId'];reply.mission_receipt=receipt
    service.event('GameService','mission_rpc_committed',mission_id=result['MissionId'],
        complete_count=result['CompleteCnt'],replayed=result['Replayed'],
        deferred_reward_kinds=[r['Kind'] for r in result.get('DeferredRewards',[])])
    return reply
