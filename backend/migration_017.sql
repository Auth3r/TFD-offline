ALTER TABLE account_collections RENAME TO account_collections_v16;
CREATE TABLE account_collections (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    collection_key TEXT NOT NULL CHECK(collection_key IN ('rune_loadouts','inventory_slots','item_initialization','boost_effects','customize_inventory','title_inventory','focus_goals','agit_inventory','inventory_revision','attendance_counts','active_user_type','participable_events','personal_world_events','shop_purchases','shop_restrictions','research_status','research_bookmarks','mission_info','quest_info','rotation_quest_schedules','equipment_inventory','gear_growth','support_inventory','material_inventory','combat_power','mailbox','random_shop_purchases','platform_achievements','codex_tracking','equipment_presets','season_info','tuning_info','world_quests','world_buffs','time_trials','void_erosion_entrance','trial_entrance','codex_discoveries','content_clock','trade_state')),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    revision INTEGER NOT NULL CHECK(revision > 0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(account_uid,collection_key)
);
INSERT INTO account_collections SELECT * FROM account_collections_v16;
DROP TABLE account_collections_v16;
CREATE TABLE account_item_sequence (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    next_uid INTEGER NOT NULL CHECK(next_uid>0)
);
PRAGMA user_version=17;
