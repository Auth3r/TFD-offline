// Write a bounded native record without calling JavaScript from a fault thread.
(() => {
 'use strict';
 if(Process.platform!=='windows'||Process.arch!=='x64'||!LAUNCH.crash_log)return;
 let close=null,remove=null,file=null,handler=null,capture=null,memory=[],stopped=false,stage='native_api';
 let cleanupAttempted=false,handlerRemoval='not_registered';
 const listeners=[],cleanupErrors=[];
 const validFile=()=>file&&!file.isNull()&&!file.equals(ptr(-1));
 function status(){return {active:!!handler&&!handler.isNull(),stopped,
  cleanup_state:stopped?'complete':cleanupAttempted?'incomplete':'not_requested',handler_removal:handlerRemoval,
  module_retained:capture!==null,file_retained:!!validFile(),listeners_retained:listeners.length,
  code:capture?capture.observe.toString():null,memory:memory.slice(1).map(String),cleanup_errors:cleanupErrors.slice()};}
 function stop(){
  if(stopped)return status();cleanupAttempted=true;
  for(const listener of listeners.splice(0))try{listener.detach();}catch(e){listeners.push(listener);cleanupErrors.push(String(e));}
  if(handler&&!handler.isNull()&&remove)try{
   if(remove(handler)){handler=null;handlerRemoval='confirmed';}
   else{handlerRemoval='unconfirmed';cleanupErrors.push('Native observer removal was not confirmed');}
  }catch(e){handlerRemoval='unconfirmed';cleanupErrors.push(String(e));}
  // An unremoved handler or listener can still execute this module and use its
  // memory/file. The exported stop/status closures retain them until confirmed.
  if(listeners.length||(handler&&!handler.isNull()))return status();
  if(validFile()&&close)try{
   if(close(file))file=null;else cleanupErrors.push('Native diagnostic file close was not confirmed');
  }catch(e){cleanupErrors.push(String(e));}
  if(validFile())return status();
  stopped=true;capture=null;memory=[];return status();
 }
 try{
 rpc.exports.stopfaultobserver=stop;
 rpc.exports.faultobserverstatus=status;
 const symbol=name=>Module.getExportByName('kernel32.dll',name);
 const open=new NativeFunction(symbol('CreateFileW'),'pointer',['pointer','uint','uint','pointer','uint','uint','pointer']);
 close=new NativeFunction(symbol('CloseHandle'),'int',['pointer']);
 const phase=Memory.alloc(8);
 const output=Memory.alloc(8),busy=Memory.alloc(8),start=Memory.alloc(8),count=Memory.alloc(4);
 memory=[output,busy,start,count,phase];
 stage='create_file';
 file=open(Memory.allocUtf16String(LAUNCH.crash_log),0x40000000,7,ptr(0),2,0x80,ptr(0));output.writePointer(file);
 if(output.readPointer().equals(ptr(-1)))throw Error('Cannot create native diagnostic record');
 stage='compile';
 capture=new CModule(`
typedef unsigned int U32;
typedef unsigned long long U64;
typedef unsigned short U16;
typedef struct { U32 code,flags; void *next,*address; U32 parameter_count,padding; U64 information[15]; } Exception;
typedef struct { Exception *record; unsigned char *context; } Pointers;
typedef struct { U32 magic,version,code,thread; U64 address,memory,operation,tick; U64 registers[17]; U32 stack_count,reserved; U64 stack[32]; } Record;
extern void *output;
extern U64 busy;
extern U64 window_start;
extern U32 window_count;
extern U64 combat_phase;
extern int TryAcquireSRWLockExclusive(void*);
extern void ReleaseSRWLockExclusive(void*);
extern U64 GetTickCount64(void);
extern U32 GetCurrentThreadId(void);
extern void *RtlLookupFunctionEntry(U64,U64*,void*);
extern void *RtlVirtualUnwind(U32,U64,U64,void*,void*,void**,U64*,void*);
extern void GetCurrentThreadStackLimits(U64*,U64*);
extern int ReadProcessMemory(void*,const void*,void*,U64,U64*);
extern int SetFilePointerEx(void*,long long,long long*,U32);
extern int WriteFile(void*,const void*,U32,U32*,void*);
extern int FlushFileBuffers(void*);
void auth_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|1;}
void monster_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|3;}
// Exact-build cinematic phases are persisted by the fault handler even if
// the process exits before an asynchronous JavaScript event is delivered.
void cinematic_list_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|10;}
void cinematic_list_leave(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|11;}
void cinematic_selected_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|12;}
void cinematic_selected_leave(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|13;}
void cinematic_sequence_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|14;}
void cinematic_sequence_leave(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|15;}
void cinematic_queue_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|16;}
void cinematic_queue_leave(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|17;}
void cinematic_asset_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|18;}
void cinematic_asset_leave(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|19;}
void cinematic_trigger_enter(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|20;}
void cinematic_trigger_leave(void *context) {combat_phase=((U64)GetCurrentThreadId()<<32)|21;}
int observe(Pointers *p) {
 Record r; U32 written=0,i; U64 now,low=0,high=0;
 unsigned char context_storage[1248];
 unsigned char *context=(unsigned char*)(((U64)context_storage+15)&~15ULL);
 if(!p || !p->record || !p->context)return 0;
 if(p->record->code!=0xc0000005U && p->record->code!=0xc000001dU && p->record->code!=0xc0000094U)return 0;
 if(!TryAcquireSRWLockExclusive(&busy))return 0;
 now=GetTickCount64();
 if(now-window_start>=60000){window_start=now;window_count=0;}
 if(window_count>=64){ReleaseSRWLockExclusive(&busy);return 0;}
 window_count++;
 for(i=0;i<sizeof(r);i++)((unsigned char*)&r)[i]=0;
 r.magic=0x54464439U;r.version=2;r.code=p->record->code;r.thread=GetCurrentThreadId();
 r.address=(U64)p->record->address;r.tick=now;
 {U64 last=combat_phase;if((U32)(last>>32)==r.thread)r.reserved=(U32)last;}
 if(p->record->parameter_count>=2){r.operation=p->record->information[0];r.memory=p->record->information[1];}
 // x64 CONTEXT integer registers: offsets 120 through 248.
 for(i=0;i<17;i++)r.registers[i]=*((U64*)(p->context+120+i*8));
 // Persist the fault first, even if damaged stack metadata cannot be unwound.
 SetFilePointerEx(output,0,0,0);WriteFile(output,&r,sizeof(r),&written,0);FlushFileBuffers(output);
 for(i=0;i<1232;i++)context[i]=p->context[i];
 GetCurrentThreadStackLimits(&low,&high);
 for(i=0;i<32;i++) {
   U64 rip=*((U64*)(context+248)),rsp=*((U64*)(context+152));
   U64 image=0,frame=0,read=0,return_address=0;void *handler=0,*entry;
   if(!rip || rsp<low || rsp+8>high || (rsp&7))break;
   r.stack[r.stack_count++]=rip;
   entry=RtlLookupFunctionEntry(rip,&image,0);
   if(entry)RtlVirtualUnwind(0,image,rip,entry,context,&handler,&frame,0);
   else {
     if(!ReadProcessMemory((void*)-1,(void*)rsp,&return_address,8,&read)||read!=8)break;
     *((U64*)(context+248))=return_address;*((U64*)(context+152))=rsp+8;
   }
   if(*((U64*)(context+152))<=rsp)break;
 }
 SetFilePointerEx(output,0,0,0);
 WriteFile(output,&r,sizeof(r),&written,0);
 FlushFileBuffers(output);
 ReleaseSRWLockExclusive(&busy);
 return 0;
}
`,{output,busy,window_start:start,window_count:count,combat_phase:phase,
 TryAcquireSRWLockExclusive:symbol('TryAcquireSRWLockExclusive'),ReleaseSRWLockExclusive:symbol('ReleaseSRWLockExclusive'),GetTickCount64:symbol('GetTickCount64'),
 GetCurrentThreadId:symbol('GetCurrentThreadId'),RtlLookupFunctionEntry:Module.getExportByName('ntdll.dll','RtlLookupFunctionEntry'),
 RtlVirtualUnwind:Module.getExportByName('ntdll.dll','RtlVirtualUnwind'),GetCurrentThreadStackLimits:symbol('GetCurrentThreadStackLimits'),ReadProcessMemory:symbol('ReadProcessMemory'),
 SetFilePointerEx:symbol('SetFilePointerEx'),WriteFile:symbol('WriteFile'),FlushFileBuffers:symbol('FlushFileBuffers')});
 stage='register';
 const add=new NativeFunction(symbol('AddVectoredExceptionHandler'),'pointer',['uint','pointer']);
 remove=new NativeFunction(symbol('RemoveVectoredExceptionHandler'),'uint',['pointer']);
 handler=add(1,capture.observe);
 if(handler.isNull())throw Error('Cannot register native diagnostic observer');
 handlerRemoval='registered';
 // Reference-client combat phase labels have no verified773919 targets.
 // Keep OS exception capture only; do not hook unported game addresses.
 // This exported closure keeps code and memory alive for the handler's lifetime.
 stage='ready';
 send({event:'native_exception_observer_ready',read_only:true,record_size:448,
  modules:Process.enumerateModules().map(m=>({name:m.name,base:m.base.toString(),size:m.size}))});
 }catch(error){
  stop();
  // Missing passive diagnostics must not prevent the required bridges loading.
  try{send({event:'native_exception_observer_unavailable',phase:stage,
   reason:'native_diagnostic_observation_unavailable',error:String(error),cleanup:status()});}catch(_){}
 }
})();
