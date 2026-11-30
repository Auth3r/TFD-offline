// Apply committed equipment on the game thread; confirm the pawn's equipment,
// not merely the account cache that the stock handler updates first.
(() => {
 'use strict';const image=Process.mainModule.base;
 const accountOf=new NativeFunction(image.add(0x44c0f20),'pointer',['pointer']);
 const serviceOf=new NativeFunction(image.add(0x455cda0),'pointer',['pointer']);
 const netMode=new NativeFunction(image.add(0x6ebefd0),'int',['pointer']);
 const componentOf=new NativeFunction(image.add(0x3c64240),'pointer',['pointer']);
 const wornAt=new NativeFunction(image.add(0x4107df0),'pointer',['pointer','uint8']);
 const findItem=new NativeFunction(image.add(0x4106af0),'pointer',['pointer','uint8','int64']);
 const applyChanges=new NativeFunction(image.add(0x44e7ef0),'void',['pointer','pointer']);
 const playerInterfaceClass=new NativeFunction(image.add(0x3677240),'pointer',[]);
 const playerInterfaceOf=new NativeFunction(image.add(0x52d7d20),'pointer',['pointer','pointer']);
 const reactorElement=new NativeFunction(image.add(0x41fb820),'uint8',['pointer']);
 const slots=[0,1,2,9,10,11,12,13],componentSlots=[9,10,11,12,13];
 let nextToken=0,currentRoom=null;const lanes=new Map();
 function roomNow(){return typeof LauncherMultiplayerRoom!=='undefined'&&LauncherMultiplayerRoom?LauncherMultiplayerRoom.status().room:null;}
 function allowed(uid,room){return !!room&&room===roomNow()&&LauncherMultiplayerRoom.owns(uid);}
 function lane(uid){
  const room=roomNow();if(room!==currentRoom){lanes.clear();currentRoom=room;}
  if(uid!==LAUNCH.account_uid&&!allowed(uid,room))return null;
  if(!lanes.has(uid)){if(lanes.size>=4)return null;lanes.set(uid,createLane(uid,room));}
  return lanes.get(uid);
 }
 function createLane(accountUid,roomToken){
 const emit=e=>{if(accountUid===LAUNCH.account_uid)send({...e,account_uid:accountUid});
  else if(e.event.endsWith('_error'))send({event:'native_multiplayer_owned_error',session:LAUNCH.multiplayer.native_session,
   room:roomToken,account_uid:accountUid,phase:'selection'});};
 let snapshot=null,notified=null,pending=false,revision=-1,key=null,failed=false,initializePawn=true,lastAttempt=-Infinity;
 let queuedAt=0,applyAttempts=0,slowReported=false,lastPoll=0,lastResync=-Infinity,waitReason="world",retryAt=0,lastError=null;
 const delivered=new Map(),appliedAt=new Map();
 let syncToken=0,applying=false,awaitingSnapshot=false;
 function requestSnapshot(reason){
  // Every reply must belong to a query made AFTER the latest successful ACK.
  // An older SQL snapshot may already be in the host/Frida queue at that point.
  awaitingSnapshot=true;pending=false;lastResync=Date.now();
  syncToken=++nextToken;
  if(accountUid!==LAUNCH.account_uid)send({event:'native_multiplayer_owned_query',
   session:LAUNCH.multiplayer.native_session,room:roomToken,account_uid:accountUid,kind:'selection',sync_token:syncToken});
  else emit({event:'native_equipment_selection_ready',reason,sync_token:syncToken});
 }
 function applyRows(component,changes){
  if(applying)throw Error('Reentrant equipment update');
  const rows=Memory.alloc(changes.length*16),message=Memory.alloc(24);
  rows.writeByteArray(new Uint8Array(changes.length*16));message.writeByteArray(new Uint8Array(24));
  changes.forEach((r,i)=>{rows.add(i*16).writeS64(int64(r.uid));rows.add(i*16+8).writeU8(r.slot);});
  message.writeS64(int64(accountUid));message.add(8).writePointer(rows);
  message.add(16).writeS32(changes.length);message.add(20).writeS32(changes.length);
  applying=true;try{applyChanges(component,message);}finally{applying=false;}
 }
 function equipContext(component){
  if(component.isNull()||!component.readPointer().add(0x3e0).readPointer().equals(image.add(0x44e7ee0)))return null;
  const service=serviceOf(component);if(service.isNull())return null;
  const owner=service.add(0x98).readPointer();
  if(owner.isNull())return null;
  const role=owner.add(0x108).readU8(),mode=netMode(owner);
  if(!((role===3&&(mode===0||mode===2))||(role===2&&mode===3))||
     (mode!==0&&!allowed(accountUid,roomToken)))return null;
  const account=accountOf(service);if(account.isNull()||account.add(0x28).readS64().toString()!==accountUid)return null;
  const selected=account.add(0x2e0).readPointer();if(selected.isNull()||selected.add(0x30).readS64().compare(int64(0))<=0)return null;
  const pc=service.add(0x7b0).readPointer();if(pc.isNull())return null;
  let inv=account.add(0x318).readPointer();if(inv.isNull())inv=account.add(0x310).readPointer();
  return inv.isNull()?null:{service,inv,pawn:pc.add(0x298).readPointer()};
 }
 // The native callbacks at 44e67a0/44e6860 invoke this wrapper ONLY after
 // successful equip/unequip replies. ClientReceiveEquipItem itself is a no-op
 // in this build: the normal backend supplies a separate wearing notification.
 // Supply that notification at the ACK, even for a repeated identical choice.
 const ack={
  onEnter(a){this.change=null;try{
   const slot=a[2].toUInt32()&255,equip=(a[3].toUInt32()&255)!==0;
   if(!slots.includes(slot))return;
   const context=equipContext(a[0]);if(context===null)return;
   this.change={component:a[0],slot,equip,uid:equip?int64(a[1].toString()).toString():'0'};
  }catch(e){emit({event:'native_equipment_selection_error',phase:'ack_capture',error:String(e)});}},
  onLeave(){const change=this.change;if(!change)return;
   requestSnapshot('equip_ack');
   try{
    const context=equipContext(change.component);if(context===null)return;
    const {inv,pawn}=context,{slot,uid,equip}=change;
    if(equip&&findItem(inv,2,int64(uid)).isNull())return; // Inventory delta still in flight.
    const changes=[{slot,uid}],previous=equip?slots.find(s=>s!==slot&&worn(inv,s)===uid):undefined;
    if(previous!==undefined){
     const displaced=worn(inv,slot);changes.push({slot:previous,uid:displaced});
     // Native removal is keyed by UID. Remove both old slots before a swap,
     // otherwise removing the second slot can remove the newly equipped item.
     applyRows(change.component,changes.map(r=>({slot:r.slot,uid:'0'})));
    }
    applyRows(change.component,changes);
    let ready=false;try{ready=!pawn.isNull()&&pawnState(pawn)!==null;}catch(_){}
    for(const r of changes){if(ready||r.slot>=9)delivered.set(r.slot,r.uid);else delivered.delete(r.slot);appliedAt.delete(r.slot);}
    if(!ready)initializePawn=true;
    lastAttempt=-Infinity;lastPoll=-Infinity;
    emit({event:'native_equipment_ack_applied',slot,uid,swapped_slot:previous??null,component_ready:ready});
   }catch(e){emit({event:'native_equipment_selection_error',phase:'ack_apply',error:String(e)});}
  }
 };
 function receive(m){try{
  const p=m.payload;if(p.account_uid!==accountUid)return;
  if(accountUid!==LAUNCH.account_uid&&(p.room!==roomToken||!allowed(accountUid,roomToken)))return;
  if(p.sync_token===undefined){requestSnapshot('server_update');return;}
  if(p.sync_token!==syncToken)return;
  if(!/^(0|[1-9][0-9]{0,18})$/.test(p.character_uid)||BigInt(p.character_uid)>9223372036854775807n)throw Error('Missing persisted character identity');if(p.account_uid!==accountUid||!Number.isSafeInteger(p.revision)||p.revision<0||!Array.isArray(p.wearing)||p.wearing.length>slots.length)throw Error('Selection envelope mismatch');
  const seenSlots=new Set(),seenItems=new Set();
  for(const r of p.wearing){if(!slots.includes(r.slot)||!/^([1-9][0-9]{0,18})$/.test(r.uid)||BigInt(r.uid)>9223372036854775807n||seenSlots.has(r.slot)||seenItems.has(r.uid))throw Error('Invalid wearing snapshot');seenSlots.add(r.slot);seenItems.add(r.uid);}
  if(p.character_uid==='0'){
   // Before procedure 2006 the original prologue owns its temporary loadout.
   snapshot=null;notified=null;pending=false;revision=-1;awaitingSnapshot=false;delivered.clear();
   emit({event:'native_equipment_selection_deferred',reason:'tutorial_character_not_committed'});
 }else if(p.revision>=revision){
  if(!snapshot||p.revision!==revision||p.character_uid!==snapshot.character_uid||JSON.stringify(p.wearing)!==JSON.stringify(snapshot.wearing)){queuedAt=Date.now();applyAttempts=0;slowReported=false;appliedAt.clear();lastAttempt=-Infinity;}
  if(!snapshot||p.character_uid!==snapshot.character_uid)delivered.clear();
  revision=p.revision;snapshot=p;pending=true;awaitingSnapshot=false;failed=false;retryAt=0;lastPoll=-Infinity;
 }
 }catch(e){emit({event:'native_equipment_selection_error',error:String(e)});}}
 function worn(inv,slot){const item=wornAt(inv,slot);return item.isNull()?'0':item.add(0x40).readS64().toString();}
 function pawnState(pawn){
  // IM1OnlineServicePlayerInterface can exist before the tutorial pawn is ready.
  // Its stock +0x30 handler returns immediately unless the pawn has authority.
  if(pawn.add(0x108).readU8()!==3)return null;
  const player=playerInterfaceOf(pawn,playerInterfaceClass());if(player.isNull())return null;
  if(!player.equals(pawn.add(0xd10))||!player.readPointer().add(0x30).readPointer().equals(image.add(0x3ee3210)))throw Error('Unexpected player equipment interface');
  // a601a30d: 143ee261b/27db, 143ee280c and 143ee2847 read these
  // fields relative to IM1OnlineServicePlayerInterface (pawn + 0xd10).
  const equipment=player.add(0x538).readPointer(),weapons=player.add(0x548).readPointer(),refresh=player.add(0x550).readPointer();
  if(equipment.isNull()||weapons.isNull()||refresh.isNull())return null;
  if(!equipment.add(0x98).readPointer().equals(pawn)||!weapons.add(0x4f0).readPointer().equals(pawn))return null;
  const rows=equipment.add(0xd0).readPointer(),count=equipment.add(0xd8).readS32();
  if(rows.isNull()||count===0||equipment.add(0xe8).readPointer().isNull())return {equipment,rows:new Map()};
  if(count<0||count>32)throw Error('Invalid player equipment slot count');
  const map=new Map();for(let i=0;i<count;i++){const row=rows.add(i*40),slot=row.add(32).readU8();if(map.has(slot))throw Error('Duplicate player equipment slot');map.set(slot,row);}
  return {equipment,rows:map};
 }
 function pawnMatches(state,desired,inv,checkSlots=componentSlots){
  for(const slot of checkSlots){
   const row=state.rows.get(slot),uid=desired.get(slot)||'0';if(!row)return false;const tid=row.add(8).readS32();
   if(uid==='0'){if(tid!==0)return false;continue;}
   const item=findItem(inv,2,int64(uid));
   if(item.isNull()||row.readU64().toString()!==String(item.add(0xc).readU32())||tid!==item.add(0x48).readS32())return false;
   if(slot===9&&state.equipment.add(0xf8).readU8()!==reactorElement(item))return false;
  }
  return true;
 }
 function tick(self){
  if(applying)return;
  // A remote component must not consume the local player's polling budget.
  if(LAUNCH.multiplayer&&self.add(0xf0).readS64().toString()!==accountUid)return;
  const tickNow=Date.now();if(tickNow-lastPoll<(pending?100:1000))return;lastPoll=tickNow;
  try{
   waitReason="world";
   const state=self.add(0x98).readPointer();
   if(state.isNull()){key=null;return;}
   const role=state.add(0x108).readU8(),mode=netMode(state);
   if(!((role===3&&(mode===0||mode===2))||(role===2&&mode===3))||
      (mode!==0&&!allowed(accountUid,roomToken))){key=null;return;}
   const account=accountOf(self);if(account.isNull()||account.add(0x28).readS64().toString()!==accountUid)return;waitReason='player_pawn';
   const pc=self.add(0x7b0).readPointer();if(pc.isNull())return;const pawn=pc.add(0x298).readPointer();if(pawn.isNull())return;
   let inv=account.add(0x318).readPointer();if(inv.isNull())inv=account.add(0x310).readPointer();if(inv.isNull())return;
   const component=componentOf(self);if(component.isNull()||!component.readPointer().add(0x3e0).readPointer().equals(image.add(0x44e7ee0)))throw Error('Unexpected equipment component');
   const current=self.toString()+':'+inv.toString()+':'+pawn.toString()+':'+pawn.add(12).readU32();
   if(key!==current){key=current;snapshot=null;notified=null;pending=false;initializePawn=true;failed=false;delivered.clear();appliedAt.clear();lastResync=tickNow;lastAttempt=-Infinity;retryAt=0;lastError=null;requestSnapshot('world_ready');return;}
   if(awaitingSnapshot){if(tickNow-lastResync>=3000)requestSnapshot('reply_timeout');return;}
   if(snapshot===null)return;
   if(failed&&tickNow<retryAt){waitReason="native_retry";return;}failed=false;
   const p=snapshot,selected=account.add(0x2e0).readPointer();
   // A late response for a saved character must never overwrite a tutorial or
   // preview pawn, even when account and inventory pointers have not changed.
   waitReason='character_identity';if(selected.isNull()||selected.add(0x30).readS64().toString()!==p.character_uid)return;
   const desired=new Map(p.wearing.map(r=>[r.slot,r.uid]));
   if(role===2){
    // The guest owns its UI cache; the listen host owns pawn equipment.
    // Calling the original cache handler does not grant pawn authority.
    const changes=[];
    for(const slot of slots){const uid=desired.get(slot)||'0';
     if(uid!=='0'&&findItem(inv,2,int64(uid)).isNull())return;
     if(worn(inv,slot)!==uid||delivered.get(slot)!==uid)changes.push({slot,uid});}
    if(changes.some(r=>r.uid!=='0'&&slots.some(slot=>slot!==r.slot&&worn(inv,slot)===r.uid)))
     applyRows(component,changes.map(r=>({slot:r.slot,uid:'0'})));
    if(changes.length)applyRows(component,changes);
    if(slots.some(slot=>worn(inv,slot)!==(desired.get(slot)||'0')))return;
    for(const slot of slots)delivered.set(slot,desired.get(slot)||'0');
    pending=false;initializePawn=false;notified=p;
    emit({event:'native_equipment_selection_applied',revision:p.revision,changes:changes.length,
     pawn_equipment_verified:false,replicated_pawn:true,wearing:p.wearing});return;
   }
   waitReason='equipment_components';const actual=pawnState(pawn);if(actual===null)return;
   const accountMatches=slots.every(slot=>worn(inv,slot)===(desired.get(slot)||'0'));
   const actorMatches=pawnMatches(actual,desired,inv);
   if(!pending&&accountMatches&&actorMatches)return;
   // Wait for the new server snapshot during a player-initiated equipment swap.
   if(!pending&&!accountMatches){waitReason='waiting_for_snapshot';if(tickNow-lastResync>=1000){lastResync=tickNow;requestSnapshot(waitReason);}return;}
   const now=Date.now();if(now-lastAttempt<500)return;
   const changes=[];
   // Native/cache updates may finish before this committed snapshot arrives.
   // Data equality alone cannot acknowledge the open inventory UI. Compare to
   // the last snapshot delivered through the stock wearing-change handler,
   // whose +0x88 delegate updates UI listeners (including removed items).
   // Keep only eight persisted IDs; identical snapshots/revisions do not re-apply gear.
   const notificationSlots=[];
   for(const slot of slots){
    const uid=desired.get(slot)||'0';
    if(uid!=='0'&&findItem(inv,2,int64(uid)).isNull()){waitReason='inventory_item_'+slot;continue;}
    if(slot>=9&&!actual.rows.has(slot)){waitReason='component_slot_'+slot;continue;}
    const notifiedUid=delivered.get(slot),needsNotice=pending&&(notifiedUid===undefined?uid!=='0':notifiedUid!==uid);
    const repair=slot>=9?!pawnMatches(actual,desired,inv,[slot]):initializePawn&&notifiedUid===undefined&&uid!=='0';
    if(worn(inv,slot)!==uid||repair||needsNotice){
     waitReason=slot<3?'weapon_slot_'+slot:'component_state_'+slot;
     if(now-(appliedAt.get(slot)||0)<(slot<3?2000:500))continue;
     changes.push({slot,uid});if(needsNotice)notificationSlots.push(slot);
    }
   }
   // Retry a deferred stock application after component initialization/rebuild.
   if(changes.length){
    lastAttempt=now;
    applyAttempts++;
    const moved=changes.filter(r=>r.uid!=='0'&&slots.some(slot=>slot!==r.slot&&worn(inv,slot)===r.uid));
    if(moved.length)applyRows(component,changes.map(r=>({slot:r.slot,uid:'0'})));
    applyRows(component,changes);
    for(const r of changes){delivered.set(r.slot,r.uid);appliedAt.set(r.slot,now);}
   }
   const after=pawnState(pawn);
   if(after===null||slots.some(slot=>worn(inv,slot)!==(desired.get(slot)||'0'))||!pawnMatches(after,desired,inv)){pending=true;return;}
   pending=false;notified=p;lastError=null;const initialized=initializePawn;initializePawn=false;
   emit({event:'native_equipment_selection_applied',revision:p.revision,changes:changes.length,pawn_initialized:initialized,pawn_equipment_verified:true,
    apply_wait_ms:Date.now()-queuedAt,apply_attempts:applyAttempts,notification_slots:notificationSlots,reactor_uid:desired.get(9)||'0',wearing:p.wearing});
  }catch(e){
   // A pawn/component rebuild can invalidate a pointer for one tick. Retry the
   // guarded lookup after a short backoff instead of latching for ten seconds.
   failed=true;pending=!!snapshot;retryAt=tickNow+250;waitReason='native_exception';
   const error=String(e);if(error!==lastError){lastError=error;emit({event:'native_equipment_selection_error',error});}
  }
  finally{
   if(pending&&snapshot!==null&&!slowReported&&tickNow-queuedAt>=2000){
    slowReported=true;emit({event:'native_equipment_selection_slow',revision:snapshot.revision,
     apply_wait_ms:tickNow-queuedAt,apply_attempts:applyAttempts,reason:waitReason});
   }
   if(pending&&snapshot&&tickNow-queuedAt>=10000&&tickNow-lastResync>=10000){
    lastResync=tickNow;slowReported=false;
    requestSnapshot('resync_'+waitReason);
   }
  }
 }
 return {receive,tick,ack};
 }
 function receive(){recv('equipment-selection',m=>{try{
  if(m.payload&&typeof m.payload.account_uid==='string')lane(m.payload.account_uid)?.receive(m);
 }finally{receive();}});}receive();
 Interceptor.attach(image.add(0x44e7bf0),{
  onEnter(a){this.lane=null;try{const service=serviceOf(a[0]);if(service.isNull())return;
   this.lane=lane(LAUNCH.multiplayer?service.add(0xf0).readS64().toString():LAUNCH.account_uid);this.lane?.ack.onEnter.call(this,a);
  }catch(e){send({event:'native_equipment_selection_error',phase:'ack_owner',error:String(e)});}},
  onLeave(){this.lane?.ack.onLeave.call(this);}
 });
 Interceptor.attach(image.add(0x449e690),{onEnter(a){this.self=a[0];},onLeave(){
  try{lane(LAUNCH.multiplayer?this.self.add(0xf0).readS64().toString():LAUNCH.account_uid)?.tick(this.self);}
  catch(e){send({event:'native_equipment_selection_error',phase:'tick_owner',error:String(e)});}
 }});
})();
