import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from filmrack.contracts import Trouble, encode
from filmrack.ledger.schema import DDL, all_sectors, event


class Vault:
    def __init__(self, filename):
        self.anchor = None
        self.memory = str(filename) == ":memory:"
        if self.memory:
            self.path = f"file:film-{uuid4().hex}?mode=memory&cache=shared"
            self.anchor = self.connect()
        else:
            self.path = Path(filename)
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.connection() as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    if not self.memory:
                        connection.execute("PRAGMA journal_mode=WAL")
                    connection.executescript("BEGIN IMMEDIATE;" + DDL + "COMMIT;")
                elif version != 1:
                    raise Trouble("database-format", "Unsupported preview cabinet")
        except BaseException:
            self.close()
            raise

    def connect(self):
        return sqlite3.connect(
            self.path, isolation_level=None, uri=self.memory, timeout=5
        )

    @contextmanager
    def connection(self):
        db = self.connect()
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def work(self, writing):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE" if writing else "BEGIN")
            try:
                yield RackRecords(db)
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def close(self):
        if self.anchor is not None:
            self.anchor.close()
            self.anchor = None


class RackRecords:
    def __init__(self, db):
        self.db = db

    def get(self, category, owner, ref):
        row = self.db.execute(
            "SELECT value FROM item WHERE category=? AND owner=? AND ref=?",
            (category, owner, ref),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def need(self, category, owner, ref):
        record = self.get(category, owner, ref)
        if record is None:
            raise Trouble(f"no-{category}", f"No {category} {owner}/{ref}", 404)
        return record

    def put(self, category, owner, ref, value):
        self.db.execute(
            "INSERT INTO item VALUES(?,?,?,?) ON CONFLICT(category,owner,ref) "
            "DO UPDATE SET value=excluded.value",
            (category, owner, ref, encode(value)),
        )

    def list(self, category, owner, after="", limit=-1):
        sql = (
            "SELECT value FROM item WHERE category=? AND owner=? AND ref>? "
            "ORDER BY ref LIMIT ?"
        )
        return [
            json.loads(row[0])
            for row in self.db.execute(sql, (category, owner, after, limit))
        ]

    def items(self, category):
        return list(all_sectors(self.db, category))

    def record(self, owner, action, message):
        self.db.execute(
            "INSERT INTO history(owner,action,value) VALUES(?,?,?)",
            (owner, action, encode(message)),
        )

    def timeline(self, owner, after, limit):
        sql = "SELECT seq,action,value FROM history WHERE owner=? AND seq>? ORDER BY seq LIMIT ?"
        return [event(row) for row in self.db.execute(sql, (owner, after, limit))]

    def tally(self, owner):
        sql = "SELECT action, count(*) FROM history WHERE owner=? GROUP BY action"
        return dict(self.db.execute(sql, (owner,)))

    def overlap_pieces(self, capture, start, end):
        from filmrack.ledger.schema import numeric_ref

        left = self.db.execute(
            "SELECT ref FROM item WHERE category='piece' AND owner=? AND ref<=? ORDER BY ref DESC LIMIT 1",
            (capture, numeric_ref(start)),
        ).fetchone()
        if left is None:
            return []
        rows = self.db.execute(
            "SELECT value FROM item WHERE category='piece' AND owner=? AND ref>=? AND ref<? ORDER BY ref",
            (capture, left[0], numeric_ref(end)),
        )
        return [json.loads(row[0]) for row in rows]

    def reader_receipts(self, tray, reader):
        sql = (
            "SELECT value FROM item WHERE category='pull' AND owner=? "
            "AND json_extract(value,'$.reader')=? ORDER BY ref"
        )
        return [json.loads(row[0]) for row in self.db.execute(sql, (tray, reader))]
