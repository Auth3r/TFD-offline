-- Extend collection keys without changing existing snapshots or revisions.
ALTER TABLE account_collections RENAME TO account_collections_v8;
CREATE TABLE account_collections (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    collection_key TEXT NOT NULL CHECK(collection_key IN (
        'inventory_slots','boost_effects','customize_inventory',
        'title_inventory','focus_goals','agit_inventory',
        'inventory_revision','attendance_counts','active_user_type',
        'participable_events','personal_world_events',
        'mission_info','quest_info','rotation_quest_schedules','item_initialization','equipment_inventory')),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    revision INTEGER NOT NULL CHECK(revision > 0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(account_uid,collection_key)
);
INSERT INTO account_collections SELECT * FROM account_collections_v8;
DROP TABLE account_collections_v8;
PRAGMA user_version = 9;
