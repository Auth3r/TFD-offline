// Target773919 M1BattleZoneWorldSettings::BeginPlay (144047f30) assigns its
// VerticalLimitZ to the shared world's +2d4. In the local Standalone field,
// multiple zone levels are loaded together, so the last zone can lower the
// ceiling below another zone's normal terrain. Use the highest ceiling of the
// loaded zones. Original out-of-bounds volumes and countdown logic still run.
(() => {
 'use strict';const base=Process.mainModule.base;
 const worldOf=new NativeFunction(base.add(0x6ea33b0),'pointer',['pointer']);
 const settingsOf=new NativeFunction(base.add(0x7a1af20),'pointer',['pointer','uint8']);
 const ceilings=new Map();
 Interceptor.attach(base.add(0x4047f30),{
  onEnter(args){this.actor=args[0];},
  onLeave(){
   try{
    const actor=this.actor;
    if(!actor.readPointer().equals(base.add(0x974b720)))return;
    const limit=actor.add(0x258).readFloat();
    if(!Number.isFinite(limit)||Math.abs(limit)<=1e-8)return;
    const world=worldOf(actor);if(world.isNull())return;
    const settings=settingsOf(world,1);if(settings.isNull())return;
    const nativeLimit=settings.add(0x2d4).readFloat();
    if(!Number.isFinite(nativeLimit)){
     send({event:'native_local_world_ceiling_unavailable',reason:'non_finite_native_limit'});return;
    }
    const key=world.toString()+':'+world.add(0xc).readU32()+':'+settings.toString();
    const previous=ceilings.get(key),ceiling=previous===undefined?limit:Math.max(previous,limit);
    ceilings.set(key,ceiling);
    if(nativeLimit!==ceiling){
     settings.add(0x2d4).writeFloat(ceiling);
     send({event:'native_local_world_ceiling_corrected',zone_limit:limit,previous_world_limit:nativeLimit,world_limit:ceiling});
    }
   }catch(e){send({event:'native_local_world_ceiling_error',error:String(e)});}
  }
 });
})();
