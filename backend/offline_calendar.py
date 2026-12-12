"""End menu events and passes without changing the global gameplay clock."""
import json
from protocol import TICKS_PER_DAY, saved_utc_ticks
from functools import lru_cache
from runtime_content import rows,by_id

EVENT_TABLES=('M1EventData','M1EventAttendanceData','M1EventBoostingData','M1EventPromotionData','M1EventDiceData','M1EventResearchScheduleData')
# Valid native DateTime interval, January 1–2, 2020 UTC, entirely in the past.
START='637134336000000000'
END='637135200000000000'


def enabled():
    import local_settings
    return local_settings.PASSES_AND_EVENTS_ENDED


@lru_cache(maxsize=1)
def pass_periods():
    return frozenset(ref['TemplateId'] for row in rows('M1BattlePassData')
        for key in ('PeriodAdminData','AdjustmentTimeData','PrereleaseTimeData')
        if (ref:=row.get(key)))


def period_ended(ref):
    return bool(enabled() and ref and ref['TemplateId'] in pass_periods())


def event_active(row,now):
    if enabled() or not int(row['StartTime']) <= now < int(row['EndTime']):
        return False
    periods = row.get('RepeatPeriodList', [])
    if not periods:
        return True
    day, clock = divmod(now, TICKS_PER_DAY)
    # Native DateTime starts on a Monday. DaysOfWeek numbers Sunday as zero.
    weekday = (day + 1) % 7
    return any(p['DaysOfWeek'] == weekday and int(p['RepeatStartTime']) <= clock < int(p['RepeatEndTime'])
               for p in periods)


# The Nov 17 episode extended the previous episode's event schedule. Nexon's
# November new/returning event notice (3582482) gives its pre-launch cutoff.
# The base table has the episode start and generic grace length but no override.
RETURN_CUTOFFS = {639304974000000000: 639303912000000000}


def reset_day(now, hour):
    if not 0 <= hour < 24:
        raise ValueError('Invalid daily reset hour')
    return (now - hour * 3600 * 10_000_000) // TICKS_PER_DAY


def rotation_timing(rule):
    """Return the first UTC reset on the configured start date and the period in ticks."""
    hour = rule['RotationChangeTimeHour']
    days = rule['RotationIntervalDay']
    if not 0 <= hour < 24 or days < 1:
        raise ValueError('Invalid rotation reset hour or interval')
    date = int(rule['RotationStartTime']) // TICKS_PER_DAY * TICKS_PER_DAY
    return date + hour * (TICKS_PER_DAY // 24), days * TICKS_PER_DAY


def day_key(now):
    hour = int(rows('M1EventMiscData', False)[0]['DailyResetTime'])
    return reset_day(now, hour)


def record_game_login(db, uid, created_at, now):
    """Latch event audience for this episode using successful game logins in this save."""
    from session_state import read, write
    from storage import store_collection_json
    rules = rows('M1EventMiscData', False)[0]['ActiveUserInfo']
    episode = int(rules['EpisodeStartDate'])
    history = read(db, uid, 'event-login-history', 0, {})
    last = history.get('LastLogin')
    if last is not None and now <= last:
        return
    absence = rules['ActiveUserPeriodDaysForReturn'] * TICKS_PER_DAY
    if now >= episode and episode > history.get('Episode', 0):
        # A gap after the episode has opened cannot qualify an active player later.
        cutoff = RETURN_CUTOFFS.get(episode, episode - rules['ExtendedPeriodDaysForReturn'] * TICKS_PER_DAY)
        recent_return = cutoff <= history.get('LastReturn', 0) <= episode
        absent_at_open = last is not None and last <= episode - absence
        new_since = episode - rules['ActiveUserPeriodDays'] * TICKS_PER_DAY
        is_new = new_since <= saved_utc_ticks(created_at, default=-1) <= now
        saved = db.execute("SELECT value_json,updated_at FROM account_collections WHERE account_uid=? "
                           "AND collection_key='active_user_type'", (uid,)).fetchone()
        previous = json.loads(saved[0])['ActiveUserType'] if saved else None
        if 'Episode' not in history and previous in (1, 2, 3) and episode <= saved_utc_ticks(saved[1], default=-1) <= now:
            audience = previous  # Preserve explicit current-episode classifications in pre-upgrade saves.
        elif is_new:
            audience = 1
        elif recent_return or absent_at_open:
            audience = 2
        else:
            audience = 3
        if previous != audience:
            store_collection_json(db, uid, 'active_user_type', json.dumps({'ActiveUserType': audience}))
        history['Episode'] = episode
    if last is not None:
        from dormant_quests import ABSENCE, enroll
        if now - last >= ABSENCE:
            enroll(db, uid, now)
    if last is not None and now - last >= absence:
        history['LastReturn'] = now
    history['LastLogin'] = now
    write(db, uid, 'event-login-history', 0, history)


def eligible_events(tx, table, now, *, event_id=None):
    if enabled():
        return
    data = by_id(table)
    candidates = data.values() if event_id is None else (data.get(event_id),)
    user_type = tx.read('active_user_type')['ActiveUserType']
    mastery = None
    for row in candidates:
        if row is None or row['UserType'] not in (4, user_type) or not event_active(row, now):
            continue
        minimum = row.get('MasteryRankMin', 0)
        maximum = row.get('MasteryRankMax', 0)
        if minimum or maximum:
            if mastery is None:
                record = tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?', (tx.uid,)).fetchone()
                if record is None:
                    continue
                mastery = record[0]
            if mastery < minimum or (maximum and mastery > maximum):
                if table != 'M1EventData' or row['Type'] != 0:
                    continue
                from challenge_progress import joined_event
                if not joined_event(tx, row):
                    continue
        yield row


def participable_events(tx, now):
    return {
        'ChallengeEventTids': [{'Id': row['TemplateId']} for row in eligible_events(tx, 'M1EventData', now)
                               if row['Type'] == 0],
        'BoostingEventTids': [{'Id': row['TemplateId']} for row in eligible_events(tx, 'M1EventBoostingData', now)],
    }


def native_policy():
    if not enabled():return {'ended':False,'tables':[]}
    tables=[]
    for name in (*EVENT_TABLES,'M1PeriodAdminData'):
        selected=rows(name)
        if name=='M1PeriodAdminData':selected=[r for r in selected if r['TemplateId'] in pass_periods()]
        tables.append(dict(name=name,start_offset=16 if name=='M1PeriodAdminData' else 40,
            end_offset=24 if name=='M1PeriodAdminData' else 48,
            rows=[dict(tid=r['TemplateId'],start=r['StartTime'],end=r['EndTime'],
                repeats=len(r.get('RepeatPeriodList',[]))) for r in selected]))
    return dict(ended=True,start=START,end=END,tables=tables)
