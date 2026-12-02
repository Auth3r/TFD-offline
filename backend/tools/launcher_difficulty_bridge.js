// Keep the field selector separate from the current city/instance difficulty.
// 773919: erosion's history setter shares the field slot. Preserve its
// instance value and let the original G-map bootstrap restore the field choice.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.fieldDifficultyBridgeVerified!==true)
  throw Error('773919 field difficulty signatures were not verified before hooks');
 if(LauncherEntrySignatures.erosionDifficultyIsolationVerified!==true)
  throw Error('773919 erosion/field isolation signatures were not verified before hooks');
 const base=Process.mainModule.base;
 const playerOf=new NativeFunction(base.add(0x7a1a800),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const worldGetters=new Map(),fieldMaps=new Set(LAUNCH.field_map_ids||[]);
 const initializations=new Map(),erosionHistories=new Map(),selectedOrigins=new Map();
 const mapInitialRead=base.add(0x4e1deae),mapInitialSelect=base.add(0x4e1deb8);
 // World slot delegate and its two confirmation handlers. Instance UI's
 // separate 4e2f49e return is not an explicit world choice.
 const worldSelectionReturns=new Set([0x4e161f0,0x481e918,0x481f6ca].map(rva=>base.add(rva).toString()));
 const instanceSelectionReturn=base.add(0x4e2f49e);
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
  const pc=playerOf(world);
  if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const component=pc.add(0x830).readPointer();if(component.isNull())return null;
  const account=accountOf(component);
  if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  const saved=account.add(0x3a0).readS32();
  if(!valid(lastFieldDifficulty)&&valid(saved))lastFieldDifficulty=saved;
  const map=account.add(0x360).readS32(),subtype=account.add(0x36c).readU8();
  // IDs come from the current native M1MapData table, not an independent list.
  const field=fieldMaps.size&&map>0?fieldMaps.has(map)&&subtype===0:null;
  return {account,saved,field,world,pc,map,component};
 }
 function recover(c){
  return valid(lastFieldDifficulty)?lastFieldDifficulty:(valid(c.saved)?c.saved:1);
 }
 function emit(value){try{send(value);}catch(_){}}
 function report(event,from,to){if(reports++<16)emit({event,account_uid:LAUNCH.account_uid,from,to});}
 function failure(e){if(errors++<3)emit({event:'native_field_difficulty_error',error:String(e)});}

 function installWaypointContext(){
  if(LAUNCH.multiplayer)return null;
  const hooks=[], scopes=new Map(), currentReturn=base.add(0x422b482);
  let installed=false, observations=0;
  try{
   const pins=[[0x4e02a40,'40574883ec20488bf9e8d2efccff4885'],[0x4e02b10,'48895c2408574883ec30488bf9e8feee'],
    [0x4e03af6,'e845efffff84c00f847205000048899c'],[0x4e03b77,'e894efffff84c00f84e1040000498bce'],
    [0x4dff6fc,'e83f33000084c00f84db030000488bcf'],[0x4dff70c,'e8ff33000084c00f84cb030000488bcf'],
    [0x422b47d,'e8eee6ffff8b08e8f768b1ff4885c074'],[0x424cd00,'48895c2408574883ec20c70100000000'],
    [0x38da3f0,'4c8bdc4883ec78488b05ca7c3f084885'],[0x4ad1a20,'48895c2408574883ec20488b01488bd9'],
    [0x3c26bb0,'48895c24084889742410574883ec2048']];
   for(const [offset,expected] of pins){
    const actual=Array.from(new Uint8Array(base.add(offset).readByteArray(16)),n=>n.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Unexpected waypoint instruction at '+offset.toString(16));
   }
   const mapWidgetClass=new NativeFunction(base.add(0x38da3f0),'pointer',[]);
   const mapOf=new NativeFunction(base.add(0x424cd00),'pointer',['pointer','pointer']);
   const mapOwner=new NativeFunction(base.add(0x4ad1a20),'pointer',['pointer']);
   const joinControllerOf=new NativeFunction(base.add(0x3c26bb0),'pointer',['pointer']),joinVtable=base.add(0x9b6fdf0);
   const mapHint=base.add(0x4e03afb),mapAction=base.add(0x4dff701);
   const difficultyHint=base.add(0x4e03b7c),difficultyAction=base.add(0x4dff711);

   function settled(c){
    if(c.account.add(0x368).readS32()||c.pc.add(0x298).readPointer().isNull())return false;
    const join=joinControllerOf(c.component);
    return !join.isNull()&&join.readPointer().equals(joinVtable)&&!(join.add(8).readU32()&0x60000030)&&
     !join.add(0x150).readU8()&&!join.add(0x170).readU8();
   }

   // Use the map row and type check the original tooltip uses, then match it
   // to the actual GameState and authenticated Account state of the player.
   function sameField(view){
    const c=context(view);
    if(!c||c.field!==true||!mapOwner(view).equals(c.pc)||!settled(c))return null;
    const widget=view.add(0x3c0).readPointer(),klass=mapWidgetClass();
    if(widget.isNull()||klass.isNull())return null;
    const type=widget.add(0x10).readPointer(),depth=klass.add(0x38).readS32();
    if(type.isNull()||depth<0||depth>=128||type.add(0x38).readS32()<depth)return null;
    const supers=type.add(0x30).readPointer();
    if(supers.isNull()||!supers.add(depth*8).readPointer().equals(klass.add(0x30)))return null;
    const info=widget.add(0x38).readPointer();if(info.isNull())return null;
    const definition=info.add(0x28).readPointer();if(definition.isNull())return null;
    const row=definition.add(0x28).readPointer();if(row.isNull()||row.add(8).readS32()!==c.map)return null;
    return mapOf(Memory.alloc(4),c.pc).readS32()===c.map?c:null;
   }
   function observed(phase,map,values={}){
    if(observations++<12)emit({event:'native_waypoint_context_corrected',phase,map_template_id:map,...values});
   }
   hooks.push(Interceptor.attach(base.add(0x4e02a40),{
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
   hooks.push(Interceptor.attach(base.add(0x4e02b10),{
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
   installed=true;
   return {
    scope(call){return call.returnAddress.equals(currentReturn)?scopes.get(call.threadId):null;},
    refresh(scope,model,output){
     const c=context(model);
     if(!c||c.field!==true||c.map!==scope.map||!c.account.equals(scope.account)||!c.world.equals(scope.world)||!settled(c))return;
     const current=c.account.add(0x370).readS32(),cached=output.readS32();
     if(!valid(current)||cached===current)return;
     output.writeS32(current);observed('current_difficulty',c.map,{from:cached,to:current});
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
 Interceptor.attach(base.add(0x422a010),{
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
 Interceptor.attach(base.add(0x422b250),{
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
 Interceptor.attach(base.add(0x422b320),function(){try{
  const stack=erosionHistories.get(this.threadId)||[],state=stack[stack.length-1];
  if(!state||!this.context.rdi.equals(state.model)||(this.context.rbp.toInt32()&255)!==6||
     this.context.rbx.toInt32()!==state.incoming||this.context.rdx.toInt32()!==state.incoming)return;
  const c=context(state.model);
  if(!c||!c.account.equals(state.account)||!c.world.equals(state.world))return;
  this.context.rdx=ptr(state.saved);state.serviceAdjusted=true;
 }catch(e){failure(e);}});
 Interceptor.attach(base.add(0x422b140),{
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
 Interceptor.attach(base.add(0x4e1de98),function(){try{
  const model=this.context.rbx;
  if(model.isNull()||model.add(0x58).readU8()!==0||!model.add(0x68).readU8())return;
  const c=context(model);if(!c)return;
  const origin=selectedOrigins.get(model.toString()),selected=model.add(0x64).readS32();
  if(origin&&origin.source==='world_manual'&&origin.incoming===selected&&origin.account.equals(c.account)&&origin.world.equals(c.world))return;
  const field=recover(c);if(!valid(c.saved)||selected===field)return;
  model.add(0x68).writeU8(0);
  report('native_field_difficulty_map_selection_reset',selected,field);
 }catch(e){failure(e);}});
 Interceptor.attach(base.add(0x4229b70),{
  onEnter(args){
   this.model=args[0];this.output=args[1];this.forceCurrent=!!(args[2].toInt32()&255);
   this.mapInitialRead=this.returnAddress.equals(mapInitialRead);
   if(this.forceCurrent)this.waypointScope=waypoint?.scope(this);
  },
  onLeave(){try{
   if(this.waypointScope){
    if(!this.model.isNull()&&!this.output.isNull()&&this.model.add(0x58).readU8()===0)
     waypoint.refresh(this.waypointScope,this.model,this.output);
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
