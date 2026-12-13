"""Pièces mécaniques introuvables en libre accès, construites aux cotes normalisées (formes : shapes.py).

Ce ne sont pas des modèles de fabricant : le nom du fichier finit par « _GENERE », le fabricant reste vide et chaque fiche
le dit. Les cotes viennent des normes citées et des catalogues indiqués ; ce qui est usuel sans être normalisé (largeur
d'un engrenage, longueur d'un ressort) est annoncé comme tel dans la note.
"""
from __future__ import annotations

import math

from collection.candidate import Candidate, mm
from services.context import JobContext

SOURCE = "Généré par Fusion Component Manager"
LICENSE = "Libre, généré sur ce poste"
NOTE = "Modèle généré aux cotes normalisées, pas un modèle de fabricant."

_BEARINGS, _GUIDES, _FASTENERS, _SHAFTS = "01_ROULEMENTS", "02_GUIDAGES_LINEAIRES", "03_VIS_ET_FIXATIONS", "04_ARBRES_ET_AXES"
_GEARS, _PULLEYS, _SCREWS = "05_ENGRENAGES", "06_POULIES_ET_COURROIES", "07_VIS_A_BILLES_ET_TRANSMISSION"
_MOTORS, _SPRINGS, _SEALS = "08_MOTEURS", "11_RESSORTS", "12_JOINTS_ET_ETANCHEITE"

# Profils de courroies crantées : pas, écart entre ligne primitive et sommet de la poulie, forme et cotes du creux.
_PROFILES = {
    "GT2": dict(pitch=2, offset=0.254, profile="rond", depth=0.76, groove=1.2, angle=0),
    "GT3-3M": dict(pitch=3, offset=0.381, profile="rond", depth=1.14, groove=1.8, angle=0),
    "GT3-5M": dict(pitch=5, offset=0.5715, profile="rond", depth=1.93, groove=3.0, angle=0),
    "HTD3M": dict(pitch=3, offset=0.381, profile="rond", depth=1.28, groove=1.9, angle=0),
    "HTD5M": dict(pitch=5, offset=0.5715, profile="rond", depth=2.16, groove=3.2, angle=0),
    "T5": dict(pitch=5, offset=0.5, profile="trapeze", depth=1.75, groove=1.8, angle=50),
    "T10": dict(pitch=10, offset=1.0, profile="trapeze", depth=2.6, groove=3.5, angle=50),
    "MXL": dict(pitch=2.032, offset=0.254, profile="trapeze", depth=0.69, groove=0.84, angle=40),
    "XL": dict(pitch=5.08, offset=0.254, profile="trapeze", depth=1.65, groove=1.32, angle=50),
}


class _Catalog:
    def __init__(self):
        self.items: list[Candidate] = []

    def add(self, family: str, subfamily: str, prefix: str, reference: str, dimensions: str, shape: str, expected, note: str = "",
            title: str = "", **sizes) -> None:
        key = "_".join(filter(None, (prefix, reference, dimensions)))
        recipe = {"forme": shape, "nom": f"{key}_GENERE", **sizes}
        self.items.append(Candidate(
            SOURCE, f"{subfamily}/{key}", "", "", LICENSE, family, subfamily, prefix, reference, dimensions, title=title or f"{prefix} {reference}",
            note=f"{NOTE} {note}".strip(), expected=list(expected), keywords="généré normalisé", recipe=recipe))


def _box(*sizes) -> list[tuple]:
    return [("cote", round(s, 3), 0.1) for s in sizes]


def _round(*sizes) -> list[tuple]:
    """Arcs tronqués : le maillage mesuré passe à quelques dixièmes sous leur sommet."""
    return [("cote", s, 0.3) for s in sizes]


def _bore(*diameters) -> list[tuple]:
    return [("cylindre", d, 0.05) for d in diameters]


def _bearings(c: _Catalog) -> None:
    note = "Bagues, billes ou rouleaux : diamètres et nombre d'éléments déduits de l'encombrement."
    for reference, (d, D, B) in {"6203": (17, 40, 12), "6204": (20, 47, 14), "6205": (25, 52, 15), "6300": (10, 35, 11), "6301": (12, 37, 12),
                                 "6302": (15, 42, 13), "6800": (10, 19, 5), "6900": (10, 22, 6)}.items():
        c.add(_BEARINGS, "Roulements_minatures" if D < 24 else "Roulements_radiaux", "ROULEMENT", reference, f"{d}x{D}x{B}", "ball_bearing",
              _box(D, D, B) + _bore(d), f"Dimensions ISO 15. {note}", d=d, D=D, B=B)
    c.add(_BEARINGS, "Roulements_radiaux", "ROULEMENT", "7200", "10x30x9", "ball_bearing", _box(30, 30, 9) + _bore(10),
          f"Dimensions ISO 15. Contact oblique non représenté. {note}", d=10, D=30, B=9)
    for number, (d, D, T) in enumerate(((10, 24, 9), (12, 26, 9), (15, 28, 9), (17, 30, 9), (20, 35, 10), (25, 42, 11), (30, 47, 11), (35, 52, 12))):
        c.add(_BEARINGS, "Butées_a_billes", "BUTEE", f"5110{number}", f"{d}x{D}x{T}", "thrust_ball_bearing", _box(D, D, T) + _bore(d),
              f"Dimensions ISO 104. {note}", d=d, D=D, T=T)
    for d, D in ((10, 24), (12, 26), (15, 28), (17, 30), (20, 35), (25, 42), (30, 47)):
        c.add(_BEARINGS, "Roulements_axiaux", "ROULEMENT-AIGUILLES-AXIAL", f"AXK{d}{D}", f"{d}x{D}x2", "needle_thrust_cage", _box(D, D, 2) + _bore(d),
              f"Dimensions ISO 3031, cage sans rondelles. {note}", d=d, D=D)
    for number, (d, D, T, B, C) in enumerate(((15, 35, 11.75, 11, 10), (17, 40, 13.25, 12, 11), (20, 47, 15.25, 14, 12), (25, 52, 16.25, 15, 13),
                                              (30, 62, 17.25, 16, 14)), 2):
        c.add(_BEARINGS, "Roulements_coniques", "ROULEMENT-CONIQUE", f"3020{number}", f"{d}x{D}x{mm(T)}", "tapered_bearing",
              _box(D, D, T) + _bore(d), f"Dimensions ISO 355. {note}", d=d, D=D, T=T, B=B, C=C)
    for d, D, C in ((8, 12, 10), (10, 14, 10), (12, 18, 12), (15, 21, 12), (16, 22, 12), (20, 26, 12), (25, 32, 16)):
        c.add(_BEARINGS, "Roulements_aiguilles", "DOUILLE-AIGUILLES", f"HK{d:02}{C}", f"{d}x{D}x{C}", "needle_bearing", _box(D, D, C),
              f"Dimensions ISO 3245. {note}", d=d, D=D, C=C)


def _guides(c: _Catalog) -> None:
    rails = {"MGN15": (15, 10, 40, 15, 3.5, 6, 4.5), "HGR15": (15, 15, 60, 20, 4.5, 7.5, 5.3), "HGR20": (20, 17.5, 60, 20, 6, 9.5, 8.5),
             "HGR25": (23, 22, 60, 20, 7, 11, 9)}
    for reference, (width, height, pitch, end, hole, head, depth) in rails.items():
        length = 10 * pitch + 2 * end
        c.add(_GUIDES, f"Rails_{reference[:3]}", "RAIL", reference, f"L{length}", "rail", _box(width, height, length) + _bore(hole, head),
              "Cotes du catalogue Hiwin. Gorges de roulement simplifiées.", width=width, height=height, length=length, pitch=pitch, end=end,
              hole=hole, head=head, depth=depth)
    carriages = {("MGN15", "MGN15C"): (32, 16, 4, 42.1, 25, 20, 3, 4), ("MGN15", "MGN15H"): (32, 16, 4, 58.8, 25, 25, 3, 4),
                 ("HGR15", "HGH15CA"): (34, 28, 4.3, 61.4, 26, 26, 4, 5), ("HGR20", "HGH20CA"): (44, 30, 4.6, 77.5, 32, 36, 5, 6),
                 ("HGR25", "HGH25CA"): (48, 40, 5.5, 84, 35, 35, 6, 8)}
    for (rail, block), (width, total, clearance, length, b, k, thread, depth) in carriages.items():
        c.add(_GUIDES, "Patins_lineaires", "PATIN", rail, f"TYPE-{block}_{width}x{total}x{mm(length)}", "carriage",
              _box(width, total - clearance, length) + _bore(thread), f"Cotes du type {block} du catalogue Hiwin. Intérieur du patin simplifié.",
              width=width, total=total, clearance=clearance, length=length, rail_width=rails[rail][0], rail_height=rails[rail][1], b=b, c=k,
              thread=thread, thread_depth=depth)
    for d, (h, E, W, L, F, G, P, B, S) in {10: (20, 21, 42, 14, 32.8, 6, 18, 32, 5.5), 12: (23, 21, 42, 14, 37.5, 6, 20, 32, 5.5),
                                           16: (27, 24, 48, 16, 44, 8, 25, 38, 5.5), 20: (31, 30, 60, 20, 51, 10, 30, 45, 6.6)}.items():
        c.add(_GUIDES, "Guidages_cylindriques", "SUPPORT-ARBRE", f"SK{d}", f"{W}x{L}x{mm(F)}", "shaft_support", _box(W, L, F) + _bore(d, S),
              "Cotes usuelles des catalogues.", d=d, h=h, W=W, L=L, F=F, G=G, P=P, B=B, S=S)
    for d, (W, L, T, F, G, B, S) in {10: (43, 10, 5, 24, 20, 32, 5.5), 12: (47, 13, 7, 28, 25, 36, 5.5), 16: (50, 16, 8, 31, 28, 40, 5.5),
                                     20: (60, 20, 8, 37, 34, 48, 7)}.items():
        c.add(_GUIDES, "Guidages_cylindriques", "SUPPORT-ARBRE", f"SHF{d}", f"{W}x{L}x{F}", "shaft_flange", _round(W, L, F) + _bore(d, S),
              "Cotes usuelles des catalogues.", d=d, W=W, L=L, T=T, F=F, G=G, B=B, S=S)


def _fasteners(c: _Catalog) -> None:
    note = "Filetage simplifié."
    for d, pitch, flats, k, lengths in ((10, 1.5, 16, 6.4, (20, 30, 40, 50, 60)), (12, 1.75, 18, 7.5, (25, 30, 40, 50, 60))):
        for length in lengths:
            c.add(_FASTENERS, "Vis_Tete_hexagonale", "VIS-H", "ISO4017", f"M{d}x{length}", "hexagon_screw",
                  _box(flats, flats * 2 / math.sqrt(3), k + length) + _bore(d), note, d=d, pitch=pitch, flats=flats, k=k, length=length)
    for d, pitch, head, k, socket, t, lengths in ((2, 0.4, 4.7, 1.35, 1.3, 0.75, (4, 6, 8, 10)), (2.5, 0.45, 5.88, 1.69, 1.5, 1, (5, 6, 8, 10)),
                                                  (10, 1.5, 22.4, 6.2, 6, 3.6, (20, 30, 40, 50)), (12, 1.75, 26.88, 7.44, 8, 4.3, (30, 40, 50, 60))):
        for length in lengths:
            c.add(_FASTENERS, "Vis_Tete_fraisee", "VIS-FHC", "ISO10642", f"M{mm(d)}x{length}", "countersunk_screw",
                  _box(head, head, length) + _bore(d), f"{note} Diamètre de tête théorique (arêtes vives).", d=d, pitch=pitch, head=head, k=k,
                  socket=socket, t=t, length=length)
    for d, pitch, flats, m in ((5, 0.8, 8, 4.7), (8, 1.25, 13, 6.8), (12, 1.75, 18, 10.8)):
        c.add(_FASTENERS, "Ecrous_ISO4032", "ECROU-H", "ISO4032", f"M{d}", "hexagon_nut", _box(flats, flats * 2 / math.sqrt(3), m), note,
              d=d, pitch=pitch, flats=flats, m=m)
    for size, d, D, h in ((10, 10.5, 20, 2), (12, 13, 24, 2.5)):
        c.add(_FASTENERS, "Rondelles", "RONDELLE", "ISO7089", f"M{size}", "washer", _box(D, D, h) + _bore(d), d=d, D=D, h=h)
    for d, head, k, lengths in ((3, 5.2, 1.8, (6, 10, 16)), (4, 7, 2.4, (8, 12, 20)), (5, 8.8, 3, (10, 16, 25)), (6, 10.5, 3.6, (12, 20, 30))):
        for length in lengths:
            c.add(_FASTENERS, "Rivets", "RIVET", "DIN660", f"{d}x{length}", "rivet", _box(head, head, k + length) + _bore(d),
                  d=d, head=head, k=k, length=length)
    for d, D, L in ((6, 8, 6), (8, 10, 8), (10, 12, 10), (12, 14, 12), (15, 17, 15), (16, 18, 15), (20, 23, 20), (25, 28, 20), (30, 34, 30)):
        c.add(_SHAFTS, "Douilles", "DOUILLE", "ISO3547", f"{d}x{D}x{L}", "bushing", _box(D, D, L) + _bore(d, D),
              "Fente de roulage non représentée.", d=d, D=D, L=L)


def _gears(c: _Catalog) -> None:
    usual = "Développante à 20 degrés, ISO 53. Largeur et alésage usuels, non normalisés."

    def spur(folder, prefix, module, teeth, width, bore, **hub):
        tip = module * (teeth + 2)
        even = teeth % 4 == 0                # sinon deux dents ne sont pas face à face sur chaque axe
        c.add(_GEARS, folder, prefix, f"MODULE{mm(module)}", f"Z{teeth}_L{width}", "spur_gear",
              (_box(tip, tip, width + hub.get("hub_length", 0)) if even else [("cote", width + hub.get("hub_length", 0), 0.1)]) + _bore(bore),
              usual, module=module, teeth=teeth, width=width, bore=bore, **hub)
    for module, width, bore in ((1, 10, 6), (1.5, 15, 8), (2, 20, 12), (3, 30, 15)):
        for teeth in (20, 24, 32, 40, 60):
            spur("Engrenages_droits", "ENGRENAGE-DROIT", module, teeth, width, bore)
        spur("Pignons", "PIGNON", module, 16, width, bore, hub=12 * module, hub_length=round(8 * module ** 0.5))
        for teeth in (80, 100):
            spur("Roues_dentees", "ROUE-DENTEE", module, teeth, width, 2 * bore)
    for module, width, bore in ((1, 12, 8), (2, 20, 12)):
        for teeth in (20, 40):
            tip = module / math.cos(math.radians(15)) * teeth + 2 * module
            c.add(_GEARS, "Engrenages_helicoidaux", "ENGRENAGE-HELICOIDAL", f"MODULE{mm(module)}", f"Z{teeth}_15DEG-DROITE_L{width}", "helical_gear",
                  [("cote", width, 0.1), ("max", tip, 0.4)], f"{usual} Flancs à facettes fines.", module=module, teeth=teeth, width=width, bore=bore, angle=15)
    for module, teeth, mate, bore in ((1, 20, 20, 6), (1.5, 20, 20, 8), (2, 20, 20, 10), (2, 20, 40, 10), (2, 40, 20, 12)):
        tip = module * (teeth + 2 * math.cos(math.atan2(teeth, mate)))
        c.add(_GEARS, "Engrenages_coniques", "ENGRENAGE-CONIQUE", f"MODULE{mm(module)}", f"Z{teeth}-POUR-Z{mate}", "bevel_gear",
              [("max", tip, 0.3), *_bore(bore)], f"{usual} Denture droite à 90 degrés, profil équivalent de Tredgold.", module=module, teeth=teeth,
              mate=mate, bore=bore)
    for module, starts, pitch, length, bore in ((1, 1, 18, 30, 8), (1.5, 1, 25, 40, 10), (2, 1, 31, 50, 12), (2, 2, 31, 50, 12)):
        tip = pitch + 2 * module
        c.add(_GEARS, "Vis_sans_fin", "VIS-SANS-FIN", f"MODULE{mm(module)}", f"{starts}FILET{'S' * (starts > 1)}_D{pitch}_L{length}", "worm",
              _box(tip, tip, length) + _bore(bore), "Filet trapézoïdal à 20 degrés, pas à droite. Diamètre primitif et longueur usuels.", module=module,
              starts=starts, pitch_diameter=pitch, length=length, bore=bore)
    for module, size in ((1, 15), (1.5, 17), (2, 20), (3, 30)):
        length = int(250 / (math.pi * module)) * math.pi * module
        c.add(_GEARS, "Cremailleres", "CREMAILLERE", f"MODULE{mm(module)}", f"{size}x{size}x250", "rack", _box(size, size, length),
              "Profil ISO 53. Section usuelle, longueur ramenée à un nombre entier de dents.", module=module, length=250, width=size, height=size)


def _pulleys(c: _Catalog) -> None:
    def pulley(folder, profile, teeth, belt, bore, hub, hub_length):
        values = _PROFILES[profile]
        rim = values["pitch"] * teeth / math.pi - 2 * values["offset"] + max(3.0, 2.2 * values["depth"])
        outer = max(rim, hub)
        c.add(_PULLEYS, folder, "POULIE", profile, f"{teeth}T_L{mm(belt)}_ALESAGE{bore}", "timing_pulley",
              _box(outer, outer, belt + 3 + hub_length) + _bore(bore), "Profil des dents approché. Moyeu, flasques et alésage usuels, non normalisés.",
              **values, teeth=teeth, belt=belt, bore=bore, hub=hub, hub_length=hub_length)
    for teeth, bore, hub in ((20, 5, 16), (20, 8, 16), (30, 5, 18), (40, 8, 20), (60, 8, 25)):
        pulley("Poulies_GT2", "GT2", teeth, 6, bore, hub, 7)
    for profile, belt, sizes in (("GT3-3M", 9, ((20, 6), (30, 8))), ("GT3-5M", 15, ((20, 10), (30, 12)))):
        for teeth, bore in sizes:
            pulley("Poulies_GT3", profile, teeth, belt, bore, 2 * bore + 4, 8)
    for profile, belt, sizes in (("HTD3M", 9, ((20, 6), (30, 8), (40, 8))), ("HTD5M", 15, ((15, 8), (20, 10), (30, 12), (40, 12)))):
        for teeth, bore in sizes:
            pulley("Poulies_HTD", profile, teeth, belt, bore, 2 * bore + 4, 8)
    for teeth, bore in ((15, 6), (20, 8), (30, 10), (40, 10)):
        pulley("Poulies_T5", "T5", teeth, 10, bore, 2 * bore + 4, 8)
    for teeth, bore in ((15, 10), (20, 12), (30, 15)):
        pulley("Poulies_T10", "T10", teeth, 16, bore, 2 * bore + 8, 10)
    for profile, belt, sizes in (("MXL", 6.35, ((20, 5), (40, 6))), ("XL", 9.525, ((15, 8), (20, 8), (30, 10)))):
        for teeth, bore in sizes:
            pulley("Poulies_MXL_XL", profile, teeth, belt, bore, 2 * bore + 2, 7)
    for profile, belt, teeth, thickness in (("GT2", 6, 100, 1.38), ("GT2", 6, 140, 1.38), ("GT2", 6, 200, 1.38), ("HTD3M", 9, 100, 2.4),
                                            ("HTD5M", 15, 100, 3.8), ("T5", 10, 80, 2.2), ("T10", 16, 50, 4.5)):
        values = dict(_PROFILES[profile])
        values["depth"] = {"GT2": 0.75, "HTD3M": 1.2, "HTD5M": 2.1, "T5": 1.2, "T10": 2.5}[profile]
        outer = values["pitch"] * teeth / math.pi - 2 * values["offset"] + 2 * (thickness - values["depth"])
        c.add(_PULLEYS, "Courroies_crantees", "COURROIE", profile, f"{mm(values['pitch'] * teeth)}mm_L{belt}", "timing_belt", _box(outer, outer, belt),
              "Courroie fermée représentée en cercle, à sa longueur primitive. Profil des dents approché.", **values, teeth=teeth, belt=belt, thickness=thickness)
    for outer, ribs, bore in ((40, 4, 12), (60, 6, 15), (80, 6, 15)):
        c.add(_PULLEYS, "Poulies_poly_V", "POULIE-POLY-V", "PJ", f"D{outer}_{ribs}STRIES", "grooved_pulley",
              _box(outer, outer, 2 * 1.8 + (ribs - 1) * 2.34) + _bore(bore), "Pas de 2,34 mm et angle de 40 degrés, ISO 9982. Fonds de gorge simplifiés.",
              outer=outer, grooves=ribs, step=2.34, edge=1.8, top=1.9, depth=2, angle=40, bore=bore)
    for section, step, edge, top, depth, rise, diameters in (("SPZ", 12, 8, 9.7, 11, 4, (63, 80, 100)), ("SPA", 15, 10, 12.7, 13.8, 5.5, (90, 112, 140))):
        for datum in diameters:
            angle = 34 if datum <= {"SPZ": 80, "SPA": 118}[section] else 38
            for grooves in (1, 2):
                outer = datum + rise
                c.add(_PULLEYS, "Poulies_a_gorges", "POULIE-TRAPEZOIDALE", section, f"DP{datum}_{grooves}GORGE{'S' * (grooves > 1)}", "grooved_pulley",
                      _box(outer, outer, 2 * edge + (grooves - 1) * step) + _bore(14), "Gorges ISO 4183. Poulie pleine, alésage usuel.", outer=outer,
                      grooves=grooves, step=step, edge=edge, top=top, depth=depth, angle=angle, bore=14)


def _ball_screws(c: _Catalog) -> None:
    nuts = {"SFU1204": (12, 24, 42, 8, 35, 32, 30, 4.5), "SFU1605": (16, 28, 48, 10, 50, 38, 40, 5.5), "SFU2005": (20, 36, 58, 10, 51, 47, 44, 6.6),
            "SFU2505": (25, 40, 62, 10, 51, 51, 48, 6.6)}
    for reference, (d, D, A, B, L, W, H, hole) in nuts.items():
        for length in (300, 500, 1000):
            c.add(_SCREWS, f"Vis_{reference}", "VIS-A-BILLES", reference, f"L{length}", "ball_screw", _box(d, d, length) + _bore(d),
                  "Cylindre au diamètre nominal : le filet et les bouts usinés ne sont pas représentés.", d=d, length=length)
        c.add(_SCREWS, "Ecrous_a_billes", "ECROU-A-BILLES", reference, f"{D}x{A}x{L}", "ball_nut", _round(A, H, L) + _bore(D, hole),
              "Écrou simple à bride, DIN 69051 forme B. Filet et recirculation non représentés.", d=d, D=D, A=A, B=B, L=L, W=W, H=H, hole=hole)
    for d, (L, B, H, B1, H1, h, P, hole, head, depth, C1, C2) in {
            12: (25, 60, 43, 34, 32.5, 25, 46, 5.5, 10.8, 6.6, 6, 13), 15: (27, 70, 48, 40, 38, 28, 54, 5.5, 11, 6.6, 6, 15),
            20: (35, 88, 60, 52, 50, 34, 70, 6.6, 14, 9, 8, 19)}.items():
        c.add(_SCREWS, "Supports_BK", "PALIER-FIXE", f"BK{d}", f"{B}x{L}x{H}", "screw_support", _box(B, L, H) + _bore(d, hole),
              "Cotes du catalogue TBI. Roulements simplifiés, écrou de serrage non représenté.", d=d, L=L, B=B, H=H, B1=B1, H1=H1, h=h, P=P, d2=hole,
              D2=head, depth=depth, C1=C1, C2=C2)
    for d, bore, (L, B, H, B1, H1, h, P, hole, head, depth) in (
            (12, 10, (20, 60, 43, 34, 32.5, 25, 46, 5.5, 10.8, 1.5)), (15, 15, (20, 70, 48, 40, 38, 28, 54, 5.5, 11, 6.5)),
            (20, 20, (26, 88, 60, 52, 50, 34, 70, 6.6, 14, 8.5))):
        c.add(_SCREWS, "Supports_BF", "PALIER-LIBRE", f"BF{d}", f"{B}x{L}x{H}", "screw_support", _box(B, L, H) + _bore(bore, hole),
              "Cotes du catalogue TBI. Roulement simplifié.", d=bore, L=L, B=B, H=H, B1=B1, H1=H1, h=h, P=P, d2=hole, D2=head, depth=depth)
    for d, (L, H, F, D, A, W, B, hole, head, depth) in {12: (27, 10, 17, 36, 54, 44, 44, 4.5, 8, 4), 15: (32, 15, 17, 40, 63, 50, 52, 5.5, 9.5, 6)}.items():
        c.add(_SCREWS, "Supports_FK_FF", "PALIER-FIXE-BRIDE", f"FK{d}", f"{B}x{B}x{L}", "flange_support", _box(B, B, L) + _bore(d, D, hole),
              "Cotes du catalogue TBI. Roulements simplifiés, écrou de serrage non représenté.", d=d, D=D, A=A, B=B, H=H, F=F, W=W, hole=hole, head=head,
              depth=depth)
    for length in (80, 118, 150):
        c.add(_MOTORS, "NEMA34", "MOTEUR", "NEMA34", f"86x86x{length}", "nema_motor", _box(86, 86, length + 37) + _bore(14, 73),
              "Bride NEMA ICS 16 (entraxe 69,6 mm, centrage 73 mm). Longueur de corps et arbre usuels, à vérifier sur la fiche du moteur.", size=86,
              length=length, pilot=73, pilot_height=2, holes=69.6, hole=6.5, shaft=14, shaft_length=37)


def _springs(c: _Catalog) -> None:
    usual = "Taille courante, non normalisée."
    for wire, outer, length, turns in ((0.5, 5, 15, 8), (0.8, 8, 20, 8), (1, 10, 30, 8), (1, 10, 50, 13), (1.5, 15, 40, 8), (2, 20, 50, 8), (2.5, 25, 70, 9)):
        c.add(_SPRINGS, "Ressorts_compression", "RESSORT-COMPRESSION", f"FIL{mm(wire)}", f"D{outer}_L{length}", "compression_spring",
              [("cote", length, 0.1), ("cote", outer, 0.2)], f"{usual} Extrémités meulées, pas constant.", wire=wire, outer=outer, length=length, turns=turns)
    for D, d, t, l0 in ((16, 8.2, 0.9, 1.25), (16, 8.2, 0.6, 1.05), (20, 10.2, 1.1, 1.55), (20, 10.2, 0.8, 1.35), (25, 12.2, 1.5, 2.05),
                        (25, 12.2, 0.9, 1.6), (31.5, 16.3, 1.75, 2.45), (31.5, 16.3, 1.25, 2.15), (40, 20.4, 2.25, 3.15), (40, 20.4, 1.5, 2.65)):
        c.add(_SPRINGS, "Ressorts_compression", "RONDELLE-BELLEVILLE", "DIN2093", f"{mm(D)}x{mm(d)}x{mm(t)}", "disc_spring", _box(D, D, l0),
              "Hauteur libre, non chargée.", D=D, d=d, t=t, l0=l0)
    for wire, outer, turns in ((0.5, 5, 20), (0.8, 8, 20), (1, 10, 20), (1.5, 12, 20), (2, 16, 20)):
        c.add(_SPRINGS, "Ressorts_extension", "RESSORT-EXTENSION", f"FIL{mm(wire)}", f"D{outer}_{turns}SPIRES", "extension_spring",
              [("cote", outer, 0.2), ("cote", outer, 0.2)], f"{usual} Spires jointives écartées de 2 %, boucles simplifiées.", wire=wire, outer=outer, turns=turns)
    for wire, outer, leg in ((1, 10, 20), (1.5, 15, 30), (2, 20, 40)):
        c.add(_SPRINGS, "Ressorts_torsion", "RESSORT-TORSION", f"FIL{mm(wire)}", f"D{outer}_180DEG_BRANCHE{leg}", "torsion_spring",
              [("cote", outer, 0.2), ("cote", leg + outer / 2, 0.6), ("cote", 1.02 * wire * 4.5 + wire, 0.2)], f"{usual} Spires jointives écartées de 2 %.",
              wire=wire, outer=outer, turns=4.5, leg=leg)


def _seals(c: _Catalog) -> None:
    for dash, d, section in (("006", 2.9, 1.78), ("008", 4.47, 1.78), ("010", 6.07, 1.78), ("012", 9.25, 1.78), ("014", 12.42, 1.78), ("016", 15.6, 1.78),
                             ("110", 9.19, 2.62), ("112", 12.37, 2.62), ("114", 15.54, 2.62), ("116", 18.72, 2.62), ("210", 18.64, 3.53),
                             ("214", 24.99, 3.53), ("222", 37.69, 3.53)):
        outer = d + 2 * section
        c.add(_SEALS, "Joints_toriques", "JOINT-TORIQUE", f"AS568-{dash}", f"{mm(d)}x{mm(section)}", "o_ring", _box(outer, outer, section), d=d, section=section)
    for d, section in ((3, 1), (5, 1), (6, 1.5), (8, 1.5), (8, 2), (10, 2), (12, 2), (15, 2), (20, 2), (20, 3), (25, 3), (30, 3), (40, 3), (50, 3)):
        outer = d + 2 * section
        c.add(_SEALS, "Joints_toriques", "JOINT-TORIQUE", "METRIQUE", f"{d}x{mm(section)}", "o_ring", _box(outer, outer, section),
              "Taille métrique courante du commerce.", d=d, section=section)
    for d, D in ((8, 22), (10, 22), (10, 26), (12, 24), (12, 28), (15, 26), (15, 30), (16, 30), (20, 35), (20, 40), (25, 40), (25, 47), (30, 47), (30, 52), (35, 52)):
        c.add(_SEALS, "Joints_SPI", "JOINT-A-LEVRE", "ISO6194", f"{d}x{D}x7", "lip_seal", _box(D, D, 7), "Section intérieure simplifiée, sans ressort.",
              d=d, D=D, b=7)
    for size, d, D in ((15, 22, 51), (20, 27, 61), (25, 34, 71), (32, 43, 82), (40, 49, 92), (50, 61, 107)):
        c.add(_SEALS, "Joints_plats", "JOINT-PLAT", "EN1514-1-IBC", f"DN{size}-PN10-40_{d}x{D}x2", "washer", _box(D, D, 2) + _bore(d), "Épaisseur usuelle de 2 mm.",
              d=d, D=D, h=2)
    for d, D, h in ((8, 11.5, 1), (10, 13.5, 1), (12, 15.5, 1.5), (14, 18, 1.5), (16, 20, 1.5), (18, 22, 1.5), (22, 27, 1.5)):
        c.add(_SEALS, "Joints_plats", "JOINT-PLAT", "DIN7603", f"{d}x{mm(D)}x{mm(h)}", "washer", _box(D, D, h) + _bore(d), d=d, D=D, h=h)


def catalog(ctx: JobContext | None = None) -> list[Candidate]:
    result = _Catalog()
    for fill in (_bearings, _guides, _fasteners, _gears, _pulleys, _ball_screws, _springs, _seals):
        fill(result)
    return result.items
