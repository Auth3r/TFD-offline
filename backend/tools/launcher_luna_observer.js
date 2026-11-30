// a601a30d: bounded, read-only Luna FX diagnostics. This is not an FX repair.
// Uses function entries, never ticks or ProcessEvent, and stops after 64 records.
// M1AbilityBase is the secondary interface at UObject + 0x50.
(() => {
 'use strict';
 const b=Process.mainModule.base, listeners=[],scopes=new Map(),classes=new Map(),particles=new Map(),invocations=new Map();
 let reports=0,errors=0,stopped=false,cast=0,timer=null;
 const nf=(r,t,a)=>new NativeFunction(b.add(r),t,a);
 const nameString=nf(0x50ee120,'pointer',['pointer','pointer']),freeString=nf(0x1125120,'void',['pointer']);
 const ownerOf=nf(0x3aafd20,'pointer',['pointer']),worldOf=nf(0x6ea0730,'pointer',['pointer']);
 const playerOf=nf(0x7a17940,'pointer',['pointer']),accountOf=nf(0x44bfc80,'pointer',['pointer']);
 const netMode=nf(0x6ebc350,'int',['pointer']);
 const allowed=/^Skill_(?:Ultimate_)?Luna_(?:Rune0[15]_)?Active0[234]_C$/;
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 function stop(){stopped=true;if(timer!==null){clearTimeout(timer);timer=null;}for(const h of listeners.splice(0))h.detach();scopes.clear();particles.clear();classes.clear();invocations.clear();}
 function emit(phase,details){
  if(stopped)return;
  reports++;send({event:'native_luna_fx_diagnostic',phase,description:JSON.stringify(details).slice(0,1800)});
  if(reports>=64)stop();
 }
 function error(phase,e){if(!stopped&&++errors<=3)emit('observer_error',{stage:phase,error:String(e)});if(errors>=3)stop();}
 function fname(at){
  const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));
  try{nameString(at,out);const n=out.add(8).readS32(),p=out.readPointer();
   return n>0&&n<=256&&!p.isNull()?p.readUtf16String(n-1):'';
  }finally{freeString(out);}
 }
 function className(obj){
  if(!live(obj))return '';
  const c=obj.add(0x10).readPointer();if(!live(c))return '';
  const k=c.toString()+':'+c.add(0xc).readS32();
  if(classes.has(k))return classes.get(k);
  const n=fname(c.add(0x18));if(classes.size>=128)classes.clear();classes.set(k,n);return n;
 }
 function localSkill(iface){
  const ability=iface.sub(0x50),skill=className(ability);if(!allowed.test(skill))return null;
  const owner=ownerOf(iface);if(!live(owner)||netMode(owner)!==0)return null;
  const world=worldOf(owner);if(world.isNull())return null;
  const pc=playerOf(world);if(!live(pc)||pc.add(0x108).readU8()!==3||!pc.add(0x298).readPointer().equals(owner))return null;
  const component=pc.add(0x830).readPointer();if(component.isNull())return null;
  const account=accountOf(component);if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  return {skill,ability,iface};
 }
 function top(tid){const s=scopes.get(tid);return s&&s[s.length-1];}
 function pop(tid,scope){const s=scopes.get(tid);if(!s)return;const i=s.lastIndexOf(scope);if(i>=0)s.splice(i,1);if(!s.length)scopes.delete(tid);}
 function count(array,max){const n=array.add(8).readS32(),cap=array.add(12).readS32();if(n<0||n>max||cap<n||(n>0&&array.readPointer().isNull()))throw Error('Invalid native array');return n;}
 function identity(obj){
  const i=obj.add(0xc).readS32(),n=b.add(0xb89c294).readS32();if(i<0||i>=n)return null;
  const chunks=b.add(0xb89c280).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((i>>>16)*8).readPointer();if(chunk.isNull())return null;
  const entry=chunk.add((i&65535)*24);if(!entry.readPointer().equals(obj)||entry.add(8).readU32()&0x30200000)return null;
  return i+':'+entry.add(0x10).readU32();
 }
 function components(array){const n=count(array,16),data=array.readPointer(),out=[];
  for(let i=0;i<n;i++){const p=data.add(i*8).readPointer();if(!live(p))continue;
   const key=identity(p);if(key)out.push({key,active:!!(p.add(0x92).readU8()&4)});
  }return out;
 }
 function scalars(array){const n=count(array,32),data=array.readPointer(),out=[];
  for(let i=0;i<Math.min(n,8);i++){const p=data.add(i*12);out.push({name:fname(p),value:p.add(8).readFloat()});}return out;
 }
 // Disable only this observer on an unexpected image; do not block gameplay.
 try{
  for(const [r,hex] of [[0x3ad3560,'488bc44c8948204c8940184889501048'],[0x3ad5960,'48895c24084889742410574883ec2048'],
    [0x3ad6960,'488bc44c8948204c8940184889501048'],[0x3ad7ee0,'48895c24084488442418488954241055'],[0x3ab0800,'4056574883ec4880']]){
   const bytes=new Uint8Array(b.add(r).readByteArray(hex.length/2));
   if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)throw Error('Luna observer signature mismatch');
  }
 // A real invocation creates the thread scope, including calls whose native
 // display predicate rejects FX or whose Niagara resource produces no component.
 listeners.push(Interceptor.attach(b.add(0x3ad3560),{
  onEnter(a){if(stopped)return;try{
   const c=localSkill(a[0]);if(!c)return;
   const name=Memory.alloc(8);name.writePointer(a[3]);c.fx=fname(name);c.id=++cast;c.started=Date.now();c.out=a[1];
   c.display=null;c.assets=[];this.scope=c;const s=scopes.get(this.threadId)||[];s.push(c);scopes.set(this.threadId,s);
   if(invocations.size>=64)invocations.delete(invocations.keys().next().value);
   const key=c.ability.toString();invocations.set(key,(invocations.get(key)||0)+1);
  }catch(e){error('spawn_enter',e);}},
  onLeave(){const c=this.scope;if(!c)return;try{if(!stopped){const created=components(c.out);
   for(const p of created){if(particles.size>=128)particles.delete(particles.keys().next().value);
    particles.set(p.key,{id:c.id,skill:c.skill,fx:c.fx,born:Date.now(),ability:c.ability.toString()});}
   emit('spawn_return',{id:c.id,skill:c.skill,fx:c.fx,display:c.display,count:created.length,active:created.map(v=>v.active),assets:c.assets});
  }}catch(e){error('spawn_return',e);}finally{pop(this.threadId,c);}}
 }));
 listeners.push(Interceptor.attach(b.add(0x3ad5960),{
  onEnter(a){const c=top(this.threadId);if(c&&c.iface.equals(a[0]))this.scope=c;},
  onLeave(r){if(this.scope&&!stopped)this.scope.display=!!(r.toInt32()&255);}
 }));
 listeners.push(Interceptor.attach(b.add(0x3ad6960),{
  onEnter(a){const c=top(this.threadId);if(!c||!c.iface.equals(a[0])||stopped)return;try{
   const p=a[4],asset=p.add(0x10).readPointer();
   this.scope=c;this.out=a[1];this.record={asset:live(asset)?fname(asset.add(0x18)):'',delay:p.add(0x18).readFloat(),
    remove_with_ability:!!p.add(0x80).readU8(),remove_immediately:!!p.add(0x81).readU8(),scale_aoe:!!p.add(0x82).readU8(),
    aoe_scale:this.context.rsp.add(0x40).readFloat(),scalars:scalars(a[5])};
  }catch(e){error('niagara_enter',e);}},
  onLeave(){if(!this.scope||!this.record||stopped)return;try{this.record.count=count(this.out,16);if(this.scope.assets.length<8)this.scope.assets.push(this.record);}catch(e){error('niagara_return',e);}}
 }));
 // The cleanup cache stores two flags followed by FWeakObjectPtr in 12 bytes.
 // Match index AND serial against components observed during the original call.
 listeners.push(Interceptor.attach(b.add(0x3ad7ee0),{
  onEnter(a){if(stopped||!particles.size)return;try{
   const n=count(a[1],128),data=a[1].readPointer(),ability=a[0].sub(0x50).toString(),rows=[];
   for(let i=0;i<n;i++){const p=data.add(i*12),key=p.add(4).readS32()+':'+p.add(8).readU32(),seen=particles.get(key);
    if(!seen||seen.ability!==ability)continue;
    const remove=!!p.readU8(),onlyAbility=!!(a[2].toInt32()&255);
    rows.push({id:seen.id,skill:seen.skill,fx:seen.fx,age_ms:Date.now()-seen.born,remove:!onlyAbility||remove,immediate:!!p.add(1).readU8()});
    particles.delete(key);
   }if(rows.length)emit('cleanup',{components:rows.slice(0,8)});
  }catch(e){error('cleanup',e);}}
 }));
 listeners.push(Interceptor.attach(b.add(0x3ab0800),{
  onEnter(a){if(stopped)return;try{const c=localSkill(a[0].add(0x50));if(!c)return;
   const key=c.ability.toString(),n=invocations.get(key)||0;invocations.delete(key);
   emit('ability_end',{skill:c.skill,fx_invocations:n,cancelled:!!(a[1].toInt32()&255),state:c.ability.add(0x1b2).readU8()});
  }catch(e){error('ability_end',e);}}
 }));
 timer=setTimeout(()=>{if(!stopped){emit('timeout',{records:reports});stop();}},300000);
 send({event:'native_luna_fx_diagnostic',phase:'ready',description:'Read-only; stops after 64 records or 5 minutes; no gameplay writes, tick hooks or skill replay.'});
 }catch(e){error('install',e);stop();}
})();
