"""Remember a valid field zone without creating a world or granting access."""
import json

from interaction_inventory import Reject
from runtime_content import by_id
from session_state import read, write


def set_city_start(tx, location):
    if location not in {v['PointId'] for v in by_id('M1MapData')[610001001]['EntryPointInfos']}:
        raise Reject(3, 'Unknown city start location')
    write(tx.db, tx.uid, 'city-start-location', 0, dict(location=location))
    return True


def city_start(store, uid):
    with store.connection() as db:
        # Login snapshots must stay read-only on an account that has never
        # changed a city start point. Do not lazily create a state table here.
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_feature_state'").fetchone():
            return ''
        value=read(db, uid, 'city-start-location', 0, {}).get('location','')
    return value if value in {v['PointId'] for v in by_id('M1MapData')[610001001]['EntryPointInfos']} else ''


def remember_field_difficulty(db, uid, difficulty):
    # A field entry with the native None value makes no explicit selection.
    if difficulty in (1, 2) and read(db, uid, 'last-field-difficulty', 0, 0) != difficulty:
        write(db, uid, 'last-field-difficulty', 0, difficulty)


def restore_field_difficulty(db, uid, snapshot):
    # M1LastPlayDifficulty places FieldDifficulty at byte 0. The other three
    # int16 values belong to ExploreRegion, VoidVessel and MegaDungeon.
    snapshot['LastPlayFieldDifficulty']['Value00'] = read(db, uid, 'last-field-difficulty', 0, 0)


def valid(map_id, zone_id):
    definition = by_id('M1MapData').get(map_id)
    return bool(definition and definition['Type'] == 1 and
                any(zone and zone['TemplateId'] == zone_id for zone in definition['BattleZones']))


def save(tx, req, context):
    map_id, zone_id = req['MapTemplateId']['Id'], req['BattleZoneId']['Id']
    sub = context.get('map_sub_data', {}) if context else {}
    if (not context or context.get('account_uid') != tx.uid or not context.get('world_id')
            or context.get('map_template_id') != map_id or sub.get('Type') != 0 or sub.get('Id') != 0):
        raise Reject(1, 'Battle zone update outside the active field')
    if not valid(map_id, zone_id):
        raise Reject(2, 'Unknown field or mismatched battle zone')
    # World entry and quest settlement publish this account's reconciled unlocks.
    row = tx.db.execute('SELECT value_json FROM account_world_state WHERE account_uid=?',
                        (tx.uid,)).fetchone()
    fields = json.loads(row[0])['UnlockedFields'] if row else ()
    zones = next((field['BattleZoneId'] for field in fields if field['MapTemplateId'] == map_id), ())
    if not any(zone['Id'] == zone_id for zone in zones):
        raise Reject(4, 'Battle zone is not unlocked')
    write(tx.db, tx.uid, 'last-field-zone', 0, dict(map=map_id, zone=zone_id))
    # EM1LastBattleZoneSetReason::Success triggers the native current-zone write.
    return 5


def restore_zone(db, uid, account):
    location = read(db, uid, 'last-field-zone', 0, {})
    map_id, zone_id = location.get('map'), location.get('zone')
    if map_id == account['LastMapTemplateId'] and valid(map_id, zone_id):
        account['LastBattleZoneId'] = zone_id
