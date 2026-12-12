// Client 773919 / 59784c80: authenticated owned-module recommendation preview only.
// Passive mission/HTTP/decoder diagnostics remain withdrawn. The native decoder,
// callback and destructor own result arrays; applying a preview uses normal equip RPCs.
(() => {
 'use strict';
 if(!LAUNCH.recommendation_rules)return;
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.recommendationPreviewVerified!==true)throw Error('Recommendation native signatures were not verified');
 const b=Process.mainModule.base;let reports=0;
 function emit(event,fields){if(reports++<500)send({event,...fields});}
 const recommendations=new Map();
 const recPlayerOf=new NativeFunction(b.add(0x73c6050),'pointer',['pointer','int']);
 const recControllerClass=new NativeFunction(b.add(0x33bf750),'pointer',[]);
 const recIsChildOf=new NativeFunction(b.add(0x11692b0),'uint8',['pointer','pointer']);
 const recAccountOf=new NativeFunction(b.add(0x456bbb0),'pointer',['pointer']);
 const recNetMode=new NativeFunction(b.add(0x6fb7b60),'int',['pointer']);
 const recOwnerOf=new NativeFunction(b.add(0x41ab120),'pointer',['pointer','uint8','int']);
 const decodeRecommendation=new NativeFunction(b.add(0x41cdc70),'bool',['pointer','pointer']);

 Interceptor.attach(b.add(0x41ad1e0),{
  onEnter(a){this.span={owner_type:a[1].toInt32()&255,owner_tid:a[2].toInt32(),json_ready:false,http_dispatched:false,missing_endpoint:false};
   try{
    const pc=recPlayerOf(a[0],0);
    if(!pc.isNull()&&recIsChildOf(pc.add(0x10).readPointer(),recControllerClass())&&recNetMode(pc)===0){const comp=pc.add(0x830).readPointer();
     if(!comp.isNull()){const account=recAccountOf(comp);
      if(!account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid&&account.add(0x358).readPointer().equals(a[0])){
       this.span.local=true;const owner=recOwnerOf(a[0],this.span.owner_type,this.span.owner_tid);
       this.span.trigger_open=!owner.isNull()&&owner.add(0x84).readU8()===1;
      }
     }
    }
   }catch(e){emit('native_rune_recommendation_observer_error',{phase:'owner',error:String(e)});}
   this.thread=Process.getCurrentThreadId();
   if(!recommendations.has(this.thread))recommendations.set(this.thread,[]);
   recommendations.get(this.thread).push(this.span);
   emit('native_rune_recommendation_requested',{owner_type:this.span.owner_type,owner_tid:this.span.owner_tid});},
  onLeave(){delete this.span.input;emit('native_rune_recommendation_returned',this.span);
   const stack=recommendations.get(this.thread);if(stack){stack.pop();if(!stack.length)recommendations.delete(this.thread);}}
 });
 const recommendation=()=>{const s=recommendations.get(Process.getCurrentThreadId());return s&&s[s.length-1];};
 // Mid-function probes must be instruction listeners: a function listener can
 // corrupt an outer onLeave return address when its stack frame is still active.
 Interceptor.attach(b.add(0x41adcc6),function(){try{
  const span=recommendation();if(!span)return;
  const value=this.context.rbp.add(0x48),count=value.add(8).readS32();
  if(count<1||count>524288)return;
  const json=JSON.parse(value.readPointer().readUtf16String(count-1));
  span.json_ready=true;if(span.local)span.input=json;
  emit('native_rune_recommendation_input',{owner_type:span.owner_type,owner_tid:span.owner_tid,
   module_capacity:json.module_capacity??json.Module_capacity,
   module_count:(json.module_hold??json.Module_hold??[]).length,
   slot_count:(json.module_slots??json.Module_slots??[]).length});
 }catch(e){emit('native_rune_recommendation_observer_error',{error:String(e)});}});
 // NX is absent offline. Fill its ordinary failure callback with a native
 // decoded response; the original callback/destructor own all native arrays.
 // Never grant a module or apply a loadout here: preview selection still uses
 // the game's regular equip RPC and server-side ownership/capacity checks.
 const field=(o,k)=>o[k]??o[k[0].toUpperCase()+k.slice(1)];
 const enumValue=(v,names)=>Number.isInteger(v)?v:names[String(v).split('::').pop()];
 const socketNames={None:0,Neutral:1,Blue:2,Red:3,Green:4,Yellow:5,Purple:6};
 const subclassNames={Main:0,CharacterSub:1,SkillRune:2,Trigger:3};
 function recommend(span){
  const q=span.input,rules=LAUNCH.recommendation_rules,capacity=Number(field(q,'module_capacity')),mastery=Number(field(q,'mastery_rank'));
  const held=field(q,'module_hold'),slotList=field(q,'module_slots');
  if(!Number.isInteger(mastery)||mastery<0||mastery>40||!Number.isInteger(capacity)||capacity<0||capacity>1000||!Array.isArray(held)||held.length>10000||!Array.isArray(slotList)||slotList.length>32)throw Error('Invalid recommendation input');
  const items=held.map(m=>{
   const tid=Number(field(m,'tid')),level=Number(field(m,'enchantlevel')),d=rules.modules[String(tid)],lv=d&&d.levels[String(level)];
   if(!d||!lv||lv[2]>mastery||d.kind==='ancestor'||d.sub===3&&!span.trigger_open)return null;
   if(span.owner_type===1&&(d.rune_class!==1||d.players.length&&!d.players.includes(span.owner_tid)))return null;
   if(span.owner_type===2){const weapon=rules.weapons[String(span.owner_tid)];if(!weapon||d.rune_class!==weapon[0]||d.limited_class&&d.limited_class!==weapon[1])return null;}
   const socket=d.socket;if(!Number.isInteger(socket))return null;
   return {tid,level,d,lv,socket,module:m,group:String(d.group||'')};
  }).filter(Boolean);
  const positions=slotList.map(s=>({type:enumValue(field(s,'type'),subclassNames),index:Number(field(s,'index')),sockets:(field(s,'socket')||[]).map(v=>enumValue(v,socketNames))}));
  if(positions.some(s=>!Number.isInteger(s.type)||!Number.isInteger(s.index)||s.index<0||s.index>31||s.sockets.some(v=>!Number.isInteger(v))))throw Error('Invalid recommendation sockets');
  const used=new Set(),groups=new Set(),occupied=new Set(),result=[];
  let spent=0;
  function cost(m,s){
   const matched=s.sockets.includes(m.socket),neutral=m.socket===1||!matched&&s.sockets.includes(1),c=rules.cost;
   const round=(v,f)=>Math.floor(Math.fround(Math.fround(v)*Math.fround(f))+.5);
   return (neutral?m.lv[0]:round(m.lv[0],matched?1-c.RuneCostReduceValue:1+c.RuneCostIncreaseValue))-
    (neutral?m.lv[1]:round(m.lv[1],matched?1+c.CapacityIncreaseCorrection:1-c.CapacityReduceCorrection));
  }
  // Capacity-granting sub modules first, then upgraded modules with compatible
  // polarity. Same-template and mutually exclusive group collisions are removed.
  for(let pass=0;pass<positions.length;pass++){
   let best=null;
   for(const s of positions){const key=s.type+':'+s.index;if(occupied.has(key))continue;
    for(const m of items){if(m.d.sub!==s.type||used.has(m.tid)||(m.group&&groups.has(m.group)))continue;
     const price=cost(m,s);if(spent+price>capacity)continue;
     const score=(price<0?100000:0)+(s.type===2?2000:0)+m.level*100+m.d.tier*10-price;
     if(!best||score>best.score)best={s,m,key,price,score};
    }
   }
   if(!best)break;const {s,m,key,price}=best;occupied.add(key);used.add(m.tid);if(m.group)groups.add(m.group);spent+=price;
   result.push({slot:{type:s.type,index:s.index},module:m.module});
  }
  if(!result.length)throw Error('No owned modules fit available sockets and capacity');
  return {description:'本地模块推荐',results:[{theme_index:0,theme_name:'本地推荐',items:result,
   context:'根据已拥有模块、强化等级、槽位极性及容量生成',sub_context:'可预览后装配，也可自行调整',model_id:'local-owned-v24'}]};
 }
 Interceptor.attach(b.add(0x41ae52c),function(){try{
  const span=recommendation();if(!span||!span.local||!span.missing_endpoint||!span.input)return;
  const response=recommend(span),json=JSON.stringify(response),chars=Memory.allocUtf16String(json),str=Memory.alloc(16);
  str.writePointer(chars);str.add(8).writeS32(json.length+1);str.add(12).writeS32(json.length+1);
  if(!decodeRecommendation(str,this.context.rbp.sub(8)))throw Error('Native recommendation decoder rejected local result');
  this.context.rsp.add(0x30).writeU8(1);
  emit('native_rune_recommendation_local',{owner_type:span.owner_type,owner_tid:span.owner_tid,count:response.results[0].items.length,result:true});
 }catch(e){emit('native_rune_recommendation_error',{phase:'local_preview',error:String(e)});}});
 Interceptor.attach(b.add(0x41ae4fb),function(){const span=recommendation();if(span)span.missing_endpoint=true;});
 send({event:'native_rune_recommendation_ready',local_preview:true,passive_diagnostics:false});
})();
