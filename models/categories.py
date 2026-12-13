"""Catégories par défaut de la bibliothèque."""
MECHANICAL, ELECTRONIC, OTHER = "mecanique", "electronique", "autre"

# (dossier, libellé, domaine)
DEFAULT_CATEGORIES = [
    ("01_ROULEMENTS", "Roulements", MECHANICAL),
    ("02_GUIDAGES_LINEAIRES", "Guidages linéaires", MECHANICAL),
    ("03_ARBRES_ET_AXES", "Arbres et axes", MECHANICAL),
    ("04_ENGRENAGES", "Engrenages", MECHANICAL),
    ("05_POULIES_ET_COURROIES", "Poulies et courroies", MECHANICAL),
    ("06_VIS_ET_ECROUS", "Vis et écrous", MECHANICAL),
    ("07_RESSORTS", "Ressorts", MECHANICAL),
    ("08_JOINTS_ET_ETANCHEITE", "Joints et étanchéité", MECHANICAL),
    ("09_MOTEURS", "Moteurs", MECHANICAL),
    ("10_REDUCTEURS", "Réducteurs", MECHANICAL),
    ("11_ACCOUPLEMENTS", "Accouplements", MECHANICAL),
    ("12_PROFILES_ALUMINIUM", "Profilés aluminium", MECHANICAL),
    ("13_CHARNIERES", "Charnières", MECHANICAL),
    ("14_PNEUMATIQUE", "Pneumatique", MECHANICAL),
    ("15_HYDRAULIQUE", "Hydraulique", MECHANICAL),
    ("16_ROBOTIQUE", "Robotique", MECHANICAL),
    ("17_COMPOSANTS_ELECTRONIQUES", "Composants électroniques", ELECTRONIC),
    ("18_BOITIERS_ET_CONNECTEURS", "Boîtiers et connecteurs", ELECTRONIC),
    ("19_CONNECTIQUE", "Connectique", ELECTRONIC),
    ("20_CONDENSATEURS", "Condensateurs", ELECTRONIC),
    ("21_RESISTANCES", "Résistances", ELECTRONIC),
    ("22_TRANSISTORS_ET_CIRCUITS_INTEGRES", "Transistors et circuits intégrés", ELECTRONIC),
    ("23_CAPTEURS", "Capteurs", ELECTRONIC),
    ("24_AUTRES_COMPOSANTS", "Autres composants", OTHER),
]
FALLBACK_FOLDER = "24_AUTRES_COMPOSANTS"
