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
PRAGMA user_version = 4;
