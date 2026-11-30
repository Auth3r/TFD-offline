"""Validated catalog from this client's native quest table; no guessed IDs."""
from functools import lru_cache
import json
from pathlib import Path
from build_info import CATALOG_SHA256 as CLIENT_SHA256
from gameplay_catalog import GUIDE_QUEST_TYPE
from progression_schemas import QUEST_TYPES


@lru_cache(maxsize=1)
def catalog():
    from gameplay_catalog import quests
    rows=[dict(q,CompleteConditionCount=len(q['CompleteConditions'])) for q in quests().values()]
    result={}
    for row in rows:
        tid,kind,count=row['TemplateId'],row['QuestType'],row['CompleteConditionCount']
        if (type(tid) is not int or not 0<tid<2147483648 or tid in result
            or kind not in QUEST_TYPES or type(count) is not int or not 0<=count<=512
            or row['lookup_verified'] is not True):
            raise ValueError('Invalid native quest catalog row')
        result[tid]=(kind,count)
    if len(result)!=len(rows):raise ValueError('Incomplete native quest catalog')
    return result


def saved_quest_rows(progress, *, quest_type=None):
    for group in progress['QuestGroups']:
        if quest_type is None or group['QuestType'] == quest_type:
            yield from group['QuestInfos']


def completed_quest_ids(quest_rows, *, require_play=False):
    for quest in quest_rows:
        if quest['CompleteState'] == 2 and (not require_play or quest['PlayCount'] > 0):
            yield quest['QuestId']


def completed_quest(tx, tid, *, snapshot=None):
    progress = tx.read('quest_info') if snapshot is None else snapshot
    return tid in completed_quest_ids(saved_quest_rows(progress))


def quest_info_by_id(progress):
    """Index the saved rows by ID, keeping edits attached to the original snapshot."""
    return {quest['QuestId']: quest for quest in saved_quest_rows(progress)}


def initial_quest(tid):
    """Count/Complete match 1440ac570; zero play count is a local initial rule.

    Starting a quest does not imply completing it or granting its rewards.
    """
    kind,count=catalog()[tid]
    return kind,{'QuestId':tid,'QuestParams':[{'Count':0,'Complete':False} for _ in range(count)],
                 'CompleteState':0,'Restartable':False,'PlayCount':0}


@lru_cache(maxsize=1)
def conditions():
    from gameplay_catalog import quests
    rows=[]
    for q in quests().values():
        row=dict(q)
        row.update(ForceConditionType=q['ForceCompleteCondition']['Type'],
            ForceConditionCount=q['ForceCompleteCondition']['Count'],
            HasCompletionRewards=bool(q['RewardCurrencies'] or q['RewardItems'] or q['RewardAdvanced'] or q['OutgoingMailId'] or
                any(int(q[k]) for k in ('RewardCharacterExp','RewardMasteryExp','RewardSeasonExp','RewardEigenfactorExp'))))
        row['CompleteConditions']=[dict(c,SubConditionCount=len(c['SubConditions'])) for c in q['CompleteConditions']]
        rows.append(row)
    result={}
    for row in rows:
        tid=row['TemplateId'];items=row['CompleteConditions']
        if (tid in result or tid not in catalog() or not row['lookup_verified']
            or catalog()[tid]!=(row['QuestType'],len(items)) or type(row['HasCompletionRewards']) is not bool
            or any(type(x['Count']) is not int or not 0<x['Count']<2147483648 for x in items)):
            raise ValueError('Invalid native condition catalog')
        result[tid]=row
    if result.keys()!=catalog().keys():raise ValueError('Incomplete condition catalog')
    return result

@lru_cache(maxsize=1)
def retired_main_successors():
    from collections import defaultdict
    from gameplay_catalog import quest_names, quests, retired_quest
    main = {tid: q for tid, q in quests().items() if q['QuestType'] == 0}
    removed = {tid for tid, q in main.items() if retired_quest(q)}
    names = quest_names()
    parent = {}
    active_children = defaultdict(list)
    for tid, quest in main.items():
        conditions = quest['StartConditions']
        if len(conditions) != 1 or conditions[0]['Type'] != 1:
            continue
        params = conditions[0]['Params']
        if len(params) == 2 and params[0] == 'Id':
            parent[tid] = names[params[1]]
            if tid not in removed:
                active_children[parent[tid]].append(tid)
    result = {}
    for tid in removed:
        previous = tid
        seen = set()
        while previous in removed and previous not in seen:
            seen.add(previous)
            previous = parent.get(previous)
        targets = active_children[previous]
        if previous not in main or previous in removed or len(targets) != 1:
            raise ValueError(f'Cannot resolve retired main quest {tid}')
        result[tid] = targets[0]
    return result


def replace_retired_main_stages(progress):
    group = next((g for g in progress['QuestGroups'] if g['QuestType'] == 0), None)
    if group is None:
        return False
    successors = retired_main_successors()
    saved = {row['QuestId']: row for row in group['QuestInfos']}
    moved = {tid: successors[tid] for tid, row in saved.items() if tid in successors and row['CompleteState'] == 0}
    if not moved:
        return False
    group['QuestInfos'] = [row for row in group['QuestInfos'] if row['QuestId'] not in moved]
    for tid in dict.fromkeys(moved.values()):
        if tid not in saved:
            _, saved[tid] = initial_quest(tid)
            group['QuestInfos'].append(saved[tid])
    tracking = {r['QuestTId']: r for r in progress['TracingQuestInfos']}
    for source, target in moved.items():
        old = tracking.pop(source, None)
        if old and saved[target]['CompleteState'] == 0:
            current = tracking.setdefault(target, dict(QuestTId=target, QuestType=0, TracingInfo=0))
            current['TracingInfo'] |= old['TracingInfo']
    progress['TracingQuestInfos'] = list(tracking.values())
    return True


def retire_guide_quests(db, uid, progress, definitions):
    """Settle acquired Guide Quests retired in the November 17 update before login."""
    from experience_rewards import settle
    from session_state import read, write

    changed = False
    for quest in saved_quest_rows(progress, quest_type=GUIDE_QUEST_TYPE):
        tid = quest['QuestId']
        template = definitions.get(tid)
        if not template or template['QuestType'] != GUIDE_QUEST_TYPE or quest['CompleteState'] not in (0, 1):
            continue
        # A partial quest-state restore can rewind progress without rewinding inventory.
        paid_count = read(db, uid, 'retired-guide-reward', tid, None)
        if paid_count is None:
            settle(db, uid, tid, quest_snapshot=progress)
            # SuccessBeforeReward has already counted this completion.
            paid_count = max(1, quest['PlayCount'] + int(quest['CompleteState'] == 0))
            write(db, uid, 'retired-guide-reward', tid, paid_count)
        quest.update(CompleteState=2, Restartable=False, PlayCount=max(quest['PlayCount'], paid_count),
                     QuestParams=[dict(Count=c['Count'], Complete=True) for c in template['CompleteConditions']])
        changed = True

    tracked = progress['TracingQuestInfos']
    kept = [r for r in tracked if definitions.get(r['QuestTId'], {}).get('QuestType') != GUIDE_QUEST_TYPE]
    if len(kept) != len(tracked):
        progress['TracingQuestInfos'] = kept
        changed = True
    return changed


# November 10 -> 17 M1QuestData diff: these single-objective battlefield rows
# kept the same mission group and reduced Count. Thresholds come from the live table.
REDUCED_BATTLEFIELDS = frozenset((
    630100016, 630100038, 630100042, 630100044, 630100051, 630100054,
    630100077, 630100079, 630100081, 630100086, 630100088, 630100108,
    630100121, 630100192, 630100227,
))


def pending_battlefield_updates(progress):
    from gameplay_catalog import quests
    requests = []
    for row in saved_quest_rows(progress, quest_type=0):
        tid = row['QuestId']
        if tid not in REDUCED_BATTLEFIELDS or row['CompleteState'] != 0:
            continue
        params = row['QuestParams']
        if len(params) != 1 or params[0]['Complete'] or not params[0]['Count']:
            continue
        conditions = quests()[tid]['CompleteConditions']
        if len(conditions) == 1 and conditions[0]['Type'] == 2 and params[0]['Count'] >= conditions[0]['Count']:
            requests.append(dict(questTid=tid, paramIndex=0, incCount=0))
    return requests


def repair_stored_layouts(db):
    """Reconcile changed objectives, narrative mail and retired quests in the caller's transaction."""
    from gameplay_catalog import quests
    from inventory_transactions import InventoryTransaction
    from mailbox_actions import deliver_quest_mail, narrative_template
    from storage import selected_player
    pending = {}
    definitions = quests()
    tid=639900022
    if catalog().get(tid)!=(7,2):raise ValueError('Unexpected updated guide schema')
    for row in db.execute("SELECT account_uid,value_json,revision FROM account_collections WHERE collection_key='quest_info'").fetchall():
        value=json.loads(row['value_json']);changed=False
        delivery = None
        for group in value['QuestGroups']:
            for q in group['QuestInfos']:
                if group['QuestType'] == 12 and q['CompleteState'] == 2:
                    definition = definitions.get(q['QuestId'])
                    if definition and definition['OutgoingMailId']:
                        template = narrative_template(definition)
                        if template is not None:
                            if delivery is None:
                                delivery = InventoryTransaction(db, row['account_uid'])
                            deliver_quest_mail(delivery, definition, template)
                if q['QuestId']==tid and q['CompleteState']==0 and len(q['QuestParams'])==1:
                    q['QuestParams'].append({'Count':0,'Complete':False});changed=True
        if delivery is not None:
            delivery.flush(notify=False)
        guides_changed = retire_guide_quests(db, row['account_uid'], value, definitions)
        main_changed = replace_retired_main_stages(value)
        if changed or guides_changed or main_changed:
            db.execute("UPDATE account_collections SET value_json=?,revision=revision+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=? AND collection_key='quest_info'",
                       (json.dumps(value,ensure_ascii=False,separators=(',',':')),row['account_uid']))
        requests = pending_battlefield_updates(value)
        if requests and selected_player(db, row['account_uid']) is not None:
            pending[row['account_uid']] = requests
    return pending
