import os
import importlib
import json
import sys

import pytest
from conftest import make_stl

from integrations.fusion360 import installer


@pytest.fixture
def reader(library, sources, tmp_path, monkeypatch):
    library.import_files([make_stl(sources / f"{n}.stl", i + 1) for i, n in enumerate(("Roulement 6204-2RS", "Vis M4x20"))])
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    installer.addins_folder().mkdir(parents=True)
    installer.install(library.root)
    monkeypatch.syspath_prepend(str(installer.addins_folder()))
    monkeypatch.setitem(sys.modules, "rapidfuzz", None)      # comme dans Fusion
    for name in [m for m in sys.modules if m.startswith(installer.NAME)]:
        del sys.modules[name]
    module = importlib.import_module(f"{installer.NAME}.library_reader")
    result = module.LibraryReader(installer.addins_folder() / installer.NAME / "config.json")
    yield result
    result.close()


def test_search_without_rapidfuzz(reader):
    assert importlib.import_module(f"{installer.NAME}.core.search").process is None
    assert [i["name"] for i in reader.search("vis m4x20")["items"]] == ["Vis M4x20"]
    result = reader.search("6024-2rs")
    assert result["approximate"] and result["items"][0]["name"] == "Roulement 6204-2RS"


def test_follows_application_changes(reader, library, sources):
    assert reader.search("")["total"] == 2
    library.import_files([make_stl(sources / "NEMA 17.stl", 9)])
    assert reader.search("nema 17")["total"] == 1


def test_export_is_indexed_and_never_overwrites(reader, library):
    category = library.category_by_folder("07_RESSORTS")
    for expected in ("Pièce.stl", "Pièce (2).stl"):
        working, target = reader.export_targets("Pièce", category.id, ".stl")
        make_stl(working, 20 + len(expected))
        working.rename(target)
        assert target.name == expected
    report = library.scan()
    assert {library.repo.get(i).category_label for i in report.added} == {"Ressorts"} and len(report.added) == 2
    with pytest.raises(ValueError):
        reader.export_targets(" . ", category.id, ".step")


def test_install_status_and_uninstall(reader, library, tmp_path):
    assert installer.status(library.root) == "installed"
    assert installer.status(tmp_path) == "obsolete"
    other = installer.addins_folder() / "AutreModule"
    other.mkdir()
    installer.uninstall()
    assert installer.status(library.root) == "absent" and other.exists()
    assert json.loads((installer.SOURCE / f"{installer.NAME}.manifest").read_text("utf-8"))["type"] == "addin"


def test_fusion_does_not_inherit_our_libraries(monkeypatch, tmp_path):
    from integrations.fusion360 import launcher
    seen = {}
    monkeypatch.setattr(launcher, "FROZEN", True)
    monkeypatch.setattr(launcher, "RESOURCE_DIR", tmp_path)
    monkeypatch.setattr(launcher.subprocess, "Popen", lambda command, **kw: seen.update(kw["env"], command=command))
    monkeypatch.setenv("QT_PLUGIN_PATH", str(tmp_path / "PySide6/plugins"))
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}C:\\Windows")
    launcher._start(["fusion"])
    assert seen["command"] == ["fusion"] and seen["PATH"] == "C:\\Windows"
    assert "QT_PLUGIN_PATH" not in seen and "OPENBLAS_NUM_THREADS" not in seen
