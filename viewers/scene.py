"""Construction des acteurs VTK, partagée par le visualiseur et les miniatures."""
from __future__ import annotations

import functools

import numpy as np
import vtkmodules.vtkInteractionStyle  # noqa: F401  (enregistre les fabriques VTK)
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkFeatureEdges, vtkPolyDataNormals
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkRenderer

from viewers.mesh_data import MeshData

# direction caméra -> objet opposée, vecteur « haut »
VIEWS = {
    "iso": ((1, -1, 0.8), (0, 0, 1)),
    "face": ((0, -1, 0), (0, 0, 1)),
    "arriere": ((0, 1, 0), (0, 0, 1)),
    "dessus": ((0, 0, 1), (0, 1, 0)),
    "dessous": ((0, 0, -1), (0, 1, 0)),
    "droite": ((1, 0, 0), (0, 0, 1)),
    "gauche": ((-1, 0, 0), (0, 0, 1)),
}


def _points(array: np.ndarray) -> vtkPoints:
    points = vtkPoints()
    points.SetData(numpy_to_vtk(np.ascontiguousarray(array), deep=True))
    return points


def _cells(offsets: np.ndarray, connectivity: np.ndarray) -> vtkCellArray:
    cells = vtkCellArray()
    cells.SetData(numpy_to_vtkIdTypeArray(offsets.astype(np.int64), deep=True),
                  numpy_to_vtkIdTypeArray(connectivity.astype(np.int64), deep=True))
    return cells


def build_actors(mesh: MeshData) -> tuple[vtkActor, vtkActor]:
    """Retourne (surface, arêtes)."""
    data = vtkPolyData()
    data.SetPoints(_points(mesh.vertices))
    count = len(mesh.triangles)
    data.SetPolys(_cells(np.arange(count + 1) * 3, mesh.triangles.ravel()))
    colors = numpy_to_vtk(np.ascontiguousarray(mesh.colors), deep=True)
    colors.SetName("couleurs")
    data.GetCellData().SetScalars(colors)

    normals = vtkPolyDataNormals()
    normals.SetInputData(data)
    normals.SetFeatureAngle(35)
    normals.SplittingOn()
    normals.ConsistencyOff()
    normals.Update()
    mapper = vtkPolyDataMapper()
    mapper.SetInputConnection(normals.GetOutputPort())
    mapper.SetScalarModeToUseCellData()
    mapper.SetResolveCoincidentTopologyToPolygonOffset()
    surface = vtkActor()
    surface.SetMapper(mapper)
    prop = surface.GetProperty()
    prop.SetAmbient(0.22)
    prop.SetDiffuse(0.78)
    prop.SetSpecular(0.18)
    prop.SetSpecularPower(25)

    edge_mapper = vtkPolyDataMapper()
    if len(mesh.edge_points):
        lines = vtkPolyData()
        lines.SetPoints(_points(mesh.edge_points))
        lines.SetLines(_cells(mesh.edge_offsets, np.arange(len(mesh.edge_points))))
        edge_mapper.SetInputData(lines)
    else:
        feature = vtkFeatureEdges()
        feature.SetInputData(data)
        feature.SetFeatureAngle(35)
        feature.ColoringOff()
        feature.ManifoldEdgesOff()
        feature.NonManifoldEdgesOff()
        edge_mapper.SetInputConnection(feature.GetOutputPort())
    edge_mapper.ScalarVisibilityOff()
    edges = vtkActor()
    edges.SetMapper(edge_mapper)
    edges.GetProperty().SetColor(0.05, 0.09, 0.13)
    edges.GetProperty().SetLineWidth(1.2)
    edges.GetProperty().LightingOff()
    edges.PickableOff()
    return surface, edges


def set_view(renderer: vtkRenderer, name: str) -> None:
    direction, up = VIEWS[name]
    camera = renderer.GetActiveCamera()
    focal = camera.GetFocalPoint()
    camera.SetPosition(*(f + d for f, d in zip(focal, direction)))
    camera.SetViewUp(*up)
    renderer.ResetCamera()
    renderer.ResetCameraClippingRange()


def _fill_frame(renderer: vtkRenderer, vertices: np.ndarray, margin: float = 0.94) -> None:
    """Ajuste le zoom pour que la pièce projetée remplisse l'image sans être coupée."""
    matrix = renderer.GetActiveCamera().GetCompositeProjectionTransformMatrix(1.0, -1, 1)
    m = np.array([[matrix.GetElement(r, c) for c in range(4)] for r in range(4)])
    clip = np.c_[vertices, np.ones(len(vertices))] @ m.T
    extent = np.abs(clip[:, :2] / clip[:, 3:4]).max()
    if extent > 0:
        renderer.GetActiveCamera().Zoom(margin / extent)


@functools.cache
def opengl_ready() -> bool:
    """Faux sans pilote graphique (machine virtuelle, serveur) : y dessiner ferait planter le processus."""
    from vtkmodules.vtkRenderingCore import vtkRenderWindow
    window = vtkRenderWindow()
    window.SetOffScreenRendering(1)
    # VTK se rabat sur ce type quand OpenGL manque, et plante ensuite faute de osmesa.dll.
    return window.GetClassName() != "vtkOSOpenGLRenderWindow" and bool(window.SupportsOpenGL())


def render_png(mesh: MeshData, path: str, size: int = 320) -> bool:
    """Rendu hors écran d'une miniature isométrique sur fond transparent ; faux si ce PC ne sait pas dessiner en 3D."""
    if not opengl_ready():
        return False
    from vtkmodules.vtkIOImage import vtkPNGWriter
    from vtkmodules.vtkRenderingCore import vtkRenderWindow, vtkWindowToImageFilter

    renderer = vtkRenderer()
    for actor in build_actors(mesh):
        renderer.AddActor(actor)
    window = vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetAlphaBitPlanes(1)
    window.SetMultiSamples(8)
    window.SetSize(size, size)
    window.AddRenderer(renderer)
    renderer.SetBackgroundAlpha(0.0)
    set_view(renderer, "iso")
    _fill_frame(renderer, mesh.vertices)
    window.Render()
    grab = vtkWindowToImageFilter()
    grab.SetInput(window)
    grab.SetInputBufferTypeToRGBA()
    grab.ReadFrontBufferOff()
    grab.Update()
    writer = vtkPNGWriter()
    writer.SetFileName(path)
    writer.SetInputConnection(grab.GetOutputPort())
    writer.Write()
    window.Finalize()
    return True
