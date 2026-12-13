"""Références sans fichier librement téléchargeable : fiches et recherches à ouvrir à la main."""
from __future__ import annotations

import re

from collection.domain import Domain, sub_label
from collection.store import Entry, Missing
from collection.verify import MANUAL, UNAVAILABLE
from models.component import Component
from online.sources import SITES

_SITES = {s.label: s for s in SITES}
_SKF = "https://www.skf.com/group/products/rolling-bearings/"
_RADIAL = _SKF + "ball-bearings/deep-groove-ball-bearings/productid-"
# Fiches relevées dans le plan de site public de SKF le 13/12/2026. SKF nomme 61800 et 61900 les 6800 et 6900.
_SKF_PAGES = {
    **{r: _RADIAL + r for r in ("6203", "6204", "6205", "6300", "6301", "6302")},
    "6800": _RADIAL + "61800", "6900": _RADIAL + "61900", "608-2RS": _RADIAL + "608-2RSH",
    "7200": _SKF + "ball-bearings/angular-contact-ball-bearings/single-row-angular-contact-ball-bearings/productid-7200%20BEP",
}
_SKF_FOLDERS = {                             # un exemple réel pour chaque type de roulement absent des sources libres
    "Roulements_axiaux": ("51100", _SKF + "ball-bearings/thrust-ball-bearings/productid-51100"),
    "Roulements_coniques": ("30204", _SKF + "roller-bearings/tapered-roller-bearings/single-row-tapered-roller-bearings/"
                                            "productid-30204"),
    "Roulements_aiguilles": ("HK 1512", _SKF + "roller-bearings/needle-roller-bearings/drawn-cup-needle-roller-bearings/"
                                               "productid-HK%201512"),
}
_SKF_FOLDERS["Butées_a_billes"] = _SKF_FOLDERS["Roulements_axiaux"]
_OPEN = "Ouvre la fiche, connecte-toi avec ton compte, télécharge le STEP, puis ajoute-le avec « Ajouter des fichiers »."


def _links(domain: Domain, family: str, subfamily: str, reference: str, size: str, text: str, reason: str) -> list[Missing]:
    """Portails qui proposent du STEP, après connexion."""
    return [Missing(family, subfamily, reference, label, _SITES[label].url(text), size, format="STEP", status=UNAVAILABLE,
                    note=f"{reason} {_OPEN}") for label in domain.links]


def unavailable(domain: Domain, present: list[tuple[Entry, Component]], rejected: dict[tuple[str, str], str]) -> list[Missing]:
    """`rejected` : motif du rejet des modèles libres d'une (famille, sous-famille)."""
    result: list[Missing] = []
    texts = [(entry.family, entry.subfamily, (f"{item.reference} {entry.size}".strip(), item.name.replace("_", " ")), entry.verification != MANUAL)
             for entry, item in present]

    def reason(family: str, subfamily: str, default: str) -> str:
        motive = rejected.get((family, subfamily))
        return f"{default} Les modèles libres proposés ont été écartés : {motive}." if motive else default

    for wanted in domain.wanted:
        usable = [good for family, sub, names, good in texts if any(wanted.matches(family, sub, name) for name in names)]
        if any(usable):
            continue
        why = "Le seul modèle libre a des cotes différentes de la norme." if usable else reason(
            wanted.family, wanted.subfamily, "Aucun fichier utilisable en libre téléchargement pour cette référence demandée.")
        skf = _SKF_PAGES.get(wanted.reference, "") if wanted.family == "01_ROULEMENTS" else ""
        if page := wanted.page or skf:
            maker = wanted.maker or "SKF"
            result.append(Missing(wanted.family, wanted.subfamily, wanted.reference, maker, page, wanted.size, maker, "STEP",
                                  MANUAL, f"Fiche du fabricant. Le modèle CAO se télécharge depuis la page. {_OPEN}"))
        search = re.sub(r"^(Rail|Patin) ", "", wanted.reference)
        result += _links(domain, wanted.family, wanted.subfamily, wanted.reference, wanted.size, search, why)
    filled = {(entry.family, entry.subfamily) for entry, _ in present}
    for family in domain.families:
        for folder in domain.subfolders(family):
            if (family, folder) in filled or any(m.family == family and m.subfamily == folder for m in result):
                continue
            name = sub_label(folder)
            if folder in _SKF_FOLDERS and family == "01_ROULEMENTS":
                reference, page = _SKF_FOLDERS[folder]
                result.append(Missing(family, folder, reference, "SKF", page, "", "SKF", "STEP", MANUAL,
                                      f"Exemple de fiche pour {name.lower()}. {_OPEN}"))
            result += _links(domain, family, folder, f"{name} (toute la sous-famille)", "", name,
                             reason(family, folder, "Aucun modèle STEP utilisable en libre téléchargement dans les sources retenues."))
    return result
