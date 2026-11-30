"""Recovered mission/quest wire layouts and explicitly local SQL grouping.

The client asks for quest categories; QuestGroups is our storage metadata and
is never sent on the wire. See evidence/progression-enums.json for enum values.
"""
import copy
from wire_schemas import defaults

MISSION = [('MissionId','raw32'),('Complete','bool'),('CompleteCnt','i32')]
MISSIONS = [('LastPlayMissionId','i64'),('MissionInfos',('array',MISSION))]
QUEST_PARAM = [('Count','i32'),('Complete','bool')]
QUEST = [('QuestId','raw32'),('QuestParams',('array',QUEST_PARAM)),
         ('CompleteState','i32'),('Restartable','bool'),('PlayCount','i32')]
TRACED_QUEST = [('QuestTId','raw32'),('QuestType','u8'),('TracingInfo','i32')]
REWARD = [('ItemTid',[('Type','u8'),('TemplateId','i32')]),('Count','i32'),('Level','i32')]
CHALLENGE_DAILY = [('PlayTime','u8'),('QuestId','raw32'),('BattlePassExp','i32'),('Reward',('array',REWARD))]
CHALLENGE = [('DailyChallengeId','raw32'),('WeeklyChallengeId','raw32'),
             ('ReshuffleCount','u8'),('ChallengeDatas',('array',CHALLENGE_DAILY))]
# This build contains 6,042 quests. Type=100 requests combine every category;
# keep a bounded response without truncating the captured catalog at 4,096.
MAX_QUESTS = 8192
QUESTS = [('TracingQuestInfos',('array',TRACED_QUEST)),('QuestInfos',('array',QUEST,MAX_QUESTS)),
          ('ChallengeInfo',CHALLENGE),('DediJoinTime','ticks')]
QUEST_GROUP = [('QuestType','u8'),('QuestInfos',('array',QUEST))]
QUEST_STORE = [('QuestGroups',('array',QUEST_GROUP)),('TracingQuestInfos',('array',TRACED_QUEST)),
               ('ChallengeInfo',CHALLENGE),('DediJoinTime','ticks')]
ROTATION = [('RotationScheduleTid','i32'),('rotationType','u8'),
            ('QuestIds',('array',[('Id','raw32')])),('StartTime','ticks'),('EndTime','ticks')]
ROTATIONS = [('Infos',('array',ROTATION))]
TYPE_LIST = [('Types',('array',[('Type','u8')]))]
QUEST_REQUEST = [('AccountUid','i64'),('GetTypes',TYPE_LIST)]
ROTATION_REQUEST = [('AccountUid','i64'),('QuestTypes',TYPE_LIST)]
QUEST_IDS = [('Ids',('array',[('Id','raw32')]))]
QUEST_START_REQUEST = [('AccountUid','i64'),('QuestTids',QUEST_IDS)]
QUEST_START_RESULT = [('StartRequestQuestIds',('array',[('Id','raw32')]))]
QUEST_INCREMENT = [('questTid','raw32'),('paramIndex','i32'),('incCount','i32')]
QUEST_INCREMENT_LIST = [('requests',('array',QUEST_INCREMENT))]
QUEST_PROGRESS_REQUEST = [('AccountUid','i64'),('RequestList',QUEST_INCREMENT_LIST)]
QUEST_PROGRESS_RESULT = [('reason','i32'),('Param',QUEST_PARAM),('CompleteAll','bool')]
QUEST_PROGRESS_RESULTS = [('responses',('array',QUEST_PROGRESS_RESULT))]
QUEST_TRACKER_REQUEST = [('AccountUid','i64'),('QuestTid','raw32'),('TrackingType','u8')]
PROGRESSION_REQUESTS = {1004: QUEST_REQUEST, 1010: ROTATION_REQUEST}
PROGRESSION_COLLECTIONS = {801:('mission_info',MISSIONS), 1004:('quest_info',QUESTS),
                          1010:('rotation_quest_schedules',ROTATIONS)}
QUEST_TYPES = frozenset(range(20)) | {21,22}
CONTENTS_TYPES = frozenset((0,1,2))


def requested_types(procedure, request):
    field = 'GetTypes' if procedure == 1004 else 'QuestTypes'
    types = {row['Type'] for row in request[field]['Types']}
    allowed = QUEST_TYPES | {100} if procedure == 1004 else CONTENTS_TYPES
    if not types <= allowed:
        raise ValueError('Unknown quest/content type')
    return QUEST_TYPES if procedure == 1004 and 100 in types else types


def project_response(procedure, value, request, *, active_event_quests=None):
    if procedure not in PROGRESSION_REQUESTS:
        return value
    types = requested_types(procedure, request)
    if procedure == 1010:
        return {'Infos': [copy.deepcopy(row) for row in value['Infos'] if row['rotationType'] in types]}
    result = defaults(QUESTS)
    result['QuestInfos'] = [copy.deepcopy(row) for group in value['QuestGroups']
                           if group['QuestType'] in types for row in group['QuestInfos']
                           if group['QuestType'] != 2 or active_event_quests is None or row['QuestId'] in active_event_quests]
    result['TracingQuestInfos'] = [copy.deepcopy(row) for row in value['TracingQuestInfos'] if row['QuestType'] in types
                                   and (row['QuestType'] != 2 or active_event_quests is None or row['QuestTId'] in active_event_quests)]
    # Shared challenge metadata and join time accompany the quest response.
    # Exact server-side challenge rotation/scheduling rules are not recovered.
    result['ChallengeInfo'] = copy.deepcopy(value['ChallengeInfo'])
    result['DediJoinTime'] = value['DediJoinTime']
    return result


def validate_progression(key, value):
    def unique(rows, field):
        values = [row[field] for row in rows]
        if len(values) != len(set(values)):
            raise ValueError('Duplicate progression identifier: ' + field)
    def nonnegative(value):
        if value < 0:
            raise ValueError('Progression count/time must be nonnegative')
    if key == 'mission_info':
        unique(value['MissionInfos'],'MissionId')
        nonnegative(value['LastPlayMissionId'])
        for row in value['MissionInfos']: nonnegative(row['CompleteCnt'])
    elif key == 'quest_info':
        groups = value['QuestGroups']
        unique(groups,'QuestType')
        if any(group['QuestType'] not in QUEST_TYPES for group in groups):
            raise ValueError('Unknown stored quest type')
        quests = [row for group in groups for row in group['QuestInfos']]
        if len(quests) > MAX_QUESTS: raise ValueError('Too many quests in combined response')
        unique(quests,'QuestId')
        for row in quests:
            if row['CompleteState'] not in (0,1,2): raise ValueError('Unknown quest completion state')
            nonnegative(row['PlayCount'])
            for param in row['QuestParams']: nonnegative(param['Count'])
        unique(value['TracingQuestInfos'],'QuestTId')
        if any(row['QuestType'] not in QUEST_TYPES for row in value['TracingQuestInfos']):
            raise ValueError('Unknown tracked quest type')
        if any(row['TracingInfo'] not in (1,2,3) for row in value['TracingQuestInfos']):
            raise ValueError('Unknown quest tracking flags')
        nonnegative(value['DediJoinTime'])
    elif key == 'rotation_quest_schedules':
        unique(value['Infos'],'RotationScheduleTid')
        for row in value['Infos']:
            if row['rotationType'] not in CONTENTS_TYPES: raise ValueError('Unknown rotation content type')
            unique(row['QuestIds'],'Id')
            nonnegative(row['StartTime']);nonnegative(row['EndTime'])
            if row['EndTime'] < row['StartTime']: raise ValueError('Rotation ends before start')
