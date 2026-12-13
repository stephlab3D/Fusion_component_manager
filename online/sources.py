"""Sources en ligne.

Deux familles, d'après ce que chaque site permet (vérifié le 13/12/2026, voir README) :
- `CATALOGS` : téléchargement libre et autorisé, intégré à l'application ;
- `SITES` : aucun accès automatique autorisé ou vérifié, la recherche s'ouvre dans le navigateur.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import quote, quote_plus, urljoin

from online.http import OnlineError, open_url, read


@dataclass
class OnlinePart:
    source: str
    key: str                                 # identifiant chez la source
    name: str
    page_url: str
    category: str = ""
    description: str = ""
    keywords: str = ""
    image_url: str = ""
    license: str = ""
    formats: tuple[str, ...] = ("STEP",)


@dataclass
class Offer:
    """Fichier téléchargeable, tel que la source le décrit au moment de la demande."""
    url: str
    format: str
    size: int = 0
    sha256: str = ""
    description: str = ""


class Catalog:
    key = label = home = terms = ""

    def fetch(self, etag: str = "") -> tuple[list[OnlinePart], str] | None:
        """Catalogue complet et son étiquette de version ; None s'il n'a pas changé."""
        raise NotImplementedError

    def resolve(self, key: str, page_url: str, file_format: str) -> Offer:
        raise NotImplementedError


class StepParts(Catalog):
    """API publique documentée : https://api.step.parts/v1/openapi.json"""
    key, label, home = "step.parts", "step.parts", "https://www.step.parts"
    terms = "Catalogue sous licence MIT, API publique officielle"
    api = "https://api.step.parts/v1"

    def fetch(self, etag: str = ""):
        response = open_url(f"{self.api}/catalog/parts.index.json", {"If-None-Match": etag} if etag else None)
        if response is None:
            return None
        with response:
            current = response.headers.get("ETag", "")
            if etag and current == etag:     # le serveur ne répond pas toujours « non modifié »
                return None
            data = json.load(response)
        parts = []
        for i in data["items"]:
            words = [i.get("family") or "", i.get("standard") or "", *i.get("tags", ()), *i.get("aliases", ())]
            parts.append(OnlinePart(self.key, i["id"], i["name"].replace("_", " "), i["pageUrl"], i.get("category", ""),
                                    keywords=" ".join(w for w in words if w).replace("-", " "),
                                    image_url=i.get("pngUrl") or "", license="MIT (dépôt step.parts)"))
        return parts, current

    def resolve(self, key: str, page_url: str, file_format: str) -> Offer:
        item = json.loads(read(f"{self.api}/parts/{quote(key, safe='')}"))
        origin = item.get("stepSource") or item.get("productPage")
        description = " ".join(filter(None, (item.get("description"), f"Origine : {origin}" if origin else "")))
        return Offer(item["stepUrl"], "STEP", item.get("byteSize") or 0, (item.get("sha256") or "").lower(), description)


class BlacksmithAI(Catalog):
    key, label, home = "blacksmithai", "BlacksmithAI", "https://blacksmithai.org/cad-library"
    terms = "Gratuit, usage commercial compris, avec attribution"
    _PAGE = "https://blacksmithai.org/cad-library/"

    def fetch(self, etag: str = ""):
        """Le site publie sa bibliothèque dans un document prévu pour les machines (llms-full.txt)."""
        text = read("https://blacksmithai.org/llms-full.txt").decode("utf-8")
        parts = []
        for block in re.split(r"^## ", text, flags=re.M)[1:]:
            name, _, body = block.partition("\n")
            page = re.search(rf"^Page: {re.escape(self._PAGE)}([\w-]+)\s*$", body, re.M)
            download = re.search(r"^- Free download: (.+)$", body, re.M)
            if not page or not download:
                continue
            summary = next((p.strip() for p in body[page.end():].split("\n\n") if p.strip()), "")
            category = re.search(r"\. ([^.;]+); (?:single part|\d+ parts)", summary)
            credit = re.search(r"^- Source: (.+)$", body, re.M)
            formats = tuple(f for f in ("STEP", "STL") if f in download[1])
            if formats:
                parts.append(OnlinePart(self.key, page[1], name.strip(), self._PAGE + page[1],
                                        category[1] if category else "", summary,
                                        image_url=f"https://blacksmithai.org/lp/library/{page[1]}/thumb.webp",
                                        license=credit[1].strip() if credit else self.terms, formats=formats))
        return parts, ""

    def resolve(self, key: str, page_url: str, file_format: str) -> Offer:
        page = read(page_url).decode("utf-8")
        link = re.search(rf'href="(/lp/library/[^"]+\.{file_format.lower()})"', page)
        if not link:
            raise OnlineError(f"La page ne propose plus de fichier {file_format}")
        return Offer(urljoin(page_url, unescape(link[1])), file_format)


class Schutawill(Catalog):
    key, label, home = "schutawill", "Schutawill", "https://www.schutawill.com/en/library/"
    terms = "CC BY 4.0, créditer « Schutawill – schutawill.com »"

    def fetch(self, etag: str = ""):
        page = read(self.home).decode("utf-8")
        parts, titles = [], list(re.finditer(r"<h[23][^>]*>(.*?)</h[23]>", page, re.S))
        for link in re.finditer(r'<a[^>]+href="([^"]+\.step)"', page, re.I):
            title = next((t for t in reversed(titles) if t.end() < link.start()), None)
            if not title:
                continue
            name = unescape(re.sub(r"<[^>]+>", "", title[1])).strip()
            text = re.search(r"<p[^>]*>(.*?)</p>", page[title.end():link.start()], re.S)
            details = re.search(r'href="([^"]+/design-examples/[^"]+)"', page[link.end():])
            parts.append(OnlinePart(self.key, unescape(link[1]), name,
                                    urljoin(self.home, unescape(details[1])) if details else self.home, "assembly",
                                    unescape(re.sub(r"<[^>]+>", "", text[1])).strip() if text else "",
                                    license=self.terms))
        return parts, ""

    def resolve(self, key: str, page_url: str, file_format: str) -> Offer:
        return Offer(urljoin(self.home, key), "STEP")


CATALOGS: dict[str, Catalog] = {c.key: c for c in (StepParts(), BlacksmithAI(), Schutawill())}


@dataclass(frozen=True)
class Site:
    label: str
    home: str
    search: str = ""                         # {q} : texte recherché
    note: str = "Ouvre la recherche dans ton navigateur."

    def url(self, text: str) -> str:
        return self.search.format(q=quote_plus(text.strip())) if self.search and text.strip() else self.home


SITES = [
    Site("TraceParts", "https://www.traceparts.com", "https://www.traceparts.com/en/search?Keywords={q}&SearchAction=Keywords",
         "Une API existe, mais sa clé est délivrée sur demande par TraceParts."),
    Site("MISUMI", "https://fr.misumi-ec.com", "https://fr.misumi-ec.com/vona2/result/?Keyword={q}",
         "Compte MISUMI nécessaire pour télécharger la CAO."),
    Site("PARTcommunity / 3Dfindit", "https://b2b.partcommunity.com", "https://www.3dfindit.com/en/search?q={q}",
         "3Dfindit remplace PARTcommunity."),
    Site("Ultra Librarian", "https://www.ultralibrarian.com", "https://app.ultralibrarian.com/search?queryText={q}",
         "Composants électroniques. Compte gratuit nécessaire pour télécharger le STEP."),
    Site("Component Search Engine", "https://componentsearchengine.com", "https://componentsearchengine.com/search?term={q}",
         "Composants électroniques (SamacSys). Compte gratuit nécessaire pour télécharger le STEP."),
    Site("GrabCAD", "https://grabcad.com/library",
         note="Modèles de la communauté. Ouvre la bibliothèque GrabCAD. Le texte recherché est copié."),
    Site("SKF", "https://www.skf.com/fr", "https://www.skf.com/fr/search-results?q={q}"),
    Site("NSK", "https://www.nskeurope.fr", "https://www.nsk.com/eu-fr/site-search-result/?q={q}"),
    Site("igus", "https://www.igus.eu", "https://www.igus.eu/search?q={q}"),
    Site("norelem", "https://norelem.fr", note="Ouvre l'accueil du site. Le texte recherché est copié, il suffit de le coller."),
    Site("Innerscene", "https://www.innerscene.com/tools/library/3d-parts/tag/mechanical",
         "https://www.innerscene.com/tools/library/3d-parts?q={q}", "Pièces du domaine public."),
    Site("Normtorial", "https://normtorial.com/fr/",
         note="Visserie et roulements normalisés, à choisir sur le site. Le texte recherché est copié."),
]
