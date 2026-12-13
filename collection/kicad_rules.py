"""Classement des modèles de la bibliothèque officielle KiCad d'après leur dossier et leur nom.

Les noms KiCad suivent une convention publique et portent les cotes du composant : elles servent au contrôle.
"""
from __future__ import annotations

import re

from collection.tree_electronic import A, B, BOX, C, D, DEV, J, K, L, P, Q, R, RF, S, SON, T, U

SOURCE = "KiCad"
LICENSE = "CC-BY-SA 4.0 avec exception pour les circuits conçus (bibliothèques KiCad)"
# Version comparée le 13/12/2026, fichier par fichier, avec la bibliothèque de l'utilisateur.
PAGE = "https://gitlab.com/kicad/libraries/kicad-packages3D/-/blob/706ebf838bc436fbfd8ff19ad9da44e89574bc11/"

# dossier KiCad -> (famille, sous-famille). Le premier préfixe qui convient l'emporte.
_FOLDERS = (
    ("Resistor_SMD", R, "Resistances_CMS"), ("Resistor_THT", R, "Resistances_traversantes"), ("Potentiometer", R, "Potentiometres"),
    ("Varistor", R, "Varistances"), ("Capacitor_Tantalum", C, "Condensateurs_tantale"), ("Capacitor_SMD", C, "Condensateurs_CMS"),
    ("Capacitor_THT", C, "Condensateurs_film_et_ceramique"), ("Inductor_SMD", L, "Inductances_CMS"), ("Inductor_THT", L, "Inductances_traversantes"),
    ("Transformer", L, "Transformateurs"), ("Ferrite", L, "Ferrites_et_filtres"), ("Filter", L, "Ferrites_et_filtres"), ("Crystal", Q, "Quartz"),
    ("Oscillator", Q, "Oscillateurs"), ("Fuse", Q, "Fusibles"), ("Diode_SMD", D, "Diodes_CMS"), ("Diode_THT", D, "Diodes_traversantes"),
    ("Package_TO_SOT_SMD", D, "Boitiers_SOT_CMS"), ("Package_DirectFET", D, "Boitiers_SOT_CMS"), ("Package_TO_SOT_THT", D, "Boitiers_TO_traversants"),
    ("Transistor_Power", D, "Modules_de_puissance"), ("Valve", D, "Tubes"), ("Package_BGA", U, "Boitiers_BGA_CSP"), ("Package_CSP", U, "Boitiers_BGA_CSP"),
    ("Package_DFN", U, "Boitiers_QFN_DFN_SON"), ("Package_SON", U, "Boitiers_QFN_DFN_SON"), ("Package_DIP", U, "Boitiers_DIP"),
    ("Package_LCC", U, "Boitiers_LGA_LCC"), ("Package_LGA", U, "Boitiers_LGA_LCC"), ("Package_QFP", U, "Boitiers_QFP"), ("Package_SIP", U, "Boitiers_SIP"),
    ("Package_SO", U, "Boitiers_SOIC_SSOP_TSSOP"), ("Connector_PinHeader", J, "Barrettes_males"), ("Connector_PinSocket", J, "Barrettes_femelles"),
    ("Connector_JST", J, "JST"), ("Connector_Molex", J, "Molex"), ("Connector_USB", J, "USB"), ("Connector_AMASS", J, "Alimentation"),
    ("Connector_BarrelJack", J, "Alimentation"), ("Connector_RJ", J, "Reseau_RJ"), ("Connector_Audio", J, "Audio_et_video"),
    ("Connector_Video", J, "Audio_et_video"), ("Connector_Card", J, "Cartes_memoire_et_SIM"), ("Connector_Coaxial", J, "Coaxiaux_RF"),
    ("Connector_Dsub", J, "Sub_D"), ("Connector_FFC", J, "Nappes_FFC_FPC"), ("Connector_IDC", J, "Nappes_IDC_et_DIN41612"),
    ("Connector_DIN", J, "Nappes_IDC_et_DIN41612"), ("Connector_Phoenix_SPT", B, "Borniers_a_ressort"), ("Connector_Phoenix", B, "Borniers_debrochables"),
    ("TestPoint", J, "Broches_et_points_de_test"), ("Connector_Pin", J, "Broches_et_points_de_test"), ("Connector", J, "Autres_connecteurs"),
    ("TerminalBlock_Wuerth", B, "Borniers_de_puissance"), ("TerminalBlock", B, "Borniers_a_vis"),
    ("Button_Switch_SMD", S, "Boutons_poussoirs_CMS"), ("Button_Switch_THT", S, "Boutons_poussoirs_traversants"), ("Relay", S, "Relais"),
    ("Display_7Segment", A, "Afficheurs_7_segments"), ("Display", A, "Ecrans_LCD_et_TFT"), ("LED_SMD", A, "LED_CMS"), ("LED_THT", A, "LED_traversantes"),
    ("OptoDevice", A, "Optoelectronique"), ("Buzzer", SON, "Buzzers"), ("Sensor_Audio", SON, "Microphones"), ("Sensor_Current", K, "Courant_et_tension"),
    ("Sensor_Voltage", K, "Courant_et_tension"), ("Sensor_Distance", K, "Distance_et_presence"), ("Sensor_Humidity", K, "Temperature_et_humidite"),
    ("Sensor_Pressure", K, "Pression"), ("Sensor", K, "Temperature_et_humidite"), ("Battery", P, "Supports_de_piles"),
    ("Converter_ACDC", P, "Convertisseurs_AC_DC"), ("Converter_DCDC", P, "Convertisseurs_DC_DC"), ("RF_Antenna", RF, "Antennes"),
    ("RF_Converter", RF, "LoRa_et_radio"), ("RF_GSM", RF, "GSM"), ("RF_Module", RF, "WiFi_et_Bluetooth"), ("Module", DEV, "Cartes_completes"),
    ("Heatsink", T, "Dissipateurs"), ("MountingEquipment", BOX, "Supports_de_circuits_imprimes"), ("Mounting_Wuerth", BOX, "Entretoises_pour_circuits"),
)
# Cas où le nom est plus précis que le dossier : (dossier, motif, sous-famille ou (famille, sous-famille))
_NAMES = (
    ("Resistor", r"^R_Array", "Reseaux_de_resistances"), ("Capacitor_SMD", r"Elec", "Electrolytiques_CMS"),
    ("Capacitor_THT", r"^CP", "Electrolytiques_traversants"), ("Fuse", r"[Hh]older|Clip", "Porte_fusibles"), ("Diode", r"Bridge", "Ponts_de_diodes"),
    ("Package_DIP", r"Socket", "Supports_de_circuits"), ("Button_Switch", r"_DIP_", "Commutateurs_DIP"),
    ("Button_Switch", r"SP[SDT34]+T|DP[SDT34]+T|[Tt]oggle|Slide|Rotary", "Interrupteurs"),
    ("Display", r"HDSP|HDSM|[Ss]egment|^(DA|DE|DC|CA|CC|KCSC|LTS|LTC)\d|CA56|SA15|SC39", "Afficheurs_7_segments"),
    ("Display", r"OLED", "Ecrans_OLED"), ("LED_SMD", r"WS28|SK68|APA10", "LED_CMS"),
    ("Module", r"RaspberryPi|Raspberry_Pi", "Raspberry_Pi"), ("Module", r"Arduino", "Arduino"),
    ("RF_Module", r"RFM|RAK|LoRa|SX12|ZETA|DWM|MonoWireless|Core|XBee|CMWX|NINA-B0|HOPE", "LoRa_et_radio"),
    ("Connector", r"Banana|C14|Cliff", "Alimentation"),
)
_MAKERS = ("AVX", "Kemet", "Vishay", "Bourns", "Coilcraft", "Sunlord", "TDK", "Murata", "Neosid", "Fastron", "Panasonic", "Omron", "Schurter", "Littelfuse",
           "Amphenol", "Hirose", "Samtec", "Stocko", "Altech", "AMASS", "JST", "Molex", "Molex", "Keystone", "Multicomp", "RECOM", "TRACO", "XP_POWER",
           "MeanWell", "Infineon", "Texas", "NXP", "Analog", "Maxim", "Xilinx", "OnSemi", "Osram", "Kingbright", "Cree", "Finder", "LEM", "Knowles",
           "InvenSense", "Johanson", "Pulse", "Sensirion", "Aosong", "AAVID", "Fischer", "Abracon", "MicroCrystal", "SeikoEpson", "TXC", "CUI", "GCT",
           "Kycon", "Neutrik", "LEMO", "Nidec", "Copal", "Alps", "KingTek", "StandexMeder", "Songle", "Sanyou", "Schrack", "BelFuse", "Bel", "Toko", "Bosch",
           "Winbond", "PowerIntegrations", "Broadcom", "Avago", "Lumex", "Sharp", "Kodenshi", "Everlight", "Kobitone", "ProSignal", "ProjectsUnlimited",
           "Taiyo-Yuden", "Sumida", "Laird", "Wago", "AMS", "Cypress", "Fairchild", "Nexperia", "Rohm", "Toshiba", "Renesas", "Diodes")
_LABELS = {"Wuerth": "Würth Elektronik", "Wurth": "Würth Elektronik", "PhoenixContact": "Phoenix Contact", "Phoenix": "Phoenix Contact", "ST": "STMicroelectronics",
           "Texas": "Texas Instruments", "TE": "TE Connectivity", "Hi-Link": "Hi-Link", "Ningbo-Kagnex": "Ningbo Kangnex", "MeanWell": "Mean Well",
           "XP_POWER": "XP Power", "OnSemi": "onsemi", "RaspberryPi": "Raspberry Pi", "ublox": "u-blox", "Analog": "Analog Devices", "ESP32": "Espressif",
           "LairdTech": "Laird", "EA": "Electronic Assembly", "Mini-Circuits": "Mini-Circuits", "PowerIntegrations": "Power Integrations",
           **{m: m for m in _MAKERS if m not in ("Texas", "MeanWell", "XP_POWER", "OnSemi", "Analog", "PowerIntegrations", "Diodes", "Bel", "Sharp")}}
_MAKER = re.compile(r"(?:^|_|/)(" + "|".join(sorted(map(re.escape, _LABELS), key=len, reverse=True)) + r")(?=[_\-.]|$)")

_N = r"(\d+(?:\.\d+)?)"


def _find(pattern: str, text: str) -> list[float]:
    match = re.search(pattern, text)
    return [float(v) for v in match.groups()] if match else []


def _expected(folder: str, stem: str) -> list[tuple]:
    """Cotes portées par le nom et mesurables sur le modèle."""
    def box(*values):
        return [("cote", v) for v in values]

    if stem.startswith("C_3640"):            # 9110 : le nom tronque 10,2 mm
        return []
    if folder.startswith(("Resistor_SMD", "Capacitor_SMD", "LED_SMD", "Diode_SMD", "Fuse", "Inductor_SMD")):
        if metric := _find(r"^(?:R|C|LED|D|Fuse|L)_\d{4}_(\d\d)(\d\d)Metric", stem):        # 1608 : 1,6 x 0,8 mm
            return box(metric[0] / 10, metric[1] / 10)
    if folder.startswith("Capacitor_Tantalum") and (size := _find(r"EIA-(\d\d)(\d\d)-(\d\d)", stem)):
        return [("cote", v / 10, 0.35) for v in size[:2]]   # tolérance du format EIA : 0,3 mm
    if folder == "Capacitor_THT":
        if size := _find(rf"_Rect_L{_N}mm_W{_N}mm", stem):
            return box(*size)
        if size := _find(rf"_Radial_D{_N}mm", stem):
            return box(*size * 2)
        if size := _find(rf"_Disc_D{_N}mm_W{_N}mm_P{_N}mm", stem):
            return box(*size[:2]) if size[2] < size[0] else box(size[1])   # les broches peuvent dépasser le disque
    if folder == "Varistor":
        return box(*_find(rf"_D{_N}mm_W{_N}mm", stem))
    if folder in ("Crystal", "Oscillator") and "SMD" in stem:
        return box(*_find(rf"_{_N}x{_N}mm", stem))
    if folder.startswith(("Package_BGA", "Package_CSP", "Package_LGA", "Package_DFN", "Package_SON")):
        return box(*_find(rf"_{_N}x{_N}mm", stem))
    if folder == "Package_SO":
        size = _find(rf"_{_N}x{_N}mm", stem)                    # largeur x longueur ; la largeur exclut les broches
        return box(size[0] if size[0] > size[1] and size[0] >= 10 and "TSOP-I-" not in stem else size[1]) if size else []
    if folder == "Package_DIP" and (pins := _find(r"^DIP-(\d+)_W[\d.]+mm$", stem)) and pins[0] >= 8:
        return [("max", round(pins[0] / 2 * 2.54, 2), 2)]
    if folder == "Package_QFP":
        size = _find(rf"_{_N}x{_N}mm", stem)
        return [("min", v) for v in size]
    if folder.startswith(("Connector_PinHeader", "Connector_PinSocket")) and (size := _find(rf"_\dx(\d+)_P{_N}mm", stem)):
        return [("cote", round(size[0] * size[1], 2), 0.65)]   # les barrettes femelles ont un jeu en bout
    if folder == "LED_THT" and (size := _find(rf"^LED_D{_N}mm", stem)):
        return [("cylindre", size[0])]
    if folder == "Heatsink" and (size := _find(rf"_{_N}x{_N}mm_H{_N}mm", stem)):
        return box(*size[:2])                # la hauteur du modèle comprend les pattes de soudure
    # Corps couché ou debout : les broches allongent le modèle, seul le diamètre ou la largeur se mesure.
    if size := _find(rf"^(?:R|L|C|CP)_Axial_.*?L{_N}mm_D{_N}mm", stem) or _find(rf"^R_Axial_Power_L{_N}mm_W{_N}mm", stem):
        return box(size[1])
    if folder == "Inductor_THT":
        if size := _find(rf"^L_(?:Radial|Toroid_Vertical)_L{_N}mm_W{_N}mm", stem):
            return box(*size)
        return box(*_find(rf"^L_Radial_D{_N}mm", stem))
    if folder == "Capacitor_SMD" and (size := _find(rf"^CP?_Elec_{_N}x{_N}$", stem)):
        return box(size[1])                  # la largeur du modèle comprend le socle
    if folder == "Button_Switch_THT" and (size := _find(rf"^SW_DIP_.*?_{_N}x{_N}mm_W", stem)):
        return box(size[1])
    if folder == "Package_DIP" and (pins := _find(r"^(?:SM)?DIP-(\d+)_W", stem)) and pins[0] >= 10:
        return [("cote", round(pins[0] / 2 * 2.54, 2), 2)]      # corps plus court ou plus long que la rangée de broches
    return []


def maker(stem: str) -> str:
    match = _MAKER.search(stem)
    return _LABELS[match[1]] if match else ""


def kicad_rule(folder: str, stem: str):
    """(famille, sous-famille, fabricant, dimensions, cotes attendues), ou None si ce n'est pas un composant."""
    found = next(((family, sub) for start, family, sub in _FOLDERS if folder.startswith(start)), None)
    if not found or folder == "Symbol":
        return None
    family, sub = found
    sub = next((value for start, pattern, value in _NAMES if folder.startswith(start) and re.search(pattern, stem)), sub)
    size = re.findall(rf"(?:(?<=_)[LDWH]|(?<=_)P|(?<=_)){_N}(?:x{_N})*mm", stem) and " ".join(
        m[0] for m in re.finditer(r"(?<=_)[LDWHP]?\d+(?:\.\d+)?(?:x\d+(?:\.\d+)?)*mm", stem))
    return family, sub, maker(stem), size or "", _expected(folder, stem)
