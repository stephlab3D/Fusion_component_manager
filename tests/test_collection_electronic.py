"""Collection électronique : classement des sources, modèles indexés sur place, séparation des deux collections."""
import io
import zipfile

from conftest import make_step
from test_collection import Web

from collection import electronic_rules as rules
from collection import reports
from collection.candidate import Candidate
from collection.catalogs import SOURCES
from collection.collector import Collector
from collection.domains import DOMAINS, domain_of
from collection.tree import MECHANICAL
from collection.tree_electronic import ELECTRONIC, S
from collection.verify import MANUAL, VERIFIED, check
from online.sources import SITES
from services.context import JobContext


def test_domains_are_consistent(library):
    folders = [family for domain in DOMAINS for family in domain.families]
    assert len(folders) == len(set(folders)) and domain_of("11_CAPTEURS") is ELECTRONIC
    for domain in DOMAINS:
        assert sorted(f for _, families in domain.steps for f in families) == sorted(domain.families)
        assert set(domain.links) <= {site.label for site in SITES} and domain.key in SOURCES
        for wanted in domain.wanted:
            assert not wanted.subfamily or wanted.subfamily in domain.subfolders(wanted.family), wanted
        for family in domain.families:
            assert library.category_by_folder(domain.category(family))


def test_repository_rules():
    family, sub, prefix, reference, *_ = rules.adafruit("2652 BME280/2652 Adafruit BME280.step", "2652 Adafruit BME280")
    assert (family, sub, prefix, reference) == ("11_CAPTEURS", "Pression", "CAPTEUR-PRESSION", "2652-BME280")
    assert rules.adafruit("324 Stepper/324 Stepper Motor.step", "324 Stepper Motor") is None   # pièce mécanique
    assert rules.sparkfun_kicad("3dmodels/Resistor.3dshapes/R_0603_1608Metric.step", "R_0603_1608Metric") is None
    assert rules.espressif("a/ESP32-S3-WROOM-1.STEP", "ESP32-S3-WROOM-1")[4] == "18x25.5"
    for found in (*rules._FREECAD.values(), *rules._SPARK_OLD.values()):
        assert found[1] in ELECTRONIC.subfolders(found[0])


def test_local_rules():
    root = "F:\\Composants\\Bibliotheque KiCad\\"
    family, sub, maker, _, expected, official = rules.local_rule(root + "Resistor_SMD.3dshapes\\R_0603_1608Metric.step")
    assert (family, sub, maker, official) == ("01_RESISTANCES", "Resistances_CMS", "", True) and ("cote", 1.6) in expected
    assert rules.local_rule("F:\\Composants\\Capteurs\\DHT22\\DHT22.STEP")[:2] == ("11_CAPTEURS", "Temperature_et_humidite")
    assert rules.local_rule("F:\\Composants\\Moteurs et drivers\\Nema 14\\Nema14.step") is None


def test_check_matches_each_size_to_its_own_axis():
    body = {"ok": True, "size": (16, 22, 1.6), "diameters": []}
    assert check(body, [("min", 14), ("min", 20)])[0] == VERIFIED
    assert check(body, [("min", 20), ("min", 20)])[0] == MANUAL
    assert check(body, [("cote", 22), ("cote", 22)])[0] == MANUAL
    assert check(body, [("cote", 21.5, 0.6)])[0] == VERIFIED and check(body, [("cote", 21.5)])[0] == MANUAL


def test_local_models_are_described_in_place(library, pool, sources):
    folder = sources / "KiCad" / "Button_Switch_THT.3dshapes"
    folder.mkdir(parents=True)
    path = make_step(folder / "SW_PUSH_6mm.step")
    before = (path.read_bytes(), path.stat().st_mtime)
    library.scan([sources])
    tool = Collector(library, pool, ELECTRONIC, {})
    report = next(r for r in tool.run() if r.label.startswith("Interrupteurs"))
    assert report.local == 1 and report.downloaded == 0
    entry, item = tool.present()[0]
    assert (entry.family, item.linked, item.path) == (S, True, str(path)) and item.url.endswith("3dshapes/SW_PUSH_6mm.step")
    assert item.source == "KiCad" and item.license and item.manufacturer != "KiCad"
    assert (path.read_bytes(), path.stat().st_mtime) == before
    assert not [p for p in tool.root.rglob("*") if p.is_file()]

    other = Collector(library, pool, MECHANICAL, {})         # chaque collection ne voit que ses familles
    other.update_missing()
    assert other.present() == [] and other.store.summary() == [] and len(tool.store.summary()) == 1
    assert {m.family for m in other.store.missing()} <= set(MECHANICAL.families)
    assert {m.family for m in tool.store.missing()} <= set(ELECTRONIC.families)
    assert "6x6" not in {m.reference for m in tool.store.missing()}
    written = reports.write(tool)
    assert written[-1].name == "RAPPORT_COLLECTION_ELECTRONIQUE.html" and "collection électronique" in written[-1].read_text("utf-8")


def test_file_inside_an_official_archive(library, pool, monkeypatch, sources):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as out:
        out.write(make_step(sources / "carte.step"), "dossier/carte.step")
        out.writestr("LISEZMOI.txt", "texte")
    web = Web(monkeypatch)
    web.files = {"carte.zip": archive.getvalue(), "vide.zip": archive.getvalue()}

    def board(name: str, member: str) -> Candidate:
        return Candidate("Essai", name, f"https://exemple.test/{name}", "https://exemple.test", "MIT", "12_CARTES_DE_DEVELOPPEMENT",
                         "Raspberry_Pi", "CARTE", name, member=member)
    tool = Collector(library, pool, ELECTRONIC, {"Essai": lambda ctx: [
        board("carte.zip", "dossier/carte.step"), board("vide.zip", "absent.step")]})
    report = next(r for r in tool.run(JobContext()) if r.found)
    assert (report.downloaded, len(report.errors)) == (1, 1) and "absent.step" in report.errors[0][1]
    stored = next(p for p in tool.root.rglob("*") if p.is_file())
    assert stored.read_bytes() == (sources / "carte.step").read_bytes()
    assert not list(library.paths.downloads.glob("*.part")) + list(library.paths.downloads.glob("*.member"))
