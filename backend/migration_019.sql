CREATE TABLE local_mission_receipts (
 account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
 receipt_id TEXT NOT NULL,
 mission_tid INTEGER NOT NULL CHECK(mission_tid>0),
 request_json TEXT NOT NULL CHECK(json_valid(request_json)),
 result_json TEXT NOT NULL CHECK(json_valid(result_json)),
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
 PRIMARY KEY(account_uid,receipt_id)
);
PRAGMA user_version=19;
