"""Persistent item marks, with the client's UID-sorted bulk index contract.

Native 144414770 selects byte/list encoding. 1440adf70 filters equipment by
warehouse, 1440c2690 sorts its UID at +0x40 ascending, and 1440ae240 packs
index zero into bit 7. Never interpret these indexes as stored row order.
"""
from interaction_inventory import Reject
from item_box_schemas import box


def apply(tx, proc, req):
    status = req['TagStatus']
    if status not in range(10):
        raise Reject(3, 'Invalid item tag')
    equipment = tx.read('equipment_inventory')['Equipments']
    if proc == 108:
        targets = req['Boxes']['ItemBoxList']
        identities = [(row['Type'], row['Uid']) for row in targets]
        if len(identities) > 4096 or len(identities) != len(set(identities)):
            raise Reject(3, 'Invalid item tag selection')
        selected = []
        for kind, uid in identities:
            if kind == 2:
                row = next((row for row in equipment if row['Uid'] == uid), None)
                if row is None:
                    raise Reject(3, 'Equipment no longer exists')
                selected.append((kind, row))
            elif kind == 4:
                support = tx.read('support_inventory')
                if not any(row['Uid'] == uid for group in support['Runes'] for row in group['Items']):
                    raise Reject(3, 'Module no longer exists')
                row = next((row for row in support['RuneAdditionalInfos'] if row['RuneUid'] == uid), None)
                if row is None:
                    row = dict(RuneUid=uid, TagStatus=0)
                    support['RuneAdditionalInfos'].append(row)
                selected.append((kind, row))
            else:
                raise Reject(3, 'This item has no tag field')
        # A filter operation must not turn a bookmarked item into junk.
        if req['UsedByFilter']:
            selected = [(kind, row) for kind, row in selected if row['TagStatus'] < 2]
    else:
        former = req['FormerStatus']
        if former not in range(10):
            raise Reject(3, 'Invalid previous item tag')
        rows = sorted((row for row in equipment if row['WareHouseType'] == int(req['WareHouse'])),
                      key=lambda row: row['Uid'])
        count = len(rows)
        if req['InventoryRevision'] != tx.read('inventory_revision')['InventoryRevision'] or req['Count'] != count:
            raise Reject(3, 'Inventory changed; refresh before bulk marking')
        if proc == 112:
            bits = [value['Value'] for value in req['FilterIndex']]
            # For zero items the original C++ truncation allocates one zero byte.
            if len(bits) != max(1, (count + 7) // 8):
                raise Reject(3, 'Invalid item tag bitmap length')
            if any(bits[index // 8] & (1 << (7 - index % 8)) for index in range(count, len(bits) * 8)):
                raise Reject(3, 'Item tag bitmap includes nonexistent items')
            indexes = [index for index in range(count) if bits[index // 8] & (1 << (7 - index % 8))]
        else:
            indexes = [value['Value'] for value in req['IndexBundle']['ItemShortIndexList']]
            if len(indexes) != len(set(indexes)) or any(not 0 <= index < count for index in indexes):
                raise Reject(3, 'Invalid item tag indexes')
        selected = [(2, rows[index]) for index in indexes if rows[index]['TagStatus'] == former]
    for kind, row in selected:
        if row['TagStatus'] == status:
            continue
        row['TagStatus'] = status
        if kind == 2:
            tx.updated.append(box(2, row))
        else:
            tx.extra.setdefault('RuneAdditionalInfos', []).append(dict(row))
    return 1
