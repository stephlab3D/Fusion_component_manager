"""Lecture STL et 3MF, et point d'entrée commun à tous les formats affichables."""
from __future__ import annotations

import posixpath
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np

from viewers.cad_loader import CadError, load_cad
from viewers.mesh_data import DEFAULT_COLOR, MeshData, uniform_colors

CAD_FORMATS = {".step", ".stp", ".iges", ".igs"}
VIEWABLE_FORMATS = CAD_FORMATS | {".stl", ".3mf"}
_3MF_UNITS = {"micron": 0.001, "millimeter": 1.0, "centimeter": 10.0,
              "inch": 25.4, "foot": 304.8, "meter": 1000.0}


def load_any(path: Path, quality: float = 0.0015) -> MeshData:
    ext = path.suffix.lower()
    if ext in CAD_FORMATS:
        return load_cad(path, quality)
    if ext == ".stl":
        return load_stl(path)
    if ext == ".3mf":
        return load_3mf(path)
    raise CadError(f"Format {ext or 'inconnu'} non affichable")


def load_stl(path: Path) -> MeshData:
    raw = path.read_bytes()
    count = int.from_bytes(raw[80:84], "little") if len(raw) >= 84 else 0
    if count and len(raw) >= 84 + 50 * count:
        records = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                                count, offset=84)
        points = records["v"].reshape(-1, 3)
    else:
        points = _ascii_stl(raw)
    if not len(points) or not np.isfinite(points).all():
        raise CadError("STL vide ou corrompu")
    # Fusion des sommets identiques, nécessaire au calcul de normales lissées.
    vertices, inverse = np.unique(points, axis=0, return_inverse=True)
    triangles = inverse.reshape(-1, 3).astype(np.int32)
    return MeshData(vertices.astype(np.float32), triangles, uniform_colors(len(triangles)), info={"parts": 1})


def _ascii_stl(raw: bytes) -> np.ndarray:
    rows = [line.split()[1:4] for line in raw.splitlines() if line.strip().lower().startswith(b"vertex")]
    if not rows or len(rows) % 3:
        raise CadError("STL vide ou corrompu")
    try:
        return np.array(rows, dtype=np.float32)
    except ValueError as exc:
        raise CadError("STL ASCII invalide") from exc


def _transform(text: str | None) -> np.ndarray:
    matrix = np.eye(4)
    if text:
        matrix[:, :3] = np.array([float(x) for x in text.split()]).reshape(4, 3)
    return matrix                            # convention 3MF : vecteurs lignes


def _local(attributes: dict, name: str) -> str | None:
    return next((v for k, v in attributes.items() if k.rsplit("}", 1)[-1] == name), None)


def load_3mf(path: Path) -> MeshData:
    try:
        with zipfile.ZipFile(path) as archive:
            return _read_3mf(archive)
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as exc:
        raise CadError(f"3MF invalide : {exc}") from exc


def _read_3mf(archive: zipfile.ZipFile) -> MeshData:
    names = {n.lstrip("/").lower(): n for n in archive.namelist()}
    models: dict[str, tuple[dict, ET.Element]] = {}

    def model(part: str):
        key = part.lstrip("/").lower()
        if key not in models:
            root = ET.fromstring(archive.read(names[key]))
            objects = {o.get("id"): o for o in root.iterfind("{*}resources/{*}object")}
            models[key] = (objects, root)
        return models[key]

    rels = ET.fromstring(archive.read(names["_rels/.rels"]))
    main = next((r.get("Target") for r in rels if (r.get("Type") or "").endswith("/3dmodel")), None)
    if not main:
        raise CadError("3MF sans modèle 3D")
    main = posixpath.normpath(main)
    verts, tris, base = [], [], 0

    def add(part: str, object_id: str, matrix: np.ndarray, depth: int = 0) -> None:
        nonlocal base
        if depth > 16:
            raise CadError("3MF : assemblage récursif")
        obj = model(part)[0][object_id]
        mesh = obj.find("{*}mesh")
        if mesh is not None:
            v = np.array([(p.get("x"), p.get("y"), p.get("z")) for p in mesh.iterfind("{*}vertices/{*}vertex")],
                         dtype=float).reshape(-1, 3)
            t = np.array([(p.get("v1"), p.get("v2"), p.get("v3")) for p in mesh.iterfind("{*}triangles/{*}triangle")],
                         dtype=np.int32).reshape(-1, 3)
            if len(t):
                verts.append(v @ matrix[:3, :3] + matrix[3, :3])
                tris.append(t + base)
                base += len(v)
        for comp in obj.iterfind("{*}components/{*}component"):
            add(_local(comp.attrib, "path") or part, comp.get("objectid"),
                _transform(comp.get("transform")) @ matrix, depth + 1)

    root = model(main)[1]
    scale = _3MF_UNITS.get(root.get("unit", "millimeter"), 1.0)
    count = 0
    for item in root.iterfind("{*}build/{*}item"):
        add(_local(item.attrib, "path") or main, item.get("objectid"), _transform(item.get("transform")))
        count += 1
    if not tris:
        raise CadError("3MF sans triangle à afficher")
    triangles = np.vstack(tris)
    return MeshData((np.vstack(verts) * scale).astype(np.float32), triangles,
                    uniform_colors(len(triangles), DEFAULT_COLOR), info={"parts": count})
