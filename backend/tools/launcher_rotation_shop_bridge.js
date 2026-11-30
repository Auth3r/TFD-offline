// Pinned client a601a30d. Populate ETA's ordinary native schedule and product
// cache with the same offline catalog used by session_inventory.purchases.
// Run at the service's game-thread request points, never a per-frame scan.
(()=>{'use strict';
 const base=Process.mainModule.base,cfg=LAUNCH.rotation_shop;
 if(!cfg)return;
 const nf=(r,ret,args)=>new NativeFunction(base.add(r),ret,args);
 const worldOf=nf(0x1371980,'pointer',['pointer']);
 const firstPlayer=nf(0x3b0ef80,'pointer',['pointer']);
 const accountOf=nf(0x44bfc80,'pointer',['pointer']);
 const netMode=nf(0x6ebc350,'int',['pointer']);
 const makeName=nf(0x50ed8d0,'pointer',['pointer','pointer','int']);
 const copyShops=nf(0x1283c80,'void',['pointer','pointer','int','int']);
 const copySchedules=nf(0x1283b50,'void',['pointer','pointer','int','int']);
 const sizeProducts=nf(0x12841e0,'void',['pointer','int','int']);
 const copyProduct=nf(0x12843f0,'pointer',['pointer','pointer']);
 const destroyData=nf(0x12821d0,'void',['pointer']);
 const setSchedule=nf(0x4633cc0,'void',['pointer','int','int']);
 const registerShops=nf(0x4635760,'void',['pointer']);
 let source=null,arena=[],lastError=0;
 function alloc(n){const p=Memory.alloc(n);p.writeByteArray(new Uint8Array(n));arena.push(p);return p;}
 function name(p,text){const s=Memory.allocUtf16String(text||'None');arena.push(s);makeName(p,s,1);}
 function str(p,text){if(!text)return;const s=Memory.allocUtf16String(text);arena.push(s);p.writePointer(s);p.add(8).writeS32(text.length+1);p.add(12).writeS32(text.length+1);}
 function array(p,values,stride,write){
  if(!values.length)return;
  const data=alloc(values.length*stride);p.writePointer(data);p.add(8).writeS32(values.length);p.add(12).writeS32(values.length);
  values.forEach((v,i)=>write(data.add(i*stride),v));
 }
 function path(p,value){
  if(!value)return;name(p,value.AssetPath.PackageName);name(p.add(8),value.AssetPath.AssetName);str(p.add(16),value.SubPathString);
 }
 function product(p,v){
  p.writeS32(v.TemplateId);p.add(4).writeU8(v.Type);
  p.add(8).writeU8(v.PriceType.Type);p.add(12).writeS32(v.PriceType.Reference.TemplateId);
  array(p.add(16),v.Items,20,(q,item)=>{q.writeU8(item.Item.Type);name(q.add(4),item.Item.Id);q.add(12).writeS32(item.Amount);q.add(16).writeS32(item.PriceAmount);});
  p.add(72).writeS32(v.Mail.TemplateId);
  path(p.add(80),v.UIData.IconPath);path(p.add(112),v.UIData.IconBigPath);path(p.add(144),v.UIData.DetailImagePath);
  name(p.add(176),v.StringId);name(p.add(184),v.BGId);path(p.add(200),v.BGMaterial);
  p.add(236).writeS32(v.SortId);p.add(264).writeS32(v.BuyableCount);
  p.add(268).writeU8(v.ResetType);p.add(269).writeU8(v.ResetDayOfWeek);p.add(272).writeS32(v.ResetHour);
  p.add(312).writeU8(1);p.add(313).writeU8(1);
 }
 function build(){
  const data=alloc(48);
  array(data,cfg.shops,48,(p,v)=>{p.writeS32(v.TemplateId);p.add(4).writeU8(v.CategoryType);name(p.add(8),v.ShopGroupCategoryId);p.add(16).writeU8(v.ShopType);array(p.add(24),v.Items,4,(q,id)=>q.writeS32(id.TemplateId));p.add(40).writeS32(v.Mail.TemplateId);});
  array(data.add(16),cfg.products,320,product);
  array(data.add(32),[cfg],40,(p,v)=>{p.writeS32(v.schedule_id);p.add(16).writeS32(7);p.add(20).writeS32(v.open_seconds);array(p.add(24),v.rotations,16,(q,ids)=>array(q,ids,4,(r,id)=>r.writeS32(id)));});
  return data;
 }
 function localComponent(context){
  if(context.isNull()||(context.add(8).readU32()&0x60000030))return ptr(0);
  const world=worldOf(context);if(world.isNull())return ptr(0);
  const pc=firstPlayer(world);if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return ptr(0);
  const online=pc.add(0x830).readPointer();if(online.isNull())return ptr(0);
  const account=accountOf(online);if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return ptr(0);
  const state=world.add(0x158).readPointer();if(state.isNull())return ptr(0);
  const rules=state.add(0x2b8).readPointer();if(rules.isNull())return ptr(0);
  const comp=rules.add(0x3c0).readPointer();
  return !comp.isNull()&&comp.readPointer().equals(base.add(0x9bda828))?comp:ptr(0);
 }
 function install(comp){
  const data=comp.add(0x1b8);
  if(comp.add(0x1e8).readU8()===0||data.add(32).readPointer().isNull()||data.add(40).readS32()!==1||data.add(32).readPointer().readS32()!==cfg.schedule_id){
   if(!source)source=build();
   if(comp.add(0x1e8).readU8())destroyData(data);
   data.writeByteArray(new Uint8Array(48));comp.add(0x1e8).writeU8(1);
   copyShops(data,source.readPointer(),cfg.shops.length,0);
   const products=data.add(16);products.add(8).writeS32(cfg.products.length);sizeProducts(products,cfg.products.length,0);
   for(let i=0;i<cfg.products.length;i++)copyProduct(products.readPointer().add(i*320),source.add(16).readPointer().add(i*320));
   copySchedules(data.add(32),source.add(32).readPointer(),1,0);
   send({event:'eta_catalog_ready',products:cfg.products.length,shops:cfg.shops.length});
  }
  const week=Math.max(0,Math.floor((Date.now()-cfg.anchor_ms)/cfg.week_ms)),index=week%cfg.rotations.length;
  const startMs=cfg.anchor_ms+(week-index)*cfg.week_ms;
  const start=int64((621355968000000000n+BigInt(startMs)*10000n).toString());
  const schedule=data.add(32).readPointer();schedule.add(8).writeS64(start);
  if(comp.add(0xf8).readS32()!==cfg.schedule_id||comp.add(0xfc).readS32()!==index||comp.add(0x100).readS64().compare(start)!==0){
   setSchedule(comp,cfg.schedule_id,index);
   registerShops(comp);
   send({event:'eta_schedule_ready',rotation:index,opening_seconds:cfg.open_seconds});
  }
 }
 function failure(error){const now=Date.now();if(now-lastError>30000){lastError=now;send({event:'eta_catalog_error',error:String(error)});}}
 // These two private-world requests normally require the absent live catalog
 // service. Preserve other contexts and use native owned copies in local play.
 for(const rva of [0x45666f0,0x4566260]){
  const address=base.add(rva),original=new NativeFunction(address,'void',['pointer']);
  Interceptor.replace(address,new NativeCallback(function(self){
   let comp=ptr(0);try{comp=localComponent(self);}catch(error){failure(error);}
   if(comp.isNull()){original(self);return;}
   try{install(comp);}catch(error){failure(error);}
  },'void',['pointer']));
 }
 // Original schedule refresh first clears the selection. Restore it after
 // that native request, including opening/closing boundaries and map reloads.
 Interceptor.attach(base.add(0x46361f0),{onEnter(a){this.etaComponent=a[0];},onLeave(){try{const comp=localComponent(this.etaComponent);if(!comp.isNull())install(comp);}catch(error){failure(error);}}});
})();
