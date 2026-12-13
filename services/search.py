"""Moteur de recherche en mémoire : exact, préfixe, synonymes FR/EN puis approximatif."""
from __future__ import annotations

import re
import threading
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher

try:
    from rapidfuzz import fuzz, process
except ImportError:                          # le Python de Fusion 360 n'a pas cette bibliothèque
    fuzz = process = None

from models.component import Component
from services.text import compact, fold, join_units, tokens, words

_SYNONYMS = [
    "roulement bearing", "vis screw bolt boulon", "ecrou nut", "rondelle washer", "ressort spring",
    "condensateur capacitor capa cp", "resistance resistor", "connecteur connector connectique",
    "bornier terminal terminalblock", "moteur motor", "poulie pulley", "courroie belt", "engrenage gear pignon",
    "reducteur gearbox", "accouplement coupling coupler", "arbre shaft", "axe shaft", "charniere hinge",
    "capteur sensor", "inductance inductor", "bobine inductor coil", "transformateur transformer", "relais relay",
    "interrupteur switch", "bouton button", "fusible fuse", "quartz crystal", "afficheur display ecran lcd oled",
    "boitier enclosure case housing package", "entretoise spacer standoff", "support holder mount", "rail guide",
    "verin cylinder", "joint seal gasket", "profile extrusion", "carte board", "pile battery accu batterie",
    "potentiometre potentiometer", "varistance varistor", "broche pin", "barrette pinheader header",
    "embase socket pinsocket", "ventilateur fan", "dissipateur heatsink", "alimentation power", "pompe pump",
]
_STOPWORDS = {"de", "du", "des", "le", "la", "les", "un", "une", "a", "au", "pour", "avec", "et", "en",
              "dents", "dent", "teeth", "tooth", "serie", "type", "ref", "reference"}
_CRITERIA = re.compile(r"\b(diametre|diam|longueur|long)\s*[=:]?\s*(\d+(?:\.\d+)?)\s*(?:mm)?\b")


def _close_words(term: str, vocabulary: list[str], cutoff: int) -> list[tuple[str, float]]:
    """Mots proches de `term` avec leur ressemblance sur 100."""
    if process:
        return [(word, ratio) for word, ratio, _ in process.extract(
            term, vocabulary, scorer=fuzz.ratio, score_cutoff=cutoff, limit=12)]
    matcher = SequenceMatcher(autojunk=False, b=term)
    found = []
    for word in vocabulary:
        if 200 * min(len(word), len(term)) < cutoff * (len(word) + len(term)):
            continue                         # longueurs trop différentes pour atteindre le seuil
        matcher.set_seq1(word)
        if matcher.quick_ratio() * 100 >= cutoff and (ratio := matcher.ratio() * 100) >= cutoff:
            found.append((word, ratio))
    return sorted(found, key=lambda w: -w[1])[:12]


def _build_synonyms() -> dict[str, set[str]]:
    table: dict[str, set[str]] = {}
    for group in _SYNONYMS:
        members = group.split()
        for word in members:
            table.setdefault(word, set()).update(members)
            table.setdefault(word + "s", set()).update(members)
    return table


SYNONYMS = _build_synonyms()


@dataclass
class Filters:
    domain: str = ""
    category_id: int | None = None
    subcategory: str = ""
    manufacturer: str = ""
    format: str = ""
    status: str = ""
    diameter: tuple[float | None, float | None] = (None, None)
    length: tuple[float | None, float | None] = (None, None)
    max_size: float | None = None            # encombrement maximal, mm
    within: frozenset[int] | None = None     # limite la recherche à ces composants


@dataclass
class SearchResult:
    ids: list[int]
    approximate: bool = False                # au moins un mot n'a été trouvé qu'approximativement
    facets: dict[str, Counter] = field(default_factory=dict)


@dataclass(slots=True)
class _Doc:
    id: int
    name_hay: str
    hay: str
    compact: str
    reference: str
    sort: str
    domain: str
    category_id: int
    subcategory: str
    manufacturer: str
    format: str
    status: str
    diameter: float | None
    length: float | None
    extent: float | None


def _doc(c: Component) -> _Doc:
    name = f"{c.name} {c.reference}"
    other = f"{c.manufacturer} {c.keywords} {c.category_label} {c.subcategory} {c.description} {c.dimensions} {c.format}"
    dims = [d for d in (c.dim_x, c.dim_y, c.dim_z) if d is not None]
    name_tokens = tokens(name)
    return _Doc(c.id, f" {' '.join(name_tokens)} ", f" {' '.join(dict.fromkeys(name_tokens + tokens(other)))} ",
                compact(name) + "|" + compact(other), compact(c.reference), c.name.lower(), c.domain, c.category_id,
                c.subcategory, c.manufacturer, c.format, c.status, c.diameter, c.length, max(dims) if dims else None)


def _in_range(value: float | None, limits) -> bool:
    low, high = limits
    if low is None and high is None:
        return True
    return value is not None and (low is None or value >= low - 1e-6) and (high is None or value <= high + 1e-6)


class SearchIndex:
    def __init__(self):
        self._docs: dict[int, _Doc] = {}
        self._vocabulary: list[str] | None = None
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._docs)

    def upsert(self, components: Iterable[Component]) -> None:
        built = {c.id: _doc(c) for c in components}
        with self._lock:
            self._docs.update(built)
            self._vocabulary = None

    def remove(self, ids: Iterable[int]) -> None:
        with self._lock:
            for component_id in ids:
                self._docs.pop(component_id, None)
            self._vocabulary = None

    def rebuild(self, components: Iterable[Component]) -> None:
        built = {c.id: _doc(c) for c in components}
        with self._lock:
            self._docs, self._vocabulary = built, None

    # --- requête ------------------------------------------------------------
    def search(self, text: str = "", filters: Filters | None = None) -> SearchResult:
        filters = filters or Filters()
        with self._lock:
            docs = list(self._docs.values())
        query = fold(text)
        filters, query = self._criteria(query, filters)
        terms = self._terms(query)
        whole = compact(text)

        matched: list[tuple[float, _Doc]]
        approximate = False
        if terms:
            matched = self._strict(docs, terms, whole)
            if not matched:
                matched = self._fuzzy(docs, terms, whole)
                approximate = bool(matched)
            matched.sort(key=lambda m: (-m[0], len(m[1].sort), m[1].sort))
        else:
            matched = [(0.0, d) for d in sorted(docs, key=lambda d: d.sort)]
        kept = [d for _, d in matched]
        facets = self._facets(kept, filters)
        return SearchResult([d.id for d in kept if self._accept(d, filters)], approximate, facets)

    @staticmethod
    def _terms(query: str) -> list[tuple[str, ...]]:
        """Un terme par mot ; « 6204-2rs » garde ses parties pour tolérer tout séparateur."""
        terms = (tuple(words(chunk)) for chunk in join_units(query).split())
        return [t for t in terms if t and not (len(t) == 1 and t[0] in _STOPWORDS)]

    @staticmethod
    def _criteria(query: str, filters: Filters) -> tuple[Filters, str]:
        """« diametre 10 » ou « longueur 25 mm » deviennent des filtres numériques (± 1 %)."""
        values = dict(vars(filters))

        def capture(match: re.Match) -> str:
            key = "diameter" if match[1].startswith("d") else "length"
            number = float(match[2])
            values[key] = (number * 0.99, number * 1.01)
            return " "

        query = _CRITERIA.sub(capture, query)
        return Filters(**values), query

    @staticmethod
    def _term_score(doc: _Doc, term: str) -> float:
        exact, prefix = f" {term} ", f" {term}"
        if exact in doc.name_hay:
            return 10
        if prefix in doc.name_hay and (len(term) > 2 or not term.isdigit()):
            return 6
        has_digit = any(c.isdigit() for c in term)
        if has_digit and len(term) >= 3 and not term.replace(".", "").isdigit() and term in doc.compact:
            return 5
        if exact in doc.hay:
            return 4
        for synonym in SYNONYMS.get(term, ()):
            if f" {synonym} " in doc.hay:
                return 4
        if len(term) >= 3 and prefix in doc.hay:
            return 2
        if screw := re.fullmatch(r"(m\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", term):
            if all(f" {part} " in doc.name_hay for part in screw.groups()):
                return 5
        return 0

    @classmethod
    def _group_score(cls, doc: _Doc, parts: tuple[str, ...]) -> float:
        if len(parts) > 1 and len(joined := "".join(parts)) >= 3 and joined in doc.compact:
            return 10
        scores = [cls._term_score(doc, part) for part in parts]
        return sum(scores) / len(scores) if all(scores) else 0

    @classmethod
    def _strict(cls, docs, terms, whole) -> list[tuple[float, _Doc]]:
        result = []
        for doc in docs:
            score = 0.0
            for parts in terms:
                value = cls._group_score(doc, parts)
                if not value:
                    break
                score += value
            else:
                result.append((cls._bonus(doc, score, whole), doc))
        return result

    @staticmethod
    def _bonus(doc: _Doc, score: float, whole: str) -> float:
        if doc.reference and doc.reference == whole:
            return score + 40
        if len(whole) >= 3 and whole in doc.compact.split("|", 1)[0]:
            return score + 8
        return score

    def _fuzzy(self, docs, terms, whole) -> list[tuple[float, _Doc]]:
        """Chaque mot est remplacé par ses voisins orthographiques ; la couverture prime."""
        if self._vocabulary is None:
            seen = {t for d in docs for t in d.hay.split() if len(t) >= 3}
            self._vocabulary = list(seen | set(SYNONYMS))
        candidates: list[dict[str, float]] = []
        terms = [part for parts in terms for part in parts]
        for term in terms:
            options = {term: 1.0}
            if len(term) >= 3 and not (term.isdigit() and len(term) < 4):
                cutoff = 80 if len(term) < 4 else 74
                for word, ratio in _close_words(term, self._vocabulary, cutoff):
                    options[word] = max(options.get(word, 0), (ratio / 100) ** 3)
            candidates.append(options)
        result = []
        for doc in docs:
            score, hits = 0.0, 0
            for options in candidates:
                best = max(self._term_score(doc, word) * weight for word, weight in options.items())
                score += best
                hits += best > 0
            if hits and hits >= len(terms) / 2:
                result.append((self._bonus(doc, score + 20 * hits, whole), doc))
        if result:
            floor = max(s for s, _ in result) * 0.6
            result = [r for r in result if r[0] >= floor]
        return result

    # --- filtres ------------------------------------------------------------
    @staticmethod
    def _accept(doc: _Doc, f: Filters, skip: str = "") -> bool:
        return ((f.within is None or doc.id in f.within) and (not f.domain or doc.domain == f.domain)
                and (skip == "category_id" or f.category_id is None or doc.category_id == f.category_id)
                and (skip == "subcategory" or not f.subcategory or doc.subcategory == f.subcategory)
                and (skip == "manufacturer" or not f.manufacturer or doc.manufacturer == f.manufacturer)
                and (skip == "format" or not f.format or doc.format == f.format)
                and (not f.status or doc.status == f.status)
                and _in_range(doc.diameter, f.diameter) and _in_range(doc.length, f.length)
                and (f.max_size is None or (doc.extent is not None and doc.extent <= f.max_size)))

    @classmethod
    def _facets(cls, docs, filters: Filters) -> dict[str, Counter]:
        """Pour chaque filtre, les valeurs encore disponibles compte tenu des autres filtres."""
        return {name: Counter(getattr(d, name) for d in docs if cls._accept(d, filters, skip=name))
                for name in ("category_id", "subcategory", "manufacturer", "format")}
