"""Lecture STEP / IGES avec OpenCascade (OCP) et tessellation.

Importé uniquement dans les processus de conversion : OpenCascade garde le GIL
pendant ses lectures, l'appeler dans l'interface la figerait.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from viewers.mesh_data import DEFAULT_COLOR, MeshData


class CadError(RuntimeError):
    """Fichier illisible ou sans géométrie affichable."""


def _read_document(path: Path):
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFDoc import XCAFDoc_DocumentTool

    doc = TDocStd_Document(TCollection_ExtendedString("XmlXCAF"))
    XCAFDoc_DocumentTool.SetLengthUnit_s(doc, 0.001)
    if path.suffix.lower() in (".step", ".stp"):
        from OCP.STEPCAFControl import STEPCAFControl_Reader
        reader = STEPCAFControl_Reader()
    else:
        from OCP.IGESCAFControl import IGESCAFControl_Reader
        reader = IGESCAFControl_Reader()
    reader.SetColorMode(True)
    if reader.ReadFile(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone:
        raise CadError("Fichier CAO illisible ou corrompu")
    if not reader.Transfer(doc):
        raise CadError("Aucune géométrie transférable dans le fichier")
    return doc


def _rgb(color) -> tuple[int, int, int]:
    from OCP.Quantity import Quantity_TypeOfColor
    values = color.Values(Quantity_TypeOfColor.Quantity_TOC_sRGB)
    return tuple(int(round(max(0.0, min(1.0, v)) * 255)) for v in values)


def _label_color(label):
    from OCP.Quantity import Quantity_Color
    from OCP.XCAFDoc import XCAFDoc_ColorTool, XCAFDoc_ColorType
    color = Quantity_Color()
    for kind in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
        if XCAFDoc_ColorTool.GetColor_s(label, kind, color):
            return _rgb(color)
    return None


def _shape_map(shape, kind):
    from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as ShapeMap
    from OCP.TopExp import TopExp
    shapes = ShapeMap()
    TopExp.MapShapes_s(shape, kind, shapes)
    return shapes


def _face_colors(ref_label, faces, default):
    """Couleur de chaque face ; les couleurs portées par une face priment sur celles d'un solide."""
    from OCP.collections import Sequence_TDF_Label
    from OCP.TopAbs import TopAbs_ShapeEnum
    from OCP.XCAFDoc import XCAFDoc_ShapeTool

    colors = [default] * (faces.Extent() + 1)
    labels = Sequence_TDF_Label()
    XCAFDoc_ShapeTool.GetSubShapes_s(ref_label, labels)
    painted = []
    for i in range(1, labels.Length() + 1):
        label = labels.Value(i)
        rgb = _label_color(label)
        if rgb is not None:
            painted.append((XCAFDoc_ShapeTool.GetShape_s(label), rgb))
    is_face = lambda s: s.ShapeType() == TopAbs_ShapeEnum.TopAbs_FACE
    for shape, rgb in sorted(painted, key=lambda item: is_face(item[0])):
        targets = _shape_map(shape, TopAbs_ShapeEnum.TopAbs_FACE)
        for j in range(1, targets.Extent() + 1):
            index = faces.FindIndex(targets.FindKey(j))
            if index:
                colors[index] = rgb
    return colors


def _matrix(location) -> np.ndarray:
    trsf = location.Transformation()
    return np.array([[trsf.Value(r, c) for c in range(1, 5)] for r in range(1, 4)])


def _apply(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
    return points @ matrix[:, :3].T + matrix[:, 3]


def _mesh_shape(shape, deflection: float) -> None:
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    BRepMesh_IncrementalMesh(shape, deflection, False, 0.35, True)


def _diagonal(shape) -> float:
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    return 0.0 if box.IsVoid() else math.sqrt(box.SquareExtent())


def _part_mesh(label, default):
    """Maille une pièce dans son repère local : sommets, triangles, couleurs, arêtes, cylindres."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType
    from OCP.TopAbs import TopAbs_Orientation, TopAbs_ShapeEnum
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    from OCP.XCAFDoc import XCAFDoc_ShapeTool

    shape = XCAFDoc_ShapeTool.GetShape_s(label)
    faces = _shape_map(shape, TopAbs_ShapeEnum.TopAbs_FACE)
    colors = _face_colors(label, faces, default)
    verts, tris, tri_colors, edges, diameters = [], [], [], [], set()
    base = 0
    seen_edges = _shape_map(shape, TopAbs_ShapeEnum.TopAbs_EDGE)
    done = set()
    for i in range(1, faces.Extent() + 1):
        face = TopoDS.Face(faces.FindKey(i))
        surface = BRepAdaptor_Surface(face, False)
        if surface.GetType() == GeomAbs_SurfaceType.GeomAbs_Cylinder:
            diameters.add(round(surface.Cylinder().Radius() * 2, 3))
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is None or tri.NbTriangles() == 0:
            continue
        nodes = np.array([(p.X(), p.Y(), p.Z()) for p in map(tri.Node, range(1, tri.NbNodes() + 1))])
        if not loc.IsIdentity():
            nodes = _apply(_matrix(loc), nodes)
        index = np.array([tri.Triangle(k).Get() for k in range(1, tri.NbTriangles() + 1)], np.int32) - 1
        if face.Orientation() == TopAbs_Orientation.TopAbs_REVERSED:
            index = index[:, ::-1]
        verts.append(nodes)
        tris.append(index + base)
        tri_colors.append(np.tile(np.array(colors[i], np.uint8), (len(index), 1)))
        base += len(nodes)

        face_edges = _shape_map(face, TopAbs_ShapeEnum.TopAbs_EDGE)
        for j in range(1, face_edges.Extent() + 1):
            edge = face_edges.FindKey(j)
            key = seen_edges.FindIndex(edge)
            if key in done:
                continue
            polygon = BRep_Tool.PolygonOnTriangulation_s(TopoDS.Edge(edge), tri, loc)
            if polygon is not None:
                done.add(key)
                ids = [polygon.Node(k) - 1 for k in range(1, polygon.NbNodes() + 1)]
                edges.append(nodes[ids])
    if not verts:
        return None
    return np.vstack(verts), np.vstack(tris), np.vstack(tri_colors), edges, diameters


def load_cad(path: Path, quality: float = 0.0015) -> MeshData:
    """Charge un STEP/IGES. `quality` : flèche de tessellation relative à la diagonale."""
    from OCP.TDF import TDF_Tool
    from OCP.TCollection import TCollection_AsciiString
    from OCP.XCAFPrs import XCAFPrs_DocumentExplorer, XCAFPrs_DocumentExplorerFlags_OnlyLeafNodes
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
    from OCP.collections import Sequence_TDF_Label

    doc = _read_document(path)
    roots = Sequence_TDF_Label()
    XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()).GetFreeShapes(roots)
    root_shapes = [XCAFDoc_ShapeTool.GetShape_s(roots.Value(i)) for i in range(1, roots.Length() + 1)]
    diagonal = max((_diagonal(s) for s in root_shapes), default=0.0)
    if diagonal <= 0:
        raise CadError("Le fichier ne contient aucune géométrie")
    for shape in root_shapes:
        _mesh_shape(shape, max(diagonal * quality, 1e-4))

    parts: dict = {}
    verts, tris, colors, edge_pts, edge_off = [], [], [], [], [0]
    diameters: set[float] = set()
    base = count = 0
    explorer = XCAFPrs_DocumentExplorer(doc, int(XCAFPrs_DocumentExplorerFlags_OnlyLeafNodes))
    while explorer.More():
        node = explorer.Current()
        style = node.Style
        default = _rgb(style.GetColorSurf()) if style.IsSetColorSurf() else DEFAULT_COLOR
        entry = TCollection_AsciiString()
        TDF_Tool.Entry_s(node.RefLabel, entry)
        key = (entry.ToCString(), default)
        if key not in parts:
            parts[key] = _part_mesh(node.RefLabel, default)
        part = parts[key]
        if part is not None:
            v, t, c, e, d = part
            matrix = _matrix(node.Location)
            verts.append(_apply(matrix, v))
            tris.append(t + base)
            colors.append(c)
            for line in e:
                edge_pts.append(_apply(matrix, line))
                edge_off.append(edge_off[-1] + len(line))
            diameters |= d
            base += len(v)
            count += 1
        explorer.Next()
    if not verts:
        raise CadError("Aucune surface affichable dans le fichier")
    return MeshData(
        np.vstack(verts).astype(np.float32), np.vstack(tris).astype(np.int32), np.vstack(colors),
        np.vstack(edge_pts).astype(np.float32) if edge_pts else np.zeros((0, 3), np.float32),
        np.array(edge_off, np.int32),
        {"parts": count, "diameters": sorted(diameters, reverse=True)[:50]},
    )
