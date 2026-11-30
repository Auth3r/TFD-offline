"""Single quest RPC fields, verified against the original native sender/dispatch."""
from progression_schemas import QUEST_PROGRESS_RESULT
QUEST_SINGLE_REQUEST=[('AccountUid','i64'),('QuestTid','raw32')]
QUEST_SINGLE_RESULT=[('Notification','bool')]
QUEST_SINGLE_PROGRESS_REQUEST=QUEST_SINGLE_REQUEST+[
    ('ParamIndex','i32'),('IncCount','i32'),('QuestType','u8'),('ForceComplete','bool')]
QUEST_ACTIONS={11001:(QUEST_SINGLE_REQUEST,QUEST_SINGLE_RESULT),
               11003:(QUEST_SINGLE_PROGRESS_REQUEST,QUEST_PROGRESS_RESULT),
               11006:(QUEST_SINGLE_REQUEST,QUEST_SINGLE_RESULT),
               11007:(QUEST_SINGLE_REQUEST+[('RewardId','i32')],QUEST_SINGLE_RESULT)}
