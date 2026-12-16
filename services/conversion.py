"""Conversions CAO dans des processus séparés.

Un fichier qui fait planter ou boucler OpenCascade ne tue que son processus, remplacé
aussitôt ; l'annulation consiste à tuer le processus, seul moyen d'interrompre une lecture.
"""
from __future__ import annotations

import logging
import multiprocessing as mp
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)
_CTX = mp.get_context("spawn")
_RECYCLE_AFTER = 300                         # tâches par processus, borne les fuites mémoire


def _worker_main(conn) -> None:
    """Boucle du processus de conversion."""
    from viewers.mesh_loader import load_any
    from viewers.scene import render_png
    while True:
        try:
            task = conn.recv()
        except (EOFError, OSError):
            return
        try:
            if task.get("build"):              # pièce à construire dans `path`, sans la lire
                from collection.shapes import build
                build(task["build"], Path(task["path"]))
                conn.send({"ok": True})
                continue
            mesh = load_any(Path(task["path"]), task["quality"])
            result = {"ok": True, "size": mesh.size, "triangles": len(mesh.triangles), **mesh.info}
            if task["mesh"]:
                mesh.save(Path(task["mesh"]))
            if task["png"]:
                result["image"] = render_png(mesh, task["png"])
        except MemoryError:
            result = {"ok": False, "error": "Mémoire insuffisante"}
        except Exception as exc:  # renvoyée à l'interface, jamais masquée
            result = {"ok": False, "error": str(exc) or type(exc).__name__}
        conn.send(result)


@dataclass(order=True)
class Task:
    priority: int
    order: float
    path: str = field(compare=False)
    mesh: str = field(compare=False, default="")
    png: str = field(compare=False, default="")
    quality: float = field(compare=False, default=0.0015)
    build: dict | None = field(compare=False, default=None)
    callback: Callable[["Task", dict], None] = field(compare=False, default=lambda task, result: None)
    cancelled: threading.Event = field(compare=False, default_factory=threading.Event)

    def cancel(self) -> None:
        self.cancelled.set()


class ConversionPool:
    def __init__(self, workers: int, timeout: float = 300):
        self.timeout = timeout
        self._queue: queue.PriorityQueue = queue.PriorityQueue()
        self._stop = threading.Event()
        self._threads = [threading.Thread(target=self._run, name=f"conversion-{i}", daemon=True)
                         for i in range(workers)]
        for thread in self._threads:
            thread.start()

    def submit(self, path, *, mesh="", png="", quality=0.0015, priority=5, build=None, callback) -> Task:
        """`callback(task, result)` est appelé depuis un thread du pool."""
        task = Task(priority, time.monotonic(), str(path), str(mesh), str(png), quality, build, callback)
        self._queue.put(task)
        return task

    def close(self) -> None:
        self._stop.set()
        for _ in self._threads:
            self._queue.put(Task(-1, 0, ""))
        for thread in self._threads:
            thread.join(5)

    def _run(self) -> None:
        process = conn = None
        count = 0
        while not self._stop.is_set():
            task = self._queue.get()
            if self._stop.is_set():
                break
            if task.cancelled.is_set():
                self._finish(task, {"ok": False, "cancelled": True, "error": "Annulé"})
                continue
            if process is None or not process.is_alive() or count >= _RECYCLE_AFTER:
                self._kill(process, conn)
                conn, child = _CTX.Pipe()
                process = _CTX.Process(target=_worker_main, args=(child,), daemon=True)
                process.start()
                child.close()
                count = 0
            result, alive = self._execute(task, conn)
            count += 1
            if not alive:
                self._kill(process, conn)
                process = conn = None
            self._finish(task, result)
        self._kill(process, conn)

    def _execute(self, task: Task, conn) -> tuple[dict, bool]:
        """Retourne (résultat, processus encore utilisable)."""
        try:
            conn.send({"path": task.path, "mesh": task.mesh, "png": task.png, "quality": task.quality, "build": task.build})
            deadline = time.monotonic() + self.timeout
            while not conn.poll(0.05):
                if task.cancelled.is_set() or self._stop.is_set():
                    return {"ok": False, "cancelled": True, "error": "Annulé"}, False
                if time.monotonic() > deadline:
                    return {"ok": False, "error": f"Conversion abandonnée après {self.timeout:g} s"}, False
            return conn.recv(), True
        except (EOFError, OSError):
            return {"ok": False, "error": "Le moteur CAO s'est arrêté sur ce fichier"}, False

    @staticmethod
    def _finish(task: Task, result: dict) -> None:
        try:
            task.callback(task, result)
        except Exception:
            log.exception("Rappel de conversion en échec")

    @staticmethod
    def _kill(process, conn) -> None:
        if conn is not None:
            conn.close()
        if process is not None:
            process.kill()
            process.join(5)
