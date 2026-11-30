-- Local filter preferences; preserves existing character saves and sessions.
CREATE TABLE account_preferences (
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    preference_key TEXT NOT NULL CHECK(preference_key IN ('junk_item_filter','junk_ancestor_filter')),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    PRIMARY KEY(account_uid,preference_key)
);
PRAGMA user_version = 3;
