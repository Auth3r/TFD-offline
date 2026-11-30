"""Account completion bitmap derived solely from persisted quest state.

Native 1445338a0 / 144534120 partition template IDs into groups of 1000.
The 125-byte little-endian bitset uses the quest template ID, not ProgressId.
"""
def completed_flags(progress):
    groups={}
    for group in progress['QuestGroups']:
        # Native 1440ade80 excludes command quests from completion bitsets.
        if group['QuestType'] in (17,18):continue
        for quest in group['QuestInfos']:
            if quest['CompleteState']!=2:continue
            tid=quest['QuestId']
            if type(tid) is not int or not 0<tid<2147483648:raise ValueError('Invalid quest template ID')
            bucket,bit=divmod(tid,1000)
            flags=groups.setdefault(bucket,bytearray(125))
            flags[bit//8]|=1<<(bit%8)
    return [dict(GroupIndex=bucket,CompleteFlags=[dict(Value=value) for value in flags])
            for bucket,flags in sorted(groups.items())]
