"""Mises à jour : recherche, contrôle du ZIP, remplacement du programme et retour en arrière."""
import hashlib
import json
import zipfile

import pytest

from services import updates
from services.context import JobContext
from services.updates import EXECUTABLE, MANIFEST, PROGRAM, RESULT, UpdateError


def program(folder, text):
    (folder / "_internal" / "sous").mkdir(parents=True)
    (folder / "_internal" / "sous" / "moteur.dll").write_text(text)
    (folder / EXECUTABLE).write_text(text)
    return folder


def delivery(folder, version="9.0.0", extra=()):
    folder.mkdir(exist_ok=True)
    archive = folder / f"FusionComponentManager-{version}.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("LISEZ-MOI.txt", "aide")
        z.writestr(f"{PROGRAM}/{EXECUTABLE}", "neuf")
        z.writestr(f"{PROGRAM}/_internal/sous/moteur.dll", "neuf")
        for name in extra:
            z.writestr(name, "intrus")
    data = archive.read_bytes()
    (folder / MANIFEST).write_text(json.dumps({"version": version, "file": archive.name, "size": len(data), "notes": "Notes",
                                               "sha256": hashlib.sha256(data).hexdigest()}), "utf-8")
    return archive


def test_folder_delivery_is_found_checked_and_unpacked(tmp_path):
    delivery(tmp_path / "livraison")
    release = updates.latest(str(tmp_path / "livraison"))
    assert updates.is_newer(release.version) and not updates.is_newer(updates.VERSION)
    assert updates.is_newer("1.30.0") and not updates.is_newer("1.2.9")
    archive = updates.fetch(release, tmp_path / "recu", JobContext())
    folder = updates.unpack(archive, tmp_path / "recu" / "nouveau", JobContext())
    assert (folder / "_internal/sous/moteur.dll").read_text() == "neuf" and not (folder / "LISEZ-MOI.txt").exists()


def test_web_delivery_resolves_neighbouring_file(tmp_path, monkeypatch):
    archive, asked = delivery(tmp_path / "web"), []
    monkeypatch.setattr(updates, "read", lambda url, limit: asked.append(url) or (tmp_path / "web" / MANIFEST).read_bytes())
    monkeypatch.setattr(updates, "open_url", lambda url: asked.append(url) or archive.open("rb"))
    updates.fetch(updates.latest("https://exemple.test/latest/download/version.json"), tmp_path / "recu", JobContext())
    updates.latest("https://exemple.test/dossier")
    assert asked == ["https://exemple.test/latest/download/version.json", f"https://exemple.test/latest/download/{archive.name}",
                     "https://exemple.test/dossier/version.json"]


def test_altered_or_foreign_files_are_refused(tmp_path):
    archive = delivery(tmp_path / "l")
    release = updates.latest(str(tmp_path / "l"))
    data = bytearray(archive.read_bytes())
    data[60] ^= 1
    archive.write_bytes(data)
    with pytest.raises(UpdateError, match="refusé"):
        updates.fetch(release, tmp_path / "recu", JobContext())
    assert not list((tmp_path / "recu").iterdir())
    for name in (f"{PROGRAM}/../../dehors.txt", f"{PROGRAM}/config/settings.json"):
        with pytest.raises(UpdateError, match="Contenu inattendu"):
            updates.unpack(delivery(tmp_path / "l", extra=[name]), tmp_path / "x", JobContext())
    other = tmp_path / "autre.zip"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("photo.txt", "")
    with pytest.raises(UpdateError, match="pas une livraison"):
        updates.unpack(other, tmp_path / "x", JobContext())
    with pytest.raises(UpdateError, match="inaccessible"):
        updates.latest(str(tmp_path / "absent"))
    (tmp_path / "l" / MANIFEST).write_text('{"version": "9.0", "file": "../a.zip", "sha256": "", "size": 1}')
    with pytest.raises(UpdateError, match="incorrectes"):
        updates.latest(str(tmp_path / "l"))


def test_replacement_keeps_user_data(tmp_path):
    target, new = program(tmp_path / "app", "ancien"), program(tmp_path / "neuf", "neuf")
    (target / "config").mkdir()
    (target / "config" / "settings.json").write_text("réglages", "utf-8")
    updates.replace_program(new, target, wait=1)
    assert (target / EXECUTABLE).read_text() == (target / "_internal/sous/moteur.dll").read_text() == "neuf"
    assert (target / "config" / "settings.json").read_text("utf-8") == "réglages" and (new / EXECUTABLE).exists()
    (target / "mise_a_jour" / RESULT).write_text('{"ok": true}')
    assert updates.finish(target / "mise_a_jour") == {"ok": True} and not (target / "mise_a_jour").exists()


def test_locked_program_is_put_back(tmp_path):
    target, new = program(tmp_path / "app", "ancien"), program(tmp_path / "neuf", "neuf")
    with (target / EXECUTABLE).open("rb"):   # Windows refuse de renommer un fichier ouvert
        with pytest.raises(UpdateError, match="encore utilisé"):
            updates.replace_program(new, target, wait=0.6)
    assert (target / EXECUTABLE).read_text() == (target / "_internal/sous/moteur.dll").read_text() == "ancien"


def test_install_creates_then_keeps_settings(tmp_path):
    from ui import setup
    source, target = program(tmp_path / "zip", "1"), tmp_path / "Programmes" / "FCM"
    setup.install(source, target, tmp_path / "Bibliothèque é")
    assert setup.installed_library(target) == str(tmp_path / "Bibliothèque é") and not (target / "mise_a_jour").exists()
    setup.install(source, target, tmp_path / "autre")
    assert setup.installed_library(target) == str(tmp_path / "Bibliothèque é")
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "a.jpg").touch()
    with pytest.raises(UpdateError, match="autre chose"):
        setup.install(source, tmp_path / "photos", tmp_path)


def test_self_test_of_this_version(tmp_path):
    updates.run_self_test(tmp_path / "essai.json")
    assert json.loads((tmp_path / "essai.json").read_text("utf-8")) == {"ok": True, "version": updates.VERSION, "error": ""}
