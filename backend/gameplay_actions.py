"""Atomic gameplay actions with typed rejection replies and no deferred success."""
from gameplay_action_schemas import request_schema,response_schema
from experience_rewards import notify_character_progress
from protocol import ProtocolError
from wire_schemas import defaults,encode,parse
from world_progress import GameReply
from inventory_transactions import InventoryTransaction
from interaction_inventory import Reject

PROCEDURES={2700,2701,2702,2703,2704,2705,1203,108,112,113,10903,103,122,135,407,1601,2301,2401,2902,2903,2993,2994,2995,2996,2997,3303,10800,11326}

FIELD_VAULT_DEBIT_REQUEST = [('AccountUid', 'i64'), ('ConsumableUid', 'i64'), ('UseCnt', 'i32')]


def field_vault_debit(store, uid, world_id, request_id):
    """Read the decoder paid by this native request without creating SQL state."""
    with store.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_field_vault_debits'").fetchone():
            return None
        row = db.execute('SELECT key_tid FROM local_field_vault_debits WHERE account_uid=? AND world_id=? AND request_id=?',
                         (uid, world_id, request_id)).fetchone()
    return row['key_tid'] if row is not None else None


def handle_field_vault_debit(service, account, body, context, request_id):
    """GameService 111. The original response contains one strict bool."""
    from field_loot import field_vault_decoder_keys

    req = parse(FIELD_VAULT_DEBIT_REQUEST, body)
    uid, stack_uid = account['AccountUid'], req['ConsumableUid']
    if req['AccountUid'] != uid:
        raise ProtocolError('Field vault debit account mismatch')
    if (not service.field_vault_bridge_ready or not context or context.get('account_uid') != uid or not context.get('world_id')
            or not context.get('native_loot_entry') or type(request_id) is not int or request_id < 0
            or stack_uid <= 0 or req['UseCnt'] != 1):
        return GameReply(b'\x00')
    sub = context['map_sub_data']
    if sub.get('Type') != 0 or sub.get('Id') != 0:
        return GameReply(b'\x00')
    difficulty = sub.get('FieldDifficulty')
    allowed_keys = field_vault_decoder_keys(context['map_template_id'], difficulty)
    if not allowed_keys:
        return GameReply(b'\x00')

    identity = uid, context['world_id'], request_id
    with service.store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS local_field_vault_debits (
            account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
            world_id TEXT NOT NULL, request_id INTEGER NOT NULL,
            stack_uid INTEGER NOT NULL, key_tid INTEGER NOT NULL,
            PRIMARY KEY(account_uid, world_id, request_id))''')
        previous = db.execute('SELECT stack_uid, key_tid FROM local_field_vault_debits WHERE account_uid=? AND world_id=? AND request_id=?',
                              identity).fetchone()
        if previous is not None:
            matched = previous['stack_uid'] == stack_uid and previous['key_tid'] in allowed_keys
            return GameReply(bytes([matched]))

        tx = InventoryTransaction(db, uid)
        stack = next((row for row in tx.read('material_inventory')['Consumables'] if row['Uid'] == stack_uid), None)
        if stack is None or stack['Tid'] not in allowed_keys or stack['Count'] < 1:
            return GameReply(b'\x00')
        tx.consume_material_stack(stack, 1)
        notices = tx.flush()
        db.execute('INSERT INTO local_field_vault_debits VALUES (?,?,?,?,?)', (*identity, stack_uid, stack['Tid']))

    service.event('GameService', 'field_vault_decoder_consumed', procedure=111,
                  request_id=request_id, key_tid=stack['Tid'], difficulty=difficulty)
    reply = GameReply(b'\x01', notices)
    reply.notices_before_reply = True
    return reply


def handle(service,account,proc,body,context=None):
    req = parse(request_schema(proc), body)
    uid = account['AccountUid']
    if proc==10800:
        players=req['Request']['AccountInfoList']
        if len(players)!=1 or players[0]['AccountUid']!=uid or players[0]['ProficiencySlotType'] not in range(4):
            raise ProtocolError('Stage reward account mismatch')
    elif req['AccountUid']!=uid:raise ProtocolError('Gameplay action account mismatch')
    if proc in (3303,10800,11326):
        from observed_rpc import world_context
        context=world_context(service,uid,context)
    result_schema=response_schema(proc);character_changes=[];changed_character_uids=[];diagnostic={}
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            if 2700<=proc<=2705:
                from grappling_actions import apply
                result,notices=apply(tx,proc,req)
            elif proc==1203:
                from mastery_rank import apply
                result,notices=apply(tx)
            elif proc in (108,112,113):
                from inventory_tags import apply
                result=apply(tx,proc,req);notices=[]
            elif proc==10903:
                from field_location import save
                result=save(tx,req,context);notices=[]
            elif proc==10800:
                from stage_rewards import apply
                result,notices,character_changes=apply(tx,req,context,service.progress_bridge_ready and service.on_character_progress is not None)
            elif proc in (103,135):
                from consumable_actions import apply
                item=next((v for v in tx.read('material_inventory')['Consumables'] if v['Uid']==req['ConsumableUid']),None)
                diagnostic=dict(consumable_tid=item['Tid'] if item else 0,count=req['Count'])
                result,notices=apply(tx,proc,req)
                changed_character_uids=[v['Box']['Value']['Uid'] for v in tx.updated if v['Box']['Type']==5]
            elif proc==407:
                from interaction_modules import check_enchant
                result=check_enchant(tx,req);notices=[]
            elif proc==122:
                from weapon_reroll import apply
                result,notices=apply(tx,req)
            elif proc==2301:
                from achievement_rewards import claim
                result=claim(tx,req['AchievementId']['Id']);notices=[]
            elif proc==1601:
                from package_opening import open_package
                result=open_package(tx,req);notices=[]
            elif proc==2401:
                tid=req['RecordId']['Id']
                from runtime_content import by_id
                if tid not in by_id('M1RecordData'):raise Reject(3,'Unknown record')
                tx.grant(9,tid);result=True;notices=[]
            elif proc==11326:
                from void_vessel_rewards import open_box
                result,replayed=open_box(tx,req,context);notices=[]
            elif proc==3303:
                from reward_containers import open_drop_container
                result,replayed=open_drop_container(tx,req,context);notices=[]
            else:
                from season_actions import apply
                result,notices=apply(tx,proc,req)
            notices=tx.flush()+notices
            payload=encode(result_schema,dict(Notification=result))
    except Reject as exc:
        value=defaults(result_schema);kind=result_schema[0][1]
        if proc==1203:
            # Native reply has no error code. Return the authoritative state;
            # a default level of zero would overwrite valid client progress.
            from mastery_rank import snapshot
            with service.store.connection() as db:value['Notification']=snapshot(db,uid)
        elif kind=='bool':value['Notification']=False
        elif kind=='i32':value['Notification']=exc.reason
        elif 'Reason' in value['Notification']:value['Notification']['Reason']=exc.reason
        elif 'reason' in value['Notification']:value['Notification']['reason']=exc.reason
        service.event('GameService','gameplay_action_rejected',procedure=proc,reason=exc.reason,detail=str(exc),**diagnostic)
        return GameReply(encode(result_schema,value))
    if changed_character_uids:character_changes=[service.store.read(c) for c in changed_character_uids]
    if character_changes and service.on_character_progress:
        notify_character_progress(service, uid, character_changes)
    service.event('GameService','gameplay_action_saved',procedure=proc,notifications=[p for p,_ in notices])
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    return reply
