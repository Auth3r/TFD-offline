"""Opt-in, bounded diagnostics. No screenshots, saves, credentials or raw files."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from licensing_core import canonical, write_json

ERROR_EVENTS = {'bridge_error','content_capture_error','native_instance_bridge_error',
    'native_character_progress_error','mission_settlement_failed','unsupported_procedure',
    'connection_rejected','native_game_close_timeout','client_exit_observed','native_server_version_failure',
    'native_inventory_bridge_error','native_mission_settlement_error','native_session_bridge_error',
    'native_field_boss_error','native_field_loot_error','native_exception','windows_crash_event','native_wheel_bridge_error',
    'native_mission_observer_error','native_rune_recommendation_observer_error',
    'selection_refresh_failed','character_refresh_failed','native_equipment_selection_error',
    'inventory_request_slow','native_equipment_selection_slow',
    'native_rune_recommendation_error','native_fortress_goal_error','native_cinematic_diagnostic_error'}
CONTEXT_EVENTS = {'diagnostic_context','startup_content_ready','startup_bridge_loaded','native_account_loaded',
    'native_character_progress_ready','native_character_progress_applied','world_reservation',
    'private_world_account','private_world_left','native_mission_phase','request','response','notification',
    'native_inventory_reply_delivered','native_equipment_selection_ready','client_session_detached',
    'native_world_join_notice','native_world_join_controller','interaction_rejected','support_action_rejected',
    'selection_rejected','game_request','native_combat_phase','native_session_reply_delivered',
    'native_wheel_reply_delivered','diagnostic_unimplemented_request',
    'session_request_rejected','observed_request_handled','interaction_saved','selection_saved',
    'feedback_action_saved','feedback_action_rejected','instance_entry_requested','instance_entry_rejected',
    'native_field_boss_omen_delivered','native_field_boss_spawn_state','instance_query_answered','void_entrance_gate',
    'local_instance_reserved','local_instance_join_claimed','attendance_progress','preset_progress',
    'housing_saved','housing_rejected','support_action_saved','mail_saved','mail_rejected',
    'native_duplicate_login_deferred','native_title_login_rearmed',
    'inventory_request_timing','native_equipment_selection_applied','equipment_selection_sent',
    'quest_progress_rejected','quest_single_progress','quest_single_start','quests_started','quests_progressed',
    'native_initial_quest_progress','native_initial_quest_trackers','quest_start_rejected'}
FEATURE_EVENTS = {'native_rune_recommendation_requested','native_rune_recommendation_input',
    'native_rune_recommendation_returned','native_rune_recommendation_local','native_rune_recommendation_decoded',
    'native_fortress_orphan_goal_reconciled','native_fortress_success_tick_restored',
    'combat_power_report','erosion_entrance_state','erosion_tid_state','native_cinematic_phase'}
# Preserve the existing gameplay delivery boundary in opt-in reports. These
# records previously disappeared from the authorization database allowlist.
GAMEPLAY_FAILURE_EVENTS = {
    'native_core_page_error',
    'native_field_vault_bridge_unavailable',
    'native_waypoint_context_unavailable',
    'global_event_reward_rejected','field_loot_delivery_failed','native_vessel_completion_error','vessel_offer_failed',
    'native_mission_settlement_rejected','time_trial_rejected','native_instance_preset_error','native_instance_query_error','native_period_reward_binding_error'}
GAMEPLAY_CONTEXT_EVENTS = {
    'native_luna_fx_diagnostic',
    'native_core_page_state',
    'global_event_reward_committed','native_field_drop_requested','native_monster_drop_requested','native_field_pickup_requested',
    'native_field_drop_spawn_requested','native_field_pickup_applied','native_field_loot_waiting',
    'native_field_loot_bridge_ready','field_pickup_committed','boss_loot_issued','field_box_opened',
    'native_field_vault_bridge_ready','native_field_vault_stage','field_vault_decoder_consumed',
    'native_field_vault_drop_requested','field_vault_opened',
    'monster_experience_delivery_pending','native_vessel_completion_requested',
    'native_vessel_completion_applied','vessel_offer_committed','vessel_offer_waiting',
    'native_mission_settlement_requested','native_mission_settlement_waiting',
    'native_mission_settlement_stale','native_mission_settlement_applied','mission_rpc_committed',
    'native_mission_phase','native_mission_submit_returned','native_mission_backend_request',
    'time_trial_handled','native_time_trial_bridge_ready','native_time_trial_state_applied',
    'native_waypoint_context_corrected',
    'native_instance_risk_applied','native_instance_preset_applied','native_instance_query_delivered',
    'native_field_difficulty_restored','native_field_difficulty_history_guarded','native_monet_missing_toast_resolved','native_period_reward_binding_ready'}
GAMEPLAY_EVENTS = GAMEPLAY_FAILURE_EVENTS | GAMEPLAY_CONTEXT_EVENTS
ERROR_EVENTS |= GAMEPLAY_FAILURE_EVENTS
CONTEXT_EVENTS |= FEATURE_EVENTS | GAMEPLAY_CONTEXT_EVENTS
ALLOWED_EVENTS = ERROR_EVENTS | CONTEXT_EVENTS
ALLOWED_FIELDS = {'event','elapsed','description','stack','reason','procedure','exit_code',
    'termination_reason','crash_reported','mission_id','retry','exception_type','address','thread_id',
    'first_chance','operation','memory_address','instruction','registers','service','request_id','body_bytes',
    'map_template_id','character_count','character_tid','tid','level','phase','result','after_logout',
    'pending_destination','client_sha256','revision','os_version','module','offset','exception_code',
    'module_version','process_version','summary','report','seconds_after_process_start','field_boxes',
    'rune_tids','loadout_index','trigger_slot_open','stack_source','owner_type','owner_tid',
    'rune_uid','customize_tid','page','slot','fields','weapon_tids','phase_sequence','last_phase',
    'instance_id','instance_type','difficulty','private','preset_index','event_tid','count','rewarded_index',
    'vehicle_tid','loadout_index','research_tid','mail_id','attachment_index','agit_tid','npc_tid',
    'slot_tid','slot_index','item_uid','item_type','equip','fix','material_count','material_tid',
    'level_before','level_after','highest_weapon_level',
    'duration_ms','handler_ms','worker_queue_ms','db_connections','db_open_ms','db_begin_ms',
    'db_work_ms','db_finish_ms','db_close_ms','apply_wait_ms','apply_attempts','changes',
    'pawn_initialized','pawn_equipment_verified',
    'selection_prepare_ms','bridge_post_ms',
    'quest_id','param_index','complete_state','complete','main','sub','beginner','pathGuide',
    'reward_delivery_ready','accepted','created','completed','quest_rejections',
    'step','last_play_step','value','slot_count','module_count','module_capacity','result_count',
    'json_ready','http_dispatched','missing_endpoint','trigger_open','ok'}

# Existing authorization EXEs validate an older event/field allowlist. Keep
# structured numbers locally, but send these additions in its accepted scalar
# diagnostic envelope; deployment must not require replacing the auth server.
PERFORMANCE_EVENTS = {'inventory_request_timing','inventory_request_slow',
    'equipment_selection_sent','native_equipment_selection_slow','native_equipment_selection_applied',
    'native_field_boss_spawn_state'}
PERFORMANCE_FIELDS = {'duration_ms','handler_ms','worker_queue_ms','db_connections','db_open_ms',
    'db_begin_ms','db_work_ms','db_finish_ms','db_close_ms','apply_wait_ms','apply_attempts',
    'changes','pawn_initialized','pawn_equipment_verified','selection_prepare_ms','bridge_post_ms',
    'step','last_play_step','value','slot_count','module_count','module_capacity','result_count',
    'json_ready','http_dispatched','missing_endpoint','trigger_open','ok'}
COMPAT_EVENTS = FEATURE_EVENTS | GAMEPLAY_EVENTS | {'native_rune_recommendation_error','native_fortress_goal_error','native_cinematic_diagnostic_error'}


def feature_group(event):
    name=event.get('event','');procedure=event.get('procedure')
    if name in {'native_cinematic_phase','native_cinematic_diagnostic_error'}:return 'cinematic'
    if name.startswith(('native_field_drop','native_monster_drop','native_field_pickup','native_field_loot',
                         'native_field_vault','field_vault_')) or name in {
        'field_loot_delivery_failed','field_pickup_committed','boss_loot_issued','field_box_opened','monster_experience_delivery_pending'}:return 'loot'
    if name.startswith(('native_vessel_completion','vessel_offer')):return 'vessel'
    if name.startswith(('native_mission_settlement','global_event_reward_')) or name in {'mission_rpc_committed','native_mission_phase','native_mission_submit_returned','native_mission_backend_request'}:return 'mission'
    if name.startswith(('time_trial_', 'native_time_trial_')):return 'time_trial'
    if name.startswith('native_waypoint_context_'):return 'waypoint'
    if name in {'native_field_difficulty_restored','native_field_difficulty_history_guarded','native_monet_missing_toast_resolved','native_period_reward_binding_ready','native_period_reward_binding_error'}:return 'content'
    if name in {'native_instance_risk_applied','native_instance_preset_applied','native_instance_preset_error','native_instance_query_error','native_instance_query_delivered'}:return 'entry'
    if 'recommendation' in name:return 'recommendation'
    if 'field_boss' in name:return 'field_boss'
    if 'fortress' in name:return 'fortress'
    if name in {'erosion_entrance_state','erosion_tid_state'} or procedure in (1327,3700):return 'erosion'
    if name in {'void_entrance_gate','instance_entry_rejected','instance_entry_requested','combat_power_report'}:return 'entry'
    if name.startswith('housing_') or procedure in range(3400,3417):return 'housing'
    if name == 'native_luna_fx_diagnostic':
        return 'luna' if event.get('phase') not in {'ready','timeout'} else None
    if name in {'native_core_page_state','native_core_page_error'}:return 'core'
    if name in {'interaction_saved','interaction_rejected'} and procedure in (130,131,132,133,134,138,141):return 'core'
    if procedure in (419,421):return 'trigger'
    return None


def upload_event(event):
    result=dict(event)
    metrics={key:result.pop(key) for key in PERFORMANCE_FIELDS if key in result}
    if result.get('event') in PERFORMANCE_EVENTS | COMPAT_EVENTS:
        if result.get('phase'):result['operation']=result['phase']
        result['phase']=result['event']
        result['event']='diagnostic_context'
    if metrics:
        detail=json.dumps(metrics,sort_keys=True,separators=(',',':'),allow_nan=False)
        result['description']=(result.get('description','')+' '+detail).strip()[:2000]
    return result


def sanitize(value):
    if not isinstance(value,str): return value if isinstance(value,(int,float,bool)) or value is None else str(value)[:200]
    value=re.sub(r'(?i)\bBearer\s+\S+','Bearer [redacted]',value)
    value=re.sub(r'(?i)([\"\']?(?:password|passwd|token|ticket|authorization|cookie|secret|session_token)[\"\']?\s*[:=]\s*)(?:\"[^\"]*\"|\'[^\']*\'|[^\s,;}]+)',r'\1[redacted]',value)
    value=re.sub(r'(?i)(password|passwd|token|ticket|authorization|cookie|secret)\s*[:=]\s*[\"\']?[^\s,;\"\']+',r'\1=[redacted]',value)
    value=re.sub(r'(?i)(?:[a-z]:[\\/]|\\\\)[^\r\n\"\'<>]*', '[local-path]',value)
    value=re.sub(r'https?://\S+','[url]',value)
    value=re.sub(r'\b\d{1,3}(?:\.\d{1,3}){3}\b','[ip]',value)
    return value[:2000]


def event_summary(event):
    result={k:sanitize(v) for k,v in event.items() if k in ALLOWED_FIELDS}
    # Flatten only allowlisted scalar identifiers; never upload the source
    # request, mail title/body, account name, ticket or a complete save.
    req=event.get('request_context')
    if isinstance(req,dict):
        for key,value in req.items():
            if key in ALLOWED_FIELDS and isinstance(value,(int,bool)):
                result[key]=value
    for key,target in (('Rune','rune_uid'),('ResearchTemplateId','research_tid')):
        value=event.get(key)
        if isinstance(value,dict):
            number=value.get('Uid',value.get('Id'))
            if type(number) is int:result[target]=number
    sub=event.get('map_sub_data')
    if event.get('event')=='world_reservation' and isinstance(sub,dict):
        for key,target in (('Id','instance_id'),('Type','instance_type'),('FieldDifficulty','difficulty')):
            if type(sub.get(key)) is int:result[target]=sub[key]
    if event.get('event')=='quest_progress_rejected':
        rows=event.get('requests',[])
        result['quest_rejections']=[{k:v for k,v in row.items() if k in ('quest_id','parameter','reason') and type(v) is int}
                                   for row in rows[:16] if isinstance(row,dict)]
    # Bridges historically use error rather than description. Preserve its
    # content without widening the set of allowed arbitrary payload fields.
    if 'description' not in result:
        detail=event.get('error') or event.get('detail')
        if detail:result['description']=sanitize(detail)
    if event.get('event') in {'interaction_saved','interaction_rejected'} and event.get('procedure') in (130,131,132,133,134,138,141):
        # Core handlers use native-cased keys. Keep their numeric identity in
        # the existing upload schema; do not include the account or raw request.
        item=event.get('EquipmentUid')
        if isinstance(item,dict):
            for key,target in (('Uid','item_uid'),('Type','item_type')):
                if type(item.get(key)) is int:result[target]=item[key]
        if type(event.get('SlotIndex')) is int:result['slot_index']=event['SlotIndex']
        material=event.get('CoreItemUid')
        if isinstance(material,dict):
            fields=[f'core_item_{key.lower()}={material[key]}' for key in ('Uid','Type') if type(material.get(key)) is int]
            if fields:result['description']=(' '.join(fields)+' '+result.get('description','')).strip()[:2000]
    if event.get('event') in GAMEPLAY_EVENTS:
        # Numeric templates/counters only. Do not copy request bodies, members,
        # account identities, native pointers, tickets or world identifiers.
        metrics={}
        for key in ('field_tid','minigame_tid','key_tid','has_payment','matching_result',
                    'monster_tid','monster_level','spawn_tid','complete_count',
                    'remain_seconds','box_templates','weapons','reactors','external_components',
                    'replayed','experience_pending','risk_initialization','preset','from','to','pool_id','content_tid',
                    'ended','override_state','override_set','score','initial_score','finish_state','submitted',
                    'has_game_mode','has_game_service','has_backend','has_connection','account_count'):
            value=event.get(key)
            if type(value) in (int,bool):metrics[key]=value
        for key in ('reward_groups','reward_tids','slot_ids','rule_counts','deferred_reward_kinds'):
            value=event.get(key)
            if isinstance(value,list):metrics[key]=[n for n in value[:16] if type(n) is int]
        request=event.get('request')
        if isinstance(request,dict):
            for key in ('mission_id','field_tid','monster_tid','monster_level','spawn_tid','clear_time_ms',
                        'minigame_tid','difficulty','payment_request_id'):
                if type(request.get(key)) is int:metrics[key]=request[key]
            if type(request.get('mission_id')) is int:result['mission_id']=request['mission_id']
        receipt=event.get('receipt',event.get('oid'))
        if isinstance(receipt,str) and 0<len(receipt)<=512:
            metrics['receipt_tag']=hashlib.sha256(receipt.encode('utf8')).hexdigest()[:16]
        if event.get('action') in ('drop','pickup'):result['operation']=event['action']
        if metrics:
            result['description']=(result.get('description','')+' gameplay='+
                json.dumps(metrics,sort_keys=True,separators=(',',':'))).strip()[:2000]
    if event.get('event')=='client_session_detached' and not event.get('crash_reported'):
        return None
    return result


def enqueue(data, run_directory, version):
    data=Path(data).resolve(); run=Path(run_directory).resolve()
    if not run.is_relative_to(data/'runs'): return None
    events=[];context=[];faults=[]
    summary={}
    result=run/'result.json'
    if result.exists() and result.stat().st_size<65536:
        try:summary=json.loads(result.read_text(encoding='utf8'))
        except (ValueError,OSError):pass
    stopped=summary.get('termination_reason')=='launcher_stop'
    path=run/'events.jsonl'
    if path.exists():
        # Read at most the tail; a broken bridge cannot consume unbounded memory.
        with path.open('rb') as f:
            f.seek(0,2); size=f.tell(); f.seek(max(0,size-512*1024))
            raw=f.read(512*1024)
        for line in raw.decode('utf8',errors='replace').splitlines():
            try: event=json.loads(line)
            except ValueError: continue
            if event.get('event') not in ALLOWED_EVENTS: continue
            if event.get('event')=='client_exit_observed' and not event.get('crash_reported') and event.get('exit_code') in (0,None): continue
            if event.get('event')=='native_game_close_timeout' and stopped:continue
            if event.get('event')=='client_exit_observed' and event.get('termination_reason')=='launcher_stop' and event.get('exit_code') in (0,1,None):continue
            if event.get('procedure')==30004 and event.get('event') in ('request','response'):continue
            safe=event_summary(event)
            if safe is None:continue
            if event['event']=='native_exception':faults.append(safe)
            elif event['event'] in CONTEXT_EVENTS:context.append(safe)
            else:events.append(safe)
    # The runtime keeps only three sanitized records per gameplay group. These
    # survive even when a long session has pushed the operation outside the log tail.
    for row in summary.get('feature_context',[])[:48]:
        if not isinstance(row,dict) or row.get('event') not in ALLOWED_EVENTS:continue
        safe=event_summary(row)
        if safe is None:continue
        target=context if safe['event'] in CONTEXT_EVENTS else events
        if safe not in target:target.append(safe)
    context.sort(key=lambda row:row.get('elapsed',float('inf')))
    events.sort(key=lambda row:row.get('elapsed',float('inf')))
    if summary.get('error'):events.append({'event':'runtime_error','description':sanitize(summary['error'])})
    # Functional rejections are useful evidence even when the process survives.
    # Keep only the last eight and classify them separately from a native crash.
    rejected=[row for row in context if row.get('event') in {'interaction_rejected','support_action_rejected','selection_rejected','session_request_rejected','diagnostic_unimplemented_request','feedback_action_rejected','instance_entry_rejected','housing_rejected','mail_rejected','quest_progress_rejected','quest_start_rejected'}]
    if not events and rejected:
        events=rejected[-8:]
        context=[row for row in context if row not in events]
    if not events and faults:events=[faults.pop()]
    if not events: return None
    kind=events[-1]['event']
    remembered=summary.get('diagnostic_context')
    if isinstance(remembered,dict):context.append(event_summary(dict(remembered,event='diagnostic_context')))
    feature_tail={}
    for row in context:
        group=feature_group(row)
        if group:feature_tail[group]=(feature_tail.get(group,[])+[row])[-3:]
    features=[row for group in feature_tail.values() for row in group]
    # At most 24 context slots, eight native faults and 48 error slots.
    selected=[];seen=set()
    for row in features+context[-24:]:
        if id(row) not in seen:selected.append(row);seen.add(id(row))
    # Keep CG context and functional failures ahead of successful feature noise.
    # This also retains core rejection evidence during long selection retries.
    reserved=sorted(features,key=lambda row:(feature_group(row)!='cinematic',
                                            not row.get('event','').endswith('_rejected')))[:21]
    recent=[row for row in selected if row not in reserved][-(24-len(reserved)):]
    events=sorted(reserved+recent+faults[-8:]+events[-48:],key=lambda row:row.get('elapsed',float('inf')))
    events=[upload_event(row) for row in events]
    while len(canonical(events))>100000: events.pop(0)
    report=dict(version=version,kind=kind,created=datetime.now(timezone.utc).isoformat(),events=events)
    report['id']=hashlib.sha256(canonical(report)).hexdigest()
    out=data/'diagnostics-pending'; out.mkdir(parents=True,exist_ok=True)
    # Keep a bounded retry queue on the player's computer.
    old=sorted(out.glob('*.json'),key=lambda p:p.stat().st_mtime)
    for path in old[:-99]: path.unlink()
    write_json(out/(report['id']+'.json'),report)
    return report['id']


def upload_pending(client):
    count=0
    for path in sorted((client.data/'diagnostics-pending').glob('*.json'))[:8]:
        if path.stat().st_size>131072: continue
        report=json.loads(path.read_text(encoding='utf8'))
        reply,_=client.request('diagnostics',{'report':report})
        if reply.get('accepted')!=report.get('id'): break
        path.unlink(); count+=1
    return count
