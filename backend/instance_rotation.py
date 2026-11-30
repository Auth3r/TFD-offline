"""Build-bound offline rotations and entrance gates, shared by entry queries."""
from collections import defaultdict
from runtime_content import rows,by_id
from instance_catalog import EntryRejected, entry_quest_state, require_npc_service
from instance_history import last_played_step, recorded_clear_times
from offline_calendar import rotation_timing

def rotation(table,misc,step_key,tid_key,now,*,difficulty=None):
    origin, period = rotation_timing(rows(misc, False)[0])
    cycle = max(0, (now - origin) // period)
    groups=defaultdict(list)
    for r in rows(table):
        if r.get('IsAccessible',True) and (difficulty is None or r.get('Difficulty')==difficulty):
            groups[r[step_key]].append(r)
    result=[]
    for step,group in sorted(groups.items()):
        group.sort(key=lambda r:(r['RotationOrder'],r['TemplateId']))
        chosen=group[cycle%len(group)]
        result.append(dict(Step=step,**{tid_key:dict(Id=chosen['TemplateId'])}))
    return result,max(1,min(period//10_000_000,(origin+(cycle+1)*period-now)//10_000_000))

def service_unlocked(tx,service,value=''):
    state, completed = entry_quest_state(tx)
    try:
        require_npc_service(service, value, state, completed)
    except EntryRejected:
        return False
    return True

def _cleared_erosion_step(tx, accessible, completed):
    targets = [row for row in accessible if row['MissionId']['TemplateId'] in completed]
    times = recorded_clear_times(tx.db, tx.uid, [row['MissionId']['TemplateId'] for row in targets])
    highest = 0
    for row in targets:
        tid = row['MissionId']['TemplateId']
        limit_ms = (row['VoidErosionPlayTime'] - row['RemainingTimeNextStepOpen']) * 1000
        count, best = times.get(tid, (0, 0))
        # Imported clears can predate local receipts. Only disqualify a floor when
        # every saved clear is accounted for and even the fastest exceeded the cutoff.
        if count == completed[tid] and best > limit_ms:
            continue
        highest = max(highest, row['VoidErosionStep'])
    return highest


def _old_normal_step(step):
    # Hotfix 1.2.22 converted the old 30-floor normal progression at 3:1.
    return max(1, min(step, 30) // 3) if step > 0 else 0


EROSION_PROGRESS = 'void-erosion-entrance'


def erosion_progress(tx, difficulty, legacy):
    """Resolve a difficulty's saved and earned frontier for both the menu and matching."""
    from session_state import read
    stored = read(tx.db, tx.uid, EROSION_PROGRESS, difficulty, None)
    previous = stored if stored is not None else legacy if legacy['Difficulty'] == difficulty else {}
    saved = max(0, previous.get('Step', 0))
    last = max(0, previous.get('LastPlayStep', 0))
    defs = [r for r in by_id('M1VoidErosionData').values() if r['Difficulty'] == difficulty]
    accessible = [r for r in defs if r['IsAccessible']]
    maximum = max((r['VoidErosionStep'] for r in accessible), default=0)
    completed = {m['MissionId']: m['CompleteCnt'] for m in tx.read('mission_info')['MissionInfos'] if m['Complete']}
    if difficulty == 1 and maximum == 10:
        if max(saved, last) > maximum:
            saved, last = _old_normal_step(saved), _old_normal_step(last)
        # Retired mission IDs can still appear in an imported 30-floor save.
        old_next = max((r['VoidErosionStep'] + 1 for r in defs if not r['IsAccessible']
                        and maximum < r['VoidErosionStep'] <= 30 and r['MissionId']['TemplateId'] in completed), default=0)
        saved = max(saved, _old_normal_step(old_next))
    done = _cleared_erosion_step(tx, accessible, completed)
    return dict(Step=min(maximum, max(saved, done + 1)), LastPlayStep=min(maximum, last)), stored, accessible


def erosion_rotation(difficulty, now):
    return rotation('M1VoidErosionData', 'M1VoidErosionMiscData', 'VoidErosionStep', 'VoidErosionTid',
                    now, difficulty=difficulty)


def erosion(tx,value,difficulty,now):
    if difficulty not in (1,2):
        value.update(Reason=4,Difficulty=difficulty,Step=0,LastPlayStep=0,RotationSteps=[],RotationRemainTimeSec=0)
        return value
    from session_state import read,write
    previous = value['Difficulty']
    if previous in (1, 2) and previous != difficulty and read(tx.db, tx.uid, EROSION_PROGRESS, previous, None) is None:
        write(tx.db, tx.uid, EROSION_PROGRESS, previous, dict(Step=max(0, value['Step']), LastPlayStep=max(0, value['LastPlayStep'])))
    progress, stored, accessible = erosion_progress(tx, difficulty, value)
    steps, remain = erosion_rotation(difficulty, now)
    stages = [(r['TemplateId'], r['MapId']['TemplateId'], r['VoidErosionStep']) for r in accessible]
    played = last_played_step(tx.db, tx.uid, stages)
    if played is not None:
        progress['LastPlayStep'] = played
    # EM1VoidErosionReason::Success is 2 in the original entrance callback.
    value.update(Reason=2 if steps else 4, Difficulty=difficulty, RotationSteps=steps, RotationRemainTimeSec=remain, **progress)
    if steps and progress != stored:
        write(tx.db, tx.uid, EROSION_PROGRESS, difficulty, progress)
    return value

def erosion_tid(tid,now):
    """Resolve a stale row to this rotation's row at the same difficulty/floor."""
    row=by_id('M1VoidErosionData').get(tid)
    if row is None or row['Difficulty'] not in (1,2):return 0
    steps, _ = erosion_rotation(row['Difficulty'], now)
    return next((step['VoidErosionTid']['Id'] for step in steps if step['Step']==row['VoidErosionStep']),0)

def trial_rotation(now):
    return rotation('M1TrialModeData', 'M1TrialModeMiscData', 'Step', 'TrialModeTid', now)


def trial(tx,value,now):
    steps, remain = trial_rotation(now)
    existing={r['Tid']['Id']:r for r in value['EntranceInfos']};opened=service_unlocked(tx,87)
    value.update(EntranceInfos=[dict(existing.get(t,dict(Tid=dict(Id=t),BestCycleInfos=[])),Entrance=opened) for t in by_id('M1TrialModeData')],RotationSteps=steps,RotationRemainTimeSec=remain)
    return value
