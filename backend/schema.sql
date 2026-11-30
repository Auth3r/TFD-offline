-- Local persistence design. This is not Nexon's database schema.
-- M1CharacterInfo field names are backed by evidence/reflected-structures.json.
CREATE TABLE accounts (
    uid INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE CHECK(length(name) BETWEEN 1 AND 64),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE characters (
    uid INTEGER PRIMARY KEY AUTOINCREMENT,
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    template_id INTEGER NOT NULL CHECK(template_id BETWEEN 0 AND 2147483647),
    exp INTEGER NOT NULL DEFAULT 0 CHECK(exp >= 0),
    level INTEGER NOT NULL DEFAULT 1 CHECK(level BETWEEN 0 AND 2147483647),
    max_level INTEGER NOT NULL DEFAULT 1 CHECK(max_level BETWEEN 0 AND 2147483647),
    reset_count INTEGER NOT NULL DEFAULT 0 CHECK(reset_count BETWEEN 0 AND 2147483647),
    state_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(state_json)),
    revision INTEGER NOT NULL DEFAULT 0 CHECK(revision >= 0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX characters_account ON characters(account_uid);
CREATE TABLE local_sessions (
    token_hash TEXT PRIMARY KEY CHECK(length(token_hash) = 64),
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    expires_at INTEGER NOT NULL
);
CREATE INDEX local_sessions_expiry ON local_sessions(expires_at);
CREATE TABLE account_preferences (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    preference_key TEXT NOT NULL CHECK(preference_key IN ('junk_item_filter','junk_ancestor_filter')),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    PRIMARY KEY(account_uid,preference_key)
);
CREATE TABLE option_presets (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    category INTEGER NOT NULL CHECK(category BETWEEN 0 AND 2147483647),
    loadout_index INTEGER NOT NULL CHECK(loadout_index BETWEEN 0 AND 2147483647),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    PRIMARY KEY(account_uid,category,loadout_index)
);
CREATE TABLE option_preset_selection (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    category INTEGER NOT NULL CHECK(category BETWEEN 0 AND 2147483647),
    loadout_index INTEGER NOT NULL CHECK(loadout_index BETWEEN 0 AND 2147483647),
    PRIMARY KEY(account_uid,category)
);
CREATE UNIQUE INDEX characters_uid_owner ON characters(uid,account_uid);
CREATE TABLE account_character_selection (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    character_uid INTEGER NOT NULL,
    FOREIGN KEY(character_uid,account_uid) REFERENCES characters(uid,account_uid)
);
CREATE TABLE account_collections (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    collection_key TEXT NOT NULL CHECK(collection_key IN ('rune_loadouts','inventory_slots','item_initialization','boost_effects','customize_inventory','title_inventory','focus_goals','agit_inventory','inventory_revision','attendance_counts','active_user_type','participable_events','personal_world_events','shop_purchases','shop_restrictions','research_status','research_bookmarks','mission_info','quest_info','rotation_quest_schedules','equipment_inventory','gear_growth','support_inventory','material_inventory','combat_power','mailbox','random_shop_purchases','platform_achievements','codex_tracking','equipment_presets','season_info','tuning_info','world_quests','world_buffs','time_trials','void_erosion_entrance','trial_entrance','codex_discoveries','content_clock','trade_state','interaction_state','core_growth','battle_pass_seasons','jumping_chapter_rewards','instance_period_rewards','eigenfactor_progress','medal_inventory','grappling_hook')),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    revision INTEGER NOT NULL CHECK(revision > 0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(account_uid,collection_key)
);
-- Local offline map progression, independent for every account.
CREATE TABLE account_world_state (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    revision INTEGER NOT NULL CHECK(revision>0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
-- Account mastery is separate from character level and weapon proficiency.
-- Rank 1 / EXP 0 is the local initial rule for this client catalog (ranks 1..40).
CREATE TABLE account_mastery (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    level INTEGER NOT NULL DEFAULT 1 CHECK(level BETWEEN 1 AND 40),
    exp INTEGER NOT NULL DEFAULT 0 CHECK(exp >= 0),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0)
);
INSERT INTO account_mastery(account_uid) SELECT uid FROM accounts;
CREATE TRIGGER initialize_account_mastery AFTER INSERT ON accounts
BEGIN
    INSERT INTO account_mastery(account_uid) VALUES(NEW.uid);
END;
-- Local, one-time unlock preset. Pending profiles retain native character creation.
CREATE TABLE account_local_profiles (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    profile_id TEXT NOT NULL,
    applied INTEGER NOT NULL DEFAULT 0 CHECK(applied IN (0,1)),
    catalog_sha256 TEXT NOT NULL CHECK(length(catalog_sha256)=64),
    applied_at TEXT
);
CREATE TABLE account_currencies (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    currency_type INTEGER NOT NULL CHECK(currency_type BETWEEN 1 AND 255),
    amount INTEGER NOT NULL CHECK(amount BETWEEN 0 AND 9999999999),
    PRIMARY KEY(account_uid,currency_type)
);
CREATE TABLE account_local_gear_profiles (
 account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid) ON DELETE CASCADE,
 catalog_sha256 TEXT NOT NULL,
 applied INTEGER NOT NULL DEFAULT 0 CHECK(applied IN (0,1)),
 applied_at TEXT
);
CREATE TABLE account_local_support_profiles (
 account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid) ON DELETE CASCADE,
 catalog_sha256 TEXT NOT NULL,
 applied INTEGER NOT NULL DEFAULT 0 CHECK(applied IN (0,1)),
 applied_at TEXT
);
CREATE TABLE account_item_sequence (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    next_uid INTEGER NOT NULL CHECK(next_uid>0)
);
CREATE TABLE local_mission_receipts (
 account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
 receipt_id TEXT NOT NULL,
 mission_tid INTEGER NOT NULL CHECK(mission_tid>0),
 request_json TEXT NOT NULL CHECK(json_valid(request_json)),
 result_json TEXT NOT NULL CHECK(json_valid(result_json)),
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 PRIMARY KEY(account_uid,receipt_id)
);
CREATE TABLE local_drop_receipts (
 account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
 drop_oid TEXT NOT NULL,
 request_json TEXT NOT NULL CHECK(json_valid(request_json)),
 result_json TEXT NOT NULL CHECK(json_valid(result_json)),
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 PRIMARY KEY(account_uid,drop_oid)
);
PRAGMA user_version=23;



