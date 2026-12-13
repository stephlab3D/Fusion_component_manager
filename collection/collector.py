"""Constitution de la collection : récupération, contrôle et inventaire.

Tout passe par les services de la bibliothèque : mêmes fiches, mêmes miniatures, même recherche de doublons.
Une collecte interrompue reprend où elle s'était arrêtée.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path

from collection.candidate import Candidate
from collection.sources import SOURCES
from collection.store import CollectionStore, Entry, Missing
from collection.tree import FAMILIES, ROOT_NAME, sub_label, subfolders
from collection.unavailable import unavailable
from collection.verify import MANUAL, UNCHECKED, VERIFIED, check
from database.repository import now
from models.component import FORMAT_LABELS, Component
from online.downloads import check_content
from online.http import OnlineError, open_url
from services import files
from services.context import Cancelled, JobContext
from services.conversion import ConversionPool
from services.library import Library
from services.previews import build_previews

log = logging.getLogger(__name__)

STEPS = (("Roulements", ("01_ROULEMENTS",)), ("Guidages linéaires", ("02_GUIDAGES_LINEAIRES",)),
         ("Vis et fixations", ("03_VIS_ET_FIXATIONS",)),
         ("Transmissions", ("05_ENGRENAGES", "06_POULIES_ET_COURROIES", "07_VIS_A_BILLES_ET_TRANSMISSION")),
         ("Moteurs et réducteurs", ("08_MOTEURS", "09_REDUCTEURS")),
         ("Autres familles", ("04_ARBRES_ET_AXES", "10_PROFILES_ET_STRUCTURES", "11_RESSORTS", "12_JOINTS_ET_ETANCHEITE",
                              "13_CHARNIERES_ET_FERMETURES", "14_PNEUMATIQUE", "15_HYDRAULIQUE", "16_ROBOTIQUE",
                              "17_OUTILLAGE_ET_MACHINE", "18_COMPOSANTS_DIVERS")))
_WORKERS, _BATCH, _ATTEMPTS = 4, 100, 3
_CATALOG_HOURS = 24


@dataclass
class StepReport:
    label: str
    found: int = 0                           # pièces proposées par les sources
    rejected: int = 0                        # modèles faux ou sans forme, écartés avant téléchargement
    known: int = 0                           # déjà traitées lors d'une collecte précédente
    downloaded: int = 0
    referenced: int = 0                      # fichier identique déjà dans la bibliothèque : fiche reprise, pas de copie
    states: Counter = field(default_factory=Counter)
    errors: list[tuple[str, str]] = field(default_factory=list)

    def __str__(self) -> str:
        return (f"{self.label} : {self.found} trouvés, {self.rejected} écartés, {self.downloaded} téléchargés, {self.referenced} déjà présents, "
                f"{self.states[VERIFIED]} vérifiés, {self.states[UNCHECKED]} sans cote à comparer, "
                f"{self.states[MANUAL]} à vérifier à la main, {len(self.errors)} échecs")


def unique_names(candidates: list[Candidate]) -> dict[tuple[str, str], str]:
    """Nom de fichier de chaque pièce. Deux modèles différents de la même référence : le second prend « _V2 »."""
    used, names = set(), {}
    for item in candidates:
        stem, extension = os.path.splitext(item.filename)
        name, number = f"{stem}{extension}", 2
        while (item.family, item.subfamily, name.lower()) in used:
            name, number = f"{stem}_V{number}{extension}", number + 1
        used.add((item.family, item.subfamily, name.lower()))
        names[item.source, item.key] = name
    return names


class Collector:
    def __init__(self, library: Library, pool: ConversionPool, sources: dict[str, Callable] | None = None):
        self.library, self.pool = library, pool
        self.sources = sources or SOURCES
        self.store = CollectionStore(library.db)
        self.root = library.root / ROOT_NAME

    def create_folders(self) -> None:
        for family in FAMILIES:
            for folder in subfolders(family):
                (self.root / family / folder).mkdir(parents=True, exist_ok=True)

    # --- catalogue ----------------------------------------------------------
    def catalog(self, ctx: JobContext, refresh: bool = False) -> tuple[list[Candidate], list[tuple[str, str]]]:
        """Pièces proposées par les sources, gardées un jour pour ne pas les réinterroger sans raison."""
        cache = self.library.paths.downloads / "collection.json"
        if not refresh and cache.exists() and time.time() - cache.stat().st_mtime < _CATALOG_HOURS * 3600:
            try:
                return [Candidate(**c) for c in json.loads(cache.read_text("utf-8"))], []
            except (ValueError, TypeError):
                log.warning("Catalogue de collection illisible, relecture des sources")
        candidates, errors = [], []
        for label, fetch in self.sources.items():
            try:
                candidates += fetch(ctx)
            except (OnlineError, OSError, ValueError, KeyError) as exc:   # une source en panne n'arrête pas les autres
                log.warning("Source indisponible : %s", label, exc_info=True)
                errors.append((label, str(exc)))
        if not errors:
            cache.write_text(json.dumps([asdict(c) for c in candidates], ensure_ascii=False), "utf-8")
        return candidates, errors

    # --- collecte -----------------------------------------------------------
    def run(self, ctx: JobContext | None = None, steps=STEPS, refresh: bool = False,
            on_step: Callable[[StepReport], None] = lambda r: None, on_batch=lambda ids: None) -> list[StepReport]:
        ctx = ctx or JobContext()
        self.create_folders()
        reports: list[StepReport] = []
        try:
            candidates, errors = self.catalog(ctx, refresh)
            names = unique_names([c for c in candidates if not c.rejected])
            self.library.repo.set_meta("collection_rejected", json.dumps(sorted(Counter(
                (c.family, c.subfamily, c.source, c.rejected) for c in candidates if c.rejected).items()), ensure_ascii=False))
            for label, families in steps:
                report = StepReport(label, errors=list(errors))
                reports.append(report)
                errors = []
                proposed = [c for c in candidates if c.family in families]
                report.found, report.rejected = len(proposed), sum(bool(c.rejected) for c in proposed)
                self._collect([c for c in proposed if not c.rejected], names, report, ctx, on_batch)
                self.adopt()
                for family in families:
                    report.states += self.verify(ctx, self.store.to_check(family), on_batch)
                self.library.repo.log("collection", str(report), "warning" if report.errors else "info")
                on_step(report)
            self.update_missing()
        except Cancelled:
            self.library.repo.log("collection", "Collecte interrompue, elle reprendra où elle s'est arrêtée")
        return reports

    def _collect(self, candidates: list[Candidate], names: dict, report: StepReport, ctx: JobContext, on_batch) -> None:
        done = self.store.origins()
        queue = [c for c in candidates if (c.source, c.key) not in done]
        report.known = len(candidates) - len(queue)
        finished, total, ready = 0, len(queue), []
        with ThreadPoolExecutor(_WORKERS, "collection") as pool:
            waiting = {}
            try:
                while queue or waiting:
                    while queue and len(waiting) < _WORKERS * 2:
                        item = queue.pop(0)
                        waiting[pool.submit(self._obtain, item, names[item.source, item.key], ctx)] = item
                    for future in wait(waiting, return_when=FIRST_COMPLETED).done:
                        item = waiting.pop(future)
                        finished += 1
                        ctx.progress(finished, total, f"{report.label} : {item.reference}")
                        try:
                            ready.append((item, *future.result()))
                        except (OnlineError, OSError, ValueError) as exc:
                            log.warning("Collection : %s (%s)", item.key, exc)
                            report.errors.append((f"{item.source} : {item.key}", str(exc)))
                    if len(ready) >= _BATCH:
                        on_batch(self._record(ready, report))
                        ready = []
                    ctx.check()
            finally:                         # même interrompue, la collecte garde ce qui est arrivé
                for future in waiting:
                    future.cancel()
                on_batch(self._record(ready, report))

    def _obtain(self, item: Candidate, name: str, ctx: JobContext) -> tuple[str, Path | None, int]:
        """(empreinte, fichier rangé ou None si le contenu existe déjà, composant existant)."""
        ctx.check()
        if item.sha256 and (existing := self.library.repo.by_hash(item.sha256)):
            return item.sha256, None, existing.id
        folder = self.root / item.family / item.subfamily
        target = folder / name
        if target.exists() and (digest := self._expected_content(item, target)):
            return digest, target, 0         # arrivé juste avant une interruption
        partial = self.library.paths.downloads / f"{hashlib.sha1(f'{item.source}/{item.key}'.encode()).hexdigest()}.part"
        try:
            digest = self._download(item, partial, ctx)
            if existing := self.library.repo.by_hash(digest):
                return digest, None, existing.id
            if target.exists() and files.sha256(target) == digest:
                return digest, target, 0     # source sans empreinte : le fichier était déjà arrivé
            return digest, files.move_file(partial, target), 0
        finally:
            partial.unlink(missing_ok=True)

    def _download(self, item: Candidate, partial: Path, ctx: JobContext) -> str:
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                with open_url(item.url, {"Accept-Encoding": "identity"}) as response, partial.open("wb") as output:
                    while chunk := response.read(256 * 1024):
                        ctx.check()
                        output.write(chunk)
                break
            except (OnlineError, OSError) as exc:
                if attempt == _ATTEMPTS or getattr(exc, "code", 0) in (401, 403, 404):
                    raise
                if ctx.cancel_event.wait(60 if getattr(exc, "code", 0) == 429 else 3 * attempt):
                    raise Cancelled from exc
        size = partial.stat().st_size
        if item.size and size != item.size:
            raise OnlineError(f"Taille reçue {size}, annoncée {item.size}")
        check_content(partial, item.format)
        if (item.sha256 or item.git_sha) and not self._expected_content(item, partial):
            raise OnlineError("Empreinte différente de celle annoncée par la source")
        return files.sha256(partial)

    @staticmethod
    def _expected_content(item: Candidate, path: Path) -> str:
        """Empreinte du fichier s'il est exactement celui que la source annonce, sinon vide."""
        digest = files.sha256(path)
        if item.sha256:
            return digest if digest == item.sha256 else ""
        blob = hashlib.sha1(b"blob %d\0" % path.stat().st_size)
        blob.update(path.read_bytes())
        return digest if blob.hexdigest() == item.git_sha else ""

    def _record(self, ready: list, report: StepReport) -> list[int]:
        """Crée les fiches d'un lot de fichiers rangés."""
        repo, entries, origins, added = self.library.repo, [], [], []
        for item, digest, path, existing in ready:
            if path:
                # Le contrôle de doublon a été fait en parallèle : deux fichiers identiques ont pu arriver ensemble.
                twin = repo.by_hash(digest)
                if twin and os.path.normcase(twin.path) != os.path.normcase(path):
                    path.unlink()            # notre copie à peine téléchargée, l'autre exemplaire reste
                    path, existing = None, twin.id
            if path:
                component_id = self._component(item, digest, path)
                added.append(component_id)
                report.downloaded += 1
            else:
                component_id = existing
                report.referenced += 1
            note = item.note if path else f"Fichier déjà présent dans la bibliothèque, non copié. {item.note}".strip()
            entries.append(Entry(component_id, item.family, item.subfamily, item.material, item.dimensions,
                                 json.dumps(item.expected), note))
            origins.append((item.source, item.key, component_id))
        self.store.add(entries, origins)
        self.library.refresh(added)
        return added

    def _component(self, item: Candidate, digest: str, path: Path) -> int:
        values = dict(reference=item.reference, manufacturer=item.manufacturer, description=item.title, source=item.source,
                      url=item.page_url, license=item.license, keywords=" ".join(
                          filter(None, (sub_label(item.subfamily), item.dimensions.replace("_", " "), item.material, item.keywords))))
        known = self.library.repo.by_path(str(path))
        if known:                            # l'application ouverte a indexé le fichier avant nous
            self.library.repo.update(known.id, **values)
            return known.id
        draft = self.library.describe(path, digest, False, **values)
        draft.manufacturer, draft.reference = item.manufacturer, item.reference   # jamais de fabricant deviné
        draft.subcategory, draft.diameter, draft.length = sub_label(item.subfamily), None, None
        return self.library.repo.add_many([draft])[0]

    # --- ajouts manuels -----------------------------------------------------
    def adopt(self) -> int:
        """Inscrit les fichiers rangés à la main dans l'arborescence et déjà connus de la bibliothèque."""
        prefix = str(self.root) + os.sep
        known, entries = self.store.entries(), []
        for item in self.library.repo.select("lower(substr(c.path, 1, ?)) = lower(?)", (len(prefix), prefix)):
            if item.id in known:
                continue
            family, *rest = Path(item.path).relative_to(self.root).parts[:-1] or ("",)
            if family in FAMILIES:
                entries.append(Entry(item.id, family, rest[0] if rest else "", note="Ajouté à la main."))
        self.store.add(entries)
        return len(entries)

    def add_files(self, sources: list[Path], family: str, subfamily: str, ctx: JobContext | None = None):
        """Copie des fichiers de l'utilisateur dans un dossier de la collection. Les originaux ne bougent pas."""
        category = self.library.category_by_folder(FAMILIES[family][1])
        report = self.library.import_files(sources, ctx, category.id, folder=self.root / family / subfamily,
                                           subcategory=sub_label(subfamily))
        self.adopt()
        return report

    def reclassify(self, ids: list[int], family: str, subfamily: str) -> None:
        """Change de famille ; le fichier suit s'il appartient à la bibliothèque."""
        self.library.move(ids, self.library.category_by_folder(FAMILIES[family][1]).id, sub_label(subfamily),
                          self.root / family / subfamily)
        self.store.classify(ids, family, subfamily)

    # --- contrôle -----------------------------------------------------------
    def verify(self, ctx: JobContext, ids: list[int] | None = None, on_batch=lambda ids: None) -> Counter:
        """Relit chaque fichier et compare ses cotes à la référence."""
        ids = list(self.store.entries()) if ids is None else ids
        entries, states, checks = self.store.entries(), Counter(), []

        def measured(item: Component, result: dict) -> None:
            state, finding = check(result, entries[item.id].wanted_sizes)
            if FORMAT_LABELS[item.extension] == "STL" and state != MANUAL:
                finding += " Maillage STL, pas un modèle STEP."
            states[state] += 1
            checks.append((item.id, state, finding))
            if len(checks) >= 50:
                self.store.record_checks(checks)
                checks.clear()

        gone = [i for i in self.library.repo.get_many(ids) if not i.file.is_file() or not i.file.stat().st_size]
        checks += [(i.id, MANUAL, "Fichier absent ou vide sur le disque.") for i in gone]
        states[MANUAL] += len(gone)
        lost = {i.id for i in gone}
        try:
            build_previews(self.library, self.pool, ctx, [i for i in ids if i not in lost], on_batch, measured)
        finally:
            self.store.record_checks(checks)
        ctx.check()
        return states

    # --- références indisponibles -------------------------------------------
    def present(self) -> list[tuple[Entry, Component]]:
        entries = self.store.entries()
        return sorted(((entries[i.id], i) for i in self.library.repo.get_many(list(entries))),
                      key=lambda pair: (pair[0].family, pair[0].subfamily, pair[1].name.lower()))

    def rejected(self) -> list[tuple[str, str, str, str, int]]:
        """Modèles écartés à la dernière collecte : (famille, sous-famille, source, motif, nombre)."""
        return [(*key, count) for key, count in json.loads(self.library.repo.meta("collection_rejected") or "[]")]

    def update_missing(self) -> list[Missing]:
        items = unavailable(self.present(), {(family, folder): motive for family, folder, _, motive, _ in self.rejected()})
        self.store.clear_missing()
        self.store.add_missing(items)
        self.library.repo.set_meta("collection_checked_at", now())
        return items
