// 773919 isolated candidate; exact-target evidence: instance-address-audit.json.
// Deliver the original local matching UI callbacks before ClientService 1120
// starts travel. This supplies no remote players or dedicated-server replication.
// Only launcher-issued local-instance tickets can reach this path.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.instanceBridgeVerified!==true)
   throw Error('773919 instance signatures were not verified before hooks');
 const image=Process.mainModule.base;
 const componentOf=new NativeFunction(image.add(0x4606d90),'pointer',['pointer']);
 const accountOf=new NativeFunction(image.add(0x456bbb0),'pointer',['pointer']);
 const started=new NativeFunction(image.add(0x45beb30),'void',['pointer','pointer']);
 const succeeded=new NativeFunction(image.add(0x45bec60),'void',['pointer','pointer']);
 const seen=new Set(),outbound=new Map(),restarts=new Map();let pendingPreset=null,pendingRisk=null;
 const applyPreset=new NativeFunction(image.add(0x4300f80),'void',['pointer','uint8','int','int']);
 const copyRisk=new NativeFunction(image.add(0x12ad790),'pointer',['pointer','pointer']);
 const resolveRisk=new NativeFunction(image.add(0x3d96210),'pointer',['pointer','pointer','pointer']);
 const applyRisk=new NativeFunction(image.add(0x42f9ff0),'void',['pointer','pointer']);
 const freeArray=new NativeFunction(image.add(0x11474a0),'void',['pointer']);
 const receive=new NativeFunction(image.add(0x45bdb70),'void',['pointer','pointer','pointer']);
 const netMode=new NativeFunction(image.add(0x6fb7b60),'int',['pointer']);
 const joinControllerOf=new NativeFunction(image.add(0x3c8bbd0),'pointer',['pointer']);
 const requestJoin=new NativeFunction(image.add(0x45a1540),'void',['pointer','pointer']);
 function installWhiteNightReturnPoint(){
  const report=value=>{try{send(value);}catch(_){}};
  try{
   // Pin the original automatic ReturnMap call and its city preference reader.
   const signatures=[[0x456d8aa,'488b4c2440488d5580e8883c0300488b'],
                     [0x3dabc30,'48895c24184889742420574883ec6048']];
   for(const [offset,expected] of signatures){
    const actual=Array.from(new Uint8Array(image.add(offset).readByteArray(16)))
      .map(value=>value.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('White Night auto-return signature mismatch');
   }
   const fromReturn=image.add(0x456d8b8),joinVtable=image.add(0x9c95248);
   const defaultCityCamp=new NativeFunction(image.add(0x3dabc30),'pointer',['pointer','pointer']);
   const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
   const destination=610001001,mission=620810122,fallback='City_Start1';
   Interceptor.attach(image.add(0x45a1540),{
    onEnter(args){
     if(!this.returnAddress.equals(fromReturn))return;
     try{
      const controller=args[0],request=args[1];
      if(!live(controller)||!controller.readPointer().equals(joinVtable)||request.isNull()||
         controller.add(0x150).readU8()||controller.add(0x170).readU8())return;
      const entry=request.add(0x40);
      if(request.readU8()!==0||request.add(4).readS32()!==destination||request.add(8).readS32()||
         request.add(0x0c).readU8()||request.add(0x10).readS32()||request.add(0x14).readS32()||
         !entry.readPointer().isNull()||entry.add(8).readS32()||entry.add(12).readS32())return;
      const component=componentOf(controller);
      if(!live(component))return;
      const player=component.add(0x98).readPointer();
      if(!live(player)||player.add(0x108).readU8()!==3||netMode(player)!==0)return;
      const account=accountOf(component);
      // The previous accepted join stored its MapSubData here. The source
      // template, category and difficulty identify the normal Bio Lab entry.
      if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid||
         account.add(0x368).readS32()!==mission||account.add(0x36c).readU8()!==3||
         account.add(0x370).readS32()!==1||account.add(0x374).readS32())return;
      const preference=Memory.alloc(16);
      preference.writeByteArray(new Uint8Array(16));
      try{
       if(!defaultCityCamp(preference,controller).equals(preference))return;
       const count=preference.add(8).readS32();
       // Leave the original city preference path in charge when it has a value.
       if(count<0||count>1)return;
      }finally{freeArray(preference);}
      // RequestJoin borrows its input, then deep-copies owned strings into its
      // controller. Only the clone carries our entry until that call returns.
      this.whiteNightJoin=Memory.alloc(0xf0);
      Memory.copy(this.whiteNightJoin,request,0xf0);
      this.whiteNightEntry=Memory.allocUtf16String(fallback);
      this.whiteNightJoin.add(0x40).writePointer(this.whiteNightEntry);
      this.whiteNightJoin.add(0x48).writeS32(fallback.length+1);
      this.whiteNightJoin.add(0x4c).writeS32(fallback.length+1);
      args[1]=this.whiteNightJoin;
      report({event:'native_white_night_return_entry_selected',map_template_id:destination,
            instance_id:mission,entry_point_id:fallback});
     }catch(error){report({event:'native_white_night_return_entry_unavailable',reason:String(error)});}
    },
    onLeave(){this.whiteNightJoin=null;this.whiteNightEntry=null;}
   });
  }catch(error){report({event:'native_white_night_return_entry_unavailable',reason:String(error)});}
 }
 installWhiteNightReturnPoint();
 function owner(self){
    if(!self.readPointer().equals(image.add(0x9c9eb18)))return;
    const component=componentOf(self);if(component.isNull())return;
    const pc=component.add(0x98).readPointer();if(pc.isNull()||netMode(pc)!==0)return;
    const account=accountOf(component);
    if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return;
    return component;
 }
 function infoValue(p){return {map:p.add(4).readS32(),type:p.add(8).readU8(),
    id:p.add(12).readS32(),difficulty:p.add(16).readS32(),
    privateMode:p.add(20).readU8(),random:p.add(21).readU8()};}
 function sameRequest(a,b){return ['map','type','id','difficulty','privateMode','random'].every(k=>a[k]===b[k]);}
 function serverValue(p){return {map:p.add(4).readS32(),type:p.add(12).readU8(),id:p.add(8).readS32(),
   difficulty:p.add(24).readS32(),privateMode:p.add(80).readU8(),random:p.add(81).readU8()};}
 Interceptor.attach(image.add(0x45bdb70),{onEnter(a){
   const pending=outbound.get(a[0].toString());if(pending)pending.delivered=true;
 }});
 // The mission-context rematch path calls ServerRequestRequestMatching directly. Unlike
 // the entry UI, it does not put the local matching manager in Requesting (3).
 // Keep a scoped marker; only its exact outgoing request may deliver a reply
 // while the manager still holds the old Idle/Success (0/6) state.
 Interceptor.attach(image.add(0x45bb2b0),{
  onEnter(a){this.key=null;try{
    if(!owner(a[0])||a[2].add(8).readS32()!==1||a[2].readPointer().isNull()||
       a[2].readPointer().readS64().toString()!==LAUNCH.account_uid)return;
    const state=a[0].add(0x230).readU8();if(![0,3,6].includes(state))return;
    this.key=a[0].toString();this.marker={...serverValue(a[1]),state};restarts.set(this.key,this.marker);
  }catch(e){send({event:'native_instance_bridge_error',phase:'restart_capture',error:String(e)});}},
  onLeave(){if(this.key&&restarts.get(this.key)===this.marker)restarts.delete(this.key);}
 });
 // 144512600 receives the resolved server request, whose closure captures these
 // exact fields. Void-battle UI pending subtype/difficulty can still be zero.
 Interceptor.attach(image.add(0x45bc290),{
  onEnter(a){
   try{
    const self=a[0],p=a[1],accounts=a[2];if(!owner(self))return;
    if(accounts.add(8).readS32()!==1||accounts.readPointer().isNull()||
       accounts.readPointer().readS64().toString()!==LAUNCH.account_uid)return;
    const request=serverValue(p),restart=restarts.get(self.toString());
    if(restart&&sameRequest(restart,request))request.restartState=restart.state;
    const count=p.add(56).readS32(),mods=p.add(48).readPointer();
    if(count<0||count>32||(count>0&&mods.isNull()))throw Error('Invalid matching modifiers');
    request.preset=0;
    for(let i=0;i<count;i++){const m=mods.add(i*8);if(m.readU8()===1){
      if(request.preset)throw Error('Multiple dungeon presets');request.preset=m.add(4).readS32();
    }}
    if(request.preset<0)throw Error('Invalid dungeon preset');
    if(!request.preset&&request.type===3&&request.difficulty===3)
      request.preset=(LAUNCH.infiltration_presets||{})[String(request.id)]||0;
    outbound.set(self.toString(),request);
    if(outbound.size>16)outbound.delete(outbound.keys().next().value);
    send({event:'native_instance_request_resolved',...request});
   }catch(e){send({event:'native_instance_bridge_error',phase:'request_capture',error:String(e)});}
  }
 });
 function localTicket(self,res){
    const privateMode=res.add(4).readU8();
    if(res.readS32()!==1||privateMode>1||res.add(5).readU8()!==0)return;
    if(!self.readPointer().equals(image.add(0x9c9eb18)))return;
    const n=res.add(0x18).readS32(),p=res.add(0x10).readPointer();
    if(n<1||n>200||p.isNull())return;
    const ticket=p.readUtf16String(n-1);
    const match=/^local-instance:[a-f0-9]{24}:(\d+):(\d+):(\d+):(\d+):([01])(?::r([a-f0-9]+))?$/.exec(ticket);
    if(!match||seen.has(ticket))return;
    const [map,type,id,difficulty,ticketPrivate]=match.slice(1,6).map(Number);
    const risk=[];let riskSlotCount=0,previous=-1;
    if(match[6]){
      if(type!==1||match[6].length%12||match[6].length>72)return;
      for(let i=0;i<match[6].length;i+=2)risk.push(parseInt(match[6].slice(i,i+2),16));
      for(let i=0;i<risk.length;i+=6){
        const group=risk[i]|(risk[i+1]<<8),flags=risk[i+4]|(risk[i+5]<<8);
        if(group<=previous||group>5||risk[i+2]!==1||risk[i+3]!==0||flags>32767)return;
        previous=group;riskSlotCount++;
        for(let bits=flags;bits;bits&=bits-1)riskSlotCount++;
      }
    }
    if(ticketPrivate!==privateMode)return;
    if(![map,id].every(v=>Number.isInteger(v)&&v>0&&v<=2147483647)||type<1||type>14||difficulty<0||difficulty>5)return;
    const component=componentOf(self);if(component.isNull())return;
    const pc=component.add(0x98).readPointer();if(pc.isNull()||netMode(pc)!==0)return;
    const account=accountOf(component);
    if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return;
    return {self,component,ticket,map,type,id,difficulty,privateMode,risk,riskSlotCount,preset:outbound.get(self.toString())?.preset||(type===3&&difficulty===3?LAUNCH.infiltration_presets?.[String(id)]||0:0)};
 }
 function complete(v){
  if(!v)return;
    if(v.self.add(0x230).readU8()!==4)return;
    const controller=joinControllerOf(v.component);
    if(controller.isNull()||!controller.readPointer().equals(image.add(0x9c95248)))throw Error('Native join controller is unavailable');
    if(controller.add(0x150).readU8()||controller.add(0x170).readU8())throw Error('Another native world transition is pending');
    const text=Memory.allocUtf16String(v.ticket),start=Memory.alloc(56),success=Memory.alloc(16);
    start.writeByteArray(new Uint8Array(56));success.writeByteArray(new Uint8Array(16));
    start.writeS64(int64(LAUNCH.account_uid));start.add(8).writeS32(v.map);
    start.add(12).writeS32(v.id);start.add(16).writeU8(v.type);start.add(20).writeS32(v.difficulty);
    start.add(32).writeU8(v.privateMode);start.add(40).writePointer(text);
    start.add(48).writeS32(v.ticket.length+1);start.add(52).writeS32(v.ticket.length+1);
    success.writeS64(int64(LAUNCH.account_uid));success.add(8).writeU8(1);success.add(12).writeS32(v.map);
    started(v.self,start);succeeded(v.self,success);
    if(v.self.add(0x230).readU8()!==6)throw Error('Native matching did not reach success state');
    seen.add(v.ticket);if(seen.size>64)seen.delete(seen.values().next().value);
    send({event:'native_local_instance_matched',map_template_id:v.map,instance_id:v.id,instance_type:v.type,private:v.privateMode===1,standalone:true});
    // Native RequestJoinGame initializes the world controller, binds its 1120
    // delegate and sends 1110. Only then does the service release this allocation.
    pendingPreset=v.preset?{id:v.id,preset:v.preset,ticket:v.ticket}:null;
    pendingRisk=v.risk.length?{id:v.id,ticket:v.ticket,bytes:v.risk,count:v.riskSlotCount,expires:Date.now()+300000}:null;
    const join=Memory.alloc(0x100);join.writeByteArray(new Uint8Array(0x100));
    join.add(4).writeS32(v.map);join.add(8).writeS32(v.id);join.add(12).writeU8(v.type);
    join.add(16).writeS32(v.difficulty);join.add(0x51).writeU8(v.privateMode);
    // The original request constructors use this immutable identity transform.
    // Native float FTransform identity: quaternion (0,0,0,1), location zero, scale one.
    join.add(0x90).writeByteArray(Array.from(new Uint8Array(new Float32Array([0,0,0,1,0,0,0,0,1,1,1,0]).buffer)));
    requestJoin(controller,join);
    if(controller.add(0x150).readU8()!==1)throw Error('Native world request was not accepted');
    send({event:'native_local_instance_join_requested',map_template_id:v.map,instance_id:v.id,private:v.privateMode===1});
 }
 Interceptor.attach(image.add(0x45bda50),{
  onEnter(a){
   this.local=null;
   try{this.local=localTicket(a[0],a[1]);}
   catch(e){send({event:'native_instance_bridge_error',phase:'capture',error:String(e)});}
  },
  onLeave(){
   try{complete(this.local);}
   catch(e){send({event:'native_instance_bridge_error',phase:'notify',error:String(e)});}
  }
 });
 // The server response closure resolves its originating matching manager and
 // account list before entering this function. Its stock delivery then requires
 // a dedicated-server proxy class, absent in the local client backend. Forward
 // only that still-undelivered response to the same owner's original callback.
 Interceptor.attach(image.add(0x45bd350),{
  onEnter(a){
   this.reply=null;
   try{
    const self=a[0],res=a[1],accounts=a[2],info=a[3];
    if(!self.readPointer().equals(image.add(0x9c9eb18)))return;
    const requested=outbound.get(self.toString()),state=self.add(0x230).readU8();
    if(state!==3&&!(requested&&requested.restartState===state&&[0,6].includes(state)))return;
    if(accounts.add(8).readS32()!==1)return;
    const members=accounts.readPointer();
    if(members.isNull()||members.readS64().toString()!==LAUNCH.account_uid)return;
    const component=componentOf(self);if(component.isNull())return;
    const pc=component.add(0x98).readPointer();if(pc.isNull()||netMode(pc)!==0)return;
    const account=accountOf(component);
    if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return;
    const actual=infoValue(info);
    if(!requested||!sameRequest(requested,actual)){
      send({event:'native_instance_reply_ignored',reason:'request_mismatch',requested:requested||null,actual});return;
    }
    if(res.add(4).readU8()!==info.add(20).readU8()||res.add(5).readU8()!==info.add(21).readU8())return;
    const reason=res.readS32(),local=localTicket(self,res);
    if(reason<1||reason>36||(reason===1&&!local))return;
    // Group IDs resolve to a concrete child; ordinary requests must keep their
    // destination. Both kinds retain the originating request's mode and type.
    if(local&&(local.type!==actual.type||local.privateMode!==actual.privateMode||
       (![7,8].includes(actual.type)&&(local.map!==actual.map||local.id!==actual.id))))return;
    if(local&&requested.preset)local.preset=requested.preset;
    this.reply={self,res,info,reason,local,state,requested,restart:requested.restartState!==undefined};
   }catch(e){send({event:'native_instance_bridge_error',phase:'delivery_capture',error:String(e)});}
  },
  onLeave(){
   const v=this.reply;this.reply=null;if(!v)return;
   try{
    // A normally delivered response already changed this state; never replay it.
    if(v.requested.delivered||v.self.add(0x230).readU8()!==v.state)return;
    outbound.delete(v.self.toString());
    receive(v.self,v.res,v.info);
    complete(v.local);
    send({event:'native_local_instance_reply_delivered',reason:v.reason,state:v.self.add(0x230).readU8(),restart:v.restart});
   }catch(e){send({event:'native_instance_bridge_error',phase:'delivery',error:String(e)});}
  }
 });
 // Original instance-object initialization, on the game thread. Preserve the
 // preset selected at the entry UI until its destination object exists.
 Interceptor.attach(image.add(0x4300100),{
  onEnter(a){this.instance=null;try{
    if(!pendingPreset||a[1].toInt32()!==pendingPreset.id||(a[2].toInt32()&255)!==1)return;
    if(!a[0].readPointer().equals(image.add(0x9a17f10)))return;
    this.instance={self:a[0],pending:pendingPreset};
  }catch(e){send({event:'native_instance_preset_error',phase:'capture',error:String(e)});}},
  onLeave(){const c=this.instance;if(!c||pendingPreset!==c.pending)return;try{
    const actor=c.self.add(0x108).readPointer();if(actor.isNull()||netMode(actor)!==0)return;
    const comp=componentOf(c.self);if(comp.isNull())return;
    const account=accountOf(comp);if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return;
    const instance=c.self.add(0xb0).readPointer();
    if(instance.isNull()||instance.add(0x40).readS32()!==c.pending.id)return;
    applyPreset(c.self,1,c.pending.id,c.pending.preset);
    if(c.self.add(0xe8).readS32()!==c.pending.id||c.self.add(0xec).readS32()!==c.pending.preset)
      throw Error('Native preset state did not update');
    pendingPreset=null;
    send({event:'native_instance_preset_applied',instance_id:c.pending.id,preset:c.pending.preset});
  }catch(e){pendingPreset=null;send({event:'native_instance_preset_error',phase:'apply',error:String(e)});}}
 });
 // The stock dedicated notification (0x4615830) copies the selected groups,
 // resolves their slot IDs, then calls the gameplay-rule initializer. In a local
 // world there is no dedicated notification. InitGame has created +0x518 and
 // resolved +0x5f0 here, before player/monster initialization consumes the rules.
 // All property routing, stat math, actor registration and cleanup remain native.
 Interceptor.attach(image.add(0x42ed4f0),{
  onEnter(a){this.gameMode=null;try{
    if(pendingRisk&&a[0].readPointer().equals(image.add(0x99cc650)))this.gameMode=a[0];
  }catch(e){send({event:'native_instance_bridge_error',phase:'risk_capture',error:String(e)});}},
  onLeave(){
    const gm=this.gameMode,pending=pendingRisk;if(!gm||!pending)return;
    pendingRisk=null;
    let tids=null;
    try{
      if(Date.now()>pending.expires||netMode(gm)!==0||gm.add(0x5f0).readS32()!==pending.id)
        throw Error('Risk destination does not match the local reservation');
      const rule=gm.add(0x518).readPointer();
      if(rule.isNull()||!rule.readPointer().equals(image.add(0x99dc488)))
        throw Error('Native gameplay rule system is unavailable');
      const offsets=[0xa8,0xb8,0xc8,0xd8,0xe8,0xf8,0x108];
      if(offsets.some(o=>rule.add(o+8).readS32()!==0))throw Error('Gameplay rules were already initialized');
      const groups=Memory.alloc(16),data=Memory.alloc(pending.bytes.length);
      groups.writeByteArray(new Uint8Array(16));data.writeByteArray(pending.bytes);
      groups.writePointer(data);groups.add(8).writeS32(pending.bytes.length/6);groups.add(12).writeS32(pending.bytes.length/6);
      tids=Memory.alloc(16);tids.writeByteArray(new Uint8Array(16));
      resolveRisk(tids,gm.add(0x5f0),groups);
      const count=tids.add(8).readS32(),ids=tids.readPointer();
      if(count!==pending.count||ids.isNull())throw Error('Native risk slot resolution is incomplete');
      const selected=[];for(let i=0;i<count;i++){const tid=ids.add(i*4).readS32();
        if(tid<=0)throw Error('Invalid native risk slot ID');selected.push(tid);
      }
      copyRisk(rule.add(0x108),groups);
      applyRisk(rule,tids);
      if(rule.add(0x110).readS32()!==pending.bytes.length/6||rule.add(0x100).readS32()!==count)
        throw Error('Native risk selection was not retained');
      const saved=rule.add(0xf8).readPointer();
      if(saved.isNull()||selected.some((id,i)=>saved.add(i*4).readS32()!==id))
        throw Error('Native risk slot IDs do not match the reservation');
      const counts=offsets.slice(0,5).map(o=>rule.add(o+8).readS32());
      if(counts.some(n=>n<0||n>512)||counts.every(n=>n===0))throw Error('Native risk rules are empty');
      send({event:'native_instance_risk_applied',account_uid:LAUNCH.account_uid,ticket:pending.ticket,
        instance_id:pending.id,slot_ids:selected,rule_counts:counts});
    }catch(e){send({event:'native_instance_bridge_error',phase:'risk_apply',instance_id:pending.id,error:String(e)});}
    finally{if(tids)freeArray(tids);}
  }
 });
 send({event:'native_instance_bridge_ready',risk_initialization:true});
})();
