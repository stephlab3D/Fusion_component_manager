"""Pièces construites sur place : catalogue cohérent, formes valides, marquage, contrôle des cotes."""
import pytest

from collection import reports
from collection.collector import Collector, unique_names
from collection.generated import SOURCE, catalog
from collection.shapes import BUILDERS, build
from collection.tree import MECHANICAL
from collection.verify import VERIFIED


def test_catalog_is_consistent():
    parts = catalog()
    assert len({p.key for p in parts}) == len(parts) == len({(p.subfamily, p.filename) for p in parts})
    for part in parts:
        assert part.subfamily in MECHANICAL.subfolders(part.family) and part.recipe["forme"] in BUILDERS
        assert part.expected and not part.manufacturer and part.filename.endswith("_GENERIC_GENERE.step")
        assert "pas un modèle de fabricant" in part.note
    assert all(name.endswith("_GENERE.step") for name in unique_names(parts).values())
    assert {p.recipe["forme"] for p in parts} == set(BUILDERS)


def test_every_shape_builds_and_is_reproducible(tmp_path):
    samples = {p.recipe["forme"]: p.recipe for p in catalog()}
    for name, recipe in samples.items():
        target = tmp_path / f"{name}.step"
        build(recipe, target)
        assert b"pas un modele de fabricant" in target.read_bytes()[:2000], name
    for name in ("ball_bearing", "worm"):     # après d'autres exports, le fichier reste identique à l'octet près
        again = tmp_path / "again.step"
        build(samples[name], again)
        assert again.read_bytes() == (tmp_path / f"{name}.step").read_bytes()


@pytest.mark.parametrize("wanted", ["SK12", "6204", "AS568-014"])
def test_generated_part_is_collected_and_checked(library, pool, wanted):
    part = next(p for p in catalog() if p.reference == wanted)
    tool = Collector(library, pool, MECHANICAL, {SOURCE: lambda ctx: [part]})
    report = next(r for r in tool.run() if r.found)
    assert (report.downloaded, report.states[VERIFIED], report.errors) == (1, 1, [])
    item = library.repo.get(next(iter(tool.store.entries())))
    assert item.file.name == part.filename and item.manufacturer == "" and item.source == SOURCE
    report = next(p for p in reports.write(tool) if p.name == MECHANICAL.report).read_text("utf-8")
    assert "Générés aux cotes normalisées" in report and SOURCE in report and "Ajouts manuels" not in report
    assert not any(m.reference == wanted and not m.manufacturer for m in tool.store.missing())


def test_impossible_shape_is_reported(library, pool):
    part = next(p for p in catalog() if p.reference == "SK12")
    part.recipe["d"] = -1
    tool = Collector(library, pool, MECHANICAL, {SOURCE: lambda ctx: [part]})
    report = next(r for r in tool.run() if r.found)
    assert report.downloaded == 0 and "Construction impossible" in report.errors[0][1]
