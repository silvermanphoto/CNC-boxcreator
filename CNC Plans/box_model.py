"""The box as 3D parts, for the window's Wood view. Engine side: no window, no graphics.

build_model(settings) runs the same part generators the SVG files come from and turns
each part's outlines into solids:

  - A part is its outline pushed through the stock thickness. A cut that goes part-way (a
    rabbet, a pocket, an access panel's shelf) is two or more slices of the outline
    stacked through the thickness, so nothing is ever cut from a solid.
  - Every inside corner is rounded to the router bit's radius, as the machine leaves it.
    This is in the model only: the SVG output stays nominal.
    A socket's inside corners are never drawn smaller than the roundover Joel gives the
    fingers (ROUNDOVER_RADIUS), whatever the machine's bit: his decision, 2026-12-20.
    Each finger's own tip is rounded over as well, along its two sides and its inside
    edge (a Loft), so both sides of every seam of a joint are round.
  - A finger that seats in a round-bottomed socket has its two inner edges rounded over
    by hand, with a 1/8 in radius pilot roundover bit (Whiteside #1980) in a trim router
    (ROUNDOVER_RADIUS), and so has the outside face along every internal cut. Joel does
    this on every box, so it is not a setting. The roundover is never smaller than the
    socket's own corners, so mating parts never overlap; where it is larger, a crescent
    of space is left in each socket corner, as on the finished boxes.
  - Each part is placed where it sits in the glued-up box, following the recipe in
    blender_generator's create_shadowbox_assembly, with the front and back panels
    stepped half the stock into the rails and half proud of them.

Lengths are inches. The box is centered on the origin: X across the width, Y from the
front (-) to the back (+), Z up.

Three things the cut files do not say are assumed here, for the picture only:
  - a pocket is half the stock deep, a countersink a quarter (the CAM program sets these);
  - the bottom rail's motor pocket is on its outer face, the face its access panel's
    shelf is cut from;
  - the bottom lid's wiring channel points to the back of the box.
"""

import math
import re
from bisect import bisect_left, bisect_right

from box_parts import (CONFIG, ROUNDOVER_RADIUS, generate_front_bezel_parts, generate_rail_parts,
                       generate_back_panel_parts, generate_french_cleats, lid_corner_radius_in)
from sheet_layout import path_points
from utils import MARGIN_INCHES, convert_to_inches

POCKET_DEPTH_FRACTION = 0.5    # motor pockets, of the stock thickness (assumed)
CSINK_DEPTH_FRACTION = 0.25    # countersinks (assumed)
LID_OPEN_DEGREES = 30.0        # how far a hinged lid stands open in the still picture
LID_SWING_DEGREES = 90.0       # how far Play opens it
ARC_STEPS_PER_QUARTER = 5      # straight pieces in a 90 degree rounded corner
_EPS = 1e-6


def ply_count(stock_mm):
    """Plies in a Baltic birch sheet of this thickness: 6 mm has 5, 9 mm 7, 12 mm 9,
    15 mm 11, 18 mm 13 (one ply per 1.5 mm, always an odd number)."""
    return max(3, 2 * int(round(stock_mm / 3.0)) + 1)


# ==============================================================================
# 1. FLAT SHAPES: rings, rounded corners, triangles
# ==============================================================================
# A ring is a closed list of (a, b) points. The solid side of every ring is on its left:
# an outline runs counter-clockwise, a hole clockwise.

def ring_area(ring):
    """Signed area: positive when the ring runs counter-clockwise."""
    s = 0.0
    x0, y0 = ring[-1]
    for x1, y1 in ring:
        s += x0 * y1 - x1 * y0
        x0, y0 = x1, y1
    return s / 2.0


def clean_ring(points, hole=False):
    """Drop repeated and collinear points and turn the ring the right way round."""
    pts = []
    for p in points:
        p = (float(p[0]), float(p[1]))
        if not pts or abs(p[0] - pts[-1][0]) > _EPS or abs(p[1] - pts[-1][1]) > _EPS:
            pts.append(p)
    if len(pts) > 1 and abs(pts[0][0] - pts[-1][0]) < _EPS and abs(pts[0][1] - pts[-1][1]) < _EPS:
        pts.pop()
    out = []
    n = len(pts)
    for i in range(n):
        (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[(i + 1) % n]
        if abs((x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)) > 1e-9:
            out.append(pts[i])
    if len(out) >= 3 and (ring_area(out) < 0) != hole:
        out.reverse()
    return out


def rect_ring(x, y, w, h, hole=False):
    return clean_ring([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], hole)


def circle_ring(cx, cy, r, hole=True):
    """A circle as a ring. Small holes get 8 sides, larger ones more."""
    n = max(8, min(40, int(round(r * 40.0 / 4.0)) * 4))
    pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n))
           for k in range(n)]
    if hole:
        pts.reverse()
    return pts


def round_inside_corners(ring, radius, nubs=None):
    """The ring with every inside corner of the solid replaced by an arc of `radius`,
    as a round cutter leaves it. A corner between edges too short for the radius gets
    the largest arc that fits. When `nubs` is a list, the sliver of wood each arc adds
    is appended to it as (corner point, radius used, ring)."""
    n = len(ring)
    if radius <= 0 or n < 3:
        return list(ring)
    out = []
    for i in range(n):
        (x0, y0), (x1, y1), (x2, y2) = ring[i - 1], ring[i], ring[(i + 1) % n]
        l1 = math.hypot(x1 - x0, y1 - y0)
        l2 = math.hypot(x2 - x1, y2 - y1)
        d1x, d1y = (x1 - x0) / l1, (y1 - y0) / l1
        d2x, d2y = (x2 - x1) / l2, (y2 - y1) / l2
        cross = d1x * d2y - d1y * d2x
        if cross > -0.5:                    # an outside corner, or one already nearly straight
            out.append((x1, y1))
            continue
        phi = math.atan2(-cross, d1x * d2x + d1y * d2y)   # how far the outline turns
        tan_half = math.tan(phi / 2.0)
        t = min(radius * tan_half, l1 / 2.0, l2 / 2.0)
        rr = t / tan_half
        ax, ay = x1 - d1x * t, y1 - d1y * t
        bx, by = x1 + d2x * t, y1 + d2y * t
        cx, cy = ax + d1y * rr, ay - d1x * rr
        a0 = math.atan2(ay - cy, ax - cx)
        steps = max(2, int(math.ceil(ARC_STEPS_PER_QUARTER * phi / (math.pi / 2.0))))
        arc = [(ax, ay)]
        for k in range(1, steps):
            a = a0 - phi * k / steps
            arc.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        arc.append((bx, by))
        out.extend(arc)
        if nubs is not None:
            nubs.append(((x1, y1), rr, [(x1, y1)] + arc))
    return out


def _stitch(bottom, top, ya, yb, out):
    """Triangles filling the band between two rows of points, each sorted by x."""
    i = j = 0
    m, n = len(bottom) - 1, len(top) - 1
    while i < m or j < n:
        if j >= n or (i < m and bottom[i + 1] <= top[j + 1]):
            out.append((bottom[i], ya, bottom[i + 1], ya, top[j], yb))
            i += 1
        else:
            out.append((top[j], yb, top[j + 1], yb, bottom[i], ya))
            j += 1


def triangulate(rings):
    """Triangles covering the area enclosed by an outline and its holes.

    Returns (triangles, rings): each triangle is (ax, ay, bx, by, cx, cy), and the rings
    come back with a point added wherever a triangle corner lands on an edge, so walls
    built from them meet the triangles corner to corner.

    The shape is cut into bands at every point's height (or every point's x, whichever
    gives fewer bands). Inside a band the edges crossing it pair up, left then right, and
    each pair bounds one four-sided piece, which is stitched into triangles."""
    snapped = [[(round(x, 7), round(y, 7)) for x, y in ring] for ring in rings]
    xs = {p[0] for ring in snapped for p in ring}
    ys = {p[1] for ring in snapped for p in ring}
    swap = len(xs) < len(ys)
    if swap:
        snapped = [[(y, x) for x, y in ring] for ring in snapped]
        ys = xs
    levels = sorted(ys)
    index = {y: i for i, y in enumerate(levels)}
    bands = [[] for _ in range(len(levels) - 1)]
    on_level = [set() for _ in levels]
    refined = []
    for ring in snapped:
        new_ring = []
        n = len(ring)
        for i in range(n):
            (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % n]
            new_ring.append((x0, y0))
            i0, i1 = index[y0], index[y1]
            on_level[i0].add(x0)
            if i0 == i1:
                continue
            step = 1 if i1 > i0 else -1
            prev_x = x0
            for k in range(i0 + step, i1 + step, step):
                if k == i1:
                    x = x1
                else:
                    x = round(x0 + (x1 - x0) * (levels[k] - y0) / (y1 - y0), 9)
                    new_ring.append((x, levels[k]))
                    on_level[k].add(x)
                if step > 0:
                    bands[k - 1].append((prev_x, x))
                else:
                    bands[k].append((x, prev_x))
                prev_x = x
        refined.append(new_ring)

    tris = []
    level_xs = [sorted(s) for s in on_level]
    for k, edges in enumerate(bands):
        edges.sort(key=lambda e: e[0] + e[1])
        ya, yb = levels[k], levels[k + 1]
        row_a, row_b = level_xs[k], level_xs[k + 1]
        for m in range(0, len(edges) - 1, 2):
            (la, lb), (ra, rb) = edges[m], edges[m + 1]
            bottom = row_a[bisect_left(row_a, la):bisect_right(row_a, ra)] if ra > la else [la]
            top = row_b[bisect_left(row_b, lb):bisect_right(row_b, rb)] if rb > lb else [lb]
            _stitch(bottom, top, ya, yb, tris)
    if swap:
        tris = [(t[1], t[0], t[3], t[2], t[5], t[4]) for t in tris]
        refined = [[(y, x) for x, y in ring] for ring in refined]
    return tris, refined


def triangles_area(tris):
    return sum(abs((t[2] - t[0]) * (t[5] - t[1]) - (t[4] - t[0]) * (t[3] - t[1])) for t in tris) / 2.0


def point_in_ring(x, y, ring):
    inside = False
    x0, y0 = ring[-1]
    for x1, y1 in ring:
        if (y0 > y) != (y1 > y) and x < x0 + (x1 - x0) * (y - y0) / (y1 - y0):
            inside = not inside
        x0, y0 = x1, y1
    return inside


# ==============================================================================
# 2. SOLIDS AND PARTS
# ==============================================================================

# How a solid's own (a, b, c) axes map to its part's (x, y, z): columns of a 3x3.
SHEET = ((1, 0, 0), (0, 1, 0), (0, 0, 1))       # a flat shape in the sheet, pushed through the thickness
ACROSS = ((0, 1, 0), (0, 0, 1), (1, 0, 0))      # a cross-section, pushed along the part's x
ALONG = ((0, 0, 1), (1, 0, 0), (0, 1, 0))       # a profile (through the stock, along x), pushed along the part's y


class Solid:
    """A flat shape (an outline and its holes) pushed from c0 to c1 along its third axis."""
    __slots__ = ("rings", "c0", "c1", "axes", "tris", "overlaid", "turns_about")

    def __init__(self, rings, c0, c1, axes=SHEET, overlaid=False, turns_about=None, cut=None):
        # `cut` is the shape already cut into triangles, as triangulate returns it.
        self.tris, self.rings = cut if cut is not None else triangulate(rings)
        self.c0, self.c1, self.axes = c0, c1, axes
        self.overlaid = overlaid    # laid over another solid of the same part, to shape a corner: not counted as wood
        # One flat-sided piece of a shape turned about an upright line at this value of
        # the solid's first axis: its walls are shaded as the turned shape would be.
        self.turns_about = turns_about

    def volume(self):
        return 0.0 if self.overlaid else triangles_area(self.tris) * (self.c1 - self.c0)


class Loft:
    """A finger's tip, whose edges are rounded in two directions at once, so no flat
    shape pushed along one axis can make it. It is a row of sections across the finger
    (y and z in the part), every one with the same number of points, set at the x
    values in `xs` from the end of the finger's straight run (`xs[0]`) to its tip, where
    a flat cap closes it. `shape(d)` gives the section where the roundover has taken
    `d` off, and `radius` is the roundover's."""
    __slots__ = ("xs", "sections", "radius", "shape")

    def __init__(self, xs, sections, radius, shape):
        self.xs, self.sections, self.radius, self.shape = xs, sections, radius, shape

    def volume(self):
        areas = [abs(ring_area(ring)) for ring in self.sections]
        return sum((a + b) / 2.0 * abs(x1 - x0) for a, b, x0, x1 in zip(areas, areas[1:], self.xs, self.xs[1:]))

    def contains(self, x, y, z):
        along = (x - self.xs[0]) / (self.xs[-1] - self.xs[0]) * self.radius       # how far past the straight run
        if not 0.0 <= along <= self.radius:
            return False
        taken = self.radius - math.sqrt(max(0.0, self.radius ** 2 - along ** 2))
        return point_in_ring(y, z, clean_ring(self.shape(taken)))


class Part:
    """One piece of plywood in the part's own coordinates (x and y in the sheet as the
    SVG draws it, z through the thickness from 0 to `thickness`) and where it sits in
    the box: a point `origin` and the box directions of the part's x, y and z."""

    def __init__(self, name, thickness, grain, origin, ex, ey, ez):
        self.name = name
        self.thickness = thickness
        self.grain = grain          # 0: the wood's face grain runs along the part's x; 1: along y
        self.origin, self.ex, self.ey, self.ez = origin, ex, ey, ez
        self.solids = []
        self.lofts = []             # finger tips: see Loft
        self.nominal = None         # the outline as the SVG file draws it, before rounding

    def to_box(self, x, y, z):
        o, ex, ey, ez = self.origin, self.ex, self.ey, self.ez
        return (o[0] + x * ex[0] + y * ey[0] + z * ez[0],
                o[1] + x * ex[1] + y * ey[1] + z * ez[1],
                o[2] + x * ex[2] + y * ey[2] + z * ez[2])

    def local_corners(self):
        """Corner points of every solid's bounding box, in the part's coordinates."""
        for s in self.solids:
            pts = [p for ring in s.rings for p in ring]
            a0, a1 = min(p[0] for p in pts), max(p[0] for p in pts)
            b0, b1 = min(p[1] for p in pts), max(p[1] for p in pts)
            ax = s.axes
            for a in (a0, a1):
                for b in (b0, b1):
                    for c in (s.c0, s.c1):
                        yield (a * ax[0][0] + b * ax[1][0] + c * ax[2][0],
                               a * ax[0][1] + b * ax[1][1] + c * ax[2][1],
                               a * ax[0][2] + b * ax[1][2] + c * ax[2][2])
        for loft in self.lofts:
            ring = loft.sections[0]
            for x in (loft.xs[0], loft.xs[-1]):
                for y in (min(p[0] for p in ring), max(p[0] for p in ring)):
                    for z in (min(p[1] for p in ring), max(p[1] for p in ring)):
                        yield (x, y, z)

    def bounds(self):
        """((min x, y, z), (max x, y, z)) in the box."""
        pts = [self.to_box(*p) for p in self.local_corners()]
        return (tuple(min(p[i] for p in pts) for i in range(3)),
                tuple(max(p[i] for p in pts) for i in range(3)))

    def z_range(self):
        zs = [p[2] for p in self.local_corners()]
        return min(zs), max(zs)

    def volume(self):
        return sum(s.volume() for s in self.solids) + sum(loft.volume() for loft in self.lofts)

    def contains(self, x, y, z):
        """Whether a point of the box lies inside this part's wood."""
        o = self.origin
        d = (x - o[0], y - o[1], z - o[2])
        local = [d[0] * e[0] + d[1] * e[1] + d[2] * e[2] for e in (self.ex, self.ey, self.ez)]
        for s in self.solids:
            a, b, c = (local[0] * ax[0] + local[1] * ax[1] + local[2] * ax[2] for ax in s.axes)
            if s.c0 <= c <= s.c1 and point_in_ring(a, b, s.rings[0]) \
                    and not any(point_in_ring(a, b, hole) for hole in s.rings[1:]):
                return True
        return any(loft.contains(*local) for loft in self.lofts)


class Swing:
    """Parts that turn together about one line, such as a hinged lid or one tilt-out bin:
    the names of the parts, a point on the line and its unit direction, the angle from shut
    to open (signed, as _swing takes it) and how much of it the model shows them open, 0 to 1."""
    __slots__ = ("names", "pivot", "axis", "degrees", "shown")

    def __init__(self, names, pivot, axis, degrees, shown):
        self.names, self.pivot, self.axis = frozenset(names), pivot, axis
        self.degrees, self.shown = degrees, shown


class Model:
    """The assembled box: its parts, the stock and the settings' outer sizes (inches), and
    what of it moves, in the order in which Play opens it."""

    def __init__(self, parts, stock, plies, width, height, depth, swings=()):
        self.parts = parts
        self.swings = list(swings)
        self.stock = stock
        self.plies = plies
        self.width, self.height, self.depth = width, height, depth

    def part(self, name):
        for p in self.parts:
            if p.name == name:
                return p
        return None

    def bounds(self, names=None):
        boxes = [p.bounds() for p in self.parts if names is None or p.name in names]
        return (tuple(min(b[0][i] for b in boxes) for i in range(3)),
                tuple(max(b[1][i] for b in boxes) for i in range(3)))

    def mesh(self):
        """Every surface as triangles: a numpy float32 array with one row per triangle
        corner holding its position in the box (3), the surface direction there (3),
        its position in the part (3), the direction in the part (3), the part's grain
        axis (1) and a number that differs from part to part (1)."""
        return _mesh(self)


def sliced(part, outline, cuts, radius, steps=None):
    """Add to `part` its outline pushed through the thickness, less its cuts.

    `outline` is a counter-clockwise ring. `steps`, when given, replaces it with a list
    of (ring, z0, z1): a stepped part whose outline differs through the thickness.
    `cuts` is a list of (ring, z0, z1, polygonal): each removes its ring's area between
    those heights; a polygonal cut has its corners rounded, a circle is left alone."""
    T = part.thickness
    layers = steps if steps is not None else [(outline, 0.0, T)]
    breaks = sorted({0.0, T} | {z for _, z0, z1 in layers for z in (z0, z1)}
                    | {z for _, z0, z1, _ in cuts for z in (z0, z1)})
    rounded_cuts = []
    for ring, z0, z1, polygonal in cuts:
        ring = clean_ring(ring, hole=True) if polygonal else ring
        if polygonal:
            ring = round_inside_corners(ring, radius)
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        rounded_cuts.append((ring, z0, z1, (min(xs), min(ys), max(xs), max(ys))))
    rounded_cuts.sort(key=lambda c: -(c[3][2] - c[3][0]) * (c[3][3] - c[3][1]))
    for za, zb in zip(breaks, breaks[1:]):
        if zb - za < 1e-9:
            continue
        mid = (za + zb) / 2.0
        for ring, z0, z1 in layers:
            if not (z0 < mid < z1):
                continue
            outer = round_inside_corners(clean_ring(ring), radius)
            oxs = [p[0] for p in outer]
            oys = [p[1] for p in outer]
            kept = []
            for hole, c0, c1, box in rounded_cuts:
                if not (c0 < mid < c1):
                    continue
                cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
                if not (min(oxs) < cx < max(oxs) and min(oys) < cy < max(oys)):
                    continue        # a hole beside this step of a stepped part
                if any(k[0] < cx < k[2] and k[1] < cy < k[3] for _, k in kept):
                    continue        # already inside a larger cut at this height
                kept.append((hole, box))
            part.solids.append(Solid([outer] + [h for h, _ in kept], za, zb))


# ==============================================================================
# 3. READING THE PART FILES
# ==============================================================================

_NUM = r'(-?\d+\.?\d*)'


def _paths(svg):
    return [path_points(d) for d in re.findall(r'<path d="([^"]*)"', svg)]


def _rects(svg):
    return [tuple(float(v) for v in m) for m in re.findall(
        r'<rect x="' + _NUM + r'" y="' + _NUM + r'" width="' + _NUM + r'" height="' + _NUM + '"', svg)]


def _circles(svg):
    return [tuple(float(v) for v in m) for m in re.findall(
        r'<circle cx="' + _NUM + r'" cy="' + _NUM + r'" r="' + _NUM + '"', svg)]


def _file(files, stem):
    """The text of the one file whose name starts with `stem`, or '' when the part has
    no such cut."""
    for name, text in files.items():
        if name.startswith(stem + "."):
            return text
    return ""


def _shift(points, dx, dy):
    return [(x - dx, y - dy) for x, y in points]


def _origin_of(points):
    return min(p[0] for p in points), min(p[1] for p in points)


# ==============================================================================
# 4. THE PARTS
# ==============================================================================

def _panel_plug(part, plug, window, radius, z0, z1):
    """The half of a stepped panel that drops inside the rails: the plug rectangle less
    the window. A window as wide or as tall as the plug leaves two strips, or nothing."""
    px, py, pw, ph = plug
    if pw <= _EPS or ph <= _EPS:
        return
    if window is None:
        part.solids.append(Solid([rect_ring(px, py, pw, ph)], z0, z1))
        return
    wx, wy, ww, wh = window
    wider = wx <= px + _EPS and wx + ww >= px + pw - _EPS
    taller = wy <= py + _EPS and wy + wh >= py + ph - _EPS
    if wider and taller:
        return
    if wider:
        for y0, y1 in ((py, wy), (wy + wh, py + ph)):
            part.solids.append(Solid([rect_ring(px, y0, pw, y1 - y0)], z0, z1))
    elif taller:
        for x0, x1 in ((px, wx), (wx + ww, px + pw)):
            part.solids.append(Solid([rect_ring(x0, py, x1 - x0, ph)], z0, z1))
    else:
        hole = round_inside_corners(rect_ring(wx, wy, ww, wh, hole=True), radius)
        part.solids.append(Solid([rect_ring(px, py, pw, ph), hole], z0, z1))


def _rail(part, outline, lo, hi, cuts, radius, clear_sockets=False, under=()):
    """A rail: its body between x = lo and x = hi, plus every finger beyond them.

    The outline's inside corners are rounded where a finger meets the body. Each finger
    is a solid of its own, pushed along the rail's length, so that its two inner edges
    can be rounded over to seat in the mating part's round-bottomed socket: by
    ROUNDOVER_RADIUS, or by the socket's corner radius where a large bit makes that the
    greater, and by no more than the stock or the finger's width has room for. An end
    finger's free edge, which no socket touches, stays square.

    As cut, the rounded corner at a finger's root and the rounded corner of the socket
    that finger sits in both reach into the glue gap beside the finger, and meet there.
    `clear_sockets` (the top and bottom rails) stops this rail's root corners one radius
    short of its inside face, which leaves that spot to the side rail.

    `under` lists pockets in the inside face as (x0, y0, x1, y1, depth), all of one
    depth. Unlike a cut in `cuts`, one may run out through an end of the body, under
    the rounded strip there, and the strip keeps its roundover (the bench's sides,
    whose rail pocket starts at the foot of the sockets)."""
    T = part.thickness
    ring = clean_ring(outline)
    part.nominal = ring
    # The files round to four decimals: take the body's two ends from the outline itself.
    lo = min((p[0] for p in ring), key=lambda x: abs(x - lo))
    hi = min((p[0] for p in ring), key=lambda x: abs(x - hi))
    nubs = []
    # Joel wants each socket's inside corners at the roundover's radius, so the rounded
    # finger fills them, even where the machine's bit would leave them smaller.
    round_inside_corners(ring, max(radius, min(ROUNDOVER_RADIUS, T)), nubs)
    corner_radius = {(round(c[0], 5), round(c[1], 5)): rr for c, rr, _ in nubs}

    n = len(ring)
    beyond = [(-1 if p[0] < lo - _EPS else 1 if p[0] > hi + _EPS else 0) for p in ring]
    # Walk the outline once. Points past an end belong to a finger; the body keeps the
    # rest, with each finger replaced by the stretch of the end line it stands on.
    start = next(i for i in range(n) if beyond[i] == 0)
    body, fingers = [], []
    i = 0
    while i < n:
        k = (start + i) % n
        if beyond[k] == 0:
            body.append(ring[k])
            i += 1
            continue
        run = []
        while i < n and beyond[(start + i) % n] == beyond[k]:
            run.append(ring[(start + i) % n])
            i += 1
        edge = lo if beyond[k] < 0 else hi
        xs = [p[0] for p in run] + [edge]
        ys = [p[1] for p in run]
        fingers.append((min(xs), max(xs), min(ys), max(ys), edge))
        body.extend([(edge, run[0][1]), (edge, run[-1][1])])

    # Each finger's corners: (inside face at y0, at y1), (outside face at y0, at y1).
    shaped = []
    for x0, x1, y0, y1, edge in fingers:
        seats = [corner_radius.get((round(edge, 5), round(y, 5)), 0.0) for y in (y0, y1)]
        sides = max(1, sum(1 for r in seats if r > 0))
        room = min(T, (y1 - y0) / sides)
        inner = [min(max(ROUNDOVER_RADIUS, r), room) if r > 0 else 0.0 for r in seats]
        face = [min(ROUNDOVER_RADIUS, (y1 - y0) / sides, max(0.0, T - i)) if r > 0 else 0.0
                for r, i in zip(seats, inner)]
        shaped.append((x0, x1, y0, y1, edge, inner, face))

    # The outside face is rounded over along every internal cut: down each finger's
    # side, across the foot of the gap and up the next finger. The strip of the body
    # one radius deep at each end is rebuilt for that from pieces; each finger's
    # edge at the box's corner stays square. An end is left plain when a cut reaches into
    # that strip or its body is not a plain rectangle.
    body = clean_ring(body)
    ys = [p[1] for p in body]
    y_min, y_max = min(ys), max(ys)
    plain = len(body) == 4
    back = {}
    for edge in (lo, hi):
        deep = max([f for *_, e, _, face in shaped if e == edge for f in face], default=0.0)
        inward = 1.0 if edge == lo else -1.0
        limit = edge + inward * deep
        clear = all((p[0] - limit) * inward >= -_EPS for ring, *_ in cuts for p in ring)
        back[edge] = deep if plain and deep > _EPS and clear else 0.0
    face_at = {}
    for x0, x1, y0, y1, edge, inner, face in shaped:
        if back[edge] <= 0:
            face[0] = face[1] = 0.0
        face_at[(round(edge, 5), round(y0, 5))] = face[0]
        face_at[(round(edge, 5), round(y1, 5))] = face[1]
    body = [((lo + back[lo]) if abs(p[0] - lo) < _EPS else (hi - back[hi]) if abs(p[0] - hi) < _EPS else p[0], p[1])
            for p in body]

    body = clean_ring(body)
    bx0, bx1 = min(p[0] for p in body), max(p[0] for p in body)
    under_cuts, low_end, high_end = [], [], []
    for ux0, uy0, ux1, uy1, depth in under:
        if ux0 > bx0 + _EPS and ux1 < bx1 - _EPS:
            under_cuts.append((rect_ring(ux0, uy0, ux1 - ux0, uy1 - uy0, hole=True), 0.0, depth, True))
        elif ux0 <= bx0 + _EPS:
            low_end.append((uy0, uy1, ux1))
        else:
            high_end.append((uy0, uy1, ux0))
    if low_end or high_end:
        # Below the pockets' depth the body has a notch where each runs out through an end.
        notched = [(bx0, y_min), (bx1, y_min)]
        for uy0, uy1, ux0 in sorted(high_end):
            notched += [(bx1, uy0), (ux0, uy0), (ux0, uy1), (bx1, uy1)]
        notched += [(bx1, y_max), (bx0, y_max)]
        for uy0, uy1, ux1 in sorted(low_end, reverse=True):
            notched += [(bx0, uy1), (ux1, uy1), (ux1, uy0), (bx0, uy0)]
        depth = under[0][4]
        sliced(part, None, cuts + under_cuts, radius,
               steps=[(clean_ring(notched), 0.0, depth), (body, depth, T)])
    else:
        sliced(part, body, cuts + under_cuts, radius)
    strip = []          # the pieces the rounded strip at each end is rebuilt from
    foot_at = {}        # the roundover across the foot of the gap beside each finger root
    for edge in (lo, hi):
        row = sorted((y0, y1, face) for _, _, y0, y1, e, _, face in shaped if e == edge)
        for (_, ya, fa), (yb, _, fb) in zip(row, row[1:]):
            foot_at[(round(edge, 5), round(ya, 5))] = foot_at[(round(edge, 5), round(yb, 5))] = max(fa[1], fb[0])
        if row and back[edge] > 0:      # a gap that runs out to the rail's own edge has a finger on one side only
            if row[0][0] > y_min + _EPS:
                foot_at[(round(edge, 5), round(row[0][0], 5))] = row[0][2][0]
            if row[-1][1] < y_max - _EPS:
                foot_at[(round(edge, 5), round(row[-1][1], 5))] = row[-1][2][1]
    for corner, rr, nub in nubs:
        key = (round(corner[0], 5), round(corner[1], 5))
        f = face_at.get(key, 0.0)
        top = T - f
        low = rr if clear_sockets else 0.0
        if top > low + _EPS:
            part.solids.append(Solid([clean_ring(nub)], low, top))
        # Above the nub the roundover bit's pilot follows the rounded corner, so the
        # rounded face edge turns the corner with it instead of meeting in a miter.
        if f > _EPS and abs(foot_at.get(key, 0.0) - f) < _EPS and len(nub) > 3:
            middle = nub[len(nub) // 2]
            _corner_sweep(part, corner, (1.0 if middle[0] > corner[0] else -1.0),
                          (1.0 if middle[1] > corner[1] else -1.0), rr, f, T)
    for x0, x1, y0, y1, edge, inner, face in shaped:
        # The tip's own edges are rounded over where they meet the socket: the edge on
        # each side that seats and the edge on the inside face. The edge on the outside
        # face is the box's corner edge and stays square.
        sides = max(1, sum(1 for r in inner if r > 0))
        tip_r = min(ROUNDOVER_RADIUS, T / 2.0, (y1 - y0) / sides / 2.0, (x1 - x0) / 2.0)
        run = (x0 + tip_r, x1) if edge == lo else (x0, x1 - tip_r)
        part.solids.append(Solid([_finger_section(y0, y1, T, inner[0], inner[1], face[0], face[1])], run[0], run[1], ACROSS))
        if tip_r > _EPS:
            start, out = (run[0], -1.0) if edge == lo else (run[1], 1.0)
            shape = _tip_shape(y0, y1, T, tuple(inner), tuple(face))
            turns = [math.radians(90.0 * k / ARC_STEPS_PER_QUARTER) for k in range(ARC_STEPS_PER_QUARTER + 1)]
            part.lofts.append(Loft([start + out * tip_r * math.sin(a) for a in turns],
                                   [shape(tip_r * (1.0 - math.cos(a))) for a in turns], tip_r, shape))
        if back[edge] > 0:      # the finger's rounded face edges run back to where the body now ends
            a, b = (edge, edge + back[edge]) if edge == lo else (edge - back[edge], edge)
            strip.append(Solid([_finger_section(y0, y1, T, 0.0, 0.0, face[0], face[1])], a, b, ACROSS))
    for edge in (lo, hi):
        deep = back[edge]
        if deep <= 0:
            continue
        a, b = (edge, edge + deep) if edge == lo else (edge - deep, edge)
        row = sorted((y0, y1, face) for _, _, y0, y1, e, _, face in shaped if e == edge)
        gaps = [(y_min, row[0][0], 0.0, row[0][2][0])] if row and row[0][0] > y_min + _EPS else []
        gaps += [(p[1], q[0], p[2][1], q[2][0]) for p, q in zip(row, row[1:])]
        gaps += [(row[-1][1], y_max, row[-1][2][1], 0.0)] if row and row[-1][1] < y_max - _EPS else []
        for ya, yb, fa, fb in gaps:
            if yb - ya <= _EPS:
                continue
            f = max(fa, fb)
            foot = _foot_section(a, b, edge, T, f)
            strip.append(Solid([foot], ya, yb, ALONG))
            # Past each end of the gap the foot's curve runs on under the finger's own,
            # so the two meet in a miter at the socket's corner.
            if fa > _EPS:
                strip.append(Solid([foot], ya - fa, ya, ALONG, overlaid=True))
            if fb > _EPS:
                strip.append(Solid([foot], yb, yb + fb, ALONG, overlaid=True))
    part.solids.extend(_less_pockets(strip, under))


def _clip(ring, axis, bound, keep_above):
    """The part of a convex ring where its coordinate `axis` is at least `bound`
    (`keep_above`) or at most `bound`; empty when nothing is left."""
    out = []
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        dp, dq = p[axis] - bound, q[axis] - bound
        if not keep_above:
            dp, dq = -dp, -dq
        if dp >= 0:
            out.append(p)
        if (dp > 0 > dq) or (dp < 0 < dq):
            t = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    out = clean_ring(out) if len(out) >= 3 else []
    return out if len(out) >= 3 and abs(ring_area(out)) > 1e-9 else []


def _less_pockets(solids, under):
    """A rail's strip pieces with each pocket in the inside face taken out of them. A
    pocket that reaches a piece is taken to cross it from end to end along the rail."""
    for ux0, uy0, ux1, uy1, depth in under:
        out = []
        for s in solids:
            ring = s.rings[0]
            if s.axes is ACROSS:                # section (y, z), pushed along x
                xa, xb, ya, yb = s.c0, s.c1, min(p[0] for p in ring), max(p[0] for p in ring)
            else:                               # ALONG: profile (z, x), pushed along y
                xa, xb, ya, yb = min(p[1] for p in ring), max(p[1] for p in ring), s.c0, s.c1
            if ux1 <= xa + _EPS or ux0 >= xb - _EPS or uy1 <= ya + _EPS or uy0 >= yb - _EPS:
                out.append(s)
                continue
            if s.axes is ACROSS:
                middle = _clip(_clip(_clip(ring, 0, uy0, True), 0, uy1, False), 1, depth, True)
                for piece in (_clip(ring, 0, uy0, False), middle, _clip(ring, 0, uy1, True)):
                    if piece:
                        out.append(Solid([piece], s.c0, s.c1, ACROSS, overlaid=s.overlaid))
            else:
                above = _clip(ring, 0, depth, True)
                for c0, c1, piece in ((s.c0, min(s.c1, uy0), ring), (max(s.c0, uy0), min(s.c1, uy1), above),
                                      (max(s.c0, uy1), s.c1, ring)):
                    if c1 - c0 > _EPS and piece:
                        out.append(Solid([piece], c0, c1, ALONG, overlaid=s.overlaid))
        solids = out
    return solids


def _corner_sweep(part, corner, u, v, rr, f, T):
    """The rounded face edge carried round a socket's inside corner. The corner's arc,
    of radius rr, has its center rr from both walls: u and v are the directions from
    the corner to that center along the part's x and y. At the face the cut is f wider,
    so the arc there has radius rr + f about the same center. The curve between is a
    quarter-round turned about that center, built from flat-sided pieces a fifth of a
    quarter turn apart, each a quarter disc pushed along the tangent and shaded as the
    turned shape. Behind them a block fills the corner out to the two walls. All of it
    lies over the foot and finger pieces."""
    cx, cy = corner[0] + u * rr, corner[1] + v * rr
    outer = rr + f
    # Every piece has the same section, a quarter disc: cut it into triangles once.
    section = [(0.0, T - f)]
    _arc(0.0, T - f, f, 90.0, section)                             # from the face round to the nub's wall
    tris, rings = triangulate([clean_ring(section)])
    step = 90.0 / ARC_STEPS_PER_QUARTER
    half = math.radians(step / 2.0)
    reach = outer * math.tan(half)
    for k in range(ARC_STEPS_PER_QUARTER):
        a = math.radians(step * (k + 0.5))
        out_dir = (-u * math.cos(a), -v * math.sin(a), 0.0)        # from the center toward the wood
        tangent = (out_dir[1], -out_dir[0], 0.0)
        a0 = cx * out_dir[0] + cy * out_dir[1]
        c0 = cx * tangent[0] + cy * tangent[1]
        at = a0 + outer
        cut = ([(t[0] + at, t[1], t[2] + at, t[3], t[4] + at, t[5]) for t in tris],
               [[(a + at, b) for a, b in ring] for ring in rings])
        part.solids.append(Solid(None, c0 - reach, c0 + reach, (out_dir, (0.0, 0.0, 1.0), tangent),
                                 overlaid=True, turns_about=a0, cut=cut))
    # The block's curved side follows the same flat sides: the two walls, then one for each piece.
    block = [(corner[0] - u * f, corner[1] - v * f), (corner[0] - u * f, cy)]
    turns = [step / 4.0] + [step * k for k in range(1, ARC_STEPS_PER_QUARTER)] + [90.0 - step / 4.0]
    for k, degrees in enumerate(turns):
        a = math.radians(degrees)
        far = outer / math.cos(half / 2.0 if k in (0, len(turns) - 1) else half)
        block.append((cx - u * far * math.cos(a), cy - v * far * math.sin(a)))
    block.append((cx, corner[1] - v * f))
    part.solids.append(Solid([clean_ring(block)], T - f, T, overlaid=True))


def _arc(cx, cy, r, a_from, pts):
    for k in range(ARC_STEPS_PER_QUARTER + 1):
        a = math.radians(a_from + 90.0 * k / ARC_STEPS_PER_QUARTER)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))


def _finger_section(y0, y1, T, r0, r1, f0=0.0, f1=0.0):
    """A finger seen end on: across its width (a) and through the stock (b). The two
    corners on the box's inside face (b = 0) are rounded to r0 and r1, the two on its
    outside face (b = T) to f0 and f1; a radius of zero leaves the corner square."""
    pts = []
    for square, cx, cy, r, a_from in (((y1, 0.0), y1 - r1, r1, r1, -90.0), ((y1, T), y1 - f1, T - f1, f1, 0.0),
                                      ((y0, T), y0 + f0, T - f0, f0, 90.0), ((y0, 0.0), y0 + r0, r0, r0, 180.0)):
        if r <= _EPS:
            pts.append(square)
        else:
            _arc(cx, cy, r, a_from, pts)
    return clean_ring(pts)


def _tip_shape(y0, y1, T, inner, face):
    """A finger's section near its tip as a function of `d`, what the roundover on the
    tip's edges has taken off there: off each side that seats in a socket and off the
    inside face, never off the outside face. Every section has the same number of
    points, a square corner counting as an arc of no radius."""
    def shape(d):
        ya = y0 + (d if inner[0] > 0 else 0.0)
        yb = y1 - (d if inner[1] > 0 else 0.0)
        r0, r1 = max(inner[0] - d, 0.0), max(inner[1] - d, 0.0)
        pts = []
        _arc(yb - r1, d + r1, r1, -90.0, pts)
        # On the outside face the roundover along the finger's length stays where it is:
        # the side, moved in by d, cuts its arc short, so the two roundovers do not add
        # up and the box's corner edge keeps as much of its square edge as it can.
        for side, f, edge, sign in ((yb, face[1], y1, -1.0), (ya, face[0], y0, 1.0)):
            taken = abs(side - edge)
            if f <= _EPS or taken >= f - _EPS:
                corner = [(side, T)] * (ARC_STEPS_PER_QUARTER + 1)
            else:
                start = math.acos(1.0 - taken / f)        # where the moved side meets the arc
                corner = []
                for k in range(ARC_STEPS_PER_QUARTER + 1):
                    a = start + (math.pi / 2.0 - start) * k / ARC_STEPS_PER_QUARTER
                    corner.append((edge + sign * (f - f * math.cos(a)), T - f + f * math.sin(a)))
            pts.extend(corner if sign < 0 else corner[::-1])
        _arc(ya + r0, d + r0, r0, 180.0, pts)
        return pts
    return shape


def _foot_section(x_from, x_to, edge, T, f):
    """The strip of a rail's body at the foot of a gap, seen along the rail's width:
    through the stock (a) and along the rail (b), with the corner where the outside
    face meets the cut (a = T, b = edge) rounded to f."""
    if f <= _EPS:
        return clean_ring([(0.0, x_from), (T, x_from), (T, x_to), (0.0, x_to)])
    pts = []
    if edge == x_to:        # the cut is at the far end of the strip
        pts += [(0.0, x_to), (0.0, x_from), (T, x_from)]
        _arc(T - f, x_to - f, f, 0.0, pts)          # from (T, x_to - f) round to (T - f, x_to)
    else:
        pts += [(T, x_to), (0.0, x_to), (0.0, x_from)]
        pts.append((T - f, x_from))
        arc = []
        _arc(T - f, x_from + f, f, -90.0, arc)      # from (T - f, x_from) round to (T, x_from + f)
        pts += arc[1:]
    return clean_ring(pts)


def _lid_boxes(lid_svg):
    """(x, y, w, h) of a lid's outline and of its plug, the first two paths of its file."""
    boxes = []
    for pts in _paths(lid_svg)[:2]:
        x0, y0 = _origin_of(pts)
        boxes.append((x0, y0, max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0))
    return boxes


def _lid(name, thickness, outer, plug, cuts, radius, grain, origin, ex, ey, ez):
    """An access panel's lid: a lip plate over a smaller plug, each half the stock, their
    corners round as they are cut."""
    part = Part(name, thickness, grain, origin, ex, ey, ez)
    half = thickness / 2.0
    part.nominal = rect_ring(*outer)

    def rounded(box):       # a hole's corners are inside corners, so turned that way round they are rounded
        return clean_ring(round_inside_corners(rect_ring(*box, hole=True), lid_corner_radius_in()))

    sliced(part, None, cuts, radius, steps=[(rounded(plug), 0.0, half), (rounded(outer), half, thickness)])
    return part


def _cleat(name, thickness, files, stem, radius, origin, ex, ey, ez):
    """A French cleat: its outline through the stock with countersunk holes, and its top
    strip (one stock thickness high, above the score line) sawn to 45 degrees."""
    T = thickness
    (x0, y0, w, h), = _rects(_file(files, stem + "_PERIMETER"))
    part = Part(name, T, 0, origin, ex, ey, ez)
    part.nominal = rect_ring(0.0, 0.0, w, h)
    cs = T * CSINK_DEPTH_FRACTION
    cuts = [(circle_ring(cx - x0, cy - y0, r), 0.0, T, False)
            for cx, cy, r in _circles(_file(files, stem + "_HOLES_THROUGH"))]
    cuts += [(circle_ring(cx - x0, cy - y0, r), T - cs, T, False)
             for cx, cy, r in _circles(_file(files, stem + "_HOLES_CSINK"))]
    sliced(part, rect_ring(0.0, T, w, h - T), cuts, radius)
    part.solids.append(Solid([clean_ring([(0.0, T), (T, 0.0), (T, T)])], 0.0, w, ACROSS))
    return part


def build_model(config):
    """The assembled box for one settings dictionary (as config_from_form returns it)."""
    saved = dict(CONFIG)
    CONFIG.clear()
    CONFIG.update(config)
    try:
        return _build(config)
    finally:
        CONFIG.clear()
        CONFIG.update(saved)


def _swing(part, pivot, axis, degrees):
    """Turn a placed part about the line through `pivot` along the unit vector `axis`."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))

    def turned(v):
        along = axis[0] * v[0] + axis[1] * v[1] + axis[2] * v[2]
        cross = (axis[1] * v[2] - axis[2] * v[1], axis[2] * v[0] - axis[0] * v[2], axis[0] * v[1] - axis[1] * v[0])
        return tuple(v[i] * c + cross[i] * s + axis[i] * along * (1.0 - c) for i in range(3))

    arm = turned(tuple(part.origin[i] - pivot[i] for i in range(3)))
    part.origin = tuple(pivot[i] + arm[i] for i in range(3))
    part.ex, part.ey, part.ez = turned(part.ex), turned(part.ey), turned(part.ez)


def _build(cfg):
    V = "MODEL"
    T = convert_to_inches(cfg['STOCK_THICKNESS'])
    W = convert_to_inches(cfg['TOTAL_WIDTH'])
    H = convert_to_inches(cfg['TOTAL_HEIGHT'])
    D = convert_to_inches(cfg['BOX_DEPTH'])
    radius = convert_to_inches(cfg.get('TOOL_D_PRIMARY', 6.35)) / 2.0
    half = T / 2.0
    pocket = T * POCKET_DEPTH_FRACTION
    parts, swings = [], []
    # Tilt-out bins take the front panel's place and add holes and mortises to the two sides.
    tilt = None
    if cfg.get('TILT_BINS'):
        import tilt_model
        from tilt_parts import tilt_dims
        tilt = tilt_dims(cfg)

    # --- Front bezel: its outer half covers the rails' front edges, its plug drops inside.
    files, geom = generate_front_bezel_parts(V)
    outline = path_points(geom['perimeter_d'])
    ox, oy = _origin_of(outline)
    bezel = Part("FRONT_BEZEL", T, 0 if W >= H else 1,
                 (-W / 2.0, -D / 2.0 - half, H / 2.0), (1, 0, 0), (0, 0, -1), (0, 1, 0))
    bezel.nominal = clean_ring(_shift(outline, ox, oy))
    window = None
    if geom['window_d']:
        wpts = _shift(path_points(geom['window_d']), ox, oy)
        wx, wy = _origin_of(wpts)
        window = (wx, wy, max(p[0] for p in wpts) - wx, max(p[1] for p in wpts) - wy)
    cuts = [(rect_ring(*window, hole=True), 0.0, half, True)] if window else []
    sliced(bezel, None, cuts, radius, steps=[(bezel.nominal, 0.0, half)])
    rx, ry, rw, rh = geom['rabbet_inner_rect']
    _panel_plug(bezel, (rx - ox, ry - oy, rw, rh), window, radius, half, T)
    if cfg.get('HINGED_LID'):
        # A hinged lid is shown ajar, turned about the edge of its outer face that carries the hinge.
        front = -D / 2.0 - half
        pivot, axis, turn = {
            'top': ((0.0, front, H / 2.0), (1, 0, 0), -1),
            'bottom': ((0.0, front, -H / 2.0), (1, 0, 0), 1),
            'left': ((-W / 2.0, front, 0.0), (0, 0, 1), -1),
            'right': ((W / 2.0, front, 0.0), (0, 0, 1), 1),
        }[cfg.get('HINGE_SIDE', 'top')]
        _swing(bezel, pivot, axis, turn * LID_OPEN_DEGREES)
        swings.append(Swing([bezel.name], pivot, axis, turn * LID_SWING_DEGREES, LID_OPEN_DEGREES / LID_SWING_DEGREES))
    if tilt is None:
        parts.append(bezel)

    # --- Rails. Each one's inside face is its z = 0.
    for name, horizontal, motor, origin, ex, ez in (
            ("TOP_RAIL", True, False, (-W / 2.0 + T, -D / 2.0, H / 2.0 - T), (1, 0, 0), (0, 0, 1)),
            ("BOTTOM_RAIL", True, True, (-W / 2.0 + T, -D / 2.0, -H / 2.0 + T), (1, 0, 0), (0, 0, -1)),
            ("LEFT_RAIL", False, False, (-W / 2.0 + T, -D / 2.0, -H / 2.0), (0, 0, 1), (-1, 0, 0)),
            ("RIGHT_RAIL", False, False, (W / 2.0 - T, -D / 2.0, -H / 2.0), (0, 0, 1), (1, 0, 0))):
        files, path_d = generate_rail_parts(name, horizontal, motor, V)
        m = MARGIN_INCHES   # the rail's body starts here in its file; fingers reach past it
        outline = _shift(path_points(path_d), m, m)
        rail = Part(name, T, 0, origin, ex, (0, 1, 0), ez)
        cuts = []
        for x, y, w, h in _rects(_file(files, name + "_POCKETS")):
            cuts.append((rect_ring(x - m, y - m, w, h, hole=True), T - pocket, T, True))
        for cx, cy, r in _circles(_file(files, name + "_HOLES")):
            cuts.append((circle_ring(cx - m, cy - m, r), 0.0, T, False))
        hatch = _file(files, name + "_HATCH_CUT")
        if hatch:
            (ox_, oy_, ow, oh), (sx, sy, sw, sh) = _rects(hatch)[:2]
            cuts.append((rect_ring(ox_ - m, oy_ - m, ow, oh, hole=True), 0.0, T, True))
            cuts.append((rect_ring(sx - m, sy - m, sw, sh, hole=True), half, T, True))
            for cx, cy, r in _circles(hatch):
                cuts.append((circle_ring(cx - m, cy - m, r), 0.0, half, False))
        if horizontal:
            # With no glue gap the two rails' rounded corners never meet, so this rail's
            # corners run the stock's full thickness and the box's inside corner is whole.
            _rail(rail, outline, 0.0, W - 2 * T, cuts, radius, clear_sockets=cfg['FIT_TOLERANCE'] > 0)
        else:
            if tilt is not None:
                cuts += tilt_model.rail_cuts(tilt)
            _rail(rail, outline, T, H - T, cuts, radius)
        parts.append(rail)

        lid_svg = _file(files, name + "_HATCH_LID")
        if lid_svg:
            (lx, ly, lw, lh), (px, py, pw, ph) = _lid_boxes(lid_svg)
            circles = [(cx - lx, cy - ly, r) for cx, cy, r in _circles(lid_svg)]
            lid_cuts = [(circle_ring(cx, cy, r), half, T, False) for cx, cy, r in circles[:4]]
            lid_cuts += [(circle_ring(cx, cy, r), 0.0, T, False) for cx, cy, r in circles[4:]]
            for pts in _paths(lid_svg)[2:]:     # the motor's pocket
                lid_cuts.append((_shift(pts, lx, ly), 0.0, pocket, True))
            # Centered in the shelf, plug up into the opening, wiring channel to the back.
            cx_box = -W / 2.0 + T + (sx - m) + sw / 2.0
            parts.append(_lid("BOTTOM_HATCH_LID", T, (0.0, 0.0, lw, lh), (px - lx, py - ly, pw, ph),
                              lid_cuts, radius, 0 if lw >= lh else 1,
                              (cx_box - lw / 2.0, lh / 2.0, -H / 2.0 + T),
                              (1, 0, 0), (0, -1, 0), (0, 0, -1)))

    # --- Back panel: plug inside the rails (z = 0 is its inside face), shelf and lid outside.
    files, geom = generate_back_panel_parts(V)
    outline = path_points(geom['perimeter_d'])
    ox, oy = _origin_of(outline)
    back = Part("BACK_PANEL", T, 0 if W >= H else 1,
                (-W / 2.0, D / 2.0 - half, H / 2.0), (1, 0, 0), (0, 0, -1), (0, 1, 0))
    back.nominal = clean_ring(_shift(outline, ox, oy))
    cuts = [(circle_ring(cx - ox, cy - oy, geom['hole_r']), 0.0, T, False) for cx, cy in geom['holes']]
    hatch = _file(files, "BACK_PANEL_HATCH_CUT")
    if hatch:
        (hx, hy, hw, hh), (sx, sy, sw, sh) = _rects(hatch)[:2]
        cuts.append((rect_ring(hx - ox, hy - oy, hw, hh, hole=True), 0.0, T, True))
        cuts.append((rect_ring(sx - ox, sy - oy, sw, sh, hole=True), half, T, True))
        for cx, cy, r in _circles(hatch):
            cuts.append((circle_ring(cx - ox, cy - oy, r), 0.0, half, False))
    rx, ry, rw, rh = geom['rabbet_inner_rect']
    sliced(back, None, cuts, radius,
           steps=[(rect_ring(rx - ox, ry - oy, rw, rh), 0.0, half), (back.nominal, half, T)])
    parts.append(back)

    if hatch:
        lid_svg = _file(files, "HATCH_LID")
        (lx, ly, lw, lh), (px, py, pw, ph) = _lid_boxes(lid_svg)
        lid_cuts = [(circle_ring(cx - lx, cy - ly, r), half, T, False) for cx, cy, r in _circles(lid_svg)]
        top_z = H / 2.0 - (sy - oy) - (sh - lh) / 2.0
        parts.append(_lid("HATCH_LID", T, (0.0, 0.0, lw, lh), (px - lx, py - ly, pw, ph),
                          lid_cuts, radius, 0 if lw >= lh else 1,
                          (-lw / 2.0, D / 2.0 - half, top_z), (1, 0, 0), (0, 0, -1), (0, 1, 0)))

    # --- French cleats, hooked together behind the back panel. The box cleat is centered
    # on its screw row a third of the way down, bevel at the bottom; the wall cleat hangs
    # under it, bevel up. Each one's countersunk face is its z = T.
    files, cleat = generate_french_cleats(V)
    if cleat:
        cw, ch = cleat['cleat_w'], cleat['cleat_h']
        y_panel = D / 2.0 + half
        z_low = H / 2.0 - H / 3.0 - ch / 2.0
        parts.append(_cleat("CLEAT_BOX", T, files, "CLEAT_BOX", radius,
                            (-cw / 2.0, y_panel, z_low), (1, 0, 0), (0, 0, 1), (0, 1, 0)))
        parts.append(_cleat("CLEAT_WALL", T, files, "CLEAT_WALL", radius,
                            (-cw / 2.0, y_panel + T, z_low + T), (1, 0, 0), (0, 0, -1), (0, -1, 0)))

    if tilt is not None:
        parts += tilt_model.bin_parts(tilt, radius)
        swings = tilt_model.bin_swings(tilt)

    return Model(parts, T, ply_count(cfg['STOCK_THICKNESS']), W, H, D, swings)


# ==============================================================================
# 5. TRIANGLES FOR DRAWING
# ==============================================================================

def _mesh(model):
    import numpy as np   # loaded here so that importing the engine stays light

    tri_ab, tri_c, tri_s = [], [], []        # cap triangles: corners, both heights, solid number
    wall_p, wall_q, wall_n0, wall_n1, wall_c, wall_s, wall_t = [], [], [], [], [], [], []
    axes, frames, origins, grains = [], [], [], []
    for number, part in enumerate(model.parts):
        for solid in part.solids:
            s = len(axes)
            axes.append(solid.axes)
            frames.append((part.ex, part.ey, part.ez))
            origins.append(part.origin)
            grains.append((float(part.grain), float(number)))
            tri_ab.extend(solid.tris)
            tri_c.extend([(solid.c0, solid.c1)] * len(solid.tris))
            tri_s.extend([s] * len(solid.tris))
            for ring in solid.rings:
                n = len(ring)
                normals = []
                for i in range(n):
                    (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % n]
                    length = math.hypot(x1 - x0, y1 - y0) or 1.0
                    normals.append(((y1 - y0) / length, -(x1 - x0) / length))
                for i in range(n):
                    before, here, after = normals[i - 1], normals[i], normals[(i + 1) % n]
                    # Across a gentle bend the surface is shaded as one curve; a real
                    # corner keeps its crease.
                    n0 = _blend(before, here) if before[0] * here[0] + before[1] * here[1] > 0.6 else here
                    n1 = _blend(here, after) if after[0] * here[0] + after[1] * here[1] > 0.6 else here
                    wall_p.append(ring[i])
                    wall_q.append(ring[(i + 1) % n])
                    wall_n0.append(n0)
                    wall_n1.append(n1)
                    wall_c.append((solid.c0, solid.c1))
                    wall_s.append(s)
                    wall_t.append(float('nan') if solid.turns_about is None else solid.turns_about)

    axes = np.array(axes, dtype=np.float64)                 # (S, 3 axes, 3)
    frames = np.array(frames, dtype=np.float64)
    origins = np.array(origins, dtype=np.float64)
    grains = np.array(grains, dtype=np.float64)

    # Caps: each flat triangle at the solid's lower height (facing down its axis) and
    # at its upper height (facing up).
    t = np.array(tri_ab, dtype=np.float64).reshape(-1, 3, 2)
    tc = np.array(tri_c, dtype=np.float64)
    ts = np.array(tri_s, dtype=np.int64)
    k = len(t)
    cap_abc = np.zeros((2, k, 3, 3))
    cap_abc[:, :, :, :2] = t[None]
    cap_abc[0, :, :, 2] = tc[:, 0:1]
    cap_abc[1, :, :, 2] = tc[:, 1:2]
    cap_n = np.zeros((2, k, 3, 3))
    cap_n[0, :, :, 2] = -1.0
    cap_n[1, :, :, 2] = 1.0
    cap_s = np.broadcast_to(ts[None, :, None], (2, k, 3))

    # Walls: one four-sided face per edge of every ring, as two triangles.
    p = np.array(wall_p, dtype=np.float64)
    q = np.array(wall_q, dtype=np.float64)
    n0 = np.array(wall_n0, dtype=np.float64)
    n1 = np.array(wall_n1, dtype=np.float64)
    wc = np.array(wall_c, dtype=np.float64)
    ws = np.array(wall_s, dtype=np.int64)
    m = len(p)
    corners = ((p, n0, 0), (q, n1, 0), (q, n1, 1), (p, n0, 0), (q, n1, 1), (p, n0, 1))
    wall_abc = np.zeros((m, 6, 3))
    wall_nrm = np.zeros((m, 6, 3))
    for j, (point, normal, top) in enumerate(corners):
        wall_abc[:, j, :2] = point
        wall_abc[:, j, 2] = wc[:, top]
        wall_nrm[:, j, :2] = normal
    turned = np.array(wall_t, dtype=np.float64)
    rows = ~np.isnan(turned)
    if rows.any():
        half = (wc[rows, 1] - wc[rows, 0]) / 2.0
        for j, (point, normal, top) in enumerate(corners):
            angle = np.arctan2(half if top else -half, point[rows, 0] - turned[rows])
            wall_nrm[rows, j, 0] = normal[rows, 0] * np.cos(angle)
            wall_nrm[rows, j, 2] = normal[rows, 0] * np.sin(angle)
    wall_solid = np.broadcast_to(ws[:, None], (m, 6))

    abc = np.concatenate([cap_abc.reshape(-1, 3), wall_abc.reshape(-1, 3)])
    nrm = np.concatenate([cap_n.reshape(-1, 3), wall_nrm.reshape(-1, 3)])
    sol = np.concatenate([cap_s.reshape(-1), wall_solid.reshape(-1)])

    local_p = np.einsum('ni,nij->nj', abc, axes[sol])
    local_n = np.einsum('ni,nij->nj', nrm, axes[sol])
    box_p = np.einsum('ni,nij->nj', local_p, frames[sol]) + origins[sol]
    box_n = np.einsum('ni,nij->nj', local_n, frames[sol])
    rows = np.concatenate([box_p, box_n, local_p, local_n, grains[sol]], axis=1)
    tips = _loft_mesh(model, np)
    if tips is not None:
        rows = np.concatenate([rows, tips])
    return rows.astype(np.float32)


def _loft_mesh(model, np):
    """The finger tips as triangles, in the same columns as the rest of the mesh. Each
    tip's sides are four-sided faces between one section and the next, shaded as one
    curve wherever neighboring faces differ by a gentle bend; its end is a flat cap."""
    lofts = [(number, part, loft) for number, part in enumerate(model.parts) for loft in part.lofts]
    if not lofts:
        return None
    count = len(lofts)
    xs = np.array([loft.xs for _, _, loft in lofts], dtype=np.float64)                  # (L, J + 1)
    yz = np.array([loft.sections for _, _, loft in lofts], dtype=np.float64)            # (L, J + 1, N, 2)
    steps, points = yz.shape[1] - 1, yz.shape[2]
    p = np.zeros((count, steps + 1, points, 3))
    p[..., 0] = xs[:, :, None]
    p[..., 1:] = yz
    out = np.sign(xs[:, -1] - xs[:, 0])[:, None, None, None]                            # +1: the tip is at the greater x
    ring = np.roll(p, -1, axis=2) - p
    sweep = p[:, 1:] - p[:, :-1]
    face = (np.cross(ring[:, :-1], sweep) + np.cross(ring[:, 1:], np.roll(sweep, -1, axis=2))) * out
    length = np.linalg.norm(face, axis=3, keepdims=True)
    face = np.where(length > 1e-12, face / np.maximum(length, 1e-12), 0.0)
    # Beyond the first section the finger runs on straight; beyond the last is the cap.
    before = np.zeros((count, 1, points, 3))
    before[:, 0, :, 1] = ring[:, 0, :, 2]
    before[:, 0, :, 2] = -ring[:, 0, :, 1]
    length = np.linalg.norm(before, axis=3, keepdims=True)
    before = np.where(length > 1e-12, before / np.maximum(length, 1e-12), 0.0)
    after = np.zeros((count, 1, points, 3))
    after[..., 0] = out[..., 0]
    around = np.concatenate([before, face, after], axis=1)                              # (L, J + 2, N, 3)

    def at_corner(dj, di):
        total = np.zeros_like(face)
        for a in (0, 1):
            band = around[:, dj + a: dj + a + steps]
            for b in (0, 1):
                beside = np.roll(band, -(di - 1 + b), axis=2)
                # A bend of up to about 30 degrees is shaded as one curve. The tip's side meets
                # the roundover along the finger's length at an angle that opens from nothing
                # to a right angle, and beyond that bend it is an edge and must look like one.
                total += beside * (np.einsum('ljik,ljik->lji', face, beside) > 0.85)[..., None]
        size = np.linalg.norm(total, axis=3, keepdims=True)
        return np.where(size > 1e-12, total / np.maximum(size, 1e-12), face)

    corner_p = {(dj, di): np.roll(p, -di, axis=2)[:, dj: dj + steps] for dj in (0, 1) for di in (0, 1)}
    corner_n = {key: at_corner(*key) for key in corner_p}
    order = ((0, 0), (0, 1), (1, 1), (0, 0), (1, 1), (1, 0))
    local_p = np.stack([corner_p[key] for key in order], axis=3).reshape(count, -1, 3)   # (L, J * N * 6, 3)
    local_n = np.stack([corner_n[key] for key in order], axis=3).reshape(count, -1, 3)
    frames = np.array([(part.ex, part.ey, part.ez) for _, part, _ in lofts], dtype=np.float64)
    origins = np.array([part.origin for _, part, _ in lofts], dtype=np.float64)
    grains = np.array([(float(part.grain), float(number)) for number, part, _ in lofts], dtype=np.float64)
    # Caps: the last section, flat, facing out along the finger.
    cap_p, cap_n, cap_of = [], [], []
    for index, (_, _, loft) in enumerate(lofts):
        tris, _ = triangulate([clean_ring(loft.sections[-1])])
        x, facing = loft.xs[-1], (1.0 if loft.xs[-1] > loft.xs[0] else -1.0)
        for t in tris:
            cap_p.extend(((x, t[0], t[1]), (x, t[2], t[3]), (x, t[4], t[5])))
        cap_n.extend([(facing, 0.0, 0.0)] * (3 * len(tris)))
        cap_of.extend([index] * (3 * len(tris)))
    side_of = np.repeat(np.arange(count), local_p.shape[1])
    of = np.concatenate([side_of, np.array(cap_of, dtype=np.int64)])
    local_p = np.concatenate([local_p.reshape(-1, 3), np.array(cap_p, dtype=np.float64).reshape(-1, 3)])
    local_n = np.concatenate([local_n.reshape(-1, 3), np.array(cap_n, dtype=np.float64).reshape(-1, 3)])
    box_p = np.einsum('ni,nij->nj', local_p, frames[of]) + origins[of]
    box_n = np.einsum('ni,nij->nj', local_n, frames[of])
    return np.concatenate([box_p, box_n, local_p, local_n, grains[of]], axis=1)


def _blend(n0, n1):
    x, y = n0[0] + n1[0], n0[1] + n1[1]
    length = math.hypot(x, y) or 1.0
    return (x / length, y / length)
