"""Native character-selection appearance layouts (144dd39f0 and children)."""
SKIN_OFFSET=[(name,'float') for name in ('X','Y','Z','Pitch','Yaw','Roll','ScaleRatio')]
PAINT_SIMPLE=[('LoadoutSlotIndex','i32'),('EvolutionIndex','i32'),('PaintTid','raw32'),('Slot','i32')]
SKIN_SIMPLE=[('LoadoutSlotIndex','i32'),('SkinTid','raw32'),('Slot','i32'),('Evolution','i32')]+[
    (name,('array',PAINT_SIMPLE)) for name in ('Paints','GlassPaints','EmissivePaints','HairPaints',
                                           'SubPaints','SubGlassPaints','SubEmissivePaints')]+[('Offset',SKIN_OFFSET)]
CUSTOMIZE_OPTION_SIMPLE=[('LoadoutSlotIndex','i32'),('VisiblePartsOff','bool')]
CHARACTER_PAINT_SIMPLE=[('LoadoutSlotIndex','i32'),('Type','u8'),('PaintTid','raw32'),('Slot','i32')]
WEARING_SIMPLE=[('SocketIndex','i32'),('EquipmentUid','i64'),('EquipmentTid','raw32'),('Customize',SKIN_SIMPLE)]
FELLOW_SIMPLE=[('FellowTid','raw32'),('Level','i32'),('LoadoutSlotIndex','i32'),('Customizes',('array',SKIN_SIMPLE))]
VEHICLE_SIMPLE=[('VehicleTid','raw32'),('Level','i32'),('Customizes',('array',SKIN_SIMPLE))]
