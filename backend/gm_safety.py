"""Account-local GM limits and pre-commit checks against the login wire format.

The currency wire field is int64 and the captured stack limit is 9,999,999,999.
The lower GM ceiling is an explicit conservative editing policy, not a claim
that the client uses int32 currency storage or proof of a reported crash.
"""
import json
from datetime import datetime, timezone
from uuid import uuid4
from runtime_content import by_id
from local_settings import SAVE_BACKUPS

FIELDS={
    'currency_max':('货币余额上限',1_000_000_000,2_147_483_647),
    'mastery_exp_max':('精通经验上限',1_000_000_000,2_147_483_647),
    'grant_count_max':('单次道具发放上限',9999,9999),
    'equipment_count_max':('单次装备发放上限',100,100),
    'material_target_max':('材料补足目标上限',999999,999999),
}
DEFAULTS={k:v[1] for k,v in FIELDS.items()}|{'backup_before_edit':SAVE_BACKUPS}


def validate_settings(values):
    if not isinstance(values,dict) or set(values)!=set(DEFAULTS):raise ValueError('保护设置字段不完整或包含未知项')
    for key,(label,_,maximum) in FIELDS.items():
        if type(values[key]) is not int or not 1<=values[key]<=maximum:
            raise ValueError(f'{label}须为 1～{maximum} 的整数')
    if type(values['backup_before_edit']) is not bool:raise ValueError('备份开关须为布尔值')
    return dict(values)


def load(db,uid):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='local_gm_limits'").fetchone():return dict(DEFAULTS)
    row=db.execute('SELECT settings_json FROM local_gm_limits WHERE account_uid=?',(uid,)).fetchone()
    return validate_settings(json.loads(row[0])) if row else dict(DEFAULTS)


def save(db,uid,values):
    values=validate_settings(values)
    db.execute('CREATE TABLE IF NOT EXISTS local_gm_limits (account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),settings_json TEXT NOT NULL)')
    db.execute('INSERT INTO local_gm_limits VALUES(?,?) ON CONFLICT(account_uid) DO UPDATE SET settings_json=excluded.settings_json',
        (uid,json.dumps(values,ensure_ascii=False)))
    return values


def currency_limit(db,uid,tid):
    if type(tid) is not int or tid not in by_id('M1CurrencyData'):raise ValueError('未知货币')
    return min(load(db,uid)['currency_max'],int(by_id('M1CurrencyData')[tid]['StackLimit']))


def backup(store,settings):
    if not settings['backup_before_edit']:return None
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    return store.backup(store.path.parent/'gm-backups'/f'gm-{stamp}-{uuid4().hex[:8]}.sqlite3')


def numeric_state(db,uid):
    coins={r[0]:r[1] for r in db.execute('SELECT currency_type,amount FROM account_currencies WHERE account_uid=?',(uid,))}
    row=db.execute('SELECT exp FROM account_mastery WHERE account_uid=?',(uid,)).fetchone()
    return coins,row[0] if row else 0


def validate_numbers(db,uid,before):
    settings=load(db,uid);coins,exp=numeric_state(db,uid);oldcoins,oldexp=before
    for tid,amount in coins.items():
        limit=currency_limit(db,uid,tid)
        if type(amount) is not int or amount<0 or amount>int(by_id('M1CurrencyData')[tid]['StackLimit']):
            raise ValueError(f'货币 {tid} 已超出客户端数据范围；请先使用“修复超限货币”')
        # Legacy high balances remain readable; no GM path may increase them.
        if amount>limit and amount>oldcoins.get(tid,0):
            raise ValueError(f'货币 {tid} 最终余额 {amount} 超出保护上限 {limit}；本次修改已回滚')
    if exp>settings['mastery_exp_max'] and exp>oldexp:raise ValueError('最终精通经验超出保护上限；本次修改已回滚')


def validate_login(store,db,uid):
    """Serialize the permanent account and world inventory before committing.

    Read the caller's uncommitted transaction, never a second stale connection.
    No client launch and no claim of successful in-game loading is made here.
    """
    from inventory_transactions import InventoryTransaction
    from wire_schemas import account_snapshot,private_world_snapshot,ACCOUNT_SIMPLE,PRIVATE_WORLD_RESPONSE,encode,parse
    from protocol import MAX_FRAME
    tx=InventoryTransaction(db,uid)
    for row in db.execute('SELECT collection_key,value_json FROM account_collections WHERE account_uid=?',(uid,)):
        store._collection_value(uid,row[0],json.loads(row[1]))
    chars=[store._read(db,r[0]) for r in db.execute('SELECT uid FROM characters WHERE account_uid=? ORDER BY uid',(uid,))]
    if not chars:return {'character_count':0,'account_bytes':0,'world_bytes':0}
    row=db.execute('SELECT character_uid FROM account_character_selection WHERE account_uid=?',(uid,)).fetchone()
    selected=row[0] if row else chars[0]['Uid']
    account_row=db.execute('SELECT name FROM accounts WHERE uid=?',(uid,)).fetchone()
    account=dict(AccountUid=uid,Name=account_row[0])
    m=db.execute('SELECT level,exp FROM account_mastery WHERE account_uid=?',(uid,)).fetchone()
    mastery=dict(Level=m[0],Exp=m[1]);gear=tx.read('equipment_inventory');support=tx.read('support_inventory')
    lobby=account_snapshot(account,chars,selected,mastery,cosmetics=tx.read('customize_inventory'),
        equipment=gear,support=support,eigenfactor=tx.read('eigenfactor_progress'))
    from full_profile import currency_rows
    from world_snapshot import populate_world_inventory, populate_world_progress
    world = private_world_snapshot(account, chars, selected, 610000001, 0, gear, mastery)
    a = world['Account']
    populate_world_inventory(a, tx.read, currency_rows(db, uid))
    populate_world_progress(a, tx)
    lobby.update(EquippedMedalTid=a['EquippedMedalTid'], EquippedMedalLevel=a['EquippedMedalLevel'])
    row=db.execute('SELECT value_json FROM account_world_state WHERE account_uid=?',(uid,)).fetchone()
    if row:a['UnlockedFields']=json.loads(row[0])['UnlockedFields']
    sizes=[]
    for schema,value in ((ACCOUNT_SIMPLE,lobby),(PRIVATE_WORLD_RESPONSE,world)):
        raw=encode(schema,value)
        if len(raw)>MAX_FRAME-32:raise ValueError('登录数据包超过客户端上限')
        parse(schema,raw);sizes.append(len(raw))
    return dict(character_count=len(chars),account_bytes=sizes[0],world_bytes=sizes[1])


def normalize_currencies(tx):
    changed=[]
    for tid,amount in list(tx.db.execute('SELECT currency_type,amount FROM account_currencies WHERE account_uid=?',(tx.uid,))):
        limit=currency_limit(tx.db,tx.uid,tid);target=max(0,min(amount,limit))
        if amount!=target:tx.currency(tid,target-amount);changed.append(dict(Type=tid,Before=amount,After=target))
    return {'修复货币':changed,'说明':'仅将超限货币收回当前保护上限；其他数据保留。'}
