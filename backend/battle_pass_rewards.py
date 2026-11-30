"""Pass experience projection and atomic premium-exclusive reward claims.

SQL retains cumulative experience for compatibility with the imported save.
The native UI consumes experience within the current level. Native 2110 reads
one i32; its request closure supplies BattlePassTid to the client callback.
"""
from runtime_content import by_id
from network_expansion import ticks,period_active
from inventory_transactions import InventoryTransaction
from equipment_decompose import Rejected
from observed_rpc_schemas import schema
from protocol import ProtocolError
from wire_schemas import parse,encode
from world_progress import GameReply

REQUEST=[('AccountUid','i64'),('BattlePassTid',[('Id','raw32')])]
RESPONSE=[('Notification','i32')]


def levels(tid):
    data=by_id('M1BattlePassData')[tid]
    return by_id('M1BattlePassLevelData')[data['LevelData']['TemplateId']]['LevelList']


def ordinary_level_cap(level_rows):
    return max(row['Level'] for row in level_rows if not row['PremiumExclusive'])


def threshold(state):
    return next(r['TotalRequiredExp'] for r in levels(state['BattlePassId']['Id']) if r['Level']==state['Level'])


def _level_experience(stored, level_start):
    # Older saves can store progress within the level instead of cumulative XP.
    return stored - level_start if stored >= level_start else stored


def total_exp(state):
    base = threshold(state)
    return base + _level_experience(state['Exp'], base)


def local_exp(state):
    return _level_experience(state['Exp'], threshold(state))


def level_notice(uid, state, *, reason):
    notice = dict(AccountUid=uid, BattlePassTid=dict(Id=state['BattlePassId']['Id']),
                  BattlePassLevel=state['Level'], BattlePassExp=local_exp(state), reason=reason)
    return 2102, encode(schema('M1BattlePassLevelNoti'), notice)


def claim(tx,tid,now):
    data=by_id('M1BattlePassData').get(tid)
    if not data or not period_active(data['PeriodAdminData'],now):raise Rejected(2,'Inactive pass')
    from observed_rpc import battle_pass
    battle_pass(tx,now)
    state=next(s for s in tx.read('battle_pass_seasons')['Bundles'] if s['BattlePassId']['Id']==tid)
    if not state['PremiumGrade']:raise Rejected(13,'Premium required')
    pending=[r for r in levels(tid) if state['RewardMaxLevel']<r['Level']<=state['Level'] and r['PremiumExclusive']]
    if not pending:raise Rejected(12,'No unclaimed premium-exclusive levels')
    for row in pending:
        for reward in row['RewardDataList']:
            item=reward['RewardItem'];ref=item.get('Reference')
            if not ref or not ref.get('lookup_verified'):raise Rejected(5,'Unresolved pass reward')
            tx.grant(item['Type'],ref['TemplateId'],reward['Count'],reward['Level'])
    state['RewardMaxLevel']=state['Level']


def handle(service,account,body):
    request = parse(REQUEST, body)
    uid = account['AccountUid']
    if request['AccountUid']!=uid:raise ProtocolError('Pass reward account mismatch')
    with service.store.connection() as db:
        db.execute('BEGIN IMMEDIATE');db.execute('SAVEPOINT pass_claim')
        tx=InventoryTransaction(db,uid);reason=1
        try:claim(tx,request['BattlePassTid']['Id'],ticks())
        except Rejected as error:
            db.execute('ROLLBACK TO pass_claim');tx=InventoryTransaction(db,uid);reason=error.reason
        db.execute('RELEASE pass_claim')
        notices=tx.flush();payload=encode(RESPONSE,dict(Notification=reason))
    service.event('GameService','pass_reward_claimed',procedure=2110,reason=reason)
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    return reply
