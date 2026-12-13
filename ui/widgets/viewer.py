"""Visualiseur 3D VTK intégré à Qt."""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QVBoxLayout, QWidget
from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
from vtkmodules.vtkFiltersSources import vtkCubeSource
from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
from vtkmodules.vtkInteractionWidgets import vtkOrientationMarkerWidget
from vtkmodules.vtkFiltersModeling import vtkOutlineFilter
from vtkmodules.vtkRenderingAnnotation import vtkAxesActor
from vtkmodules.vtkRenderingCore import vtkActor, vtkBillboardTextActor3D, vtkPolyDataMapper, vtkRenderer
import vtkmodules.vtkRenderingFreeType  # noqa: F401

from viewers.mesh_data import MeshData
from viewers.scene import build_actors, set_view

log = logging.getLogger(__name__)
SOLID_EDGES, SOLID, WIREFRAME = "solid_edges", "solid", "wire"


class _Style(vtkInteractorStyleTrackballCamera):
    """Neutralise les raccourcis clavier de VTK, dont « q » et « e » qui ferment le rendu."""
    def __init__(self):
        super().__init__()
        self.AddObserver("CharEvent", lambda *_: None)
        self.AddObserver("KeyPressEvent", lambda *_: None)
        self.SetMouseWheelMotionFactor(0.6)


class Viewer3D(QFrame):
    """Gauche : rotation. Milieu ou Maj+gauche : déplacement. Molette ou droit : zoom."""
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.interactor = QVTKRenderWindowInteractor(self)
        self.interactor.setMinimumSize(320, 240)
        layout.addWidget(self.interactor)
        self.renderer = vtkRenderer()
        self.renderer.SetBackground(0.039, 0.063, 0.09)
        self.renderer.SetBackground2(0.106, 0.165, 0.224)
        self.renderer.GradientBackgroundOn()
        window = self.interactor.GetRenderWindow()
        window.SetMultiSamples(8)
        window.AddRenderer(self.renderer)
        self.renderer.GetActiveCamera().ParallelProjectionOn()   # projection orthogonale, usuelle en CAO
        # Les cotes vivent sur un calque superposé : la pièce ne les cache jamais.
        self.overlay = vtkRenderer()
        self.overlay.SetLayer(1)
        self.overlay.InteractiveOff()
        self.overlay.SetActiveCamera(self.renderer.GetActiveCamera())
        window.SetNumberOfLayers(2)
        window.AddRenderer(self.overlay)
        self._style = _Style()
        self.interactor.SetInteractorStyle(self._style)
        self._surface = self._edges = None
        self._dimension_actors: list = []
        self._mode = SOLID_EDGES
        self._show_dimensions = True
        self._ready = False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._ready:
            self._ready = True
            self.interactor.Initialize()
            self._marker = vtkOrientationMarkerWidget()
            self._marker.SetOrientationMarker(vtkAxesActor())
            self._marker.SetInteractor(self.interactor)
            self._marker.SetViewport(0, 0, 0.14, 0.2)
            self._marker.EnabledOn()
            self._marker.InteractiveOff()

    def show_mesh(self, mesh: MeshData) -> None:
        self.renderer.RemoveAllViewProps()
        self.overlay.RemoveAllViewProps()
        self._surface, self._edges = build_actors(mesh)
        self.renderer.AddActor(self._surface)
        self.renderer.AddActor(self._edges)
        self._build_dimensions(mesh)
        self.set_mode(self._mode)
        self.set_dimensions_visible(self._show_dimensions)
        self.view("iso")

    def _build_dimensions(self, mesh: MeshData) -> None:
        low, high = mesh.bounds
        size = high - low
        center = (low + high) / 2
        cube = vtkCubeSource()
        cube.SetBounds(low[0], high[0], low[1], high[1], low[2], high[2])
        outline = vtkOutlineFilter()
        outline.SetInputConnection(cube.GetOutputPort())
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(outline.GetOutputPort())
        box = vtkActor()
        box.SetMapper(mapper)
        box.GetProperty().SetColor(0.21, 0.82, 0.94)
        box.GetProperty().SetOpacity(0.55)
        box.GetProperty().LightingOff()
        box.PickableOff()
        self._dimension_actors = [box]
        places = ((center[0], low[1], low[2]), (high[0], center[1], low[2]), (high[0], high[1], center[2]))
        for axis, value, place in zip("XYZ", size, places):
            text = vtkBillboardTextActor3D()
            text.SetInput(f"{axis} {value:.2f} mm")
            text.SetPosition(*map(float, place))
            style = text.GetTextProperty()
            style.SetFontSize(17)
            style.SetColor(0.86, 0.95, 1.0)
            style.SetBackgroundColor(0.04, 0.09, 0.13)
            style.SetBackgroundOpacity(0.8)
            style.SetJustificationToCentered()
            text.PickableOff()
            self._dimension_actors.append(text)
        self.renderer.AddActor(box)
        for actor in self._dimension_actors[1:]:
            self.overlay.AddActor(actor)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        if self._surface:
            surface = self._surface.GetProperty()
            # En filaire, seules les arêtes du modèle sont tracées, en clair sur le fond sombre.
            self._surface.SetVisibility(mode != WIREFRAME)
            surface.SetRepresentationToSurface()
            self._edges.SetVisibility(mode != SOLID)
            self._edges.GetProperty().SetColor(*((0.62, 0.9, 1.0) if mode == WIREFRAME else (0.05, 0.09, 0.13)))
            self.render()

    def set_dimensions_visible(self, visible: bool) -> None:
        self._show_dimensions = visible
        for actor in self._dimension_actors:
            actor.SetVisibility(visible)
        self.render()

    def view(self, name: str) -> None:
        set_view(self.renderer, name)
        self.render()

    def fit(self) -> None:
        self.renderer.ResetCamera()
        self.render()

    def render(self) -> None:
        if self._ready:
            self.interactor.GetRenderWindow().Render()

    def shutdown(self) -> None:
        if self._ready:
            self._marker.EnabledOff()
            self.interactor.Finalize()


class MeshRequester(QWidget):
    """Obtient un maillage depuis le cache ou un processus de conversion, sans bloquer l'interface."""
    ready = Signal(object, object)           # chemin, MeshData
    failed = Signal(object, str)
    waiting = Signal(object)

    def __init__(self, app):
        super().__init__()
        self.hide()
        self.app = app
        self._task = None
        self._current: Path | None = None

    def cancel(self) -> None:
        self._current = None
        if self._task:
            self._task.cancel()
            self._task = None

    def request(self, path: Path, key: str = "") -> None:
        self.cancel()
        self._current = path
        try:
            modified = path.stat().st_mtime
        except OSError:
            self.failed.emit(path, "Fichier introuvable")
            return
        key = key or "x" + hashlib.sha1(os.path.normcase(path).encode()).hexdigest()
        cache = self.app.library.paths.cache / f"{key}.npz"
        if cache.exists() and cache.stat().st_mtime >= modified:
            self._load(path, cache)
            return
        self.waiting.emit(path)
        self._task = self.app.viewer_pool.submit(
            path, mesh=cache, priority=0, callback=lambda _t, r: self.app.jobs.post(self._converted, path, cache, r))

    def _converted(self, path: Path, cache: Path, result: dict) -> None:
        if path != self._current:
            return
        self._task = None
        if result["ok"]:
            self._load(path, cache)
        elif not result.get("cancelled"):
            self.failed.emit(path, result["error"])

    def _load(self, path: Path, cache: Path) -> None:
        def show(mesh: MeshData) -> None:
            if path == self._current:
                self.ready.emit(path, mesh)
        self.app.jobs.run("Lecture du modèle", lambda ctx: MeshData.load(cache), show, visible=False)
