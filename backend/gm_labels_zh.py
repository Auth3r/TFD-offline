"""Chinese GM descriptions derived from the captured effects, not wire IDs."""
import re
from runtime_content import by_id

STATS={0:'生命上限',14:'疾跑速度',16:'弹匣容量',18:'射击间隔',19:'精神力上限',20:'护盾上限',21:'枪械攻击力',22:'最低攻击力',23:'最高攻击力',24:'防御力',25:'枪械暴击率',26:'枪械暴击伤害',30:'弱点伤害',52:'换弹速度',57:'爆炸攻击力',58:'火属性攻击力',59:'冰属性攻击力',60:'电属性攻击力',61:'毒属性攻击力',62:'火属性抗性',63:'冰属性抗性',64:'电属性抗性',65:'毒属性抗性',82:'钩爪冷却系数',83:'钩爪充能时间系数',107:'非战斗状态生命恢复',108:'非战斗状态精神力恢复',109:'非战斗状态护盾恢复',110:'战斗中生命恢复',111:'战斗中精神力恢复',112:'战斗中护盾恢复',121:'后坐力系数',122:'技能冷却系数',123:'技能消耗系数',129:'技能持续时间',131:'技能范围系数',132:'武器切换速度',143:'提供的生命恢复量',144:'受到的生命恢复量',146:'受到的精神力恢复量',159:'无属性技能威力',160:'火属性技能威力',161:'冰属性技能威力',162:'电属性技能威力',163:'毒属性技能威力',164:'融合技能威力',165:'特殊技能威力',166:'次元技能威力',167:'工程技能威力',173:'融合技能威力系数',174:'特殊技能威力系数',175:'次元技能威力系数',176:'工程技能威力系数',178:'技能暴击率',179:'技能暴击伤害',183:'腰射准确度',184:'瞄准准确度',185:'属性异常触发率',187:'受到的护盾恢复量',191:'模块掉落率',192:'装备掉落率',193:'消耗品掉落率',194:'金币掉落量',195:'柯伊伯碎片掉落量',196:'角色经验获取量',197:'武器熟练度获取量',198:'对巨神攻击力',199:'对黑暗军团攻击力',200:'对真理教团攻击力',201:'对不朽军团攻击力',202:'倒地持续时间',203:'拾取范围',205:'生态视野探测距离',206:'生态视野标记时间',207:'辅助攻击威力',210:'特殊武器充能速度',212:'对巨神技能攻击力',213:'对黑暗军团技能攻击力',214:'对真理教团技能攻击力',215:'对不朽军团技能攻击力',235:'多重打击率',237:'多重打击伤害',238:'对侵蚀敌人技能攻击力',239:'载具速度',240:'载具加速度',241:'载具加速速度',242:'载具加速加速度',244:'载具倒退速度系数',245:'载具横移速度系数',246:'载具转向速度',247:'载具加速时转向速度',248:'载具加速槽容量',250:'载具加速槽恢复量',254:'近战攻击力',255:'近战火属性攻击力',256:'近战冰属性攻击力',257:'近战毒属性攻击力',258:'近战电属性攻击力',260:'近战暴击率',261:'近战暴击伤害',262:'近战多重打击率',263:'近战多重打击伤害',268:'近战攻击范围',272:'格挡起始消耗',273:'格挡持续消耗',274:'格挡能量恢复延迟',275:'格挡能量恢复量',277:'格挡效率',280:'近战能量恢复延迟',281:'近战能量恢复量',289:'对侵蚀敌人攻击力',290:'近战攻击速度',310:'近战伤害减免系数',322:'无属性技能威力增幅',323:'火属性技能威力增幅',324:'冰属性技能威力增幅',325:'电属性技能威力增幅',326:'毒属性技能威力增幅'}
ELEMENTS={'Plain':'无属性','Blazer':'火属性','Glacier':'冰属性','Electricity':'电属性','Demonic':'毒属性'}
SKILLS={'Fusion':'融合','Singular':'特殊','Dimension':'次元','Tech':'工程'}
WEAPONS={211014001:'闪火·手枪',211024001:'恶意支配者·手炮',211034001:'释放本能·霰弹枪',211044001:'风暴牢笼·冲锋枪',211054001:'冰花·机枪',211064001:'阿尔米斯·突击步枪',211064002:'猎兽者·突击步枪',211074001:'零号原型·战术步枪',211084001:'火山之心·侦察步枪',211094001:'涌动之光·狙击步枪',211104001:'梦魇·发射器',211124001:'帝皇卫队长枪·光束步枪'}
CHARACTERS=dict(zip(('Lepic Ajax Viessa Jayber Bunny Freyna Gley Sharen Blair Valby Kyle Esiemo Enzo Yujin Luna Hailey Keelan Ines Serena Nell Harris Dia Raven').split(),('雷皮克 阿贾克斯 维艾莎 杰伯 邦尼 弗雷娜 格雷 莎伦 布莱尔 瓦尔比 凯尔 埃西莫 恩佐 尤金 露娜 海莉 基兰 伊内丝 塞蕾娜 妮尔 哈里斯 迪亚 渡鸦').split()))

def stat(t):return STATS.get(t,f'属性编号 {t}')

def perk(row):
    values=[]
    for op in row['StatOps']:
        value=op['Value'];suffix=''
        if op['ModOp']==1:value*=100;suffix='%'
        values.append(f"{stat(op['StatType'])} {value:+g}{suffix}")
    if values:return '；'.join(values)
    ability=(row.get('Ability') or {}).get('RowName','')
    if 'ExchangeOtherElementalTo' in ability:return '其他属性攻击转化为'+ELEMENTS[ability.split('To')[-1]]+'攻击'
    if ability.endswith('WandOverload'):return '光束武器过载'
    return None

def name(row):
    tid=row.get('TemplateId');code=row.get('RowName','')
    if 'StatOps' in row and 'ChannelID' in row:return perk(row)
    if 'BaseStat' in row:return stat(row['BaseStat']['StatTypeEnum'])
    if tid in WEAPONS:return '超越·'+WEAPONS[tid]
    if code.startswith('Rune_Ancestor_'):
        who=code.split('_')[2];return CHARACTERS.get(who,who)+'·先觉者模块'
    if code.startswith('Vehicle_'):
        return {107300001:'滑行者·基础载具',107300002:'涡旋·速度型载具',107300003:'虎鲸·均衡型载具'}.get(tid)
    if code.startswith(('New_Reactor_','Reactor_')):
        element,skill,tier=code.split('_')[-3:];return ELEMENTS[element]+'·'+SKILLS[skill]+'反应堆（'+{'T1':'普通','T2':'稀有','T3':'终极'}.get(tier,tier)+'）'
    if row.get('CategoryType') in (4,5,6,7):
        category={4:'辅助电源',5:'传感器',6:'存储器',7:'处理器'}[row['CategoryType']]
        match=re.search(r'Set_Tier(\d+)_(\d+)',code)
        # The capture lacks localized set names. Keep set identity explicit,
        # instead of inventing an official set name from its abbreviation.
        prefix=({'2':'稀有','3':'终极'}.get(match[1],'')+'套装 '+str(int(match[2]))+'·') if match else ''
        stats=row.get('BaseStats') or (row.get('Lv') or [{}])[0].get('VariableBaseStats',[])
        effect=' / '.join(stat(v['StatTypeEnum']) for v in stats)
        return prefix+category+('（'+effect+'）' if effect else '')
    return None

def points(values,group):
    labels={'DamageRatio':'伤害倍率','DamageRatioBase':'基础伤害倍率','ExpDmgRatio':'爆炸伤害倍率','ExplosionRadius':'爆炸半径','CountValue':'触发次数','StackCountValue':'叠加层数','Ratio':'效果倍率','value_AddBossATKBonus':'对巨神攻击加成','r_value':'武器激活效果系数'}
    tags={'Event.Receive':'主效果','Event.Receive1':'效果一','Event.Receive2':'效果二','Event.Hit':'命中','Event.Hit1':'命中一','Event.Hit2':'命中二','Event.Explosion':'爆炸','Event.Period':'周期触发','Event.DuringActivate':'激活期间','Event.Character.Weapon.Perk.DuringItemSlotActive':'装备期间','None':''}
    return ' / '.join(dict.fromkeys(tags.get(v['OpTag']['TagName'],'效果')+labels.get(v['Name'],'效果数值') for v in values if v['PointGroup']==group))
