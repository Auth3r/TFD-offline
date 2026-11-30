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
PRAGMA user_version=14;
