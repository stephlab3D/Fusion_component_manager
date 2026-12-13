"""Contrôle d'un modèle : la géométrie lue correspond-elle à la référence annoncée ?

Cotes attendues, avec une tolérance facultative en troisième élément :
    cote       une dimension d'encombrement (chaque cote doit correspondre à un axe différent)
    cylindre   un diamètre présent dans le modèle (alésage, axe)
    min        une dimension que l'encombrement doit au moins atteindre (corps d'un boîtier dont les broches dépassent)
    max        la plus grande dimension du modèle
"""
from __future__ import annotations

from itertools import permutations

VERIFIED, UNCHECKED, MANUAL, UNAVAILABLE = "verifie", "non_controle", "manuel", "indisponible"
STATE_LABELS = {VERIFIED: "Vérifié", UNCHECKED: "Importé, non contrôlé", MANUAL: "Vérification manuelle nécessaire",
                UNAVAILABLE: "Indisponible"}
_KINDS = {"cote": "encombrement", "cylindre": "diamètre", "max": "plus grande dimension",
          "min": "encombrement minimal"}


def _close(measured: float, wanted: float, tolerance: float = 0) -> bool:
    return abs(measured - wanted) <= (tolerance or max(0.25, 0.015 * wanted))


def _wrong_sizes(sizes: list[float], wanted: list[tuple]) -> list[float]:
    """Cotes introuvables dans la meilleure correspondance possible avec les axes."""
    if not wanted:
        return []
    return min(([w[0] for s, w in zip(axes, wanted) if not _close(s, *w)] for axes in permutations(sizes, len(wanted))), key=len)


def check(result: dict, expected: list) -> tuple[str, str]:
    """État et explication, d'après la lecture du modèle par le moteur de géométrie."""
    if not result["ok"]:
        return MANUAL, f"Fichier illisible : {result['error']}"
    sizes = result.get("size")
    if not sizes:
        return UNCHECKED, "Archive lisible ; sa géométrie ne peut être contrôlée que dans Fusion."
    if not any(sizes):
        return MANUAL, "Le fichier ne contient aucune géométrie."
    if not expected:
        return UNCHECKED, "Géométrie lisible ; aucune cote de référence à comparer."
    diameters = list(result.get("diameters") or ())
    wrong = [("cote", v) for v in _wrong_sizes(list(sizes), [tuple(w) for kind, *w in expected if kind == "cote"])]
    least = sorted((v for kind, v, *_ in expected if kind == "min"), reverse=True)
    wrong += [("min", v) for v, s in zip(least, sorted(sizes, reverse=True)) if s < v - 0.25]
    largest = max([*sizes, *(d for d in diameters if d <= max(sizes) * 1.01)])
    for kind, value, *tolerance in expected:
        if kind == "cylindre" and not any(_close(d, value, *tolerance) for d in diameters) or \
                kind == "max" and not _close(largest, value, *tolerance):
            wrong.append((kind, value))
    if not wrong:
        return VERIFIED, "Cotes conformes : " + ", ".join(f"{v:g}" for _, v, *_ in expected) + " mm."
    measured = " × ".join(f"{s:g}" for s in (round(s, 2) for s in sizes))
    return MANUAL, ("Cotes différentes de la référence : " + ", ".join(f"{_KINDS[k]} {v:g}" for k, v in wrong)
                    + f" mm attendu ; modèle de {measured} mm.")
