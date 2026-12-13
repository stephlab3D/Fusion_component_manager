"""Connexion SQLite : une connexion par thread, journal WAL, schéma versionné."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE categories (
    id INTEGER PRIMARY KEY,
    folder TEXT NOT NULL UNIQUE COLLATE NOCASE,
    label TEXT NOT NULL,
    domain TEXT NOT NULL CHECK (domain IN ('mecanique', 'electronique', 'autre'))
);
CREATE TABLE components (
    id INTEGER PRIMARY KEY,
    uid TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    reference TEXT NOT NULL DEFAULT '',
    manufacturer TEXT NOT NULL DEFAULT '',
    category_id INTEGER NOT NULL REFERENCES categories(id),
    subcategory TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    dimensions TEXT NOT NULL DEFAULT '',
    dim_x REAL, dim_y REAL, dim_z REAL, diameter REAL, length REAL,
    format TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE COLLATE NOCASE,
    linked INTEGER NOT NULL DEFAULT 0,
    size INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    license TEXT NOT NULL DEFAULT '',
    imported_at TEXT NOT NULL,
    thumbnail TEXT NOT NULL DEFAULT '',
    preview_state INTEGER NOT NULL DEFAULT 0,
    preview_error TEXT NOT NULL DEFAULT '',
    keywords TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ok'
);
CREATE INDEX ix_components_category ON components(category_id, subcategory);
CREATE INDEX ix_components_name ON components(name COLLATE NOCASE);
CREATE INDEX ix_components_reference ON components(reference COLLATE NOCASE);
CREATE INDEX ix_components_manufacturer ON components(manufacturer COLLATE NOCASE);
CREATE INDEX ix_components_format ON components(format);
CREATE INDEX ix_components_hash ON components(sha256);
CREATE INDEX ix_components_imported ON components(imported_at);
CREATE INDEX ix_components_preview ON components(preview_state);
CREATE INDEX ix_components_diameter ON components(diameter);
CREATE INDEX ix_components_length ON components(length);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE ignored (path TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE journal (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info'
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._local = threading.local()
        self._write_lock = threading.RLock()
        self._connections: list[sqlite3.Connection] = []
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                for statement in filter(str.strip, SCHEMA.split(";")):
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif version > SCHEMA_VERSION:
                raise RuntimeError("Base créée par une version plus récente du logiciel")

    @property
    def connection(self) -> sqlite3.Connection:
        con = getattr(self._local, "connection", None)
        if con is None:
            con = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA journal_mode = WAL")
            con.execute("PRAGMA synchronous = NORMAL")
            con.execute("PRAGMA foreign_keys = ON")
            self._local.connection = con
            with self._write_lock:
                self._connections.append(con)
        return con

    @contextmanager
    def transaction(self):
        """Transaction d'écriture sérialisée ; annulée en bloc si une erreur survient."""
        with self._write_lock:
            con = self.connection
            if con.in_transaction:
                yield con
                return
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            con.execute("COMMIT")

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        return self.connection.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._write_lock:
            for con in self._connections:
                con.close()
            self._connections.clear()
            self._local = threading.local()
