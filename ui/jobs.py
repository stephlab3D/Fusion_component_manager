"""Exécution des opérations longues hors du thread de l'interface."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot

from services.context import Cancelled, JobContext

log = logging.getLogger(__name__)


class Job(QObject):
    progress = Signal(int, int, str)
    succeeded = Signal(object)
    failed = Signal(str)
    ended = Signal()                         # toujours émis, en dernier

    def __init__(self, label: str, function: Callable[[JobContext], object]):
        super().__init__()
        self.label = label
        self._function = function
        self._last = 0.0
        self.context = JobContext(self._report)

    def cancel(self) -> None:
        self.context.cancel_event.set()

    def _report(self, done: int, total: int, message: str) -> None:
        now = time.monotonic()
        if now - self._last > 0.05 or (total and done >= total):
            self._last = now
            self.progress.emit(done, total, message)

    def execute(self) -> None:
        try:
            self.succeeded.emit(self._function(self.context))
        except Cancelled:
            pass
        except Exception as exc:
            log.exception("Échec : %s", self.label)
            self.failed.emit(f"{exc or type(exc).__name__}")
        finally:
            self.ended.emit()


class _Runner(QRunnable):
    def __init__(self, job: Job):
        super().__init__()
        self.job = job

    def run(self) -> None:
        self.job.execute()


class JobManager(QObject):
    started = Signal(object)
    failed = Signal(str, str)                # libellé, erreur
    _call = Signal(object)                   # fonction à exécuter dans le thread de l'interface

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(6)
        self.active: list[Job] = []
        self._call.connect(self._execute_call, Qt.QueuedConnection)

    def run(self, label: str, function, on_success=None, visible: bool = True) -> Job:
        """`on_success(résultat)` s'exécute dans le thread de l'interface."""
        job = Job(label, function)
        self.active.append(job)
        job.succeeded.connect(lambda result: self.post(on_success, result), Qt.DirectConnection)
        job.failed.connect(lambda error: self.post(self.failed.emit, label, error), Qt.DirectConnection)
        job.ended.connect(lambda: self.post(self._forget, job), Qt.DirectConnection)
        if visible:
            self.started.emit(job)
        self._pool.start(_Runner(job))
        return job

    def post(self, function, *args) -> None:
        """Exécute `function(*args)` dans le thread de l'interface, depuis n'importe quel thread."""
        if function:
            self._call.emit(lambda: function(*args))

    @Slot(object)
    def _execute_call(self, call) -> None:
        call()

    def _forget(self, job: Job) -> None:
        if job in self.active:
            self.active.remove(job)

    def shutdown(self) -> None:
        for job in self.active:
            job.cancel()
        self._pool.waitForDone(10000)
