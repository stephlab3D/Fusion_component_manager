"""Collection mécanique : arborescence et références prioritaires."""
from __future__ import annotations

import re

from collection.domain import Domain, Wanted

# dossier -> (libellé, catégorie de la bibliothèque, sous-dossiers)
FAMILIES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "01_ROULEMENTS": ("Roulements", "01_ROULEMENTS", (
        "Roulements_radiaux", "Roulements_axiaux", "Roulements_coniques", "Roulements_aiguilles", "Roulements_etanches",
        "Roulements_minatures", "Butées_a_billes", "Paliers_roulements")),
    "02_GUIDAGES_LINEAIRES": ("Guidages linéaires", "02_GUIDAGES_LINEAIRES", (
        "Rails_MGN", "Rails_HGR", "Patins_lineaires", "Douilles_LM", "Douilles_a_billes", "Guidages_cylindriques",
        "Rails_de_precision")),
    "03_VIS_ET_FIXATIONS": ("Vis et fixations", "06_VIS_ET_ECROUS", (
        "Vis_CHC_ISO4762", "Vis_Tete_fraisee", "Vis_Tete_hexagonale", "Vis_sans_tete", "Ecrous_ISO4032", "Rondelles",
        "Entretoises", "Goujons", "Rivets", "Inserts_filetes")),
    "04_ARBRES_ET_AXES": ("Arbres et axes", "03_ARBRES_ET_AXES", (
        "Arbres_lisses", "Arbres_canneles", "Axes", "Bagues", "Douilles", "Clavettes")),
    "05_ENGRENAGES": ("Engrenages", "04_ENGRENAGES", (
        "Engrenages_droits", "Engrenages_helicoidaux", "Engrenages_coniques", "Vis_sans_fin", "Cremailleres", "Pignons",
        "Roues_dentees")),
    "06_POULIES_ET_COURROIES": ("Poulies et courroies", "05_POULIES_ET_COURROIES", (
        "Poulies_GT2", "Poulies_GT3", "Poulies_HTD", "Poulies_T5", "Poulies_T10", "Courroies_crantees", "Poulies_poly_V",
        "Poulies_a_gorges", "Chaines_et_pignons")),
    "07_VIS_A_BILLES_ET_TRANSMISSION": ("Vis à billes et transmission", "11_ACCOUPLEMENTS", (
        "Vis_SFU1204", "Vis_SFU1605", "Vis_SFU2005", "Vis_SFU2505", "Ecrous_a_billes", "Supports_BK", "Supports_BF",
        "Accouplements")),
    "08_MOTEURS": ("Moteurs", "09_MOTEURS", (
        "NEMA17", "NEMA23", "NEMA34", "Servomoteurs", "Moteurs_pas_a_pas", "Moteurs_DC", "Motorisations")),
    "09_REDUCTEURS": ("Réducteurs", "10_REDUCTEURS", (
        "Reducteurs_planetaires", "Reducteurs_vis_sans_fin", "Reducteurs_cylindriques", "Reducteurs_mecaniques")),
    "10_PROFILES_ET_STRUCTURES": ("Profilés et structures", "12_PROFILES_ALUMINIUM", (
        "Profiles_aluminium_2020", "Profiles_aluminium_3030", "Profiles_aluminium_4040", "Profiles_aluminium_4080",
        "Equerrages", "Connecteurs", "Supports", "Equerres")),
    "11_RESSORTS": ("Ressorts", "07_RESSORTS", (
        "Ressorts_compression", "Ressorts_extension", "Ressorts_torsion", "Ressorts_lames")),
    "12_JOINTS_ET_ETANCHEITE": ("Joints et étanchéité", "08_JOINTS_ET_ETANCHEITE", (
        "Joints_toriques", "Joints_SPI", "Joints_plats", "Joints_mecaniques", "Soufflets")),
    "13_CHARNIERES_ET_FERMETURES": ("Charnières et fermetures", "13_CHARNIERES", (
        "Charnieres", "Poignees", "Verrous", "Fermetures", "Serrures")),
    "14_PNEUMATIQUE": ("Pneumatique", "14_PNEUMATIQUE", (
        "Verins", "Distributeurs", "Raccords", "Tuyaux", "Regulators", "Accessoires")),
    "15_HYDRAULIQUE": ("Hydraulique", "15_HYDRAULIQUE", ("Verins_hydrauliques", "Raccords", "Pompes", "Accessoires")),
    "16_ROBOTIQUE": ("Robotique", "16_ROBOTIQUE", (
        "Articulations", "Supports_moteurs", "Rotules", "Pinces", "Effecteurs", "Composants_robot")),
    "17_OUTILLAGE_ET_MACHINE": ("Outillage et machine", "24_AUTRES_COMPOSANTS", (
        "Etaux", "Mandrins", "Supports", "Brides", "Porte_outils", "Accessoires_machine")),
    "18_COMPOSANTS_DIVERS": ("Composants divers", "24_AUTRES_COMPOSANTS", (
        "Amortisseurs", "Silentblocs", "Roulettes", "Pieds_reglables", "Ventilateurs", "Autres")),
}

# Dossiers ajoutés à l'arborescence demandée : ces pièces n'y avaient pas de place juste.
EXTRA_FOLDERS = {
    "06_POULIES_ET_COURROIES": ("Poulies_MXL_XL", "Galets_tendeurs"),
    "07_VIS_A_BILLES_ET_TRANSMISSION": ("Vis_a_billes_autres", "Vis_trapezoidales", "Supports_FK_FF",
                                        "Moyeux_et_embrayages"),
    "10_PROFILES_ET_STRUCTURES": ("Profiles_aluminium_autres", "Profiles_acier"),
}


def _wanted() -> tuple[Wanted, ...]:
    result: list[Wanted] = []

    def add(family, subfamily, reference, pattern, size="") -> None:
        result.append(Wanted(family, subfamily, reference, pattern, size))

    bearings = {"6000": "10x26x8", "6001": "12x28x8", "6002": "15x32x9", "6200": "10x30x9", "6201": "12x32x10",
                "6202": "15x35x11", "6203": "17x40x12", "6204": "20x47x14", "6205": "25x52x15", "6300": "10x35x11",
                "6301": "12x37x12", "6302": "15x42x13", "6900": "10x22x6", "6800": "10x19x5", "7200": "10x30x9"}
    add("01_ROULEMENTS", "", "608ZZ", r"^608-?ZZ", "8x22x7")
    add("01_ROULEMENTS", "", "608-2RS", r"^608-?2RS", "8x22x7")
    for reference, size in bearings.items():
        add("01_ROULEMENTS", "", reference, rf"^{reference}(?!\d)", size)
    for d in (8, 10, 12, 16, 20):
        add("02_GUIDAGES_LINEAIRES", "Douilles_LM", f"LM{d}UU", rf"^LM{d}UU")
        for kind in ("SK", "SHF"):
            add("02_GUIDAGES_LINEAIRES", "", f"{kind}{d}", rf"^{kind}{d}(?!\d)")
    for kind, sizes in (("MGN", (7, 9, 12, 15)), ("HGR", (15, 20, 25))):
        for size in sizes:
            add("02_GUIDAGES_LINEAIRES", f"Rails_{kind}", f"Rail {kind}{size}", rf"^{kind}{size}(?!\d)")
            add("02_GUIDAGES_LINEAIRES", "Patins_lineaires", f"Patin {kind}{size}", rf"^{kind}{size}(?!\d)")
    for screw in ("SFU1204", "SFU1605", "SFU2005", "SFU2505"):
        add("07_VIS_A_BILLES_ET_TRANSMISSION", f"Vis_{screw}", screw, rf"^{screw}")
    for kind in ("BK", "BF"):
        for d in (12, 15, 20):
            add("07_VIS_A_BILLES_ET_TRANSMISSION", f"Supports_{kind}", f"{kind}{d}", rf"^{kind}{d}(?!\d)")
    for teeth in (16, 20, 30, 40, 60):
        add("06_POULIES_ET_COURROIES", "Poulies_GT2", f"GT2 {teeth} dents", rf"^GT2 {teeth}T")
    for name, folder in (("HTD3M", "Poulies_HTD"), ("HTD5M", "Poulies_HTD"), ("T5", "Poulies_T5"), ("T10", "Poulies_T10")):
        add("06_POULIES_ET_COURROIES", folder, name, rf"^{name}(?!\d)")
    for standard, folder in (("ISO4762", "Vis_CHC_ISO4762"), ("ISO4017", "Vis_Tete_hexagonale"),
                             ("ISO4032", "Ecrous_ISO4032"), ("ISO7089", "Rondelles"), ("ISO10642", "Vis_Tete_fraisee")):
        for size in ("M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12"):
            add("03_VIS_ET_FIXATIONS", folder, f"{standard} {size}", rf"^{standard} {re.escape(size)}(?![\d.])")
    for module in ("1", "1.5", "2", "3"):
        add("05_ENGRENAGES", "Engrenages_droits", f"Module {module}", rf"^MODULE{re.escape(module)}(?![\d.])")
    return tuple(result)


STEPS = (("Roulements", ("01_ROULEMENTS",)), ("Guidages linéaires", ("02_GUIDAGES_LINEAIRES",)),
         ("Vis et fixations", ("03_VIS_ET_FIXATIONS",)),
         ("Transmissions", ("05_ENGRENAGES", "06_POULIES_ET_COURROIES", "07_VIS_A_BILLES_ET_TRANSMISSION")),
         ("Moteurs et réducteurs", ("08_MOTEURS", "09_REDUCTEURS")),
         ("Autres familles", ("04_ARBRES_ET_AXES", "10_PROFILES_ET_STRUCTURES", "11_RESSORTS", "12_JOINTS_ET_ETANCHEITE",
                              "13_CHARNIERES_ET_FERMETURES", "14_PNEUMATIQUE", "15_HYDRAULIQUE", "16_ROBOTIQUE",
                              "17_OUTILLAGE_ET_MACHINE", "18_COMPOSANTS_DIVERS")))

MECHANICAL = Domain(
    "mecanique", "Collection mécanique", "Rapport de la collection mécanique", "FUSION360_BIBLIOTHEQUE_MECANIQUE",
    "RAPPORT_COLLECTION_MECANIQUE.html", FAMILIES, STEPS, _wanted(), ("TraceParts", "PARTcommunity / 3Dfindit"), "environ 2,4 Go",
    EXTRA_FOLDERS, ("Les filetages des vis, écrous et tiges sont simplifiés par les sources.",
                    "Les fichiers terminés par « _GENERE » ont été construits par l'application aux cotes normalisées, faute de modèle "
                    "librement téléchargeable. Ce ne sont pas des modèles de fabricant : la note de chaque pièce dit ce qui est simplifié."))
