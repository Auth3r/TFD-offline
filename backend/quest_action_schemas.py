"""Single quest RPC fields, verified against the original native sender/dispatch."""
from progression_schemas import QUEST_PROGRESS_RESULT, QUEST
QUEST_SINGLE_REQUEST=[('AccountUid','i64'),('QuestTid','raw32')]
QUEST_SINGLE_RESULT=[('Notification','bool')]
QUEST_SINGLE_PROGRESS_REQUEST=QUEST_SINGLE_REQUEST+[
    ('ParamIndex','i32'),('IncCount','i32'),('QuestType','u8'),('ForceComplete','bool')]
# 773919 sender 4f2d840 -> 4eec020 -> 4f03920 writes procedure 1009.
# Dispatcher 4edc31c -> 4ee2ae0 reads only beforeTid, then the full quest.
QUEST_RESHUFFLE_REQUEST=[('AccountUid','i64'),('TargetTid','raw32')]
QUEST_RESHUFFLE_RESULT=[('Notification',[('beforeTid',[('Id','raw32')]),('AfterQuestInfo',QUEST)])]
QUEST_ACTIONS={1009:(QUEST_RESHUFFLE_REQUEST,QUEST_RESHUFFLE_RESULT),
               11001:(QUEST_SINGLE_REQUEST,QUEST_SINGLE_RESULT),
               11003:(QUEST_SINGLE_PROGRESS_REQUEST,QUEST_PROGRESS_RESULT),
               11006:(QUEST_SINGLE_REQUEST,QUEST_SINGLE_RESULT),
               11007:(QUEST_SINGLE_REQUEST+[('RewardId','i32')],QUEST_SINGLE_RESULT)}
