"""Entrance data and fixed 400% presets for the installed client catalog."""
from runtime_content import rows
from interaction_inventory import singleton
from network_expansion import ticks


def rotation(now=None):
    now=ticks() if now is None else now
    config=singleton('M1InstanceDungeonMiscData')['RotationRewardMax']
    day=86400*10000000
    origin=int(config['RotationStartTime'])//day*day+config['RotationChangeTimeHour']*3600*10000000
    interval=max(1,config['RotationIntervalDay'])*day
    cycle=(now-origin)//interval
    remain=max(1,(origin+(cycle+1)*interval-now+9999999)//10000000)
    return cycle,int(remain)


def entrance_info():
    cycle,remain=rotation()
    schedules=sorted(rows('M1InvasionDungeonScheduleData'),key=lambda r:r['TemplateId'])
    index=cycle%len(schedules)
    selected=schedules[index]['ScheduleInfo']
    # Invasion rotation also drives the red world-map regions and the 400%
    # counterpart availability. Keep the catalog's pair for this daily cycle;
    # the unrelated calendar switch must not mark every region as invaded.
    return dict(NoEntrant=False,ScheduleIdx=index,RemainTimeSec=remain,
        EntranceInfos=[dict(TotalRewardExp=0,
            InvasionDungeon=dict(Id=r['InvasionDungeon']['TemplateId']),
            AbilityDataList=[dict(Id=v['TemplateId']) for v in r['MODData']]) for r in selected])


def limit_info():
    # This catalog has unlimited rotation tokens (MaxCount=-1) and no
    # dungeon RotationRewards. Do not invent a daily cap or spent tokens.
    _,remain=rotation()
    config=singleton('M1InstanceDungeonMiscData')['RotationRewardMax']
    return dict(RemainTimeSec=remain,
        Values=[dict(ItemTid=dict(Id=r['TemplateId']),TotalAmount=0) for r in config['LimitItems']])


def presets():
    return {str(r['TemplateId']):r['ModifierPresets'][0]['TemplateId']
        for r in rows('M1InstanceDungeonData') if r['Difficulty']==3 and len(r['ModifierPresets'])==1}
