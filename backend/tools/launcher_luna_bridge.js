// Client a601a30d. Keep original finite Luna Rune01/Rune06 waves alive when the
// standalone authority finishes its short/absent montage before Niagara ticks.
// Evidence: evidence/native-luna-wave-lifetime-20261120.md.
(() => {
 'use strict';
 const base=Process.mainModule.base, listeners=[], spawns=new Map(), ends=new Map();
 const classes=new Map(), particles=new Map();
 const noise=/^Skill_(?:Ultimate_)?Luna_Rune01_Active0[234]_C$/;
 const artist=/^Skill_Ultimate_Luna_Rune06_Active0[1234]_C$/;
 const noiseAssets=new Set(['NS_Luna_Rune01_AOE','NS_Luna_Rune01_Skill02_AOE_Ring','NS_Luna_Rune01_Skill03_AOE_Ring','NS_Luna_Rune01_Skill04_AOE_Ring']);
 // Rune06 CharmAOE_Start is a loop and must remain owned by the skill.
 const artistAssets=new Set(['NS_UltimateLuna_Rune06_SE_Debuff','NS_UltimateLuna_Rune06_CharmAOE']);
 const nf=(r,t,a)=>new NativeFunction(base.add(r),t,a);
 const nameString=nf(0x50ee120,'pointer',['pointer','pointer']);
 const freeString=nf(0x1125120,'void',['pointer']);
 const allocateSerial=nf(0x52d0a70,'uint',['pointer','int']);
 const ownerOf=nf(0x3aafd20,'pointer',['pointer']);
 const worldOf=nf(0x1371980,'pointer',['pointer']);
 const actorWorld=nf(0x6ea0730,'pointer',['pointer']);
 const playerOf=nf(0x7a17940,'pointer',['pointer']);
 const accountOf=nf(0x44bfc80,'pointer',['pointer']);
 const netMode=nf(0x6ebc350,'int',['pointer']);
 const removeFX=nf(0x46a52d0,'void',['pointer','pointer']);
 const clearTimers=nf(0x79706f0,'void',['pointer','pointer']);
 let enabled=true, errors=0, reports=0;
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 function report(phase,details){
  if(reports++<16)send({event:'native_luna_fx_diagnostic',phase,description:JSON.stringify(details).slice(0,1600)});
 }
 function fail(stage,e){
  report('lifetime_bridge_error',{stage,error:String(e)});
  if(++errors>=3)enabled=false;
 }
 function top(map,tid){const s=map.get(tid);return s&&s[s.length-1];}
 function push(map,tid,value){const s=map.get(tid)||[];s.push(value);map.set(tid,s);}
 function pop(map,tid,value){
  const s=map.get(tid);if(!s)return;
  const i=s.lastIndexOf(value);if(i>=0)s.splice(i,1);if(!s.length)map.delete(tid);
 }
 function count(array,max){
  const n=array.add(8).readS32(),cap=array.add(12).readS32();
  if(n<0||n>max||cap<n||(n>0&&array.readPointer().isNull()))throw Error('Invalid native array');
  return n;
 }
 function weakEntry(index,serial){
  const n=base.add(0xb89c294).readS32();if(index<0||index>=n||!serial)return null;
  const chunks=base.add(0xb89c280).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  const e=chunk.add((index&65535)*24);
  if(e.add(0x10).readU32()!==serial||(e.add(8).readU32()&0x30200000))return null;
  const object=e.readPointer();return live(object)?object:null;
 }
 // Registered UObjects are valid before their first FWeakObjectPtr exists.
 function registered(object){
  if(!live(object))return null;
  const index=object.add(0xc).readS32(),n=base.add(0xb89c294).readS32();
  if(index<0||index>=n)return null;
  const chunks=base.add(0xb89c280).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  const e=chunk.add((index&65535)*24);
  return e.readPointer().equals(object)&&!(e.add(8).readU32()&0x30200000)?{index,entry:e}:null;
 }
 function identity(object,allocate=false){
  const r=registered(object);if(!r)return null;
  let serial=r.entry.add(0x10).readU32();
  // Use the engine's atomic allocator only for the matched local ability.
  if(!serial&&allocate)serial=allocateSerial(ptr(0),r.index);
  const resolved=weakEntry(r.index,serial);
  return resolved&&resolved.equals(object)?r.index+':'+serial:null;
 }
 function fname(at){
  const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));
  try{
   nameString(at,out);const n=out.add(8).readS32(),p=out.readPointer();
   return n>0&&n<=256&&!p.isNull()?p.readUtf16String(n-1):'';
  }finally{freeString(out);}
 }
 function className(object){
  if(!live(object))return '';
  const c=object.add(0x10).readPointer(),r=registered(c);if(!r)return '';
  const key=c.toString()+':'+r.index+':'+c.add(0x18).readU64().toString();
  if(classes.has(key))return classes.get(key);
  const name=fname(c.add(0x18));if(classes.size>=128)classes.clear();classes.set(key,name);return name;
 }
 function localSkill(iface){
  const ability=iface.sub(0x50),skill=className(ability);if(!noise.test(skill)&&!artist.test(skill))return null;
  const owner=ownerOf(iface);if(!live(owner)||netMode(owner)!==0)return null;
  const world=actorWorld(owner);if(!live(world))return null;
  const pc=playerOf(world);
  if(!live(pc)||pc.add(0x108).readU8()!==3||!pc.add(0x298).readPointer().equals(owner))return null;
  const component=pc.add(0x830).readPointer();if(component.isNull())return null;
  const account=accountOf(component);
  if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  const abilityKey=identity(ability,true);if(!abilityKey)return null;
  return {ability,abilityKey,iface,world,skill};
 }
 try{
  // Every changed layout/call boundary belongs to this one client image.
  for(const [r,hex] of [
   [0x3ad3560,'488bc44c8948204c8940184889501048'],
   [0x3ad6960,'488bc44c8948204c8940184889501048'],
   [0x3ad7ee0,'48895c24084488442418488954241055'],
   [0x3ab0800,'4056574883ec4880b9b2010000010fb6'],
   [0x46a52d0,'488bc441554883ec4080b98402000002'],
   [0x79706f0,'4885d20f84a70200005553488d6c24b1'],
   [0x1371980,'40574883ec20488b81a0000000488bf9'],
   [0x144b680,'40534883ec40488b0133d24c897c2420'],
   [0x52d0a70,'40534883ec203b1518b85c06']]){
   const bytes=new Uint8Array(base.add(r).readByteArray(hex.length/2));
   if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)throw Error('Luna lifetime signature mismatch');
  }
  listeners.push(Interceptor.attach(base.add(0x3ad3560),{
   onEnter(a){
    this.scope={candidate:null,output:a[1],pending:new Map()};push(spawns,this.threadId,this.scope);
    if(!enabled)return;
    try{
     const c=localSkill(a[0]);if(!c)return;
     const name=Memory.alloc(8);name.writePointer(a[3]);
     const key=fname(name);
     if((noise.test(c.skill)&&key==='Damage')||(artist.test(c.skill)&&key==='DebuffArea'))this.scope.candidate=c;
    }catch(e){fail('spawn',e);}
   },
   onLeave(){
    const scope=this.scope,c=scope.candidate;
    try{
     if(!enabled||!c||!scope.pending.size)return;
     // The caller assigns each component's weak serial at 0x3ad3ff8..0x3ad4004,
     // after 0x3ad6960 returns. Record only its final, registered output here.
     const n=count(scope.output,32),data=scope.output.readPointer();
     for(let i=0;i<n;i++){
      const p=data.add(i*8).readPointer(),seen=scope.pending.get(p.toString());
      if(!seen)continue;
      const key=identity(p);if(!key)continue;
      if(particles.size>=128)particles.delete(particles.keys().next().value);
      particles.set(key,{...c,asset:seen.asset});
     }
    }catch(e){fail('spawn_return',e);}
    finally{scope.pending.clear();pop(spawns,this.threadId,scope);}
   }
  }));
  listeners.push(Interceptor.attach(base.add(0x3ad6960),{
   onEnter(a){
    if(!enabled)return;
    const scope=top(spawns,this.threadId),c=scope&&scope.candidate;
    if(!c||!c.iface.equals(a[0]))return;
    try{
     const cfg=a[4],asset=cfg.add(0x10).readPointer();
     if(!live(asset)||cfg.add(0x18).readFloat()!==0||cfg.add(0x80).readU8()!==1||
        cfg.add(0x81).readU8()!==0||cfg.add(0x83).readU8()!==0)return;
     const name=fname(asset.add(0x18));if(!(noise.test(c.skill)?noiseAssets:artistAssets).has(name))return;
     this.scope=scope;this.asset=name;this.output=a[1];
    }catch(e){fail('particle_enter',e);}
   },
   onLeave(){
    if(!enabled||!this.scope)return;
    try{
     const n=count(this.output,16),data=this.output.readPointer();
     for(let i=0;i<n;i++){
      const p=data.add(i*8).readPointer();if(!registered(p))continue;
      if(this.scope.pending.size<32)this.scope.pending.set(p.toString(),{asset:this.asset});
     }
    }catch(e){fail('particle_return',e);}
   }
  }));
  listeners.push(Interceptor.attach(base.add(0x3ab0800),{
   onEnter(a){
    this.scope={candidate:null};push(ends,this.threadId,this.scope);
    if(!enabled||!particles.size||(a[1].toInt32()&255))return;
    try{
     if(a[0].add(0x1b2).readU8()===1)this.scope.candidate=localSkill(a[0].add(0x50));
    }catch(e){fail('end',e);}
   },
   onLeave(){
    const c=this.scope.candidate;
    if(c)for(const [key,seen] of particles)if(seen.abilityKey===c.abilityKey)particles.delete(key);
    pop(ends,this.threadId,this.scope);
   }
  }));
  listeners.push(Interceptor.attach(base.add(0x3ad7ee0),{
   onEnter(a){
    if(!enabled||!particles.size||(a[2].toInt32()&255)!==1)return;
    const scope=top(ends,this.threadId),c=scope&&scope.candidate;
    if(!c||!c.iface.equals(a[0]))return;
    try{
     if(!a[0].readPointer().add(0x258).readPointer().equals(base.add(0x46a52d0)))return;
     const n=count(a[1],128),data=a[1].readPointer();
     for(let i=0;i<n;i++){
      const row=data.add(i*12),index=row.add(4).readS32(),serial=row.add(8).readU32();
      const key=index+':'+serial,seen=particles.get(key);
      if(!seen||seen.abilityKey!==c.abilityKey)continue;
      particles.delete(key);
      if(row.readU8()!==1||row.add(1).readU8()!==0)continue;
      const p=weakEntry(index,serial);
      if(!p||!p.readPointer().equals(base.add(0x90db3f0))||p.add(0x5a0).readU8()!==0||
         !(p.add(0x92).readU8()&4)||p.add(0x568).readPointer().isNull()||
         (p.add(0x5d4).readU32()&0x180))continue;
      const world=worldOf(p);if(!world.equals(c.world))continue;
      const gameInstance=world.add(0x1c0).readPointer();
      const timers=gameInstance.isNull()?world.add(0x410).readPointer():gameInstance.add(0xf0).readPointer();
      if(timers.isNull())continue;
      // Preserve the two native cleanup actions preceding Deactivate. These
      // remove AOE tracking and outstanding activation timers, not particles.
      removeFX(a[0],p);
      clearTimers(timers,p);
      const stillLive=weakEntry(index,serial);if(!stillLive||!stillLive.equals(p))continue;
      // Non-pooled Niagara completion at 0x144b84f uses this exact flag to
      // DestroyComponent. Keep its original simulation, transforms and assets.
      p.add(0x598).writeU32((p.add(0x598).readU32()|1)>>>0);
      row.writeU8(0);
      // The original function still clears/frees its own TArray. Never pass it
      // a JS allocation, retain a native row pointer, or guess a cleanup delay.
      report('finite_wave_handoff',{skill:c.skill,asset:seen.asset});
     }
    }catch(e){fail('cleanup',e);}
   }
  }));
 }catch(e){
  enabled=false;for(const h of listeners)h.detach();particles.clear();
  fail('install',e);
 }
})();
