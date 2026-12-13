"""Classement des pièces électroniques des dépôts libres : Adafruit, SparkFun, Espressif, Seeed, FreeCAD-library, Raspberry Pi.

Une règle reçoit le chemin et le nom du fichier ; elle renvoie (famille, sous-famille, préfixe, référence, dimensions,
fabricant, cotes attendues, remarque), ou None si le fichier n'a pas sa place dans la collection.
"""
from __future__ import annotations

import re

from collection import kicad_rules
from collection.candidate import mm
from collection.tree_electronic import A, B, BOX, DEV, J, K, M, P, Q, R, RF, S, SON, T

# --- Adafruit ---------------------------------------------------------------
# Pièces mécaniques, déjà classées dans la collection mécanique.
_ADAFRUIT_OTHER = re.compile(r"^(1143|2201|2307|1221|1253|1866|2941|711|3777|3802|324|858|413|2629|4631|3722) |^858per")
# Premier motif reconnu dans le nom : (famille, sous-famille, préfixe)
_ADAFRUIT = [(re.compile(pattern, re.I), value) for pattern, value in (
    (r"\bcase$|enclosure|aluminum box|bottom-plate|keyplate", (BOX, "Boitiers", "BOITIER")),
    (r"cable|^6118", (J, "Cables", "CABLE")),
    (r"mag connector|TRS jack|USB-C Plug Breakout|DC Jack", (J, "Autres_connecteurs", "CONNECTEUR")),
    (r"HDMI TFP401|TPF401|TFP401|5in HDMI|RA8875|DVI adapter", (A, "Ecrans_LCD_et_TFT", "INTERFACE-ECRAN")),
    (r"micro ?USB Breakout|USB C Breakout|USB-C Vertical|USB C Fixer|MCP2221|CH334F|TXB|3V to 5V|RS-232|ISO1540|LTC4311|PCA954|"
     r"5 Port Hub|Wiz5500|CAN Pal|Pixel Shifter", (M, "Interfaces_et_bus", "INTERFACE")),
    # cartes
    (r"cowbell", (DEV, "Extensions_et_cartes_filles", "EXTENSION-PICO")), (r"\bBFF\b", (DEV, "Extensions_et_cartes_filles", "EXTENSION-QT-PY")),
    (r"feather\s?wing|\bwing\b|doubler|tripler", (DEV, "Extensions_et_cartes_filles", "EXTENSION-FEATHER")),
    (r"bonnet|\bhat\b|PiTFT|PiRTC|Pi STEMMA|gizmo|MotorShield|Teensy Feather Adapter|Lipo Backpack|crickit",
     (DEV, "Extensions_et_cartes_filles", "EXTENSION")),
    (r"\bfeather\b", (DEV, "Famille_Feather", "CARTE-FEATHER")),
    (r"Wii Nunchuck|PC Joystick", (M, "Interfaces_et_bus", "INTERFACE")),
    (r"HUZZAH ESP8266|ESP32|MagTag|Funhouse|Qualia|Matrix Portal S3|MEMENTO|Sparkle Motion", (DEV, "ESP32_et_ESP8266", "CARTE")),
    (r"trinket|gemma|itsybitsy|qt ?py|trinkey|KB2040|metro mini|teensy|Iot Button", (DEV, "Microcontroleurs_compacts", "CARTE")),
    (r"metro|grand central", (DEV, "Arduino", "CARTE-FORMAT-ARDUINO")),
    (r"circuit playground|pyportal|pybadge|pygamer|edgebadge|hallowing|monster m4sk|clue|macropad|matrix portal|fruit jam|LED Glasses nRF",
     (DEV, "Cartes_completes", "CARTE")),
    (r"pizero|piezo", (SON, "Buzzers", "BUZZER")), (r"perma ?-?proto|breadboard", (M, "Cartes_de_prototypage", "PLAQUE-ESSAI")),
    # radio
    (r"FONA", (RF, "GSM", "MODULE-GSM")), (r"GPS", (RF, "GNSS", "MODULE-GNSS")), (r"\bNFC|RFID", (RF, "RFID_et_NFC", "MODULE-NFC")),
    # alimentation
    (r"holder|CR2032|coincell|coin cell", (P, "Supports_de_piles", "SUPPORT-PILE")),
    (r"MicroLipo|micro lipo|lipo.*charger|USB Solar|bq25185|lilon|MAX17048|LC709203|charger", (P, "Chargeurs", "CHARGEUR")),
    (r"mah\b.*(batt|lipo)?|battery", (P, "Accumulateurs_et_piles", "ACCUMULATEUR")),
    (r"powerboost|verter|miniboost|MPM3610|TPS6|HUSB238|LM73100", (P, "Convertisseurs_DC_DC", "CONVERTISSEUR")),
    # audio
    (r"MAX9744|PAM8302|MAX98|FX ?Sound|EZ-SFX|PCM5|TLV320|stemma speaker|audio", (SON, "Amplificateurs_et_lecteurs", "AUDIO")),
    (r"speaker", (SON, "Haut_parleurs", "HAUT-PARLEUR")), (r"mic\b|microphone", (SON, "Microphones", "MICROPHONE")),
    # commande
    (r"joystick|thumbstick|joycon|gamepad|joy\b|rotary|encoder", (S, "Encodeurs_et_joysticks", "ENCODEUR-JOYSTICK")),
    (r"neokey|trellis|keypad", (S, "Claviers", "CLAVIER")), (r"micro switch", (S, "Microrupteurs_et_fins_de_course", "MICRORUPTEUR")),
    (r"arcade|metal button|RGB button|16mm button|pushbutton|PB86|soft button|STEMMA Buttons", (S, "Boutons_de_panneau", "BOUTON")),
    (r"tactile", (S, "Boutons_poussoirs_traversants", "BOUTON")), (r"slide switch|toggle|power switch|8-way|on off", (S, "Interrupteurs", "INTERRUPTEUR")),
    (r"potentiometer|neopot|neoslider|slider", (R, "Potentiometres", "POTENTIOMETRE")),
    # affichage
    (r"e-?ink|epaper|e-?paper", (A, "Ecrans_papier_electronique", "ECRAN-EPAPER")), (r"oled", (A, "Ecrans_OLED", "ECRAN-OLED")),
    (r"tft|lcd|sharp memory|display breakout", (A, "Ecrans_LCD_et_TFT", "ECRAN")),
    (r"7.?segment|alphanum|alphanumeric", (A, "Afficheurs_7_segments", "AFFICHEUR")),
    (r"neopixel|neoring|neomatrix|matrix|LED glasses|IS31FL", (A, "Matrices_et_rubans_LED", "LED-ADRESSABLE")),
    (r"LED driver|AW9523|neodriver|constant current", (M, "Pilotes_LED", "PILOTE-LED")),
    (r"laser|3W RGB LED|IR LED|IR remote", (A, "Optoelectronique", "OPTO")),
    # capteurs
    (r"soil|NAU7802|spy camera", (K, "Autres_capteurs", "CAPTEUR")),
    (r"BM[EP]\d+|MLP3115|MPRLS|DPS310|LPS28|SPA006", (K, "Pression", "CAPTEUR-PRESSION")),
    (r"SHT|AHT|MCP9808|ADT7410|temp", (K, "Temperature_et_humidite", "CAPTEUR-TEMPERATURE")),
    (r"AMG88|MLX906", (K, "Temperature_et_humidite", "CAPTEUR-THERMIQUE")),
    (r"VL\d|VL5|TMF88|APDS|VCNL|STHS34|TCRT1000|ToF", (K, "Distance_et_presence", "CAPTEUR-DISTANCE")),
    (r"BNO0|LIS3DH|LSM6|ADXL|MSA301|IMU|accel", (K, "Mouvement_et_orientation", "CAPTEUR-MOUVEMENT")),
    (r"LIS3MDL|MLX90393|MMC5603|QMC5883|AS5600|magnet", (K, "Magnetiques", "CAPTEUR-MAGNETIQUE")),
    (r"AS7341|TCS|TSL|VEML|MAX44009|OPT4048|photo|light|lux|UV", (K, "Lumiere_et_couleur", "CAPTEUR-LUMIERE")),
    (r"SGP|SCD|ENS16|PMSA|SEN[56]X|gas|CO2", (K, "Gaz_et_air", "CAPTEUR-AIR")), (r"INA\d", (K, "Courant_et_tension", "CAPTEUR-COURANT")),
    (r"CAP1188|MPR121|touch|TSC2007", (K, "Tactiles", "CAPTEUR-TACTILE")),
    # modules
    (r"DRV|A4988|TMC|STSPIN|motor|servo driver|solenoid driver|EMC2101|MOSFET", (M, "Pilotes_de_moteurs", "PILOTE")),
    (r"ADS\d|ADC|DAC|DS3502|digital pot|MCP23017|expander|TCA8418", (M, "Conversion_et_entrees_sorties", "ENTREES-SORTIES")),
    (r"RTC|DS3231|EEPROM|micro ?SD", (M, "Horloges_et_memoires", "MEMOIRE-HORLOGE")),
)]


_ADAFRUIT_NAMES = {"2000 ProTrinket 5V": "ProTrinket 5V", "4062 nRF52840 Feather": "nRF52840 Feather", "1739 Pizero Large": "Piezo Large", "3967 VL5SL1X TOF Sensor": "VL53L1X TOF Sensor"}


def _reference(stem: str, drop: str = "") -> str:
    """Nom d'origine, sans répétition du fabricant : « 2652 Adafruit BME280 » -> « 2652-BME280 »."""
    text = re.sub(rf"(?i)\b({drop})\b" if drop else r"(?!)", " ", stem)
    return re.sub(r"[\s_,()]+", "-", text.strip(" _-")).strip("-").upper()


def adafruit(path: str, stem: str):
    folder = path.split("/", 1)[0]
    if _ADAFRUIT_OTHER.search(folder):
        return None
    number = re.match(r"\d{2,5}(?= )", folder)
    # Le numéro de produit du dossier fait foi : quelques fichiers en portent un autre, ou le répètent.
    name = _ADAFRUIT_NAMES.get(folder) or re.sub(r"(?i)\.f3d$", "", stem)
    if number and not name.startswith("3104"):
        name = f"{number[0]} " + re.sub(r"^(\d{2,5}[ \-]+)+(?=[A-Za-z\d])", "", name)
    found = next((value for rule, value in _ADAFRUIT if rule.search(name)), None) or \
        next((value for rule, value in _ADAFRUIT if rule.search(folder)), (M, "Autres_modules", "MODULE"))
    note = "Modèle publié par Adafruit."
    if stem.startswith("335 MOSFET"):
        note += " Le fichier s'appelle N-channel alors que son dossier annonce un MOSFET canal P (355)."
    return (*found, _reference(name, "adafruit|breakout"), "", "Adafruit", [], note)


# --- SparkFun ---------------------------------------------------------------
_SPARK = {                                   # dossier -> (famille, sous-famille, préfixe)
    "Battery": (P, "Accumulateurs_et_piles", "PILE"), "Board": (DEV, "Arduino", "CARTE"), "Camera": (K, "Autres_capteurs", "CAMERA"),
    "Connector": (J, "Autres_connecteurs", "CONNECTEUR"), "Display": (A, "Ecrans_OLED", "ECRAN-OLED"),
    "Electromechanical": (S, "Relais", "RELAIS"), "GNSS": (RF, "GNSS", "MODULE-GNSS"), "RF": (RF, "WiFi_et_Bluetooth", "MODULE-RADIO"),
    "Sensor": (K, "Autres_capteurs", "CAPTEUR"), "Switch": (S, "Boutons_poussoirs_CMS", "BOUTON"), "LED": (A, "LED_CMS", "LED"),
    "Semiconductor-Nonstandard": (M, "Autres_modules", "MODULE"), "Resistor": (R, "Potentiometres", "POTENTIOMETRE"),
    "Clock": (Q, "Quartz", "QUARTZ"), "Hardware": (BOX, "Entretoises_pour_circuits", "ENTRETOISE"),
}
_SPARK_NAMES = [(re.compile(pattern), value) for pattern, value in (   # sur « dossier/nom », le premier motif l'emporte
    (r"Connector/(JST|Qwiic)", (J, "JST", "CONNECTEUR")), (r"Connector/(USB)", (J, "USB", "CONNECTEUR")),
    (r"Connector/(Power_Jack)", (J, "Alimentation", "CONNECTEUR")), (r"Connector/(RJ45|MagJack)", (J, "Reseau_RJ", "CONNECTEUR")),
    (r"Connector/Audio", (J, "Audio_et_video", "CONNECTEUR")), (r"Connector/(microSD|L829)", (J, "Cartes_memoire_et_SIM", "CONNECTEUR")),
    (r"Connector/(SMA|RP-SMA|U\.FL)", (J, "Coaxiaux_RF", "CONNECTEUR")), (r"Connector/DE9", (J, "Sub_D", "CONNECTEUR")),
    (r"Connector/FPC", (J, "Nappes_FFC_FPC", "CONNECTEUR")), (r"Connector/IDC", (J, "Nappes_IDC_et_DIN41612", "CONNECTEUR")),
    (r"Connector/(Screw_Terminal)", (B, "Borniers_a_vis", "BORNIER")), (r"Connector/(Plug_Screw|Screw_Cage)", (B, "Borniers_debrochables", "BORNIER")),
    (r"Connector/.*(Socket|Passthrough)", (J, "Barrettes_femelles", "BARRETTE-FEMELLE")), (r"Connector/(\d?x?\d|PinHeader)", (J, "Barrettes_males", "BARRETTE-MALE")),
    (r"Display/2_inch", (A, "Ecrans_LCD_et_TFT", "ECRAN")), (r"Electromechanical/Buzzer", (SON, "Buzzers", "BUZZER")),
    (r"Electromechanical/Roller", (S, "Encodeurs_et_joysticks", "ENCODEUR")), (r"Switch/Slide", (S, "Interrupteurs", "INTERRUPTEUR")),
    (r"Switch/Navigation", (S, "Encodeurs_et_joysticks", "NAVIGATION")), (r"Switch/Push_PTH", (S, "Boutons_poussoirs_traversants", "BOUTON")),
    (r"LED/.*(PTH)", (A, "LED_traversantes", "LED")), (r"RF/.*Antenna|GNSS/.*Antenna", (RF, "Antennes", "ANTENNE")),
    (r"Sensor/SHT", (K, "Temperature_et_humidite", "CAPTEUR-TEMPERATURE")),
    (r"Sensor/(STCC4|SCD|SEN|STC|BMV)", (K, "Gaz_et_air", "CAPTEUR-AIR")), (r"Sensor/(ST_VL|VCNL)", (K, "Distance_et_presence", "CAPTEUR-DISTANCE")),
    (r"Sensor/(VEML)", (K, "Lumiere_et_couleur", "CAPTEUR-LUMIERE")), (r"Sensor/IM", (K, "Mouvement_et_orientation", "CAPTEUR-MOUVEMENT")),
    (r"Sensor/HMC", (K, "Magnetiques", "CAPTEUR-MAGNETIQUE")), (r"Sensor/FPC", (K, "Tactiles", "CAPTEUR")),
    (r"Semiconductor-Nonstandard/(MPM|REC|Ag99)", (P, "Convertisseurs_DC_DC", "CONVERTISSEUR")),
)]
# Boîtiers normalisés et visserie : la bibliothèque KiCad les contient déjà.
_SPARK_SKIP = re.compile(r"LED/LED_(0|1206|PTH_5mm$)|Connector/PinHeader_1x\d+_P2\.54mm_Vertical|Hardware/(Nut|Screw)|Clock/(Cer|Crys|Res)|"
                         r"Resistor/R|RF/(DFN|Filter)")
_SPARK_MAKERS = {"Quectel": "Quectel", "Septentrio": "Septentrio", "u-blox": "u-blox", "zed": "u-blox", "NEO": "u-blox", "UM980": "Unicore", "ESP32": "Espressif",
                 "JST": "JST", "ST_VL": "STMicroelectronics", "SHT": "Sensirion", "SCD": "Sensirion", "SEN5": "Sensirion", "STC": "Sensirion",
                 "BMV": "Bosch", "VCNL": "Vishay", "VEML": "Vishay", "HMC": "Honeywell", "MPM": "Monolithic Power Systems"}


def sparkfun_kicad(path: str, stem: str):
    _, folder, _ = path.split("/", 2) if path.count("/") > 1 else ("", "", "")
    folder = folder.removesuffix(".3dshapes")
    key = f"{folder}/{stem}"
    if folder not in _SPARK or _SPARK_SKIP.match(key):
        return None
    found = next((value for rule, value in _SPARK_NAMES if rule.match(key)), _SPARK[folder])
    maker = next((label for start, label in _SPARK_MAKERS.items() if stem.startswith(start)), "")
    return (*found, _reference(stem, "sparkfun"), "", maker, _spark_sizes(stem), "Modèle publié par SparkFun dans ses bibliothèques KiCad.")


def _spark_sizes(stem: str) -> list[tuple]:
    if match := re.match(r"PinSocket_\dx(\d+)_P([\d.]+)mm", stem):
        return [("cote", round(int(match[1]) * float(match[2]), 2), 0.65)]
    return [("cylindre", 5.0)] if stem.startswith("LED_PTH_5mm") else []


# Ancien dépôt de SparkFun : seules les pièces dont le nom dit ce qu'elles sont.
_SPARK_OLD = {
    "Teensy_3_1": (DEV, "Microcontroleurs_compacts", "CARTE", "TEENSY-3.1", "PJRC"), "RN-52": (RF, "WiFi_et_Bluetooth", "MODULE-RADIO", "RN-52", "Microchip"),
    "MG2639": (RF, "GSM", "MODULE-GSM", "MG2639", "ZTE"), "OLED-0_66-64X48": (A, "Ecrans_OLED", "ECRAN-OLED", "0.66IN-64X48", ""),
    "7-SEGMENT-4DIGIT-YOUNGSUN": (A, "Afficheurs_7_segments", "AFFICHEUR", "4-CHIFFRES", "YoungSun"),
    "RJ11-6": (J, "Reseau_RJ", "CONNECTEUR", "RJ11-6", ""), "SIMHOLDER": (J, "Cartes_memoire_et_SIM", "CONNECTEUR", "SUPPORT-SIM", ""),
    "AUDIO-JACK-_25-INCH-HORIZ-PTH": (J, "Audio_et_video", "CONNECTEUR", "JACK-6.35MM", ""), "USB-B-PTH": (J, "USB", "CONNECTEUR", "USB-B-PTH", ""),
    "DF40C-70DP": (J, "Autres_connecteurs", "CONNECTEUR", "DF40C-70DP", "Hirose"), "SHT1X": (K, "Temperature_et_humidite", "CAPTEUR-TEMPERATURE", "SHT1X", "Sensirion"),
    "HTU21D": (K, "Temperature_et_humidite", "CAPTEUR-TEMPERATURE", "HTU21D", "Measurement Specialties"),
    "VL6180": (K, "Distance_et_presence", "CAPTEUR-DISTANCE", "VL6180", "STMicroelectronics"), "ML8511": (K, "Lumiere_et_couleur", "CAPTEUR-LUMIERE", "ML8511", "Lapis"),
    "BATTCON_12MM": (P, "Supports_de_piles", "SUPPORT-PILE", "BOUTON-12MM", ""), "HeatSink": (T, "Dissipateurs", "DISSIPATEUR", "STEPOKO", "SparkFun"),
    "Battery_Holder_4xAA": (P, "Supports_de_piles", "SUPPORT-PILE", "4XAA", ""), "Deans-Female": (J, "Alimentation", "CONNECTEUR", "DEANS-FEMELLE", "Deans"),
    "Deans-Male": (J, "Alimentation", "CONNECTEUR", "DEANS-MALE", "Deans"), "NAV_SWITCH": (S, "Encodeurs_et_joysticks", "NAVIGATION", "5-DIRECTIONS", ""),
    "Intel_Edison": (DEV, "Cartes_completes", "CARTE", "EDISON", "Intel"),
    **{f"Metal_Pushbutton_{color}": (S, "Boutons_de_panneau", "BOUTON", f"METAL-{label}", "") for color, label in
       (("Red", "ROUGE"), ("Blue", "BLEU"), ("Green", "VERT"), ("Yellow", "JAUNE"), ("White", "BLANC"))},
}
_SPARK_TWICE = re.compile(r"/ID-12_SMD/|audio/AUDIO-JACK|/sim/SIMHOLDER/step")


def sparkfun_old(path: str, stem: str):
    if stem not in _SPARK_OLD or _SPARK_TWICE.search(path):
        return None
    family, sub, prefix, reference, maker = _SPARK_OLD[stem]
    product = re.match(r"products/(\d+)/", path)
    if product and stem.startswith("Metal_"):
        reference += f"-{product[1]}"        # deux diamètres de bouton, distingués par le numéro du produit
    return family, sub, prefix, reference, "", maker, [], "Modèle publié par SparkFun."


# --- Espressif, Seeed, Raspberry Pi -----------------------------------------
# Encombrement des modules, tel que donné par les fiches techniques d'Espressif.
_ESPRESSIF_SIZES = {"ESP32-C3-MINI-1": (13.2, 16.6), "ESP32-C3-WROOM-02": (18, 20), "ESP32-C6-WROOM-1": (18, 25.5), "ESP32-S3-WROOM-1": (18, 25.5),
                    "ESP32-S3-MINI-1": (15.4, 20.5), "ESP32-WROOM-32E": (18, 25.5), "ESP32-WROOM-32D": (18, 25.5), "ESP32-MINI-1": (13.2, 19),
                    "ESP32-S2-MINI-1": (15.4, 20), "ESP32-WROVER-E": (18, 31.4), "ESP32-C6-MINI-1": (13.2, 16.6), "ESP32-H2-MINI-1": (13.2, 16.6)}


def espressif(path: str, stem: str):
    if not stem.startswith("ESP"):
        return None
    sizes = _ESPRESSIF_SIZES.get(stem, ())
    return (RF, "WiFi_et_Bluetooth", "MODULE-RADIO", stem.upper(), "x".join(f"{v:g}" for v in sizes), "Espressif", [("cote", v) for v in sizes],
            "Modèle publié par Espressif.")


def seeed(path: str, stem: str):
    # Le fichier du Wio-E5-LE est 25,4 fois trop grand (pouces pris pour des millimètres) : il n'est pas repris.
    found = {"LoRa-E5-HF_3D_File": (RF, "LoRa_et_radio", "MODULE-RADIO", "WIO-E5"),
             "Wio-SX1262_for_XIAO_3D_file": (RF, "LoRa_et_radio", "MODULE-RADIO", "WIO-SX1262-XIAO"),
             "himax": (BOX, "Boitiers", "BOITIER", "GROVE-VISION-AI-V2")}.get(stem)
    return (*found, "", "Seeed Studio", [], "Modèle publié par Seeed Studio.") if found else None


PIP_FILES, PIP_PAGES = "https://pip-assets.raspberrypi.com/categories/", "https://pip.raspberrypi.com/categories/"
_NO_LICENSE = "Téléchargement public du fabricant, licence non jointe au fichier"
_MIT = "MIT (Raspberry Pi Ltd)"
# (référence, page, archive, fichier dans l'archive, licence, dimensions, cotes attendues)
RASPBERRY_PI = (
    ("PI-5", "892-raspberry-pi-5", "RP-010083-CA-1-rpi-5%203D%20STEP%20-%20No%20Graphics%20small%20file.zip", "rpi-5b_no_graphics.step", _MIT,
     "85x56", [("min", 85.0), ("min", 56.0)]),
    ("PICO", "610-raspberry-pi-pico", "RP-008311-DS-1-Pico-R3-step.zip", "Pico-R3.step", _NO_LICENSE, "51x21", [("cote", 21.0)]),
    ("PICO-W", "686-raspberry-pi-pico-w", "RP-008318-DS-1-PicoW-step.zip", "PicoW.stp", _NO_LICENSE, "51x21", [("cote", 21.0)]),
    ("PICO-2", "1005-raspberry-pi-pico-2", "RP-009061-CA-2-Pico%202%20-%203D%20STEP.zip", "rpi_pico2.step", _MIT, "51x21", [("cote", 21.0)]),
    ("PICO-2-H", "1264-raspberry-pi-pico-2-with-headers", "RP-009062-CA-2-Pico%202%20H%20-%203D%20STEP.zip", "rpi_pico2h.step", _MIT, "51x21",
     [("cote", 21.0)]),
    ("CM5", "1096-design-files", "RP-007222-DD-2-rpi-cm5%203D_STEP.zip", "CM5R5-3dsteps.step", _NO_LICENSE, "55x40", [("cote", 55.0), ("cote", 40.0)]),
)

# --- step.parts -------------------------------------------------------------
STEP_PARTS_CATEGORIES = ("mechanical-hardware", "enclosure", "thermal")
_SUPPORTS = {"snap_in_pcb_support": "CLIPSABLE", "adhesive_backed_pcb_support": "ADHESIF", "swage_pcb_standoff": "A-SERTIR",
             "press_fit_pcb_standoff": "A-FORCER"}


def _card_guide(item, a, name):
    kind = "CLIP-RETENUE" if "retain" in item["id"] else "GUIDE-CARTE"
    return BOX, "Supports_de_circuits_imprimes", kind, f"CARTE-{mm(a['boardThicknessMm'])}", f"{mm(a['lengthMm'])}mm", [("max", a["lengthMm"])]


def _shapeless(family: str, subfamily: str, prefix: str):
    """Familles écartées par step_parts_rules : signalées dans les rapports, jamais téléchargées."""
    return lambda item, a, name: (family, subfamily, prefix, name, "", [])


STEP_PARTS = {                               # famille -> (famille, sous-famille, préfixe, référence, dimensions, cotes attendues)
    "pcb-support": lambda item, a, name: (BOX, "Entretoises_pour_circuits", "SUPPORT-CIRCUIT", _SUPPORTS[a["supportKind"]],
                                          f"{a['threadOrHoleSize']}x{mm(a['heightMm'])}", [("cote", a["heightMm"])] if "standoff" in a["supportKind"] else []),
    "pcb-card-guide": _card_guide,
    "heatsink-profile": lambda item, a, name: (T, "Dissipateurs", "DISSIPATEUR", "PROFILE", f"{a['heatsinkProfileWidth'].split()[0]}x{mm(a['lengthMm'])}",
                                               [("cote", float(a["heatsinkProfileWidth"].split()[0])), ("cote", a["lengthMm"])]),
    "heat-pipe": lambda item, a, name: (T, "Caloducs", "CALODUC", "DROIT", f"D{a['heatPipeDiameter'].split()[0]}x{mm(a['lengthMm'])}",
                                        [("cylindre", float(a["heatPipeDiameter"].split()[0])), ("max", a["lengthMm"])]),
    "project-box": _shapeless(BOX, "Boitiers", "BOITIER"), "din-rail-enclosure": _shapeless(BOX, "Boitiers_rail_DIN", "BOITIER"),
    "cable-gland-grommet": _shapeless(BOX, "Passe_cables", "PASSE-CABLE"), "peltier-module": _shapeless(T, "Modules_Peltier", "PELTIER"),
    "thermal-pad": _shapeless(T, "Interfaces_thermiques", "PAD"), "heat-spreader": _shapeless(T, "Interfaces_thermiques", "PLAQUE"),
}

# --- FreeCAD-library --------------------------------------------------------
_E = "Electronics Parts/"
_FREECAD = {                                 # fin de chemin -> (famille, sous-famille, préfixe, référence, dimensions, fabricant)
    "battery-AA.step": (P, "Accumulateurs_et_piles", "PILE", "AA", "14.5x50.5", "", [("cylindre", 14.5), ("max", 50.5, 1)]),
    "battery-AAA.step": (P, "Accumulateurs_et_piles", "PILE", "AAA", "10.5x44.5", "", [("cylindre", 10.5), ("max", 44.5, 1)]),
    "battery-holder-4-AAA.step": (P, "Supports_de_piles", "SUPPORT-PILE", "4XAAA", "", ""),
    "battery-holder-8-AAA.step": (P, "Supports_de_piles", "SUPPORT-PILE", "8XAAA", "", ""),
    "battery_lipo_3_7v_240mAh.step": (P, "Accumulateurs_et_piles", "ACCUMULATEUR", "LIPO-3.7V-240MAH", "", ""),
    "Yuasa_NP7-12_F1.step": (P, "Accumulateurs_et_piles", "BATTERIE", "NP7-12", "151x65x97.5", "Yuasa", [("cote", 151.0), ("cote", 65.0)]),
    "Schneider_EZ9F16110_MCB.step": (P, "Alimentations_et_disjoncteurs", "DISJONCTEUR", "EZ9F16110", "", "Schneider Electric"),
    "LM2596S_Buck_Module_43x21.step": (P, "Convertisseurs_DC_DC", "CONVERTISSEUR", "LM2596S", "43x21", "", [("cote", 43.0, 1), ("cote", 21.0, 1)]),
    "EmergencyButton-Disk_LAY37.step": (S, "Boutons_de_panneau", "ARRET-URGENCE", "LAY37-DISQUE", "22mm", ""),
    "EmergencyButton-noDisk_LAY37.step": (S, "Boutons_de_panneau", "ARRET-URGENCE", "LAY37", "22mm", ""),
    "endstop-v1-2-makerbot.step": (S, "Microrupteurs_et_fins_de_course", "FIN-DE-COURSE", "V1.2", "", "MakerBot"),
    "Endstop/endstop.stp": (S, "Microrupteurs_et_fins_de_course", "FIN-DE-COURSE", "MODULE", "", ""),
    "endstopsmall.stp": (S, "Microrupteurs_et_fins_de_course", "FIN-DE-COURSE", "MODULE-PETIT", "", ""),
    "microswitch-ESS05-EGE.step": (S, "Microrupteurs_et_fins_de_course", "MICRORUPTEUR", "ESS05-EGE", "", ""),
    "DHB12.stp": (M, "Pilotes_de_moteurs", "PILOTE", "DHB12", "", ""), "L298N.step": (M, "Pilotes_de_moteurs", "PILOTE", "L298N", "", ""),
    "IRM-60 ST power supply.step": (P, "Convertisseurs_AC_DC", "CONVERTISSEUR", "IRM-60-ST", "", "Mean Well"),
    "Switching power supply.step": (P, "Alimentations_et_disjoncteurs", "ALIMENTATION", "DECOUPAGE-CAPOT-PERFORE", "", ""),
    "Black mushroom head push button - 22 mm.step": (S, "Boutons_de_panneau", "BOUTON", "CHAMPIGNON-NOIR", "22mm", ""),
    "Blue Push-button - 22 mm.step": (S, "Boutons_de_panneau", "BOUTON", "BLEU", "22mm", ""),
    "Emergency stop mushroom head push-button - 22 mm.step": (S, "Boutons_de_panneau", "ARRET-URGENCE", "CHAMPIGNON", "22mm", ""),
    "Green Push-button - 22 mm.step": (S, "Boutons_de_panneau", "BOUTON", "VERT", "22mm", ""),
    "Green mushroom head push button - 22 mm.step": (S, "Boutons_de_panneau", "BOUTON", "CHAMPIGNON-VERT", "22mm", ""),
    "Red Push-button - 22 mm.step": (S, "Boutons_de_panneau", "BOUTON", "ROUGE", "22mm", ""),
    "Red mushroom head push button - 22 mm.step": (S, "Boutons_de_panneau", "BOUTON", "CHAMPIGNON-ROUGE", "22mm", ""),
    "Antenna-GNSS-STA-901A.step": (RF, "Antennes", "ANTENNE", "GNSS-STA-901A", "", ""),
    "cherry-mx-basic.step": (S, "Claviers", "TOUCHE", "CHERRY-MX", "", "Cherry"),
    "pushbutton-right-angle.step": (S, "Boutons_poussoirs_traversants", "BOUTON", "COUDE", "", ""),
    "Buzzers/Buzzer.step": (SON, "Buzzers", "BUZZER", "FREECAD", "", ""),
    "3-5mm-audio-jack.step": (J, "Audio_et_video", "CONNECTEUR", "JACK-3.5MM", "", ""),
    "rj45-ethernet-PCB-with-leds.step": (J, "Reseau_RJ", "CONNECTEUR", "RJ45-LED", "", ""),
    "hdmi-connector.step": (J, "Audio_et_video", "CONNECTEUR", "HDMI", "", ""),
    "sata-data.step": (J, "Autres_connecteurs", "CONNECTEUR", "SATA-DONNEES", "", ""),
    "USB-2_0-type-A-Dual-Stacked-jack-PCB.step": (J, "USB", "CONNECTEUR", "USB-A-DOUBLE", "", ""),
    "USB-2_0-type-B-jack-PCB.step": (J, "USB", "CONNECTEUR", "USB-B", "", ""),
    "mini-usb-b-female-smd.step": (J, "USB", "CONNECTEUR", "MINI-USB-B", "", ""),
    "smd/USB-micro-B.step": (J, "USB", "CONNECTEUR", "MICRO-USB-B", "", ""),
    "3pin-buckled-female-2.54mm-connector.step": (J, "Autres_connecteurs", "CONNECTEUR", "FEMELLE-VERROUILLE-3P", "P2.54", ""),
    "housing-2-54mm-2p.step": (J, "Autres_connecteurs", "CONNECTEUR", "BOITIER-DUPONT-2P", "P2.54", ""),
    "jack_DC_2.1mm_PCB.step": (J, "Alimentation", "CONNECTEUR", "JACK-DC", "2.1mm", ""),
    **{f"dupont-2_54mm-female-conn-1x{n}.step": (J, "Autres_connecteurs", "CONNECTEUR", f"DUPONT-FEMELLE-1X{n}", "P2.54", "") for n in range(1, 6)},
    **{f"pcb-terminal-block-female-1x{n}.step": (B, "Borniers_a_vis", "BORNIER", f"1X{n}", "", "") for n in (2, 4, 6)},
    "terminal-block-male-straight-4-ways.step": (B, "Borniers_debrochables", "BORNIER", "MALE-1X4", "", ""),
    "Display 7 segmentos.step": (A, "Afficheurs_7_segments", "AFFICHEUR", "7-SEGMENTS", "", ""),
    "lcd-4x20-backlight.step": (A, "Ecrans_LCD_et_TFT", "ECRAN", "LCD-2004-4X20", "", ""),
    "2-4_tft_spi_240x320.step": (A, "Ecrans_LCD_et_TFT", "ECRAN", "TFT-2.4-SPI-240X320", "", ""),
    "3.5_RPi_tft_display_spi_480x320.step": (A, "Ecrans_LCD_et_TFT", "ECRAN", "TFT-3.5-RPI-SPI-480X320", "", ""),
    "heat-sink-19x19x5mm.step": (T, "Dissipateurs", "DISSIPATEUR", "", "19x19x5", "", [("cote", 19.0), ("cote", 19.0), ("cote", 5.0)]),
    "heat-sink-8x6x5.step": (T, "Dissipateurs", "DISSIPATEUR", "", "8x6x5", "", [("cote", 8.0), ("cote", 6.0), ("cote", 5.0)]),
    "Inductive-Proximity-Sensor.step": (K, "Distance_et_presence", "CAPTEUR-INDUCTIF", "PROXIMITE", "", ""),
    "jumper-cap-2.54mm.step": (J, "Autres_connecteurs", "CAVALIER", "", "P2.54", ""),
    "bargraph.step": (A, "LED_traversantes", "LED", "BARGRAPHE", "", ""),
    "Component_IR.step": (K, "Distance_et_presence", "CAPTEUR-OPTIQUE", "IR-REFLEXION", "", ""),
    "SHARP-0A41SK.step": (K, "Distance_et_presence", "CAPTEUR-DISTANCE", "0A41SK", "", "Sharp"),
    "SHARP-2Y0A02.step": (K, "Distance_et_presence", "CAPTEUR-DISTANCE", "2Y0A02", "", "Sharp"),
    "Photoresistor.step": (K, "Lumiere_et_couleur", "PHOTORESISTANCE", "", "", ""),
    "Potentiometer/Potentiometer.step": (R, "Potentiometres", "POTENTIOMETRE", "AXE", "", ""),
    "rotary-resistor-M64W103KB40.step": (R, "Potentiometres", "POTENTIOMETRE", "M64W103KB40", "", ""),
    "rotatory-encoder.step": (S, "Encodeurs_et_joysticks", "ENCODEUR", "ROTATIF", "", ""),
    "RoundRockerSwitch2Pins.step": (S, "Interrupteurs", "INTERRUPTEUR", "BASCULE-ROND-2P", "", ""),
    "RoundRockerSwitch3Pins.step": (S, "Interrupteurs", "INTERRUPTEUR", "BASCULE-ROND-3P", "", ""),
    "Microswitch_SPDT_Horizontal_L.step": (S, "Microrupteurs_et_fins_de_course", "MICRORUPTEUR", "SPDT-HORIZONTAL-G", "", ""),
    "Microswitch_SPDT_Horizontal_R.step": (S, "Microrupteurs_et_fins_de_course", "MICRORUPTEUR", "SPDT-HORIZONTAL-D", "", ""),
    "Microswitch_SPDT_Vertical.step": (S, "Microrupteurs_et_fins_de_course", "MICRORUPTEUR", "SPDT-VERTICAL", "", ""),
    "Interuptor conmutador 1P2T PCB.step": (S, "Interrupteurs", "INTERRUPTEUR", "LEVIER-1P2T", "", ""),
    "slide-sw-spdt-right-angle.step": (S, "Interrupteurs", "INTERRUPTEUR", "GLISSIERE-SPDT-COUDE", "", ""),
    "slide-sw-spdt.step": (S, "Interrupteurs", "INTERRUPTEUR", "GLISSIERE-SPDT", "", ""),
}


def freecad(path: str, stem: str):
    if not path.startswith(("Electrical Parts/", _E)):
        return None
    for end, value in _FREECAD.items():
        if path.endswith("/" + end):
            return (*value[:6], value[6] if len(value) > 6 else [], "")
    return None


# --- modèles de l'utilisateur, décrits sans être copiés ---------------------
_LOCAL = [(re.compile(pattern, re.I), value) for pattern, value in (   # sur le chemin complet
    (r"nema|servo|planetary", None),         # pièces mécaniques
    (r"Affichage.*OLED", (A, "Ecrans_OLED")), (r"Affichage", (A, "Ecrans_LCD_et_TFT")),
    (r"support accus|battery holder", (P, "Supports_de_piles")), (r"TP4056", (P, "Chargeurs")), (r"LM2596|XL6019", (P, "Convertisseurs_DC_DC")),
    (r"BH1750|LTR-390", (K, "Lumiere_et_couleur")), (r"BME280", (K, "Pression")), (r"DHT", (K, "Temperature_et_humidite")),
    (r"HC-?SR", (K, "Distance_et_presence")), (r"INA219", (K, "Courant_et_tension")), (r"TTP223", (K, "Tactiles")), (r"\\Capteurs\\", (K, "Autres_capteurs")),
    (r"Arduino", (DEV, "Arduino")), (r"Heltec|ESP32|Wemos", (DEV, "ESP32_et_ESP8266")), (r"KF301", (B, "Borniers_a_vis")), (r"Wago", (B, "Borniers_a_ressort")),
    (r"clavier|membrane", (S, "Claviers")), (r"relais|relay", (S, "Relais")), (r"\\Connectique et commande\\[^\\]+$", (BOX, "Boitiers_rail_DIN")),
    (r"A4988|ULN2003|PWM_Driver", (M, "Pilotes_de_moteurs")),
)]
_CAPACITOR = re.compile(r"electr (\d+(?:\.\d+)?) ?x ?(\d+(?:\.\d+)?)mm", re.I)


def local_rule(path: str):
    """(famille, sous-famille, fabricant, dimensions, cotes, origine KiCad ?) d'un modèle indexé sur place, ou None."""
    folder, _, name = path.rpartition("\\")
    stem, parent = name.rsplit(".", 1)[0], folder.rsplit("\\", 1)[-1]
    if "kicad" in folder.lower():
        found = kicad_rules.kicad_rule(parent, stem)
        return (*found, True) if found else None
    if size := _CAPACITOR.search(stem):      # la longueur du nom exclut les broches
        from collection.tree_electronic import C
        return C, "Electrolytiques_traversants", "", f"{size[1]}x{size[2]}", [("cylindre", float(size[1]))], False
    for rule, value in _LOCAL:
        if rule.search(path):
            return (*value, "", "", [], False) if value else None
    return None
