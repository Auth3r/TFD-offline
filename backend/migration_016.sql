ALTER TABLE account_collections RENAME TO account_collections_v15;
CREATE TABLE account_collections (
 account_uid INTEGER NOT NULL REFERENCES accounts(uid),
 collection_key TEXT NOT NULL CHECK(collection_key IN (
 'inventory_slots','boost_effects','customize_inventory','title_inventory','focus_goals','agit_inventory',
 'inventory_revision','attendance_counts','active_user_type','participable_events','personal_world_events',
 'mission_info','quest_info','rotation_quest_schedules','item_initialization','equipment_inventory','rune_loadouts',
 'shop_purchases','shop_restrictions','research_status','research_bookmarks','gear_growth','support_inventory')),
 value_json TEXT NOT NULL CHECK(json_valid(value_json)),
 revision INTEGER NOT NULL CHECK(revision>0),
 updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 PRIMARY KEY(account_uid,collection_key)
);
INSERT INTO account_collections SELECT * FROM account_collections_v15;
DROP TABLE account_collections_v15;
CREATE TABLE account_local_support_profiles (
 account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid) ON DELETE CASCADE,
 catalog_sha256 TEXT NOT NULL,
 applied INTEGER NOT NULL DEFAULT 0 CHECK(applied IN (0,1)),
 applied_at TEXT
);
PRAGMA user_version=16;
