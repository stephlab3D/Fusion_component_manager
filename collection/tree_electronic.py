"""Collection électronique : arborescence et références prioritaires."""
from __future__ import annotations

import re

from collection.domain import Domain, Wanted

_PARTS, _BOXES, _PLUGS = "17_COMPOSANTS_ELECTRONIQUES", "18_BOITIERS_ET_CONNECTEURS", "19_CONNECTIQUE"
_CHIPS = "22_TRANSISTORS_ET_CIRCUITS_INTEGRES"

R, C, L, Q, D, U = ("01_RESISTANCES", "02_CONDENSATEURS", "03_INDUCTANCES_ET_TRANSFORMATEURS", "04_QUARTZ_ET_PROTECTIONS",
                    "05_DIODES_ET_TRANSISTORS", "06_CIRCUITS_INTEGRES")
J, B, S, A, K = ("07_CONNECTEURS", "08_BORNIERS", "09_INTERRUPTEURS_ET_RELAIS", "10_AFFICHAGE_ET_LED", "11_CAPTEURS")
DEV, RF, P, M = "12_CARTES_DE_DEVELOPPEMENT", "13_MODULES_RADIO", "14_ALIMENTATION", "15_MODULES_ELECTRONIQUES"
SON, T, BOX = "16_AUDIO", "17_REFROIDISSEMENT", "18_BOITIERS_ET_MONTAGE"

# dossier -> (libellé, catégorie de la bibliothèque, sous-dossiers). Aucun nom commun avec la collection mécanique.
FAMILIES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    R: ("Résistances et potentiomètres", "21_RESISTANCES", (
        "Resistances_CMS", "Resistances_traversantes", "Reseaux_de_resistances", "Potentiometres", "Varistances")),
    C: ("Condensateurs", "20_CONDENSATEURS", (
        "Condensateurs_CMS", "Condensateurs_tantale", "Electrolytiques_CMS", "Electrolytiques_traversants",
        "Condensateurs_film_et_ceramique")),
    L: ("Inductances et transformateurs", _PARTS, (
        "Inductances_CMS", "Inductances_traversantes", "Transformateurs", "Ferrites_et_filtres")),
    Q: ("Quartz et protections", _PARTS, ("Quartz", "Oscillateurs", "Fusibles", "Porte_fusibles")),
    D: ("Diodes et transistors", _CHIPS, (
        "Diodes_CMS", "Diodes_traversantes", "Ponts_de_diodes", "Boitiers_SOT_CMS", "Boitiers_TO_traversants",
        "Modules_de_puissance", "Tubes")),
    U: ("Circuits intégrés", _CHIPS, (
        "Boitiers_DIP", "Supports_de_circuits", "Boitiers_SOIC_SSOP_TSSOP", "Boitiers_QFP", "Boitiers_QFN_DFN_SON",
        "Boitiers_BGA_CSP", "Boitiers_LGA_LCC", "Boitiers_SIP")),
    J: ("Connecteurs", _PLUGS, (
        "Barrettes_males", "Barrettes_femelles", "JST", "Molex", "USB", "Alimentation", "Reseau_RJ", "Audio_et_video",
        "Cartes_memoire_et_SIM", "Coaxiaux_RF", "Sub_D", "Nappes_FFC_FPC", "Nappes_IDC_et_DIN41612", "Broches_et_points_de_test",
        "Cables", "Autres_connecteurs")),
    B: ("Borniers", _PLUGS, ("Borniers_a_vis", "Borniers_a_ressort", "Borniers_debrochables", "Borniers_de_puissance")),
    S: ("Interrupteurs et relais", _PARTS, (
        "Boutons_poussoirs_CMS", "Boutons_poussoirs_traversants", "Boutons_de_panneau", "Interrupteurs", "Commutateurs_DIP",
        "Microrupteurs_et_fins_de_course", "Encodeurs_et_joysticks", "Claviers", "Relais")),
    A: ("Affichage et LED", _PARTS, (
        "Ecrans_LCD_et_TFT", "Ecrans_OLED", "Ecrans_papier_electronique", "Afficheurs_7_segments", "Matrices_et_rubans_LED",
        "LED_CMS", "LED_traversantes", "Optoelectronique")),
    K: ("Capteurs", "23_CAPTEURS", (
        "Temperature_et_humidite", "Pression", "Distance_et_presence", "Mouvement_et_orientation", "Magnetiques",
        "Lumiere_et_couleur", "Gaz_et_air", "Courant_et_tension", "Tactiles", "Autres_capteurs")),
    DEV: ("Cartes de développement", _PARTS, (
        "Arduino", "ESP32_et_ESP8266", "Raspberry_Pi", "Microcontroleurs_compacts", "Famille_Feather", "Cartes_completes",
        "Extensions_et_cartes_filles")),
    RF: ("Modules radio", _PARTS, ("WiFi_et_Bluetooth", "LoRa_et_radio", "GNSS", "GSM", "RFID_et_NFC", "Antennes")),
    P: ("Alimentation", _PARTS, (
        "Accumulateurs_et_piles", "Supports_de_piles", "Chargeurs", "Convertisseurs_DC_DC", "Convertisseurs_AC_DC",
        "Alimentations_et_disjoncteurs")),
    M: ("Modules électroniques", _PARTS, (
        "Pilotes_de_moteurs", "Conversion_et_entrees_sorties", "Horloges_et_memoires", "Interfaces_et_bus", "Pilotes_LED",
        "Cartes_de_prototypage", "Autres_modules")),
    SON: ("Audio", _PARTS, ("Buzzers", "Haut_parleurs", "Microphones", "Amplificateurs_et_lecteurs")),
    T: ("Refroidissement", _PARTS, ("Dissipateurs", "Caloducs", "Modules_Peltier", "Interfaces_thermiques")),
    BOX: ("Boîtiers et montage", _BOXES, (
        "Boitiers", "Boitiers_rail_DIN", "Entretoises_pour_circuits", "Supports_de_circuits_imprimes", "Passe_cables")),
}

_ARDUINO, _PI = "https://docs.arduino.cc/hardware/", "https://pip.raspberrypi.com/categories/"
# (famille, sous-famille, [références]) ; une référence est un texte, ou (texte, motif) quand le nom varie.
_PRIORITY = (
    (R, "Resistances_CMS", [(f"Résistance {s}", rf"\bR {s} ") for s in ("0402", "0603", "0805", "1206", "2512")]),
    (R, "Potentiometres", [("Potentiomètre 10K", r"10K potentiometer|potentiometre?.*10K|bourns 3296")]),
    (C, "Condensateurs_CMS", [(f"Condensateur {s}", rf"\bC {s} ") for s in ("0402", "0603", "0805", "1206")]),
    (Q, "Quartz", [("HC-49", r"HC49|HC-49")]),
    (D, "", [("SMA (DO-214AC)", r"\bD SMA\b"), ("SMB", r"\bD SMB\b"), ("SOD-123", r"SOD-123"), ("DO-41", r"DO-41"), ("DO-35", r"DO-35"),
             ("SOT-23", r"SOT-23(?![\d-])"), "SOT-223", "SOT-89", ("TO-92", r"TO-92(?!\d)"), "TO-220-3", "TO-247-3", ("TO-252 (DPAK)", r"TO-252"),
             ("TO-263 (D2PAK)", r"TO-263")]),
    (U, "Boitiers_DIP", [(f"DIP-{n}", rf"DIP-{n} W") for n in (8, 14, 16, 18, 20, 28, 40)]),
    (U, "Boitiers_SOIC_SSOP_TSSOP", [f"SOIC-{n}" for n in (8, 14, 16)] + [f"TSSOP-{n}" for n in (8, 16, 20)] + ["SSOP-28"]),
    (U, "Boitiers_QFP", ["TQFP-32", "TQFP-44", "LQFP-48", "LQFP-64", "LQFP-100", "LQFP-144"]),
    (U, "Boitiers_QFN_DFN_SON", [f"QFN-{n}" for n in (16, 20, 24, 32, 48)]),
    (J, "JST", [(f"JST {s}", rf"JST[ -]{s}\b") for s in ("PH", "XH", "SH", "GH", "ZH", "EH", "VH")]),
    (J, "Molex", ["KK-254", "PicoBlade", "Micro-Fit", ("Mini-Fit Jr", r"Mini-Fit")]),
    (J, "USB", [("USB-A", r"USB[ -]A\b"), ("USB-B", r"USB[ -]B\b"), ("USB-C", r"USB[ -]C\b"), ("Micro-USB", r"USB[ -]Micro|micro-?USB"),
                ("Mini-USB", r"USB[ -]Mini|mini-?USB")]),
    (J, "Alimentation", ["XT30", "XT60", "XT90", ("Deans (T)", "Deans"), ("Prise DC 2,1 mm", r"BarrelJack|DC[ -]?Jack|jack DC")]),
    (J, "Reseau_RJ", ["RJ45", "RJ11"]), (J, "Audio_et_video", ["HDMI", ("Jack 3,5 mm", r"Jack 3\.5mm|3-5mm")]),
    (J, "Cartes_memoire_et_SIM", ["microSD"]), (J, "Coaxiaux_RF", [("SMA", r"\bSMA"), "BNC", "U.FL"]),
    (J, "Sub_D", ["DSUB-9", "DSUB-25"]), (J, "Autres_connecteurs", [("GX16 (aviation)", "GX16")]),
    (J, "Barrettes_males", [("Barrette mâle 1x40 pas 2,54", r"PinHeader 1x40 P2\.54mm Vertical")]),
    (J, "Barrettes_femelles", [("Barrette femelle 1x40 pas 2,54", r"PinSocket 1x40 P2\.54mm Vertical")]),
    (B, "", ["KF301", "KF2510", ("Phoenix MKDS", "MKDS"), ("Phoenix MSTB 2,5", "MSTB"), ("WAGO 221", r"221-41"), ("WAGO 222", r"222-41"),
             ("WAGO 235", r"235-"), ("WAGO 2002 (rail DIN)", r"2002-")]),
    (S, "", [("Bouton 6x6", r"PUSH[ -]6mm|6x6"), ("Bouton 12x12", r"12\.0x12\.0|PUSH-12mm|12mm"), ("Cherry MX", r"cherry.?MX"),
             ("Omron SS-5GL", r"SS-5GL"), ("KCD1", "KCD1"), ("Arrêt d'urgence 22 mm", r"urgence|emergency|LAY37"), ("EC11", "EC11"),
             ("Relais SRD-05VDC", r"SRD-05"), ("Omron G5LE", "G5LE"), ("SSR-25DA", "SSR-25")]),
    (A, "", [("LCD 1602", "1602"), ("LCD 2004", r"2004|4x20"), ("OLED 0,91 pouce", r"0\.91"), ("OLED 0,96 pouce", r"0\.96"),
             ("OLED 1,3 pouce", r"1\.3in.*OLED|OLED.*1\.3"), ("TFT 2,8 pouces", r"2\.8"), ("TFT 3,5 pouces", r"3\.5"),
             ("Écran Raspberry Pi 7 pouces", r"raspberry pi display"), "TM1637", "MAX7219", "WS2812B", ("LED 5 mm", r"LED D5\.0mm"),
             ("LED 3 mm", r"LED D3\.0mm")]),
    (K, "", ["DHT11", "DHT22", "BME280", "BMP280", "DS18B20", ("HC-SR04", r"HC-?SR04"), "HC-SR501", "VL53L0X", "VL53L1X", ("MPU-6050", r"MPU-?6050"),
             "BNO055", "INA219", "ACS712", "BH1750", "TCS34725", "TTP223", ("MQ-2", r"MQ-?2\b"), ("SCD40", r"SCD-?40"), "HX711", "AS5600", "A3144"]),
    (DEV, "Arduino", [("Arduino Uno R3", r"uno"), ("Arduino Mega 2560", "mega"), ("Arduino Nano", r"arduino nano"), ("Arduino Pro Mini", r"pro mini"),
                      ("Arduino Micro", r"arduino micro\b"), ("Arduino Uno R4", r"uno r4")]),
    (DEV, "ESP32_et_ESP8266", [("ESP32 DevKit", r"esp32.*kit"), "ESP32-S3-DevKitC", "ESP32-C3 SuperMini", "ESP32-CAM", ("NodeMCU", "nodemcu"),
                               ("Wemos D1 mini", r"d1 mini"), "ESP-01"]),
    (DEV, "Raspberry_Pi", [("Raspberry Pi 3B+", r"(pi|raspberry)[ -]?3"), ("Raspberry Pi 4B", r"(pi|raspberry)[ -]?4"), ("Raspberry Pi 5", r"PI-5|rpi-5"),
                           ("Raspberry Pi Zero 2 W", r"zero"), ("Raspberry Pi Pico", r"Pico"), ("Raspberry Pi Pico W", r"Pico ?W|Pico-W"),
                           ("Raspberry Pi Pico 2", r"PICO-2"), ("Compute Module 5", r"CM5")]),
    (DEV, "", [("STM32 Blue Pill", r"blue ?pill|STM32F103"), "Teensy 4.0", "Teensy 4.1", ("Seeed XIAO", "XIAO"), ("BBC micro:bit", r"micro.?bit")]),
    (RF, "", [("ESP32-WROOM-32", r"ESP32-WROOM-32"), ("ESP32-S3-WROOM-1", r"S3-WROOM-1"), ("ESP32-C3-MINI-1", r"C3-MINI-1"), ("ESP-12F", r"ESP-12"),
              "NRF24L01", ("Ra-02 (SX1278)", r"Ra-?02|SX1278"), "RFM95", "HC-05", ("NEO-6M", r"NEO-?6M"), ("ZED-F9P", r"ZED-?F9P"), "SIM800L", "PN532",
              ("RC522", "RC522")]),
    (P, "", [("Support 18650", "18650"), ("Support CR2032", r"2032"), "TP4056", "LM2596", "XL6019", "MP1584", "XL4015", ("HLK-PM01", r"HLK-PM|HLK-5M"),
             ("Mean Well LRS-350", "LRS-350"), ("Mean Well HDR-60", "HDR-60")]),
    (M, "", ["A4988", "DRV8825", "TMC2209", "L298N", "ULN2003", "PCA9685", "BTS7960", "ADS1115", "MCP23017", "DS3231"]),
    (SON, "", ["MAX98357", "DFPlayer Mini"]), (T, "", [("Dissipateur TO-220", r"TO-220"), ("TEC1-12706 (40x40)", r"TEC1-12706")]),
)
_SIZES = {"Arduino Uno R3": "68.6x53.4", "Arduino Mega 2560": "101.5x53.3", "Arduino Nano": "45x18", "Raspberry Pi 4B": "85x56",
          "Raspberry Pi 3B+": "85x56", "Raspberry Pi 5": "85x56", "Raspberry Pi Zero 2 W": "65x30", "Raspberry Pi Pico": "51x21"}
_PAGES = {                                   # fiches officielles, contrôlées le 13/12/2026
    "Arduino Nano": (_ARDUINO + "nano/", "Arduino"), "Arduino Uno R4": (_ARDUINO + "uno-r4-minima/", "Arduino"),
    "Arduino Micro": (_ARDUINO + "micro/", "Arduino"),
    "Raspberry Pi 4B": (_PI + "545-raspberry-pi-4-model-b", "Raspberry Pi"), "Raspberry Pi 3B+": (_PI + "532-raspberry-pi-3-model-b", "Raspberry Pi"),
    "Raspberry Pi Zero 2 W": (_PI + "584-raspberry-pi-zero-2-w", "Raspberry Pi"),
}


def _wanted() -> tuple[Wanted, ...]:
    result = []
    for family, subfamily, references in _PRIORITY:
        for item in references:
            name, pattern = item if isinstance(item, tuple) else (item, re.escape(item))
            page, maker = _PAGES.get(name, ("", ""))
            result.append(Wanted(family, subfamily, name, pattern, _SIZES.get(name, ""), page, maker))
    return tuple(result)


STEPS = (("Composants passifs", (R, C, L, Q)), ("Semi-conducteurs et circuits intégrés", (D, U)), ("Connecteurs et borniers", (J, B)),
         ("Interrupteurs, relais et affichage", (S, A)), ("Capteurs", (K,)), ("Cartes et modules", (DEV, RF, M)),
         ("Alimentation, audio, refroidissement et montage", (P, SON, T, BOX)))

ELECTRONIC = Domain(
    "electronique", "Collection électronique", "Rapport de la collection électronique", "FUSION360_BIBLIOTHEQUE_ELECTRONIQUE",
    "RAPPORT_COLLECTION_ELECTRONIQUE.html", FAMILIES, STEPS, _wanted(), ("Ultra Librarian", "Component Search Engine", "PARTcommunity / 3Dfindit"),
    "environ 2 Go", notes=(
        "Les modèles déjà indexés dans tes dossiers sont décrits ici sans être copiés ni déplacés.",
        "Un modèle de boîtier (SOIC-8, TO-220…) sert à tous les composants qui utilisent ce boîtier."))
