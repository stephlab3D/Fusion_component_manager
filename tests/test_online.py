import hashlib
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import make_step

from online import browser_files, downloads, http
from online.downloads import CANCELLED, DUPLICATE, FAILED, READY, STORED, DownloadManager
from online.service import OnlineService, suggested_folder
from online.sources import SITES, BlacksmithAI, Catalog, Offer, OnlinePart, Schutawill


class FakeCatalog(Catalog):
    key = label = "fake"

    def __init__(self):
        self.parts = [OnlinePart("fake", "608", "608ZZ ball bearing", "https://x/608", "bearing"),
                      OnlinePart("fake", "m4", "ISO 4762 screw M4 x 20", "https://x/m4", "fastener")]
        self.offer = None

    def fetch(self, etag=""):
        return self.parts, "v1"

    def resolve(self, key, page_url, file_format):
        return self.offer


@pytest.fixture
def server(monkeypatch):
    """Serveur local avec reprise (Range), lenteur réglable et étiquette de version."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            srv = self.server
            start = 0
            if "Range" in self.headers and self.headers.get("If-Range") == srv.etag and srv.ranges:
                start = int(self.headers["Range"][6:-1])
            srv.starts.append(start)
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(srv.body) - start))
            self.send_header("ETag", srv.etag)
            self.end_headers()
            try:
                for i in range(start, len(srv.body), 65536):
                    self.wfile.write(srv.body[i:i + 65536])
                    time.sleep(srv.delay)
            except OSError:
                pass

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.body, srv.etag, srv.delay, srv.ranges, srv.starts = b"", '"a"', 0, True, []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.url = f"http://127.0.0.1:{srv.server_port}/f"
    monkeypatch.setattr(downloads, "open_url", lambda url, headers=None: urllib.request.urlopen(
        urllib.request.Request(url, headers=headers or {}), timeout=10))
    yield srv
    srv.shutdown()


@pytest.fixture
def manager(library):
    catalog = FakeCatalog()
    result = DownloadManager(library, catalogs={"fake": catalog})
    result.catalog = catalog
    yield result
    result.close()


def wait(item, condition=lambda i: not i.active):
    end = time.time() + 15
    while not condition(item):
        assert time.time() < end, item
        time.sleep(0.01)


def big_step(size=3_000_000):
    """Contenu varié : un motif répété bloque Windows Defender une quinzaine de secondes à l'ouverture."""
    return b"ISO-10303-21;\n" + b"".join(b"/* %08d */\n" % i for i in range(size // 15)) + b"\nEND-ISO-10303-21;\n"


def test_download_then_store(manager, server, library, sources):
    server.body = make_step(sources / "a.step").read_bytes()
    manager.catalog.offer = Offer(server.url, "STEP", len(server.body), hashlib.sha256(server.body).hexdigest(), "Texte")
    item, new = manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")
    assert new and not manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")[1]
    wait(item)
    assert item.state == READY and library.repo.stats()["total"] == 0      # rien n'entre sans validation
    stored = library.repo.get(manager.store(item))
    assert item.state == STORED and stored.category_label == "Roulements"
    assert (stored.source, stored.url, stored.description) == ("fake", "https://x/608", "Texte")
    assert [p.name for p in manager.folder.iterdir()] == ["downloads.json"]
    again, _ = manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")
    wait(again)
    assert again.state == DUPLICATE and len(server.starts) == 1            # reconnu avant tout transfert


def test_cancel_and_resume(manager, server):
    server.body, server.delay = big_step(), 0.02
    manager.catalog.offer = Offer(server.url, "STEP")
    item, _ = manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")
    wait(item, lambda i: i.received > 300_000)
    manager.cancel(item)
    wait(item)
    assert item.state == CANCELLED
    server.delay = 0
    manager.retry(item)
    wait(item)
    assert item.state == READY and server.starts[1] > 0                    # vraie reprise
    assert manager.file(item).read_bytes() == server.body


def test_changed_file_is_not_mixed(manager, server):
    server.body, server.delay = big_step(), 0.02
    manager.catalog.offer = Offer(server.url, "STEP")
    item, _ = manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")
    wait(item, lambda i: i.received > 300_000)
    manager.cancel(item)
    wait(item)
    server.body, server.etag, server.delay = big_step(2_000_000), '"b"', 0
    manager.retry(item)
    wait(item)
    assert item.state == READY and manager.file(item).read_bytes() == server.body


@pytest.mark.parametrize("body, digest, message", [
    (b"<!DOCTYPE html><html>Connexion</html>", "", "pas un STEP"),
    (b"ISO-10303-21;\nHEADER;", "", "incomplet"),
    (big_step(100), "0" * 64, "altéré"), (b"", "", "vide")])
def test_bad_content_is_refused(manager, server, body, digest, message):
    server.body = body
    manager.catalog.offer = Offer(server.url, "STEP", 0, digest)
    item, _ = manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")
    wait(item)
    assert item.state == FAILED and message in item.detail
    assert not list(manager.folder.glob("*.part"))


def test_list_survives_restart(manager, server, library):
    server.body, server.delay = big_step(), 0.05
    manager.catalog.offer = Offer(server.url, "STEP")
    item, _ = manager.add(manager.catalog.parts[0], "STEP", "01_ROULEMENTS")
    wait(item, lambda i: i.received > 100_000)
    manager.close()
    other = DownloadManager(library, catalogs=manager.catalogs)
    restored = other.items[item.id]
    assert restored.state == CANCELLED
    server.delay = 0
    other.retry(restored)
    wait(restored)
    assert restored.state == READY
    other.forget(restored)
    assert [p.name for p in other.folder.iterdir()] == ["downloads.json"]
    other.close()


def test_only_https():
    with pytest.raises(http.OnlineError):
        http.open_url("http://example.org/a.step")


def test_service_cache_search_and_offline(tmp_path):
    catalog = FakeCatalog()
    service = OnlineService(tmp_path, {"fake": catalog})
    assert service.stale and service.refresh() == {}
    again = OnlineService(tmp_path, {"fake": catalog})
    again.load()
    assert not again.stale and [p.key for p in again.search("roulement 608")[0]] == ["608"]
    assert [p.key for p in again.search("vis M4x20")[0]] == ["m4"]

    def offline(etag=""):
        raise http.OnlineError("Connexion impossible")
    catalog.fetch = offline
    assert again.refresh(force=True) == {"fake": "Connexion impossible"}
    assert len(again.parts) == 2                                           # l'ancien catalogue reste utilisable


def test_suggested_folders():
    def folder(name, category="", keywords=""):
        return suggested_folder(OnlinePart("s", "k", name, "", category, keywords=keywords))
    assert folder("608ZZ ball bearing") == "01_ROULEMENTS"
    assert folder("Part 12", "fastener") == "06_VIS_ET_ECROUS"
    assert folder("Part 12", "", "timing belt") == "05_POULIES_ET_COURROIES"
    assert folder("Part 12") == "24_AUTRES_COMPOSANTS"


def test_page_parsers(monkeypatch):
    pages = {"https://blacksmithai.org/llms-full.txt": "# T\n\n## About\n\nText\n\n## Spur gear\n\nPage: https://blacksmithai.org/"
             "cad-library/spur-gear\n\nA gear. Gears & pulleys; single part; overall 1 mm.\n\n- Free download: STEP and STL, no "
             "account.\n- Source: X, CC BY 4.0\n",
             "https://blacksmithai.org/cad-library/spur-gear": '<a href="/lp/library/spur-gear/spur-gear.step">',
             Schutawill.home: '<h2>Gear <b>pump</b></h2><p>Text.</p><a href="../../cad/step/P.step" download="">x</a>'
                              '<a href="../design-examples/p.html">n</a>'}
    monkeypatch.setattr("online.sources.read", lambda url, *a: pages[url].encode())
    (part,), _ = BlacksmithAI().fetch()
    assert (part.name, part.category, part.formats, part.license) == (
        "Spur gear", "Gears & pulleys", ("STEP", "STL"), "X, CC BY 4.0")
    assert BlacksmithAI().resolve(part.key, part.page_url, "STEP").url.endswith("/lp/library/spur-gear/spur-gear.step")
    with pytest.raises(http.OnlineError):
        BlacksmithAI().resolve(part.key, part.page_url, "STL")
    (pump,), _ = Schutawill().fetch()
    assert pump.name == "Gear pump" and pump.page_url == "https://www.schutawill.com/en/design-examples/p.html"
    assert Schutawill().resolve(pump.key, pump.page_url, "STEP").url == "https://www.schutawill.com/cad/step/P.step"


def test_site_links():
    links = {s.label: s.url("vis M4 & écrou") for s in SITES}
    assert links["MISUMI"].endswith("Keyword=vis+M4+%26+%C3%A9crou")
    assert all(u.startswith("https://") for u in links.values())
    assert SITES[0].url("  ") == SITES[0].home


def test_browser_zip(tmp_path, sources):
    archive = tmp_path / "piece.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(make_step(sources / "a.step"), "../../dehors/a.step")
        z.writestr("b/a.step", "autre")
        z.writestr("lisezmoi.txt", "x")
    (tmp_path / "photos.zip").write_bytes(b"pas une archive")
    (tmp_path / "note.txt").write_text("x")
    assert browser_files.recent(tmp_path) == [archive]
    out = tmp_path / "out"
    files = browser_files.extract(archive, out)
    assert [f.name for f in files] == ["a.step", "a (2).step"] and all(out in f.parents for f in files)
    browser_files.remove_extracted(out)
    assert not list(out.iterdir()) and archive.exists()
