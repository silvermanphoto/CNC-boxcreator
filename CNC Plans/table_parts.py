"""Table Creator: the parts of a four-legged Baltic birch table with aprons.

Engine side, like box_parts: no window. Every length here is inches.

The table, as Joel chose it on 2026-12-21 ("Four legs with aprons"):

  - Each leg is three layers of the stock glued face to face, so a leg is three stock
    thicknesses square. The layers lie parallel to the long sides: from the front or
    back the outer layer's face shows, from the ends the leg's striped plywood edge.
  - The mortises are cut into the layers before they are glued, so every cut is flat on
    the sheet. The middle layer has a notch at its top inner corner: once glued between
    the outer and inner layers it is a closed mortise for the long apron's tenon, two
    stock thicknesses deep. The inner layer has a slot at the top of its middle third:
    the short apron's tenon passes through it and stops on the middle layer.
  - Both mortises are open at the leg's top, where the table top covers them, and stop
    a shoulder above the apron's lower edge.
  - Each apron is one stock thickness, set back one stock thickness from the leg's
    outer faces (it lines up with the leg's middle third).
  - A corner brace at each inside corner: a plate of the stock flush with the aprons'
    tops, seated half its thickness into a pocket in each apron's inner face, with two
    counterbored holes for screws up into the top. It squares the corner, adds glue
    area to the short tenons and holds the top on without screws showing.
  - The top is one sheet of the stock with rounded corners, overhanging the legs.

Every inside corner where two parts meet has a dogbone, so the round bit leaves no
radius for the mating part's square corner to ride on. The dogbone's radius is the
Router Bit's.

The table stands on the floor at z = 0, centered on x = 0 (along its length) and y = 0
(across its width, front at -y).
"""

import math

from box_parts import (f, create_svg_header, create_svg_footer, create_path, create_circle,
                       COLOR_PERIMETER, COLOR_HOLES, COLOR_POCKETS)
from utils import MARGIN_INCHES

LEG_LAYERS = 3                  # stock thicknesses in a leg, each way
TENON_SHOULDER_IN = 0.5         # wood left under each mortise, above the apron's lower edge
TENON_END_CLEAR_IN = 1 / 32     # room for glue between a tenon's end and its mortise's floor
LEAST_APRON_SPAN_IN = 4.0       # an apron's length between the legs, at least
LEAST_TENON_HEIGHT_IN = 1.0
LEAST_LEG_BELOW_APRON_IN = 2.0
BRACE_REACH_IN = 5.0            # from the aprons' inside corner along each apron, at most
BRACE_LEG_CLEAR_IN = 0.125      # between a brace's clipped corner and the leg
LEAST_BRACE_SEAT_IN = 1.25      # a brace's seat along each apron, at least
BRACE_MIDSPAN_CLEAR_IN = 0.25   # between a brace's end and the middle of an apron
BRACE_HOLE_DIA_IN = 0.19        # clears a #8 screw
BRACE_COUNTERBORE_DIA_IN = 0.375  # a #8 pan head, half the stock deep (the pocket depth)
POCKET_OVERRUN_IN = 0.25        # an apron's brace pocket runs this far past its top edge
ARC_STEPS = 16                  # straight pieces in a sampled 90 degree arc (the model only)


# ==============================================================================
# THE TABLE'S SIZES
# ==============================================================================

def table_dims(cfg):
    """Every size the parts and the model share, from the settings (inches)."""
    T = cfg['STOCK_IN']
    L, W, H = cfg['LENGTH_IN'], cfg['WIDTH_IN'], cfg['HEIGHT_IN']
    o = cfg['OVERHANG_IN']
    S = LEG_LAYERS * T
    d = {'T': T, 'L': L, 'W': W, 'H': H, 'o': o, 'S': S,
         'Lf': L - 2 * o, 'Wf': W - 2 * o,       # the legs' footprint, outside to outside
         'Hl': H - T,                             # a leg runs from the floor to the top's underside
         'A': cfg['APRON_H_IN'], 's': TENON_SHOULDER_IN,
         'gap': cfg['GLUE_GAP_IN'], 'r': cfg['TOOL_D_IN'] / 2.0,
         'R': cfg['CORNER_R_IN']}
    d['tl_long'] = 2 * T - TENON_END_CLEAR_IN    # into the middle layer's notch
    d['tl_short'] = T - TENON_END_CLEAR_IN       # through the inner layer
    d['span_long'] = d['Lf'] - 2 * S             # shoulder to shoulder
    d['span_short'] = d['Wf'] - 2 * S
    d['long_len'] = d['span_long'] + 2 * d['tl_long']
    d['short_len'] = d['span_short'] + 2 * d['tl_short']
    d['tenon_h'] = d['A'] - d['s']
    d['mortise_h'] = d['tenon_h'] + d['gap']     # from the leg's top down
    # The corner braces, in a corner's own (u, w): u along the long apron and w along the
    # short one, both from the leg's outer corner. The aprons' inner faces are at u = 2T
    # and w = 2T; a brace's seated edges are half a stock into them, at 1.5T. Its clipped
    # corner clears the leg's inner corner (3T, 3T) by BRACE_LEG_CLEAR_IN; its long edge
    # ends `reach` from the aprons' inside corner.
    reach = min(BRACE_REACH_IN, d['Lf'] / 2 - BRACE_MIDSPAN_CLEAR_IN - 2 * T,
                d['Wf'] / 2 - BRACE_MIDSPAN_CLEAR_IN - 2 * T)
    d['brace_reach'] = reach
    d['brace_clip'] = 6 * T + BRACE_LEG_CLEAR_IN * math.sqrt(2)   # u + w along the clipped edge
    d['brace_hyp'] = 3.5 * T + reach                                # u + w along the long edge
    d['brace_seat'] = reach - 2.5 * T - BRACE_LEG_CLEAR_IN * math.sqrt(2)
    d['braces'] = bool(cfg.get('BRACES', True)) and d['brace_seat'] >= LEAST_BRACE_SEAT_IN - 1e-9
    return d


def brace_problem(cfg):
    """Why corner braces cannot be fitted, or None."""
    d = table_dims(dict(cfg, BRACES=True))
    if d['braces']:
        return None
    return (f"the aprons leave a seat of {max(d['brace_seat'], 0):.2f} in for each brace, "
            f"and a brace needs {LEAST_BRACE_SEAT_IN} in")


# ==============================================================================
# OUTLINES WITH DOGBONES AND ROUNDED CORNERS
# ==============================================================================

def _unit(dx, dy):
    n = math.hypot(dx, dy)
    return dx / n, dy / n


class Outline:
    """A closed outline built from corners, each plain, rounded (a convex corner turned
    by an arc of a radius) or a dogbone (an inside corner cut past by a circle of the
    bit's radius). Gives the SVG path, with true arcs, and a sampled ring for the model."""

    def __init__(self):
        self.corners = []       # (x, y, kind, radius)

    def add(self, x, y, kind=None, radius=0.0):
        self.corners.append((float(x), float(y), kind, float(radius)))
        return self

    def _pieces(self):
        """The outline as a list of ('L', point) and ('A', start, end, center, radius,
        large, sweep, sampled points) in order, starting at the first corner's exit."""
        n = len(self.corners)
        out = []
        for i in range(n):
            px, py, kind, rad = self.corners[i]
            ax_, ay_ = self.corners[i - 1][:2]
            bx_, by_ = self.corners[(i + 1) % n][:2]
            ux, uy = _unit(px - ax_, py - ay_)      # arriving
            vx, vy = _unit(bx_ - px, by_ - py)      # leaving
            if kind is None or rad <= 0:
                out.append(('L', (px, py)))
                continue
            if kind == 'dogbone':
                # Centered r/sqrt2 from the corner, into the wood: the circle meets the two
                # edges 0.366 r either side of the corner, and the bit, running round it,
                # clears the corner point itself.
                nx, ny = _unit(ux - vx, uy - vy)
                dist = rad / math.sqrt(2)
                cx, cy = px + nx * dist, py + ny * dist
                t = rad * (math.sqrt(3) - 1) / 2
                start = (px - ux * t, py - uy * t)
                end = (px + vx * t, py + vy * t)
                long_way = True
            else:   # 'round': a fillet tangent to both edges
                cross = ux * vy - uy * vx
                turn = math.acos(max(-1.0, min(1.0, ux * vx + uy * vy)))
                t = rad * math.tan(turn / 2)
                start = (px - ux * t, py - uy * t)
                end = (px + vx * t, py + vy * t)
                side = 1 if cross > 0 else -1
                cx, cy = start[0] - uy * rad * side, start[1] + ux * rad * side
                long_way = False
            a0 = math.atan2(start[1] - cy, start[0] - cx)
            a1 = math.atan2(end[1] - cy, end[0] - cx)
            ccw = (a1 - a0) % (2 * math.pi)          # turning the way atan2 increases
            if kind == 'dogbone':
                # The long way round, never through the corner point.
                ap = math.atan2(py - cy, px - cx)
                through = (ap - a0) % (2 * math.pi) < ccw    # the positive way passes the corner
                sweep_pos = not through
                span = ccw if sweep_pos else 2 * math.pi - ccw
            else:
                sweep_pos = ccw <= math.pi
                span = ccw if sweep_pos else 2 * math.pi - ccw
            steps = max(2, int(math.ceil(ARC_STEPS * span / (math.pi / 2))))
            pts = []
            for k in range(1, steps):
                a = a0 + (span if sweep_pos else -span) * k / steps
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
            out.append(('A', start, end, (cx, cy), rad, span > math.pi, sweep_pos, pts))
        return out

    def svg_d(self, dx=0.0, dy=0.0):
        parts = []
        for piece in self._pieces():
            if piece[0] == 'L':
                x, y = piece[1]
                parts.append(f"{'M' if not parts else 'L'} {f(x + dx)} {f(y + dy)}")
            else:
                _, start, end, _, rad, large, sweep, _ = piece
                parts.append(f"{'M' if not parts else 'L'} {f(start[0] + dx)} {f(start[1] + dy)}")
                parts.append(f"A {f(rad)} {f(rad)} 0 {1 if large else 0} {1 if sweep else 0} "
                             f"{f(end[0] + dx)} {f(end[1] + dy)}")
        return " ".join(parts) + " Z"

    def ring(self):
        pts = []
        for piece in self._pieces():
            if piece[0] == 'L':
                pts.append(piece[1])
            else:
                pts.append(piece[1])
                pts.extend(piece[7])
                pts.append(piece[2])
        return pts


def rect_outline(w, h):
    return Outline().add(0, 0).add(w, 0).add(w, h).add(0, h)


# ==============================================================================
# EACH PART, DRAWN AS THE SHEET SEES IT
# ==============================================================================
# x and y in the sheet (y down, as SVG draws), from the part's own corner.

def top_outline(d):
    R = d['R']
    kind = 'round' if R > 0 else None
    L, W = d['L'], d['W']
    return Outline().add(0, 0, kind, R).add(L, 0, kind, R).add(L, W, kind, R).add(0, W, kind, R)


def leg_outer_outline(d):
    return rect_outline(d['S'], d['Hl'])


def leg_middle_outline(d):
    """The middle layer: the leg's top at y = 0, the long apron's notch at its top right
    (x from T to S), which faces the table's middle."""
    T, S, Hl, m, r = d['T'], d['S'], d['Hl'], d['mortise_h'], d['r']
    return (Outline().add(0, 0).add(T, 0).add(T, m, 'dogbone', r).add(S, m)
            .add(S, Hl).add(0, Hl))


def leg_inner_outline(d):
    """The inner layer: the short apron's slot through its middle third, from the top."""
    T, S, Hl, m, r, g = d['T'], d['S'], d['Hl'], d['mortise_h'], d['r'], d['gap']
    a, b = T - g / 2, 2 * T + g / 2
    return (Outline().add(0, 0).add(a, 0).add(a, m, 'dogbone', r).add(b, m, 'dogbone', r)
            .add(b, 0).add(S, 0).add(S, Hl).add(0, Hl))


def apron_outline(d, length, tenon):
    """An apron with a tenon at each end, its top edge at y = 0. The tenons run up to
    the top edge; a shoulder is left under each."""
    A, s, r = d['A'], d['s'], d['r']
    return (Outline().add(0, 0).add(length, 0).add(length, A - s)
            .add(length - tenon, A - s, 'dogbone', r).add(length - tenon, A)
            .add(tenon, A).add(tenon, A - s, 'dogbone', r).add(0, A - s))


def apron_pockets(d, length, tenon):
    """The two brace pockets in an apron's inner face, as (x0, x1, depth down from the
    top edge): each covers the brace's seated edge, plus the bit's radius at each end so
    the pocket's rounded floor corners pass the brace's square ones."""
    if not d['braces']:
        return []
    T, r, g = d['T'], d['r'], d['gap']
    lo = d['brace_clip'] - 2 * T            # the seat's ends, in u (or w) from the leg's outer corner
    hi = d['brace_hyp'] - 1.5 * T
    x0 = lo - r - g - (3 * T - tenon)       # from the apron's end
    x1 = hi + r + g - (3 * T - tenon)
    x0 = max(x0, tenon + 1 / 16)            # never into the tenon
    depth = T + g
    return [(x0, x1, depth), (length - x1, length - x0, depth)]


def brace_outline(d):
    """A corner brace in its corner's (u, w), from the leg's outer corner: its seated
    edges at 1.5T, its clipped corner past the leg, its long edge across the corner."""
    T = d['T']
    k1, k2 = d['brace_clip'], d['brace_hyp']
    e = 1.5 * T
    return Outline().add(k1 - e, e).add(k2 - e, e).add(e, k2 - e).add(e, k1 - e)


def brace_holes(d):
    """Two screw holes on the line midway between the brace's two diagonal edges."""
    T = d['T']
    km = (d['brace_clip'] + d['brace_hyp']) / 2
    lo, hi = 1.5 * T, km - 1.5 * T
    return [(lo + (hi - lo) * t, km - (lo + (hi - lo) * t)) for t in (0.3, 0.7)]


def _bounds(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _svg(name, w, h, body):
    m = MARGIN_INCHES
    return "\n".join([create_svg_header(w + 2 * m, h + 2 * m, name), *body, create_svg_footer()])


def generate_table_parts(cfg, version):
    """Every part file, and the parts to nest: (files, parts). Each part file is drawn
    MARGIN_INCHES in from its page's corner, as the box's are. A part in `parts` is
    {'id', 'files', 'w', 'h', 'count'}; legs, aprons and braces are cut several times
    from the same files."""
    d = table_dims(cfg)
    m = MARGIN_INCHES
    files = {}
    parts = []

    def add(stem, w, h, count, perimeter, extra=()):
        own = {}
        own[f"{stem}_PERIMETER.v{version}.svg"] = _svg(f"{stem}_PERIMETER", w, h,
                                                       [create_path(perimeter, COLOR_PERIMETER)])
        for suffix, body in extra:
            own[f"{stem}_{suffix}.v{version}.svg"] = _svg(f"{stem}_{suffix}", w, h, body)
        files.update(own)
        parts.append({'id': stem, 'files': own, 'w': w, 'h': h, 'count': count})

    add("TABLE_TOP", d['L'], d['W'], 1, top_outline(d).svg_d(m, m))
    add("LEG_OUTER_LAYER", d['S'], d['Hl'], 4, leg_outer_outline(d).svg_d(m, m))
    add("LEG_MIDDLE_LAYER", d['S'], d['Hl'], 4, leg_middle_outline(d).svg_d(m, m))
    add("LEG_INNER_LAYER", d['S'], d['Hl'], 4, leg_inner_outline(d).svg_d(m, m))
    for stem, length, tenon in (("LONG_APRON", d['long_len'], d['tl_long']),
                                ("SHORT_APRON", d['short_len'], d['tl_short'])):
        pockets = [create_path(f"M {f(x0 + m)} {f(m - POCKET_OVERRUN_IN)} H {f(x1 + m)} V {f(depth + m)} "
                               f"H {f(x0 + m)} Z", COLOR_POCKETS)
                   for x0, x1, depth in apron_pockets(d, length, tenon)]
        add(stem, length, d['A'], 2, apron_outline(d, length, tenon).svg_d(m, m),
            [("POCKETS", pockets)] if pockets else [])
    if d['braces']:
        outline = brace_outline(d)
        bx0, by0, bx1, by1 = _bounds(outline.ring())
        dx, dy = m - bx0, m - by0
        holes = brace_holes(d)
        add("CORNER_BRACE", bx1 - bx0, by1 - by0, 4, outline.svg_d(dx, dy),
            [("HOLES_THROUGH", [create_circle(u + dx, w + dy, BRACE_HOLE_DIA_IN / 2, COLOR_HOLES) for u, w in holes]),
             ("HOLES_CSINK", [create_circle(u + dx, w + dy, BRACE_COUNTERBORE_DIA_IN / 2, COLOR_POCKETS)
                              for u, w in holes])])
    return files, parts, d
