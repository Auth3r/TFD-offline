// One native filter for the global ProcessEvent hot path. Unrelated gameplay
// events never enter the JavaScript VM. All matching callbacks retain their
// original ownership checks and synchronous enter/leave delivery semantics.
const LauncherEventRouter = (() => {
 'use strict';
 const handlers=[],rules=new Map(),frames=new Map();
 let native=null,listener=null,enter=null,leave=null,started=false;
 function register(pairs,callbacks){
  if(started)throw Error('Event routes must be registered before startup');
  const index=handlers.length;handlers.push(callbacks);
  for(const [vtable,entry] of pairs){
   const vt=vtable.toString(),fn=entry.toString();
   if(!rules.has(vt))rules.set(vt,new Map());
   const entries=rules.get(vt);
   if(entries.has(fn))throw Error('Duplicate native event route');
   entries.set(fn,index);
  }
 }
 function start(){
  if(started)return;
  started=true;
  // Invocation-local storage is distinct for nested calls and native threads.
  // Never key a call by UObject/payload pointers, which may be reused/reentrant.
  enter=new NativeCallback((token,index,self,fn,payload,threadId)=>{
   const state={threadId};frames.set(token.toString(),{state,callbacks:handlers[index]});
   try{handlers[index].onEnter.call(state,[self,fn,payload]);}
   catch(e){send({event:'bridge_error',phase:'event_router_enter',description:String(e)});}
  },'void',['pointer','uint','pointer','pointer','pointer','uint']);
  leave=new NativeCallback(token=>{
   const key=token.toString(),frame=frames.get(key);if(!frame)return;
   // Remove before dispatch: the callback may synchronously emit nested events.
   frames.delete(key);
   try{if(frame.callbacks.onLeave)frame.callbacks.onLeave.call(frame.state);}
   catch(e){send({event:'bridge_error',phase:'event_router_leave',description:String(e)});}
  },'void',['pointer']);
  const branches=[];
  for(const [vt,entries] of rules){
   branches.push(`case ${vt}ULL: switch(entry){`);
   for(const [fn,index] of entries)branches.push(`case ${fn}ULL: return ${index+1};`);
   branches.push('default: return 0;}');
  }
  native=new CModule(`
#include <gum/guminterceptor.h>
typedef unsigned long long U64;
typedef struct { unsigned int route; } Frame;
extern void deliver_enter(void*,unsigned int,void*,void*,void*,unsigned int);
extern void deliver_leave(void*);
static unsigned int select_route(void *self,void *function){
 U64 entry;
 if(!self || !function)return 0;
 entry=*(U64*)((unsigned char*)function+0xd8);
 switch(*(U64*)self){${branches.join('\n')}default:return 0;}
}
void on_enter(GumInvocationContext *ic){
 Frame *frame=gum_invocation_context_get_listener_invocation_data(ic,sizeof(Frame));
 void *self=gum_invocation_context_get_nth_argument(ic,0);
 void *function=gum_invocation_context_get_nth_argument(ic,1);
 frame->route=select_route(self,function);
 if(frame->route)deliver_enter(frame,frame->route-1,self,function,
  gum_invocation_context_get_nth_argument(ic,2),gum_invocation_context_get_thread_id(ic));
}
void on_leave(GumInvocationContext *ic){
 Frame *frame=gum_invocation_context_get_listener_invocation_data(ic,sizeof(Frame));
 if(frame->route)deliver_leave(frame);
}
`,{deliver_enter:enter,deliver_leave:leave});
  listener=Interceptor.attach(Process.mainModule.base.add(0x53b3ed0),{onEnter:native.on_enter,onLeave:native.on_leave});
  send({event:'native_event_router_ready',handlers:handlers.length,routes:[...rules.values()].reduce((n,r)=>n+r.size,0)});
 }
 // Retain module, callbacks and listener for the entire script lifetime.
 return {register,start,status:()=>({active:!!listener,frames:frames.size,native:!!native,callbacks:!!enter&&!!leave})};
})();
