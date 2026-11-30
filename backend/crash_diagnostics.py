"""Bounded gameplay context and Windows fault metadata; no raw save upload."""
import json, os, subprocess, struct
from datetime import datetime, timezone


def native_crash_record(path,modules):
    """Decode the fixed native record; resolve only module names and offsets."""
    if not path.is_file() or path.stat().st_size!=448:return None
    values=struct.unpack('<IIIIQQQQ17QII32Q',path.read_bytes())
    magic,version,code,thread,address,memory,operation,tick=values[:8]
    if magic!=0x54464439 or version not in (1,2) or values[25]>32:return None
    mapped=[]
    for module in modules[:1024]:
        try:
            base=int(module['base'],16);size=int(module['size'])
            if base>0 and 0<size<1<<32:mapped.append((base,base+size,str(module['name'])[:128]))
        except (KeyError,TypeError,ValueError):continue
    def where(value):
        for low,high,name in mapped:
            if low<=value<high:return f'{name}+0x{value-low:x}'
        return f'unmapped@0x{value:x}'
    regs=('rax','rcx','rdx','rbx','rsp','rbp','rsi','rdi','r8','r9','r10','r11','r12','r13','r14','r15','rip')
    frames=[address,*values[27:27+values[25]]]
    return dict(event='native_exception',first_chance=True,exception_code=f'0x{code:08x}',
        exception_type={0xc0000005:'access-violation',0xc000001d:'illegal-instruction',0xc00000fd:'stack-overflow',0xc0000094:'arithmetic'}.get(code,'native'),
        last_phase={1:'Auth_OnGiveDamageTo:entered',2:'Auth_OnGiveDamageTo:returned',3:'OnAppliedDamageToMonster:entered',4:'OnAppliedDamageToMonster:returned',
                    10:'replay_list:entered',
                    11:'replay_list:returned',
                    12:'replay_selected:entered',
                    13:'replay_selected:returned',
                    14:'replay_sequence:entered',
                    15:'replay_sequence:returned',
                    16:'replay_queue:entered',
                    17:'replay_queue:returned',
                    18:'replay_asset:entered',
                    19:'replay_asset:returned',
                    20:'trigger_cinematic:entered',
                    21:'trigger_cinematic:returned'}.get(values[26],'not_recorded'),
        address=where(address),thread_id=thread,operation={0:'read',1:'write',8:'execute'}.get(operation,str(operation)),
        memory_address=f'0x{memory:x}',registers=' '.join(f'{name}=0x{v:x}' for name,v in zip(regs,values[8:25])),
        stack='\n'.join(where(v) for v in dict.fromkeys(frames) if v),stack_source='native_exception_context_unwind')


def character_context(store,account_uid):
    with store.connection() as db:
        from storage import selected_player
        from support_items import selected_loadouts
        row = selected_player(db, account_uid)
        if row is None:return {}
        def collection(key):
            record=db.execute('SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key=?',(account_uid,key)).fetchone()
            return json.loads(record[0]) if record else {}
        inventory=collection('support_inventory');loadouts=collection('rune_loadouts')
        selected = selected_loadouts(inventory).get((5, row['uid']), 0)
        owner=next((v for v in loadouts.get('Values',[]) if v['OwnerTid']==dict(Type=5,TemplateId=row['template_id'])),{})
        slot=next((v for v in owner.get('LoadoutSlots',[]) if v['LoadoutSlotIndex']==selected),{})
        modules={v['Uid']:g['Tid'] for g in inventory.get('Runes',[]) for v in g['Items']}
        equipped=[modules[r['RuneUid']] for r in slot.get('RuneEquips',[]) if r['RuneUid'] in modules]
        gear=collection('equipment_inventory');items={v['Uid']:v['Tid'] for v in gear.get('Equipments',[])}
        weapons=[items[w['EquipmentUid']] for w in gear.get('WearingList',[]) if w['SocketIndex'] in (0,1,2) and w['EquipmentUid'] in items]
        return dict(weapon_tids=','.join(map(str,weapons[:3])),character_tid=row['template_id'],level=row['level'],loadout_index=selected,
                    rune_tids=','.join(map(str,equipped[:32])),trigger_slot_open=bool(owner.get('bOpenTriggerSlot')))


def windows_crash_event(pid,started):
    """Query only this process's Application Error record after an abnormal exit."""
    if os.name!='nt':return None
    script=r'''
$ErrorActionPreference='Stop'
$since=[DateTimeOffset]::Parse($env:TFD_DIAG_SINCE).LocalDateTime
$target=[long]$env:TFD_DIAG_PID
$rows=Get-WinEvent -FilterHashtable @{LogName='Application';ProviderName='Application Error';Id=1000;StartTime=$since} -MaxEvents 20 -ErrorAction Stop
foreach($entry in $rows) {
  [xml]$xml=$entry.ToXml(); $fields=@{}
  foreach($data in $xml.Event.EventData.Data) {$fields[[string]$data.Name]=[string]$data.'#text'}
  $raw=$fields.ProcessId
  if(-not $raw) {continue}
  $found=if($raw.StartsWith('0x')) {[Convert]::ToInt64($raw.Substring(2),16)} else {[long]$raw}
  if($found -ne $target -or $fields.AppName -ne 'M1-Win64-Shipping.exe') {continue}
  @{event='windows_crash_event';module=$fields.ModuleName;module_version=$fields.ModuleVersion;process_version=$fields.AppVersion;exception_code=$fields.ExceptionCode;offset=$fields.FaultingOffset} | ConvertTo-Json -Compress
  break
}
'''
    env=os.environ.copy();env['TFD_DIAG_PID']=str(int(pid))
    env['TFD_DIAG_SINCE']=datetime.fromtimestamp(started,timezone.utc).isoformat()
    try:
        result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,env=env,timeout=8)
        if result.returncode==0 and result.stdout.strip():return json.loads(result.stdout.decode('utf-8-sig'))
    except (OSError,ValueError,subprocess.TimeoutExpired):pass
    return None
