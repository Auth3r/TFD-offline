"""Returning players' cumulative playtime milestones in the local game service."""
from dataclasses import dataclass, field
from functools import lru_cache
from time import monotonic_ns

from protocol import TICKS_PER_DAY
from quest_catalog import initial_quest
from runtime_content import by_id, rows
from session_state import read, write

FEATURE = 'dormant-playtime'
# Nexon's Trade Protection Mode guide specifies 60 days since the last game login.
ABSENCE = 60 * TICKS_PER_DAY
MINUTE = TICKS_PER_DAY // 1440


@lru_cache(maxsize=1)
def milestones():
    rule, = rows('M1DormantMiscData', False)
    quests = by_id('M1QuestData')
    targets = {}
    for ref in rule['QuestDataList']:
        tid = ref['TemplateId']
        quest = quests[tid]
        condition, = quest['CompleteConditions']
        if (not ref['lookup_verified'] or ref['RowName'] != quest['RowName'] or quest['Type'] != 21
                or condition['Type'] != 130 or condition['Params'] != ['All'] or condition['Count'] <= 0
                or tid in targets):
            raise ValueError('Invalid dormant playtime milestone')
        targets[tid] = condition['Count']
    return targets


def enroll(db, uid, now):
    from inventory_transactions import InventoryTransaction
    state = read(db, uid, FEATURE, 0, None)
    if state and len(state['paid']) < len(milestones()):
        return  # An unfinished cycle continues over later absences.
    tx = InventoryTransaction(db, uid)
    value = tx.read('quest_info')
    group = next((g for g in value['QuestGroups'] if g['QuestType'] == 21), None)
    if group is None:
        group = dict(QuestType=21, QuestInfos=[])
        value['QuestGroups'].append(group)
    targets = milestones()
    group['QuestInfos'] = [q for q in group['QuestInfos'] if q['QuestId'] not in targets]
    group['QuestInfos'].extend(initial_quest(tid)[1] for tid in targets)
    value['TracingQuestInfos'] = [r for r in value['TracingQuestInfos'] if r['QuestTId'] not in targets]
    tx.flush(notify=False)
    write(db, uid, FEATURE, 0, dict(since=now, intervals=[], full=False, paid=[]))


@dataclass(frozen=True)
class PlaySession:
    uid: int
    cycle: int
    start: int
    clock: int = field(default_factory=lambda: monotonic_ns())

    def sample(self):
        return self.cycle, self.start, self.start + max(0, monotonic_ns() - self.clock) // 100


def begin_session(db, uid, now):
    state = read(db, uid, FEATURE, 0, None)
    if state and len(state['paid']) < len(milestones()):
        return PlaySession(uid, state['since'], max(state['since'], now))


def elapsed(db, uid, samples):
    state = read(db, uid, FEATURE, 0, None)
    if state is None:
        return None, 0
    limit = max(milestones().values())
    if state['full']:
        return state, limit
    # A reconnect or a second connection can report part of the same interval.
    # Count the union so replays and overlaps contribute only new playing time.
    ranges = list(state['intervals'])
    ranges.extend((start, end) for cycle, start, end in samples
                  if cycle == state['since'] and state['since'] <= start < end)
    merged = []
    for start, end in sorted(ranges, key=lambda r: r[0]):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    minutes = sum(end - start for start, end in merged) // MINUTE
    if merged != state['intervals']:
        state['full'] = minutes >= limit
        state['intervals'] = [] if state['full'] else merged
        write(db, uid, FEATURE, 0, state)
    return state, min(limit, minutes)


def refresh(store, uid, samples, ids):
    targets = milestones()
    requests = [dict(questTid=tid, paramIndex=0, incCount=1) for tid in ids if tid in targets]
    return store.advance_quests(uid, requests, play_samples=samples)
