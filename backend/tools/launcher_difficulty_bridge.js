// Keep the field selector separate from the current city/instance difficulty.
// 773919 port: bounded old/target initialize, getter, setter and exact
// map-bootstrap caller match; preserve the reviewed field-selector behavior.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.fieldDifficultyBridgeVerified!==true)
  throw Error('773919 field difficulty signatures were not verified before hooks');
 const base=Process.mainModule.base;
 const playerOf=new NativeFunction(base.add(0x7a1a800),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const worldGetters=new Map(),fieldMaps=new Set(LAUNCH.field_map_ids||[]);
 const initializations=new Map(),mapInitialRead=base.add(0x4e1deae);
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
  return {account,saved,field};
 }
 function recover(c){
  return valid(lastFieldDifficulty)?lastFieldDifficulty:(valid(c.saved)?c.saved:1);
 }
 function report(event,from,to){
  if(reports++<16)send({event,account_uid:LAUNCH.account_uid,from,to});
 }
 function failure(e){if(errors++<3)send({event:'native_field_difficulty_error',error:String(e)});}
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
 // Keep the original history setter, service request and notification paths.
 // Instance-only values must never overwrite field history (account +3a0).
 Interceptor.attach(base.add(0x422b250),{
  onEnter(args){try{
   const model=args[0],incoming=args[1].toInt32();
   if(model.isNull()||model.add(0x58).readU8()!==0)return;
   const c=context(model);if(!c)return;
   const initializing=(initializations.get(this.threadId)||[]).some(item=>item.equals(model));
   // Initialize copies account +370 even in a city, where Normal=1 is valid
   // for the city but is not the saved field choice. Explicit selections pass.
   if(valid(incoming)&&!(initializing&&c.field===false)){lastFieldDifficulty=incoming;return;}
   const difficulty=recover(c);args[1]=ptr(difficulty);
   report('native_field_difficulty_history_guarded',incoming,difficulty);
  }catch(e){failure(e);}}
 });
 Interceptor.attach(base.add(0x4229b70),{
  onEnter(args){
   this.model=args[0];this.output=args[1];this.forceCurrent=!!(args[2].toInt32()&255);
   this.mapInitialRead=this.returnAddress.equals(mapInitialRead);
  },
  onLeave(){try{
   // Only the world-map bootstrap at 144e1dea9 feeds a forced current value
   // straight into the field selection setter. Other forced-current calls stay native.
   if(this.forceCurrent&&!this.mapInitialRead)return;
   const model=this.model,output=this.output;
   if(model.isNull()||output.isNull()||model.add(0x58).readU8()!==0)return;
   const c=context(model);if(!c)return;
   const leaked=output.readS32();
   // A deliberate selection in the open map remains native, including Normal.
   const selected=model.add(0x68).readU8()&&model.add(0x64).readS32();
   if(!this.forceCurrent&&valid(leaked)&&valid(selected)&&selected===leaked){
    lastFieldDifficulty=leaked;return;
   }
   if(valid(leaked)&&c.field!==false){
    if(c.field===true)lastFieldDifficulty=leaked;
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
 send({event:'native_field_difficulty_ready',preserves_explicit_world_selection:true,field_difficulty_values:[1,2]});
})();
