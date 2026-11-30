CREATE TABLE IF NOT EXISTS local_drop_receipts (
 account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
 drop_oid TEXT NOT NULL,
 request_json TEXT NOT NULL CHECK(json_valid(request_json)),
 result_json TEXT NOT NULL CHECK(json_valid(result_json)),
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 PRIMARY KEY(account_uid,drop_oid)
);
PRAGMA user_version=20;
