"""Bibliothèque locale : fichiers, catégories et base gardés cohérents."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from collection.domain import sub_label
from collection.domains import domain_of
from config.paths import LibraryPaths
from database import backup as db_backup
from database.connection import Database
from database.repository import Repository
from models.categories import FALLBACK_FOLDER, OTHER
from models.component import (FORMAT_LABELS, PREVIEW_PENDING, STATUS_MISSING, STATUS_OK, SUPPORTED_FORMATS,
                              Category, Component)
from services import files
from services.classifier import classify
from services.context import Cancelled, JobContext
from services.search import SearchIndex
from services.text import fold

log = logging.getLogger(__name__)


class LibraryError(RuntimeError):
    """Erreur présentable telle quelle à l'utilisateur."""


@dataclass
class Report:
    added: list[int] = field(default_factory=list)
    updated: int = 0
    duplicates: list[tuple[str, str]] = field(default_factory=list)   # (fichier, composant existant)
    missing: int = 0
    restored: int = 0
    relocated: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False


class Library:
    def __init__(self, root: Path):
        self.paths = LibraryPaths(Path(os.path.abspath(root)))
        self.paths.create()
        self.db = Database(self.paths.database)
        self.repo = Repository(self.db)
        self.index = SearchIndex()
        self._follow_moved_root()
        for category in self.repo.categories():
            (self.root / category.folder).mkdir(exist_ok=True)

    @property
    def root(self) -> Path:
        return self.paths.root

    def close(self) -> None:
        self.db.close()

    def load_index(self) -> None:
        self.index.rebuild(self.repo.select())

    def refresh(self, ids: list[int]) -> None:
        self.index.upsert(self.repo.get_many(ids))

    def _follow_moved_root(self) -> None:
        """Si le dossier de la bibliothèque a été déplacé, les chemins internes suivent."""
        old, new = self.repo.meta("root"), str(self.root)
        if old and os.path.normcase(old) != os.path.normcase(new):
            with self.db.transaction() as con:
                con.execute("UPDATE components SET path = ? || substr(path, ?) WHERE linked = 0 "
                            "AND lower(substr(path, 1, ?)) = lower(?)",
                            (new, len(old) + 1, len(old) + 1, old + os.sep))
            self.repo.log("bibliothèque", f"Dossier déplacé : {old} → {new}")
        if old != new:
            self.repo.set_meta("root", new)

    def is_inside(self, path: Path) -> bool:
        return os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(self.root) + os.sep)

    # --- catégories ---------------------------------------------------------
    def category(self, category_id: int) -> Category:
        found = next((c for c in self.repo.categories() if c.id == category_id), None)
        if not found:
            raise LibraryError("Catégorie introuvable")
        return found

    def category_by_folder(self, folder: str) -> Category:
        categories = {c.folder.lower(): c for c in self.repo.categories()}
        return categories.get(folder.lower()) or categories[FALLBACK_FOLDER.lower()]

    def _check_label(self, label: str, category_id: int | None = None) -> str:
        label = label.strip()
        if not label:
            raise LibraryError("Le nom de la catégorie est vide")
        if any(c.label.lower() == label.lower() and c.id != category_id for c in self.repo.categories()):
            raise LibraryError(f"La catégorie « {label} » existe déjà")
        return label

    def create_category(self, label: str, domain: str = OTHER) -> int:
        label = self._check_label(label)
        slug = files.safe_name("_".join(fold(label).upper().split()))
        numbers = [int(c.folder[:2]) for c in self.repo.categories() if c.folder[:2].isdigit()]
        folder = f"{max(numbers, default=0) + 1:02d}_{slug}"
        category_id = self.repo.add_category(folder, label, domain)
        (self.root / folder).mkdir(exist_ok=True)
        self.repo.log("catégorie", f"Création : {label}")
        return category_id

    def update_category(self, category_id: int, label: str, domain: str) -> None:
        """Change le libellé et le domaine ; le dossier garde son nom pour ne casser aucun chemin."""
        category = self.category(category_id)
        label = self._check_label(label, category_id)
        self.repo.update_category(category_id, category.folder, label, domain)
        self.refresh(self.repo.select_ids("c.category_id = ?", (category_id,)))
        self.repo.log("catégorie", f"Modification : {category.label} → {label}")

    def delete_category(self, category_id: int) -> None:
        category = self.category(category_id)
        if category.count:
            raise LibraryError(f"« {category.label} » contient {category.count} composant(s) : déplace-les d'abord")
        if category.folder.lower() == FALLBACK_FOLDER.lower():
            raise LibraryError("Cette catégorie reçoit les composants non classés et ne peut pas être supprimée")
        folder = self.root / category.folder
        if folder.exists():
            if any(folder.iterdir()):
                raise LibraryError("Le dossier de la catégorie n'est pas vide sur le disque")
            folder.rmdir()
        self.repo.delete_category(category_id)
        self.repo.log("catégorie", f"Suppression : {category.label}")

    # --- import -------------------------------------------------------------
    def describe(self, path: Path, digest: str, linked: bool, category_id: int | None = None,
                 base: Path | None = None, **extra) -> Component:
        """Prépare une fiche à partir du fichier. `base` : racine dont les sous-dossiers ont un sens."""
        stat = path.stat()
        parents: tuple[str, ...] = ()
        if base:
            parents = tuple(p.name for p in path.relative_to(base.parent).parents if p.name)
        guess = classify(path.name, parents)
        if not linked and self.is_inside(path):
            # Fichier rangé à la main dans la bibliothèque : son dossier fait foi.
            parts = path.relative_to(self.root).parts
            known = {c.folder.lower(): c.id for c in self.repo.categories()}
            domain = domain_of(parts[1]) if len(parts) > 2 else None
            if domain and parts[0] == domain.root_name:
                category_id = category_id or self.category_by_folder(domain.category(parts[1])).id
                parts = (parts[0], *map(sub_label, parts[2:-1]), parts[-1])
            elif len(parts) > 1 and parts[0].lower() in known:
                category_id = category_id or known[parts[0].lower()]
            guess.subcategory = "/".join(parts[1:-1])
        values = dict(name=path.stem, path=str(path), format=FORMAT_LABELS[path.suffix.lower()],
                      category_id=category_id or self.category_by_folder(guess.folder).id,
                      reference=guess.reference, manufacturer=guess.manufacturer, subcategory=guess.subcategory,
                      diameter=guess.diameter, length=guess.length, linked=int(linked),
                      size=stat.st_size, mtime=stat.st_mtime, sha256=digest, keywords=" ".join(reversed(parents)))
        values.update({k: v for k, v in extra.items() if v})
        return Component(**values)

    def import_files(self, sources: list[Path], ctx: JobContext | None = None, category_id: int | None = None,
                     folder: Path | None = None, **extra) -> Report:
        """Copie des fichiers dans la bibliothèque, ou dans `folder`. Les originaux ne sont jamais touchés."""
        ctx = ctx or JobContext()
        report, queue = Report(), []
        try:
            for source in sources:
                if source.is_dir():
                    queue += [(f, source) for f in files.walk_cad_files(source, ctx)]
                else:
                    queue.append((source, None))
            for done, (source, base) in enumerate(queue):
                ctx.check()
                ctx.progress(done, len(queue), source.name)
                try:
                    self._import_one(source, base, category_id, report, extra, folder)
                except (OSError, ValueError, LibraryError) as exc:
                    log.warning("Import impossible : %s (%s)", source, exc)
                    report.errors.append((str(source), str(exc)))
        except Cancelled:
            report.cancelled = True
        self.refresh(report.added)
        self.repo.log("import", f"{len(report.added)} ajouté(s), {len(report.duplicates)} doublon(s), "
                                f"{len(report.errors)} erreur(s)" + (" — interrompu" if report.cancelled else ""),
                      "warning" if report.errors else "info")
        return report

    def _import_one(self, source: Path, base: Path | None, category_id, report: Report, extra: dict,
                    folder: Path | None) -> None:
        if source.suffix.lower() not in SUPPORTED_FORMATS:
            raise LibraryError(f"Format non pris en charge : {source.suffix or 'sans extension'}")
        if source.stat().st_size == 0:
            raise LibraryError("Fichier vide")
        digest = files.sha256(source)
        if existing := self.repo.by_hash(digest):
            report.duplicates.append((str(source), existing.name))
            return
        draft = self.describe(source, digest, True, category_id, base, **{"source": str(source), **extra})
        if folder is None:
            folder = self.root / self.category(draft.category_id).folder
            if base and draft.subcategory:
                folder /= files.safe_name(draft.subcategory)
        target = files.copy_verified(source, folder, digest)
        draft.path, draft.name, draft.linked = str(target), target.stem, 0
        try:
            report.added += self.repo.add_many([draft])
        except Exception:
            target.unlink(missing_ok=True)   # notre copie, pas l'original
            raise

    # --- modifications ------------------------------------------------------
    def edit(self, component_id: int, **values) -> None:
        self.repo.update(component_id, **values)
        self.refresh([component_id])

    def move(self, ids: list[int], category_id: int, subcategory: str = "", folder: Path | None = None) -> None:
        """Change de catégorie ; déplace le fichier, dans `folder` s'il est donné, s'il appartient à la bibliothèque."""
        category = self.category(category_id)
        if folder is None:
            folder = self.root / category.folder
            if subcategory:
                folder /= files.safe_name(subcategory)
        for item in self.repo.get_many(ids):
            changes = {"category_id": category_id, "subcategory": subcategory}
            target = None
            if not item.linked and item.file.exists() and os.path.normcase(folder) != os.path.normcase(item.file.parent):
                target = files.move_file(item.file, folder / item.file.name)
                changes["path"] = str(target)
            self._update_or_undo(item, changes, target)
        self.refresh(ids)
        self.repo.log("déplacement", f"{len(ids)} composant(s) → {category.label}")

    def _update_or_undo(self, item: Component, changes: dict, target: Path | None) -> None:
        """Si la base refuse la modification, le fichier revient à sa place."""
        try:
            self.repo.update(item.id, **changes)
        except Exception:
            if target:
                files.move_file(target, item.file)
            raise

    def rename(self, component_id: int, name: str) -> None:
        """Renomme la fiche, et le fichier s'il appartient à la bibliothèque (extension conservée)."""
        item = self.repo.get(component_id)
        if not item:
            raise LibraryError("Composant introuvable")
        try:
            name = files.safe_name(name)
        except ValueError as exc:
            raise LibraryError(str(exc)) from exc
        changes, target = {"name": name}, None
        if not item.linked and item.file.exists():
            wanted = item.file.with_name(name + item.file.suffix)
            if wanted != item.file:
                if wanted.exists() and os.path.normcase(wanted) != os.path.normcase(item.file):
                    raise LibraryError(f"Un fichier « {wanted.name} » existe déjà dans ce dossier")
                target = files.move_file(item.file, wanted)
                changes["path"] = str(target)
        self._update_or_undo(item, changes, target)
        self.refresh([component_id])
        self.repo.log("renommage", f"{item.name} → {name}")

    def remove(self, ids: list[int]) -> Report:
        """Fichiers de la bibliothèque → corbeille Windows ; fichiers indexés sur place → fiche seule retirée."""
        report, removed, ignored = Report(), [], []
        for item in self.repo.get_many(ids):
            try:
                if item.linked:
                    ignored.append(item.path)
                elif item.file.exists():
                    files.to_trash(item.file)
            except OSError as exc:
                report.errors.append((item.path, str(exc)))
                continue
            removed.append(item)
        self.repo.ignore(ignored)
        self.repo.delete([i.id for i in removed])
        self.index.remove([i.id for i in removed])
        for item in removed:
            (self.paths.thumbnails / f"{item.uid}.png").unlink(missing_ok=True)
            (self.paths.cache / f"{item.uid}.npz").unlink(missing_ok=True)
            self.repo.log("suppression", item.path)
        report.updated = len(removed)
        return report

    def forget_folders(self, folders: list[Path], still_watched: list[Path]) -> None:
        """Retire les fiches des fichiers indexés sur place qui ne sont plus dans aucun dossier surveillé."""
        under = lambda path, roots: any(Path(path).is_relative_to(r) for r in roots)
        ids = [c.id for c in self.repo.select("c.linked = 1")
               if under(c.path, folders) and not under(c.path, still_watched)]
        self.repo.delete(ids)
        self.index.remove(ids)
        self.repo.log("dossier", f"Surveillance arrêtée : {', '.join(map(str, folders))} ({len(ids)} fiche(s) retirée(s))")

    def relink(self, component_id: int, path: Path) -> None:
        """Rattache une fiche dont le fichier a disparu à son nouvel emplacement."""
        if path.suffix.lower() not in SUPPORTED_FORMATS:
            raise LibraryError("Format non pris en charge")
        existing = self.repo.by_path(str(path))
        if existing and existing.id != component_id:
            raise LibraryError(f"Ce fichier est déjà associé à « {existing.name} »")
        stat = path.stat()
        self.repo.update(component_id, path=str(path), linked=int(not self.is_inside(path)), size=stat.st_size,
                         mtime=stat.st_mtime, sha256=files.sha256(path), status=STATUS_OK,
                         format=FORMAT_LABELS[path.suffix.lower()], preview_state=PREVIEW_PENDING)
        self.refresh([component_id])
        self.repo.log("rattachement", str(path))

    # --- scan ---------------------------------------------------------------
    def scan(self, watched: list[Path] = (), ctx: JobContext | None = None) -> Report:
        """Synchronise la base avec le disque : nouveaux, modifiés, disparus, déplacés."""
        ctx = ctx or JobContext()
        report = Report()
        changes: list[tuple[int, dict]] = []
        try:
            self._scan(watched, ctx, report, changes)
        except Cancelled:
            report.cancelled = True
        self.repo.update_many(changes)
        self.refresh(report.added + [i for i, _ in changes])
        self.repo.log("scan", f"{len(report.added)} nouveau(x), {report.updated} modifié(s), {report.relocated} déplacé(s), "
                              f"{report.missing} manquant(s), {report.restored} retrouvé(s), {len(report.errors)} erreur(s)"
                              + (" — interrompu" if report.cancelled else ""),
                      "warning" if report.errors or report.missing else "info")
        return report

    def _list_files(self, watched, ctx: JobContext, report: Report) -> dict[str, tuple[Path, Path | None]]:
        found: dict[str, tuple[Path, Path | None]] = {}
        for root in [self.root, *map(Path, watched)]:
            if not root.is_dir():
                report.errors.append((str(root), "Dossier inaccessible"))
                continue
            own = root == self.root
            for path in files.walk_cad_files(root, ctx, skip=() if own else (self.root,)):
                found.setdefault(str(path).lower(), (path, None if own else root))
                if len(found) % 500 == 0:
                    ctx.progress(0, 0, f"{len(found)} fichiers trouvés…")
        return found

    def _scan(self, watched, ctx: JobContext, report: Report, changes: list[tuple[int, dict]]) -> None:
        ctx.progress(0, 0, "Lecture des dossiers…")
        known = {c.path.lower(): c for c in self.repo.select()}
        found = self._list_files(watched, ctx, report)
        ignored = self.repo.ignored()

        new = []
        for key, (path, base) in found.items():
            item = known.get(key)
            if item is None:
                if key not in ignored:
                    new.append((path, base))
                continue
            stat = path.stat()
            if item.size != stat.st_size or abs(item.mtime - stat.st_mtime) > 2:
                changes.append((item.id, dict(size=stat.st_size, mtime=stat.st_mtime, status=STATUS_OK,
                                              sha256=files.sha256(path, ctx), preview_state=PREVIEW_PENDING)))
                report.updated += 1
            elif item.status == STATUS_MISSING:
                changes.append((item.id, dict(status=STATUS_OK)))
                report.restored += 1
        lost: dict[str, list[Component]] = {}
        for key, item in known.items():
            if key not in found and not item.file.exists():
                lost.setdefault(item.sha256, []).append(item)

        batch: list[Component] = []
        try:
            for done, (path, base) in enumerate(new):
                ctx.check()
                ctx.progress(done, len(new), path.name)
                try:
                    if path.stat().st_size == 0:
                        raise LibraryError("Fichier vide")
                    digest = files.sha256(path, ctx)
                    if lost.get(digest):     # même contenu ailleurs : le fichier a été déplacé
                        item = lost[digest].pop()
                        name = path.stem if item.name == item.file.stem else item.name
                        changes.append((item.id, dict(path=str(path), name=name, linked=int(base is not None),
                                                      status=STATUS_OK, mtime=path.stat().st_mtime)))
                        report.relocated += 1
                    else:
                        batch.append(self.describe(path, digest, base is not None, base=base))
                except (OSError, LibraryError) as exc:
                    report.errors.append((str(path), str(exc)))
                if len(batch) >= 200:
                    report.added += self.repo.add_many(batch)
                    batch.clear()
        finally:
            report.added += self.repo.add_many(batch)
        for item in (i for group in lost.values() for i in group if i.status != STATUS_MISSING):
            changes.append((item.id, dict(status=STATUS_MISSING)))
            report.missing += 1

    # --- sauvegardes --------------------------------------------------------
    def backup(self, keep: int = 15, tag: str = "auto") -> Path:
        target = db_backup.backup(self.paths.database, self.paths.backups, keep, tag)
        self.repo.log("sauvegarde", target.name)
        return target

    def restore(self, source: Path) -> None:
        """Les miniatures absentes après restauration seront régénérées au prochain passage."""
        self.db.close()
        db_backup.restore(source, self.paths.database, self.paths.backups)
        self.repo.log("restauration", source.name)
        self.load_index()
