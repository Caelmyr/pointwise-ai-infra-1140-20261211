import json

DDL = """
CREATE TABLE IF NOT EXISTS item (
 category TEXT NOT NULL,
 owner TEXT NOT NULL,
 ref TEXT NOT NULL,
 value TEXT NOT NULL,
 PRIMARY KEY(category,owner,ref)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS history (
 seq INTEGER PRIMARY KEY,
 owner TEXT NOT NULL,
 action TEXT NOT NULL,
 value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS owner_events ON history(owner,seq);
CREATE INDEX IF NOT EXISTS readers_index ON item(owner, json_extract(value,'$.reader'))
 WHERE category='pull';
PRAGMA user_version=1;
"""


def event(row):
    seq, action, message = row
    return {"seq": seq, "action": action, "detail": json.loads(message)}


def numeric_ref(value):
    return f"{value:020d}"


def all_sectors(db, category):
    rows = db.execute(
        "SELECT owner,ref,value FROM item WHERE category=? ORDER BY owner,ref",
        (category,),
    )
    return ((owner, ref, json.loads(value)) for owner, ref, value in rows)
