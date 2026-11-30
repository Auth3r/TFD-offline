// 773919/59784: ordinary category visibility only. Preserve native price,
// ownership, Product.Type and purchase paths, including all recharge products.
// Based on the verified limited GPW_SHOP_VISIBILITY_COMPAT contract.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.shopVisibilityVerified!==true)
  throw Error('773919 shop signatures were not verified before hooks');
 const cfg=LAUNCH.shop_visibility||{},emit=(event,fields={})=>send({event,...fields});
 const stop=(reason,fields={})=>{emit('native_shop_visibility_stopped',{active:false,reason,...fields});return;};
 if(cfg.enabled!==true){emit('native_shop_visibility_disabled',{active:false});return;}
 const mod=Process.mainModule,b=mod.base;
 if(mod.name.toLowerCase()!=='m1-win64-shipping.exe'||Process.arch!=='x64'||Process.pointerSize!==8||
    cfg.protocol_revision!==773919||cfg.client_sha256!=='59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896'||
    cfg.catalog_source_sha256!=='a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316'||
    cfg.utc_sale_window!==true||typeof LAUNCH.account_uid!=='string'||!/^\d+$/.test(LAUNCH.account_uid)||BigInt(LAUNCH.account_uid)<=0n)
  return stop('target_or_local_identity_guard');
 const windows=new Map(),pairs=new Map(),recharge=tid=>tid>=103400001&&tid<=103400006;
 try {
  if(!Array.isArray(cfg.pairs)||cfg.pairs.length<1||cfg.pairs.length>10000||typeof cfg.catalog_sha256!=='string'||!/^[0-9a-f]{64}$/.test(cfg.catalog_sha256))throw Error('catalog_count_or_digest');
  for(const row of cfg.pairs){
   if(!Array.isArray(row)||row.length!==4)throw Error('catalog_row');
   const [shop,tid,start,end]=row;
   if(!Number.isInteger(shop)||shop<=0||shop>2147483647||!Number.isInteger(tid)||tid<=0||tid>2147483647||
      typeof start!=='string'||typeof end!=='string'||!/^\d+$/.test(start)||!/^\d+$/.test(end))throw Error('catalog_value');
   if(recharge(tid))continue;
   const window=[BigInt(start),BigInt(end)];
   if(window[0]>9223372036854775807n||window[1]>9223372036854775807n||(window[1]!==0n&&window[1]<=window[0]))throw Error('catalog_time');
   const key=shop+':'+tid;
   if(pairs.has(key))throw Error('catalog_duplicate');
   if(windows.has(tid)&&windows.get(tid).some((value,index)=>value!==window[index]))throw Error('catalog_conflicting_time');
   windows.set(tid,window);pairs.set(key,window);
  }
  if(!pairs.size)throw Error('empty_ordinary_catalog');
 }catch(error){return stop('catalog_guard',{error:String(error)});}
 const specs=[
  ['period',0x3da44e0,'48896c24184889742420574883ec6048'],
  ['visibility',0x46394f0,'48895c2408574883ec20488b01488bd9'],
  ['shop_id_list_caller',0x463d62b,'e8c0beffff84c0755b'],
  ['category_name_list_caller',0x463d1fb,'e8f0c2ffff84c07559'],
  ['live_category_item_lookup_caller',0x463cdfa,'e8f1c6ffff84c07514']
 ];
 for(const [name,rva,hex] of specs){
  try{
   const bytes=new Uint8Array(b.add(rva).readByteArray(hex.length/2));
   if(bytes.length!==hex.length/2||bytes.some((value,index)=>value!==parseInt(hex.slice(index*2,index*2+2),16)))return stop('signature_guard',{hook:name,rva:rva.toString(16)});
  }catch(error){return stop('signature_read',{hook:name,error:String(error)});}
 }
 // The native predicate follows this same local player. All three helper
 // functions are already verified by the authenticated central entry gate.
 const playerOf=new NativeFunction(b.add(0x72cd890),'pointer',['pointer','int']);
 const accountOf=new NativeFunction(b.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(b.add(0x6ebefd0),'int',['pointer']);
 function localOwner(context){
  if(context.isNull()||(context.add(8).readU32()&0x60000030))return false;
  const pc=playerOf(context,0);if(pc.isNull()||(pc.add(8).readU32()&0x60000030)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const component=pc.add(0x830).readPointer();if(component.isNull())return false;
  const account=accountOf(component);
  return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 // Match the SQL purchase path's actual UTC range; never alter a game clock.
 const active=window=>{const now=BigInt(Date.now())*10000n+621355968000000000n;return !!window&&(window[0]===0n||now>=window[0])&&(window[1]===0n||now<window[1]);};
 const callers=[0x463d630,0x463d200,0x463cdff],callerNames=callers.map(value=>'0x'+value.toString(16));
 const counts={period_calls:0,period_overrides:0,visibility_calls:0,visibility_overrides:0,read_errors:0};
 const changed=(kind,original,fields)=>{counts[kind+'_overrides']++;if(counts[kind+'_overrides']<=12)emit('native_shop_visibility_override',{kind,original_int32:original,original_low8:original&255,replacement:0,...fields});};
 const handles=[];
 try {
  handles.push(Interceptor.attach(b.add(0x3da44e0),{
   onEnter(args){counts.period_calls++;this.allow=false;try{
    if(args[1].isNull()||!localOwner(args[0]))return;
    this.tid=args[1].add(8).readS32();if(recharge(this.tid))return;
    this.window=windows.get(this.tid);this.allow=active(this.window);
   }catch(error){counts.read_errors++;}},
   onLeave(result){if(!this.allow||!active(this.window))return;const original=result.toInt32();if(!(original&255))return;result.replace(0);changed('period',original,{product_tid:this.tid});}
  }));
  handles.push(Interceptor.attach(b.add(0x46394f0),{
   onEnter(args){counts.visibility_calls++;this.allow=false;try{
    const index=callers.findIndex(value=>this.returnAddress.equals(b.add(value)));
    if(index<0||!localOwner(args[0]))return;
    const object=args[0],row=object.add(0x28).readPointer();if(row.isNull())return;
    this.shop=object.add(0x84).readS32();this.tid=row.add(8).readS32();if(recharge(this.tid))return;
    this.caller=callerNames[index];this.window=pairs.get(this.shop+':'+this.tid);this.allow=active(this.window);
   }catch(error){counts.read_errors++;}},
   onLeave(result){if(!this.allow||!active(this.window))return;const original=result.toInt32();if(!(original&255))return;result.replace(0);changed('visibility',original,{shop_tid:this.shop,product_tid:this.tid,caller_rva:this.caller});}
  }));
 }catch(error){for(const handle of handles){try{handle.detach();}catch(_) {}}return stop('attach_failed',{error:String(error)});}
 emit('native_shop_visibility_ready',{active:true,protocol_revision:773919,pairs:pairs.size,products:windows.size,catalog_sha256:cfg.catalog_sha256,
  country_code:cfg.country_code,policy_source:cfg.policy_source,category_caller_rvas:callerNames,utc_sale_window:true,recharge_type_unchanged:true});
 setInterval(()=>emit('native_shop_visibility_counts',{...counts}),15000);
})();
