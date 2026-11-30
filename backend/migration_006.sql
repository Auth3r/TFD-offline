-- Local account collection snapshots. Not an official server database schema.
CREATE TABLE account_collections (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    collection_key TEXT NOT NULL CHECK(collection_key IN (
        'inventory_slots','boost_effects','customize_inventory',
        'title_inventory','focus_goals','agit_inventory')),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    revision INTEGER NOT NULL CHECK(revision > 0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(account_uid,collection_key)
);
PRAGMA user_version = 6;
