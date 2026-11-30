CREATE UNIQUE INDEX characters_uid_owner ON characters(uid,account_uid);
CREATE TABLE account_character_selection (
    account_uid INTEGER PRIMARY KEY REFERENCES accounts(uid),
    character_uid INTEGER NOT NULL,
    FOREIGN KEY(character_uid,account_uid) REFERENCES characters(uid,account_uid)
);
-- Local default: select the first owned character for each existing account.
INSERT INTO account_character_selection(account_uid,character_uid)
SELECT account_uid,min(uid) FROM characters GROUP BY account_uid;
PRAGMA user_version = 5;
