"""Recovered GameService collection layouts, independent of local SQL design.

Field order comes from native serializers. See evidence/account-collections.md.
Successful empty collections are a local initial state, not captured live data.
"""
from wire_schemas import INVENTORY_SLOTS, BOOST_EFFECTS, TITLE_INVENTORY, defaults
from progression_schemas import PROGRESSION_COLLECTIONS, QUEST_STORE

TID = [('Id', 'raw32')]
CUSTOMIZE_PARTS = [('LoadoutSlot','i32'),('EvolutionIdx','i32'),('SkinTid','raw32')]
CUSTOMIZE_OPTIONS = [('LoadoutSlot','i32'),('VisiblePartsOff','bool')]
CUSTOMIZE_ITEM = [('Tid','raw32'),('EvolutionIdx','i32'),('EvolutionComplete','i32'),('StackCount','i32')]
CUSTOMIZE_CHARACTER = [
    ('PlayerTid','raw32'),('SelectedLoadoutSlotIndex','i32'),('MaxLoadoutSlotCount','i32'),
    ('ExpendLoadoutSlotCount','i32'),('Customizes',('array',CUSTOMIZE_PARTS)),
    ('Options',('array',CUSTOMIZE_OPTIONS)),('VisiblePartsOff','bool'),
]
CUSTOMIZE_CHARACTER_PAINT = [('LoadoutSlotIndex','i32'),('PlayerTid','raw32'),
    ('Type','u8'),('Slot','i32'),('PaintTid','raw32')]
CUSTOMIZE_PAINT = [('SourceTid','raw32'),('SourceEvolutionIndex','i32'),('SkinTid','raw32'),
    ('PaintTid','raw32'),('Slot','i32'),('LoadoutSlotIndex','i32')]
CUSTOMIZE_BOUND_SKIN = [('SkinTid','raw32'),('BindPaintTids',('array',TID)),('BindHairPaintTids',('array',TID))]
CUSTOMIZE_BOUND_CHARACTER = [('PlayerTid','raw32')]+CUSTOMIZE_BOUND_SKIN[1:]
CUSTOMIZE_FELLOW = [('FellowTid','raw32')]+CUSTOMIZE_CHARACTER[1:5]
CUSTOMIZE_VEHICLE = [('VehicleTid','raw32'),('Customizes',('array',CUSTOMIZE_PARTS))]
from lobby_schemas import SKIN_OFFSET
CUSTOMIZE_SKIN_OPTION=[('SourceTid','raw32'),('LoadoutSlotIndex','i32'),('SkinTid','raw32'),('Offset',SKIN_OFFSET)]
CUSTOMIZE_INVENTORY = [
    ('Reason','i32'),('GainItems',('array',CUSTOMIZE_ITEM)),
    ('CustomizeCharacters',('array',CUSTOMIZE_CHARACTER)),
    ('CustomizeCharacterPaints',('array',CUSTOMIZE_CHARACTER_PAINT)),
    ('CustomizeWeapons',('array',[('WeaponTid','raw32'),('CustomizeTid','raw32')])),
] + [(name,('array',CUSTOMIZE_PAINT)) for name in (
    'CustomizePaints','CustomizeSubPaints','CustomizeSubGlassPaints',
    'CustomizeSubEmissivePaints','CustomizeHairPaints','CustomizeGlassPaints','CustomizeEmissivePaints',
)] + [
    ('CustomizeRingSlot',('array',[('CustomizeTid','raw32'),('Page','i32'),('Slot','i32')])),
    ('CustomizeEtc',('array',TID)),('CustomizeBoundedSkin',('array',CUSTOMIZE_BOUND_SKIN)),
    ('CustomizeBoundedCharacter',('array',CUSTOMIZE_BOUND_CHARACTER)),
    ('CustomizeFellows',('array',CUSTOMIZE_FELLOW)),('CustomizeVehicles',('array',CUSTOMIZE_VEHICLE)),
    ('CustomizeSkinOptions',('array',CUSTOMIZE_SKIN_OPTION)),
]

FOCUS_GOALS = [('Reason','i32'),('FocusGoalInfoList',('array',[
    ('Index','i32'),('ItemTid','raw32'),('Value','float')]))]

AGIT_OPTION = [('Values',('array',[('Type','i32'),('BoolValue','bool'),('StringValue','string')]))]
AGIT_NPC = [('AgitNpcTid','raw32'),('AgitNpcUid','i64')]
AGIT_SLOT = [('AgitSlotTid','raw32'),('AgitSlotIndex','i32')]
AGIT_STATIC_SLOT = [('AgitTid','raw32'),('AgitNpc',AGIT_NPC),('AgitSlot',AGIT_SLOT)]
AGIT_COLLECTIBLE_SLOT = [('CollectibleUid','i64'),('AgitSlot',AGIT_SLOT)]
AGIT_BATCH_ITEM = AGIT_STATIC_SLOT + [('BatchItemType','u8'),('BatchItemUid','i64'),
    ('BatchItemRotate','float'),('BatchItemCustomizeLoadoutSlot','i32')]
AGIT_POSE_MOTION = AGIT_STATIC_SLOT + [('BatchFixedPoseMotions',('array',TID))]
AGIT_GUIDE_VISUAL = [('NpcTid','raw32'),('Parts',('array',[('CollectibleTid','raw32')]))]
AGIT_LIKE = [('Tid','i32'),('Count','i32')]
AGIT_INVENTORY = [
    ('Option',AGIT_OPTION),('ExpandAgitRooms',('array',[('AgitTid','raw32')])),
    ('ExpandStaticSlots',('array',AGIT_STATIC_SLOT)),
    ('ExpandCollectibleSlots',('array',AGIT_COLLECTIBLE_SLOT)),
    ('BatchItems',('array',AGIT_BATCH_ITEM)),('BatchPoseMotions',('array',AGIT_POSE_MOTION)),
    ('GuideVisualInventory',('array',AGIT_GUIDE_VISUAL)),('PublicSetting','u8'),
    ('Likes',('array',AGIT_LIKE)),('SendLikes',('array',AGIT_LIKE)),
    ('NextResetLikeRemainTimeSec','i32'),('MiniGameScores',('array',[('Tid','raw32'),('HighScore','i64')])),
]

# Initialization queries recovered from original GameService dispatch and UHT.
# These inventory revisions are game data, independent of SQL row revisions.
INVENTORY_REVISION = [('InventoryRevision','i32')]
ATTENDANCE_COUNT = [('EventId','raw32'),('Count','i16'),('RewardedIndex','i16')]
ATTENDANCE_COUNTS = [('Infos',('array',ATTENDANCE_COUNT))]
ACTIVE_USER_TYPE = [('ActiveUserType','u8')]
EVENT_ID = [('Id','i32')]
PARTICIPABLE_EVENTS = [('ChallengeEventTids',('array',EVENT_ID)),
                      ('BoostingEventTids',('array',EVENT_ID))]
PERSONAL_WORLD_EVENT = [('WorldEventTid','i32'),('CurrentPersonalPoint','i32'),
    ('ElementalSortId','s8'),('QuestSortId','s8'),('DailyExpireTime','ticks'),
    ('LastReceiveWorldRewardIndex','i32'),('LastReceivePersonalRewardIndex','i32')]
PERSONAL_WORLD_EVENTS = [('ForwardDataInfos',('array',PERSONAL_WORLD_EVENT))]
EVENT_COLLECTIONS = {
    124: ('inventory_revision',INVENTORY_REVISION),
    1702: ('attendance_counts',ATTENDANCE_COUNTS),
    1705: ('active_user_type',ACTIVE_USER_TYPE),
    1708: ('participable_events',PARTICIPABLE_EVENTS),
    3651: ('personal_world_events',PERSONAL_WORLD_EVENTS),
}

# Request numbers belong to GameService nested inside ClientService 20000.
from inventory_schemas import INITIALIZATION_BUNDLE,EQUIPMENT_INVENTORY
from rune_schemas import RUNE_BUNDLE
from shop_research_schemas import SHOP_RESEARCH_COLLECTIONS,RESEARCH_ACCOUNT_COLLECTIONS
ACCOUNT_SCOPED_COLLECTIONS={'rune_loadouts'}|RESEARCH_ACCOUNT_COLLECTIONS
GAME_COLLECTIONS = {
    411: ('rune_loadouts', RUNE_BUNDLE),
    117: ('inventory_slots', INVENTORY_SLOTS),
    121: ('item_initialization', INITIALIZATION_BUNDLE),
    123: ('boost_effects', BOOST_EFFECTS),
    1558: ('customize_inventory', CUSTOMIZE_INVENTORY),
    2201: ('title_inventory', TITLE_INVENTORY),
    3100: ('focus_goals', FOCUS_GOALS),
    3400: ('agit_inventory', AGIT_INVENTORY),
    **EVENT_COLLECTIONS,
    **SHOP_RESEARCH_COLLECTIONS,
    **PROGRESSION_COLLECTIONS,
}
COLLECTION_SCHEMAS = dict(GAME_COLLECTIONS.values())
from wire_schemas import GRAPPLING_INVENTORY
COLLECTION_SCHEMAS['grappling_hook']=GRAPPLING_INVENTORY
COLLECTION_SCHEMAS['quest_info'] = QUEST_STORE
COLLECTION_SCHEMAS['equipment_inventory'] = EQUIPMENT_INVENTORY
from gear_growth_schemas import GEAR_GROWTH
COLLECTION_SCHEMAS['gear_growth'] = GEAR_GROWTH
from support_schemas import SUPPORT_INVENTORY
COLLECTION_SCHEMAS['support_inventory'] = SUPPORT_INVENTORY
from item_box_schemas import MATERIAL_INVENTORY,COMBAT_POWER,MEDAL
COLLECTION_SCHEMAS['material_inventory']=MATERIAL_INVENTORY
COLLECTION_SCHEMAS['medal_inventory']=[('MedalInfos',('array',MEDAL))]
COLLECTION_SCHEMAS['combat_power']=[('Infos',('array',COMBAT_POWER))]
from network_expansion import collections as expansion_collections
from network_expansion_schemas import response_schema as expansion_response
COLLECTION_SCHEMAS.update(expansion_collections())
COLLECTION_SCHEMAS['codex_discoveries']=expansion_response(2501)[0][1]
COLLECTION_SCHEMAS['content_clock']=[('CheckedAt','ticks'),('EventIds',('array',TID)),('BattlePassIds',('array',TID))]
COLLECTION_SCHEMAS['trade_state']=[('AuthUntil','ticks'),('Counts',('array',[('Type','i32'),('Count','i32')]))]
from observed_rpc_schemas import response_schema as observed_response
COLLECTION_SCHEMAS['battle_pass_seasons']=observed_response(2107)[0][1]
COLLECTION_SCHEMAS['jumping_chapter_rewards']=[('Claims',('array',[
    ('Tid','raw32'),('OrderIndex','i32'),('RewardIndex','i32')]))]
COLLECTION_SCHEMAS['instance_period_rewards']=[('Pools',('array',[
    ('Tid','raw32'),('Period','string'),('Count','i32')]))]
COLLECTION_SCHEMAS['eigenfactor_progress']=[('Infos',('array',[
    ('PlayerGroupId','i32'),('Exp','i64'),('Level','i32')]))]
COLLECTION_SCHEMAS['interaction_state']=[('Version','i32'),
    ('ResearchJobs',('array',[('Tid','raw32'),('EndTicks','ticks'),('Count','i32')])),
    ('PendingCores',('array',[('EquipmentUid','i64'),('Index','i16'),('Tid','raw32'),('StatValue','i64')]))]
from gear_growth_schemas import RANDOM_OPTIONS
COLLECTION_SCHEMAS['core_growth']=[('CoreOpens',('array',TID)),('CoreOptions',('array',RANDOM_OPTIONS))]

# GameService save requests; original senders 144e04ff0 / 144e05660.
AGIT_OPTION_SAVE = [('AccountUid','i64'),('Request',[('Option',AGIT_OPTION)])]
AGIT_OPTION_RESULT = [('Result','bool'),('Option',AGIT_OPTION)]
AGIT_PUBLIC_SAVE = [('AccountUid','i64'),('Request',[('Value','u8')])]
AGIT_PUBLIC_RESULT = [('Result','bool')]
from progression_schemas import (QUEST_START_REQUEST, QUEST_START_RESULT,QUEST_PROGRESS_REQUEST,
                                QUEST_PROGRESS_RESULTS,QUEST_TRACKER_REQUEST)
GAME_MUTATIONS = {3407:(AGIT_OPTION_SAVE,AGIT_OPTION_RESULT),
                  3412:(AGIT_PUBLIC_SAVE,AGIT_PUBLIC_RESULT),
                  11002:(QUEST_START_REQUEST,QUEST_START_RESULT),
                  11005:(QUEST_PROGRESS_REQUEST,QUEST_PROGRESS_RESULTS)}
from quest_action_schemas import QUEST_ACTIONS
GAME_MUTATIONS.update(QUEST_ACTIONS)
GAME_ONEWAY={1006:QUEST_TRACKER_REQUEST,1007:QUEST_TRACKER_REQUEST}


def initial_collection(key):
    if key not in COLLECTION_SCHEMAS:
        raise ValueError('Unknown account collection')
    value = defaults(COLLECTION_SCHEMAS[key])
    if 'Reason' in value:
        value['Reason'] = 1  # Native Success enums, not a guessed status code.
    if key == 'agit_inventory':
        value['PublicSetting'] = 2  # EM1AgitAccessType::Private, 148f3ab50.
    if key == 'active_user_type':
        value['ActiveUserType'] = 1  # Local new account; EM1ActiveUserType::New.
    return value
