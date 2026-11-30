"""Persist dice movement and rewards in the same transaction as its fee."""
import random
from interaction_inventory import Reject,consume,singleton
from session_state import read,write
from network_expansion import ticks

def roll(tx,req,rng=None):
    rng=rng or random.SystemRandom();tid=req['EventId']['Id'];count=req['Count']
    from offline_calendar import eligible_events
    data=next(eligible_events(tx, 'M1EventDiceData', ticks(), event_id=tid), None)
    if data is None:raise Reject(3,'Dice event is unavailable for this account')
    if not 1<=count<=singleton('M1EventDiceMiscData')['MaxNumberAtOnce']:raise Reject(3,'Invalid dice count')
    tiles={v['Index']:v for v in data['DiceTileList']}
    if sorted(tiles)!=list(range(len(tiles))) or any(v['DiceTileType'] not in (1,2) for v in tiles.values()):raise Reject(3,'Unsupported dice board')
    state=read(tx.db,tx.uid,'event_dice',tid,dict(Repetition=0,Location=0,FeeItemAcquireCount=0))
    if not 0<=state['Location']<len(tiles) or not 0<=state['Repetition']<2**31-1000:raise Reject(3,'Invalid saved dice position')
    consume(tx,data['FeeItem']['TemplateId'],count);results=[]
    def award(r,kind,acquired):
        if r['RandomType']!=1 or not 0<=r['Ratio']<=10000:raise Reject(3,'Unsupported dice reward lottery')
        if rng.randrange(10000)>=r['Ratio']:return
        reward=r['RewardType'];item=reward['RewardItem'];ref=item['Reference']
        if not ref or not ref['lookup_verified'] or reward['Count']<=0:raise Reject(3,'Invalid dice reward')
        tx.grant(item['Type'],ref['TemplateId'],reward['Count'],reward['Level'])
        acquired.append(dict(Type=kind,TidBox=dict(Type=item['Type'],TemplateId=ref['TemplateId']),Count=reward['Count']))
    for _ in range(count):
        move=rng.randint(1,data['DiceMaxNumber']);laps,position=divmod(state['Location']+move,len(tiles));acquired=[]
        for lap in range(state['Repetition']+1,state['Repetition']+laps+1):
            for r in data['RoundRewardList']:
                if r['RepeatNum']==lap:award(r['Reward'],1,acquired)
        state['Location']=position;state['Repetition']+=laps
        for r in tiles[position]['RewardList']:award(r,0,acquired)
        results.append(dict(MoveCount=move,RewardList=acquired))
    write(tx.db,tx.uid,'event_dice',tid,state)
    return dict(Success=True,ResultList=results)
