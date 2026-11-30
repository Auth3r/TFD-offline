// Read-only static-schema extraction on the game's table manager thread.
// BULK_SCHEMAS is supplied by the validated host descriptor generator.
(() => {
 'use strict';
 if(Process.mainModule.name.toLowerCase()!=='m1-win64-shipping.exe')throw Error('Wrong process');
 const base=Process.mainModule.base, schemas=BULK_SCHEMAS;
 const manager=new NativeFunction(base.add(0x12acfb0),'pointer',[]);
 const fname=new NativeFunction(base.add(0x5002370),'pointer',['pointer','pointer']);
 const release=new NativeFunction(base.add(0x110b460),'void',['pointer']);
 const reference=new NativeFunction(base.add(0x12ab780),'pointer',['pointer']);
 const findNamed=new NativeFunction(base.add(0x12ad420),'bool',['pointer','pointer','uint64','pointer','pointer']);
 // This shipped preset table has 14 distinct FNames but the same saturated
 // int32 TemplateId (2147483647). Its identity must retain the native row name.
 const rowNameTables=new Set(['M1MissionPlayerAbilityGroupPresetData']);
 const emit=(event,data={})=>send({event,...data});
 const names=new Map(),index=new Map(),tables=new Map(),cache=new Map();
 let initialized=false,busy=false,done=false,indexQueue=[],queue=[],active=null,total=0,tableCount=0;
 let worldReady=typeof BULK_REQUIRE_WORLD==='undefined'||!BULK_REQUIRE_WORLD;
 if(!worldReady)Interceptor.attach(base.add(0x4dd0700),{onEnter(a){this.world=(a[2].toInt32()&65535)===1400&&a[0].readPointer().add(0x10).readPointer().equals(base.add(0x4dce540));},onLeave(){if(this.world)worldReady=true;}});
 const priority=['M1MapData','M1MapBattleZoneData','M1NpcData','M1CharacterLevelData','M1MasteryLevelData',
  'M1ProficiencyData','M1RuneLoadoutProgressionData','M1MissionData','M1DropGroupData','M1DropItem',
  'M1ResearchData','M1CommonShopData','M1ProductData','M1MonsterData','M1MonsterAIData'];
 function name(p){
  const key=p.readU64().toString();if(names.has(key))return names.get(key);
  const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));fname(p,out);
  const n=out.add(8).readS32();if(n<0||n>8192)throw Error('name bounds');
  const value=n?out.readPointer().readUtf16String(n-1):'';release(out);names.set(key,value);return value;
 }
 function text(p){const n=p.add(8).readS32();if(n<0||n>32768)throw Error('string bounds');return n?p.readPointer().readUtf16String(n-1):'';}
 function fields(n,seen=new Set()){
  if(cache.has(n))return cache.get(n);if(seen.has(n))throw Error('schema inheritance cycle');seen.add(n);
  const s=schemas[n];if(!s)return [];
  const values=s.base?fields(s.base,seen).slice():[];values.push(...s.fields);cache.set(n,values);return values;
 }
 function allocated(t,i){return !!(t.bits.add((i>>>5)*4).readU32()&(1<<(i&31)));}
 function isLink(n){const seen=new Set();while(n&&!seen.has(n)){if(n==='DataLinkBase')return true;seen.add(n);n=schemas[n]?schemas[n].base:null;}return false;}
 function tidOffset(n){const f=fields(n).find(f=>f.name==='TemplateId');return f?f.offset:null;}
 function namedLookup(t,entry,row){
  const outTable=Memory.alloc(Process.pointerSize),outRow=Memory.alloc(Process.pointerSize);
  outTable.writePointer(ptr(0));outRow.writePointer(ptr(0));
  return findNamed(manager(),t.klass,entry.readU64(),outTable,outRow)&&
    outTable.readPointer().equals(t.object)&&outRow.readPointer().equals(row);
 }
 function link(p,n){
  const row=reference(p);if(row.isNull())return null;
  const candidates=index.get(row.toString());if(!candidates)throw Error('reference outside indexed tables');
  const expected=n.replace(/Link$/,'');const e=candidates.find(e=>e.className===expected)||candidates[0];
  const off=tidOffset(e.className),value={ClassName:e.className,RowName:name(e.entry)};
  if(off!==null){
   const tid=row.add(off).readS32();
   if(rowNameTables.has(e.className)){
    if(!namedLookup(e.table,e.entry,row))throw Error('native row-name reference lookup mismatch');
    value.lookup_kind='row_name';
   }else{
    const out=Memory.alloc(16);e.table.lookup(e.table.object,out,tid);
    if(!out.add(8).readPointer().equals(row))throw Error('native reference lookup mismatch');
   }
   value.TemplateId=tid;value.lookup_verified=true;
  }else value.lookup_verified=false;
  return value;
 }
 function scalar(p,f,depth,errors,path){
  if(depth>18)throw Error('nested value depth');
  switch(f.kind){
   case 'u8':return p.readU8();case 'i8':return p.readS8();case 'i16':return p.readS16();
   case 'u16':return p.readU16();case 'i32':return p.readS32();case 'u32':return p.readU32();
   case 'i64':return p.readS64().toString();case 'u64':return p.readU64().toString();
   case 'bool':return !!(p.readU8()&f.mask);
   case 'float':case 'double':{const v=f.kind==='float'?p.readFloat():p.readDouble();if(!Number.isFinite(v))throw Error('nonfinite numeric field');return v;}
   case 'name':return name(p);case 'string':return text(p);
   case 'struct':
    if(f.struct==='M1TemplateId')return p.readS32();
    if(f.struct==='DateTime'||f.struct==='Timespan')return p.readS64().toString();
    if(f.struct&&(f.struct==='DataLink'||f.struct.endsWith('DataLink')))return link(p,f.struct);
    return structure(p,f.struct,depth+1,errors,path);
   case 'array':{
    const count=p.add(8).readS32(),capacity=p.add(12).readS32(),inner=f.inner;
    if(count<0||count>32768||capacity<count||capacity>1000000)throw Error('array bounds');
    if(!inner||!inner.size)throw Error('unresolved array element');
    const data=p.readPointer();if(count&&data.isNull())throw Error('null array data');
    const rows=[];for(let i=0;i<count;i++)rows.push(scalar(data.add(i*inner.size),inner,depth+1,errors,path+'['+i+']'));
    return rows;
   }
   default:throw Error('unsupported property kind '+f.flags);
  }
 }
 function structure(p,n,depth,errors,path){
  const s=schemas[n];if(!s)throw Error('unknown structure '+n);
  if(n==='TableRowBase')return {};
  const props=fields(n);
  // Some shipped row types really contain only the TableRowBase vptr.
  // They have row names but no reflected values; do not invent server fields.
  if(!props.length){
   if(s.base&&schemas[s.base]&&s.size===schemas[s.base].size&&!fields(s.base).length)return {};
   throw Error('no reflected fields '+n);
  }
  const result={};
  const dataLink=isLink(n);if(dataLink)result.Reference=link(p,n);
  for(const f of props){const key=path?path+'.'+f.name:f.name;
   try{
    // The native resolver covers the soft table pointer in DataLinkBase.
    if(dataLink&&f.descriptor_va===schemas.DataLinkBase.fields[0].descriptor_va)continue;
    if(f.offset<0||!f.size||f.offset+f.size>s.size)throw Error('unresolved field size or offset');
    result[f.name]=scalar(p.add(f.offset),f,depth+1,errors,key);
   }catch(e){errors.push({path:key,reason:String(e),descriptor_va:f.descriptor_va});}
  }
  return result;
 }
 Interceptor.attach(base.add(0x3c3d160),{onLeave(){
  if(done||busy||!worldReady)return;busy=true;
  try{
   if(!initialized){
    const m=manager();if(m.isNull())return;const map=m.add(0x98),slots=map.add(8).readS32(),free=map.add(0x34).readS32();
    if(slots<1||slots>2048||free<0||free>slots)return;
    if(slots-free<400)return;
    if(slots-free!==400)throw Error('Runtime table registry differs from this build inventory');
    const data=map.readPointer(),heap=map.add(0x20).readPointer(),bits=heap.isNull()?map.add(0x10):heap;
    for(let i=0;i<slots;i++)if(bits.add((i>>>5)*4).readU32()&(1<<(i&31))){
     const e=data.add(i*24),klass=e.readPointer(),object=e.add(8).readPointer();if(object.isNull())continue;
     const className=name(klass.add(0x18)),count=object.add(0x38).readS32();
     if(count<0||count>100000)throw Error('table bounds');
     const rowmap=object.add(0x30),rowfree=rowmap.add(0x34).readS32(),rowheap=rowmap.add(0x20).readPointer();
     if(rowfree<0||rowfree>count)throw Error('invalid row sparse array');
     const t={className,klass,object,slots:count,allocated:count-rowfree,bits:rowheap.isNull()?rowmap.add(0x10):rowheap,index:0,start:rowmap.readPointer(),
      lookup:new NativeFunction(object.readPointer().add(0x300).readPointer(),'pointer',['pointer','pointer','int'])};
     tables.set(className,t);indexQueue.push(t);
    }
    queue=Array.from(tables.values()).sort((a,b)=>{
     const ai=priority.indexOf(a.className),bi=priority.indexOf(b.className);
     return (ai<0?999:ai)-(bi<0?999:bi)||a.className.localeCompare(b.className);
    });
    if(typeof BULK_TABLE_FILTER!=='undefined')queue=queue.filter(t=>BULK_TABLE_FILTER.includes(t.className));
    tableCount=queue.length;
    emit('bulk_tables_registry',{tables:queue.map(t=>({className:t.className,slots:t.slots,allocated:t.allocated,schema:!!schemas[t.className],reflected_fields:fields(t.className).length,lookup_kind:rowNameTables.has(t.className)?'row_name':'template_id'}))});initialized=true;
   }
   if(indexQueue.length){
    let budget=2000;
    while(indexQueue.length&&budget>0){const t=indexQueue[0];
     while(t.index<t.slots&&budget-->0){const i=t.index++;if(!allocated(t,i))continue;const entry=t.start.add(i*24),row=entry.add(8).readPointer();
      if(!row.isNull()){const key=row.toString();if(!index.has(key))index.set(key,[]);index.get(key).push({className:t.className,entry,table:t});}}
     if(t.index===t.slots){t.index=0;indexQueue.shift();}
    }
    if(!indexQueue.length)emit('bulk_reference_index',{unique_rows:index.size});return;
   }
   if(!active){
    if(!queue.length){done=true;emit('bulk_tables_complete',{rows:total,tables:tableCount});return;}
    active=queue.shift();active.count=0;active.incomplete=0;active.lookupFailures=0;
   }
   const rows=[],start=Date.now(),until=Math.min(active.index+24,active.slots);
   while(active.index<until&&Date.now()-start<12){
    const i=active.index++;if(!allocated(active,i))continue;const entry=active.start.add(i*24),row=entry.add(8).readPointer();if(row.isNull())continue;
    const errors=[];let value={},verified=false,rowName='',lookupResult=null,templateVerified=false;
    const lookupKind=rowNameTables.has(active.className)?'row_name':'template_id';
    try{
     rowName=name(entry);const off=tidOffset(active.className);
     if(off!==null){const tid=row.add(off).readS32(),out=Memory.alloc(16);active.lookup(active.object,out,tid);
      const found=out.add(8).readPointer();templateVerified=found.equals(row);
      verified=lookupKind==='row_name'?namedLookup(active,entry,row):templateVerified;
      if(!verified){
       active.lookupFailures++;const candidates=index.get(found.toString())||[];
       const match=candidates.find(e=>e.className===active.className);
       lookupResult={TemplateId:tid,ReturnedRowName:match?name(match.entry):null};
       errors.push({path:lookupKind==='row_name'?'RowName':'TemplateId',reason:lookupKind==='row_name'?'native row-name lookup mismatch':'native template lookup mismatch',lookup_result:lookupResult});
      }}
     value=structure(row,active.className,0,errors,'');
    }catch(e){errors.push({path:'$row',reason:String(e)});}
    rows.push({RowName:rowName,lookup_verified:verified,lookup_kind:lookupKind,template_lookup_verified:templateVerified,Values:value,unresolved:errors,
      empty_reflected_schema:fields(active.className).length===0});
    active.count++;total++;if(errors.length)active.incomplete++;
   }
   if(rows.length)emit('bulk_table_chunk',{className:active.className,rows});
   if(active.index===active.slots){emit('bulk_table_complete',{className:active.className,slots:active.slots,allocated:active.allocated,rows:active.count,
      incomplete_rows:active.incomplete,lookup_failures:active.lookupFailures});active=null;}
  }catch(e){done=true;emit('bulk_tables_error',{error:String(e),table:active?active.className:null});}
  finally{busy=false;}
 }});
})();
