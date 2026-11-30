"""Small, strictly owned snapshots for native character/equipment refresh."""
import json
import re

from equipment_selection import snapshot_in_connection
from protocol import ProtocolError

STATE_QUERY = 32700
MAX_STATE = 64 * 1024


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _uid(value, zero=False):
    return (isinstance(value,str) and re.fullmatch(r'0|[1-9][0-9]{0,18}',value)
        and (0 if zero else 1) <= int(value) < 2**63)


def validate(value, uid):
    if not isinstance(value,dict) or set(value) != {'account_uid','selection','characters'}:
        raise ProtocolError('Invalid owned state envelope')
    if value['account_uid'] != str(uid):raise ProtocolError('Owned state account mismatch')
    selection=value['selection'];characters=value['characters']
    if (not isinstance(selection,dict) or set(selection) != {'account_uid','character_uid','revision','wearing'}
            or selection['account_uid'] != str(uid) or not _uid(selection['character_uid'],True)
            or not _integer(selection['revision'],0,2**53-1) or not isinstance(selection['wearing'],list)
            or len(selection['wearing'])>8):raise ProtocolError('Invalid owned selection')
    slots=set();items=set()
    for row in selection['wearing']:
        if (not isinstance(row,dict) or set(row) != {'slot','uid'} or type(row['slot']) is not int
                or row['slot'] not in (0,1,2,9,10,11,12,13) or not _uid(row['uid'])
                or row['slot'] in slots or row['uid'] in items):raise ProtocolError('Invalid owned wearing row')
        slots.add(row['slot']);items.add(row['uid'])
    if not isinstance(characters,list) or len(characters)>64:raise ProtocolError('Invalid owned character count')
    seen=set()
    for row in characters:
        if (not isinstance(row,dict) or set(row) != {'uid','tid','exp','level','max','reset','revision'}
                or not _uid(row['uid']) or not _uid(row['exp'],True) or row['uid'] in seen
                or not _integer(row['tid'],1,2**31-1) or not _integer(row['level'],1,40)
                or not _integer(row['max'],row['level'],40) or not _integer(row['reset'],0,2**31-1)
                or not _integer(row['revision'],0,2**53-1)):raise ProtocolError('Invalid owned character row')
        seen.add(row['uid'])
    if selection['character_uid']!='0' and selection['character_uid'] not in seen:
        raise ProtocolError('Selected character is missing from owned state')
    return value


def export(store, uid):
    with store.connection() as db:
        db.execute('BEGIN')
        selection=snapshot_in_connection(db,uid)
        ids=[r[0] for r in db.execute('SELECT uid FROM characters WHERE account_uid=? ORDER BY uid',(uid,))]
        characters=[store._read(db,character) for character in ids]
    value=dict(account_uid=str(uid),selection=selection,characters=[])
    for row in characters:
        if row['AccountUid']!=uid:raise ProtocolError('Character belongs to another save account')
        value['characters'].append(dict(uid=str(row['Uid']),tid=row['Tid']['Id'],exp=str(row['Exp']),
            level=row['Level'],max=max(row['Level'],row['MaxLevel']),reset=row['ResetCount'],revision=row['Revision']))
    return json.dumps(validate(value,uid),separators=(',',':')).encode('utf8')


def decode(raw, uid):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_STATE:raise ProtocolError('Owned state exceeds bounds')
    try:value=json.loads(raw)
    except (ValueError,UnicodeError) as exc:raise ProtocolError('Invalid owned state encoding') from exc
    return validate(value,uid)
