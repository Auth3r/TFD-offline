"""Atomic in-game interaction routing; native replies are encoded before commit."""
from wire_schemas import parse,encode,defaults
from protocol import ProtocolError
from world_progress import GameReply
from inventory_transactions import InventoryTransaction
from interaction_inventory import Reject
from interaction_schemas import NAMES,request_schema,response_schema

PROCEDURES=set(NAMES)|{422,701,713}

def layouts(proc):
    if proc==701:
        from shop_research_schemas import RESEARCH_STATUS
        return [('AccountUid','i64')],[('Notification',RESEARCH_STATUS)]
    if proc==713:
        from shop_research_schemas import ACTIVE_EVENT_RESEARCH_LIST
        return [('AccountUid','i64')],[('Notification',ACTIVE_EVENT_RESEARCH_LIST)]
    if proc==422:
        from rune_schemas import RUNE_EQUIPPED_OWNER_REQ, RUNE_EQUIPPED_OWNER_RES
        return RUNE_EQUIPPED_OWNER_REQ,[('Notification',RUNE_EQUIPPED_OWNER_RES)]
    return request_schema(proc),response_schema(proc)

def handle(service,account,proc,body):
    req_schema,res_schema=layouts(proc);req=parse(req_schema,body);uid=account['AccountUid']
    if req['AccountUid']!=uid:raise ProtocolError('nested request account mismatch')
    feature_diagnostic={}
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            if proc==417:from rune_transplant import apply
            elif proc==2001:from reactor_enchant import apply
            elif proc in (4000,4001,4002):from ancestor_reroll import apply
            elif proc in (3200,3202,3203,3204,3205,3208):from arche_tuning import apply
            elif proc in (136,137):from random_option_enchant import apply
            elif 130<=proc<=138 or proc==141:from interaction_cores import apply
            elif proc in (139,404,405,406,414,419,421,422,3508):from interaction_modules import apply
            elif 701<=proc<=713:from interaction_research import apply
            elif 1555<=proc<=1581:from interaction_cosmetics import apply
            else:from interaction_presets import apply
            if proc in (130,131,132,133,141):
                try:
                    from interaction_cores import diagnostic as core_diagnostic
                    feature_diagnostic=core_diagnostic(tx,req)
                except Exception:
                    feature_diagnostic={'description':'Core prerequisite diagnostics unavailable'}
            if proc==419:
                try:
                    from interaction_modules import trigger_diagnostic
                    feature_diagnostic=trigger_diagnostic(tx,req)
                except Exception:
                    feature_diagnostic={'description':'Trigger prerequisite diagnostics unavailable'}
            result,notices=apply(tx,proc,req)
            if proc==419 and result==1:feature_diagnostic['trigger_slot_open']=True
            notices=tx.flush()+notices
            reply=GameReply(encode(res_schema,dict(Notification=result)),notices)
            # The native success delegate reads the changed inventory/loadout.
            # Publish its committed state before closing the application dialog.
            if proc in (130,131,132,133,134,137,138,139,141,404,405,406,417,419,421,2001,2805,3200,3202,3203,3204,3205,3208,4000,4001,4002) or 701<=proc<=713 or 1555<=proc<=1581:reply.notices_before_reply=True
            # Vehicle removal ACK 1444382d0 erases the entire skin category.
            # Publish the restored default only afterwards; otherwise that ACK
            # immediately deletes it again. The vehicle notice bridge refreshes
            # the model after applying this final committed inventory.
            if proc==1581:reply.notices_before_reply=False
            changed_characters=[v['Box']['Value']['Uid'] for v in tx.updated if v['Box']['Type']==5] if proc in (139,405) else []
    except Reject as exc:
        response=defaults(res_schema);kind=res_schema[0][1]
        if kind=='bool':response['Notification']=False
        elif kind=='i32':response['Notification']=0 if proc==136 else exc.reason
        else:
            r=response['Notification']
            for name in ('Reason','Result'):
                if name in r:r[name]=exc.reason
            if 'AccountUid' in r:r['AccountUid']=uid
            if 'ResearchTemplateId' in r:r['ResearchTemplateId']=req['ResearchTemplateId']
        diagnostic={}
        if 701<=proc<=713:diagnostic.update(research_tid=req.get('ResearchTemplateId',{}).get('Id',0),
            material_count=sum(v['Count'] for v in req.get('Bundle',{}).get('ItemPacks',[])),
            material_tid=next((v['ItemInfo']['TemplateId'] for v in req.get('Bundle',{}).get('ItemPacks',[])),0))
        if proc in (419,421,422):diagnostic={k:v for k,v in req.items() if k!='AccountUid'}
        elif proc==139:diagnostic=dict(target=req['ItemTid'],materials=req['ResourceInfo']['Items'])
        elif proc in (3200,3202,3203,3204,3205,3208):diagnostic={k:v for k,v in req.items() if k not in ('AccountUid','Name','Language')}
        elif proc in (130,131,132,133,136,137,2001,4000,4001,4002):diagnostic={k:v for k,v in req.items() if k!='AccountUid'}
        elif proc in (1555,1562,1563,1578):diagnostic=dict(req['Request'])
        elif proc in (1580,1581):diagnostic=dict(vehicle_tid=req['Request']['VehicleTid']['Id'],customize_tid=req['Request']['CustomizeTid']['Id'])
        elif 2801<=proc<=2806:diagnostic={k:v for k,v in req.items() if k not in ('AccountUid','Name')}
        diagnostic.update(feature_diagnostic)
        if proc in (130,131,132,133,141) and 'description' in diagnostic:
            # Keep consume's tid/required/available text when the reporter
            # prefers description over detail, alongside the actual item state.
            diagnostic['description']=str(exc)+'; '+diagnostic['description']
        service.event('GameService','interaction_rejected',procedure=proc,reason=exc.reason,detail=str(exc),**diagnostic)
        return GameReply(encode(res_schema,response))
    details={}
    if 701<=proc<=713:details.update(research_tid=req.get('ResearchTemplateId',{}).get('Id',0),
        material_count=sum(v['Count'] for v in req.get('Bundle',{}).get('ItemPacks',[])),
        material_tid=next((v['ItemInfo']['TemplateId'] for v in req.get('Bundle',{}).get('ItemPacks',[])),0))
    if proc in (130,131,132,133,136,137,405,419,421,422,2001,4000,4001,4002):details={k:v for k,v in req.items() if k!='AccountUid'}
    elif proc in (1555,1562,1563,1578):details=dict(req['Request'])
    elif proc in (1580,1581):details=dict(vehicle_tid=req['Request']['VehicleTid']['Id'],customize_tid=req['Request']['CustomizeTid']['Id'])
    elif 2801<=proc<=2806:details={k:v for k,v in req.items() if k not in ('AccountUid','Name')}
    if 2801<=proc<=2806:details['preset_index']=req.get('PresetIndex',req.get('Request',{}).get('PresetIndex',-1))
    details.update(feature_diagnostic)
    service.event('GameService','interaction_saved',procedure=proc,notifications=[n[0] for n in reply.notices],**details)
    if changed_characters and service.on_character_progress:
        try:service.on_character_progress(uid,[service.store.read(c) for c in changed_characters])
        except Exception as exc:service.event('GameService','character_refresh_failed',procedure=proc,error=str(exc))
    if proc==2805 and service.on_equipment_selection:
        try:service.on_equipment_selection(uid)
        except Exception as exc:service.event('GameService','selection_refresh_failed',procedure=proc,error=str(exc))
    return reply
