"""Global-event provider rewards, distinct from SuccessMission grade rewards.

RequestGlobalEventReward (160) keeps the client's ordinary native callback.
The request contains a reward-group Tid, not a mission or provider identity;
the entered world's committed mission receipt supplies the event identity.
"""
import json
import re

from inventory_transactions import InventoryTransaction, MAX_I64
from protocol import ProtocolError
from runtime_content import by_id
from wire_schemas import encode, parse
from world_progress import GameReply

PROCEDURE = 160
REQUEST = [('AccountUid', 'i64'), ('RewardTid', 'raw32')]
ITEM_PACK64 = [('ItemInfo', [('Type', 'u8'), ('TemplateId', 'i32')]), ('Count', 'i64')]
RESPONSE = [('Notification', [('ItemPacks', ('array', ITEM_PACK64))])]

# DA_Map_1015_P_610002013 / M1GlobalEventActor_0 (Supply) and _1
# (Extraction). All 17 asset references resolve to these nine mission IDs.
# 1440115f1 writes the table TemplateId to provider+2d0; no hardcoded award.
MAP_ID = 610002013
MISSION_REWARDS = {
    621500109: 1000001, 621500110: 1000001, 621500115: 1000001,
    621500116: 1000002, 621500117: 1000002, 621500118: 1000002,
    621500119: 1000002, 621500120: 1000002, 621500121: 1000002,
}
REWARD_CATEGORIES = {1000001: 17, 1000002: 22}


def _field_context(context):
    # Runtime MAP_SUB_DATA differs from the content asset's soft references.
    # Match world_progress.mark_entered: field Type=0, numeric Id=0; preserve
    # the real FieldDifficulty and BattleZoneId fields without excluding them.
    sub = context.get('map_sub_data') if context else None
    return bool(context and context.get('map_template_id') == MAP_ID and
                isinstance(sub, dict) and type(sub.get('Type')) is int and sub['Type'] == 0 and
                type(sub.get('Id')) is int and sub['Id'] == 0)


def matches_completion(context, mission_id):
    """Allow the native fallback to register this field mission after commit.

    The caller must retain its existing account/world identity checks across
    the asynchronous settlement. This predicate does not create eligibility.
    """
    return mission_id in MISSION_REWARDS and _field_context(context)


def _reject(service, reason):
    service.event('GameService', 'global_event_reward_rejected',
                  procedure=PROCEDURE, phase='claim', reason=reason)
    raise ProtocolError('Global event reward: ' + reason)


def _ensure(db):
    # Feature-local tables are created in the same transaction as the claim.
    # A reward group is reusable: only a particular completion is consumed.
    db.execute('''CREATE TABLE IF NOT EXISTS local_global_event_claims (
        account_uid INTEGER NOT NULL,
        completion_receipt TEXT NOT NULL,
        reward_tid INTEGER NOT NULL,
        world_id TEXT NOT NULL,
        response_json TEXT NOT NULL CHECK(json_valid(response_json)),
        PRIMARY KEY(account_uid,completion_receipt,reward_tid),
        FOREIGN KEY(account_uid,completion_receipt)
            REFERENCES local_mission_receipts(account_uid,receipt_id) ON DELETE CASCADE)''')
    db.execute('''CREATE TABLE IF NOT EXISTS local_global_event_requests (
        account_uid INTEGER NOT NULL,
        rpc_receipt TEXT NOT NULL,
        completion_receipt TEXT NOT NULL,
        reward_tid INTEGER NOT NULL,
        world_id TEXT NOT NULL,
        PRIMARY KEY(account_uid,rpc_receipt),
        FOREIGN KEY(account_uid,completion_receipt,reward_tid)
            REFERENCES local_global_event_claims(account_uid,completion_receipt,reward_tid)
            ON DELETE CASCADE)''')


def _reward_value(reward_tid):
    group = by_id('M1GlobalEventRewardGroup').get(reward_tid)
    if not group or not group.get('lookup_verified'):
        raise ProtocolError('Global event reward group is unavailable')
    packs = []
    for row in group['Items']:
        item = row['Item']; ref = item.get('Reference'); amount = int(row['Amount'])
        if (item['Type'] != 3 or not ref or not ref.get('lookup_verified') or
                ref['ClassName'] != 'M1ConsumableItemData' or
                ref['TemplateId'] not in by_id('M1ConsumableItemData') or
                row['Ratio'] != 10000 or not 0 < amount <= MAX_I64):
            raise ProtocolError('Unsupported global event reward configuration')
        packs.append(dict(ItemInfo=dict(Type=3, TemplateId=ref['TemplateId']), Count=amount))
    if not packs:
        raise ProtocolError('Empty global event reward configuration')
    return dict(Notification=dict(ItemPacks=packs))


def handle(service, account, body, context, *, receipt):
    """Return GameReply; public transport sends its notices before the ACK.

    Called only by dispatch_world_request for an entered, non-travelling world
    and a nonnegative request id. No JS or synthetic mission callback is used.
    """
    request = parse(REQUEST, body)
    uid = account['AccountUid']
    if request['AccountUid'] != uid or not context or context.get('account_uid') != uid:
        _reject(service, 'account_mismatch')
    if not _field_context(context):
        _reject(service, 'wrong_world')
    world_id = context.get('world_id')
    if not isinstance(world_id, str) or not world_id or len(world_id) > 200:
        _reject(service, 'missing_world_identity')
    if request['RewardTid'] not in REWARD_CATEGORIES:
        _reject(service, 'unbound_reward_group')
    if not isinstance(receipt, str) or not re.fullmatch(r'[A-Za-z0-9:._-]{1,200}', receipt):
        _reject(service, 'invalid_rpc_receipt')

    notices = []
    with service.store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        _ensure(db)
        replay = db.execute('''SELECT r.world_id,r.reward_tid,c.response_json,m.mission_tid
            FROM local_global_event_requests r JOIN local_global_event_claims c
              ON c.account_uid=r.account_uid AND c.completion_receipt=r.completion_receipt
                 AND c.reward_tid=r.reward_tid
            JOIN local_mission_receipts m ON m.account_uid=c.account_uid AND m.receipt_id=c.completion_receipt
            WHERE r.account_uid=? AND r.rpc_receipt=?''', (uid, receipt)).fetchone()
        if replay:
            # Resolve the RPC before looking at the world's latest completion:
            # a delayed retry of event A must never claim event B.
            if replay['world_id'] != world_id or replay['reward_tid'] != request['RewardTid']:
                _reject(service, 'stale_or_changed_rpc')
            value = json.loads(replay['response_json'])
            mission_id = replay['mission_tid']
            replayed = True
        else:
            candidates = []
            for mission_id, completion in context.get('mission_receipts', {}).items():
                if MISSION_REWARDS.get(mission_id) != request['RewardTid']:
                    continue
                if not isinstance(completion, str) or not completion:
                    continue
                completed = db.execute('''SELECT rowid AS sequence,mission_tid,request_json,result_json
                    FROM local_mission_receipts WHERE account_uid=? AND receipt_id=?''',
                    (uid, completion)).fetchone()
                if not completed or completed['mission_tid'] != mission_id:
                    _reject(service, 'uncommitted_event_completion')
                original = json.loads(completed['request_json'])
                result = json.loads(completed['result_json'])
                definition = by_id('M1MissionData').get(mission_id, {})
                if (original.get('account_uid') != str(uid) or original.get('mission_id') != mission_id or
                        result.get('MissionId') != mission_id or result.get('CompleteCnt', 0) < 1 or
                        definition.get('MissionCategory') != REWARD_CATEGORIES[request['RewardTid']]):
                    _reject(service, 'invalid_event_completion')
                candidates.append((completed['sequence'], mission_id, completion))
            if not candidates:
                _reject(service, 'missing_event_completion')
            # Do not drain an old unclaimed backlog when several enemy variants
            # remain in the world context. Only the most recent completed event
            # for this actor's group is eligible for a new RPC.
            _, mission_id, completion = max(candidates)
            old = db.execute('''SELECT world_id,response_json FROM local_global_event_claims
                WHERE account_uid=? AND completion_receipt=? AND reward_tid=?''',
                (uid, completion, request['RewardTid'])).fetchone()
            replayed = old is not None
            if old:
                if old['world_id'] != world_id:
                    _reject(service, 'stale_event_completion')
                value = json.loads(old['response_json'])
            else:
                value = _reward_value(request['RewardTid'])
                tx = InventoryTransaction(db, uid)
                for pack in value['Notification']['ItemPacks']:
                    tx.grant(pack['ItemInfo']['Type'], pack['ItemInfo']['TemplateId'], pack['Count'])
                notices = tx.flush()
                # Validate the actual native response before committing inventory.
                encode(RESPONSE, value)
                db.execute('INSERT INTO local_global_event_claims VALUES(?,?,?,?,?)',
                           (uid, completion, request['RewardTid'], world_id,
                            json.dumps(value, separators=(',', ':'))))
            db.execute('INSERT INTO local_global_event_requests VALUES(?,?,?,?,?)',
                       (uid, receipt, completion, request['RewardTid'], world_id))

    reply = GameReply(encode(RESPONSE, value), notices)
    reply.notices_before_reply = True
    # The launcher uses this only after the original reply reaches the socket.
    # A replay has the same wire body but does not start a local actor action.
    reply.axium_drop_zone_c_claimed = mission_id == 621500115 and not replayed
    # Replayed notifications are deliberately not resent: they contain absolute
    # inventory revisions. A reconnect already receives the committed snapshot.
    service.event('GameService', 'global_event_reward_committed', procedure=PROCEDURE,
                  mission_id=mission_id, tid=request['RewardTid'], replayed=replayed,
                  phase='replayed' if replayed else 'awarded')
    return reply
