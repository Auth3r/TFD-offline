"""Map unlock and currency fields recovered from native account serializers."""
MAP_SUB_DATA=[('Id','i32'),('Type','u8'),('FieldDifficulty','i32'),('BattleZoneId','i32')]
CURRENCY=[('Type','u8'),('Count','i64')]
CURRENCIES=[('Currencies',('array',CURRENCY))]
CAMP_ENTRY=[('Id','string')]
BATTLE_ZONE=[('Id','raw32')]
UNLOCKED_FIELD=[('MapTemplateId','raw32'),('HasEntered','bool'),
    ('MapSubData',('array',MAP_SUB_DATA)),('CampEntryPointId',('array',CAMP_ENTRY)),
    ('BattleZoneId',('array',BATTLE_ZONE))]
UNLOCKED_FIELDS=[('UnlockedFields',('array',UNLOCKED_FIELD))]
FIELD_UNLOCK_NOTICE=[('AccountUid','i64'),('MapTemplateId','raw32'),('MapSubData',MAP_SUB_DATA),
    ('CampEntryPointId',('array',CAMP_ENTRY)),('BattleZoneId',('array',BATTLE_ZONE))]
FIELD_UNLOCK_PROCEDURE=10902 # Native 144dece40 branch 0x2a96 -> 144df66e0.

# ClientService 3504 is separate from nested GameService 3504 (vehicle parts).
# 4eb6240 writes these two fields; 4eb29d5 reads the four score fields below.
# The reflected callback RequestId is reconstructed from the RPC envelope.
FIELD_VOID_SCORE_REQUEST=[('BoardType','u8'),('ContentsTid','i32')]
FIELD_VOID_SCORE_RESPONSE=[('NextResetTime','ticks'),('Rank','i32'),('Score','i64'),('ClearTimeMs','i32')]
