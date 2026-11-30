"""Native inventory growth arrays, recovered from 144dcfa00 and its serializers."""

def consecutive_option_flags(options):
    return (1 << len(options)) - 1


def random_option_entry(uid, options, *, indices=None):
    if indices is None:
        flags = consecutive_option_flags(options)
    else:
        indices = list(indices)
        if (len(indices) != len(options) or any(type(i) is not int or not 0 <= i < 16 for i in indices)
                or indices != sorted(set(indices))):
            raise ValueError('Option indices must match the values in ascending slot order')
        flags = sum(1 << index for index in indices)
    if flags > 0xffff:
        raise ValueError('Too many equipment option slots')
    # The wire stores the bitmap in a signed i16.
    return dict(EquipmentUid=uid, OptionIndexBitFlags=flags if flags < 0x8000 else flags - 0x10000, Options=options)


PERK=[('EquipmentTid','raw32'),('PerkTid','raw32'),('Level','i32')]
REACTOR=[('EquipmentUid','i64'),('EnchantLevel','i32')]
OPTION_PAIR=[('Tid','raw32'),('StatValue','i64')]
RANDOM_OPTIONS=[('EquipmentUid','i64'),('OptionIndexBitFlags','i16'),('Options',('array',OPTION_PAIR))]
T4_OPTION=[('Index','i16'),('PointGroup','i16'),('QualityPoint','i32'),('StatValue','i64')]
T4_SUBPERK=[('Index','i16'),('Tid','raw32')]
T4_ADDITIONAL=[('EquipmentUid','i64'),('RandomOptions',('array',T4_OPTION)),
 ('SubPerks',('array',T4_SUBPERK)),('RandomOptionRerollCount','i32'),('SubPerkRerollCount','i32'),('GainedTime','ticks')]
GEAR_GROWTH=[('Perks',('array',PERK)),('ReactorInfos',('array',REACTOR)),
 ('RandomOptions',('array',RANDOM_OPTIONS)),('T4AdditionalInfo',('array',T4_ADDITIONAL)),
 ('WeaponStandardQuality',[('Exp','i64'),('Level','i32')])]
