"""Version-bound client configuration recovered with verified native lookups."""
from functools import lru_cache
from collections.abc import Mapping
import json
from pathlib import Path
from build_info import CATALOG_SHA256 as CLIENT_SHA256

@lru_cache(maxsize=4)
def table(filename):
    from runtime_content import asset_bytes
    data=json.loads(asset_bytes('evidence/'+filename))
    if data['source_sha256']!=CLIENT_SHA256 or data['unreadable_rows']!=0:
        raise ValueError('Unsupported gameplay catalog')
    rows=data['rows'];byid={r['TemplateId']:r for r in rows}
    if len(rows)!=len(byid) or len(rows)!=data['row_count'] or not all(r['lookup_verified'] for r in rows):
        raise ValueError('Incomplete gameplay catalog')
    return byid

@lru_cache(maxsize=1)
def quests():
    from runtime_content import by_id,quest_projection
    return {tid:quest_projection(row) for tid,row in by_id('M1QuestData').items()}

@lru_cache(maxsize=1)
def maps():
    from runtime_content import by_id,map_projection
    return {tid:map_projection(row) for tid,row in by_id('M1MapData').items()}

class QuestNameIndex(Mapping):
    """Match FName references without changing stored/display row spelling."""
    def __init__(self, entries):
        self._rows=dict(entries)
        self._ids={name.casefold():tid for name,tid in self._rows.items()}
        if len(self._ids)!=len(self._rows):
            raise ValueError('Ambiguous quest row names')

    def __getitem__(self, name):
        if not isinstance(name,str):raise KeyError(name)
        return self._ids[name.casefold()]

    def __iter__(self):return iter(self._rows)
    def __len__(self):return len(self._rows)

@lru_cache(maxsize=1)
def quest_names():return QuestNameIndex((row['RowName'],tid) for tid,row in quests().items())

GUIDE_QUEST_TYPE = 13


def retired_quest(template):
    if template['QuestType'] == GUIDE_QUEST_TYPE:
        return True
    # Removed pre-season main stages keep their old rows. The current table clears
    # the progress ID and replaces their start points with the inactive sentinel.
    return (template['QuestType'] == 0 and template['ProgressId'] == 0 and
            template['StartPoints'] == [{'Type': 255, 'Params': []}])


def descendant_allowed(template, character_tid):
    required = template.get('RequiredCharacterIds', ())
    return not required or any(row['TemplateId'] == character_tid for row in required)


def named_quest_completed(existing, name, *, minimum_plays=0):
    previous = existing.get(quest_names().get(name))
    return bool(previous and previous['CompleteState'] == 2 and
                (not minimum_plays or previous['PlayCount'] >= minimum_plays))


def recheck_active_prerequisites(template):
    """Revalidate offers whose saved active state alone cannot authorize progress."""
    kind = template['QuestType']
    if kind == 12 and any(c['Type'] == 1 for c in template['StartConditions']):
        return True
    return kind in (14, 17, 18) or bool(template['RequiredCharacterIds'])


def story_start_allowed(template,existing,*,character_level=1,mastery_level=1,mastery_exp=0,character_tid=None):
    """Evaluate the configured prerequisites for story, hidden quests, beginner and HQ orders.

    Non-story categories still use the client's eligibility selection. Owning
    items, timed events and rank-up availability need their separate systems.
    """
    if not descendant_allowed(template, character_tid):return False
    if template['QuestType'] not in (0,3,10,12,14,17,18) and not template.get('RequiredCharacterIds'):return True
    for condition in template['StartConditions']:
        kind,count,params=condition['Type'],condition['Count'],condition['Params']
        if kind==0:continue
        if kind==1 and len(params)==2 and params[0]=='Id':
            # Native factory 1444edcd0 / evaluator 14453aec0 checks the
            # completed-quest bit only; it does not use StartCondition.Count.
            if not named_quest_completed(existing, params[1]):return False
        elif kind == 19 and len(params) == 2 and params[0] == 'Id':
            from runtime_content import by_id, by_name
            group = by_name('M1QuestParamGroupData', False).get(params[1])
            player = by_id('M1PlayerData').get(character_tid)
            if not group or group['QuestParamType'] != 1 or not player or player['RowName'] not in group['Ids']:
                return False
        elif kind==10 and params==['All']:
            if character_level<count:return False
        elif kind==11 and not params:
            if mastery_level<count:return False
        elif kind==15 and len(params)==1 and params[0].isdigit():
            from runtime_content import by_id
            required=int(params[0]);levels=by_id('M1MasteryLevelData')
            if mastery_level<required:return False
            if mastery_level==required and (mastery_level not in levels or mastery_exp<levels[mastery_level]['RequiredExpToNextLv']):return False
        else:return False
    return True

def forced_finish_allowed(template,existing,*,mastery_level=None):
    """Require persisted quest completion or the current mastery threshold."""
    c=template['ForceCompleteCondition'];p=c['Params']
    if c['SubConditions']:return False
    if c['Type']==6 and not p:
        # Current factory case 6 -> 1445d0f10, vtable 14a228c70.
        # Its value getter 1445a5640 reads M1AccountInfo.MasteryRank.Level.
        return type(mastery_level) is int and c['Count']>0 and mastery_level>=c['Count']
    if c['Type']!=1 or len(p)!=2 or p[0]!='Id':return False
    return named_quest_completed(existing, p[1], minimum_plays=c['Count'])
