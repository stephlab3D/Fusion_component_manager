"""Accès aux composants, catégories et journal. Aucun accès disque ici."""
from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import fields
from datetime import datetime

from database.connection import Database
from models.categories import DEFAULT_CATEGORIES
from models.component import Category, Component

_COLUMNS = [f.name for f in fields(Component) if f.name not in ("id", "category_label", "domain")]
_INSERT = f"INSERT INTO components ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' * len(_COLUMNS))})"
_SELECT = ("SELECT c.*, k.label AS category_label, k.domain AS domain "
           "FROM components c JOIN categories k ON k.id = c.category_id")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _component(row) -> Component:
    return Component(**dict(row))


class Repository:
    def __init__(self, db: Database):
        self.db = db
        with db.transaction() as con:
            if not con.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
                con.executemany("INSERT INTO categories (folder, label, domain) VALUES (?, ?, ?)",
                                DEFAULT_CATEGORIES)

    # --- catégories ---------------------------------------------------------
    def categories(self) -> list[Category]:
        return [Category(**dict(r)) for r in self.db.query(
            "SELECT k.*, COUNT(c.id) AS count FROM categories k "
            "LEFT JOIN components c ON c.category_id = k.id GROUP BY k.id ORDER BY k.folder")]

    def add_category(self, folder: str, label: str, domain: str) -> int:
        with self.db.transaction() as con:
            return con.execute("INSERT INTO categories (folder, label, domain) VALUES (?, ?, ?)",
                               (folder, label, domain)).lastrowid

    def update_category(self, category_id: int, folder: str, label: str, domain: str) -> None:
        with self.db.transaction() as con:
            con.execute("UPDATE categories SET folder = ?, label = ?, domain = ? WHERE id = ?",
                        (folder, label, domain, category_id))

    def delete_category(self, category_id: int) -> None:
        with self.db.transaction() as con:
            con.execute("DELETE FROM categories WHERE id = ?", (category_id,))

    def subcategories(self, category_id: int | None = None) -> list[str]:
        where, params = ("AND category_id = ?", (category_id,)) if category_id else ("", ())
        return [r[0] for r in self.db.query(
            f"SELECT DISTINCT subcategory FROM components WHERE subcategory <> '' {where} "
            "ORDER BY subcategory COLLATE NOCASE", params)]

    def manufacturers(self) -> list[str]:
        return [r[0] for r in self.db.query(
            "SELECT DISTINCT manufacturer FROM components WHERE manufacturer <> '' "
            "ORDER BY manufacturer COLLATE NOCASE")]

    # --- composants ---------------------------------------------------------
    def add_many(self, components: Iterable[Component]) -> list[int]:
        ids = []
        with self.db.transaction() as con:
            for item in components:
                item.uid = item.uid or str(uuid.uuid4())
                item.imported_at = item.imported_at or now()
                item.id = con.execute(_INSERT, [getattr(item, c) for c in _COLUMNS]).lastrowid
                ids.append(item.id)
        return ids

    def update(self, component_id: int, **values) -> None:
        self.update_many([(component_id, values)])

    def update_many(self, changes: Iterable[tuple[int, dict]]) -> None:
        with self.db.transaction() as con:
            for component_id, values in changes:
                unknown = values.keys() - set(_COLUMNS)
                if unknown:
                    raise ValueError(f"Champs inconnus : {unknown}")
                con.execute(f"UPDATE components SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?",
                            [*values.values(), component_id])

    def delete(self, ids: Iterable[int]) -> None:
        with self.db.transaction() as con:
            con.executemany("DELETE FROM components WHERE id = ?", [(i,) for i in ids])

    def get(self, component_id: int) -> Component | None:
        rows = self.db.query(f"{_SELECT} WHERE c.id = ?", (component_id,))
        return _component(rows[0]) if rows else None

    def get_many(self, ids: list[int]) -> list[Component]:
        """Composants dans l'ordre demandé."""
        found = {}
        for start in range(0, len(ids), 900):
            chunk = ids[start:start + 900]
            for row in self.db.query(f"{_SELECT} WHERE c.id IN ({','.join('?' * len(chunk))})", chunk):
                found[row["id"]] = _component(row)
        return [found[i] for i in ids if i in found]

    def by_path(self, path: str) -> Component | None:
        rows = self.db.query(f"{_SELECT} WHERE c.path = ?", (path,))
        return _component(rows[0]) if rows else None

    def by_hash(self, digest: str) -> Component | None:
        rows = self.db.query(f"{_SELECT} WHERE c.sha256 = ? ORDER BY c.id LIMIT 1", (digest,))
        return _component(rows[0]) if rows else None

    def select(self, where: str = "1", params=(), order: str = "c.name COLLATE NOCASE") -> list[Component]:
        return [_component(r) for r in self.db.query(f"{_SELECT} WHERE {where} ORDER BY {order}", params)]

    def select_ids(self, where: str = "1", params=(), order: str = "c.name COLLATE NOCASE") -> list[int]:
        return [r[0] for r in self.db.query(
            f"SELECT c.id FROM components c JOIN categories k ON k.id = c.category_id "
            f"WHERE {where} ORDER BY {order}", params)]

    def duplicates(self) -> list[list[Component]]:
        groups: dict[str, list[Component]] = {}
        for item in self.select("c.sha256 IN (SELECT sha256 FROM components WHERE sha256 <> '' "
                                "GROUP BY sha256 HAVING COUNT(*) > 1)", order="c.sha256, c.linked, c.id"):
            groups.setdefault(item.sha256, []).append(item)
        return list(groups.values())

    def stats(self) -> dict:
        row = self.db.query(
            "SELECT COUNT(*) total, COALESCE(SUM(k.domain = 'mecanique'), 0) mecanique, "
            "COALESCE(SUM(k.domain = 'electronique'), 0) electronique, "
            "COALESCE(SUM(c.format = 'STEP'), 0) step, COALESCE(SUM(c.format = 'F3D'), 0) f3d, "
            "COALESCE(SUM(c.size), 0) size, COALESCE(SUM(c.status = 'missing'), 0) missing, "
            "COALESCE(SUM(c.preview_state = 0 AND c.status = 'ok'), 0) pending, "
            "COALESCE(SUM(c.preview_state = 2), 0) failed, COALESCE(SUM(c.linked), 0) linked "
            "FROM components c JOIN categories k ON k.id = c.category_id")[0]
        stats = dict(row)
        stats["duplicates"] = self.db.query(
            "SELECT COALESCE(SUM(n - 1), 0) FROM (SELECT COUNT(*) n FROM components "
            "WHERE sha256 <> '' GROUP BY sha256 HAVING n > 1)")[0][0]
        return stats

    # --- métadonnées et fichiers volontairement retirés de l'index -----------
    def meta(self, key: str) -> str:
        rows = self.db.query("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0][0] if rows else ""

    def set_meta(self, key: str, value: str) -> None:
        with self.db.transaction() as con:
            con.execute("INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, value))

    def ignore(self, paths: Iterable[str]) -> None:
        with self.db.transaction() as con:
            con.executemany("INSERT OR IGNORE INTO ignored VALUES (?)", [(p,) for p in paths])

    def unignore(self, paths: Iterable[str]) -> None:
        with self.db.transaction() as con:
            con.executemany("DELETE FROM ignored WHERE path = ?", [(p,) for p in paths])

    def ignored(self) -> set[str]:
        return {r[0].lower() for r in self.db.query("SELECT path FROM ignored")}

    def urls(self) -> set[str]:
        """Pages d'origine des composants présents."""
        return {r[0] for r in self.db.query("SELECT DISTINCT url FROM components WHERE url <> ''")}

    # --- journal ------------------------------------------------------------
    def log(self, action: str, detail: str, level: str = "info") -> None:
        with self.db.transaction() as con:
            con.execute("INSERT INTO journal (at, action, detail, level) VALUES (?, ?, ?, ?)",
                        (now(), action, detail, level))

    def journal(self, limit: int = 500) -> list[dict]:
        return [dict(r) for r in self.db.query("SELECT * FROM journal ORDER BY id DESC LIMIT ?", (limit,))]
