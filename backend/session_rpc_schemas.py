"""Contracts for the seven previously pending request types in the October 31 session."""
from captured_schemas import load_contract
from network_expansion_schemas import META, schema

DATA, NAMES = load_contract('session-rpc-20261031.json', 'Session RPC build mismatch')
META.update(DATA['schemas'])
NAMES.update({11501:'SetVoidBattleRiskModeSlot',11503:'ChangeVoidBattleRiskModeLoadoutName',11505:'TakeUnlockReward'})
RISK_SLOT=[('GroupIndex','i16'),('useRequiredSlot','bool'),('SlotFlag','i16')]
RISK_REQUEST=[('LoadoutIndex','u8'),('SlotList',('array',RISK_SLOT))]

def request_schema(proc):
    if proc==11501:return [('AccountUid','i64'),('VoidBattleTid',[('Id','raw32')]),('Request',RISK_REQUEST)]
    if proc==11503:return [('AccountUid','i64'),('VoidBattleTid',[('Id','raw32')]),('LoadoutIndex','u8'),('Language','string'),('Name','string')]
    if proc==11505:return [('AccountUid','i64'),('VoidBattleTid',[('Id','raw32')]),('RewardGroupIndex','i16')]
    return [] if proc==1329 else schema('M1Request_'+NAMES[proc])

def response_schema(proc):
    # Request closure retains echoed fields. Native 144df7520 consumes only
    # the result for warehouse, shop, and void battle completion responses.
    if proc in (11501,11503,11505):return [('Notification','bool' if proc==11501 else 'i32')]
    return schema('M1Response_'+NAMES[proc])[:1]
