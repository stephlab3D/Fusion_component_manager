"""Index CSV, catalogue et rapports de la collection, écrits à la racine de son dossier."""
from __future__ import annotations

import csv
import io
import os
from collections import Counter, defaultdict
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote

from collection.collector import Collector
from collection.domain import Domain, sub_label
from collection.domains import family_label
from collection.generated import SOURCE as GENERATED
from collection.store import Entry, Missing
from collection.verify import MANUAL, STATE_LABELS, UNCHECKED, VERIFIED
from models.component import Component
from services import files

INDEX, UNAVAILABLE = "INDEX_COLLECTION.csv", "REFERENCES_INDISPONIBLES.csv"
CATALOG, VERIFICATION = "CATALOGUE_COMPOSANTS.html", "RAPPORT_VERIFICATION.html"
ARCHIVE = "Anciens_rapports"

_HEADER = ("Référence", "Nom", "Famille", "Sous-famille", "Fabricant", "Dimensions nominales", "Encombrement mesuré", "Matière",
           "Format", "Nom du fichier", "Chemin", "Source", "URL", "Licence", "Date d'ajout", "Vérification",
           "Détail du contrôle", "Remarque", "SHA-256")
_STYLE = """
:root{--bg:#f5f7f9;--panel:#fff;--text:#17222c;--muted:#5b6b79;--line:#dbe2e8;--accent:#0b7285;--ok:#1c7c46;--warn:#9a5b00;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#0a1017;--panel:#111c27;--text:#dce8f1;--muted:#8fa5b7;--line:#213345;
--accent:#35d0f0;--ok:#5fd39a;--warn:#f0b54a;--bad:#f0685f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 "Segoe UI",sans-serif}
main{max-width:1240px;margin:auto;padding:32px 24px 64px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 10px}
p{max-width:85ch}.muted{color:var(--muted)}a{color:var(--accent)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:22px 0}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px}.tile b{display:block;font-size:25px}
.scroll{overflow-x:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:7px 11px;border-bottom:1px solid var(--line);text-align:left;
vertical-align:top}th{color:var(--muted);font-weight:600}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.total td{font-weight:600}.verifie{color:var(--ok)}.non_controle{color:var(--muted)}.manuel{color:var(--warn)}
.indisponible{color:var(--bad)}
"""
_CARDS = """
.tools{position:sticky;top:0;background:var(--bg);padding:12px 0;display:flex;gap:10px;flex-wrap:wrap;z-index:1}
input,select{font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:8px 10px}
input{flex:1 1 260px}.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px;font-size:13px;overflow-wrap:anywhere;
content-visibility:auto;contain-intrinsic-size:215px 300px}
.card img,.card .none{width:100%;height:140px;object-fit:contain;display:grid;place-items:center;color:var(--muted)}.card b{display:block}
[hidden]{display:none!important}
"""
_FILTER = """
const q=document.getElementById('q'),f=document.getElementById('f'),s=document.getElementById('s'),n=document.getElementById('n');
const plain=t=>t.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();
const cards=[...document.querySelectorAll('.card')].map(e=>({e,t:plain(e.innerText)}));
function run(){const w=plain(q.value).split(/\\s+/).filter(Boolean);let c=0;
for(const {e,t} of cards){const ok=(!f.value||e.dataset.f===f.value)&&(!s.value||e.dataset.s===s.value)&&w.every(x=>t.includes(x));
e.hidden=!ok;c+=ok}
document.querySelectorAll('section').forEach(x=>x.hidden=!x.querySelector('.card:not([hidden])'));n.textContent=c+' composants'}
for(const x of [q,f,s])x.addEventListener('input',run);run();
"""


def _number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _page(title: str, body: str, style: str = "") -> str:
    return (f'<!DOCTYPE html>\n<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{escape(title)}</title><style>{_STYLE}{style}</style></head><body><main>\n<h1>{escape(title)}</h1>\n"
            f'<p class="muted">Établi le {datetime.now():%d/%m/%Y à %H:%M} par Fusion Component Manager.</p>\n{body}\n'
            "</main></body></html>\n")


def _table(header: list[str], rows: list[list], numbers: tuple[int, ...] = (), total: bool = False) -> str:
    """Une cellule déjà en HTML commence par « < » ; toute autre est échappée."""
    def cell(tag: str, index: int, value) -> str:
        text = _number(value) if isinstance(value, int) else value if str(value).startswith("<") else escape(str(value))
        return f'<{tag}{" class=n" if index in numbers else ""}>{text}</{tag}>'

    lines = ["<tr>" + "".join(cell("th", i, h) for i, h in enumerate(header)) + "</tr>"]
    for position, row in enumerate(rows):
        mark = ' class="total"' if total and position == len(rows) - 1 else ""
        lines.append(f"<tr{mark}>" + "".join(cell("td", i, v) for i, v in enumerate(row)) + "</tr>")
    return f'<div class="scroll"><table>{"".join(lines)}</table></div>'


def _link(url: str, text: str) -> str:
    return f'<a href="{escape(url, quote=True)}">{escape(text)}</a>' if url.startswith(("https://", "http://")) else escape(text)


def _local(path: Path, base: Path) -> str:
    """Lien relatif, pour que la collection reste consultable si son dossier est déplacé."""
    try:
        return quote(os.path.relpath(path, base).replace("\\", "/"))
    except ValueError:                       # autre disque
        return path.as_uri()


def _state(state: str) -> str:
    return f'<span class="{state}">{STATE_LABELS[state]}</span>'


def _csv(header, rows) -> str:
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    # Une cellule commençant ainsi serait prise pour une formule par Excel.
    writer.writerows([f"'{v}" if str(v)[:1] in ("=", "+", "-", "@") else v for v in row] for row in rows)
    return output.getvalue()


def _index_rows(parts: list[tuple[Entry, Component]]):
    for e, c in parts:
        yield (c.reference, c.name, family_label(e.family), sub_label(e.subfamily), c.manufacturer or "GENERIC", e.size.replace("_", " "),
               c.dimensions, e.material, c.format, c.file.name, c.path, c.source, c.url, c.license, c.imported_at.replace("T", " "),
               STATE_LABELS[e.verification], e.finding, e.note, c.sha256)


def _catalog(parts: list[tuple[Entry, Component]], root: Path, thumbnails: Path) -> str:
    groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for e, c in parts:
        picture = (f'<img loading="lazy" alt="" src="{_local(thumbnails / c.thumbnail, root)}">' if c.thumbnail
                   else '<div class="none">Sans aperçu</div>')
        details = " · ".join(filter(None, (c.manufacturer or "Générique", c.format, c.dimensions)))
        groups[e.family, e.subfamily].append(
            f'<div class="card" data-f="{e.family}" data-s="{e.verification}">{picture}<b>{escape(c.name)}</b>'
            f"<div>{escape(details)}</div>{_state(e.verification)}<br>"
            f'<a href="{_local(c.file, root)}">Fichier</a> · {_link(c.url, c.source) if c.url else escape(c.source or "Ajout manuel")}</div>')
    families = "".join(f'<option value="{f}">{escape(family_label(f))}</option>' for f in dict.fromkeys(k[0] for k in groups))
    states = "".join(f'<option value="{s}">{STATE_LABELS[s]}</option>' for s in (VERIFIED, UNCHECKED, MANUAL))
    sections = "".join(f'<section><h2>{escape(family_label(f))} / {escape(sub_label(s) or "à classer")} ({len(cards)})</h2>'
                       f'<div class="cards">{"".join(cards)}</div></section>' for (f, s), cards in groups.items())
    return _page("Catalogue des composants", '<div class="tools"><input id="q" placeholder="Référence, dimension, fabricant…">'
                 f'<select id="f"><option value="">Toutes les familles</option>{families}</select>'
                 f'<select id="s"><option value="">Tous les contrôles</option>{states}</select><span id="n" class="muted"></span></div>'
                 f"{sections}<script>{_FILTER}</script>", _CARDS)


def _verification(parts: list[tuple[Entry, Component]]) -> str:
    states = Counter(e.verification for e, _ in parts)
    never = sum(not e.checked_at for e, _ in parts)
    manual = [[c.name, c.format, e.finding, _link(c.url, c.source or "")] for e, c in parts if e.verification == MANUAL]
    unchecked = Counter((e.family, e.subfamily, e.finding or "Pas encore contrôlé.") for e, _ in parts if e.verification == UNCHECKED)
    body = (
        "<p>Chaque fichier a été relu par le moteur OpenCascade : présence, taille non nulle, contenu conforme à l'extension, "
        "géométrie exploitable, empreinte SHA-256 unique. « Vérifié » signifie en plus que les cotes mesurées correspondent à celles "
        "de la référence. Les filetages, jeux, tolérances et matières ne sont pas contrôlés.</p>"
        + _table(["État", "Fichiers"], [[_state(s), states[s]] for s in (VERIFIED, UNCHECKED, MANUAL)], (1,))
        + (f"<p>{_number(never)} fichier(s) n'ont pas encore été contrôlés.</p>" if never else "")
        + f"<h2>Vérification manuelle nécessaire ({len(manual)})</h2>"
        + (_table(["Composant", "Format", "Raison", "Source"], manual) if manual else "<p>Aucun fichier.</p>")
        + f"<h2>Importés, non contrôlés ({states[UNCHECKED]})</h2>"
        + "<p>Le fichier s'ouvre et contient une géométrie, mais aucune cote fiable ne permet de la comparer à la référence.</p>"
        + _table(["Famille", "Sous-famille", "Raison", "Fichiers"],
                 [[family_label(f), sub_label(s), why, count] for (f, s, why), count in sorted(unchecked.items())], (3,)))
    return _page("Rapport de vérification", body)


def _report(domain: Domain, parts: list[tuple[Entry, Component]], missing: list[Missing], rejected: list, root: Path, database: Path) -> str:
    states, formats = Counter(e.verification for e, _ in parts), Counter(c.format for _, c in parts)
    copied = sum(not c.linked and bool(c.url) and c.file.is_relative_to(root) for _, c in parts)
    local, built = sum(c.linked for _, c in parts), sum(c.source == GENERATED for _, c in parts)
    references = {(m.family, m.subfamily, m.reference) for m in missing}
    dropped = sum(r[-1] for r in rejected)
    tiles = [("Modèles trouvés", sum(bool(c.url) for _, c in parts) + dropped), ("Écartés car inexacts", dropped),
             ("Fichiers téléchargés", copied), *([("Déjà dans tes dossiers", local)] if local else []),
             *([("Générés aux cotes normalisées", built)] if built else []), ("STEP", formats["STEP"]), ("F3D", formats["F3D"]),
             ("STL seuls", formats["STL"]), ("Vérifiés", states[VERIFIED]), ("Non contrôlés", states[UNCHECKED]),
             ("À vérifier à la main", states[MANUAL]), ("Références indisponibles", len(references))]

    rows, totals = [], Counter()
    for family in domain.families:
        own = [(e, c) for e, c in parts if e.family == family]
        line = [len(own), sum(c.format == "STEP" for _, c in own), sum(c.format == "F3D" for _, c in own),
                *(sum(e.verification == s for e, _ in own) for s in (VERIFIED, UNCHECKED, MANUAL)),
                sum(r[-1] for r in rejected if r[0] == family), len({r for r in references if r[0] == family})]
        totals.update(dict(enumerate(line)))
        rows.append([family_label(family), *line])
    rows.append(["Total", *(totals[i] for i in range(8))])

    sources: dict[str, list] = defaultdict(lambda: [0, 0, set()])
    for _, c in parts:
        entry = sources[c.source if c.url or c.linked or c.source == GENERATED else "Ajouts manuels"]
        entry[0] += 1
        entry[2].add(c.license or "non précisée par la source")
    for _, _, source, _, count in rejected:
        sources[source][1] += count
    links: dict[tuple, list[Missing]] = defaultdict(list)
    for m in missing:
        links[m.family, m.subfamily, m.reference].append(m)
    extra = ", ".join(f"{family}/{name}" for family, names in domain.extra_folders.items() for name in names)

    body = (
        '<div class="tiles">' + "".join(f'<div class="tile"><b>{_number(v)}</b>{t}</div>' for t, v in tiles) + "</div>"
        f'<p><a href="{CATALOG}">Catalogue illustré</a> · <a href="{VERIFICATION}">Rapport de vérification</a> · '
        f'<a href="{INDEX}">Index CSV</a> · <a href="{UNAVAILABLE}">Références indisponibles (CSV)</a></p>'
        f'<p class="muted">Base SQLite : {escape(str(database))}</p>'
        "<h2>Répartition par famille</h2>"
        + _table(["Famille", "Fichiers", "STEP", "F3D", "Vérifiés", "Non contrôlés", "À vérifier", "Écartés", "Indisponibles"],
                 rows, tuple(range(1, 9)), total=True)
        + "<h2>Sources utilisées</h2>"
        + _table(["Source", "Dans la collection", "Écartés", "Licences"],
                 [[s, kept, out, ", ".join(sorted(licenses))] for s, (kept, out, licenses) in sorted(sources.items())], (1, 2))
        + "<h2>Modèles écartés</h2><p>Ces modèles portent le nom d'une référence sans en avoir la forme ou les cotes. "
          "Ils n'ont pas été ajoutés à la collection.</p>"
        + _table(["Famille", "Sous-famille", "Source", "Motif", "Modèles"],
                 [[family_label(f), sub_label(s), source, why, count] for f, s, source, why, count in rejected], (4,))
        + f"<h2>Références indisponibles ({len(references)})</h2><p>Aucun fichier utilisable n'est librement téléchargeable. Ces liens "
          "s'ouvrent à la main : le téléchargement demande en général un compte gratuit.</p>"
        + _table(["Famille", "Référence", "Dimensions", "Raison", "Où la trouver"],
                 [[family_label(f), reference, found[0].size, found[-1].note.split(" Ouvre la fiche")[0],
                   "<span>" + " · ".join(_link(m.url, m.source) for m in found) + "</span>"]
                  for (f, _, reference), found in links.items()])
        + "<h2>À savoir</h2><ul>" + "".join(f"<li>{escape(note)}</li>" for note in (
            "GENERIC dans un nom : la source ne donne pas de fabricant.", *domain.notes,
            "Un STEP ne contient que la géométrie. Seuls les F3D fournis par leur auteur gardent un historique.",
            *([f"Dossiers ajoutés à l'arborescence demandée : {extra}."] if extra else []))) + "</ul>")
    return _page(domain.title, body)


def write(collector: Collector) -> list[Path]:
    """Écrit les cinq documents. La version précédente de chacun est rangée dans « Anciens_rapports »."""
    root, library = collector.root, collector.library
    root.mkdir(parents=True, exist_ok=True)
    parts, missing = collector.present(), collector.store.missing()
    documents = {
        INDEX: _csv(_HEADER, _index_rows(parts)),
        UNAVAILABLE: _csv(("Famille", "Sous-famille", "Référence", "Dimensions", "Fabricant", "Format connu", "Site", "URL", "État", "Action"),
                          ((family_label(m.family), sub_label(m.subfamily), m.reference, m.size, m.manufacturer, m.format, m.source, m.url,
                            STATE_LABELS[m.status], m.note) for m in missing)),
        CATALOG: _catalog(parts, root, library.paths.thumbnails),
        VERIFICATION: _verification(parts),
        collector.domain.report: _report(collector.domain, parts, missing, collector.rejected(), root, library.paths.database)}
    stamp, written = f"{datetime.now():%Y-%m-%d_%H%M%S}", []
    for name, text in documents.items():
        target, draft = root / name, root / f"{name}.partiel"
        draft.write_text(text, "utf-8-sig" if name.endswith(".csv") else "utf-8", newline="")
        try:
            if target.exists():
                files.move_file(target, root / ARCHIVE / stamp / name)
            os.rename(draft, target)
        except PermissionError as exc:
            raise OSError(f"{name} est ouvert dans un autre programme : ferme-le puis recommence") from exc
        finally:
            draft.unlink(missing_ok=True)
        written.append(target)
    library.repo.log("collection", f"Rapports écrits dans {collector.domain.root_name}")
    return written
