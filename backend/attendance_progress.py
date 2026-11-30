"""Daily attendance credit, persisted once per account/event and reset day."""
from offline_calendar import day_key, eligible_events
from protocol import TICKS_PER_DAY
from session_state import read,write

def attendance_state(infos, tid):
    state = next((row for row in infos if row['EventId'] == tid), None)
    if state is None:
        state = dict(EventId=tid, Count=0, RewardedIndex=-1)
        infos.append(state)
    return state


def _record_day(tx, tid, day):
    marker = read(tx.db, tx.uid, 'attendance-day', tid, None)
    if marker is not None and day <= marker['Day']:
        return False
    write(tx.db, tx.uid, 'attendance-day', tid, dict(Day=day))
    return True


def credit_event(tx, infos, event, day):
    maximum = max((row['Days'] for row in event['AttendanceInfo']), default=0)
    if not 0 < maximum <= 32767:
        return None
    tid = event['TemplateId']
    state = attendance_state(infos, tid)
    if _record_day(tx, tid, day) and state['Count'] < maximum:
        state['Count'] += 1
    return state


def credit(tx, now, event_id=None):
    infos = tx.read('attendance_counts')['Infos']
    day = day_key(now)
    for event in eligible_events(tx, 'M1EventAttendanceData', now, event_id=event_id):
        credit_event(tx, infos, event, day)
    return infos


def mark_purchase_day(tx, tid, now):
    # A purchase before the first count request already covers today's reward.
    _record_day(tx, tid, day_key(now))


def initialize(store,uid):
    from inventory_transactions import InventoryTransaction
    from network_expansion import ticks
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
        credit(tx,ticks());tx.flush()


def client_counts(value):
    """Translate legacy SQL last-claimed indices to native next-reward indices.

    Current client 0x14408a320 indexes AttendanceInfo[RewardedIndex]; -1 is
    invalid and zero still denotes the first unclaimed reward. Keep SQL's
    established inclusive convention so existing accounts need no migration.
    """
    return {**value,'Infos':[{**row,'RewardedIndex':row['RewardedIndex']+1}
                            for row in value['Infos']]}
