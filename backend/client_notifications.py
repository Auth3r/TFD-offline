"""ClientService one-way notifications with recovered native wire layouts."""
from wire_schemas import parse
from protocol import ProtocolError

# 144dd9e90 sends 10100 without registering a response callback.
# 144dcf200 writes three arrays; 144dd0190 writes the string-keyed array.
CASH_SHOP_CLICK_RECORDS = [
    ('CategoryClickRecords', ('array', [('CategoryType', 'u8'), ('ClickCount', 'i32')])),
    ('SubCategoryClickRecords', ('array', [('GroupCategory', 'string'), ('ClickCount', 'i32')])),
    ('ProductClickRecords', ('array', [('ProductId', 'raw32'), ('ClickCount', 'i32'), ('CategoryType', 'u8')])),
]


def read_cash_shop_click_records(body):
    value = parse(CASH_SHOP_CLICK_RECORDS, body)
    if any(row['ClickCount'] < 0 for rows in value.values() for row in rows):
        raise ProtocolError('Negative shop click count')
    return value
