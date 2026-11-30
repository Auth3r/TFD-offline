// Preserve the original BP_VoidBattleMode -> BP_MissionTaskVoidBattleBoss -> Wallcrasher fix.
// Current join instruction and FURL layout verified statically; live check remains pending.
// Exact client SHA256 a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316.
// Standalone join builds FURL directly; it does not call SetClientTravel.
(() => {
 'use strict';
 const b=Process.mainModule.base,componentOf=new NativeFunction(b.add(0x455ba70),'pointer',['pointer']),accountOf=new NativeFunction(b.add(0x44bfc80),'pointer',['pointer']),netMode=new NativeFunction(b.add(0x6ebc350),'int',['pointer']);
 const addOption=new NativeFunction(b.add(0x79b67c0),'void',['pointer','pointer']);
 const mode='/Game/Blueprints/Game/BP_VoidBattleMode.BP_VoidBattleMode_C',option=Memory.allocUtf16String('game='+mode);
 function fs(p){const n=p.add(8).readS32();if(n<0||n>16384)throw Error('Invalid FString bounds');return n?p.readPointer().readUtf16String(n-1):'';}
 function eligible(self,url){
  if(self.isNull()||!self.readPointer().equals(b.add(0x9b72eb0))||self.add(0x145).readU8()!==1||
     self.add(0x64).readS32()!==610003010||self.add(0x68).readS32()!==654000001||self.add(0x6c).readU8()!==1)return false;
  const component=componentOf(self);if(component.isNull())return false;
  const pc=component.add(0x98).readPointer();if(pc.isNull()||netMode(pc)!==0)return false;
  const a=accountOf(component);if(a.isNull()||a.add(0x28).readS64().toString()!==LAUNCH.account_uid)return false;
  if(!['map_1015_p','/game/bg/maps/s3_epicbossfield01/map_1015_p'].includes(fs(url.add(0x28)).toLowerCase()))return false;
  const n=url.add(0x50).readS32(),p=url.add(0x48).readPointer();if(n<0||n>64||(n&&p.isNull()))return false;
  const opts=new Map();for(let i=0;i<n;i++){const v=fs(p.add(i*16)),eq=v.indexOf('='),key=(eq<0?v:v.slice(0,eq)).toLowerCase();if(opts.has(key))return false;opts.set(key,eq<0?'':v.slice(eq+1));}
  return opts.has('standalone')&&opts.get('maptemplateid')==='610003010'&&opts.get('mapsubtype')==='1'&&opts.get('mapsubdataid')==='654000001'&&!opts.has('game');
 }
 for(const [rva,hex] of [[0x44fad46,'488d55c0488bce'],[0x79b67c0,'48894c24085355565741574883ec30']]){
  const bytes=Array.from(new Uint8Array(b.add(rva).readByteArray(hex.length/2))).map(v=>v.toString(16).padStart(2,'0')).join('');if(bytes!==hex)throw Error('Wallcrasher join signature mismatch: '+rva.toString(16));
 }
 Interceptor.attach(b.add(0x44fad46),function(){try{
  const self=this.context.rsi,url=this.context.rbp.sub(0x40);
  if(self.add(0x64).readS32()!==610003010)return;
  if(!eligible(self,url))return;
  addOption(url,option);send({event:'native_field_boss_spawn_state',map_template_id:610003010,instance_id:654000001,phase:'standalone_mode_selected',description:'Selected native VoidBattle mode for Wallcrasher; spawn requires separate confirmation.'});
 }catch(e){send({event:'native_field_boss_error',phase:'wallcrasher_standalone_mode',error:String(e)});}});
 send({event:'native_wallcrasher_mode_bridge_ready'});
})();
