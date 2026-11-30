CREATE TABLE local_sessions (
    token_hash TEXT PRIMARY KEY CHECK(length(token_hash) = 64),
    account_uid INTEGER NOT NULL REFERENCES accounts(uid),
    expires_at INTEGER NOT NULL
);
CREATE INDEX local_sessions_expiry ON local_sessions(expires_at);
PRAGMA user_version = 2;
