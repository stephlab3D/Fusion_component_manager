import hashlib
import shutil
import threading

import pytest
from conftest import make_3mf, make_f3d, make_iges, make_step, make_stl

from models.categories import DEFAULT_CATEGORIES
from models.component import PREVIEW_FAILED, STATUS_MISSING, STATUS_OK
from services.context import JobContext
from services.conversion import ConversionPool
from services.library import Library, LibraryError
from services.previews import build_previews
from viewers.scene import opengl_ready


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_tree_created(library):
    assert all((library.root / folder).is_dir() for folder, _, _ in DEFAULT_CATEGORIES)


@pytest.mark.parametrize("maker,name,size", [
    (make_step, "608ZZ.step", (22, 22, 7)), (make_stl, "piece.stl", (10, 10, 10)),
    (make_iges, "bloc.igs", (10, 20, 30)), (make_3mf, "cube.3mf", (20, 10, 10))])
def test_import_and_preview(library, sources, pool, maker, name, size):
    original = maker(sources / name)
    before = digest(original)
    report = library.import_files([original])
    assert len(report.added) == 1 and not report.errors
    assert build_previews(library, pool)["failed"] == 0
    item = library.repo.get(report.added[0])
    assert (item.dim_x, item.dim_y, item.dim_z) == pytest.approx(size, rel=0.01)
    if opengl_ready():
        assert (library.paths.thumbnails / item.thumbnail).stat().st_size > 500
    else:                                    # machines de GitHub : dimensions lues, pas d'image
        assert item.thumbnail == ""
    assert digest(original) == before == digest(item.file) and library.is_inside(item.file)


def test_bearing_classified_with_geometry(library, sources, pool):
    item_id = library.import_files([make_step(sources / "608ZZ.step")]).added[0]
    build_previews(library, pool)
    item = library.repo.get(item_id)
    assert (item.category_label, item.reference) == ("Roulements", "608ZZ")
    assert item.diameter == pytest.approx(22, rel=0.01) and item.length == pytest.approx(7, rel=0.01)


def test_f3d_uses_embedded_preview(library, sources, pool):
    item_id = library.import_files([make_f3d(sources / "moteur.f3d")]).added[0]
    build_previews(library, pool)
    item = library.repo.get(item_id)
    assert item.format == "F3D" and (library.paths.thumbnails / item.thumbnail).exists()


def test_ascii_stl(library, sources, pool):
    item_id = library.import_files([make_stl(sources / "a.stl", 12, ascii_format=True)]).added[0]
    build_previews(library, pool)
    assert library.repo.get(item_id).dim_x == pytest.approx(12)


def test_corrupt_file_is_reported(library, sources, pool):
    (sources / "casse.step").write_text("pas un step")
    item_id = library.import_files([sources / "casse.step"]).added[0]
    assert build_previews(library, pool)["failed"] == 1
    item = library.repo.get(item_id)
    assert item.preview_state == PREVIEW_FAILED and item.preview_error


def test_import_rejections(library, sources):
    (sources / "a.txt").write_text("x")
    (sources / "vide.step").touch()
    report = library.import_files([sources / "a.txt", sources / "vide.step", sources / "absent.stl"])
    assert len(report.errors) == 3 and not report.added


def test_duplicates_and_name_collisions(library, sources):
    first = make_stl(sources / "x.stl", 5)
    shutil.copy(first, sources / "y.stl")
    (sources / "autre").mkdir()
    other = make_stl(sources / "autre" / "x.stl", 6)
    report = library.import_files([first, sources / "y.stl", other])
    assert len(report.added) == 2 and len(report.duplicates) == 1
    assert sorted(c.file.name for c in library.repo.select()) == ["x (2).stl", "x.stl"]


def test_scan_duplicates_on_disk(library, sources):
    make_stl(sources / "a.stl")
    shutil.copy(sources / "a.stl", sources / "b.stl")
    library.scan([sources])
    assert [len(g) for g in library.repo.duplicates()] == [2]
    assert library.repo.stats()["duplicates"] == 1


def test_scan_lifecycle(library, sources):
    path = make_stl(sources / "Roulement 6204.stl")
    report = library.scan([sources])
    item = library.repo.get(report.added[0])
    assert item.linked and item.path == str(path) and item.category_label == "Roulements"
    assert not library.scan([sources]).added

    away = path.rename(sources.parent / "ailleurs.stl")
    assert library.scan([sources]).missing == 1 and library.repo.get(item.id).status == STATUS_MISSING
    away.rename(path)
    assert library.scan([sources]).restored == 1 and library.repo.get(item.id).status == STATUS_OK

    (sources / "sous").mkdir()
    path.rename(sources / "sous" / "nouveau.stl")
    report = library.scan([sources])
    assert report.relocated == 1 and not report.added
    moved = library.repo.get(item.id)
    assert moved.path.endswith("nouveau.stl") and moved.name == "nouveau"

    make_stl(sources / "sous" / "nouveau.stl", 33, ascii_format=True)
    assert library.scan([sources]).updated == 1


def test_manual_drop_in_library_folder(library):
    folder = library.root / "07_RESSORTS" / "Traction"
    folder.mkdir()
    make_stl(folder / "truc.stl")
    item = library.repo.get(library.scan().added[0])
    assert (item.category_label, item.subcategory, item.linked) == ("Ressorts", "Traction", 0)


def test_move_rename_and_search(library, sources):
    item_id = library.import_files([make_stl(sources / "piece.stl")]).added[0]
    library.move([item_id], library.category_by_folder("07_RESSORTS").id, "Traction")
    library.rename(item_id, "Ressort 12x40")
    item = library.repo.get(item_id)
    assert item.file == library.root / "07_RESSORTS" / "Traction" / "Ressort 12x40.stl" and item.file.exists()
    assert library.index.search("ressort 12x40").ids == [item_id]
    with pytest.raises(LibraryError):
        library.rename(item_id, "  ")


def test_rename_never_overwrites(library, sources):
    a, b = library.import_files([make_stl(sources / "a.stl", 1), make_stl(sources / "b.stl", 2)]).added
    with pytest.raises(LibraryError):
        library.rename(a, "b")
    assert library.repo.get(a).file.exists() and library.repo.get(b).file.exists()


def test_linked_files_are_never_touched(library, sources):
    path = make_stl(sources / "lié.stl")
    item_id = library.scan([sources]).added[0]
    library.move([item_id], library.category_by_folder("09_MOTEURS").id)
    library.rename(item_id, "Autre nom")
    library.remove([item_id])
    assert path.exists() and not library.repo.select()
    assert not library.scan([sources]).added       # retiré volontairement : ne revient pas


def test_remove_uses_trash(library, sources, monkeypatch):
    trashed = []
    monkeypatch.setattr("services.files.to_trash", lambda p: (trashed.append(p), p.unlink()))
    original = make_stl(sources / "a.stl")
    item_id = library.import_files([original]).added[0]
    library.remove([item_id])
    assert len(trashed) == 1 and original.exists() and not library.index.search("a").ids


def test_categories(library, sources):
    category_id = library.create_category("Pièces maison", "mecanique")
    assert (library.root / "25_PIECES_MAISON").is_dir()
    library.update_category(category_id, "Pièces perso", "autre")
    with pytest.raises(LibraryError):
        library.create_category("pièces perso")
    library.import_files([make_stl(sources / "a.stl")], category_id=category_id)
    with pytest.raises(LibraryError):
        library.delete_category(category_id)
    empty = library.create_category("Temporaire")
    library.delete_category(empty)
    assert all(c.id != empty for c in library.repo.categories())


def test_persistence_and_moved_library(tmp_path, sources):
    root = tmp_path / "lib"
    library = Library(root)
    item_id = library.import_files([make_stl(sources / "a.stl")]).added[0]
    library.close()
    root.rename(tmp_path / "lib2")
    library = Library(tmp_path / "lib2")
    library.load_index()
    assert library.repo.get(item_id).file.exists() and library.index.search("a").ids == [item_id]
    library.close()


def test_backup_restore(library, sources):
    library.import_files([make_stl(sources / "a.stl")])
    saved = library.backup(tag="manuel")
    library.import_files([make_stl(sources / "b.stl", 3)])
    library.restore(saved)
    assert len(library.repo.select()) == len(library.index) == 1
    for _ in range(4):
        library.backup(keep=2)
    assert len(list(library.paths.backups.glob("*_auto.db"))) == 2 and saved.exists()


def test_cancel_import(library, sources):
    ctx = JobContext()
    ctx.cancel_event.set()
    report = library.import_files([make_stl(sources / "a.stl")], ctx)
    assert report.cancelled and not report.added


def test_worker_killed_on_timeout_then_replaced(sources):
    step = make_step(sources / "a.step")
    conversions = ConversionPool(1, timeout=0.01)

    def convert():
        done, box = threading.Event(), []
        conversions.submit(step, mesh=sources / "m.npz", callback=lambda t, r: (box.append(r), done.set()))
        assert done.wait(60)
        return box[0]

    try:
        assert "abandonnée" in convert()["error"]
        conversions.timeout = 60
        assert convert()["ok"] and (sources / "m.npz").exists()
    finally:
        conversions.close()


def test_f3d_preview_zstandard(tmp_path):
    """Les archives F3D récentes utilisent la méthode ZIP 93, absente du zipfile de Python 3.13."""
    import struct
    import zstandard
    from services.previews import f3d_preview
    name, png = b"Asset/Previews/small.png", b"\x89PNG" + b"x" * 500
    data = zstandard.compress(png)
    common = struct.pack("<HHHHHIIIHH", 63, 0, 93, 0, 0, 0, len(data), len(png), len(name), 0)
    local = b"PK\x03\x04" + common + name + data
    central = b"PK\x01\x02" + struct.pack("<H", 63) + common + struct.pack("<HHHII", 0, 0, 0, 0, 0) + name
    path = tmp_path / "a.f3d"
    path.write_bytes(local + central + b"PK\x05\x06" + struct.pack("<HHHHIIH", 0, 0, 1, 1, len(central), len(local), 0))
    assert f3d_preview(path) == png
