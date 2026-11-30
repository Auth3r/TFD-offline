"""Headquarters special order assignments for the pinned November content tables."""
from functools import lru_cache

from offline_calendar import rotation_timing
from protocol import utc_ticks
from runtime_content import by_name, by_id, rows
from session_state import read_all, write

PERIOD_FEATURE = 'hq-special-order-period'


@lru_cache(maxsize=1)
def published_windows():
    # Nexon notices 3563834 and 3582497 supply the missing server assignments.
    # The ordered objective/reward groups match 575..707 in windows 87..105.
    # Only this matched span has a published association for this build.
    schedules = by_name('M1RotationQuestScheduleData')
    commands = by_name('M1CommandQuestData')
    rule, = rows('M1RotationQuestScheduleMiscData', False)
    first, interval = rotation_timing(rule)
    windows = []
    for number in range(87, 106):
        schedule = schedules[f'CommandSpecial_{number:03}']
        start = first + (number - 1) * interval
        offset = 575 + (number - 87) * 7
        orders = [commands[f'CommandSpecialQuest_{i}'] for i in range(offset, offset + 7)]
        if schedule['ContentsType'] != 1 or any(order['Type'] != 18 for order in orders):
            raise ValueError('Command rotation template type mismatch')
        windows.append(dict(RotationScheduleTid=schedule['TemplateId'], rotationType=1,
                            QuestIds=[{'Id': order['TemplateId']} for order in orders],
                            StartTime=start, EndTime=start + interval))
    return tuple(windows)


def command_windows(saved):
    # An imported assignment replaces a published window with the same ID or an overlapping interval.
    explicit = [row for row in saved['Infos'] if row['rotationType'] == 1]
    if not explicit:
        return published_windows()
    known = [row for row in published_windows() if not any(
        other['RotationScheduleTid'] == row['RotationScheduleTid'] or
        (other['StartTime'] < row['EndTime'] and row['StartTime'] < other['EndTime']) for other in explicit)]
    return sorted(known + explicit, key=lambda row: row['StartTime'])


def current_window(windows, now):
    return next((row for row in reversed(windows) if row['StartTime'] <= now < row['EndTime']), None)


def preview(saved):
    now = utc_ticks()
    windows = command_windows(saved)
    current = current_window(windows, now)
    interval = published_windows()[0]['EndTime'] - published_windows()[0]['StartTime']
    upcoming = [row for row in windows if now < row['StartTime'] <= now + 2 * interval][:2]
    return {'Infos': [row for row in saved['Infos'] if row['rotationType'] != 1]
                     + ([current] if current else []) + upcoming}


def cancel_active(value, quest, definition):
    tid = quest['QuestId']
    if definition and quest['PlayCount'] > 0:
        quest.update(CompleteState=2, Restartable=quest['PlayCount'] < definition['PlayableMaxCount'],
                     QuestParams=[dict(Count=c['Count'], Complete=True) for c in definition['CompleteConditions']])
    else:
        for group in value['QuestGroups']:
            group['QuestInfos'] = [q for q in group['QuestInfos'] if q['QuestId'] != tid]
        value['QuestGroups'] = [g for g in value['QuestGroups'] if g['QuestInfos']]
    value['TracingQuestInfos'] = [t for t in value['TracingQuestInfos'] if t['QuestTId'] != tid]


def sync(db, uid, value):
    from inventory_transactions import InventoryTransaction
    now = utc_ticks()
    saved = InventoryTransaction(db, uid).read('rotation_quest_schedules')
    windows = command_windows(saved)
    current = current_window(windows, now)
    active = {q['Id'] for q in current['QuestIds']} if current else set()
    period = [current['RotationScheduleTid'], current['StartTime'], current['EndTime']] if current else None
    previous = read_all(db, uid, PERIOD_FEATURE)
    group = next((g for g in value['QuestGroups'] if g['QuestType'] == 18), None)
    active.difference_update(tid for tid, saved_period in previous.items() if saved_period[1] > now)
    for quest in list(group['QuestInfos']) if group else ():
        tid = quest['QuestId']
        if quest['CompleteState'] == 1:
            continue  # Completion already earned the right to select a reward.
        old = previous.get(tid)
        if old is not None and old[1] > now:
            continue
        if tid in active and (old is None or old[:2] == period[:2]):
            if old != period:
                write(db, uid, PERIOD_FEATURE, tid, period)
                previous[tid] = period
            continue
        # Without an assignment, keep undated legacy state until there is evidence of expiry.
        expired = current is not None or (old is not None and old[2] <= now) or any(
            row['EndTime'] <= now and any(q['Id'] == tid for q in row['QuestIds']) for row in windows)
        if expired:
            if quest['CompleteState'] == 0:
                definition = by_id('M1CommandQuestData').get(tid)
                if not definition:
                    continue
                cancel_active(value, quest, definition)
            repeat = bool(quest['CompleteState'] == 2 and tid in active and old and old[2] <= now)
            quest['Restartable'] = repeat
    return active, period, previous
