"""Collection mécanique : classement, collecte, contrôle, reprise. Aucun accès réseau."""
import hashlib
import io
from pathlib import Path

import pytest
from conftest import make_f3d, make_step, make_stl

from collection import collector as module
from collection import reports
from collection.candidate import Candidate
from collection.collector import Collector, unique_names
from collection.step_parts_rules import candidate
from collection.tree import FAMILIES, MECHANICAL
from collection.verify import MANUAL, UNCHECKED, VERIFIED, check
from online.http import OnlineError
from services.context import JobContext
from services.search import Filters
from viewers.scene import opengl_ready

BEARING = [("cylindre", 8), ("cote", 22), ("cote", 22), ("cote", 7)]


def part(key, reference="608ZZ", size="8x22x7", expected=BEARING, **extra) -> Candidate:
    return Candidate("Essai", key, f"https://exemple.test/{key}", f"https://exemple.test/fiche/{key}", "MIT", "01_ROULEMENTS",
                     "Roulements_minatures", "ROULEMENT", reference, size, expected=list(expected), **extra)


class Web:
    """Faux site : chaque pièce a un contenu, ou une erreur."""
    def __init__(self, monkeypatch):
        self.files, self.calls = {}, []
        monkeypatch.setattr(module, "open_url", self.open)

    def open(self, url, headers=None):
        key = url.rsplit("/", 1)[1]
        self.calls.append(key)
        content = self.files[key]
        if isinstance(content, Exception):
            raise content
        return io.BytesIO(content)


@pytest.fixture
def web(monkeypatch):
    return Web(monkeypatch)


def collector(library, pool, *parts) -> Collector:
    return Collector(library, pool, MECHANICAL, {"Essai": lambda ctx: list(parts)})


def test_rules_name_and_sizes():
    item = {"id": "x", "name": "608 ZZ", "category": "bearing", "family": "deep-groove-ball-bearing", "tags": [], "aliases": [],
            "attributes": {"boreMm": 8, "outerDiameterMm": 22, "widthMm": 7, "sealType": "zz"}, "stepUrl": "https://e/x.step",
            "pageUrl": "https://e/x"}
    found = candidate(item)
    assert found.filename == "ROULEMENT_608ZZ_8x22x7_GENERIC.step"
    assert found.subfamily == "Roulements_minatures" and ("cylindre", 8.0) in found.expected
    assert candidate({**item, "family": "bolt-clearance-hole"}) is None


def test_tree_is_the_requested_one():
    assert len(FAMILIES) == 18 and FAMILIES["01_ROULEMENTS"][2][0] == "Roulements_radiaux"
    for wanted in MECHANICAL.wanted:
        assert not wanted.subfamily or wanted.subfamily in MECHANICAL.subfolders(wanted.family)
    gt2 = next(w for w in MECHANICAL.wanted if w.reference == "GT2 20 dents")
    assert gt2.matches("06_POULIES_ET_COURROIES", "Poulies_GT2", "GT2 20T_6mm_AL5")
    assert not gt2.matches("06_POULIES_ET_COURROIES", "Poulies_GT2", "GT2 120T_6mm")


def test_check_states():
    good = {"ok": True, "size": (22, 22, 7), "diameters": [8, 22]}
    assert check(good, BEARING)[0] == VERIFIED
    assert check(good, [])[0] == UNCHECKED
    state, finding = check({**good, "size": (26, 26, 8)}, BEARING)
    assert state == MANUAL and "26" in finding
    assert check({**good, "diameters": [10, 22]}, BEARING)[0] == MANUAL
    assert check({"ok": False, "error": "illisible"}, BEARING)[0] == MANUAL


def test_same_name_never_overwrites():
    names = unique_names([part("a"), part("b")])
    assert list(names.values()) == ["ROULEMENT_608ZZ_8x22x7_GENERIC.step", "ROULEMENT_608ZZ_8x22x7_GENERIC_V2.step"]


def test_collect_verify_and_resume(library, pool, web, sources):
    good = make_step(sources / "good.step").read_bytes()
    wrong = make_step(sources / "wrong.step", diameter=26, bore=10, width=8).read_bytes()
    web.files = {"good": good, "twin": good, "wrong": wrong, "page": b"<html>Connexion requise</html>",
                 "gone": OnlineError("Erreur 404"), "altered": good}
    web.files["gone"].code = 404
    parts = [part("good"),
             part("twin"), part("wrong", "6000ZZ", "8x22x7"), part("page", "6001"), part("gone", "6002"),
             part("altered", "6200", sha256="0" * 64)]
    tool = collector(library, pool, *parts)
    report = tool.run(steps=MECHANICAL.steps[:1])[0]
    assert (report.found, report.downloaded, report.referenced, len(report.errors)) == (6, 2, 1, 3)
    assert report.states == {VERIFIED: 1, MANUAL: 1}
    folder = library.root / MECHANICAL.root_name / "01_ROULEMENTS" / "Roulements_minatures"
    assert len(list(folder.iterdir())) == 2
    item = library.repo.by_hash(hashlib.sha256(good).hexdigest())
    assert (item.category_label, item.subcategory) == ("Roulements", "Roulements miniatures")
    assert item.manufacturer == "" and item.license == "MIT" and bool(item.thumbnail) == opengl_ready()
    assert tool.store.entry(item.id).verification == VERIFIED
    assert not list(library.paths.downloads.glob("*.part"))

    web.calls.clear()                        # une deuxième collecte ne redemande que les échecs
    again = tool.run(steps=MECHANICAL.steps[:1])[0]
    assert again.known == 3 and "good" not in web.calls and again.downloaded == 0
    assert library.scan([]).added == []

    references = {m.reference for m in tool.store.missing()}
    assert "608ZZ" not in references and {"6204", "608-2RS"} <= references
    page = next(m for m in tool.store.missing() if m.reference == "6204" and m.source == "SKF")
    assert page.url.endswith("productid-6204") and page.status == MANUAL


def test_removed_part_does_not_come_back(library, pool, web, sources):
    web.files = {"good": make_step(sources / "good.step").read_bytes()}
    tool = collector(library, pool, part("good"))
    tool.run(steps=MECHANICAL.steps[:1])
    library.repo.delete([next(iter(tool.store.entries()))])
    assert tool.store.entries() == {}
    assert tool.run(steps=MECHANICAL.steps[:1])[0].downloaded == 0


def test_existing_component_is_referenced_not_copied(library, pool, web, sources):
    original = make_step(sources / "mon roulement.step")
    library.import_files([original])
    web.files = {"good": original.read_bytes()}
    tool = collector(library, pool, part("good"))
    assert tool.run(steps=MECHANICAL.steps[:1])[0].referenced == 1
    assert len(library.repo.select()) == 1 and len(tool.store.entries()) == 1


def test_manual_files_and_scan(library, pool, sources):
    tool = collector(library, pool)
    tool.create_folders()
    report = tool.add_files([make_f3d(sources / "Ressort.f3d"), make_stl(sources / "Joint.stl")], "11_RESSORTS",
                            "Ressorts_compression")
    assert len(report.added) == 2 and (sources / "Ressort.f3d").exists()
    item = library.repo.get(report.added[0])
    assert (item.category_label, item.subcategory) == ("Ressorts", "Ressorts compression")
    assert Path(item.path).parent.name == "Ressorts_compression"

    make_step(library.root / MECHANICAL.root_name / "11_RESSORTS" / "Ressorts_lames" / "Lame.step")   # déposé dans l'Explorateur
    library.scan([])
    assert tool.adopt() == 1 and tool.adopt() == 0
    states = tool.verify(JobContext())
    assert states[UNCHECKED] == 3
    findings = {library.repo.get(i).format: e.finding for i, e in tool.store.entries().items()}
    assert "STL" in findings["STL"] and "Fusion" in findings["F3D"]


def test_rejected_models_are_reported_not_downloaded(library, pool, web):
    tool = collector(library, pool, part("false", "6204", "20x47x14", rejected="simple bloc"))
    report = tool.run(steps=MECHANICAL.steps[:1])[0]
    assert (report.found, report.rejected, report.downloaded, web.calls) == (1, 1, 0, [])
    assert tool.rejected() == [("01_ROULEMENTS", "Roulements_minatures", "Essai", "simple bloc", 1)]


def test_reports_index_and_archive(library, pool, web, sources):
    web.files = {"good": make_step(sources / "good.step").read_bytes()}
    tool = collector(library, pool, part("good"), part("false", "6204", rejected="simple bloc"))
    tool.run(steps=MECHANICAL.steps[:1])
    index, unavailable, catalog, check_report, report = (p.read_text("utf-8-sig") for p in reports.write(tool))
    header, row = index.splitlines()
    assert header.startswith("Référence;Nom;Famille") and row.startswith("608ZZ;ROULEMENT_608ZZ_8x22x7_GENERIC;Roulements")
    assert "Vérifié" in row and "https://exemple.test/fiche/good" in row
    assert "productid-6204" in unavailable and "ROULEMENT_608ZZ" in catalog
    assert "simple bloc" in report and "Vérification manuelle nécessaire (0)" in check_report
    reports.write(tool)                      # les rapports précédents sont gardés
    assert len(list((tool.root / reports.ARCHIVE).rglob("*.csv"))) == 2


def test_reclassify_moves_file_and_filters(library, pool, web, sources):
    web.files = {"good": make_step(sources / "good.step").read_bytes()}
    tool = collector(library, pool, part("good"))
    tool.run(steps=MECHANICAL.steps[:1])
    component_id = next(iter(tool.store.entries()))
    tool.reclassify([component_id], "18_COMPOSANTS_DIVERS", "Autres")
    item = library.repo.get(component_id)
    assert item.file.is_file() and item.file.parent == tool.root / "18_COMPOSANTS_DIVERS" / "Autres"
    assert tool.store.entry(component_id).family == "18_COMPOSANTS_DIVERS"
    assert library.index.search("608", Filters(within=frozenset())).ids == []
    assert library.index.search("608", Filters(within=frozenset({component_id}))).ids == [component_id]
