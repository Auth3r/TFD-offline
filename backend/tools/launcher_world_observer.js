// Passive, bounded observation of the normal launcher-driven teleport path.
// Does not call game functions, alter memory, issue requests or complete quests.
(() => {
 'use strict';
 const base=Process.mainModule.base,attempts=new Map(),listeners=[],lookupListeners=[];
 let serial=0,reports=0,lookupDepth=0,disabled=false;
 function detach(group){
  for(const listener of group.splice(0))try{listener.detach();}catch(error){group.push(listener);}
 }
 function stopObservation(phase,error){
  disabled=true;attempts.clear();lookupDepth=0;
  detach(lookupListeners);detach(listeners);
  // Retain any unconfirmed listener until this script is destroyed. Its guard
  // is inert, and a diagnostic cleanup error never controls game lifetime.
  try{send({event:'native_world_observer_unavailable',phase,error:String(error),read_only:true,
   cleanup_state:listeners.length||lookupListeners.length?'incomplete':'complete',
   listeners_retained:listeners.length+lookupListeners.length});}catch(ignored){}
 }
 function observe(offset,callbacks,group=listeners){
  const guarded={};
  for(const phase of ['onEnter','onLeave'])if(callbacks[phase])guarded[phase]=function(value){
   if(disabled||reports>=250)return;
   try{return callbacks[phase].call(this,value);}
   catch(error){stopObservation('callback_'+phase,error);}
  };
  group.push(Interceptor.attach(base.add(offset),guarded));
 }
 function emit(event,data={}){
  if(disabled||reports>=250)return;
  reports++;
  try{send({event,...data});}
  finally{if(reports===250){detach(lookupListeners);detach(listeners);attempts.clear();lookupDepth=0;}}
 }
 function text(p){const n=p.add(8).readS32();if(n<0||n>1024)throw Error('FString bounds');return n?p.readPointer().readUtf16String(n-1):'';}
 function active(ctx){return attempts.get(ctx.threadId);}
 function phase(a,name,data){if(!a)return;a.stages.push({phase:name,...data});}
 if(LauncherEntrySignatures.worldObserverError){stopObservation('signature',LauncherEntrySignatures.worldObserverError);return;}
 try{
 observe(0x39494c0,{onEnter(){emit('native_teleport_hold_begin');}});
 observe(0x39492f0,{onEnter(){emit('native_teleport_hold_done');}});
 observe(0x4e00f00,{
  onEnter(args){
   const a={attempt:++serial,stages:[]};this.attempt=a;
   this.previousAttempt=active(this);attempts.set(this.threadId,a);
   // Both lookup results are used only within this synchronous native attempt.
   try{armLookups();this.lookupsArmed=true;}catch(error){stopObservation('lookup_installation',error);return;}
   try{
    const point=args[1].add(0x28).readPointer();
    if(!point.isNull()){
     a.point_kind=point.add(0x28).readU8();
     if(a.point_kind===2){a.map_template_id=point.add(0x30).readS32();a.entry_point_id=text(point.add(200));}
    }
    emit('native_teleport_attempt',{attempt:a.attempt,map_template_id:a.map_template_id,
      entry_point_id:a.entry_point_id,point_kind:a.point_kind});
   }catch(e){phase(a,'observation_error',{error:String(e)});}
  },
  onLeave(){const a=this.attempt;if(!a)return;
   try{emit('native_teleport_attempt_returned',a);}
   finally{
    if(reports<250){
     if(this.previousAttempt)attempts.set(this.threadId,this.previousAttempt);else attempts.delete(this.threadId);
     if(this.lookupsArmed&&--lookupDepth===0){detach(lookupListeners);Interceptor.flush();}
    }
   }
  }
 });
 function armLookups(){
  if(lookupDepth){lookupDepth++;return;}
  try{
 observe(0x3cdff10,{
  onEnter(args){this.attempt=active(this);if(this.attempt)this.mapId=args[1].toInt32();},
  onLeave(ret){if(this.attempt)try{phase(this.attempt,'map_lookup',{
    map_template_id:this.mapId,found:!ret.isNull(),map_data_present:!ret.isNull()&&!ret.add(0x28).readPointer().isNull()});
   }catch(e){phase(this.attempt,'observation_error',{error:String(e)});}}
 },lookupListeners);
 observe(0x3cd8ee0,{
  onEnter(args){this.attempt=active(this);if(this.attempt)try{this.pointId=text(args[1]);}catch(e){this.pointId='';}},
  onLeave(ret){phase(this.attempt,'entry_lookup',{entry_point_id:this.pointId,found:!ret.isNull()});}
 },lookupListeners);
  Interceptor.flush();lookupDepth=1;
  }catch(error){detach(lookupListeners);Interceptor.flush();throw error;}
 }
 observe(0x44f8a50,{
  onEnter(args){this.attempt=active(this);this.controller=args[0];try{
   const data={map_template_id:args[1].add(4).readS32(),join_kind:args[1].readU8(),
    field_difficulty:args[1].add(0x10).readS32(),battle_zone_id:args[1].add(0x14).readS32(),
    private_field:!!args[1].add(0x51).readU8(),
    request_in_progress:!!args[0].add(0x150).readU8(),other_transition:!!args[0].add(0x170).readU8()};
   phase(this.attempt,'join_controller',data);
   emit('native_world_join_controller',data);
  }catch(e){emit('native_world_observer_error',{phase:'join',error:String(e)});}},
  onLeave(){try{emit('native_world_join_returned',{
   request_in_progress:!!this.controller.add(0x150).readU8(),other_transition:!!this.controller.add(0x170).readU8()});
  }catch(e){emit('native_world_observer_error',{phase:'join_return',error:String(e)});}}
 });
 // Lab exit may bypass the map UI. Observe original return/leave entry points
 // without invoking them or altering pending state.
 for(const [offset,phaseName] of [[0x44c23d0,'return_city'],[0x44c2460,'return_map']]){
  observe(offset,{onEnter(){emit('native_world_return_requested',{phase:phaseName});}});
 }
 observe(0x44bd370,{
  onEnter(args){emit('native_world_leave_requested',{join_after_leave:!!(args[1].toInt32()&255)});},
  onLeave(result){emit('native_world_leave_returned',{submitted:!!(result.toInt32()&255)});}
 });
 observe(0x44fa780,{
  onEnter(args){this.controller=args[0];try{
   emit('native_world_join_notice',{reason:args[1].readS32(),
    map_template_id:args[1].add(0x54).readS32(),standalone:!!args[1].add(0x69).readU8(),
    request_in_progress:!!args[0].add(0x150).readU8()});
  }catch(e){emit('native_world_observer_error',{phase:'join_notice',error:String(e)});}},
  onLeave(){try{emit('native_world_join_notice_returned',{
   request_in_progress:!!this.controller.add(0x150).readU8(),other_transition:!!this.controller.add(0x170).readU8()});
  }catch(e){emit('native_world_observer_error',{phase:'join_notice_return',error:String(e)});}}
 });
 emit('native_teleport_observer_ready',{read_only:true});
 }catch(error){stopObservation('installation',error);}
})();
