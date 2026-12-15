"""Local rehearsal for one synthetic tool. No production registration or authority."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from akg.knowledge import digest


class Blocked(ValueError):
    """The isolated installation no longer matches the verified release."""


def snapshot(folder):
    """Include actual compiled code, SDK and metadata, excluding mutable sample data."""
    files = {}
    for name in (
        "BusinessProgram.java",
        "Selected.java",
        "Host.java",
        "provider.py",
        "contract.json",
        "gateway.json",
        "__init__.py",
        "classes",
        "sdk",
        "core",
    ):
        path = folder / name
        if path.is_symlink() or not path.exists():
            raise Blocked("missing or linked artifact")
        for f in [path] if path.is_file() else sorted(path.rglob("*")):
            if f.is_symlink():
                raise Blocked("linked artifact")
            if f.is_file():
                files[str(f.relative_to(folder))] = sha256(f.read_bytes()).hexdigest()
    return digest(files)


class Rehearsal:
    """Single-tool isolated catalog. Only the trusted GOAS verifier records evidence."""

    def __init__(self, root, entry):
        self.root = Path(root)
        self.entry = entry
        self.db = self.root / "rehearsal.sqlite3"
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scope(id INTEGER PRIMARY KEY, entry TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS evidence(
                    revision TEXT PRIMARY KEY, entry TEXT, snapshot TEXT,
                    cases INTEGER, reads INTEGER, revoked INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS events(
                    seq INTEGER PRIMARY KEY, action TEXT, revision TEXT, active TEXT
                );
            """)

            db.execute("INSERT OR IGNORE INTO scope VALUES(1,?)", (entry,))
            if db.execute("SELECT entry FROM scope WHERE id=1").fetchone() != (entry,):
                raise Blocked("different tool entry")

    @staticmethod
    def _active(db):
        row = db.execute(
            "SELECT active FROM events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return row[0] if row else None

    def _check(self, db, revision):
        row = db.execute(
            "SELECT snapshot FROM evidence WHERE revision=? AND entry=? AND revoked=0",
            (revision, self.entry),
        ).fetchone()
        if not row:
            raise Blocked("unverified or revoked revision")
        folder = self.root / revision
        if folder.is_symlink() or snapshot(folder) != row[0]:
            raise Blocked("installation changed")
        return folder

    async def verify(self, folder, env):
        # Only folders just built by the pinned fixture in the private test directory.
        from .java_equivalence import verify, REPORT

        doc = json.loads((folder / "contract.json").read_bytes())
        rev = doc["revision"]
        if (
            folder.is_symlink()
            or folder.parent != self.root
            or folder.name != rev
            or doc["binding"]["entry"] != self.entry
            or doc["binding"]["mode"] != "independent"
            or doc["binding"]["dependencies"]
            or doc["binding"]["codec"] != "goas-synthetic/1"
            or REPORT not in doc["source"]
            or doc["production_authorized"] is not False
            or not __debug__
        ):
            raise Blocked("outside synthetic rehearsal")
        before = snapshot(folder)
        cases, reads = await verify(folder, env, doc)
        if not cases or not reads or snapshot(folder) != before:
            raise Blocked("incomplete or changed during verification")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute(
                "INSERT INTO evidence(revision,entry,snapshot,cases,reads) VALUES(?,?,?,?,?)",
                (rev, self.entry, before, cases, reads),
            )

    def switch(self, revision, *, expected):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if self._active(db) != expected:
                raise Blocked("stale active revision")
            self._check(db, revision)
            earlier = db.execute(
                "SELECT 1 FROM events WHERE active=?", (revision,)
            ).fetchone()
            db.execute(
                "INSERT INTO events(action,revision,active) VALUES(?,?,?)",
                ("rollback" if earlier else "activate", revision, revision),
            )

    def revoke(self, revision):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            active = self._active(db)
            if not db.execute(
                "UPDATE evidence SET revoked=1 WHERE revision=? AND entry=? AND revoked=0",
                (revision, self.entry),
            ).rowcount:
                raise Blocked("unknown or revoked revision")
            db.execute(
                "INSERT INTO events(action,revision,active) VALUES('revoke',?,?)",
                (revision, None if active == revision else active),
            )

    def resolve(self, expected):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("BEGIN")
            if not expected or self._active(db) != expected:
                raise Blocked("inactive revision")
            return self._check(db, expected)
