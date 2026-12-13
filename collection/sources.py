"""Sources de la collection mécanique, et lecture des dépôts commune aux deux collections : toutes autorisent le téléchargement (licences vérifiées le 13/12/2026, voir README).

Chaque source fournit la liste de ses pièces déjà classées. Aucune connexion, aucune clé, aucun contournement.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from urllib.parse import quote

from collection import step_parts_rules
from collection.candidate import Candidate, mm
from collection.step_parts_rules import BORE, BOX, LARGEST
from online.http import OnlineError, read
from online.sources import BlacksmithAI
from services.context import JobContext


# --- step.parts -------------------------------------------------------------
def step_parts(ctx: JobContext, categories=step_parts_rules.CATEGORIES, rules: dict | None = None) -> list[Candidate]:
    """API publique documentée, sans clé : pages de 100 fiches."""
    result = []
    for done, category in enumerate(categories):
        page = 1
        while page:
            ctx.check()
            ctx.progress(done, len(categories), f"step.parts : {category}, page {page}")
            data = json.loads(read(f"https://api.step.parts/v1/parts?category={category}&pageSize=100&page={page}"))
            result += filter(None, (step_parts_rules.candidate(item, rules) for item in data["items"]))
            page = page + 1 if data["hasNextPage"] else 0
    return result


# --- dépôts GitHub : (dépôt, branche, libellé, licence) ----------------------------------------------------------
FREECAD = ("FreeCAD/FreeCAD-library", "master", "FreeCAD-library", "CC-BY 3.0, créditer l'auteur (historique du dépôt FreeCAD-library)")
ADAFRUIT = ("adafruit/Adafruit_CAD_Parts", "main", "Adafruit CAD Parts", "MIT (Adafruit Industries)")


def _github(repository: str, branch: str) -> tuple[str, list[dict]]:
    """Version exacte du dépôt et liste de ses fichiers."""
    commit = json.loads(read(f"https://api.github.com/repos/{repository}/commits/{branch}"))["sha"]
    tree = json.loads(read(f"https://api.github.com/repos/{repository}/git/trees/{commit}?recursive=1"))
    if tree.get("truncated"):
        raise OnlineError(f"Liste incomplète renvoyée par GitHub pour {repository}")
    return commit, [f for f in tree["tree"] if f["type"] == "blob"]


def from_github(repository: str, branch: str, label: str, license: str, rule, ctx: JobContext) -> list[Candidate]:
    ctx.check()
    ctx.progress(0, 0, f"{label} : liste des fichiers")
    commit, files = _github(repository, branch)
    result = []
    for file in files:
        path = file["path"]
        stem, _, extension = path.rsplit("/", 1)[-1].rpartition(".")
        fmt = {"step": "STEP", "stp": "STEP", "f3d": "F3D"}.get(extension.lower())
        found = rule(path, stem) if fmt and file["size"] else None
        if found is None:
            continue
        family, subfamily, prefix, reference, dimensions, maker, expected, note = found
        address = quote(path)
        result.append(Candidate(
            label, path, f"https://raw.githubusercontent.com/{repository}/{commit}/{address}",
            f"https://github.com/{repository}/blob/{commit}/{address}", license, family, subfamily, prefix, reference,
            dimensions, maker, fmt, stem, file["size"], git_sha=file["sha"], expected=expected if fmt == "STEP" else [],
            note=note, material="Acier S235JR" if "S235JR" in path else "", keywords=re.sub(r"[/_\-]+", " ", path)))
    return result


F2, F6, F7, F8, F10 = ("02_GUIDAGES_LINEAIRES", "06_POULIES_ET_COURROIES", "07_VIS_A_BILLES_ET_TRANSMISSION", "08_MOTEURS",
                       "10_PROFILES_ET_STRUCTURES")
F13, F14, F16, F18 = ("13_CHARNIERES_ET_FERMETURES", "14_PNEUMATIQUE", "16_ROBOTIQUE", "18_COMPOSANTS_DIVERS")

# Pièces uniques de FreeCAD-library : fin de chemin -> (famille, sous-famille, préfixe, référence, dimensions, fabricant)
_FREECAD = {
    "FAULHABER_2342L-012CPR.step": (F8, "Moteurs_DC", "MOTEUR-DC", "2342L-012CPR", "", "Faulhaber"),
    "DCMotorEncoder.step": (F8, "Moteurs_DC", "MOTEUR-DC", "AVEC-CODEUR", "", "Mabuchi"),
    "Motor-CC-12V-MITSUMI.step": (F8, "Moteurs_DC", "MOTEUR-DC", "12V", "", "Mitsumi"),
    "Motor-CC-3.3V-WlToy911.step": (F8, "Moteurs_DC", "MOTEUR-DC", "3.3V-911", "", "WLtoys"),
    "Motor-CC-6V-Servo.step": (F8, "Moteurs_DC", "MOTEUR-DC", "6V-SERVO", "", ""),
    "Motor-CC-6V-Servo-2.step": (F8, "Moteurs_DC", "MOTEUR-DC", "6V-SERVO-2", "", ""),
    "Pololu-298_1-6V.step": (F8, "Moteurs_DC", "MOTOREDUCTEUR", "MICRO-298-1-6V", "", "Pololu"),
    "Yellow_gearmotor_L.step": (F8, "Moteurs_DC", "MOTOREDUCTEUR", "TT-COUDE", "", ""),
    "Yellow_gearmotor_straight.step": (F8, "Moteurs_DC", "MOTOREDUCTEUR", "TT-DROIT", "", ""),
    "CQRobot_37D_90to1_64CPR.step": (F8, "Moteurs_DC", "MOTOREDUCTEUR", "37D-90-1-64CPR", "", "CQRobot"),
    "Yellow_wheel_65mm.step": (F16, "Composants_robot", "ROUE", "MOTOREDUCTEUR-TT", "D65", ""),
    "28BYJ-48/28BYJ-48.step": (F8, "Moteurs_pas_a_pas", "MOTEUR", "28BYJ-48", "", ""),
    "28BYJ-48_Stepper_Motor.step": (F8, "Moteurs_pas_a_pas", "MOTEUR", "28BYJ-48-V2", "", ""),
    "28BYJ-48_2_arms_horn.step": (F8, "Moteurs_pas_a_pas", "PALONNIER", "28BYJ-48-2-BRAS", "", ""),
    "28BYJ-48_4_arms_horn.step": (F8, "Moteurs_pas_a_pas", "PALONNIER", "28BYJ-48-4-BRAS", "", ""),
    "28BYJ-48_gear_horn.step": (F8, "Moteurs_pas_a_pas", "PALONNIER", "28BYJ-48-DENTE", "", ""),
    "EM-286.step": (F8, "Moteurs_pas_a_pas", "MOTEUR", "EM-286", "", ""),
    "NEMA_17_with_connector.step": (F8, "NEMA17", "MOTEUR", "NEMA17-CONNECTEUR", "", ""),
    "NEMA_23_with_connector.step": (F8, "NEMA23", "MOTEUR", "NEMA23-CONNECTEUR", "", ""),
    "NEMA-17_Stepper_Motor_26mm_with_connector.stp": (F8, "NEMA17", "MOTEUR", "NEMA17-CONNECTEUR", "26mm", ""),
    "NEMA-17_Stepper_Motor_40mm.step": (F8, "NEMA17", "MOTEUR", "NEMA17", "40mm", ""),
    "NEMA-17_Stepper_Motor_40mm_with_connector.step": (F8, "NEMA17", "MOTEUR", "NEMA17-CONNECTEUR", "40mm", ""),
    "NEMA-17_Stepper_Motor_47mm.step": (F8, "NEMA17", "MOTEUR", "NEMA17", "47mm", ""),
    "NEMA-23_Stepper_Motor.step": (F8, "NEMA23", "MOTEUR", "NEMA23", "", ""),
    "Nema-17_MountBracket.step": (F16, "Supports_moteurs", "SUPPORT-MOTEUR", "NEMA17-EQUERRE-FREECAD", "", ""),
    "Mini vacuum pump.step": (F14, "Accessoires", "POMPE-A-VIDE", "MINI", "", ""),
    "servo_rod_100mm.step": (F8, "Servomoteurs", "TRINGLE-SERVO", "", "100mm", ""),
    "fans/blower-50x50mm.step": (F18, "Ventilateurs", "VENTILATEUR", "RADIAL", "50x50", ""),
    "fans/fan-40x40mm.step": (F18, "Ventilateurs", "VENTILATEUR", "AXIAL-DETAILLE", "40x40", ""),
    "fans/fan-50x50mm.step": (F18, "Ventilateurs", "VENTILATEUR", "AXIAL-DETAILLE", "50x50", ""),
    "VALVULA 5-2 VIAS PNEUMATICA SIMPLES SOLENOIDE.STEP": (F14, "Distributeurs", "DISTRIBUTEUR", "5-2-MONOSTABLE", "", "Festo"),
    "Hinge_200.step": (F13, "Charnieres", "CHARNIERE", "RUSTIQUE", "200mm", ""),
    "cabinet_lock_40x42mm.step": (F13, "Serrures", "SERRURE", "MEUBLE", "40x42", ""),
    "Hirth-joint-sample_D20x8_T16x60.step": (F7, "Accouplements", "DENTURE-HIRTH", "", "D20x8_16DENTS", ""),
    "TR8x1,5x270_zaxis_threaded.step": (F7, "Vis_trapezoidales", "VIS-TRAPEZOIDALE", "TR8x1.5", "270mm", ""),
    "T8_leadscrew_150mm.step": (F7, "Vis_trapezoidales", "VIS-TRAPEZOIDALE", "T8-FILETAGE-REEL", "150mm", ""),
    "T8_antibacklash_nut.step": (F7, "Vis_trapezoidales", "ECROU-TRAPEZOIDAL", "T8-ANTI-JEU", "", ""),
    "T8_Flange_nut.step": (F7, "Vis_trapezoidales", "ECROU-TRAPEZOIDAL", "T8-FLASQUE", "", ""),
    "T8_housing_bracket.step": (F7, "Vis_trapezoidales", "SUPPORT-ECROU", "T8", "", ""),
    "KFL08.step": ("01_ROULEMENTS", "Paliers_roulements", "PALIER", "KFL08", "8mm", ""),
    "KP08.step": ("01_ROULEMENTS", "Paliers_roulements", "PALIER", "KP08", "8mm", ""),
    "din_rail.step": (F10, "Supports", "RAIL-DIN", "EN60715", "", ""),
    "Gantry_plate_20mm_v_slot.step": (F10, "Equerrages", "PLAQUE", "CHARIOT-V-SLOT", "20mm", ""),
    "T_type_square_nut-20S-M5.step": (F10, "Connecteurs", "ECROU-PROFILE", "T-CARRE-SERIE20", "M5", ""),
    "T_type_square_nut-30S-M6.step": (F10, "Connecteurs", "ECROU-PROFILE", "T-CARRE-SERIE30", "M6", ""),
    "T-slot_20x20_90_joint.step": (F10, "Equerres", "EQUERRE", "2020-ASSEMBLAGE-90DEG", "", ""),
    "misumi_profile_hfs_serie6_w8_30x30.step": (F10, "Profiles_aluminium_3030", "PROFILE", "HFS6-3030-W8", "", "MISUMI"),
    "V-Slot-20x20-100mm.step": (F10, "Profiles_aluminium_2020", "PROFILE", "V-SLOT-2020", "100mm", "OpenBuilds"),
    "GT2Pulley.stp": (F6, "Poulies_GT2", "POULIE", "GT2-MOYEU", "", ""),
    "GT2Pulley-V2.stp": (F6, "Poulies_GT2", "POULIE", "GT2-V2", "", ""),
    "GT2Pulley-V3.stp": (F6, "Poulies_GT2", "POULIE", "GT2-V3", "", ""),
    "GT2_16T.step": (F6, "Poulies_GT2", "POULIE", "GT2", "16T", ""),
    "GT2_20T_Smooth_5mm_Bore.step": (F6, "Galets_tendeurs", "GALET", "GT2-LISSE", "20T_AL5", ""),
    "SC8UU.step": (F2, "Guidages_cylindriques", "PALIER", "SC8UU", "8mm", ""),
    "SHF08.step": (F2, "Guidages_cylindriques", "SUPPORT", "SHF8", "8mm", ""),
    "SK08-SK08.step": (F2, "Guidages_cylindriques", "SUPPORT", "SK8", "8mm", ""),
    "LM8suu.step": (F2, "Douilles_LM", "GUIDAGE", "LM8SUU", "8mm", ""),
    "LinearSlide-MGN5-Block.step": (F2, "Patins_lineaires", "PATIN", "MGN5", "", ""),
    "2020_corner_bracket-Corner.step": (F10, "Equerres", "EQUERRE", "2020-ANGLE", "", ""),
    "L_shaped_5_holes-Plate.step": (F10, "Equerrages", "PLAQUE", "L-5-TROUS", "", ""),
    "T_shaped_5_holes-Plate.step": (F10, "Equerrages", "PLAQUE", "T-5-TROUS", "", ""),
    "PPA100.step": (F10, "Supports", "FERRURE", "PPA100", "", ""), "PPA150.step": (F10, "Supports", "FERRURE", "PPA150", "", ""),
    "Wheel-RC-1:8-17mm-hex.step": (F16, "Composants_robot", "ROUE", "RC-1-8-HEX17", "", ""),
    "Hex_Coupler_6mm_12hex_18L.step": (F16, "Composants_robot", "MOYEU", "HEX12", "6x18", ""),
    "cable-chain-link-25_5x16x12_5mm.step": (F18, "Autres", "MAILLON-CHAINE-CABLES", "", "25.5x16x12.5", ""),
    "DN15_FIG_130.step": ("15_HYDRAULIQUE", "Raccords", "RACCORD", "FIG130", "DN15", ""),
    "DN15_Stamped_Flange.step": ("15_HYDRAULIQUE", "Raccords", "BRIDE", "EMBOUTIE", "DN15", ""),
    "PVC 90d Elbow 32mm.step": ("15_HYDRAULIQUE", "Raccords", "COUDE-PVC", "90DEG", "32mm", ""),
    "PVC Tee 32mm.step": ("15_HYDRAULIQUE", "Raccords", "TE-PVC", "", "32mm", ""),
}

# Tables des profilés : préfixe du nom de fichier -> (norme, désignation). Les cotes sont dans le nom.
_STEEL = {"HE-B-Profile": "HEB", "HE-A-Profile": "HEA", "HE-M-Profile": "HEM", "IPE-Profile": "IPE", "UPE-Profile": "UPE",
          "Angle Bar": "CORNIERE", "Flat Bar": "PLAT", "Square Bar": "CARRE", "Round Bar": "ROND",
          "Rectangular hollow section": "TUBE-RECTANGULAIRE", "Square hollow section": "TUBE-CARRE"}
_SERVOS = {"Emax-ES08A": ("ES08A", "Emax"), "Futaba3003": ("S3003", "Futaba"), "SG-90": ("SG90", ""),
           "SpringRC-SM-S4303R": ("SM-S4303R", "SpringRC")}
_FRACTIONS = {"¼": ".25", "½": ".5", "¾": ".75", "⅛": ".125", "⅜": ".375", "⅝": ".625", "⅞": ".875", "⁵⁄₁₆": ".3125",
              "⁷⁄₁₆": ".4375", "⁷⁄₃₂": ".21875", "₁₆": ""}


def _sprocket(stem: str):
    """« Sprocket ISO606 simplex 8x3,0 z17 », « Sprocket ANSI simplex ½x⅛ z08 » (pas x largeur intérieure)."""
    text = stem
    for sign, value in _FRACTIONS.items():
        text = text.replace(sign, value)
    match = re.search(r"simplex ([\d.,]+)x([\d.,]+) z(\d+)", text)
    if not match:
        return None
    inches = not re.search(r"simplex \d+x\d,\d", stem)
    pitch, width = (float(v.replace(",", ".")) * (25.4 if inches else 1) for v in match.groups()[:2])
    teeth = int(match[3])
    # Le diamètre extérieur dépasse le diamètre primitif d'environ un tiers de pas.
    standard = "ANSI" if "ANSI" in stem else "ISO606"
    return (F6, "Chaines_et_pignons", "PIGNON-CHAINE", f"{standard}-SIMPLEX", f"PAS{mm(round(pitch, 3))}x{mm(round(width, 2))}_{teeth}DENTS",
            "", [(LARGEST, round(pitch / math.sin(math.pi / teeth) + pitch * 0.3, 2), round(pitch * 0.25, 2))], "")


def freecad_rule(path: str, stem: str):
    if path.startswith(("Generic objects/", "Architectural")) or "Clearance" in path:
        return None
    for end, value in _FREECAD.items():
        if path.endswith("/" + end):
            return (*value, [], "") if value else None
    if "/Sprocket/" in path:
        return _sprocket(stem)
    if "/Profiles EN/" in path:
        kind = next((k for k in _STEEL if stem.startswith(k)), None)
        match = re.match(r"[A-Za-z\- ]+?L?(\d[\d.,x]*) (DIN[\d\-]+|EN\d+)", stem) if kind else None
        if not match:
            return None
        sizes = match[1].replace(",", ".")
        values = [float(v) for v in sizes.split("x")]
        name = _STEEL[kind]
        hollow = name.startswith(("TUBE", "CORNIERE"))
        expected = [] if name in ("HEA", "HEM") else [(BOX, v) for v in (values[:2] if hollow else values)]
        if name in ("ROND", "CARRE"):
            expected *= 2
        return F10, "Profiles_acier", "PROFILE-ACIER", f"{name}-{match[2]}", sizes, "", expected, ""
    if "/Cylinders/" in path:
        series, bore, stroke = re.match(r"(PM|PTR)-(\d+)-(\d+)", stem).groups()
        return F14, "Verins", "VERIN", f"{series}-{bore}-{stroke}", f"D{bore}_COURSE{stroke}", "", [], ""
    if "/Fixings/" in path:
        return F14, "Accessoires", "FIXATION-VERIN", stem, "", "", [], ""
    if "/Servos/" in path:
        folder = path.split("/Servos/")[1].split("/")[0]
        if folder not in _SERVOS:
            return None
        model, maker = _SERVOS[folder]
        part = re.sub(rf"(?i){re.escape(folder)}|futaba3003|SG90|SM-S4303R|servo-sg90|emax-es08a", "", stem).strip("-_ ")
        if not part:
            return F8, "Servomoteurs", "SERVO", f"{model}-DETAILLE", "", maker, [], ""
        prefix = "VIS-SERVO" if re.search("screw|bolt", part) else "PALONNIER"
        return F8, "Servomoteurs", prefix, f"{model}-{part.upper()}", "", maker, [], ""
    return None


# Pièces mécaniques d'Adafruit : début du nom -> (famille, sous-famille, préfixe, référence, dimensions)
_ADAFRUIT = {
    "1143 ": (F8, "Servomoteurs", "SERVO", "1143-MICRO-PIGNONS-METAL", ""),
    "2201 ": (F8, "Servomoteurs", "SERVO", "2201-SG51R", ""), "2307 ": (F8, "Servomoteurs", "SERVO", "2307", ""),
    "1221 ": (F10, "Profiles_aluminium_2020", "PROFILE", "1221-2020", ""),
    "1253 ": (F6, "Poulies_GT2", "POULIE", "1253-GT2", ""),
    "1866 ": (F2, "Patins_lineaires", "PATIN", "1866-PLATEFORME", ""),
    "2941 ": (F8, "Moteurs_DC", "MOTEUR-DC", "2941-MICRO", ""), "711 ": (F8, "Moteurs_DC", "MOTEUR-DC", "711", ""),
    "3777 ": (F8, "Moteurs_DC", "MOTOREDUCTEUR", "3777-TT", ""),
    "3802 ": (F8, "Moteurs_DC", "MOTOREDUCTEUR", "3802-TT-PIGNONS-METAL", ""),
    "324 ": (F8, "NEMA17", "MOTEUR", "324-NEMA17", ""), "858": (F8, "Moteurs_pas_a_pas", "MOTEUR", "858-5VDC", ""),
    "413 ": (F8, "Motorisations", "ELECTROAIMANT", "413", ""),
}


def adafruit_rule(path: str, stem: str):
    name = path.rsplit("/", 1)[-1]
    found = next((v for start, v in _ADAFRUIT.items() if name.startswith(start)), None)
    if not found or re.search(r"(?i)driver|hat|shield|wing|bonnet", name):
        return None
    return (*found, "Adafruit", [], "Modèle publié par Adafruit.")


# Ensembles de BlacksmithAI utiles à la mécanique : nom -> (famille, sous-famille, préfixe, référence)
_BLACKSMITH = {
    "Swivel and tilt bench vise": ("17_OUTILLAGE_ET_MACHINE", "Etaux", "ETAU", "PIVOTANT-INCLINABLE"),
    "Tilting rotary table": ("17_OUTILLAGE_ET_MACHINE", "Accessoires_machine", "PLATEAU-TOURNANT", "INCLINABLE"),
    "Split pillow block bearing": ("01_ROULEMENTS", "Paliers_roulements", "PALIER", "SEMELLE-DEUX-PARTIES"),
    "Planetary gear set": ("09_REDUCTEURS", "Reducteurs_planetaires", "REDUCTEUR", "TRAIN-PLANETAIRE"),
    "Electric motor and gearbox": ("09_REDUCTEURS", "Reducteurs_mecaniques", "MOTOREDUCTEUR", "ENSEMBLE"),
    "Timing chain": (F6, "Chaines_et_pignons", "CHAINE", "DISTRIBUTION"),
    "Robotic hand": (F16, "Pinces", "MAIN-ROBOTIQUE", ""),
    "Rotary yaw stage": (F16, "Articulations", "PLATINE-ROTATIVE", "LACET"),
    "XYZ cartesian stage": (F16, "Composants_robot", "PLATINE", "XYZ"),
    "Desktop robot arm": (F16, "Composants_robot", "BRAS-ROBOT", "BUREAU"),
    "Industrial robot arm": (F16, "Composants_robot", "BRAS-ROBOT", "INDUSTRIEL"),
    "Palletizing robot": (F16, "Composants_robot", "ROBOT", "PALETTISEUR"),
    "Robotic leg": (F16, "Composants_robot", "JAMBE-ROBOTIQUE", ""),
    "Internal spline ring": ("04_ARBRES_ET_AXES", "Arbres_canneles", "BAGUE-CANNELEE", "INTERIEURE"),
}


def blacksmith(ctx: JobContext) -> list[Candidate]:
    ctx.check()
    ctx.progress(0, 0, "BlacksmithAI : catalogue")
    catalog = BlacksmithAI()
    parts, result = {p.name: p for p in catalog.fetch()[0]}, []
    for name, (family, subfamily, prefix, reference) in _BLACKSMITH.items():
        part = parts.get(name)
        if part and "STEP" in part.formats:
            ctx.check()
            offer = catalog.resolve(part.key, part.page_url, "STEP")
            result.append(Candidate(catalog.label, part.key, offer.url, part.page_url, part.license, family, subfamily, prefix,
                                    reference, title=name, note="Modèle d'illustration, sans référence industrielle.",
                                    keywords=f"{name} {part.description}"))
    return result


def _freecad(ctx: JobContext) -> list[Candidate]:
    return from_github(*FREECAD, freecad_rule, ctx)


def _adafruit(ctx: JobContext) -> list[Candidate]:
    return from_github(*ADAFRUIT, adafruit_rule, ctx)


SOURCES: dict[str, Callable[[JobContext], list[Candidate]]] = {
    "step.parts": step_parts, "FreeCAD-library": _freecad, "Adafruit CAD Parts": _adafruit, "BlacksmithAI": blacksmith}
