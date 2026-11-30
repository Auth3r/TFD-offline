"""Local-account housing visits and period-scoped likes."""
import time
from inventory_transactions import InventoryTransaction,project
from housing_schemas import schema
from interaction_inventory import singleton,Reject
from housing import need

def period():
    rules=singleton('M1AgitMiscData');start=int(rules['LikePeriodStartTime'])//10000000-62135596800
    duration=int(rules['LikePeriodDays'])*86400;now=int(time.time())
    return (now-start)//duration,duration-(now-start)%duration

def ledger(db):
    db.execute('''CREATE TABLE IF NOT EXISTS local_housing_likes (
        sender INTEGER NOT NULL REFERENCES accounts(uid),
        target INTEGER NOT NULL REFERENCES accounts(uid),
        period INTEGER NOT NULL, tid INTEGER NOT NULL CHECK(tid>=0),
        PRIMARY KEY(sender,target,period))''')

def visit(tx,name):
    target=tx.db.execute('SELECT uid FROM accounts WHERE name=?',(name,)).fetchone();need(target is not None,4,'Local account not found')
    other=tx if target[0]==tx.uid else InventoryTransaction(tx.db,target[0]);agit=other.read('agit_inventory')
    if other.uid!=tx.uid:need(agit['PublicSetting']==0,2 if agit['PublicSetting']==2 else 3,'Room is not public')
    custom=other.read('customize_inventory');support=other.read('support_inventory')
    value=dict(ErrorCode=1,Customizes=custom['GainItems'],Collectibles=other.read('material_inventory')['Collectibles'],
        AgitOption=agit['Option'],AgitExpandAgitRooms=agit['ExpandAgitRooms'],AgitBatchItems=agit['BatchItems'],
        AgitBatchPoseMotions=agit['BatchPoseMotions'],AgitGuideVisualInventory=agit['GuideVisualInventory'],Likes=agit['Likes'])
    value.update({k:v for k,v in custom.items() if 'Paints' in k})
    value['Characters']=[]
    for c in tx.db.execute('SELECT uid,template_id FROM characters WHERE account_uid=?',(other.uid,)):
        outfit=next((v for v in custom['CustomizeCharacters'] if v['PlayerTid']==c[1]),{})
        value['Characters'].append(dict(Uid=c[0],Tid=c[1],Customizes=outfit.get('Customizes',[]),Paints=[v for v in custom['CustomizeCharacterPaints'] if v['PlayerTid']==c[1]]))
    for dest,source,key in [('Fellows','FellowInfos','FellowTid'),('Vehicles','Vehicles','VehicleTid')]:
        value[dest]=[dict(Tid=v['Tid'],Customizes=next((r['Customizes'] for r in custom['Customize'+dest] if r[key]==v['Tid']),[])) for v in support[source]]
    ledger(tx.db);old=tx.db.execute('SELECT tid FROM local_housing_likes WHERE sender=? AND target=? AND period=?',(tx.uid,other.uid,period()[0])).fetchone()
    value['LastVisitantLikeTid']=old[0] if old else 0
    return project(schema('M1AgitVisitInventory'),value)

def apply(tx,proc,req):
    if proc==3409:return visit(tx,req['AccountName'])
    if proc==3416:return dict(Success=True,NextResetLikeRemainTimeSec=period()[1])
    if proc==3413:
        target=tx.db.execute('SELECT uid FROM accounts WHERE name=?',(req['TargetName'],)).fetchone()
        need(target and target[0]==req['AccountUid'] and target[0]!=tx.uid,0,'Invalid like recipient')
        need(0<req['Tid']<=2147483647,0,'Invalid like type')
        other=InventoryTransaction(tx.db,target[0]);inv=other.read('agit_inventory');mine=tx.read('agit_inventory')
        need(inv['PublicSetting']==0,0,'Room is not public');ledger(tx.db);cycle,remaining=period()
        old=tx.db.execute('SELECT tid FROM local_housing_likes WHERE sender=? AND target=? AND period=?',(tx.uid,other.uid,cycle)).fetchone()
        if old and old[0]!=req['Tid']:raise Reject(0,'Already liked this room during this period')
        if not old:
            tx.db.execute('INSERT INTO local_housing_likes VALUES(?,?,?,?)',(tx.uid,other.uid,cycle,req['Tid']))
            for entries in (inv['Likes'],mine['SendLikes']):
                entry=next((v for v in entries if v['Tid']==req['Tid']),None)
                if entry is None:entry=dict(Tid=req['Tid'],Count=0);entries.append(entry)
                entry['Count']=min(2147483647,entry['Count']+1)
            other.flush(notify=False)
        mine['NextResetLikeRemainTimeSec']=remaining
        count=next(v['Count'] for v in inv['Likes'] if v['Tid']==req['Tid'])
        return dict(Success=True,LastMyLike=dict(Tid=req['Tid'],Count=count),LastMyLikeTid=req['Tid'],Likes=inv['Likes'])
    raise ValueError('Unregistered housing operation')
