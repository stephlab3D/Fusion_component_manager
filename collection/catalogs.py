"""Sources de chaque collection (licences vérifiées le 13/12/2026, voir README), et classement des modèles déjà présents."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial

from collection import electronic_rules as rules
from collection import generated, sources
from collection.candidate import Candidate
from collection.tree_electronic import DEV
from services.context import JobContext

_ELECTRONIC_REPOSITORIES = (                 # (dépôt, branche, libellé, licence), règle de classement
    (sources.ADAFRUIT, rules.adafruit),
    (("sparkfun/SparkFun-KiCad-Libraries", "main", "SparkFun KiCad", "CC-BY 4.0 (SparkFun Electronics)"), rules.sparkfun_kicad),
    (("sparkfun/3D_Models", "master", "SparkFun 3D Models", "CC-BY-SA 4.0 (SparkFun Electronics)"), rules.sparkfun_old),
    (("espressif/kicad-libraries", "main", "Espressif", "CC-BY-SA 4.0 avec exception pour les circuits conçus (Espressif)"), rules.espressif),
    (("Seeed-Studio/OPL_Kicad_Library", "HEAD", "Seeed Studio", "CC-BY-SA 4.0 (Seeed Studio)"), rules.seeed),
    (sources.FREECAD, rules.freecad),
)


def _raspberry_pi(ctx: JobContext) -> list[Candidate]:
    """Archives publiées par le fabricant. Les plans des autres cartes ne sont pas proposés en STEP."""
    return [Candidate("Raspberry Pi", reference, f"{rules.PIP_FILES}{page}/documents/{archive}", f"{rules.PIP_PAGES}{page}", license, DEV,
                      "Raspberry_Pi", "CARTE", reference, size, "Raspberry Pi", title=member, member=member, expected=expected,
                      note="Modèle publié par Raspberry Pi.", keywords=f"raspberry pi {reference.replace('-', ' ')}")
            for reference, page, archive, member, license, size, expected in rules.RASPBERRY_PI]


SOURCES: dict[str, dict[str, Callable[[JobContext], list[Candidate]]]] = {
    "mecanique": {**sources.SOURCES, generated.SOURCE: generated.catalog},
    "electronique": {
        **{repository[2]: partial(sources.from_github, *repository, rule) for repository, rule in _ELECTRONIC_REPOSITORIES},
        "Raspberry Pi": _raspberry_pi,
        "step.parts": partial(sources.step_parts, categories=rules.STEP_PARTS_CATEGORIES, rules=rules.STEP_PARTS)},
}
# Classement des modèles indexés dans les dossiers de l'utilisateur, sans les copier.
LOCAL_RULES = {"electronique": rules.local_rule}
