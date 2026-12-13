"""Module complémentaire Fusion 360 : bibliothèque Fusion Component Manager.

Les opérations de modélisation passent par un événement personnalisé : Fusion interdit
l'import depuis certains gestionnaires d'événements.
"""
import json
import os
import traceback
from pathlib import Path

import adsk.core
import adsk.fusion

HERE = Path(__file__).resolve().parent
PALETTE_ID = "FcmLibraryPalette"
COMMAND_ID = "FcmLibraryShow"
EVENT_ID = "FcmLibraryWork"
WORKSPACE_ID = "FusionSolidEnvironment"
PANEL_ID = "InsertPanel"

app = adsk.core.Application.get()
ui = app.userInterface
_handlers = []
_reader = None


def reader():
    global _reader
    if _reader is None:
        from .library_reader import LibraryReader
        _reader = LibraryReader(HERE / "config.json")
    return _reader


# --- opérations dans Fusion --------------------------------------------------
def _import_options(path: str, file_format: str):
    manager = app.importManager
    create = {"STEP": manager.createSTEPImportOptions, "IGES": manager.createIGESImportOptions,
              "F3D": manager.createFusionArchiveImportOptions}[file_format]
    options = create(path)
    options.isViewFit = False
    return options


def _add_mesh(design, item) -> None:
    occurrence = design.rootComponent.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    occurrence.component.name = item.name
    if not occurrence.component.meshBodies.add(item.path, adsk.fusion.MeshUnits.MillimeterMeshUnit):
        raise RuntimeError("Fusion n'a pas pu lire ce maillage")


def insert(component_id: int) -> str:
    item = reader().get(component_id)
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise RuntimeError("Ouvre d'abord une conception dans l'espace Conception")
    if item.format in ("STL", "3MF"):
        _add_mesh(design, item)
        return f"« {item.name} » inséré comme maillage"
    created = app.importManager.importToTarget2(_import_options(item.path, item.format), design.activeComponent)
    if not created or not created.count:
        raise RuntimeError("Fusion n'a rien inséré")
    return f"« {item.name} » inséré dans la conception active"


def open_document(component_id: int) -> str:
    item = reader().get(component_id)
    if item.format in ("STL", "3MF"):
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        _add_mesh(adsk.fusion.Design.cast(app.activeProduct), item)
    elif not app.importManager.importToNewDocument(_import_options(item.path, item.format)):
        raise RuntimeError("Fusion n'a pas pu ouvrir ce fichier")
    return f"« {item.name} » ouvert dans un nouveau document"


def _export_source(design):
    """Composant sélectionné, sinon composant actif."""
    for selection in ui.activeSelections:
        occurrence = adsk.fusion.Occurrence.cast(selection.entity)
        if occurrence:
            return occurrence.component
        component = adsk.fusion.Component.cast(selection.entity)
        if component:
            return component
    return design.activeComponent


def export(name: str, category_id: int, file_format: str) -> str:
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise RuntimeError("Aucune conception active à exporter")
    component = _export_source(design)
    manager = design.exportManager
    extension, create = {"STEP": (".step", manager.createSTEPExportOptions),
                         "F3D": (".f3d", manager.createFusionArchiveExportOptions)}[file_format]
    working, target = reader().export_targets(name or component.name, category_id, extension)
    working.unlink(missing_ok=True)
    if not manager.execute(create(str(working), component)) or not working.is_file():
        raise RuntimeError("Fusion a refusé l'export")
    os.rename(working, target)               # échoue plutôt que d'écraser
    reader().request_scan()
    return f"« {target.name} » ajouté dans {target.parent.name}"


ACTIONS = {"insert": lambda d: insert(int(d["id"])), "open": lambda d: open_document(int(d["id"])),
           "export": lambda d: export(d["name"], int(d["category"]), d["format"])}


# --- événements --------------------------------------------------------------
def _send(action: str, data: dict) -> None:
    palette = ui.palettes.itemById(PALETTE_ID)
    if palette:
        palette.sendInfoToHTML(action, json.dumps(data))


class WorkHandler(adsk.core.CustomEventHandler):
    """Une opération à la fois : un import traite les événements en attente, et deux imports imbriqués échouent."""

    def __init__(self):
        super().__init__()
        self._queue = []
        self._running = False

    def notify(self, args):
        self._queue.append(args.additionalInfo)
        if self._running:
            return
        self._running = True
        try:
            while self._queue:
                self._execute(self._queue.pop(0))
        finally:
            self._running = False

    @staticmethod
    def _execute(info: str) -> None:
        try:
            task = json.loads(info)
            _send("done", {"ok": True, "text": ACTIONS[task["action"]](task["data"])})
        except Exception as exc:
            app.log(traceback.format_exc())
            _send("done", {"ok": False, "text": str(exc).split("\n")[0]})


class HtmlHandler(adsk.core.HTMLEventHandler):
    def notify(self, args):
        event = adsk.core.HTMLEventArgs.cast(args)
        try:
            data = json.loads(event.data) if event.data else {}
            if event.action == "search":
                category = data.get("category")
                answer = reader().search(data.get("text", ""), int(category) if category else None, int(data.get("offset", 0)))
            elif event.action == "categories":
                answer = {"categories": reader().categories()}
            elif event.action == "source":
                design = adsk.fusion.Design.cast(app.activeProduct)
                answer = {"name": _export_source(design).name if design else ""}
            elif event.action in ACTIONS:
                app.fireCustomEvent(EVENT_ID, json.dumps({"action": event.action, "data": data}))
                answer = {"queued": True}
            else:
                return
            event.returnData = json.dumps(answer)
        except Exception as exc:
            app.log(traceback.format_exc())
            event.returnData = json.dumps({"error": str(exc)})


def show_palette() -> None:
    palette = ui.palettes.itemById(PALETTE_ID)
    if not palette:
        palette = ui.palettes.add2(PALETTE_ID, "Bibliothèque de composants", (HERE / "palette.html").as_uri(),
                                   True, True, True, 380, 720)
        palette.dockingState = adsk.core.PaletteDockingStates.PaletteDockStateRight
        handler = HtmlHandler()
        palette.incomingFromHTML.add(handler)
        _handlers.append(handler)
    palette.isVisible = True


class ExecuteHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            show_palette()
        except Exception:
            ui.messageBox(traceback.format_exc(), "Bibliothèque de composants")


class CreatedHandler(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        handler = ExecuteHandler()
        args.command.execute.add(handler)
        _handlers.append(handler)


def _panel():
    return ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)


def _clean() -> None:
    for owner in (_panel().controls, ui.commandDefinitions, ui.palettes):
        item = owner.itemById(PALETTE_ID if owner == ui.palettes else COMMAND_ID)
        if item:
            item.deleteMe()
    app.unregisterCustomEvent(EVENT_ID)


def run(context):
    try:
        _clean()
        event = app.registerCustomEvent(EVENT_ID)
        worker = WorkHandler()
        event.add(worker)
        definition = ui.commandDefinitions.addButtonDefinition(
            COMMAND_ID, "Bibliothèque de composants", "Recherche et insère un composant de Fusion Component Manager",
            str(HERE / "resources"))
        created = CreatedHandler()
        definition.commandCreated.add(created)
        _handlers.extend([worker, created])
        control = _panel().controls.addCommand(definition)
        control.isPromoted = True
    except Exception:
        ui.messageBox(traceback.format_exc(), "Bibliothèque de composants")


def stop(context):
    global _reader
    try:
        _clean()
        _handlers.clear()
        if _reader:
            _reader.close()
            _reader = None
    except Exception:
        app.log(traceback.format_exc())
