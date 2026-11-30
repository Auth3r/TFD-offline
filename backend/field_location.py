"""Remember a valid field zone without creating a world or granting access."""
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


def save(tx, req):
    map_id, zone_id = req['MapTemplateId']['Id'], req['BattleZoneId']['Id']
    if not valid(map_id, zone_id):
        raise Reject(3, 'Unknown field or mismatched battle zone')
    write(tx.db, tx.uid, 'last-field-zone', 0, dict(map=map_id, zone=zone_id))
    return 1


def restore_zone(db, uid, account):
    location = read(db, uid, 'last-field-zone', 0, {})
    map_id, zone_id = location.get('map'), location.get('zone')
    if map_id == account['LastMapTemplateId'] and valid(map_id, zone_id):
        account['LastBattleZoneId'] = zone_id
