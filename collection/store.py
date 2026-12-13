"""Informations propres à la collection, dans la base de la bibliothèque.

Les tables s'ajoutent sans toucher au schéma existant : une base complétée par la collection reste lisible
par la version 1.0.0 et par le complément Fusion.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass

from collection.verify import UNAVAILABLE, UNCHECKED
from database.connection import Database
from database.repository import now

_TABLES = """
CREATE TABLE IF NOT EXISTS collection (
    component_id INTEGER PRIMARY KEY REFERENCES components(id) ON DELETE CASCADE,
    family       TEXT NOT NULL,
    subfamily    TEXT NOT NULL DEFAULT '',
    material     TEXT NOT NULL DEFAULT '',
    size         TEXT NOT NULL DEFAULT '',
    expected     TEXT NOT NULL DEFAULT '[]',
    note         TEXT NOT NULL DEFAULT '',
    verification TEXT NOT NULL DEFAULT 'non_controle',
    finding      TEXT NOT NULL DEFAULT '',
    checked_at   TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS collection_family ON collection(family, subfamily);
CREATE TABLE IF NOT EXISTS collection_origin (
    source       TEXT NOT NULL,
    key          TEXT NOT NULL,
    component_id INTEGER REFERENCES components(id) ON DELETE SET NULL,
    PRIMARY KEY (source, key));
CREATE INDEX IF NOT EXISTS collection_origin_component ON collection_origin(component_id);
CREATE TABLE IF NOT EXISTS collection_missing (
    family       TEXT NOT NULL,
    subfamily    TEXT NOT NULL DEFAULT '',
    reference    TEXT NOT NULL,
    size         TEXT NOT NULL DEFAULT '',
    manufacturer TEXT NOT NULL DEFAULT '',
    format       TEXT NOT NULL DEFAULT '',
    source       TEXT NOT NULL,
    url          TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'indisponible',
    note         TEXT NOT NULL DEFAULT '',
    checked_at   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (family, subfamily, reference, source));
"""


@dataclass
class Entry:
    """Fiche de collection d'un composant."""
    component_id: int
    family: str
    subfamily: str = ""
    material: str = ""
    size: str = ""                           # dimensions nominales, telles qu'elles figurent dans le nom
    expected: str = "[]"
    note: str = ""                           # remarque de la source
    verification: str = UNCHECKED
    finding: str = ""                        # résultat du contrôle
    checked_at: str = ""

    @property
    def wanted_sizes(self) -> list:
        return json.loads(self.expected)


@dataclass
class Missing:
    family: str
    subfamily: str
    reference: str
    source: str
    url: str = ""
    size: str = ""
    manufacturer: str = ""
    format: str = ""
    status: str = UNAVAILABLE
    note: str = ""
    checked_at: str = ""


_ENTRY = tuple(Entry.__dataclass_fields__)
_MISSING = tuple(Missing.__dataclass_fields__)


class CollectionStore:
    """`families` : familles de la collection consultée. Les origines, elles, sont communes à toutes."""
    def __init__(self, db: Database, families: Iterable[str]):
        self.db = db
        self._within = f"family IN ({', '.join(f"'{f}'" for f in families)})"
        self.create_tables()

    def create_tables(self) -> None:
        """Sans effet si les tables existent. À rappeler après la restauration d'une sauvegarde plus ancienne."""
        db = self.db
        if not db.query("SELECT 1 FROM sqlite_master WHERE name = 'collection_missing'"):
            with db.transaction() as con:
                for statement in filter(str.strip, _TABLES.split(";")):
                    con.execute(statement)

    # --- pièces -------------------------------------------------------------
    def add(self, entries: Iterable[Entry], origins: Iterable[tuple[str, str, int]] = ()) -> None:
        with self.db.transaction() as con:
            con.executemany(f"INSERT OR IGNORE INTO collection ({', '.join(_ENTRY)}) VALUES ({', '.join('?' * len(_ENTRY))})",
                            [[getattr(e, c) for c in _ENTRY] for e in entries])
            con.executemany("INSERT OR REPLACE INTO collection_origin VALUES (?, ?, ?)", list(origins))

    def entries(self) -> dict[int, Entry]:
        return {r["component_id"]: Entry(**dict(r)) for r in self.db.query(f"SELECT * FROM collection WHERE {self._within}")}

    def entry(self, component_id: int) -> Entry | None:
        """Fiche d'un composant, quelle que soit sa collection."""
        rows = self.db.query("SELECT * FROM collection WHERE component_id = ?", (component_id,))
        return Entry(**dict(rows[0])) if rows else None

    def classified(self) -> set[int]:
        """Composants déjà inscrits dans une collection, celle-ci ou une autre."""
        return {r[0] for r in self.db.query("SELECT component_id FROM collection")}

    def origins(self) -> set[tuple[str, str]]:
        """Pièces déjà traitées. Une pièce que l'utilisateur a retirée y reste : elle ne revient pas toute seule."""
        return {(r[0], r[1]) for r in self.db.query("SELECT source, key FROM collection_origin")}

    def record_checks(self, checks: Iterable[tuple[int, str, str]]) -> None:
        with self.db.transaction() as con:
            con.executemany("UPDATE collection SET verification = ?, finding = ?, checked_at = ? WHERE component_id = ?",
                            [(state, finding, now(), i) for i, state, finding in checks])

    def classify(self, ids: Iterable[int], family: str, subfamily: str) -> None:
        with self.db.transaction() as con:
            con.executemany("UPDATE collection SET family = ?, subfamily = ? WHERE component_id = ?",
                            [(family, subfamily, i) for i in ids])

    def to_check(self, family: str) -> list[int]:
        return [r[0] for r in self.db.query(
            "SELECT component_id FROM collection WHERE checked_at = '' AND family = ? ORDER BY component_id", (family,))]

    # --- références indisponibles -------------------------------------------
    def missing(self) -> list[Missing]:
        return [Missing(**dict(r)) for r in self.db.query(
            f"SELECT * FROM collection_missing WHERE {self._within} ORDER BY family, subfamily, reference, source")]

    def add_missing(self, items: Iterable[Missing]) -> None:
        with self.db.transaction() as con:
            for item in items:
                item.checked_at = now()
                con.execute(f"INSERT OR REPLACE INTO collection_missing ({', '.join(_MISSING)}) "
                            f"VALUES ({', '.join('?' * len(_MISSING))})", [getattr(item, c) for c in _MISSING])

    def clear_missing(self) -> None:
        with self.db.transaction() as con:
            con.execute(f"DELETE FROM collection_missing WHERE {self._within}")

    # --- bilan --------------------------------------------------------------
    def summary(self) -> list[dict]:
        """Une ligne par famille et sous-famille."""
        return [dict(r) for r in self.db.query(
            "SELECT m.family, m.subfamily, COUNT(*) total, SUM(c.format = 'STEP') step, SUM(c.format = 'F3D') f3d, "
            "SUM(c.format = 'STL') stl, SUM(m.verification = 'verifie') verifie, "
            "SUM(m.verification = 'non_controle') non_controle, SUM(m.verification = 'manuel') manuel, SUM(c.size) size "
            f"FROM collection m JOIN components c ON c.id = m.component_id WHERE m.{self._within} GROUP BY m.family, m.subfamily "
            "ORDER BY m.family, m.subfamily")]
