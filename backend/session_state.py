"""Small account-scoped state for observed local features; no save copying."""
import json
from copy import deepcopy

def ensure(db):
    db.execute('''CREATE TABLE IF NOT EXISTS local_feature_state (
        account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
        feature TEXT NOT NULL, item_tid INTEGER NOT NULL,
        value_json TEXT NOT NULL CHECK(json_valid(value_json)),
        PRIMARY KEY(account_uid,feature,item_tid))''')

def read(db,uid,feature,tid,default):
    ensure(db)
    row=db.execute('SELECT value_json FROM local_feature_state WHERE account_uid=? AND feature=? AND item_tid=?',
                   (uid,feature,tid)).fetchone()
    return json.loads(row[0]) if row else deepcopy(default)

def read_all(db, uid, feature):
    """Read one account's records for a feature in a single query."""
    ensure(db)
    records = db.execute('SELECT item_tid,value_json FROM local_feature_state WHERE account_uid=? AND feature=?',
                         (uid, feature))
    return {tid: json.loads(value) for tid, value in records}


def write(db,uid,feature,tid,value):
    ensure(db)
    db.execute('''INSERT INTO local_feature_state VALUES(?,?,?,?)
        ON CONFLICT(account_uid,feature,item_tid) DO UPDATE SET value_json=excluded.value_json''',
        (uid,feature,tid,json.dumps(value,separators=(',',':'))))
