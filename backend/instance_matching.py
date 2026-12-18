"""Account-bound local instance entry using the native matching callback.

Both entry buttons use the local single-player world. Public entry retains its
mode and prerequisites; no remote party members or shared-world server is added.
"""
from copy import deepcopy
import secrets
import struct

from instance_catalog import EntryEligibility,EntryRejected,lookup,validate,entries
from matching_schemas import NAMES,request_schema,response_schema
from protocol import ProtocolError, Reader
from interaction_inventory import Reject
from risk_loadouts import risk_definition, selection_cost
from wire_schemas import defaults,encode,parse,JOIN_DEDICATED_RESULT
from world_progress import GameReply


def result(proc,reason,request,ticket=''):
    response=defaults(response_schema(proc));n=response['Notification'];n['reason']=reason
    if proc!=1311:
        n.update(isPrivateMatching=request['IsPrivateMatching'],isRandomMatching=request['IsRandomMatching'])
    n['ticket']=ticket
    return GameReply(encode(response_schema(proc),response))


def _has_risk_options(slots):
    return any(slot['useRequiredSlot'] or slot['SlotFlag'] for slot in slots)


def normalize_risk_slots(slots, entry, *, profile=None, private=False):
    """Resolve whether this reservation requires active risk effects."""
    if not slots and profile is None:
        return []
    definition = risk_definition(entry['row'])
    if definition is None:raise EntryRejected(4,'Risk configuration does not belong to this battle')
    try:
        selection_cost(definition, slots)
    except Reject as exc:
        raise EntryRejected(4, str(exc)) from exc
    if profile is not None:
        if profile['DisabledLoadout']:
            return []
        if private and not _has_risk_options(slots):
            selected = next((p for p in profile['LoadoutList']
                             if p['LoadoutIndex'] == profile['SelectedLoadoutIndex']), None)
            if selected is None:
                raise EntryRejected(4, 'Unknown selected critical point loadout')
            slots = selected['SlotList']
    try:
        selection_cost(definition, slots, profile['UnlockGroupIndex'] if profile else None)
    except Reject as exc:
        raise EntryRejected(4, str(exc)) from exc
    # The native resolver skips a group unless its mandatory slot is enabled.
    return deepcopy(sorted((s for s in slots if s['useRequiredSlot']), key=lambda s:s['GroupIndex']))


def attributes(req, entry, uid, db=None, *, native_risk=False):
    attrs=req.get('Req_4',req.get('Attrs'))
    for p in attrs['playerAttributes']:
        if p['accountUid']!=uid:raise ProtocolError('Matching attribute account mismatch')
    for p in attrs['InstanceDungeonAttributes']:
        if p['AccountUid']!=uid:raise ProtocolError('Dungeon attribute account mismatch')
    reward=attrs['InstanceDungeonRewardTid']['Id']
    allowed={r['TemplateId'] for r in entry['row'].get('RewardGroups',[])}
    if reward and reward not in allowed:raise EntryRejected(4,'Reward selection does not belong to this dungeon')
    for p in attrs['InstanceDungeonAttributes']:
        if p['InstanceDungeonRewardTid']['Id'] not in allowed|{0}:raise EntryRejected(4,'Invalid personal dungeon reward')
    preset=attrs['InstancedDungeonPresetTid']['Id']
    allowed_presets={r['TemplateId'] for r in entry['row'].get('ModifierPresets',[])}
    if preset and preset not in allowed_presets:
        raise EntryRejected(4,'Modifier preset does not belong to this dungeon')
    # Presets are applied by the original InstanceDungeonComponent after its
    # matching map object exists. Other modifier families have separate formats.
    slots = attrs['Modifier']['RiskModeModifiers']
    private = req['IsPrivateMatching']
    profile = None
    if db is not None and entry['row'].get('VoidBattleRiskModeDataId') and (slots or private):
        from instance_queries import risk_info
        profile = risk_info(entry['id'], db, uid)
    risk = normalize_risk_slots(slots, entry, profile=profile, private=private)
    if risk and not native_risk:
        raise EntryRejected(14, 'Native risk initialization bridge is not ready')
    if (attrs['Modifiers'] or attrs['Modifier']['MapModifiers'] or
        attrs['SelectionMODGroupTid']['Id'] or
        any(p['presetGroup']['Id'] or p['instantCharacter']['Id'] for p in attrs['playerAttributes'])):
        raise EntryRejected(14,'Instance modifier/preset initialization is not ready')
    normalized=deepcopy(attrs)
    normalized['Modifier']['RiskModeModifiers']=risk
    if not preset and entry['table']=='M1InstanceDungeonData' and entry['difficulty']==3 and len(allowed_presets)==1:
        normalized['InstancedDungeonPresetTid']['Id']=next(iter(allowed_presets))
    return normalized


def _parse_request(proc, body, revision):
    layout = request_schema(proc, protocol_revision=revision)
    # The caller has already consumed the RPC header and nested procedure.
    # Each strict parse owns its cursor, including on the legacy retry.
    outer = body if isinstance(body, Reader) else Reader(body)
    payload = outer.data[outer.pos:]
    try:
        req = parse(layout, Reader(payload, outer.dictionary))
    except ProtocolError as first:
        if revision not in (773919, 782063) or proc not in (1310, 3300):
            raise
        legacy = request_schema(proc)
        try:
            req = parse(legacy, Reader(payload, outer.dictionary))
        except ProtocolError:
            raise first from None
    outer.pos += len(payload)  # parse() has verified finish() on the complete body.
    return req


def handle(service,account,proc,body):
    revision = getattr(service.world_profile, 'protocol_revision', None)
    req = _parse_request(proc, body, revision)
    uid=account['AccountUid']
    if proc==1311:
        if req['AccountUid']!=uid:raise ProtocolError('Matching cancellation account mismatch')
        pending=service.instance_assignments.get(uid)
        transferring=bool(pending and pending.get('transferring'))
        if pending and not transferring:service.instance_assignments.pop(uid,None)
        # A reservation remains cancellable until the native join request arrives.
        # Once travel starts, cancelling cannot undo the world already leaving.
        # The native client cancels first even when starting its first match.
        # Reason 50 clears the NEW request; idle cancellation is idempotent success.
        service.event('GameService','instance_cancel_answered',procedure=proc,reason=10 if transferring else 1)
        return result(proc,10 if transferring else 1,req,pending['ticket'] if transferring else '')
    auids=[r['Value'] for r in req['AccountUids']['Auids']]
    if not auids or len(auids)>4 or len(set(auids))!=len(auids):
        return result(proc,4,req)
    if uid not in auids:raise ProtocolError('Matching request does not own the authenticated account')
    try:
        service.event('GameService','instance_entry_requested',procedure=proc,
            private=req['IsPrivateMatching'],random=req['IsRandomMatching'],
            map_template_id=req.get('MapId',{}).get('Id',0),
            instance_id=req.get('MapSubData',{}).get('Id',req.get('GroupId',0)),
            instance_type=req.get('MapSubData',{}).get('Type',0))
        if proc==3300:
            # The native group request intentionally supplies no concrete map.
            # Select from the group's eligible definitions, then return the
            # selected map/sub-id in MatchingStart and the local room ticket.
            candidates=[e for e in entries().values() if e['row'].get('GroupTemplateId')==req['GroupId'] and
                        e['type'] in (7,8) and e['row'].get('GroupType')==req['Type']]
            if not candidates:raise EntryRejected(4,'Unknown instance group')
            eligible=[];rejections=[]
            with service.store.connection() as db:
                db.execute('BEGIN')
                checks = EntryEligibility(db, uid)
                for candidate in sorted(candidates,key=lambda e:e['id']):
                    try:
                        checks.validate(candidate,req['IsPrivateMatching'],len(auids))
                        attributes(req, candidate, uid, db, native_risk=service.instance_risk_enabled)
                        eligible.append(candidate)
                    except EntryRejected as exc:rejections.append(exc)
            if not eligible:raise rejections[0]
            entry=secrets.choice(eligible)
            service.event('GameService','instance_group_selected',procedure=proc,
                group_id=req['GroupId'],group_type=req['Type'],eligible_count=len(eligible),instance_id=entry['id'])
            sub=dict(Id=entry['id'],Type=entry['type'],FieldDifficulty=entry['difficulty'],BattleZoneId=0)
        else:
            sub=deepcopy(req['MapSubData']);entry=lookup(sub,req['MapId']['Id'])
        if req['IsPrivateMatching'] and req['IsRandomMatching']:raise EntryRejected(24,'Private random matching is not valid')
        if req['IsRandomMatching']:raise EntryRejected(14,'Random rotation matching is not ready')
        if uid in service.instance_assignments:raise EntryRejected(10,'An instance transfer is already reserved')
        if any(a!=uid for a in auids):raise EntryRejected(7,'Shared multiplayer world is not available')
        with service.store.connection() as db:
            validate(db,uid,entry,req['IsPrivateMatching'],len(auids))
            attrs = attributes(req, entry, uid, db, native_risk=service.instance_risk_enabled)
        if not service.instance_entry_enabled:raise EntryRejected(7,'Launcher instance bridge is not ready')
        risk = attrs['Modifier']['RiskModeModifiers']
        if len(risk)>6:
            raise EntryRejected(4, 'Risk selection exceeds the native ticket capacity')
        sub['FieldDifficulty']=entry['difficulty']
        private=req['IsPrivateMatching']
        ticket='local-instance:'+':'.join(map(str,(secrets.token_hex(12),entry['map_id'],sub['Type'],sub['Id'],sub['FieldDifficulty'],int(private))))
        if risk:
            ticket += ':r' + b''.join(struct.pack('<h?xh', s['GroupIndex'], True, s['SlotFlag']) for s in risk).hex()
        native_risk = risk_expectation(entry, risk, ticket) if risk else {}
        allocation=defaults(JOIN_DEDICATED_RESULT);allocation['Reason']=1
        allocation['SelectedDedicatedServerInfo'].update(IpAddr='',Port=7777,
            MapName=entry['map']['Level']['AssetPath']['AssetName'],MapTemplateId=entry['map_id'],
            MapSubData=sub,Standalone=True,Private=private,MwIndex=1,
            Oid=dict(Value=secrets.randbelow((1<<62)-1)+1,ExtraInfo=ticket))
        reply=result(proc,1,req,ticket)
        # Encode before retaining a reservation; bad data must not strand a slot.
        encode(JOIN_DEDICATED_RESULT,allocation)
        reply.instance_allocation=allocation
        service.instance_assignments[uid]=dict(ticket=ticket,entry=entry,attributes=attrs,allocation=allocation,transferring=False,native_risk=native_risk)
        service.event('GameService','local_instance_reserved',procedure=proc,map_template_id=entry['map_id'],
            instance_id=entry['id'],instance_type=entry['type'],member_count=1,private=private,standalone=True,
            modifier_preset=attrs['InstancedDungeonPresetTid']['Id'])
        return reply
    except EntryRejected as exc:
        service.event('GameService','instance_entry_rejected',procedure=proc,reason=exc.reason,detail=str(exc),
            map_template_id=req.get('MapId',{}).get('Id',0),instance_id=req.get('MapSubData',{}).get('Id',0),
            instance_type=req.get('MapSubData',{}).get('Type',0),difficulty=req.get('MapSubData',{}).get('FieldDifficulty',0))
        return result(proc,exc.reason,req)


def risk_expectation(entry, selected, ticket):
    """Expected native output from the same content rows used by the client."""
    from runtime_content import by_id
    groups = risk_definition(entry['row'])['SlotGroup']
    slots = by_id('M1VoidBattleRiskModeSlotData')
    properties = by_id('M1VoidBattleRiskModeSlotPropertyData')
    ids = []
    for item in selected:
        group = groups[item['GroupIndex']]
        ids.append(group['RequiredSlot']['Id']['TemplateId'])
        ids.extend(slot['Id']['TemplateId'] for bit, slot in enumerate(group['NormalSlot'])
                   if item['SlotFlag'] & (1 << bit))
    counts = [0, 0, 0, 0, 0]
    for tid in ids:
        prop = properties[slots[tid]['PropertyId']['TemplateId']]
        player, monster = bool(prop['ApplyToPlayer']), bool(prop['MonsterCategories'])
        for index, active in enumerate((bool(prop['Ability']) and player, bool(prop['Ability']) and monster,
                                       bool(prop['StatOps']) and player, bool(prop['StatOps']) and monster)):
            counts[index] += int(active)
        counts[4] += len(prop['GameplayOps'])
    return dict(ticket=ticket, instance_id=entry['id'], slot_ids=ids, rule_counts=counts, applied=False)


def acknowledge_native_risk(service, event):
    """Run on the service loop; accept only the current account's exact ticket."""
    uid = event.get('account_uid')
    if not isinstance(uid, str) or not uid.isdecimal():return False
    uid = int(uid)
    pending = service.instance_assignments.get(uid)
    candidates = ([pending.get('native_risk', {})] if pending and pending['transferring'] else [])
    candidates += [c.get('native_risk', {}) for c in service.world_contexts.values() if c.get('account_uid') == uid]
    for state in candidates:
        if (state and state['ticket'] == event.get('ticket') and
            state['instance_id'] == event.get('instance_id') and
            state['slot_ids'] == event.get('slot_ids') and
            state['rule_counts'] == event.get('rule_counts')):
            state['applied'] = True
            return True
    return False


def claim_world(service,account,request):
    """Claim only this account's matching reservation via native ClientService 1110.

    The native join controller installs its result delegate before sending 1110.
    Sending 1120 with the matching reply loses that notice while the delegate is
    unbound. None means this is a normal map request, handled by reserve_world.
    """
    pending=service.instance_assignments.get(account['AccountUid'])
    if pending is None:return None
    allocation=pending['allocation'];info=allocation['SelectedDedicatedServerInfo']
    if (request['MapTemplateId']!=info['MapTemplateId'] or
        request['MapSubData']!=info['MapSubData'] or
        request['PrivateField']!=info['Private'] or request['Modifiers']):
        rejected=defaults(JOIN_DEDICATED_RESULT);rejected['Reason']=4
        return rejected
    pending['transferring']=True
    service.event('ClientService','local_instance_join_claimed',map_template_id=info['MapTemplateId'],
                  instance_id=info['MapSubData']['Id'],private=info['Private'])
    return deepcopy(allocation)
