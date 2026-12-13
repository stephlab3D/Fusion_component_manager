import os
import struct
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def make_step(path: Path, diameter=22.0, bore=8.0, width=7.0) -> Path:
    """Vraie pièce STEP : bague cylindrique générée par OpenCascade."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_StepModelType, STEPControl_Writer
    shape = BRepAlgoAPI_Cut(BRepPrimAPI_MakeCylinder(diameter / 2, width).Shape(),
                            BRepPrimAPI_MakeCylinder(bore / 2, width).Shape()).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_StepModelType.STEPControl_AsIs)
    writer.Write(str(path))
    return path


def make_iges(path: Path) -> Path:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.IGESControl import IGESControl_Writer
    writer = IGESControl_Writer("MM", 1)
    writer.AddShape(BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape())
    writer.ComputeModel()
    writer.Write(str(path))
    return path


_CUBE = [((0, 0, 0), (0, 1, 0), (1, 1, 0)), ((0, 0, 0), (1, 1, 0), (1, 0, 0)), ((0, 0, 1), (1, 0, 1), (1, 1, 1)),
         ((0, 0, 1), (1, 1, 1), (0, 1, 1)), ((0, 0, 0), (1, 0, 0), (1, 0, 1)), ((0, 0, 0), (1, 0, 1), (0, 0, 1)),
         ((0, 1, 0), (0, 1, 1), (1, 1, 1)), ((0, 1, 0), (1, 1, 1), (1, 1, 0)), ((0, 0, 0), (0, 0, 1), (0, 1, 1)),
         ((0, 0, 0), (0, 1, 1), (0, 1, 0)), ((1, 0, 0), (1, 1, 0), (1, 1, 1)), ((1, 0, 0), (1, 1, 1), (1, 0, 1))]


def make_stl(path: Path, size=10.0, ascii_format=False) -> Path:
    if ascii_format:
        facets = "".join("facet normal 0 0 0\nouter loop\n" + "".join(
            f"vertex {x * size} {y * size} {z * size}\n" for x, y, z in t) + "endloop\nendfacet\n" for t in _CUBE)
        path.write_text(f"solid cube\n{facets}endsolid cube\n")
    else:
        path.write_bytes(b"cube".ljust(80) + struct.pack("<I", 12) + b"".join(
            struct.pack("<12fH", 0, 0, 0, *(c * size for p in t for c in p), 0) for t in _CUBE))
    return path


def make_3mf(path: Path) -> Path:
    """Cube de 1 cm, étiré deux fois en X et décalé par la transformation de l'objet."""
    points = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    vertices = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in points)
    triangles = "".join('<triangle v1="{}" v2="{}" v3="{}"/>'.format(*(points.index(p) for p in t)) for t in _CUBE)
    core = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="r" '
                   'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", f'<model unit="centimeter" xmlns="{core}"><resources><object id="1"><mesh>'
                   f'<vertices>{vertices}</vertices><triangles>{triangles}</triangles></mesh></object></resources>'
                   '<build><item objectid="1" transform="2 0 0 0 1 0 0 0 1 5 0 0"/></build></model>')
    return path


def make_f3d(path: Path) -> Path:
    """Archive ayant la structure d'un F3D, aperçu compris, mais sans géométrie exploitable par Fusion."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("FusionAssetName[Active]/Previews/small.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    return path


@pytest.fixture
def sources(tmp_path):
    folder = tmp_path / "sources"
    folder.mkdir()
    return folder


@pytest.fixture
def library(tmp_path):
    from services.library import Library
    lib = Library(tmp_path / "bibliothèque é")
    lib.load_index()
    yield lib
    lib.close()


@pytest.fixture(scope="session")
def pool():
    from services.conversion import ConversionPool
    conversions = ConversionPool(2, timeout=60)
    yield conversions
    conversions.close()
