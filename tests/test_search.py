import time

import pytest

from models.component import Component
from services.classifier import classify
from services.search import Filters, SearchIndex

NAMES = ["608ZZ", "Roulement 6204-2RS SKF", "LM8UU", "MGN12H chariot", "SFU1605 vis à billes", "Poulie GT2 20 dents",
         "GT2 Pulley 20T", "GT2 Pulley 36T", "NEMA 17 moteur", "Nema23 stepper", "Vis CHC M4x20", "Screw M4 x 20", "Vis M4x25",
         "Condensateur 100uF 400V", "Condensateur 10uF 25V", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "JST_EH_B2B-EH-A_1x02"]


@pytest.fixture(scope="module")
def index():
    result = SearchIndex()
    items = []
    for i, name in enumerate(NAMES):
        c = classify(name)
        items.append(Component(name, f"{name}.step", "STEP", 1 + i % 3, id=i, reference=c.reference,
                               manufacturer=c.manufacturer, category_label=c.folder, diameter=c.diameter,
                               length=c.length, domain="mecanique"))
    result.rebuild(items)
    return result


@pytest.mark.parametrize("query,expected", [
    ("608ZZ", {"608ZZ"}), ("6204-2RS", {"Roulement 6204-2RS SKF"}), ("6204 2rs", {"Roulement 6204-2RS SKF"}),
    ("LM8UU", {"LM8UU"}), ("MGN12H", {"MGN12H chariot"}), ("SFU1605", {"SFU1605 vis à billes"}),
    ("GT2 20 dents", {"Poulie GT2 20 dents", "GT2 Pulley 20T"}), ("NEMA 17", {"NEMA 17 moteur"}),
    ("nema17", {"NEMA 17 moteur"}), ("Vis M4x20", {"Vis CHC M4x20", "Screw M4 x 20"}),
    ("Condensateur 100 µF 400 V", {"Condensateur 100uF 400V"}),
    ("Connecteur JST-XH", {"JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"}), ("longueur 25", {"Vis M4x25"})])
def test_exact(index, query, expected):
    result = index.search(query)
    assert {NAMES[i] for i in result.ids} == expected and not result.approximate


@pytest.mark.parametrize("query,first", [
    ("6024-2RS", "Roulement 6204-2RS SKF"), ("roulemnt 6204", "Roulement 6204-2RS SKF"),
    ("condensatuer 100uF", "Condensateur 100uF 400V"), ("SFU1650", "SFU1605 vis à billes")])
def test_typos(index, query, first):
    result = index.search(query)
    assert NAMES[result.ids[0]] == first and result.approximate


def test_no_invention(index):
    assert index.search("zzqqkkw").ids == []


def test_filters_and_facets(index):
    result = index.search("", Filters(diameter=(4, 4), length=(None, 20)))
    assert {NAMES[i] for i in result.ids} == {"Vis CHC M4x20", "Screw M4 x 20"}
    result = index.search("", Filters(category_id=1))
    assert len(result.ids) == result.facets["category_id"][1] and sum(result.facets["category_id"].values()) == len(NAMES)


def test_speed_with_20000_components():
    index = SearchIndex()
    index.rebuild([Component(f"Connector_JST_XH_B{i}B_1x{i % 60:02d}_P2.50mm", str(i), "STEP", 1, id=i) for i in range(20000)])
    for query, limit in (("jst xh b1999", 0.3), ("conector jst xh", 1.5)):
        start = time.perf_counter()
        assert index.search(query).ids
        assert time.perf_counter() - start < limit
