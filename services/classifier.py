"""Classement automatique d'après le nom du fichier et de ses dossiers.

Le résultat est une proposition fondée sur des motifs explicites : sans motif reconnu,
le composant va dans « Autres composants » et aucune référence n'est inventée.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePath

from models.categories import FALLBACK_FOLDER
from services.text import fold

# L'ordre compte : du plus spécifique au plus général.
_RULES = [(folder, re.compile(pattern)) for folder, pattern in [
    ("10_REDUCTEURS", r"\b(reducteurs?|gearbox(es)?|planetary gear|gear ?reducer|speed reducer|harmonic drive)\b"),
    ("08_JOINTS_ET_ETANCHEITE", r"\b(joints? (torique|spi|a levre|plat)s?|o ?rings?|oil seals?|etancheite|gasket)\b"),
    ("11_ACCOUPLEMENTS", r"\b(accouplements?|shaft coupl(ing|er)s?|coupleurs?|flex(ible)? coupling|couplings?)\b"),
    ("12_PROFILES_ALUMINIUM", r"\b(profiles? (alu(minium)?|v ?slot)|alu(minium)? (profile|extrusion)s?|v ?slot|t ?slot|(20|30|40)(20|40|60|80) (profile|extrusion))\b"),
    ("13_CHARNIERES", r"\b(charnieres?|hinges?)\b"),
    ("02_GUIDAGES_LINEAIRES", r"\b(lm[efhk]?\d{1,2}\w*|[sm]gn\d+\w*|hg[rhw]\d+\w*|hiwin|sbr\d+\w*|scs?\d+uu|sfu\d+|sfs\d+|douilles? a billes|guidages?|linear (rail|guide|bearing|slide)s?|rails? lineaires?|vis a billes|ball ?screws?|lead ?screws?|tr8x?\d*)\b"),
    ("01_ROULEMENTS", r"\b(roulements?|bearings?|(6[0-4]\d{1,2}|6[789]\d{2}|62[2-9]|60[4-9]|68\d|69\d|mr\d{2,3}|72\d{2}|3\d{4}|n[jup]\d{3}|51\d{3}) ?(zz|2rs1?|2rsr?|2z|rs|ddu|llu|vv)|skf|kfl\d+|kp\d{2,3}|ucp\d+)\b"),
    ("05_POULIES_ET_COURROIES", r"\b(gt[23]|htd ?\d?m?|poulies?|pulleys?|courroies?|timing belts?|belts?|xl belt)\b"),
    ("04_ENGRENAGES", r"\b(engrenages?|gears?|pignons?|cremailleres?|rack and pinion|sprockets?)\b"),
    ("07_RESSORTS", r"\b(ressorts?|springs?)\b"),
    ("14_PNEUMATIQUE", r"\b(pneumati(que|c)s?|verins?|air cylinders?|festo|smc|solenoid valve|electrovannes?)\b"),
    ("15_HYDRAULIQUE", r"\b(hydrauli(que|c)s?)\b"),
    ("19_CONNECTIQUE", r"\b(connect(eur|or)s?|terminal ?blocks?|borniers?|jst|molex|dupont|pin ?headers?|pin ?sockets?|barrel ?jack|jack|usb|rj(45|11|12)|hdmi|d ?sub|xt(30|60|90)|wago|phoenix|idc|ffc|fpc|coaxial|sma|bnc|samtec|testpoint|prise|fiches? bananes?|din rail terminal)\b"),
    ("20_CONDENSATEURS", r"\b(condensateurs?|capacitors?|cp (radial|axial|elec)|capa)\b"),
    ("21_RESISTANCES", r"\b(resistances?|resistors?|potentiometers?|potentiometres?|varistors?|varistances?|trimmer)\b"),
    ("23_CAPTEURS", r"\b(capteurs?|sensors?|encoders?|codeurs?|bme\d+|bmp\d+|dht\d+|hc ?sr\d+|ina\d+|bh1750|ltr ?390\w*|ttp223|mpu ?\d+|ds18b20|vl53\w*|endstops?|fin de course)\b"),
    ("22_TRANSISTORS_ET_CIRCUITS_INTEGRES", r"\b(transistors?|mosfets?|diodes?|package (bga|csp|dfn|dip|directfet|lcc|lga|qfp|sip|so|son|to)\w*|circuits? integres?|valve|(sot|to|soic|tssop|qfn|dfn|lqfp|tqfp|dip|bga) ?\d+)\b"),
    ("09_MOTEURS", r"\b(nema ?\d*|moteurs?|motors?|servos?|servomoteurs?|steppers?|brushless|mg\d{2,3}r?|sg90|28byj\w*|14hs\w*|17hs\w*)\b"),
    ("06_VIS_ET_ECROUS", r"\b(vis|ecrous?|screws?|nuts?|bolts?|boulons?|washers?|rondelles?|inserts?|entretoises?|spacers?|standoffs?|fasteners?|mounting (hole|wuerth)\w*|din ?(912|933|934|125|7991|985)|iso ?(4762|4014|4017|4032|7380|10642)|m\d+(\.\d+)?x\d+)\b"),
    ("03_ARBRES_ET_AXES", r"\b(arbres?|shafts?|axes?|goupilles?|dowel pins?|clavettes?|circlips)\b"),
    ("18_BOITIERS_ET_CONNECTEURS", r"\b(boitiers?|enclosures?|cases?|housings?|din rail|rail din)\b"),
    ("16_ROBOTIQUE", r"\b(robot\w*|inmoov|hexapod|grippers?|pinces?|glados|parol6)\b"),
    ("17_COMPOSANTS_ELECTRONIQUES", r"\b(crystals?|quartz|oscillators?|ferrite|filters?|fuses?|fusibles?|inductors?|inductances?|transformers?|transformateurs?|relays?|relais|switch(es)?|buttons?|boutons?|buzzers?|leds?|opto\w*|displays?|lcd|oled|ecrans?|battery|batter(y|ies)|accus?|heatsinks?|arduino|esp ?(8266|32)\w*|raspberry|wemos|heltec|lora|rf|converter|buck|boost|alimentations?|chargeurs?|drivers?|pwm|clavier|membrane|cartes?|modules?|electronique|fan|shield\w*)\b"),
]]

_MANUFACTURERS = [(label, re.compile(rf"\b({pattern})\b")) for label, pattern in [
    ("SKF", "skf"), ("NSK", "nsk"), ("FAG", "fag"), ("INA", "schaeffler"), ("NTN", "ntn"), ("igus", "igus"),
    ("norelem", "norelem"), ("MISUMI", "misumi"), ("HIWIN", "hiwin"), ("Festo", "festo"), ("SMC", "smc"),
    ("Würth Elektronik", "wuerth|wurth|wurth elektronik"), ("Phoenix Contact", "phoenix ?contact|phoenix"),
    ("JST", "jst"), ("Molex", "molex"), ("Samtec", "samtec"), ("TE Connectivity", "te connectivity|tyco"),
    ("WAGO", "wago"), ("AMASS", "amass"), ("Altech", "altech"), ("Stocko", "stocko"), ("Murata", "murata"),
    ("TDK", "tdk"), ("Vishay", "vishay"), ("Bourns", "bourns"), ("Coilcraft", "coilcraft"),
    ("Panasonic", "panasonic"), ("Omron", "omron"), ("Neosid", "neosid"), ("Songle", "songle"),
    ("Infineon", "infineon"), ("Texas Instruments", "texas instruments"), ("Hirose", "hirose"),
    ("Bosch Rexroth", "rexroth"), ("Espressif", "espressif"), ("Raspberry Pi", "raspberry pi"),
    ("Arduino", "arduino"), ("Neutrik", "neutrik"), ("Amphenol", "amphenol"), ("Littelfuse", "littelfuse"),
    ("Schurter", "schurter"), ("Alps", "alps"), ("Pololu", "pololu"), ("Ningbo Kangnex", "ningbo kagnex"),
    ("Changjiang", "changjiang"), ("Sumida", "sumida"), ("Bel", "bel fuse"), ("C&K", "ck"), ("KiCad", "kicad"),
]]

# Références reconnaissables sans ambiguïté.
_REFERENCES = [re.compile(p, re.I) for p in (
    r"\b(6\d{2,3}[- ]?(?:ZZ|2RS1?|2RSR|2Z|DDU|LLU))\b", r"\b(MR\d{2,3}(?:ZZ|-?2RS)?)\b",
    r"\b(LM[EFHK]?\d{1,2}L?UU)\b", r"\b([MS]GN\d+[A-Z]*)\b", r"\b(HG[RHW]\d+[A-Z]*)\b", r"\b(SFU\d{4})\b",
    r"\b(NEMA ?\d{1,2})\b", r"\b(1[47]HS\d+-\d+\w*)\b", r"\b(M\d+(?:[.,]\d+)? ?x ?\d+(?:[.,]\d+)?)\b",
    r"\b((?:SOIC|TSSOP|SSOP|QFN|DFN|LQFP|TQFP|DIP|BGA|SOT|TO|WSON|VSON|MSOP)-\d+(?:-\d+)?)\b",
    r"\b(XT(?:30|60|90)\w*)\b", r"\b([A-Z]{2,5}\d{3,6}[A-Z]{0,4}(?:-\d+[A-Z]*)?)\b", r"\b(\d{8,12})\b")]

_DIAMETER = re.compile(r"(?:(?<![a-z])d|diametre |diam )(\d+(?:\.\d+)?)(?:mm|(?![\dx.]))")
_LENGTH = re.compile(r"(?:(?<![a-z])l|longueur |long )(\d+(?:\.\d+)?)mm")
_SCREW = re.compile(r"\bm(\d+(?:\.\d+)?) ?x ?(\d+(?:\.\d+)?)\b")


@dataclass
class Classification:
    folder: str = FALLBACK_FOLDER
    subcategory: str = ""
    manufacturer: str = ""
    reference: str = ""
    diameter: float | None = None
    length: float | None = None


def _plain(text: str) -> str:
    return re.sub(r"[^a-z\d.]+", " ", fold(text))


def classify(name: str, parents: tuple[str, ...] = ()) -> Classification:
    """`parents` : dossiers contenant le fichier, du plus proche au plus éloigné."""
    stem = PurePath(name).stem
    result = Classification(subcategory=parents[0] if parents else "")
    texts = [_plain(t) for t in (stem, *parents)]
    result.folder = next((folder for text in texts for folder, rule in _RULES if rule.search(text)),
                         FALLBACK_FOLDER)
    result.manufacturer = next((label for text in texts for label, rule in _MANUFACTURERS if rule.search(text)), "")
    readable = re.sub(r"[_\s]+", " ", stem)
    for pattern in _REFERENCES:
        if match := pattern.search(readable):
            result.reference = match.group(1)
            break
    text = fold(stem).replace("_", " ")
    if screw := _SCREW.search(text):
        result.diameter, result.length = float(screw[1]), float(screw[2])
    else:
        if match := _DIAMETER.search(text):
            result.diameter = float(match[1])
        if match := _LENGTH.search(text):
            result.length = float(match[1])
    return result
