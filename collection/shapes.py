"""Construction locale de pièces aux cotes normalisées, exportées en STEP.

Chaque fonction publique construit une pièce à partir de ses cotes, en millimètres, axe principal suivant Z.
Exécuté dans un processus de conversion : voir services/conversion.py.
"""
from __future__ import annotations

import itertools
import math
import re
from pathlib import Path

from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire,
                                BRepBuilderAPI_Transform)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepLib import BRepLib
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipe, BRepOffsetAPI_MakePipeShell, BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol,
                             BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeTorus)
from OCP.Geom import Geom_CylindricalSurface
from OCP.Geom2d import Geom2d_Line
from OCP.GeomAPI import GeomAPI_Interpolate
from OCP.gp import gp_Ax1, gp_Ax2, gp_Ax3, gp_Circ, gp_Dir, gp_Dir2d, gp_Pnt, gp_Pnt2d, gp_Trsf, gp_Vec
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.collections import HArray1_gp_Pnt
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS_Compound

TAU = 2 * math.pi
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


# --- outils -----------------------------------------------------------------
def _axis(origin=(0, 0, 0), direction=Z) -> gp_Ax2:
    return gp_Ax2(gp_Pnt(*origin), gp_Dir(*direction))


def _cylinder(diameter: float, height: float, origin=(0, 0, 0), direction=Z):
    return BRepPrimAPI_MakeCylinder(_axis(origin, direction), diameter / 2, height).Shape()


def _sphere(radius: float, x=0.0, y=0.0, z=0.0):
    return BRepPrimAPI_MakeSphere(gp_Pnt(x, y, z), radius).Shape()


def _block(x: float, y: float, z: float, origin=(0, 0, 0)):
    """Pavé centré en X et Y sur `origin`, posé sur Z."""
    return BRepPrimAPI_MakeBox(gp_Pnt(origin[0] - x / 2, origin[1] - y / 2, origin[2]), x, y, z).Shape()


def _closed(points):
    path = BRepBuilderAPI_MakePolygon()
    for point in points:
        path.Add(gp_Pnt(*point))
    path.Close()
    return path.Wire()


def _polygon(points):
    return BRepBuilderAPI_MakeFace(_closed(points)).Face()


def _extrude(face, height: float, direction=Z):
    return BRepPrimAPI_MakePrism(face, gp_Vec(*(c * height for c in direction))).Shape()


def _prism(points, height: float):
    """Extrusion suivant Z d'un contour (x, y)."""
    return _extrude(_polygon([(x, y, 0) for x, y in points]), height)


def _revolve(points):
    """Révolution autour de Z d'un contour (rayon, z)."""
    return BRepPrimAPI_MakeRevol(_polygon([(r, 0, z) for r, z in points]), gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*Z)), TAU).Shape()


def _cut(shape, *tools):
    for tool in tools:
        shape = BRepAlgoAPI_Cut(shape, tool).Shape()
    return shape


def _common(shape, other):
    return BRepAlgoAPI_Common(shape, other).Shape()


def _fuse(shape, *others):
    for other in others:
        shape = BRepAlgoAPI_Fuse(shape, other).Shape()
    clean = ShapeUpgrade_UnifySameDomain(shape)
    clean.Build()
    return clean.Shape()


def _move(shape, x=0.0, y=0.0, z=0.0):
    shift = gp_Trsf()
    shift.SetTranslation(gp_Vec(x, y, z))
    return BRepBuilderAPI_Transform(shape, shift, True).Shape()


def _around(shape, count: int) -> list:
    """Copies réparties autour de Z, par simple placement."""
    result = []
    for index in range(count):
        turn = gp_Trsf()
        turn.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*Z)), TAU * index / count)
        result.append(shape.Moved(TopLoc_Location(turn)))
    return result


def _group(*shapes):
    """Ensemble de solides distincts."""
    compound, builder = TopoDS_Compound(), BRep_Builder()
    builder.MakeCompound(compound)
    for shape in shapes:
        builder.Add(compound, shape)
    return compound


def _ring(inner: float, outer: float, z0: float, z1: float, chamfer: float = 0):
    """Bague : diamètres intérieur et extérieur, chanfreins aux quatre arêtes."""
    a, b, c = inner / 2, outer / 2, chamfer
    if not c:
        return _revolve([(a, z0), (b, z0), (b, z1), (a, z1)])
    return _revolve([(a + c, z0), (b - c, z0), (b, z0 + c), (b, z1 - c), (b - c, z1), (a + c, z1), (a, z1 - c), (a, z0 + c)])


def _hexagon(flats: float):
    corner = flats / math.sqrt(3)
    return [(corner * math.cos(k * math.pi / 3), corner * math.sin(k * math.pi / 3)) for k in range(6)]


# --- roulements -------------------------------------------------------------
def ball_bearing(d, D, B):
    """Bagues à gorge et billes ; diamètre et nombre de billes déduits de l'encombrement."""
    ball, pitch, c = round(0.3 * (D - d), 2), (d + D) / 2, min(0.6, 0.04 * (D - d))
    gap, groove = ball * 0.28, BRepPrimAPI_MakeTorus(_axis((0, 0, B / 2)), pitch / 2, ball * 0.515).Shape()
    count = round(math.pi * pitch / ball * 0.52 + 1)
    return _group(_cut(_ring(d, pitch - 2 * gap, 0, B, c), groove), _cut(_ring(pitch + 2 * gap, D, 0, B, c), groove),
                  *_around(_sphere(ball / 2, pitch / 2, 0, B / 2), count))


def thrust_ball_bearing(d, D, T):
    pitch, ball, washer = (d + D) / 2, T * 0.55, T * 0.34
    groove = BRepPrimAPI_MakeTorus(_axis((0, 0, T / 2)), pitch / 2, ball * 0.52).Shape()
    return _group(_cut(_ring(d, D, 0, washer, 0.3), groove), _cut(_ring(d + 0.2, D, T - washer, T, 0.3), groove),
                  *_around(_sphere(ball / 2, pitch / 2, 0, T / 2), int(math.pi * pitch / (ball * 1.25))))


def needle_thrust_cage(d, D):
    """Cage axiale à aiguilles de 2 mm (série AXK)."""
    length, start = (D - d) / 2 * 0.6, d / 2 + (D - d) / 2 * 0.2
    count = int(math.pi * d / 3.2)
    pocket = _block(length + 0.1, 2.02, 2, (start + length / 2, 0, 0))
    cage = _cut(_ring(d, D, 0.3, 1.7), _group(*_around(pocket, count)))
    return _group(cage, *_around(_cylinder(2, length, (start, 0, 1), X), count))


def needle_bearing(d, D, C):
    """Douille à aiguilles : bague mince à collerettes, aiguilles au diamètre d."""
    wall = (D - d) / 6
    needle, inner, outer, lip = wall * 2, D / 2 - wall, D / 2, d / 2 + 0.25 * wall
    shell = _revolve([(lip, 0), (outer, 0), (outer, C), (lip, C), (lip, C - wall), (inner, C - wall), (inner, wall), (lip, wall)])
    pitch = d / 2 + needle / 2
    count = int(math.pi / math.asin(needle / 2 / pitch) * 0.92)
    return _group(shell, *_around(_cylinder(needle, C - 2.4 * wall, (pitch, 0, 1.2 * wall)), count))


def tapered_bearing(d, D, T, B, C):
    """Rouleaux coniques : cône de hauteur B, cuvette de hauteur C, hauteur totale T."""
    slope, height, low = math.tan(math.radians(13)), B * 0.72, B * 0.14
    middle, thick = (d + D) / 4 - (D - d) * 0.05, (D - d) * 0.13

    def track(z, offset):                    # les pistes s'évasent vers le bas
        return middle + offset + (B / 2 - z) * slope
    cone = _revolve([(d / 2, 0), (track(0, thick * 0.6), 0), (track(low, thick * 0.6), low), (track(low, 0), low), (track(low + height, 0), low + height),
                     (track(low + height, thick * 0.3), low + height), (track(B, thick * 0.3), B), (d / 2, B)])
    cup = _revolve([(track(T - C, thick), T - C), (D / 2, T - C), (D / 2, T), (track(T, thick), T)])
    start, end, side = track(low, thick / 2), track(low + height, thick / 2), thick * 0.48
    axis = gp_Ax1(gp_Pnt(start, 0, low), gp_Dir(end - start, 0, height))
    section = _polygon([(start, 0, low), (start + side, 0, low), (end + side, 0, low + height), (end, 0, low + height)])
    roller = BRepPrimAPI_MakeRevol(section, axis, TAU).Shape()
    return _group(cone, cup, *_around(roller, int(TAU * middle / (thick * 1.3))))


# --- guidages et supports ---------------------------------------------------
def rail(width, height, length, pitch, end, hole, head, depth):
    """Rail profilé, trous lamés au pas donné. Gorges de roulement simplifiées."""
    w, notch = width / 2, width * 0.08
    side = [(w, 0), (w, height * 0.42), (w - notch, height * 0.5), (w - notch, height * 0.72), (w, height * 0.8), (w, height - 0.4), (w - 0.4, height)]
    shape = _extrude(_polygon([(x, 0, z) for x, z in side] + [(-x, 0, z) for x, z in reversed(side)]), length, Y)
    through, heads, y = [], [], end
    while y <= length - hole:
        through.append(_cylinder(hole, height + 2, (0, y, -1)))
        heads.append(_cylinder(head, depth + 1, (0, y, height - depth)))
        y += pitch
    return _cut(shape, _group(*through), _group(*heads))


def carriage(width, total, clearance, length, rail_width, rail_height, b, c, thread, thread_depth):
    """Patin à billes : corps, deux embouts, quatre taraudages (perçages au diamètre nominal)."""
    body, cap = length * 0.66, length * 0.17
    inner, top = rail_width / 2 + 0.4, rail_height - clearance + 0.6 + clearance

    def profile(half, start, size, height):
        points = [(-half, clearance), (-inner, clearance), (-inner, top), (inner, top), (inner, clearance), (half, clearance), (half, height), (-half, height)]
        return _extrude(_polygon([(x, start, z) for x, z in points]), size, Y)
    holes = [_cylinder(thread, thread_depth, (x * b / 2, y * c / 2, total - thread_depth)) for x in (-1, 1) for y in (-1, 1)]
    return _group(_cut(profile(width / 2, -body / 2, body, total), *holes),
                  *(profile(width / 2 - 0.4, start, cap, total - 0.4) for start in (-length / 2, body / 2)))


def shaft_support(d, h, W, L, F, G, P, B, S):
    """Support d'arbre SK : semelle W x L, axe à la hauteur h, deux trous espacés de B, bride fendue."""
    shape = _prism([(-W / 2, 0), (W / 2, 0), (W / 2, G), (P / 2, G), (P / 2, F), (-P / 2, F), (-P / 2, G), (-W / 2, G)], L)
    shape = _cut(shape, _cylinder(d, L, (0, h, 0)), _block(1, F - h, L, (0, (F + h) / 2, 0)))
    screw = min(4.0 if d <= 16 else 5.0, (F - h - d / 2) * 0.7)
    shape = _cut(shape, _cylinder(screw, P, (-P / 2, (F + h + d / 2) / 2, L / 2), X))
    return _cut(shape, *(_cylinder(S, G, (x * B / 2, 0, L / 2), Y) for x in (-1, 1)))


def shaft_flange(d, W, L, T, F, G, B, S):
    """Support d'arbre SHF : bride W x F d'épaisseur T, moyeu G fendu, deux trous espacés de B."""
    shape = _fuse(_common(_cylinder(W, T), _block(W, F, T)), _common(_cylinder(F, L), _block(G, F, L)))
    shape = _cut(shape, _cylinder(d, L), _block(1, F, L, (0, F / 2, 0)))
    return _cut(shape, *(_cylinder(S, T, (x * B / 2, 0, 0)) for x in (-1, 1)))


def screw_support(d, L, B, H, B1, H1, h, P, d2, D2, depth, C1=0, C2=0):
    """Palier BK (fixe) ou BF (libre) de vis à billes : semelle B, axe à la hauteur h, fixations espacées de P."""
    shape = _prism([(-B / 2, 0), (B / 2, 0), (B / 2, H1), (B1 / 2, H1), (B1 / 2, H), (-B1 / 2, H), (-B1 / 2, H1), (-B / 2, H1)], L)
    outer = min(B1, 2 * (H - h)) * 0.8
    shape = _cut(shape, _cylinder(outer, L, (0, h, 0)))
    for z in ((C1, C1 + C2) if C2 else (L / 2,)):
        for x in (-P / 2, P / 2):
            shape = _cut(shape, _cylinder(d2, H1, (x, 0, z), Y), _cylinder(D2, depth, (x, H1 - depth, z), Y))
    return _group(shape, _move(_ring(d, outer, 0, L * 0.9, 0.3), 0, h, L * 0.05))


def flange_support(d, D, A, B, H, F, W, hole, head, depth):
    """Palier FK à bride : bride A coupée au carré B et d'épaisseur H, corps D de longueur F, quatre trous sur le diamètre W."""
    shape = _fuse(_common(_cylinder(A, H), _block(B, B, H)), _cylinder(D, F, (0, 0, H)))
    for k in range(4):
        x, y = (W / 2 * f(math.pi / 4 + k * math.pi / 2) for f in (math.cos, math.sin))
        shape = _cut(shape, _cylinder(hole, H, (x, y, 0)), _cylinder(head, depth, (x, y, 0)))
    outer = D * 0.72
    return _group(_cut(shape, _cylinder(outer, H + F)), _ring(d, outer, 0.5, H + F - 0.5, 0.3))


def nema_motor(size, length, pilot, pilot_height, holes, hole, shaft, shaft_length):
    """Moteur pas à pas : bride carrée, centrage, quatre trous, arbre."""
    s, c, k, plate = size / 2, size * 0.04, size * 0.31, 10
    flange = _prism([(-s + c, -s), (s - c, -s), (s, -s + c), (s, s - c), (s - c, s), (-s + c, s), (-s, s - c), (-s, -s + c)], plate)
    flange = _cut(flange, *(_cylinder(hole, plate, (x * holes / 2, y * holes / 2, 0)) for x in (-1, 1) for y in (-1, 1)))
    body = _prism([(-k, -s), (k, -s), (s, -k), (s, k), (k, s), (-k, s), (-s, k), (-s, -k)], length - plate)
    return _fuse(body, _move(flange, 0, 0, length - plate), _cylinder(pilot, pilot_height, (0, 0, length)),
                 _cylinder(shaft, shaft_length, (0, 0, length)))


# --- vis à billes -----------------------------------------------------------
def ball_screw(d, length):
    c = min(1.0, d * 0.06)
    return _revolve([(0, 0), (d / 2 - c, 0), (d / 2, c), (d / 2, length - c), (d / 2 - c, length), (0, length)])


def ball_nut(d, D, A, B, L, W, H, hole):
    """Écrou SFU (DIN 69051, forme B) : corps D, bride A coupée à H, six trous sur le diamètre W."""
    shape = _cut(_fuse(_common(_cylinder(A, B), _block(A, H, B)), _cylinder(D, L)), _cylinder(d + 0.4, L))
    angles = (math.radians(a) for a in (-45, 0, 45, 135, 180, 225))
    return _cut(shape, *(_cylinder(hole, B, (W / 2 * math.cos(a), W / 2 * math.sin(a), 0)) for a in angles))


# --- visserie ---------------------------------------------------------------
def _hexagon_head(flats, height, both=False):
    """Prisme hexagonal aux angles abattus à 30 degrés."""
    e, r = flats / math.sqrt(3), flats * 0.475
    drop = (e - r) * math.tan(math.radians(30))
    low = [(0, 0), (r, 0), (e, drop)] if both else [(0, 0), (e, 0)]
    return _common(_prism(_hexagon(flats), height), _revolve([*low, (e, height - drop), (r, height), (0, height)]))


def _shank(d, length, pitch):
    c = pitch * 0.6
    return _revolve([(0, -length), (d / 2 - c, -length), (d / 2, -length + c), (d / 2, 0), (0, 0)])


def hexagon_screw(d, pitch, flats, k, length):
    return _fuse(_hexagon_head(flats, k), _shank(d, length, pitch))


def countersunk_screw(d, pitch, head, k, socket, t, length):
    """Tête fraisée à 90 degrés ; la longueur comprend la tête."""
    rim = max(0.01, k - (head - d) / 2)
    shape = _fuse(_revolve([(0, -k), (d / 2, -k), (head / 2, -rim), (head / 2, 0), (0, 0)]), _shank(d, length, pitch))
    return _cut(shape, _move(_prism(_hexagon(socket), t), 0, 0, -t))


def hexagon_nut(d, pitch, flats, m):
    inner, wide = d / 2 - pitch * 0.54, d / 2 + 0.04 * d
    c = wide - inner
    return _cut(_hexagon_head(flats, m, both=True), _revolve([(0, 0), (wide, 0), (inner, c), (inner, m - c), (wide, m), (0, m)]))


def washer(d, D, h):
    return _ring(d, D, 0, h)


def disc_spring(D, d, t, l0):
    """Rondelle Belleville : épaisseur t, hauteur libre l0."""
    return _revolve([(D / 2, 0), (D / 2, t), (d / 2, l0), (d / 2, l0 - t)])


def rivet(d, head, k, length):
    """Rivet plein à tête ronde : calotte de diamètre `head` et de hauteur k."""
    radius = (head * head / 4 + k * k) / (2 * k)
    return _fuse(_common(_sphere(radius, z=k - radius), _cylinder(head * 2, k)), _cylinder(d, length, (0, 0, -length)))


def bushing(d, D, L):
    return _ring(d, D, 0, L, min(0.3, (D - d) / 8))


# --- engrenages -------------------------------------------------------------
def _curve(points):
    array = HArray1_gp_Pnt(1, len(points))
    for index, point in enumerate(points, 1):
        array.SetValue(index, gp_Pnt(*point))
    curve = GeomAPI_Interpolate(array, False, 1e-6)
    curve.Perform()
    return BRepBuilderAPI_MakeEdge(curve.Curve()).Edge()


def _line(a, b):
    return BRepBuilderAPI_MakeEdge(gp_Pnt(*a), gp_Pnt(*b)).Edge()


def _flank(module, pitch_radius, teeth, pressure, steps):
    """Flanc en développante : [(rayon, demi-angle de la dent)], et rayon de pied (ISO 53 : saillie 1 m, creux 1,25 m)."""
    alpha = math.radians(pressure)
    base, tip, root = pitch_radius * math.cos(alpha), pitch_radius + module, pitch_radius - 1.25 * module
    involute, start = math.tan(alpha) - alpha, max(base, root)
    result = []
    for index in range(steps):
        radius = start + (tip - start) * (index / (steps - 1)) ** 1.5
        a = math.acos(min(1.0, base / radius))
        result.append((radius, math.pi / 2 / teeth + involute - (math.tan(a) - a)))
    return result, root


def _gear_face(module, teeth):
    """Denture droite exacte : flancs en courbe, têtes et pieds en arc."""
    flank, root = _flank(module, module * teeth / 2, teeth, 20, 8)
    step, undercut = TAU / teeth, flank[0][0] - root > 1e-4
    (low, wide), (tip, narrow) = flank[0], flank[-1]
    circle = {r: gp_Circ(_axis(), r) for r in (root, tip)}

    def at(radius, angle):
        return radius * math.cos(angle), radius * math.sin(angle), 0
    wire = BRepBuilderAPI_MakeWire()
    for index in range(teeth):
        middle = index * step
        if undercut:
            wire.Add(_line(at(root, middle - wide), at(low, middle - wide)))
        wire.Add(_curve([at(r, middle - a) for r, a in flank]))
        wire.Add(BRepBuilderAPI_MakeEdge(circle[tip], middle - narrow, middle + narrow).Edge())
        wire.Add(_curve([at(r, middle + a) for r, a in reversed(flank)]))
        if undercut:
            wire.Add(_line(at(low, middle + wide), at(root, middle + wide)))
        wire.Add(BRepBuilderAPI_MakeEdge(circle[root], middle + wide, middle + step - wide).Edge())
    return BRepBuilderAPI_MakeFace(wire.Wire()).Face()


def _gear_section(flank, root, teeth, z, turn=0.0, scale=1.0):
    """Section à facettes, pour un passage régulier d'une section à l'autre."""
    ends = [(root, flank[0][1])] if flank[0][0] - root > 1e-4 else []
    half = [*ends, *flank]
    contour = [(r, -a) for r, a in half] + [(r, a) for r, a in reversed(half)]
    return _closed([(r * scale * math.cos(turn + i * TAU / teeth + a), r * scale * math.sin(turn + i * TAU / teeth + a), z)
                    for i in range(teeth) for r, a in contour])


def _loft(sections, ruled: bool):
    loft = BRepOffsetAPI_ThruSections(True, ruled, 1e-5)
    loft.CheckCompatibility(False)
    for section in sections:
        loft.AddWire(section)
    loft.Build()
    return loft.Shape()


def spur_gear(module, teeth, width, bore, hub=0, hub_length=0):
    shape = _extrude(_gear_face(module, teeth), width)
    if hub:
        shape = _fuse(shape, _cylinder(hub, hub_length, (0, 0, width)))
    return _cut(shape, _cylinder(bore, width + hub_length))


def helical_gear(module, teeth, width, bore, angle):
    """Module normal donné, denture à droite ; la saillie suit le module normal, le pas le module apparent."""
    beta = math.radians(angle)
    radius = module / math.cos(beta) * teeth / 2
    flank, root = _flank(module, radius, teeth, math.degrees(math.atan(math.tan(math.radians(20)) / math.cos(beta))), 6)
    twist, sections = width * math.tan(beta) / radius, 5
    shares = [index / (sections - 1) for index in range(sections)]
    return _cut(_loft([_gear_section(flank, root, teeth, width * s, twist * s) for s in shares], False), _cylinder(bore, width))


def bevel_gear(module, teeth, mate, bore):
    """Engrenage conique droit à 90 degrés, pour une roue conjuguée de `mate` dents ; denture équivalente de Tredgold."""
    cone = math.atan2(teeth, mate)
    distance, radius = module * teeth / 2 / math.sin(cone), module * teeth / 2
    width = min(distance / 3, 10 * module)
    height, equivalent = width * math.cos(cone), radius / math.cos(cone)
    virtual, low = _flank(module, equivalent, teeth / math.cos(cone), 20, 6)
    # Le profil équivalent est ramené sur le cercle primitif réel, dans le plan du grand bout.
    flank = [(radius + (r - equivalent) * math.cos(cone), a * r / (radius + (r - equivalent) * math.cos(cone))) for r, a in virtual]
    root = radius + (low - equivalent) * math.cos(cone)
    shape = _loft([_gear_section(flank, root, teeth, 0), _gear_section(flank, root, teeth, height, scale=1 - width / distance)], True)
    back = 5 * module
    return _cut(_fuse(shape, _cylinder(root * 1.7, back, (0, 0, -back))), _cylinder(bore, height + back, (0, 0, -back)))


def worm(module, starts, pitch_diameter, length, bore):
    """Vis sans fin à filets trapézoïdaux (20 degrés, saillie 1 m, creux 1,2 m)."""
    lead, root = math.pi * module * starts, pitch_diameter / 2 - 1.2 * module
    slope, inside = math.tan(math.radians(20)), 0.05 * module
    low, high = root - inside, pitch_diameter / 2 + module
    wide, narrow = math.pi * module / 4 + (1.2 * module + inside) * slope, math.pi * module / 4 - module * slope
    turns, start = length / lead + 2, -lead
    surface = Geom_CylindricalSurface(gp_Ax3(gp_Pnt(0, 0, start), gp_Dir(*Z)), pitch_diameter / 2)
    path = BRepBuilderAPI_MakeEdge(Geom2d_Line(gp_Pnt2d(0, 0), gp_Dir2d(TAU, lead)), surface, 0, math.hypot(TAU, lead) * turns).Edge()
    BRepLib.BuildCurves3d_s(path)
    sweep = BRepOffsetAPI_MakePipeShell(BRepBuilderAPI_MakeWire(path).Wire())
    sweep.SetMode(gp_Dir(*Z))
    sweep.Add(_closed([(low, 0, start - wide), (high, 0, start - narrow), (high, 0, start + narrow), (low, 0, start + wide)]))
    sweep.Build()
    sweep.MakeSolid()
    # Noyau et filet dépassent des deux bouts, puis sont coupés ensemble : des faces confondues feraient échouer l'union.
    shape = _cylinder(2 * root, length + 4 * lead, (0, 0, -2 * lead))
    for thread in _around(sweep.Shape(), starts):
        shape = BRepAlgoAPI_Fuse(shape, thread).Shape()
    return _cut(_common(shape, _block(4 * high, 4 * high, length)), _cylinder(bore, length))


def rack(module, length, width, height):
    """Crémaillère à profil de référence ISO 53, coupée à un nombre entier de pas ; `height` : de la base à la tête des dents."""
    slope, pitch = math.tan(math.radians(20)), math.pi * module
    count, low = int(length / pitch), height - 2.25 * module
    points = [(0, 0), (count * pitch, 0), (count * pitch, low)]
    for index in reversed(range(count)):
        middle = (index + 0.5) * pitch
        wide, narrow = pitch / 4 + 1.25 * module * slope, pitch / 4 - module * slope
        points += [(middle + wide, low), (middle + narrow, height), (middle - narrow, height), (middle - wide, low)]
    return _prism([*points, (0, low)], width)


# --- poulies et courroies ---------------------------------------------------
def _tooth(profile, depth, width, angle, radius, beyond):
    """Dent de courroie ou creux de poulie, centré sur X : `depth` sous `radius`, prolongé de `beyond` au-delà."""
    a, low, high = width / 2, radius - depth, radius + beyond
    if profile == "rond":                    # fond en demi-cercle, flancs droits
        corners = [(low + a, a, 0), (high, a, 0), (high, -a, 0), (low + a, -a, 0)]
        half = gp_Circ(gp_Ax2(gp_Pnt(low + a, 0, 0), gp_Dir(*Z), gp_Dir(0, 1, 0)), a)
        wire = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(half, 0, math.pi).Edge())
        for start, end in (corners[2:][::-1], corners[2:0:-1], corners[1::-1]):
            wire.Add(_line(start, end))
        return BRepBuilderAPI_MakeFace(wire.Wire()).Face()
    wide = a + (depth + beyond) * math.tan(math.radians(angle / 2))
    return _polygon([(low, -a, 0), (low, a, 0), (high, wide, 0), (high, -wide, 0)])


def timing_pulley(pitch, offset, profile, depth, groove, angle, teeth, belt, bore, hub=0, hub_length=0, flange=1.0):
    """Poulie crantée à deux flasques. Diamètre extérieur = pas x dents / pi - 2 x `offset` ; profil du creux approché."""
    outer, width = pitch * teeth / math.pi - 2 * offset, belt + 1
    tools = _around(_extrude(_tooth(profile, depth, groove, angle, outer / 2, depth), width), teeth)
    toothed = _move(_cut(_cylinder(outer, width), _group(*tools)), 0, 0, flange)
    rim, total = outer + max(3.0, 2.2 * depth), width + 2 * flange
    shape = _fuse(toothed, _cylinder(rim, flange), _cylinder(rim, flange, (0, 0, width + flange)))
    if hub:
        shape = _fuse(shape, _cylinder(hub, hub_length, (0, 0, total)))
        middle, screw = total + hub_length / 2, 3.0 if hub < 25 else 5.0
        shape = _cut(shape, _cylinder(screw, hub, (0, 0, middle), X), _cylinder(screw, hub, (0, 0, middle), Y))
    return _cut(shape, _cylinder(bore, total + hub_length))


def timing_belt(pitch, offset, profile, depth, groove, angle, teeth, belt, thickness):
    """Courroie fermée, représentée en cercle. `thickness` : épaisseur totale, dents comprises."""
    inner = pitch * teeth / math.pi - 2 * offset
    tools = _around(_extrude(_tooth(profile, depth, groove, angle, inner / 2, 0.1), belt), teeth)
    return BRepAlgoAPI_Fuse(_ring(inner, inner + 2 * (thickness - depth), 0, belt), _group(*tools)).Shape()


def grooved_pulley(outer, grooves, step, edge, top, depth, angle, bore):
    """Poulie à gorges trapézoïdales (courroies SPZ, SPA ou striées PJ) ; `top` : largeur de gorge au diamètre extérieur."""
    width, r = 2 * edge + (grooves - 1) * step, outer / 2
    bottom = max(0.05, top - 2 * depth * math.tan(math.radians(angle / 2)))
    points = [(bore / 2, 0), (r, 0)]
    for index in range(grooves):
        z = edge + index * step
        points += [(r, z - top / 2), (r - depth, z - bottom / 2), (r - depth, z + bottom / 2), (r, z + top / 2)]
    return _revolve([*points, (r, width), (bore / 2, width)])


# --- ressorts ---------------------------------------------------------------
def _coil(wire, mean, pitch, turns, z=0.0):
    surface = Geom_CylindricalSurface(gp_Ax3(gp_Pnt(0, 0, z), gp_Dir(*Z)), mean / 2)
    line = Geom2d_Line(gp_Pnt2d(0, 0), gp_Dir2d(TAU, pitch))
    edge = BRepBuilderAPI_MakeEdge(line, surface, 0, math.hypot(TAU, pitch) * turns).Edge()
    BRepLib.BuildCurves3d_s(edge)
    return BRepOffsetAPI_MakePipe(BRepBuilderAPI_MakeWire(edge).Wire(), _disc(wire, (mean / 2, 0, z), (0, math.pi * mean, pitch))).Shape()


def _disc(diameter, origin, direction):
    circle = BRepBuilderAPI_MakeEdge(gp_Circ(_axis(origin, direction), diameter / 2)).Edge()
    return BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakeWire(circle).Wire()).Face()


def _bar(wire, start, end):
    vector = gp_Vec(gp_Pnt(*start), gp_Pnt(*end))
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*start), gp_Dir(vector)), wire / 2, vector.Magnitude()).Shape()


def compression_spring(wire, outer, length, turns):
    """Ressort à extrémités meulées ; `turns` spires sur la longueur libre."""
    pitch = length / turns
    return _common(_coil(wire, outer - wire, pitch, turns + 1, -pitch / 2), _block(outer * 2, outer * 2, length))


def extension_spring(wire, outer, turns):
    """Ressort à spires jointives et boucles. Spires écartées de 2 %, pour rester un solide valide."""
    pitch, r = wire * 1.02, (outer - wire) / 2
    parts = [_coil(wire, 2 * r, pitch, turns)]
    for z, sign in ((0.0, -1), (pitch * turns, 1)):
        centre = z + sign * r
        loop = BRepPrimAPI_MakeRevol(_disc(wire, (r, 0, centre), Z), gp_Ax1(gp_Pnt(0, 0, centre), gp_Dir(0, -sign, 0)), math.radians(260))
        parts += [_bar(wire, (r, 0, z), (r, 0, centre)), loop.Shape()]
    return _group(*parts)


def torsion_spring(wire, outer, turns, leg):
    """Ressort de torsion : spires jointives, deux branches droites tangentes."""
    pitch, r, last = wire * 1.02, (outer - wire) / 2, TAU * turns
    x, y, z = r * math.cos(last), r * math.sin(last), pitch * turns
    return _group(_coil(wire, 2 * r, pitch, turns), _bar(wire, (r, 0, 0), (r, -leg, 0)),
                  _bar(wire, (x, y, z), (x - leg * math.sin(last), y + leg * math.cos(last), z)))


# --- joints -----------------------------------------------------------------
def o_ring(d, section):
    return BRepPrimAPI_MakeTorus(_axis(), (d + section) / 2, section / 2).Shape()


def lip_seal(d, D, b):
    """Bague d'étanchéité à lèvre : enveloppe extérieure, lèvre au diamètre d."""
    a, r, wall = d / 2, D / 2, min(1.5, (D - d) / 2 * 0.22)
    middle = a + (r - a) * 0.5
    return _revolve([(a + 0.4, 0), (r - 0.4, 0), (r, 0.4), (r, b - 0.4), (r - 0.4, b), (r - wall, b), (r - wall, wall * 1.3), (middle, wall * 1.3),
                     (middle, b * 0.86), (a + 0.8, b * 0.86), (a, b * 0.62), (a + 0.8, b * 0.45), (a + 0.8, wall)])


# --- export -----------------------------------------------------------------
BUILDERS = {f.__name__: f for f in (
    ball_bearing, thrust_ball_bearing, needle_thrust_cage, needle_bearing, tapered_bearing, rail, carriage, shaft_support, shaft_flange,
    screw_support, flange_support, nema_motor, ball_screw, ball_nut, hexagon_screw, countersunk_screw, hexagon_nut, washer, disc_spring, rivet, bushing,
    spur_gear, helical_gear, bevel_gear, worm, rack, timing_pulley, timing_belt, grooved_pulley, compression_spring, extension_spring,
    torsion_spring, o_ring, lip_seal)}


def build(recipe: dict, target: Path) -> None:
    """`recipe` : {"forme": nom, "nom": nom de la pièce, cotes…}. L'en-tête du fichier dit qu'il s'agit d'un modèle généré."""
    from OCP.APIHeaderSection import APIHeaderSection_MakeHeader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TCollection import TCollection_HAsciiString as Text

    values = dict(recipe)
    builder, name = BUILDERS[values.pop("forme")], values.pop("nom")
    shape = builder(**values)
    if shape.IsNull() or not BRepCheck_Analyzer(shape).IsValid():
        raise ValueError("La géométrie calculée n'est pas valide")
    writer = STEPControl_Writer()
    Interface_Static.SetCVal_s("write.step.product.name", name)
    if writer.Transfer(shape, STEPControl_AsIs) != IFSelect_RetDone:
        raise ValueError("Export STEP impossible")
    header = APIHeaderSection_MakeHeader(writer.Model())
    header.SetName(Text(name))
    header.SetTimeStamp(Text("2026-12-13T00:00:00"))     # mêmes cotes, même fichier, même empreinte
    header.SetAuthorValue(1, Text("Fusion Component Manager"))
    header.SetDescriptionValue(1, Text("Modele genere aux cotes normalisees, pas un modele de fabricant"))
    if writer.Write(str(target)) != IFSelect_RetDone:
        raise ValueError("Écriture du STEP impossible")
    # Les compteurs d'OpenCascade dépendent de ce que le processus a exporté avant : ils sont remis à un.
    text = target.read_text("latin-1")
    text = re.sub(rf"'{re.escape(name)} \d+((?:\.\d+)*)'", rf"'{name}\1'", text)
    links = itertools.count(1)
    text = re.sub(r"(NEXT_ASSEMBLY_USAGE_OCCURRENCE\()'\d+'", lambda m: f"{m[1]}'{next(links)}'", text)
    target.write_text(text, "latin-1", newline="\n")
