"""Only persisted character equipment may cross the launcher sync boundary."""
import json

def snapshot(store, account_uid):
    # Tutorials own temporary characters/items until native procedure 2006
    # commits a permanent character. An empty SQL inventory is not an unequip.
    with store.connection() as db:
        return snapshot_in_connection(db,account_uid)


def snapshot_in_connection(db,account_uid):
    # Read identity, revision and the eight wearing IDs in one snapshot.
    # Do not deserialize every equipment/affix record on each selection.
    row=db.execute("SELECT c.uid,COALESCE(i.revision,0),json_extract(i.value_json,'$.WearingList') "
        "FROM account_character_selection s JOIN characters c "
        "ON c.uid=s.character_uid AND c.account_uid=s.account_uid "
        "LEFT JOIN account_collections i ON i.account_uid=s.account_uid "
        "AND i.collection_key='equipment_inventory' WHERE s.account_uid=?",(account_uid,)).fetchone()
    if row is None:
        return dict(account_uid=str(account_uid),character_uid='0',revision=0,wearing=[])
    wearing=json.loads(row[2]) if row[2] is not None else []
    return dict(account_uid=str(account_uid),character_uid=str(row[0]),revision=row[1],
        wearing=[dict(slot=v['SocketIndex'],uid=str(v['EquipmentUid'])) for v in wearing
                 if v['SocketIndex'] in (0,1,2,9,10,11,12,13) and v['EquipmentUid']>0])
