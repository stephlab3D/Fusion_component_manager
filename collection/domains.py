"""Collections de l'application."""
from __future__ import annotations

from collection.domain import Domain
from collection.tree import MECHANICAL
from collection.tree_electronic import ELECTRONIC

DOMAINS: tuple[Domain, ...] = (MECHANICAL, ELECTRONIC)
_BY_FAMILY = {family: domain for domain in DOMAINS for family in domain.families}


def domain_of(family: str) -> Domain | None:
    return _BY_FAMILY.get(family)


def family_label(family: str) -> str:
    domain = domain_of(family)
    return domain.families[family][0] if domain else family
