// Target 773919 / 59784c80. Apply the weekly binding used by settlement, once the authenticated local
// session is ready. Never hook the table-manager getter or force class loading.
// Layouts and DataLink resolver are pinned to build_info.CLIENT_SHA256.
(() => {
 'use strict';
 const policy=LAUNCH.period_reward_binding;if(!policy)return;
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.scheduledExtrasVerified!==true)throw Error('Scheduled native signatures were not verified');
 const base=Process.mainModule.base;
 const managerOf=new NativeFunction(base.add(0x1303fd0),'pointer',[]);
 const reference=new NativeFunction(base.add(0x13027a0),'pointer',['pointer']);
 const fname=new NativeFunction(base.add(0x51e9e60),'pointer',['pointer','pointer']);
 const release=new NativeFunction(base.add(0x11474a0),'void',['pointer']);
 const accountOf=new NativeFunction(base.add(0x456bbb0),'pointer',['pointer']);
 let done=false,failed=false;
 function name(p){
  const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));fname(p,out);
  try{const n=out.add(8).readS32();if(n<1||n>256||out.readPointer().isNull())throw Error('Weekly FName length');
   return out.readPointer().readUtf16String(n-1);
  }finally{release(out);}
 }
 function tables(manager,poolClass,battleClass){
  const map=manager.add(0x98),n=map.add(8).readS32(),free=map.add(0x34).readS32();
  if(n===0)return null;
  if(n<0||n>2048||free<0||free>n)throw Error('Weekly table map bounds');
  const data=map.readPointer(),heap=map.add(0x20).readPointer(),bits=heap.isNull()?map.add(0x10):heap;
  if(data.isNull())return null;
  let pool=null,battle=null;
  for(let i=0;i<n;i++)if(bits.add((i>>>5)*4).readU32()&(1<<(i&31))){
   const entry=data.add(i*24),klass=entry.readPointer(),object=entry.add(8).readPointer();
   if(klass.equals(poolClass))pool=object;
   if(klass.equals(battleClass))battle=object;
  }
  return pool&&!pool.isNull()&&battle&&!battle.isNull()?{pool,battle}:null;
 }
 function lookup(table,tid){
  const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));
  const vtable=table.readPointer();
  if(![0x91a1460,0x91a17d0].some(r=>vtable.equals(base.add(r))))throw Error('Weekly table identity mismatch');
  const fn=new NativeFunction(vtable.add(0x300).readPointer(),'pointer',['pointer','pointer','int']);
  fn(table,out,tid);const row=out.add(8).readPointer();
  if(row.isNull())return null;
  if(row.add(8).readS32()!==tid)throw Error('Weekly template lookup mismatch');
  return {row,key:out.readU64()};
 }
 function single(p){
  if(p.add(8).readS32()!==1||p.add(12).readS32()<1||p.add(12).readS32()>1024||p.readPointer().isNull())
   throw Error('Weekly content array differs from captured pool');
  return p.readPointer();
 }
 function prepare(){
  if(done||failed)return;
  try{
   // These globals are already-registered UScriptStructs, not lazy getters.
   const poolClass=base.add(0xbde9c50).readPointer(),battleClass=base.add(0xbdea028).readPointer();
   if(poolClass.isNull()||battleClass.isNull())return;
   const manager=managerOf();if(manager.isNull())return;
   const found=tables(manager,poolClass,battleClass);if(!found)return;
   const source=lookup(found.pool,policy.pool_id),target=lookup(found.battle,policy.tid);
   if(!source||!target)return;
   const row=source.row,link=single(row.add(80)),magnification=single(row.add(96));
   const targetName=Memory.alloc(8);targetName.writeU64(target.key);
   if(name(targetName)!==policy.name||link.add(48).readS32()!==5||
      magnification.add(8).readS32()!==policy.multiplier)throw Error('Weekly target/type/multiplier mismatch');
   const currentName=name(link.add(40)),current=reference(link);
   const old=currentName===policy.old_name&& !current.isNull()&&current.add(8).readS32()===policy.old_tid;
   const corrected=currentName===policy.name&&current.equals(target.row);
   if((!old&&!corrected)||name(magnification)!==currentName)throw Error('Weekly original binding mismatch');
   if(old){
    const original=link.add(40).readU64(),originalMultiplier=magnification.readU64();
    try{
     link.add(40).writeU64(target.key);magnification.writeU64(target.key);
     // The ORIGINAL resolver detects the changed FName and refreshes its cache.
     // Do not overwrite DataLink's table pointer, cache or vtable ourselves.
     if(!reference(link).equals(target.row))throw Error('Weekly native reference did not resolve the target');
    }catch(error){
     link.add(40).writeU64(original);magnification.writeU64(originalMultiplier);reference(link);throw error;
    }
   }
   done=true;send({event:'native_period_reward_binding_ready',pool_id:policy.pool_id,content_tid:policy.tid});
  }catch(error){failed=true;send({event:'native_period_reward_binding_error',error:String(error)});}
 }
 // The existing AccountLoaded listener delivers its captured native component
 // after native state commits. Do not add a second enter/leave state handoff.
 function onAccountLoaded(component){try{
  if(!component||typeof component.isNull!=='function')throw Error('Weekly account callback component missing or invalid');
  if(component.isNull())return;
  const account=accountOf(component);
  if(!account.isNull()&&account.add(0x28).readS64().toString()===String(LAUNCH.account_uid))prepare();
 }catch(error){send({event:'native_period_reward_binding_error',phase:'account_ready',error:String(error)});}}
 globalThis.LauncherPeriodRewards={prepare,onAccountLoaded};
})();
