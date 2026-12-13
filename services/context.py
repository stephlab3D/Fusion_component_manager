"""Contrat entre les opérations longues et l'interface : progression et annulation."""
from __future__ import annotations

import threading
from collections.abc import Callable


class Cancelled(Exception):
    pass


class JobContext:
    def __init__(self, on_progress: Callable[[int, int, str], None] | None = None):
        self._on_progress = on_progress
        self.cancel_event = threading.Event()

    def progress(self, done: int, total: int, message: str = "") -> None:
        """total = 0 : durée indéterminée."""
        if self._on_progress:
            self._on_progress(done, total, message)

    @property
    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def check(self) -> None:
        if self.cancelled:
            raise Cancelled
