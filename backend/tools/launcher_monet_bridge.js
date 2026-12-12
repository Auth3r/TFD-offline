// V61 Monet Rune01: the Blueprint's NoTarget toast row is absent in this client.
// Supply the existing localized NoTarget string only in that failed toast's UI
// formatting call. Target collection, Shock checks and TryCommitAbility stay native.
// Evidence: evidence/native-v61-difficulty-monet-20261118.md.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.characterExtrasVerified!==true)throw Error('Character and marker native signatures were not verified');
 const base=Process.mainModule.base,scopes=new Map();
 const missing='Toast_Monet_Rune01_Active1_NoTarget',fallback='Key_UI_Character_NoTarget';
 // The actual M1UIToastMessage vtable uses the UUserWidget world getter.
 // The Niagara component getter reads a different +0x98/+0xa0 layout.
 const worldOf=new NativeFunction(base.add(0x6c15dc0),'pointer',['pointer']);
 const playerOf=new NativeFunction(base.add(0x7b12400),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x456bbb0),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6fb7b60),'int',['pointer']);
 let reported=false;
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 function localView(view){
  if(!live(view))return false;
  const vtable=view.readPointer();
  if(vtable.isNull()||!vtable.add(0x188).readPointer().equals(base.add(0x6c15dc0)))return false;
  const world=worldOf(view);if(world.isNull())return false;
  const pc=playerOf(world);if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const comp=pc.add(0x830).readPointer();if(comp.isNull())return false;
  const account=accountOf(comp);
  return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function toastOf(data){
  if(!live(data))return null;
  const wanted=base.add(0xbe547f0).readPointer(),actual=data.add(0x10).readPointer();
  if(wanted.isNull()||actual.isNull())return null;
  const depth=wanted.add(0x38).readS32(),count=actual.add(0x38).readS32();
  if(depth<0||depth>count||count>=128)return null;
  const chain=actual.add(0x30).readPointer();
  if(chain.isNull()||!chain.add(depth*8).readPointer().equals(wanted.add(0x30)))return null;
  return data.add(0x38).readPointer();
 }
 // Only this native M1UIToastMessage refresh authorizes the nested formatter.
 // A stack preserves that boundary across recursive calls on the same thread.
 Interceptor.attach(base.add(0x48e5c90),{
  onEnter(args){
   this.scope={toast:null};
   const stack=scopes.get(this.threadId)||[];stack.push(this.scope);scopes.set(this.threadId,stack);
   try{if(localView(args[0]))this.scope.toast=toastOf(args[1]);}catch(_){}
  },
  onLeave(){
   const stack=scopes.get(this.threadId);if(!stack)return;
   const at=stack.lastIndexOf(this.scope);if(at>=0)stack.splice(at,1);
   if(!stack.length)scopes.delete(this.threadId);
  }
 });
 Interceptor.attach(base.add(0x48e5600),{
  onEnter(args){try{
   const stack=scopes.get(this.threadId),scope=stack&&stack[stack.length-1],toast=args[0];
   if(!scope||!scope.toast||!scope.toast.equals(toast)||!live(toast))return;
   // Missing-row creation at 0x48e5400 -> 0x48e5af0 stores the failed key in
   // +0x38 and may put a DEFAULT toast row at +0x30. The exact override key,
   // not a null row, identifies this path. A resolved Monet row has no override.
   const text=toast.add(0x38),n=text.add(8).readS32(),capacity=text.add(12).readS32();
   if(n!==missing.length+1||capacity<n||capacity>4096)return;
   const chars=text.readPointer();if(chars.isNull()||chars.readUtf16String(n-1)!==missing)return;
   // The native formatter only reads this object. Its temporary copy borrows
   // existing parameters; native code owns the returned FString allocation.
   this.shadow=Memory.alloc(0x58);Memory.copy(this.shadow,toast,0x58);
   this.chars=Memory.allocUtf16String(fallback);
   this.shadow.add(0x38).writePointer(this.chars);
   this.shadow.add(0x40).writeS32(fallback.length+1);
   this.shadow.add(0x44).writeS32(fallback.length+1);
   args[0]=this.shadow;
   if(!reported){reported=true;send({event:'native_monet_missing_toast_resolved',key:missing,string_id:fallback});}
  }catch(_){} },
  onLeave(){this.shadow=null;this.chars=null;}
 });
})();
