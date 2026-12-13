"""Gestionnaire de téléchargements.

Un fichier est d'abord écrit dans le dossier temporaire de la bibliothèque, puis contrôlé.
Il n'entre dans la bibliothèque que lorsque l'utilisateur valide son classement.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from online.http import OnlineError, open_url
from online.sources import CATALOGS, Catalog, OnlinePart
from services import files
from services.library import Library, LibraryError

log = logging.getLogger(__name__)

WAITING, RUNNING, CANCELLED, FAILED, READY, STORED, DUPLICATE = (
    "waiting", "running", "cancelled", "failed", "ready", "stored", "duplicate")
STATE_LABELS = {WAITING: "En attente", RUNNING: "En cours", CANCELLED: "Annulé", FAILED: "Échec", READY: "À classer",
                STORED: "Classé", DUPLICATE: "Déjà présent"}
_CHUNK = 64 * 1024


class _Stopped(Exception):
    pass


@dataclass
class Download:
    name: str
    source: str
    key: str
    page_url: str
    format: str
    license: str = ""
    description: str = ""
    folder: str = ""                         # catégorie proposée
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created: float = field(default_factory=time.time)
    state: str = WAITING
    detail: str = ""                         # erreur, ou composant identique déjà présent
    total: int = 0
    received: int = 0
    sha256: str = ""
    etag: str = ""
    component_id: int = 0

    @property
    def active(self) -> bool:
        return self.state in (WAITING, RUNNING)


def check_content(path: Path, file_format: str) -> None:
    """Refuse une page d'erreur ou un fichier tronqué enregistré sous une extension CAO."""
    with path.open("rb") as stream:
        head = stream.read(512)
        stream.seek(max(0, path.stat().st_size - 512))
        tail = stream.read()
    if not head:
        raise OnlineError("Fichier vide")
    if file_format == "STEP":
        if not head.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"ISO-10303-21"):
            raise OnlineError("Le fichier reçu n'est pas un STEP")
        if b"END-ISO-10303-21" not in tail:
            raise OnlineError("Fichier STEP incomplet")
    elif head.lstrip().lower().startswith((b"<!doctype", b"<html")):
        raise OnlineError("Le site a renvoyé une page web au lieu du fichier")


class DownloadManager:
    """`on_change(téléchargement)` est appelé depuis n'importe quel thread."""

    def __init__(self, library: Library, on_change: Callable[[Download], None] = lambda d: None,
                 catalogs: dict[str, Catalog] | None = None, workers: int = 3):
        self.library = library
        self.folder = library.paths.downloads
        self.catalogs = catalogs or CATALOGS
        self.on_change = on_change
        self._state_file = self.folder / "downloads.json"
        self._lock = threading.RLock()
        self._stops: dict[str, threading.Event] = {}
        self._pool = ThreadPoolExecutor(workers, "telechargement")
        self.items: dict[str, Download] = self._load()

    # --- liste --------------------------------------------------------------
    def _load(self) -> dict[str, Download]:
        try:
            known = {f.name for f in fields(Download)}
            raw = json.loads(self._state_file.read_text("utf-8"))
            items = [Download(**{k: v for k, v in entry.items() if k in known}) for entry in raw]
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError):
            log.warning("Liste des téléchargements illisible", exc_info=True)
            return {}
        for item in items:
            if item.active:
                item.state, item.detail = CANCELLED, "Interrompu à la fermeture de l'application"
            elif item.state == READY and not self.file(item).is_file():
                item.state, item.detail = FAILED, "Le fichier temporaire a disparu"
        return {i.id: i for i in items}

    def _save(self) -> None:
        with self._lock:
            temporary = self._state_file.with_suffix(".tmp")
            temporary.write_text(json.dumps([asdict(i) for i in self.items.values()], ensure_ascii=False), "utf-8")
            temporary.replace(self._state_file)

    def _set(self, item: Download, state: str, detail: str = "") -> None:
        with self._lock:
            item.state, item.detail = state, detail
            self._save()
        self.on_change(item)

    def file(self, item: Download) -> Path:
        return self.folder / item.id / f"{files.safe_name(item.name)[:120]}.{item.format.lower()}"

    def _partial(self, item: Download) -> Path:
        return self.folder / f"{item.id}.part"

    # --- commandes ----------------------------------------------------------
    def add(self, part: OnlinePart, file_format: str, folder: str) -> tuple[Download, bool]:
        """Nouveau téléchargement, ou celui qui existe déjà pour cette pièce. Le booléen dit s'il est nouveau."""
        with self._lock:
            for item in self.items.values():
                if (item.source, item.key, item.format) == (part.source, part.key, file_format) \
                        and item.state in (WAITING, RUNNING, READY):
                    return item, False
            item = Download(part.name, part.source, part.key, part.page_url, file_format, part.license,
                            part.description, folder)
            self.items[item.id] = item
        self._start(item)
        return item, True

    def _start(self, item: Download) -> None:
        stop = self._stops[item.id] = threading.Event()
        self._set(item, WAITING)
        self._pool.submit(self._run, item, stop)

    def cancel(self, item: Download) -> None:
        if item.active:
            self._stops[item.id].set()
            if item.state == WAITING:
                self._set(item, CANCELLED)

    def retry(self, item: Download) -> None:
        """Reprend là où le téléchargement s'était arrêté si le serveur le permet."""
        if item.state in (CANCELLED, FAILED):
            self._start(item)

    def forget(self, item: Download) -> None:
        """Retire la ligne et notre copie temporaire. La bibliothèque n'est pas touchée."""
        if item.active:
            return
        with self._lock:
            self.items.pop(item.id, None)
            self._clean(item)
            self._save()

    def _clean(self, item: Download) -> None:
        self._partial(item).unlink(missing_ok=True)
        self.file(item).unlink(missing_ok=True)
        if self.file(item).parent.is_dir():
            self.file(item).parent.rmdir()

    # --- transfert ----------------------------------------------------------
    def _run(self, item: Download, stop: threading.Event) -> None:
        if stop.is_set():
            return
        try:
            self._set(item, RUNNING)
            self._transfer(item, stop)
        except _Stopped:
            self._set(item, CANCELLED)
        except (OnlineError, OSError, ValueError, KeyError) as exc:
            log.warning("Téléchargement impossible : %s", item.name, exc_info=True)
            self._set(item, FAILED, str(exc))
        except Exception as exc:
            log.exception("Téléchargement : erreur imprévue")
            self._set(item, FAILED, f"Erreur imprévue : {exc}")

    def _transfer(self, item: Download, stop: threading.Event) -> None:
        offer = self.catalogs[item.source].resolve(item.key, item.page_url, item.format)
        item.description = item.description or offer.description
        if offer.sha256 and (existing := self.library.repo.by_hash(offer.sha256)):
            item.component_id = existing.id
            self._set(item, DUPLICATE, f"Identique à « {existing.name} »")
            return
        partial = self._partial(item)
        if item.sha256 != offer.sha256:      # la source a changé de fichier : on repart de zéro
            partial.unlink(missing_ok=True)
        item.sha256 = offer.sha256
        self._fetch(item, offer, partial, stop)
        if item.total and partial.stat().st_size != item.total:
            raise OnlineError("Transfert incomplet, relance pour le reprendre")
        try:
            check_content(partial, item.format)
            digest = files.sha256(partial)
            if offer.sha256 and digest != offer.sha256:
                raise OnlineError("Fichier altéré : son empreinte ne correspond pas à celle annoncée")
        except OnlineError:
            partial.unlink(missing_ok=True)  # contenu inutilisable : une reprise n'y changerait rien
            raise
        item.sha256 = digest
        if existing := self.library.repo.by_hash(digest):
            partial.unlink()
            item.component_id = existing.id
            self._set(item, DUPLICATE, f"Identique à « {existing.name} »")
            return
        target = self.file(item)
        target.parent.mkdir(exist_ok=True)
        partial.replace(target)
        self._set(item, READY)

    def _fetch(self, item: Download, offer, partial: Path, stop: threading.Event) -> None:
        done = partial.stat().st_size if partial.exists() else 0
        headers = {"Accept-Encoding": "identity"}
        if done and item.etag:               # sans étiquette, impossible de garantir que c'est le même fichier
            headers |= {"Range": f"bytes={done}-", "If-Range": item.etag}
        else:
            done = 0
        with open_url(offer.url, headers) as response:
            resumed = done and response.status == 206
            done = done if resumed else 0
            length = int(response.headers.get("Content-Length") or 0)
            item.total = done + length if length else offer.size
            if offer.size and item.total != offer.size:
                raise OnlineError("La taille du fichier ne correspond pas à celle annoncée")
            item.etag = response.headers.get("ETag") or ""
            if item.etag.startswith("W/"):
                item.etag = ""
            item.received, shown = done, 0.0
            with partial.open("ab" if resumed else "wb") as output:
                while chunk := response.read(_CHUNK):
                    output.write(chunk)
                    item.received += len(chunk)
                    if stop.is_set():
                        raise _Stopped
                    if time.monotonic() - shown > 0.1:
                        shown = time.monotonic()
                        self.on_change(item)

    # --- classement ---------------------------------------------------------
    def store(self, item: Download, category_id: int | None = None) -> int:
        """Copie le fichier contrôlé dans la bibliothèque puis efface la copie temporaire."""
        if item.state != READY:
            raise LibraryError("Ce téléchargement n'est pas prêt à être classé")
        if category_id is None:
            category_id = self.library.category_by_folder(item.folder).id
        label = self.catalogs[item.source].label
        report = self.library.import_files([self.file(item)], category_id=category_id, source=label, url=item.page_url,
                                           license=item.license, description=item.description)
        if report.errors:
            raise LibraryError(report.errors[0][1])
        self._clean(item)
        if report.duplicates:
            self._set(item, DUPLICATE, f"Identique à « {report.duplicates[0][1]} »")
            return 0
        item.component_id = report.added[0]
        self._set(item, STORED)
        return item.component_id

    def close(self) -> None:
        for stop in self._stops.values():
            stop.set()
        self._pool.shutdown(wait=True, cancel_futures=True)
        self._save()
