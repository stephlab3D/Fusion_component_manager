"""Classement des pièces de step.parts dans la collection.

Une règle reçoit la fiche de la source et renvoie (famille, sous-famille, préfixe, référence, dimensions, cotes attendues).
Une famille sans règle n'entre pas dans la collection : outils de découpe, gabarits de perçage, électronique,
visserie en pouces.
"""
from __future__ import annotations

import re

from collection import standards as std
from collection.candidate import Candidate, mm

F1, F2, F3, F4, F5, F6 = ("01_ROULEMENTS", "02_GUIDAGES_LINEAIRES", "03_VIS_ET_FIXATIONS", "04_ARBRES_ET_AXES",
                          "05_ENGRENAGES", "06_POULIES_ET_COURROIES")
F7, F8, F9, F10 = ("07_VIS_A_BILLES_ET_TRANSMISSION", "08_MOTEURS", "09_REDUCTEURS", "10_PROFILES_ET_STRUCTURES")
F13, F16, F17, F18 = ("13_CHARNIERES_ET_FERMETURES", "16_ROBOTIQUE", "17_OUTILLAGE_ET_MACHINE", "18_COMPOSANTS_DIVERS")
CATEGORIES = ("bearing", "motion", "fastener", "pin", "spacer", "power-transmission", "actuator", "profile",
              "mechanical-hardware", "thermal")

BOX, BORE, LARGEST = "cote", "cylindre", "max"


def _box(*values) -> list:
    return [(BOX, float(v)) for v in values if v]


def _bore(*values) -> list:
    return [(BORE, float(v)) for v in dict.fromkeys(values) if v]


def _words(text: str) -> str:
    """« set_screw hub » -> « SET-SCREW-HUB »"""
    return re.sub(r"[^A-Za-z0-9.]+", "-", text).strip("-").upper()


def _num(pattern: str, text: str) -> str:
    match = re.search(pattern, text)
    return mm(match[1]) if match else ""


def _standard(item: dict, default: str) -> str:
    return ((item.get("standard") or {}).get("designation") or default).replace(" ", "")


# --- roulements et guidages -------------------------------------------------
def ball_bearing(i, a, name):
    code = re.search(r"\b(F?(?:MR)?\d{2,4})(?=[\s\-,Z]|$)", name)[1]
    seal = {"zz": "ZZ", "2rs": "2RS"}.get(str(a.get("sealType", "")).lower(),
                                          "2RS" if "2RS" in name else "ZZ" if "ZZ" in name else "")
    dims = (a["boreMm"], a["outerDiameterMm"], a["widthMm"]) if "boreMm" in a else \
        std.BEARINGS.get(code.lstrip("F"), ())
    folder = "Roulements_etanches" if seal == "2RS" else \
        "Roulements_minatures" if dims and dims[0] < 10 else "Roulements_radiaux"
    expected = []
    if dims:                                 # à collerette, l'encombrement dépasse le diamètre nominal
        expected = _bore(dims[0]) + (_box(dims[2]) if code.startswith("F") else _box(dims[1], dims[1], dims[2]))
    return F1, folder, "ROULEMENT", f"{code}-{seal}" if seal == "2RS" else code + seal, "x".join(map(mm, dims)), expected


def linear_bearing(i, a, name):
    if kind := a.get("housingKind"):
        d, outer, length = a["boreMm"], a["outerDiameterMm"], a["lengthMm"]
        if kind == "pillow_block":
            return F2, "Guidages_cylindriques", "PALIER", f"LM{mm(d)}UU-BLOC", f"{mm(d)}mm", _bore(d)
        dims = f"{mm(d)}x{mm(outer)}x{mm(length)}"
        if kind == "straight":
            return F2, "Douilles_LM", "GUIDAGE", f"LM{mm(d)}UU", dims, _bore(d) + _box(outer, outer, length)
        return F2, "Douilles_a_billes", "DOUILLE", f"LM{mm(d)}UU-BRIDE-RONDE", dims, _bore(d) + _box(length)
    ref = name.split()[0]
    d = int(re.search(r"\d+", ref)[0])
    outer, length = std.BALL_BUSHES[d]
    if ref.startswith("LMK"):
        return F2, "Douilles_a_billes", "DOUILLE", ref, f"{d}mm", _bore(d)
    return F2, "Douilles_LM", "GUIDAGE", ref, f"{d}x{outer}x{length}", _bore(d) + _box(outer, outer, length)


def linear_slide(i, a, name):
    if "placeholder" in name or "/" in name:
        return None                          # pièce configurable sans cote définie
    ref = name.split()[0]
    if "rail" in name:
        return F2, "Rails_MGN", "RAIL", ref, "", _box(std.RAIL_WIDTH.get(ref))
    return F2, "Patins_lineaires", "PATIN", ref, "", _box(*std.CARRIAGES.get(ref, ()))


def profile_rail(i, a, name):
    rail = a["railProfile"]
    return (F2, f"Rails_{rail[:3]}", "RAIL", rail, f"{mm(a['lengthMm'])}mm",
            _box(a["lengthMm"], std.RAIL_WIDTH[rail]))


def carriage(i, a, name):
    ref = f"{a['rail']}{a['carriageStyle']}" if a["rail"].startswith("MGN") else f"{a['rail']}-{a['carriageStyle']}"
    return F2, "Patins_lineaires", "PATIN", ref, "", _box(*std.CARRIAGES.get(ref, ()))


def shaft_support(i, a, name):
    d = a.get("shaftDiameterMm") or a.get("boreDiameterMm")
    return F2, "Guidages_cylindriques", "SUPPORT", f"{a.get('supportStyle') or 'SK'}{mm(d)}", f"{mm(d)}mm", _bore(d)


def bearing_block(i, a, name):
    d = a["shaftDiameterMm"]
    series = re.match(r"[a-z]+", name)[0].upper().replace("SBRUU", "SBR")
    return F2, "Guidages_cylindriques", "PALIER", f"{series}{mm(d)}UU", f"{mm(d)}mm", _bore(d)


def round_rail(i, a, name):
    d, length = a["shaftDiameterMm"], a["lengthMm"]
    return F2, "Guidages_cylindriques", "RAIL", f"SBR{mm(d)}", f"{mm(length)}mm", _box(length) + _bore(d)


def drawer(i, a, name):
    kind = {"light": "LEGERE", "medium": "MOYENNE", "heavy": "LOURDE"}[name.split()[2]]
    length = a["closedLengthMm"]
    return F2, "Rails_de_precision", "GLISSIERE-TIROIR", kind, f"{mm(length)}mm", _box(length)


def rail_stop(i, a, name):
    kind = {"linear rail end stop": "BUTEE", "linear adjustable hard stop": "BUTEE-REGLABLE",
            "linear limit switch flag": "DRAPEAU-FIN-COURSE"}[re.sub(r"\s*\d+\s*mm.*", "", name)]
    return F2, "Rails_de_precision", "ACCESSOIRE-RAIL", kind, f"{_num(r'(\d+)\s*mm', name)}mm", []


# --- visserie ---------------------------------------------------------------
def _screw(folder, default, heads):
    def rule(i, a, name):
        if "lengthMm" not in a:
            return None
        head, ref = heads.get(a["thread"]), _standard(i, default)
        if i["family"].startswith("low-head"):   # la source les range par erreur sous ISO 7380
            ref = default
            head = (a["headDiameterMm"], a["headHeightMm"]) if "headHeightMm" in a else None
        length = a["lengthMm"]
        expected = _box(length + head[1], head[0]) if head else _box(length)
        return F3, folder, "VIS", ref, f"{a['thread']}x{mm(length)}", expected
    return rule


def _nut(default, sizes=None):
    def rule(i, a, name):
        return F3, "Ecrous_ISO4032", "ECROU", _standard(i, default), a["thread"], _box(*(sizes or {}).get(a["thread"], ()))
    return rule


def extrusion_nut(i, a, name):
    kind = {"Drop-in": "INSERTION", "Roll-in": "ROULANT", "Slide-in": "COULISSANT", "Hammer": "MARTEAU"}[name.split()[0]]
    return F10, "Connecteurs", "ECROU-PROFILE", f"{kind}-RAINURE{_num(r'slot=([\d.]+)', name)}", a["thread"], []


def _washer(default, sizes=None):
    def rule(i, a, name):
        ref = _standard(i, default)
        outer = a.get("outerDiameterMm")
        if not outer:
            chosen = {} if ref.startswith("DIN440") else sizes if sizes is not None else \
                std.WASHER if ref in ("ISO7089", "ISO7090", "DIN125", "ISO7091") else {}
            outer = chosen.get(a["thread"])
        return F3, "Rondelles", "RONDELLE", ref, a["thread"], _box(outer, outer)
    return rule


def ring(i, a, name):
    return F4, "Bagues", "CIRCLIPS", "DIN471", f"{a['thread'][1:]}mm", []


def _rod(reference, prefix):
    def rule(i, a, name):
        return F3, "Goujons", prefix, reference, f"{a['thread']}x{mm(a['lengthMm'])}", _box(a["lengthMm"])
    return rule


def insert(i, a, name):
    return F3, "Inserts_filetes", "INSERT", "A-CHAUD", f"{a['thread']}-{'LONG' if 'long' in name else 'COURT'}", []


def standoff(i, a, name):
    shape = {"hex": "HEXAGONALE", "round": "RONDE"}.get(a.get("bodyShape") or a.get("shape"), "")
    # Le champ « gender » de la source est faux pour les modèles femelle-femelle : l'identifiant fait foi.
    gender = "FF" if "female_female" in i["id"] else "MF"
    length = a.get("bodyLengthMm") or a["lengthMm"]
    return (F3, "Entretoises", "ENTRETOISE", "-".join(filter(None, (shape, gender))), f"{a['thread']}x{mm(length)}",
            _box(length) if gender == "FF" else [])


def spacer(i, a, name):
    length = a["lengthMm"]
    return F3, "Entretoises", "ENTRETOISE", "LISSE", f"{a['clearanceFor']}x{mm(length)}", _box(length)


def wuerth(i, a, name):
    if not a.get("manufacturer"):
        return None
    series, reference = re.search(r"W[AP]-[A-Z]+", name)[0], re.search(r"\b(\d{7,12})\b", name)[1]
    size = re.search(r"(M[\d.]+|\d[\d.]*mm) H", name)
    dims = "x".join(filter(None, (size[1] if size else "", f"H{_num(r' H([\d.]+)', name)}")))
    return F3, "Entretoises", "ENTRETOISE", f"{series}-{reference}", dims, []


def _pin(prefix, default):
    def rule(i, a, name):
        return (F4, "Axes", prefix, _standard(i, default), f"{mm(a['diameterMm'])}x{mm(a['lengthMm'])}",
                _box(a["lengthMm"]))
    return rule


def dowel(i, a, name):
    d, length = a["diameterMm"], a["lengthMm"]
    return F4, "Axes", "GOUPILLE", _standard(i, "CYLINDRIQUE"), f"{mm(d)}x{mm(length)}", _box(length, d)


# --- arbres -----------------------------------------------------------------
def shaft(i, a, name):
    d, length = a["diameterMm"], a["lengthMm"]
    return F4, "Arbres_lisses", "ARBRE", f"D{mm(d)}", f"{mm(length)}mm", _box(length, d, d)


def key(i, a, name):
    if "cutter" in name:
        return None                          # outil de découpe, pas une clavette
    w, h, length = a["widthMm"], a["heightMm"], a["lengthMm"]
    return F4, "Clavettes", "CLAVETTE", "PARALLELE", f"{mm(w)}x{mm(h)}x{mm(length)}", _box(w, h, length)


def collar(i, a, name):
    d = a["boreMm"]
    kind = "VIS-PRESSION" if "set_screw" in i["id"] else "DEUX-PIECES" if "two_piece" in i["id"] else "FENDUE"
    return F4, "Bagues", "BAGUE-ARRET", kind, f"{mm(d)}mm", _bore(d)


# --- engrenages -------------------------------------------------------------
def spur(i, a, name):
    m, z, b = a["module"], a["teeth"], a.get("boreMm")
    return (F5, "Engrenages_droits", "ENGRENAGE", f"MODULE{mm(m)}", f"{z}DENTS-AL{mm(b)}",
            [(LARGEST, m * (z + 2)), *_box(a.get("widthMm")), *_bore(b)])


def _gear(folder, prefix):
    def rule(i, a, name):
        m, z = a["module"], a["teeth"]
        return F5, folder, prefix, f"MODULE{mm(m)}", f"{z}DENTS", [(LARGEST, m * (z + 2))]
    return rule


def rack(i, a, name):
    length = a["lengthMm"]
    return (F5, "Cremailleres", "CREMAILLERE", f"MODULE{mm(a['module'])}", f"{mm(length)}mm",
            _box(length, a["widthMm"]))


# --- courroies et chaînes ---------------------------------------------------
def timing_pulley(i, a, name):
    profile, bore = a["beltProfile"], a.get("boreMm")
    folder = "Poulies_HTD" if profile.startswith("HTD") else \
        "Poulies_MXL_XL" if profile in ("MXL", "XL") else f"Poulies_{profile}"
    if not bore:
        return F6, folder, "POULIE", f"{profile}-{a.get('variant') or _words(name)}", "", []
    return (F6, folder, "POULIE", profile, f"{a['teeth']}T_{mm(a['beltWidthMm'])}mm_AL{mm(bore)}", _bore(bore))


def idler(i, a, name):
    kind = {"smooth_idler": "LISSE", "toothed_idler": "DENTE", "flanged_smooth_idler": "LISSE-FLASQUE",
            "flanged_toothed_idler": "DENTE-FLASQUE"}[a["idlerKind"]]
    return (F6, "Galets_tendeurs", "GALET", f"{a['beltProfile']}-{kind}",
            f"{mm(a['beltWidthMm'])}mm_AL{mm(a['boreMm'])}", _bore(a["boreMm"]))


def _belt_part(prefix, attribute):
    kinds = {"flat_clamp": "PLATE", "toothed_clamp": "DENTEE", "foldback_clamp": "REPLI",
             "eccentric_idler_block": "EXCENTRIQUE", "sliding_idler_block": "COULISSANT", "screw_adjust_tensioner": "A-VIS"}

    def rule(i, a, name):
        kind = kinds.get(a[attribute], _words(a[attribute]))
        return F6, "Courroies_crantees", prefix, f"{a['beltProfile']}-{kind}", f"{mm(a['beltWidthMm'])}mm", []
    return rule


def belt(i, a, name):
    shape, _, rest = name.split("reference ", 1)[1].partition(" ")
    size = f"{mm(a['lengthMm'])}mm" if "lengthMm" in a else _words(rest)
    return (F6, "Courroies_crantees", "COURROIE", f"{a['beltProfile']}-{shape.upper().replace('STRAIGHT', 'DROITE')}", size,
            _box(a.get("lengthMm")))


def chain(i, a, name):
    length = a["lengthMm"]
    return F6, "Chaines_et_pignons", "CHAINE", a["chainSize"].replace("#", "ANSI"), f"{mm(length)}mm", _box(length)


def sprocket(i, a, name):
    return (F6, "Chaines_et_pignons", "PIGNON-CHAINE", a["chainSize"].replace("#", "ANSI"),
            f"{a['teeth']}DENTS_AL{mm(a['boreMm'])}", _bore(a["boreMm"]))


def belt_pulley(i, a, name):
    kind = {"v_belt_A": "TRAPEZOIDALE-A", "v_belt_B": "TRAPEZOIDALE-B", "round_belt": "COURROIE-RONDE",
            "flat_belt": "COURROIE-PLATE"}[a["pulleyType"]]
    d, bore = a["outsideDiameterMm"], a["boreMm"]
    return F6, "Poulies_a_gorges", "POULIE", kind, f"D{mm(d)}_AL{mm(bore)}", [(LARGEST, d), *_bore(bore)]


# --- transmission -----------------------------------------------------------
def ball_screw(i, a, name):
    if "ballScrew" not in a:
        ref, _, part = name.partition(" ")
        kind = {"ball nut": "ECROU-A-BILLES", "flange ball nut": "ECROU-A-BILLES-BRIDE", "nut housing": "SUPPORT-ECROU-A-BILLES"}
        return F7, "Ecrous_a_billes", kind.get(part, _words(part)), ref.upper(), "", []
    ref, length = a["ballScrew"], a["lengthMm"]
    folder = f"Vis_{ref}" if ref in ("SFU1204", "SFU1605", "SFU2005", "SFU2505") else "Vis_a_billes_autres"
    return F7, folder, "VIS-A-BILLES", ref, f"{mm(length)}mm", _box(length) + _bore(int(ref[3:5]))


def lead_screw(i, a, name):
    length = a["lengthMm"]
    return (F7, "Vis_trapezoidales", "VIS-TRAPEZOIDALE", f"{a['screw']}-PAS{mm(a['leadMm'])}", f"{mm(length)}mm",
            _box(length))


def lead_nut(i, a, name):
    kind = {"round_nut": "ROND", "flange_nut": "FLASQUE", "anti_backlash_nut": "ANTI-JEU",
            "polymer_nut": "POLYMERE"}[a["nutStyle"]]
    return F7, "Vis_trapezoidales", "ECROU-TRAPEZOIDAL", f"{a['screw']}-PAS{mm(a['leadMm'])}-{kind}", "", []


def screw_support(i, a, name):
    ref = name.split()[0].upper()
    folder = f"Supports_{ref[:2]}" if ref[:2] in ("BK", "BF") else "Supports_FK_FF"
    return F7, folder, "SUPPORT", ref, "", _box(*std.SCREW_SUPPORTS.get(ref, ()))


def coupling(i, a, name):
    kind = {"beam_coupling": "HELICOIDAL", "jaw_coupling": "A-MACHOIRES", "oldham_coupling": "OLDHAM",
            "bellows_coupling": "SOUFFLET", "rigid_clamp_coupling": "RIGIDE-PINCE", "rigid_clamp": "RIGIDE-FENDU",
            "flexible_beam": "HELICOIDAL-COURT"}.get(a.get("couplingKind") or a.get("couplerStyle")) \
        or ("SOUPLE" if a.get("flexible") else "RIGIDE-VIS")
    one, two = a["bore1Mm"], a["bore2Mm"]
    return F7, "Accouplements", "ACCOUPLEMENT", kind, f"{mm(one)}x{mm(two)}", _bore(one, two)


def joint(i, a, name):
    return F7, "Accouplements", "CARDAN", "", f"{mm(a['boreMm'])}mm", _bore(a["boreMm"])


def hub(i, a, name):
    if "wheel" in name:
        kind = {"plain": "PLEINE", "omni": "OMNI", "mecanum": "MECANUM"}[name.split()[0]]
        d = a["outsideDiameterMm"]
        return F16, "Composants_robot", "ROUE", kind, f"D{mm(d)}", [(LARGEST, d)]
    kind = {"set_screw_hub": "VIS-PRESSION", "clamp_hub": "FENDU", "flanged_hub": "FLASQUE",
            "taper_lock_style_hub": "CONIQUE"}[a["hubStyle"]]
    return (F7, "Moyeux_et_embrayages", "MOYEU", kind, f"AL{mm(a['boreMm'])}_ENTRAXE{mm(a['boltCircleMm'])}",
            _bore(a["boreMm"]))


def clutch(i, a, name):
    kind = {"friction clutch": "EMBRAYAGE-FRICTION", "dog clutch": "EMBRAYAGE-CRABOTS", "shaft brake": "FREIN-ARBRE",
            "electromagnetic clutch": "EMBRAYAGE-ELECTROMAGNETIQUE",
            "disc brake": "ETRIER-FREIN"}[" ".join(name.split()[:2])]
    return F7, "Moyeux_et_embrayages", kind, "", f"AL{mm(a['boreMm'])}", []


# --- moteurs ----------------------------------------------------------------
def nema(i, a, name):
    frame = a["nemaFrame"]
    side, axis = a.get("frameMm") or {"NEMA34": 86}[frame], a.get("shaftDiameterMm") or 0
    folder = frame if frame in ("NEMA17", "NEMA23", "NEMA34") else "Moteurs_pas_a_pas"
    return (F8, folder, "MOTEUR", frame, f"{mm(side)}x{mm(side)}x{mm(a['bodyLengthMm'])}{f'_AXE{mm(axis)}' if axis else ''}",
            _box(side, side) + _bore(axis))


def linear_actuator(i, a, name):
    return F8, "Motorisations", "VERIN-ELECTRIQUE", name.split()[2].upper(), f"COURSE{mm(a['strokeMm'])}", []


def servo_envelope(i, a, name):
    return F8, "Servomoteurs", "SERVO", _words(a["servoKind"].replace("_envelope", "").replace("_servo", "")), "", []


def actuator(i, a, name):
    maker, family = a.get("manufacturer", ""), i["family"]
    if family in ("sparkfun", "adafruit"):
        return None                          # SparkFun : pièce non décrite ; Adafruit : pris à la source, avec le F3D
    text = f"{name} {i.get('description', '')}".lower()
    title = re.sub(rf"^{re.escape(maker)}\s+", "", name, flags=re.I)
    ref = re.sub(r"\s+(motor|actuator|servo|joint|strain wave|harmonic|robotic|direct-drive|frameless|gimbal)\b.*", "", title,
                 flags=re.I).strip()
    if "official" in text:
        ref += "-OFFICIEL"
    if "strain wave" in text or "reducer" in text:
        return F9, "Reducteurs_mecaniques", "REDUCTEUR", ref, "", []
    if family == "qb-robotics":
        return F16, "Pinces", "PINCE", ref, "", []
    if family in ("feetech", "emax", "futaba", "generic", "springrc") or "servo" in text:
        return F8, "Servomoteurs", "SERVO", ref, "", []
    if family == "hebi-robotics":
        return F16, "Articulations", "ACTIONNEUR", ref, "", []
    return F8, "Motorisations", "MOTEUR", ref, "", []


# --- profilés ---------------------------------------------------------------
def extrusion(i, a, name):
    if "lengthMm" not in a or not a.get("widthMm"):
        return None
    w, h, length = a["widthMm"], a["heightMm"], a["lengthMm"]
    base = f"{a.get('baseProfileId') or ''} {a['profileSeries']}".lower()
    v_slot = "vslot" in base.replace("-", "").replace("_", "") or i["family"].startswith("v-slot")
    series = f"{int(min(w, h)):02d}{int(max(w, h)):02d}"
    folder = f"Profiles_aluminium_{series}" if series in ("2020", "3030", "4040", "4080") else "Profiles_aluminium_autres"
    slot = re.search(r"slot_?(\d+)", base) or re.search(r"slot[ -]?(\d+)", name)
    slot = slot[1] if slot else mm(a["slotSizeMm"]) if a.get("slotSizeMm") else ""
    variant = re.search(r"\b([ABI])-type", name)
    ref = "-".join(filter(None, (series, "V-SLOT" if v_slot else "", variant[1] if variant else "",
                                 "LEGER" if re.search(r"40[48]0l", base) else "", "ITEM" if "Item" in name else "", f"RAINURE{slot}" if slot else "")))
    return F10, folder, "PROFILE", f"MAKERBEAM-{series}" if a.get("profileSystem") == "MakerBeam" else ref, f"{mm(length)}mm", _box(w, h, length)


def makerbeam(i, a, name):
    if "lengthMm" in a and "widthMm" in a:
        return extrusion(i, a, name)
    return F10, "Equerrages", "EQUERRE", _words(a.get("model", name)), "", []


def bracket(i, a, name):
    family, variant = a["bracketFamily"], a["variant"]
    series = re.search(r"\d{4}", f"{variant} {family}")
    words = _words(re.sub(r"profile=\d+,?", "", variant))
    motor = "motor" in family or "nema" in variant
    plate = "plate" in variant or family.startswith("joining_plate")
    folder = "Supports" if motor else "Equerrages" if plate else "Equerres"
    prefix = "SUPPORT-MOTEUR" if motor else "PLAQUE" if plate else "EQUERRE"
    return F10, folder, prefix, "-".join(filter(None, (series[0] if series and not motor else "", words))), "", []


def accessory(i, a, name):
    kind = {"plastic_end_cap": "EMBOUT", "profile_cover_strip": "COUVRE-RAINURE", "anchor_fastener": "ANCRAGE",
            "inside_corner_connector": "CONNECTEUR-ANGLE"}[a["accessory"]]
    return F10, "Connecteurs", kind, f"PROFILE-{a['profileSeries']}", "", []


def _named(folder, prefix):
    """Famille peu nombreuse : la référence reprend le nom de la source."""
    def rule(i, a, name):
        return F10, folder, prefix, _words(name), "", []
    return rule


# --- quincaillerie ----------------------------------------------------------
def handle(i, a, name):
    if "diameterMm" in a:
        kind = {"handwheel_plain": "VOLANT", "handwheel_with_crank": "VOLANT-MANIVELLE", "crank_handle": "MANIVELLE"}[a["style"]]
        return F13, "Poignees", kind, "", f"D{mm(a['diameterMm'])}", []
    kind = {"pull": "TIRAGE", "folding": "PLIANTE", "recessed": "ENCASTREE"}[name.split()[0]]
    return F13, "Poignees", "POIGNEE", kind, f"ENTRAXE{_num(r'spacing([\d.]+)', name)}", []


def knob(i, a, name):
    kind = {"star_knob": "ETOILE", "clamping_knob": "SERRAGE", "thumb_knob": "MOLETE", "round_knob": "ROND",
            "tri_lobe_knob": "TRILOBE"}.get(a.get("knobStyle"))
    if not kind:
        return None                          # boutons de potentiomètre
    return F13, "Poignees", "BOUTON", kind, f"{a['internalThread']}_D{mm(a['outsideDiameterMm'])}", []


def hinge(i, a, name):
    if "piano" in name:
        return F13, "Charnieres", "CHARNIERE", "PIANO", f"{mm(a['lengthMm'])}mm", _box(a["lengthMm"])
    kind = {"butt_hinge": "PLATE", "lift_off_hinge": "DEGONDABLE", "friction_hinge": "FRICTION",
            "concealed_hinge": "INVISIBLE"}[a["hingeStyle"]]
    return F13, "Charnieres", "CHARNIERE", kind, re.search(r"\d+x\d+", name)[0], []


def latch(i, a, name):
    words = name.split()
    kind, folder = {"ball catch": ("LOQUETEAU-BILLE", "Fermetures"), "cam latch": ("VERROU-CAME", "Verrous"),
                    "draw latch": ("GRENOUILLERE", "Fermetures"), "magnetic catch": ("LOQUETEAU-MAGNETIQUE", "Fermetures"),
                    "quarter turn": ("VERROU-QUART-TOUR", "Verrous"),
                    "toggle latch": ("SAUTERELLE", "Fermetures")}[" ".join(words[:2])]
    return F13, folder, kind, {"small": "PETIT", "medium": "MOYEN", "large": "GRAND"}[words[-1]], "", []


def caster(i, a, name):
    kind = {"fixed": "FIXE", "swivel": "PIVOTANTE", "locking": "PIVOTANTE-FREIN", "leveling": "REGLABLE"}[name.split()[0]]
    d = a["wheelDiameterMm"]
    return F18, "Roulettes", "ROULETTE", kind, f"D{mm(d)}", _bore(d)


def foot(i, a, name):
    kind = {"leveling_foot": "STANDARD", "swivel_leveling_foot": "ARTICULE",
            "rubber_pad_leveling_foot": "CAOUTCHOUC"}[a["style"]]
    d = a["footDiameterMm"]
    return F18, "Pieds_reglables", "PIED", kind, f"{a['thread']}_D{mm(d)}", _bore(d)


def isolator(i, a, name):
    d = a["rubberDiameterMm"]
    return F18, "Silentblocs", "SILENTBLOC", a["thread"], f"D{mm(d)}", _bore(d)


def rubber(i, a, name):
    kind = {"adhesive_rubber_foot": "ADHESIF", "screw_mounted_rubber_foot": "VISSE", "hemispherical_bumper": "HEMISPHERIQUE",
            "cylindrical_bumper": "CYLINDRIQUE"}[a["style"]]
    return F18, "Silentblocs", "PIED-CAOUTCHOUC", kind, f"{mm(a['diameterMm'])}x{mm(a['heightMm'])}", _box(a["heightMm"])


def strut(i, a, name):
    kind = {"dashpot": "AMORTISSEUR", "gas_strut": "VERIN-GAZ"}[a["kind"]]
    return F18, "Amortisseurs", kind, "", f"COURSE{mm(a['strokeMm'])}", []


def fan(i, a, name):
    s, t = a["frameSizeMm"], a["thicknessMm"]
    return F18, "Ventilateurs", "VENTILATEUR", "AXIAL", f"{mm(s)}x{mm(s)}x{mm(t)}", _box(s, s, t)


def plunger(i, a, name):
    kind = {"ball": "BILLE", "indexing": "INDEXAGE", "spring": "RESSORT"}[name.split()[0]]
    return F17, "Accessoires_machine", "POUSSOIR", kind, a["thread"], []


def motor_bracket(i, a, name):
    kind = {"l_bracket": "EQUERRE", "face_mount_plate": "PLAQUE", "adjustable_mount_plate": "PLAQUE-REGLABLE",
            "right_angle_mount": "ANGLE-DROIT"}[a["bracketStyle"]]
    return F16, "Supports_moteurs", "SUPPORT-MOTEUR", f"{a['motorFrame'].upper()}-{kind}", "", []


def spindle(i, a, name):
    return F17, "Brides", "BRIDE-BROCHE", "", f"D{_num(r' d([\d.]+)', name)}", []


RULES = {
    "deep-groove-ball-bearing": ball_bearing, "flanged-ball-bearing": ball_bearing, "linear-bearing": linear_bearing,
    "linear-bearing-housing": linear_bearing, "linear-slide": linear_slide, "profile-linear-rail": profile_rail,
    "linear-rail-carriage": carriage, "round-shaft-support": shaft_support, "shaft-support": shaft_support,
    "linear-bearing-block": bearing_block, "supported-round-rail": round_rail, "drawer-slide": drawer,
    "rail-end-stops-travel-limit-flags": rail_stop,
    "socket-head-cap-screw": _screw("Vis_CHC_ISO4762", "ISO4762", std.SOCKET_HEAD),
    "low-head-socket-cap-screw": _screw("Vis_CHC_ISO4762", "CHC-TETE-BASSE", {}),
    "button-head-screw": _screw("Vis_CHC_ISO4762", "ISO7380", std.BUTTON_HEAD),
    "countersunk-screw": _screw("Vis_Tete_fraisee", "ISO10642", {}),
    "hex-head-cap-screw": _screw("Vis_Tete_hexagonale", "ISO4017", std.HEX_HEAD),
    "set-screw": _screw("Vis_sans_tete", "SANS-TETE", {}),
    "hex-nut": _nut("ISO4032", std.HEX_NUT), "thin-jam-nut": _nut("ISO4035"), "square-nut": _nut("DIN557"),
    "cap-nut": _nut("DIN1587"), "flange-nut": _nut("EMBASE"), "nylon-nut": _nut("FREIN-NYLON"),
    "nyloc-nut": _nut("NYLOC"), "all-metal-nut": _nut("FREIN-METAL"), "extrusion-nut": extrusion_nut,
    "flat-washer": _washer("ISO7089"), "large-washer": _washer("ISO7093", std.LARGE_WASHER),
    "spring-washer": _washer("DIN127", {}), "tab-washer": _washer("DIN463", {}), "split-lock-washer": _washer("FENDUE"),
    "wave-washer": _washer("ONDULEE"), "curved-spring-washer": _washer("CINTREE"),
    "disc-spring-washer": _washer("BELLEVILLE"), "external-tooth-washer": _washer("EVENTAIL"), "retaining-ring": ring,
    "metric-threaded-rod": _rod("FILETEE", "TIGE"), "double-ended-stud": _rod("DOUBLE", "GOUJON"),
    "heat-set-insert": insert, "threaded-standoff": standoff, "hex-standoff": standoff, "round-spacer": spacer,
    "pcb-mounting-hardware": wuerth, "dowel-pin": dowel, "slotted-spring-pin": _pin("GOUPILLE", "ISO8752"),
    "clevis-pin": _pin("AXE", "CHAPE"), "cotter-pin": _pin("GOUPILLE", "ISO1234"),
    "ground-shaft": shaft, "machine-key": key, "shaft-collar": collar,
    "spur": spur, "bevel-gear-45deg": _gear("Engrenages_coniques", "ENGRENAGE-CONIQUE-45DEG"),
    "miter-gear-1to1": _gear("Engrenages_coniques", "ENGRENAGE-CONIQUE-1-1"),
    "worm-wheel": _gear("Roues_dentees", "ROUE-VIS-SANS-FIN"), "gear-rack": rack,
    "timing-pulley": timing_pulley, "timing-idler": idler, "belt-clamp": _belt_part("BRIDE-COURROIE", "clampStyle"),
    "belt-tensioner": _belt_part("TENDEUR", "tensionerStyle"), "belt-reference": belt, "chain-reference": chain,
    "roller-chain-sprocket": sprocket, "belt-pulley": belt_pulley,
    "ball-screw": ball_screw, "lead-screw": lead_screw, "lead-screw-nut": lead_nut, "screw-end-support": screw_support,
    "shaft-coupling": coupling, "flexible-shaft-coupling": coupling, "shaft-coupler": coupling,
    "small-shaft-universal-joints": joint, "shaft-hub": hub, "clutch-brake-envelope": clutch,
    "nema-stepper-motor": nema, "linear-actuator": linear_actuator, "generic-servo": servo_envelope,
    "t-slot-extrusion": extrusion, "v-slot-extrusion": extrusion, "makerbeam": makerbeam, "extrusion-bracket": bracket,
    "extrusion-accessory": accessory, "v-slot-plates-and-brackets": _named("Equerrages", "PLAQUE"),
    "v-wheels-and-spacers": _named("Connecteurs", "ACCESSOIRE"),
    "handle": handle, "control-knob": knob, "hinge": hinge, "latch": latch, "caster": caster, "leveling-foot": foot,
    "vibration-isolator": isolator, "rubber-foot": rubber, "dashpot-gas-strut-envelopes": strut, "axial-fan": fan,
    "spring-ball-indexing-plungers": plunger, "nema-bracket": motor_bracket, "spindle-mount-rings": spindle,
}

_LICENSES = (("gitlab.com/kicad", "CC-BY-SA 4.0 avec exception KiCad"), ("freecad-library", "CC-BY 3.0 (FreeCAD-library)"),
             ("adafruit_cad_parts", "MIT (Adafruit)"), ("sparkfun", "CC-BY-SA 4.0 (SparkFun)"))


# --- tri --------------------------------------------------------------------
# Une partie du catalogue est générée en série. Le 13/12/2026, chaque série a été téléchargée, mesurée et regardée :
# celles-ci portent une référence sans en avoir la forme ou les cotes, et n'entrent pas dans la collection.
_SHAPELESS = "simple bloc ou cylindre, sans les formes de la pièce"
_WRONG = "cotes différentes de la référence normalisée"
_REJECTED = {
    **dict.fromkeys((
        "timing-idler", "belt-clamp", "belt-tensioner", "belt-reference", "spur", "gear-rack", "bevel-gear-45deg",
        "miter-gear-1to1", "worm-wheel", "roller-chain-sprocket", "chain-reference", "belt-pulley", "shaft-hub",
        "small-shaft-universal-joints", "clutch-brake-envelope", "shaft-coupling", "lead-screw-nut", "screw-end-support",
        "linear-actuator", "control-knob", "hinge", "latch", "handle", "leveling-foot", "rubber-foot", "caster",
        "spring-ball-indexing-plungers", "vibration-isolator", "dashpot-gas-strut-envelopes", "spindle-mount-rings",
        "nema-bracket", "v-wheels-and-spacers", "v-slot-plates-and-brackets", "rail-end-stops-travel-limit-flags",
        "drawer-slide", "double-ended-stud", "clevis-pin", "cotter-pin", "cable-gland-grommet"), _SHAPELESS),
    **dict.fromkeys(("profile-linear-rail", "linear-rail-carriage", "round-shaft-support", "supported-round-rail",
                     "linear-bearing-block", "ball-screw"), _WRONG),
    **dict.fromkeys(("thermal-pad", "heat-spreader", "peltier-module", "project-box", "din-rail-enclosure"),
                    "cotes différentes de celles annoncées (largeur presque nulle)"),
}
# Modèles simplifiés malgré tout fidèles à leurs cotes normalisées.
_FAITHFUL = {"deep-groove-ball-bearing", "linear-bearing", "linear-bearing-housing", "set-screw", "nema-stepper-motor", "axial-fan",
             "pcb-support", "pcb-card-guide"}
# Séries dont la longueur réelle est le double de celle annoncée par la source.
_DOUBLED = {"ground-shaft", "metric-threaded-rod", "dowel-pin", "slotted-spring-pin"}


def _rejection(item: dict, simplified: bool) -> str:
    family, a = item["family"], item["attributes"]
    if family == "timing-pulley" and "boreMm" in a:
        return _SHAPELESS                    # ni dents ni alésage débouchant
    if family == "linear-bearing-housing" and a.get("housingKind") != "straight" or \
            family == "nema-stepper-motor" and a.get("nemaFrame") == "NEMA34" or \
            simplified and re.search(r"MR[89]5|\b6003", item["name"]):
        return _WRONG
    if family == "dowel-pin" and "set-screw" in item["name"]:
        return _SHAPELESS
    return _REJECTED.get(family) or (_SHAPELESS if simplified and family not in _FAITHFUL else "")


def _license(item: dict) -> str:
    origin = (item.get("stepSource") or "").lower()
    for text, value in _LICENSES:
        if text in origin:
            return value
    if item["category"] == "actuator" and (item["attributes"].get("manufacturer") or "Generic") != "Generic":
        return "Modèle constructeur diffusé par step.parts : licence non précisée, à vérifier avant redistribution"
    return "MIT (step.parts)"


def candidate(item: dict, rules: dict | None = None) -> Candidate | None:
    """Classe une fiche de l'API step.parts ; None si elle n'a pas sa place dans la collection."""
    attributes, name = item["attributes"], item["name"].replace("_", " ")
    doubled = item["family"] in _DOUBLED and "lengthMm" in attributes
    if doubled:
        attributes = {**attributes, "lengthMm": attributes["lengthMm"] * 2}
    rules = RULES if rules is None else rules
    rule = rules.get(item["family"]) or (actuator if rules is RULES and item["category"] == "actuator" else None)
    result = rule(item, attributes, name) if rule else None
    if result is None:
        return None
    family, subfamily, prefix, reference, dimensions, expected = result
    maker = attributes.get("manufacturer") or {"OpenBuilds V-Slot": "OpenBuilds"}.get(
        attributes.get("profileSystem"), attributes.get("profileSystem") or "")
    simplified = attributes.get("geometryRepresentation") == "analytic simplified" or "envelope" in name
    plain = item["family"] in ("metric-threaded-rod", "lead-screw")
    origin = item.get("stepSource") or item.get("productPage") or ""
    note = " ".join(filter(None, ("Géométrie simplifiée (encombrement et cotes principales)." if simplified else "",
                                  "Filetage non modélisé." if plain else "",
                                  f"La source annonce {mm(item['attributes']['lengthMm'])} mm ; le modèle en mesure le double, "
                                  "le nom donne la longueur réelle." if doubled else "",
                                  f"Origine : {origin}" if origin else "")))
    return Candidate("step.parts", item["id"], item["stepUrl"], item.get("productPage") or item["pageUrl"], _license(item),
                     family, subfamily, prefix, reference, dimensions, "" if maker == "Generic" else maker, title=name,
                     size=item.get("byteSize") or 0, sha256=(item.get("sha256") or "").lower(), expected=expected, note=note,
                     material="Aluminium" if attributes.get("material") == "aluminum" else attributes.get("material") or "",
                     keywords=" ".join([*item.get("tags", ()), *item.get("aliases", ())]).replace("-", " "),
                     rejected=_rejection(item, simplified))
