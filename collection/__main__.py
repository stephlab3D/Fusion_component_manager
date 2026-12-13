"""Collecte en ligne de commande : python -m collection [bibliothèque] [--etape 1..6] [--actualiser]"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # hérité par les processus de conversion

from collection import reports
from collection.collector import STEPS, Collector
from config.settings import Settings
from services.context import JobContext
from services.conversion import ConversionPool
from services.library import Library


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    parser = argparse.ArgumentParser(prog="python -m collection")
    parser.add_argument("bibliotheque", nargs="?", type=Path, help="dossier de la bibliothèque (celui des réglages par défaut)")
    parser.add_argument("--etape", type=int, action="append", choices=range(1, len(STEPS) + 1))
    parser.add_argument("--actualiser", action="store_true", help="relit les catalogues des sources")
    options = parser.parse_args()
    library = Library(options.bibliotheque or Path(Settings.load().library_root))
    pool = ConversionPool(max(2, (os.cpu_count() or 4) // 3))
    shown = 0.0

    def progress(done: int, total: int, message: str) -> None:
        nonlocal shown
        if time.monotonic() - shown > 15:
            shown = time.monotonic()
            print(f"  {done}/{total} {message}")

    def step(report) -> None:
        print(report)
        for name, error in report.errors:
            print(f"  échec  {name} : {error}")
    try:
        chosen = [STEPS[i - 1] for i in options.etape] if options.etape else STEPS
        collector = Collector(library, pool)
        collector.run(JobContext(progress), chosen, options.actualiser, step)
        for path in reports.write(collector):
            print(path)
    finally:
        pool.close()
        library.close()


if __name__ == "__main__":
    main()
