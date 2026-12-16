"""Miniatures et dimensions réelles, calculées en arrière-plan."""
from __future__ import annotations

import logging
import queue
import struct
import zipfile
from pathlib import Path

import zstandard

from models.component import PREVIEW_FAILED, PREVIEW_PENDING, PREVIEW_READY, STATUS_OK, Component
from services.context import JobContext
from services.conversion import ConversionPool
from services.library import Library
from viewers.mesh_loader import VIEWABLE_FORMATS

THUMBNAIL_QUALITY = 0.004
_FLUSH_EVERY = 25
_ZIP_ZSTANDARD = 93                          # que zipfile ne lit pas avant Python 3.14
log = logging.getLogger(__name__)


def f3d_preview(path: Path) -> bytes | None:
    """Aperçu PNG que Fusion 360 enregistre dans ses archives F3D."""
    with zipfile.ZipFile(path) as archive:
        entry = next((i for i in archive.infolist() if i.filename.lower().endswith("previews/small.png")), None)
        if entry is None:
            return None
        if entry.compress_type != _ZIP_ZSTANDARD:
            return archive.read(entry)
    with path.open("rb") as file:            # les versions récentes de Fusion compressent en Zstandard
        file.seek(entry.header_offset + 26)
        name_size, extra_size = struct.unpack("<HH", file.read(4))
        file.seek(name_size + extra_size, 1)
        return zstandard.ZstdDecompressor().decompress(file.read(entry.compress_size), max_output_size=entry.file_size)


def measured_fields(result: dict, item: Component) -> dict:
    """Champs de dimensions déduits de la géométrie lue."""
    x, y, z = (round(v, 3) for v in result["size"])
    values = dict(dim_x=x, dim_y=y, dim_z=z, dimensions=f"{x:g} × {y:g} × {z:g} mm")
    # Pièce de révolution : un cylindre du modèle occupe deux côtés égaux de l'encombrement.
    if item.diameter is None:
        for a, b, other in ((x, y, z), (x, z, y), (y, z, x)):
            side = max(a, b)
            if side and abs(a - b) <= 0.01 * side and any(abs(d - side) <= 0.01 * side
                                                          for d in result.get("diameters", ())):
                values["diameter"] = round(side, 2)
                if item.length is None:
                    values["length"] = round(other, 2)
                break
    return values


def build_previews(library: Library, pool: ConversionPool, ctx: JobContext | None = None,
                   ids: list[int] | None = None, on_batch=lambda ids: None,
                   on_measured=lambda item, result: None) -> dict:
    """`on_measured(composant, lecture)` reçoit la géométrie lue de chaque fichier."""
    ctx = ctx or JobContext()
    items = library.repo.get_many(ids) if ids is not None else library.repo.select(
        "c.preview_state = ?", (PREVIEW_PENDING,), order="c.size")
    items = [i for i in items if i.status == STATUS_OK]
    results: queue.Queue = queue.Queue()
    tasks, pending, done, failed = [], [], 0, 0

    def flush() -> None:
        if pending:
            library.repo.update_many(pending)
            changed = [i for i, _ in pending]
            library.refresh(changed)
            pending.clear()
            on_batch(changed)

    for item in items:
        target = library.paths.thumbnails / f"{item.uid}.png"
        if item.extension in VIEWABLE_FORMATS:
            tasks.append(pool.submit(item.path, png=target, quality=THUMBNAIL_QUALITY,
                                     callback=lambda _t, r, i=item, p=target: results.put((i, p, r))))
            continue
        try:
            data = f3d_preview(item.file)
            if data:
                target.write_bytes(data)
            results.put((item, target if data else None, {"ok": True}))
        except Exception as exc:             # un fichier illisible ne doit pas arrêter les suivants
            log.warning("Aperçu F3D impossible : %s", item.path, exc_info=True)
            results.put((item, None, {"ok": False, "error": f"Archive F3D illisible : {exc}"}))

    while done < len(items):
        if ctx.cancelled:
            for task in tasks:
                task.cancel()
        try:
            item, target, result = results.get(timeout=0.2)
        except queue.Empty:
            continue
        done += 1
        if not result.get("cancelled"):
            on_measured(item, result)
        if result["ok"]:
            values = dict(preview_state=PREVIEW_READY, preview_error="", thumbnail=target.name if target and result.get("image", True) else "")
            if "size" in result:
                values |= measured_fields(result, item)
            pending.append((item.id, values))
        elif not result.get("cancelled"):
            failed += 1
            pending.append((item.id, dict(preview_state=PREVIEW_FAILED, preview_error=result["error"], thumbnail="")))
        if len(pending) >= _FLUSH_EVERY:
            flush()
        ctx.progress(done, len(items), item.name)
    flush()
    if items:
        library.repo.log("miniatures", f"{len(items)} fichier(s), {failed} échec(s)"
                         + (" — interrompu" if ctx.cancelled else ""), "warning" if failed else "info")
    return {"total": len(items), "failed": failed, "cancelled": ctx.cancelled}


def prune_cache(folder: Path, limit_mb: int) -> None:
    """Supprime les maillages les plus anciens au-delà de la limite (fichiers régénérables)."""
    entries = sorted(((f.stat().st_mtime, f.stat().st_size, f) for f in folder.glob("*.npz")), reverse=True)
    total = 0
    for _, size, path in entries:
        total += size
        if total > limit_mb * 1024 * 1024:
            path.unlink(missing_ok=True)
