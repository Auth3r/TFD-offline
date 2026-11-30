"""Project recorded instance starts and clears into native account queries."""
from collections import Counter
import json
from runtime_content import by_id
from session_state import ensure


def _has_runs(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_instance_runs'").fetchone() is not None


def last_played_step(db, uid, stages):
    """Read the most recent actual start across the available variants of one difficulty."""
    if not stages or not _has_runs(db):
        return None
    db.execute('''CREATE INDEX IF NOT EXISTS local_runs_by_entry_start
        ON local_instance_runs(account_uid,instance_tid,map_tid,started_at)''')
    values = ','.join('(?,?,?)' for _ in stages)
    parameters = [field for stage in stages for field in stage]
    # Each stage contributes at most its newest run. Same-second starts follow insertion order.
    row = db.execute(f'''WITH stages(tid, map_tid, step) AS (VALUES {values})
        SELECT stages.step FROM stages JOIN local_instance_runs AS run ON run.rowid = (
            SELECT rowid FROM local_instance_runs
            WHERE account_uid=? AND instance_tid=stages.tid AND map_tid=stages.map_tid
            ORDER BY started_at DESC, rowid DESC LIMIT 1)
        ORDER BY run.started_at DESC, run.rowid DESC LIMIT 1''', (*parameters, uid)).fetchone()
    return row[0] if row is not None else None


def recorded_clear_times(db, uid, mission_ids):
    """Return receipt counts and shortest elapsed milliseconds for the selected missions."""
    if not mission_ids:
        return {}
    db.execute('''CREATE INDEX IF NOT EXISTS local_missions_by_template
        ON local_mission_receipts(account_uid,mission_tid)''')
    parameters = ','.join('?' for _ in mission_ids)
    rows = db.execute(f'''WITH attempts AS (
            SELECT mission_tid, json_extract(request_json, '$.clear_time_ms') AS ms
            FROM local_mission_receipts WHERE account_uid=? AND mission_tid IN ({parameters}))
        SELECT mission_tid, COUNT(*), MIN(CASE WHEN typeof(ms)='integer' AND ms>0 THEN ms ELSE 0 END)
        FROM attempts GROUP BY mission_tid''', (uid, *mission_ids))
    return {tid: (count, best) for tid, count, best in rows}


def snapshot(db,uid):
    voids=by_id('M1VoidBattleData');dungeons=by_id('M1InstanceDungeonData')
    counts=Counter()
    if _has_runs(db):
        for row in db.execute('SELECT instance_tid,completion_request,completion_result FROM local_instance_runs WHERE account_uid=? AND completion_result IS NOT NULL',(uid,)):
            tid,request,result=row
            if tid in voids and json.loads(request).get('Success') is True:counts[tid]+=1
            elif tid in dungeons and json.loads(result).get('Reason')==2:counts[tid]+=1
    # Keep older first-clear records when run history was not retained.
    ensure(db)
    for row in db.execute("SELECT item_tid,value_json FROM local_feature_state WHERE account_uid=? AND feature='void_clear'",(uid,)):
        if row[0] in voids and json.loads(row[1]).get('FirstCleared'):counts[row[0]]=max(1,counts[row[0]])
    return dict(VoidBattleClearCounts=[dict(Tid=tid,ClearCount=min(count,2147483647)) for tid,count in sorted(counts.items()) if tid in voids],
        InstanceDungeonClearCounts=[dict(Tid=tid,ClearCount=min(count,2147483647)) for tid,count in sorted(counts.items()) if tid in dungeons])
