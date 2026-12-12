// Keep the field selector separate from the current city/instance difficulty.
// 773919: erosion's history setter shares the field slot. Preserve its
// instance value and let the original G-map bootstrap restore the field choice.
// The getter writes into caller-owned memory. QuickJS can release a
// temporary output allocation before a borrowed return pointer is read.
function readWaypointMapTemplateId(mapOf, owner) {
 const output=Memory.alloc(4);
 mapOf(output, owner);
 return output.readS32();
}
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.fieldDifficultyBridgeVerified!==true)
  throw Error('773919 field difficulty signatures were not verified before hooks');
 if(LauncherEntrySignatures.erosionDifficultyIsolationVerified!==true)
  throw Error('773919 erosion/field isolation signatures were not verified before hooks');
 const base=Process.mainModule.base;
 const playerOf=new NativeFunction(base.add(0x7b12400),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x456bbb0),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6fb7b60),'int',['pointer']);
 const worldGetters=new Map(),fieldMaps=new Set(LAUNCH.field_map_ids||[]);
 const initializations=new Map(),erosionHistories=new Map(),selectedOrigins=new Map();
 const mapInitialRead=base.add(0x4f0be1e),mapInitialSelect=base.add(0x4f0be28);
 // World slot delegate and its two confirmation handlers. Instance UI's
 // separate 4e2f49e return is not an explicit world choice.
 const worldSelectionReturns=new Set([0x4f03730,0x48ee9e0,0x48ef832].map(rva=>base.add(rva).toString()));
 const instanceSelectionReturn=base.add(0x4f1df9e);
 const valid=value=>value===1||value===2;
 let reports=0,errors=0,lastFieldDifficulty=0;
 function context(model){
  if(model.isNull()||(model.add(8).readU32()&0x60000030))return null;
  // This object is a difficulty model, not an ActorComponent. The original
  // getter/setter call its virtual GetWorld at +188; 141371980 reads unrelated
  // component-only +98/+a0 fields and made the previous account guard fail.
  const entry=model.readPointer().add(0x188).readPointer(),key=entry.toString();
  if(!worldGetters.has(key))worldGetters.set(key,new NativeFunction(entry,'pointer',['pointer']));
  const world=worldGetters.get(key)(model);if(world.isNull())return null;
  return playerContext(playerOf(world),world);
 }
 function playerContext(pc,world){
  if(pc.isNull()||(pc.add(8).readU32()&0x60000030)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const component=pc.add(0x830).readPointer();if(component.isNull())return null;
  const account=accountOf(component);
  if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  const saved=account.add(0x3a0).readS32();
  if(!valid(lastFieldDifficulty)&&valid(saved))lastFieldDifficulty=saved;
  const map=account.add(0x360).readS32(),subtype=account.add(0x36c).readU8();
  // IDs come from the current native M1MapData table, not an independent list.
  const field=fieldMaps.size&&map>0?fieldMaps.has(map)&&subtype===0:null;
  return {account,saved,field,world,pc,map,subtype,component};
 }
 function recover(c){
  return valid(lastFieldDifficulty)?lastFieldDifficulty:(valid(c.saved)?c.saved:1);
 }
 function emit(value){try{send(value);}catch(_){}}
 function report(event,from,to){if(reports++<16)emit({event,account_uid:LAUNCH.account_uid,from,to});}
 function failure(e){if(errors++<3)emit({event:'native_field_difficulty_error',error:String(e)});}

 function installWaypointContext(){
  if(LAUNCH.multiplayer)return null;
  const hooks=[], scopes=new Map();
  const selectedReturn=base.add(0x42c6516),currentReturn=base.add(0x42c6542);
  let installed=false, observations=0;
  const scopeRejections=new Set();
  function entryUnavailable(reason){
   if(LAUNCH.waypoint_diagnostic&&!scopeRejections.has(reason)){
    scopeRejections.add(reason);
    emit({event:'native_waypoint_gate_observation',stage:'entry_scope_unavailable',reason});
   }
   return null;
  }
  try{
   const pins=[[0x4ef9d60,'40574883ec20488bf9e85258cbff4885'],[0x4eed520,'48895c2408574883ec30488bf9e88e20'],
    [0x4eedf16,'e845be000084c00f847205000048899c'],[0x4eedf97,'e884f5ffff84c00f84e1040000498bce'],
    [0x4eea2ec,'e86ffa000084c00f84db030000488bcf'],[0x4eea2fc,'e81f32000084c00f84cb030000488bcf'],
    [0x4eee05e,'398a600300000f851b040000488bcee8'],[0x4eea616,'3999600300000f85bc000000488b5d30'],
    [0x42c6511,'e8fae6ffff8b08e86352aeff33f64885'],[0x42c653d,'e8cee6ffff8b08e83752aeff4885c074'],
    [0x42c4c5c,'84c0751d38436874188b43648907488b'],
    [0x42ee280,'48895c2408574883ec20c70100000000'],
    [0x39114e0,'4c8bdc4883ec78488b053a6653084885'],[0x4baf5c0,'48895c2408574883ec20488b01488bd9'],
    [0x3c8bbd0,'48895c24084889742410574883ec2048'],[0x6f9bf40,'4883ec288b41084c8bc1c1e804a80175']];
   for(const [offset,expected] of pins){
    const actual=Array.from(new Uint8Array(base.add(offset).readByteArray(16)),n=>n.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Unexpected waypoint instruction at '+offset.toString(16));
   }
   const mapWidgetClass=new NativeFunction(base.add(0x39114e0),'pointer',[]);
   const mapOf=new NativeFunction(base.add(0x42ee280),'pointer',['pointer','pointer']);
   const mapOwner=new NativeFunction(base.add(0x4baf5c0),'pointer',['pointer']);
   const ownerWorld=new NativeFunction(base.add(0x6f9bf40),'pointer',['pointer']);
   const joinControllerOf=new NativeFunction(base.add(0x3c8bbd0),'pointer',['pointer']);
   const mapHint=base.add(0x4eedf1b),mapAction=base.add(0x4eea2f1);
   const difficultyHint=base.add(0x4eedf9c),difficultyAction=base.add(0x4eea301);

   function enteredField(c){
    if(c.subtype!==0||c.account.add(0x368).readS32()||c.pc.add(0x298).readPointer().isNull())
     return entryUnavailable('field_pawn_not_ready');
    const join=joinControllerOf(c.component);
    if(join.isNull()||(join.add(8).readU32()&0x60000030)||join.add(0x150).readU8()||join.add(0x170).readU8())
     return entryUnavailable('field_transition_not_settled');
    const entry=typeof LauncherFieldLoot!=='undefined'?LauncherFieldLoot.currentWaypointEntry():null;
    if(!entry||!fieldMaps.has(entry.map))return entryUnavailable('field_entry_not_applied');
    if(!entry.component.equals(c.component))return entryUnavailable('field_entry_owner_changed');
    return readWaypointMapTemplateId(mapOf,c.pc)===entry.map?entry:entryUnavailable('field_entry_map_changed');
   }

   // Use the map row and type check the original tooltip uses, then match it
   // to the actual GameState and authenticated Account state of the player.
   function sameField(view){
    if(view.isNull()||(view.add(8).readU32()&0x60000030))return null;
    const owner=mapOwner(view);
    if(owner.isNull())return null;
    const world=ownerWorld(owner);
    if(world.isNull())return null;
    const c=playerContext(owner,world);
    if(!c)return null;
    const widget=view.add(0x3c0).readPointer(),klass=mapWidgetClass();
    if(widget.isNull()||klass.isNull())return null;
    const type=widget.add(0x10).readPointer(),depth=klass.add(0x38).readS32();
    if(type.isNull()||depth<0||depth>=128||type.add(0x38).readS32()<depth)return null;
    const supers=type.add(0x30).readPointer();
    if(supers.isNull()||!supers.add(depth*8).readPointer().equals(klass.add(0x30)))return null;
    const info=widget.add(0x38).readPointer();if(info.isNull())return null;
    const definition=info.add(0x28).readPointer();if(definition.isNull())return null;
    const row=definition.add(0x28).readPointer();if(row.isNull())return null;
    const entry=enteredField(c);
    return entry&&row.add(8).readS32()===entry.map?{...c,map:entry.map,entry}:null;
   }
   function observed(phase,map,values={}){
    if(observations++<12)emit({event:'native_waypoint_context_corrected',phase,map_template_id:map,...values});
   }
   hooks.push(Interceptor.attach(base.add(0x4ef9d60),{
    onEnter(args){
     if(installed&&(this.returnAddress.equals(mapHint)||this.returnAddress.equals(mapAction)))this.waypointView=args[0];
    },
    onLeave(result){
     if(!this.waypointView||(result.toInt32()&255))return;
     try{
      const c=sameField(this.waypointView);if(!c)return;
      result.replace(1);observed('current_map',c.map);
     }catch(e){failure(e);}
    }
   }));
   hooks.push(Interceptor.attach(base.add(0x4eed520),{
    onEnter(args){
     if(!installed)return;
     this.previousWaypointScope=scopes.get(this.threadId);
     this.waypointScopeEntered=true;scopes.delete(this.threadId);
     try{
      if(this.returnAddress.equals(difficultyHint)||this.returnAddress.equals(difficultyAction)){
       const c=sameField(args[0]);if(c)scopes.set(this.threadId,c);
      }
     }catch(e){failure(e);}
    },
    onLeave(){
     if(!this.waypointScopeEntered)return;
     if(this.previousWaypointScope)scopes.set(this.threadId,this.previousWaypointScope);
     else scopes.delete(this.threadId);
    }
   }));
   // The native target check compares battle zones after confirming the map.
   // A standalone entry can leave Account's LastBattleZoneId at zero.
   // Use the accepted entry's zone only for this compare, without writing Account.
   for(const [offset,viewReg,accountReg,targetReg] of
    [[0x4eee05e,'rsi','rdx','rcx'],[0x4eea616,'rdi','rcx','rbx']]){
    hooks.push(Interceptor.attach(base.add(offset),function(){
     if(!installed)return;
     try{
      const c=sameField(this.context[viewReg]);
      if(!c||!this.context[accountReg].equals(c.account)||c.account.add(0x360).readS32()!==0||
         c.entry.zone<=0||this.context[targetReg].toInt32()!==c.entry.zone)return;
      this.context[targetReg]=ptr(0);
      observed('entry_battle_zone',c.map,{from:0,to:c.entry.zone});
     }catch(e){failure(e);}
    }));
   }
   // An active mission can make the native getter use the current cache
   // even while its selected-difficulty flag stays set.
   // Native 782063 has cached-current and direct field-current writes.
   for(const [offset,expected] of [[70012181,"8937488bc7488b5c2438488b74244048"],[70012233,"890f488b5c2438488b7424404883c420"]]) {
    const actual=Array.from(new Uint8Array(base.add(offset).readByteArray(16)),v=>v.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Waypoint current-output signature mismatch');
    hooks.push(Interceptor.attach(base.add(offset),function(){
     const read=scopes.get(this.threadId)?.cachedRead;
     if(read&&this.context.rsp.add(0x28).equals(read.stack)&&
        this.context.rbx.equals(read.model)&&this.context.rdi.equals(read.output))read.used=true;
    }));
   }
   installed=true;
   return {
    scope(call){
     const fromCompare=call.forceCurrent?currentReturn:selectedReturn;
     return call.returnAddress.equals(fromCompare)?scopes.get(call.threadId):null;
    },
    watchCurrentFallback(scope,call){
     if(call.forceCurrent)return;
     call.cachedRead={stack:call.context.rsp,model:call.model,output:call.output,used:false};
     scope.cachedRead=call.cachedRead;
    },
    usedCurrent(scope,call){
     if(call.forceCurrent)return true;
     const read=call.cachedRead;
     if(!read||scope.cachedRead!==read)return false;
     delete scope.cachedRead;
     return read.used;
    },
    refresh(scope,model,output,forced){
     const c=context(model);
     if(!c||!c.account.equals(scope.account)||!c.world.equals(scope.world)||enteredField(c)!==scope.entry)return;
     const current=c.account.add(0x370).readS32(),cached=output.readS32();
     if(!valid(current)||cached===current)return;
     output.writeS32(current);observed(forced?'current_difficulty':'cached_current_difficulty',scope.map,{from:cached,to:current});
    }
   };
  }catch(e){
   installed=false;for(const hook of hooks)try{hook.detach();}catch(_){}
   emit({event:'native_waypoint_context_unavailable',reason:String(e)});return null;
  }
 }
 const waypoint=installWaypointContext();
 function trimHistories(thread,stackPointer){
  const stack=erosionHistories.get(thread)||[];
  // A native exception may unwind without onLeave. An old equal/higher frame
  // must not become a later call's active nested history update.
  while(stack.length&&stack[stack.length-1].stack.compare(stackPointer)<=0)stack.pop();
  if(!stack.length)erosionHistories.delete(thread);
  return stack;
 }
 // Track Initialize's own history-setter call scope; its current city/instance
 // value must not become an explicit public-field difficulty choice.
 Interceptor.attach(base.add(0x42c50f0),{
  onEnter(args){
   this.initialModel=args[0];
   const stack=initializations.get(this.threadId)||[];
   stack.push(this.initialModel);initializations.set(this.threadId,stack);
  },
  onLeave(){
   const stack=initializations.get(this.threadId)||[];stack.pop();
   if(!stack.length)initializations.delete(this.threadId);
  }
 });
 // Keep the original method and type6 argument. Only its field side effect
 // (the default branch shared with type0) is isolated below.
 Interceptor.attach(base.add(0x42c6310),{
  onEnter(args){try{
   const model=args[0],incoming=args[1].toInt32();
   if(model.isNull())return;
   const type=model.add(0x58).readU8();if(type!==0&&type!==6)return;
   const c=context(model);if(!c)return;
   if(type===6){
    if(!valid(incoming)||!valid(c.saved))return;
    const stack=trimHistories(this.threadId,this.context.rsp);
    const outer=[...stack].reverse().find(s=>s.account.equals(c.account)&&s.world.equals(c.world));
    this.erosionHistory={model,account:c.account,world:c.world,incoming,
     saved:outer?outer.saved:c.saved,stack:this.context.rsp,serviceAdjusted:false};
    stack.push(this.erosionHistory);erosionHistories.set(this.threadId,stack);
    return; // Preserve original EBX and all instance-specific native updates.
   }
   const initializing=(initializations.get(this.threadId)||[]).some(item=>item.equals(model));
   // Initialize copies account +370 even in a city, where Normal=1 is valid
   // for the city but is not the saved field choice. Explicit selections pass.
   if(valid(incoming)&&!(initializing&&c.field===false)){lastFieldDifficulty=incoming;return;}
   const difficulty=recover(c);args[1]=ptr(difficulty);
   report('native_field_difficulty_history_guarded',incoming,difficulty);
  }catch(e){failure(e);}},
  onLeave(){
   const state=this.erosionHistory;if(!state)return;
   try{
    const c=context(state.model);
    if(c&&c.account.equals(state.account)&&c.world.equals(state.world)){
     const actual=c.account.add(0x3a0).readS32();
     if(actual===state.incoming&&actual!==state.saved)c.account.add(0x3a0).writeS32(state.saved);
     if(reports++<16)emit({event:'native_field_difficulty_instance_isolated',instance_type:6,
      instance_difficulty:state.incoming,field_difficulty:state.saved,service_argument_guarded:state.serviceAdjusted});
    }
   }catch(e){failure(e);}finally{
    const stack=erosionHistories.get(this.threadId)||[];
    const index=stack.indexOf(state);if(index>=0)stack.splice(index,1);
    if(!stack.length)erosionHistories.delete(this.threadId);
   }
  }
 });
 // Exact vcall [rax+318]. RDX is the field service's int; EBX remains the
 // original instance value used by the rest of the native history method.
 // This is an instruction probe: a call listener would also trap a return.
 Interceptor.attach(base.add(0x42c63e0),function(){try{
  const stack=erosionHistories.get(this.threadId)||[],state=stack[stack.length-1];
  if(!state||!this.context.rdi.equals(state.model)||(this.context.rbp.toInt32()&255)!==6||
     this.context.rbx.toInt32()!==state.incoming||this.context.rdx.toInt32()!==state.incoming)return;
  const c=context(state.model);
  if(!c||!c.account.equals(state.account)||!c.world.equals(state.world))return;
  this.context.rdx=ptr(state.saved);state.serviceAdjusted=true;
 }catch(e){failure(e);}});
 Interceptor.attach(base.add(0x42c6210),{
  onEnter(args){try{
   const model=args[0],incoming=args[1].toInt32();
   if(model.isNull()||model.add(0x58).readU8()!==0||!valid(incoming))return;
   const c=context(model);if(!c)return;
   this.fieldSelection={model,incoming,account:c.account,world:c.world,
    source:worldSelectionReturns.has(this.returnAddress.toString())?'world_manual':
     this.returnAddress.equals(instanceSelectionReturn)?'instance':
     this.returnAddress.equals(mapInitialSelect)?'map_bootstrap':'other'};
  }catch(e){failure(e);}},
  onLeave(){try{
   const selection=this.fieldSelection;if(!selection)return;
   const c=context(selection.model);
   if(!c||!c.account.equals(selection.account)||!c.world.equals(selection.world)||
      !selection.model.add(0x68).readU8()||selection.model.add(0x64).readS32()!==selection.incoming)return;
   if(selectedOrigins.size>=128&&!selectedOrigins.has(selection.model.toString()))selectedOrigins.clear();
   selectedOrigins.set(selection.model.toString(),selection);
   if(selection.source==='world_manual')lastFieldDifficulty=selection.incoming;
  }catch(e){failure(e);}}
 });
 // The original G-map cmp is skipped when an instance populated shared
 // selected-valid. Clearing only this stale valid bit reuses native bootstrap.
 // Use an instruction probe here too, never a function-call listener.
 Interceptor.attach(base.add(0x4f0be08),function(){try{
  const model=this.context.rbx;
  if(model.isNull()||model.add(0x58).readU8()!==0||!model.add(0x68).readU8())return;
  const c=context(model);if(!c)return;
  const origin=selectedOrigins.get(model.toString()),selected=model.add(0x64).readS32();
  if(origin&&origin.source==='world_manual'&&origin.incoming===selected&&origin.account.equals(c.account)&&origin.world.equals(c.world))return;
  const field=recover(c);if(!valid(c.saved)||selected===field)return;
  model.add(0x68).writeU8(0);
  report('native_field_difficulty_map_selection_reset',selected,field);
 }catch(e){failure(e);}});
 Interceptor.attach(base.add(0x42c4c10),{
  onEnter(args){
   this.model=args[0];this.output=args[1];this.forceCurrent=!!(args[2].toInt32()&255);
   this.mapInitialRead=this.returnAddress.equals(mapInitialRead);
   const scope=waypoint?.scope(this);
   if(scope){
    this.waypointScope=scope;
    waypoint.watchCurrentFallback(scope,this);
   }
  },
  onLeave(){try{
   if(this.waypointScope&&waypoint.usedCurrent(this.waypointScope,this)){
    if(!this.model.isNull()&&!this.output.isNull()&&this.model.add(0x58).readU8()===0)
     waypoint.refresh(this.waypointScope,this.model,this.output,this.forceCurrent);
    return;
   }
   // Only the world-map bootstrap at 144e1dea9 feeds a forced current value
   // straight into the field selection setter. Other forced-current calls stay native.
   if(this.forceCurrent&&!this.mapInitialRead)return;
   const model=this.model,output=this.output;
   if(model.isNull()||output.isNull()||model.add(0x58).readU8()!==0)return;
   const c=context(model);if(!c)return;
   const leaked=output.readS32();
   if(this.mapInitialRead){
    const difficulty=recover(c);output.writeS32(difficulty);
    if(leaked!==difficulty)report('native_field_difficulty_restored',leaked,difficulty);
    return;
   }
   // A deliberate selection in the open map remains native, including Normal.
   const selected=model.add(0x68).readU8()&&model.add(0x64).readS32();
   if(!this.forceCurrent&&valid(leaked)&&valid(selected)&&selected===leaked){
    return; // Reading the instance's shared cache is not a manual world choice.
   }
   if(valid(leaked)&&c.field!==false){
    return;
   }
   // In a city/instance, even 1 or 2 belongs to the current map. Restore the
   // field history instead of adopting a city default or instance difficulty.
   const difficulty=recover(c);output.writeS32(difficulty);
   // Preserve native current/selected/history caches. This recovery affects
   // only the field-selector/bootstrap result; native setters own the caches.
   if(leaked!==difficulty)report('native_field_difficulty_restored',leaked,difficulty);
  }catch(e){failure(e);}}
 });
 emit({event:'native_field_difficulty_ready',preserves_explicit_world_selection:true,
  isolates_erosion_history:true,g_map_selected_cache:true,field_difficulty_values:[1,2]});
})();

// Optional local observation for 773919. Disabled unless explicitly appended to
// an authorized, isolated run with LAUNCH.waypoint_diagnostic === true.
// Run after the preview.3 gameplay module has attached. The original target
// compare instructions remain owned by that module.
(() => {
  'use strict';
  if (typeof LAUNCH === 'undefined' || LAUNCH.waypoint_diagnostic !== true || LAUNCH.multiplayer) return;

  const base = Process.mainModule.base;
  const signatures = [
    [0x4eede90, '4885d20f841e06000055564157488dac'],
    [0x4eea2d0, '48895424105553574156488bec4883ec'],
    [0x4baf5c0, '48895c2408574883ec20488b01488bd9'],
    [0x6fb7b60, '48895c2408574883ec20488bd9e8ce43'],
    [0x456bbb0, '48895c2408574883ec20448b812c0200'],
    [0x456ba30, '48895c2408574883ec20488bf9e89e41'],
    [0x3c8bbd0, '48895c24084889742410574883ec2048'],
    [0x42ee280, '48895c2408574883ec20c70100000000'],
    [0x4eedec5, '4c8bfa4c8bb2c0030000488bf14d85f6'],
    [0x4eedf06, '4d8b76384d85f60f8482050000488bce'],
    [0x4eedf13, '488bcee845be000084c00f8472050000'],
    [0x4eedf1b, '84c00f847205000048899c24b0040000'],
    [0x4eedf87, '80b86c030000020f84f1040000488bce'],
    [0x4eedf9c, '84c00f84e1040000498bcee8a4fee5fe'],
    [0x4eedfac, '84c00f84d1040000488bcee86475e5fe'],
    [0x4eee042, '41387e3c7406418b4e38eb10498b4628'],
    [0x4eee06a, '488bcee84e15ccff488bc8e8b60a37ff'],
    [0x4eee436, '488bd84885c0743d488bc8e84a94ce01'],
    [0x4eee46e, 'ba48060000488bcbe8a597a0ff488d4c'],
    [0x4eee47b, '488d4c2450e81b9025fc488bbc247804'],
    [0x4eea2f1, '84c00f84db030000488bcfe81f320000'],
    [0x4eea301, '84c00f84cb030000488bcfe8af52ccff'],
    [0x4eea311, '4885c00f84ba030000488bcfe89e52cc'],
    [0x4eea32a, '4885c00f84a10300004889b424900000'],
    [0x4eea37f, '4084f60f8526030000498bd6e8d07400'],
    [0x4eea390, '488bf04885c00f8412030000488bd04c'],
    [0x4eea563, '488bcee8e538e6fe84c00f846b010000'],
    [0x4eea56b, '84c00f846b010000488bcfe8a5afe5fe'],
    [0x4eea600, '385e3c74058b5e38eb0c488b46284885'],
    [0x4eea622, '488b5d304885db7431e8f04abcfe488b'],
    [0x4eea666, 'e84513e6fe488b5dd84885db743a488b'],
    [0x4eea66b, '488b5dd84885db743a488b0d0ddff906'],
    [0x4ef9e11, '3bc3488b5c24307508b0014883c4205f'],
    [0x42c6516, '8b08e86352aeff33f64885c07406488b'],
    [0x42c6542, '8b08e83752aeff4885c07406488b4008'],
  ];
  const fieldMaps = new Set(LAUNCH.field_map_ids || []);
  const allowedMap = id => id === 610001001 || fieldMaps.has(id);
  const hooks = [], frames = new Map(), seen = new Set(), rejections = new Set();
  const rejectionLimit = 8;
  let active = false, remaining = 24, errors = 0;

  function emit(payload) {
    try { send({event:'native_waypoint_gate_observation', ...payload}); } catch (_) {}
  }
  function rejected(mode, reason) {
    const key = mode + ':' + reason;
    if (rejections.size >= rejectionLimit || rejections.has(key)) return;
    rejections.add(key);
    emit({stage:'entry_rejected', mode, reason});
  }
  function error(phase) {
    if (errors++ < 3) emit({stage:'read_error', phase});
  }
  function live(value) {
    return !value.isNull() && !(value.add(8).readU32() & 0x60000030);
  }
  function present(value) {
    return !value.isNull();
  }
  function lowByte(value) {
    return (value.toInt32() & 0xff) !== 0;
  }

  let setupPhase = 'field_catalog', setupRva = null;
  try {
    if (!fieldMaps.size) throw Error('No client field catalog');
    for (const [rva, expected] of signatures) {
      setupPhase = 'signature';
      setupRva = rva;
      const view = new Uint8Array(base.add(rva).readByteArray(16));
      const actual = Array.from(view, b => b.toString(16).padStart(2, '0')).join('');
      if (expected !== actual) throw Error('Unexpected client bytes');
    }

    const fn = (rva, ret, args) => {
      setupPhase = 'native_reader';
      setupRva = rva;
      return new NativeFunction(base.add(rva), ret, args);
    };
    function observe(rva, callbacks) {
      setupPhase = 'attach';
      setupRva = rva;
      hooks.push(Interceptor.attach(base.add(rva), callbacks));
    }
    const ownerOf = fn(0x4baf5c0, 'pointer', ['pointer']);
    const netModeOf = fn(0x6fb7b60, 'int', ['pointer']);
    const accountOf = fn(0x456bbb0, 'pointer', ['pointer']);
    const sessionOf = fn(0x456ba30, 'pointer', ['pointer']);
    const mapOf = fn(0x42ee280, 'pointer', ['pointer', 'pointer']);
    const joinOf = fn(0x3c8bbd0, 'pointer', ['pointer']);
    const joinVtable = base.add(0x9c95248);

    function joinEvidence(system) {
      try {
        const join = joinOf(system);
        if (!live(join)) return {join_state:'unavailable'};
        if (!join.readPointer().equals(joinVtable)) return {join_state:'unexpected_class'};
        return {join_state:'present', join_map:join.add(0x64).readS32(),
          join_subdata_id:join.add(0x68).readS32(), join_subtype:join.add(0x6c).readU8(),
          join_battle_zone:join.add(0x74).readS32(),
          join_pending:join.add(0x150).readU8() !== 0, join_leaving:join.add(0x170).readU8() !== 0};
      } catch (_) {
        return {join_state:'read_error'};
      }
    }

    function accountContext(view) {
      if (!live(view)) return {reason:'view_unavailable'};
      const owner = ownerOf(view);
      if (!live(owner)) return {reason:'owner_unavailable'};
      if (owner.add(0x108).readU8() !== 3) return {reason:'owner_not_local'};
      if (netModeOf(owner) !== 0) return {reason:'not_standalone'};
      const system = owner.add(0x830).readPointer();
      if (!live(system)) return {reason:'account_system_unavailable'};
      const account = accountOf(system);
      if (!live(account)) return {reason:'account_unavailable'};
      if (account.add(0x28).readS64().toString() !== LAUNCH.account_uid)
        return {reason:'account_ownership_mismatch'};
      const worldMap = readWaypointMapTemplateId(mapOf, owner);
      const accountMap = account.add(0x360).readS32();
      if (!allowedMap(accountMap) && !allowedMap(worldMap)) return {reason:'outside_world_map_catalog'};
      const session = sessionOf(system);
      const cachedRow = base.add(0xbe59be8).readPointer();
      return {account, data:{world_map:worldMap, account_map:accountMap,
        cached_map:present(cachedRow) ? cachedRow.add(8).readS32() : null,
        online_state:live(session) ? session.add(0x70).readS32() : null,
        account_subdata_id:account.add(0x368).readS32(),
        account_subtype:account.add(0x36c).readU8(), account_difficulty:account.add(0x370).readS32(),
        account_battle_zone:account.add(0x374).readS32(),
        has_pawn:present(owner.add(0x298).readPointer()), ...joinEvidence(system)}};
    }

    function entityEvidence(entity) {
      if (!live(entity)) return {present:false};
      const definition = entity.add(0x28).readPointer();
      const direct = entity.add(0x3c).readU8() !== 0;
      const defined = present(definition);
      return {present:true, type:defined ? definition.add(0x28).readU8() : null,
        map:direct ? entity.add(0x38).readS32() : defined ? definition.add(0x34).readS32() : null,
        map_source:direct ? 'entity' : defined ? 'definition' : 'unavailable'};
    }

    function begin(rva, mode, stackBytes) {
      observe(rva, {
        onEnter(args) {
          if (!active || !remaining) return;
          let stack = frames.get(this.threadId);
          if (stack) {
            while (stack.length && stack[stack.length - 1].sp.compare(this.context.rsp) <= 0) stack.pop();
            if (!stack.length) frames.delete(this.threadId);
          }
          if ((!stack?.length && frames.size >= 12) || stack?.length >= 8) return;
          try {
            const identity = accountContext(args[0]);
            if (identity.reason) return rejected(mode, identity.reason);
            const data = {mode, ...identity.data};
            if (mode === 'hint') data.tooltip_present = present(args[1]);
            else data.initial_target = entityEvidence(args[1]);
            const frame = {sp:this.context.rsp, body:this.context.rsp.sub(stackBytes),
              account:identity.account, data};
            stack = frames.get(this.threadId) || [];
            stack.push(frame);
            frames.set(this.threadId, stack);
            this.frame = frame;
          } catch (_) {
            error(mode + '_entry');
          }
        },
        onLeave() {
          const frame = this.frame;
          if (!frame) return;
          const stack = frames.get(this.threadId);
          if (stack?.[stack.length - 1] !== frame) return;
          stack.pop();
          if (!stack.length) frames.delete(this.threadId);
          const key = JSON.stringify(frame.data);
          if (remaining && !seen.has(key)) {
            seen.add(key);
            remaining--;
            emit({stage:'result', ...frame.data});
          }
        },
      });
    }

    function mark(rva, mode, nesting, use) {
      observe(rva, function () {
        if (!active || !remaining) return;
        const stack = frames.get(this.threadId);
        const frame = stack?.[stack.length - 1];
        if (!frame || (mode && frame.data.mode !== mode) ||
            !this.context.rsp.equals(frame.body.sub(nesting))) return;
        try {
          use(frame.data, this.context, frame.account);
        } catch (_) {
          error(rva.toString(16));
        }
      });
    }

    function beforeTargetMap(d, cpu, expectedAccount, accountRegister, entityRegister) {
      const account = cpu[accountRegister];
      d.target_map_route = 'entered';
      if (!account.equals(expectedAccount)) {
        d.target_map_route = 'account_scope_changed';
        return;
      }
      const target = entityEvidence(cpu[entityRegister]);
      d.target_map_candidate = target.map ?? null;
      d.target_map_candidate_source = target.map_source ?? 'unavailable';
      d.target_map_account_operand = account.add(0x360).readS32();
      d.target_map_matches = false;
    }

    function afterTargetMap(d, cpu, operandRegister) {
      if (d.target_map_route === 'account_scope_changed') return;
      if (d.target_map_route !== 'entered') {
        d.target_map_route = 'bypassed';
        return;
      }
      d.target_map_compared = cpu[operandRegister].toInt32();
      d.target_map_matches = true;
    }

    begin(0x4eede90, 'hint', 0x498);
    begin(0x4eea2d0, 'toggle', 0x88);

    mark(0x4eedec5, 'hint', 0, (d, cpu) => {d.widget_present = present(cpu.rdx.add(0x3c0).readPointer());});
    mark(0x4eedf06, 'hint', 0, d => {d.entity_widget_type_accepted = true;});
    mark(0x4eedf13, 'hint', 0, (d, cpu) => {d.target = entityEvidence(cpu.r14);});
    mark(0x4eedf1b, 'hint', 0, (d, cpu) => {d.map_matches = lowByte(cpu.rax);});
    mark(0x4eedf87, 'hint', 0, (d, cpu) => {d.hint_subtype_allowed = cpu.rax.add(0x36c).readU8() !== 2;});
    mark(0x4eedf9c, 'hint', 0, (d, cpu) => {d.difficulty_matches = lowByte(cpu.rax);});
    mark(0x4eedfac, 'hint', 0, (d, cpu) => {d.entity_eligible = lowByte(cpu.rax);});
    mark(0x4eee042, 'hint', 0, (d, cpu, account) => {beforeTargetMap(d, cpu, account, 'rdx', 'r14');});
    mark(0x4eee06a, 'hint', 0, (d, cpu) => {afterTargetMap(d, cpu, 'rcx');});
    mark(0x4eee436, 'hint', 0, (d, cpu) => {d.prompt_panel_present = present(cpu.rax);});
    mark(0x4eee46e, 'hint', 0, d => {d.prompt_registration_called = true;});
    mark(0x4eee47b, 'hint', 0, (d, cpu) => {
      if (d.prompt_registration_called) d.prompt_widget_returned = present(cpu.rax);
    });

    mark(0x4eea2f1, 'toggle', 0, (d, cpu) => {d.map_matches = lowByte(cpu.rax);});
    mark(0x4eea301, 'toggle', 0, (d, cpu) => {d.difficulty_matches = lowByte(cpu.rax);});
    mark(0x4eea311, 'toggle', 0, (d, cpu) => {d.map_owner_present = present(cpu.rax);});
    mark(0x4eea32a, 'toggle', 0, (d, cpu) => {d.waypoint_manager_present = present(cpu.rax);});
    mark(0x4eea37f, 'toggle', 0, (d, cpu) => {d.cancelled_same_target = lowByte(cpu.rsi);});
    mark(0x4eea390, 'toggle', 0, (d, cpu) => {d.resolved_target_present = present(cpu.rax);});
    mark(0x4eea563, 'toggle', 0, (d, cpu) => {d.target = entityEvidence(cpu.rsi);});
    mark(0x4eea56b, 'toggle', 0, (d, cpu) => {d.entity_eligible = lowByte(cpu.rax);});
    mark(0x4eea600, 'toggle', 0, (d, cpu, account) => {beforeTargetMap(d, cpu, account, 'rcx', 'rsi');});
    mark(0x4eea622, 'toggle', 0, (d, cpu) => {afterTargetMap(d, cpu, 'rbx');});
    mark(0x4eea666, 'toggle', 0, d => {d.placement_called = true;});
    mark(0x4eea66b, 'toggle', 0, (d, cpu) => {
      const manager = cpu.rbp.add(0x40).readPointer();
      if (d.placement_called && live(manager)) d.manager_marker_present = present(manager.add(0x90).readPointer());
    });

    // Map comparator adds a call return slot, push RDI and 0x20 stack.
    mark(0x4ef9e11, null, 0x30, (d, cpu) => {
      d.native_current_map = cpu.rax.toInt32();
      d.native_view_map = cpu.rbx.toInt32();
    });
    // The difficulty wrapper tail-jumps after restoring its original stack.
    mark(0x42c6516, null, 0x30, (d, cpu) => {d.native_selected_difficulty = cpu.rax.readS32();});
    mark(0x42c6542, null, 0x30, (d, cpu) => {d.native_current_difficulty = cpu.rax.readS32();});

    active = true;
    emit({stage:'ready', maximum_unique_rows:remaining, maximum_entry_rejections:rejectionLimit});
  } catch (_) {
    active = false;
    for (const hook of hooks) {
      try { hook.detach(); } catch (_) {}
    }
    emit({stage:'unavailable', phase:setupPhase, rva:setupRva});
  }
})();
