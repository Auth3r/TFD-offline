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
PRAGMA user_version=12;
