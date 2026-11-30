-- Local offline map progression, independent for every account.
CREATE TABLE account_world_state (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    value_json TEXT NOT NULL CHECK(json_valid(value_json)),
    revision INTEGER NOT NULL CHECK(revision>0),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
PRAGMA user_version=11;
