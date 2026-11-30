"""Native module, Fellow and Vehicle inventory layouts for the pinned client."""
RUNE_INSTANCE=[('Uid','i64'),('Enchant','i32'),('EquipCount','i16'),('StackCount','i16'),('WareHouseType','u8')]
RUNE_GROUP=[('Tid','raw32'),('Items',('array',RUNE_INSTANCE))]
RUNE_ADDITIONAL=[('RuneUid','i64'),('TagStatus','u8')]
TRIGGER_OPTION=[('Index','u8'),('StatValue','i64')]
TRIGGER_INFO=[('RuneUid','i64'),('RandomOptions',('array',TRIGGER_OPTION))]
ANCESTOR_INFO=[('RuneUid','i64'),('RequiredMasteryLevel','i32'),('SocketType','u8'),('RerollCount','i32'),('SlotsKind','u8')]
ANCESTOR_OPTION=[('Index','u8'),('Tid','raw32'),('StatValue','i64')]
ANCESTOR_OPTIONS=[('RuneUid','i64'),('Options',('array',ANCESTOR_OPTION))]
FELLOW=[('Tid','raw32'),('Name','string'),('Level','i32'),('Exp','i64'),('EnableSkill','bool')]
VEHICLE=[('Tid','raw32'),('Level','i16')]
VEHICLE_OPTION=[('Level','i16'),('Tid','raw32'),('OptionTid','raw32'),('StatValue','i64')]
VEHICLE_PART=[('LoadoutIndex','u8'),('LoadoutName','string'),('SlotType','u8'),('TemplateId','raw32')]
VEHICLE_PARTS=[('VehicleId','raw32'),('SelectedLoadoutIndex','u8'),('BuyLoadoutSlotCount','u8'),('Infos',('array',VEHICLE_PART))]
# Exact target 59784c80...62ac896 / revision773919: Inventory+0x180
# now has a 40-byte outer row, retaining the old array32 at+8 and adding
# array40 at+0x18 (4ebf640/4ebef30). Its rows read u8, FString and the
# unchanged VEHICLE_PART array32 (4ebfbe0/4ebfa20/4eb1170).
# Names reflect native offsets only; this codec does not invent migration data.
VEHICLE_PARTS_GROUP_773919=[('Native00','u8'),('Native08','string'),('Native18Parts',('array',VEHICLE_PART))]
VEHICLE_PARTS_773919=VEHICLE_PARTS+[('Native18Groups',('array',VEHICLE_PARTS_GROUP_773919))]
ITEM_UID=[('Type','u8'),('Uid','i64')]
SELECTED_RUNE_SLOT=[('Uid',ITEM_UID),('SelectedSlotIndex','u8')]
FELLOW_EQUIP_NOTICE=3005
FELLOW_EQUIP_NOTIFICATION=[('AccountUid','i64'),('Tid','raw32')]
RUNE_SELECTION_NOTICE=158
RUNE_SELECTION_NOTIFICATION=[('AccountUid','i64'),('SelectedLoadoutInfo',('array',SELECTED_RUNE_SLOT))]
SUPPORT_INVENTORY=[('Runes',('array',RUNE_GROUP)),('RuneAdditionalInfos',('array',RUNE_ADDITIONAL)),
 ('TriggerRuneOptionInfos',('array',TRIGGER_INFO)),('AncestorRuneInfos',('array',ANCESTOR_INFO)),('AncestorRuneOptionInfos',('array',ANCESTOR_OPTIONS)),
 ('FellowInfos',('array',FELLOW)),('Vehicles',('array',VEHICLE)),
 ('VehicleRandomOptions',('array',VEHICLE_OPTION)),('VehiclePartsInfos',('array',VEHICLE_PARTS)),
 ('SelectedFellowTid','i32'),('SelectedVehicleTid','i32'),('SelectedLoadoutInfo',('array',SELECTED_RUNE_SLOT))]

from rune_schemas import RUNE_OWNER
RUNE_POSITION=[('RuneUid','i64'),('RuneSubClassType','u8'),('SocketIndex','u8')]
POSITION_BUNDLE=[('RunePositionList',('array',RUNE_POSITION))]
ACCOUNT=[('AccountUid','i64')]
REASON=[('Notification','i32')]
SUCCESS=[('Notification','bool')]
TEMPLATE=ACCOUNT+[('Tid','raw32')]
SUPPORT_MUTATIONS={
 401:(ACCOUNT+[('OwnerTidBox',RUNE_OWNER),('LoadoutSlotIndex','u8'),('PositionBundle',POSITION_BUNDLE)],REASON),
 402:(ACCOUNT+[('Uid',ITEM_UID),('LoadoutSlotIndex','u8')],REASON),
 413:(ACCOUNT+[('OwnerTid',RUNE_OWNER),('LoadoutSlotIndex','u8'),('Language','string'),('Name','string')],REASON),
 3000:(TEMPLATE,REASON),3001:(TEMPLATE,REASON),
 3002:(TEMPLATE+[('Language','string'),('Name','string')],REASON),
 3003:(TEMPLATE,REASON),3004:(TEMPLATE,REASON),
 3502:(TEMPLATE,SUCCESS),3503:(TEMPLATE,SUCCESS),
 3505:(TEMPLATE+[('LoadoutIndex','u8'),('SlotType','u8'),('TemplateId','raw32')],SUCCESS),
 3506:(TEMPLATE+[('LoadoutIndex','u8')],SUCCESS),
 3507:(TEMPLATE+[('LoadoutIndex','u8'),('Language','string'),('Name','string')],REASON),
}
