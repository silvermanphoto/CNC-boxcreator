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
                       COLOR_PERIMETER, COLOR_HOLES, COLOR_POCKETS, COLOR_WINDOW)
from utils import MARGIN_INCHES

# The styles Table Creator builds. Joel chose the first on 2026-12-21 and approved the
# other two from the picker of eight styles the same day.
# The two small sofa-side tables (a top of 6 to 12 in for a drink, a phone or a remote)
# were asked for the same day; Joel chose to have both.
FOUR_LEG, A_FRAME, WATERFALL = "four_leg", "a_frame", "waterfall"
PEDESTAL, C_TABLE = "pedestal", "c_table"
STYLES = (FOUR_LEG, A_FRAME, WATERFALL, PEDESTAL, C_TABLE)
STYLE_NAMES = {FOUR_LEG: "Four legs with aprons", A_FRAME: "A-frame trestles", WATERFALL: "Waterfall bench",
               PEDESTAL: "Cross-lap pedestal (small)", C_TABLE: "C-table (small)"}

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


class _Collector:
    """Gathers part files and the parts to nest."""

    def __init__(self, version):
        self.version, self.files, self.parts = version, {}, []

    def add(self, stem, w, h, count, perimeter, extra=()):
        own = {}
        own[f"{stem}_PERIMETER.v{self.version}.svg"] = _svg(f"{stem}_PERIMETER", w, h,
                                                            [create_path(perimeter, COLOR_PERIMETER)])
        for suffix, body in extra:
            own[f"{stem}_{suffix}.v{self.version}.svg"] = _svg(f"{stem}_{suffix}", w, h, body)
        self.files.update(own)
        self.parts.append({'id': stem, 'files': own, 'w': w, 'h': h, 'count': count})


def generate_table_parts(cfg, version):
    """Every part file, the parts to nest and the style's sizes: (files, parts, dims).
    Each part file is drawn MARGIN_INCHES in from its page's corner, as the box's are. A
    part in `parts` is {'id', 'files', 'w', 'h', 'count'}; a part cut several times
    from the same files has a count above one."""
    style = cfg.get('STYLE', FOUR_LEG)
    if style == A_FRAME:
        return _a_frame_parts(cfg, version)
    if style == WATERFALL:
        return _waterfall_parts(cfg, version)
    if style == PEDESTAL:
        return _pedestal_parts(cfg, version)
    if style == C_TABLE:
        return _c_table_parts(cfg, version)
    return _four_leg_parts(cfg, version)


def _four_leg_parts(cfg, version):
    d = table_dims(cfg)
    m = MARGIN_INCHES
    out = _Collector(version)
    files, parts, add = out.files, out.parts, out.add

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


# ==============================================================================
# A-FRAME TRESTLES
# ==============================================================================
# Two trestles under a loose top. Each trestle is two A-shaped panels glued face to
# face: splayed legs, a cap band under the top, a spreader band lower down, an arched
# opening between the legs and a window between the bands. Two stretchers join the
# trestles, each with a through tenon at both ends that passes through a mortise in the
# cap or spreader band and stands TRESTLE_TENON_PROUD_IN proud of the trestle's outer
# face. Two cleats screwed under the top sit just inside the trestles, so the top lifts
# off but cannot slide. Lengths along the table are x, across it y; a panel is drawn
# with u across the table and v up from the floor (SVG y = height - v).

TRESTLE_LAYERS = 2
TRESTLE_LEG_IN = 3.5            # each leg's width, measured level
TRESTLE_CAP_FRACTION = 0.62     # the cap's width, of the trestle's spread at the floor
TRESTLE_SPREADER_AT = 0.3       # the lower stretcher's height, of the trestle's height
TRESTLE_BAND_WOOD_IN = 1.0      # wood above and below each mortise
TRESTLE_TENON_PROUD_IN = 0.5
TRESTLE_ARCH_R_IN = 1.5         # the opening's upper corners between the legs
TRESTLE_WINDOW_R_IN = 1.0
TRESTLE_LEAST_OPENING_IN = 3.0
STRETCHER_SHOULDER_IN = 0.5     # above and below each through tenon
CLEAT_W_IN = 1.5
CLEAT_HOLES = 3


def a_frame_dims(cfg):
    T, g = cfg['STOCK_IN'], cfg['GLUE_GAP_IN']
    L, W, H, o = cfg['LENGTH_IN'], cfg['WIDTH_IN'], cfg['HEIGHT_IN'], cfg['OVERHANG_IN']
    A = cfg['APRON_H_IN']
    d = {'T': T, 'L': L, 'W': W, 'H': H, 'o': o, 'A': A, 'gap': g, 'r': cfg['TOOL_D_IN'] / 2.0,
         'R': cfg['CORNER_R_IN']}
    d['Lf'] = L - 2 * o                       # trestles' outer faces apart
    d['F'] = W - 2 * o                        # each trestle's spread at the floor
    d['Hp'] = H - cfg['STOCK_IN']             # a trestle's height, under the top
    d['Cw'] = d['F'] * TRESTLE_CAP_FRACTION
    d['a'] = (d['F'] - d['Cw']) / 2           # each leg's lean across its height
    d['tenon_h'] = A - 2 * STRETCHER_SHOULDER_IN
    mh = d['tenon_h'] + g
    d['mortise_h'] = mh
    # The upper mortise keeps the stretcher clear of the cleats under the top.
    d['cap_mt_top'] = d['Hp'] - max(TRESTLE_BAND_WOOD_IN, T + 0.125 + STRETCHER_SHOULDER_IN)
    d['cap_mt_bot'] = d['cap_mt_top'] - mh
    d['cap_bottom'] = d['cap_mt_bot'] - TRESTLE_BAND_WOOD_IN
    mid = d['Hp'] * TRESTLE_SPREADER_AT
    d['low_mt_bot'], d['low_mt_top'] = mid - mh / 2, mid + mh / 2
    d['spr_bottom'] = d['low_mt_bot'] - TRESTLE_BAND_WOOD_IN
    d['spr_top'] = d['low_mt_top'] + TRESTLE_BAND_WOOD_IN
    d['panel_t'] = TRESTLE_LAYERS * T
    d['tenon_len'] = d['panel_t'] + TRESTLE_TENON_PROUD_IN
    d['stretcher_len'] = d['Lf'] - 2 * d['panel_t'] + 2 * d['tenon_len']
    d['cleat_len'] = max(d['Cw'] - 1.0, 2.0)
    return d


def _inner_leg_u(d, v):
    """The left leg's inner edge, across the table, at height v."""
    return d['a'] * v / d['Hp'] + TRESTLE_LEG_IN


def a_frame_problem(d):
    """Why the trestles cannot be built at these sizes, as a sentence, or None."""
    gap = d['F'] - 2 * _inner_leg_u(d, d['spr_bottom'])
    if d['spr_bottom'] < 3.0 or d['spr_top'] > d['cap_bottom'] - 0.5:
        return "the trestles are too short for two stretchers at this Apron Height"
    if gap < TRESTLE_LEAST_OPENING_IN:
        return "the legs meet under the lower stretcher"
    return None


def a_frame_panel(d):
    """The trestle panel's outline and its inside cuts (the window, the two mortises),
    as Outlines in SVG coordinates."""
    Hp, F, r = d['Hp'], d['F'], d['r']
    Y = lambda v: Hp - v          # noqa: E731
    lw = TRESTLE_LEG_IN
    sb = d['spr_bottom']
    ui = _inner_leg_u(d, sb)
    arch = min(TRESTLE_ARCH_R_IN, (F - 2 * ui) / 2 - 0.25, sb / 2)
    outline = (Outline().add(0, Y(0)).add(lw, Y(0)).add(ui, Y(sb), 'round', arch)
               .add(F - ui, Y(sb), 'round', arch).add(F - lw, Y(0)).add(F, Y(0))
               .add(F - d['a'], Y(Hp)).add(d['a'], Y(Hp)))
    cuts = []
    st, cb = d['spr_top'], d['cap_bottom']
    u_st, u_cb = _inner_leg_u(d, st), _inner_leg_u(d, cb)
    if cb - st >= TRESTLE_LEAST_OPENING_IN and F - 2 * u_cb >= TRESTLE_LEAST_OPENING_IN:
        wr = min(TRESTLE_WINDOW_R_IN, (cb - st) / 3, (F - 2 * u_cb) / 3)
        cuts.append(Outline().add(u_st, Y(st), 'round', wr).add(F - u_st, Y(st), 'round', wr)
                    .add(F - u_cb, Y(cb), 'round', wr).add(u_cb, Y(cb), 'round', wr))
    half = (d['T'] + d['gap']) / 2
    for lo, hi in ((d['low_mt_bot'], d['low_mt_top']), (d['cap_mt_bot'], d['cap_mt_top'])):
        cuts.append(Outline().add(F / 2 - half, Y(lo), 'dogbone', r).add(F / 2 + half, Y(lo), 'dogbone', r)
                    .add(F / 2 + half, Y(hi), 'dogbone', r).add(F / 2 - half, Y(hi), 'dogbone', r))
    return outline, cuts


def stretcher_outline(d):
    """A stretcher, top edge at y = 0, a through tenon at each end with a shoulder above
    and below it."""
    Ls, t, A, s, r = d['stretcher_len'], d['tenon_len'], d['A'], STRETCHER_SHOULDER_IN, d['r']
    return (Outline().add(t, 0).add(Ls - t, 0).add(Ls - t, s, 'dogbone', r).add(Ls, s).add(Ls, A - s)
            .add(Ls - t, A - s, 'dogbone', r).add(Ls - t, A).add(t, A).add(t, A - s, 'dogbone', r)
            .add(0, A - s).add(0, s).add(t, s, 'dogbone', r))


def cleat_holes(d):
    n = CLEAT_HOLES
    return [(CLEAT_W_IN / 2, d['cleat_len'] * (k + 1) / (n + 1)) for k in range(n)]


def _a_frame_parts(cfg, version):
    d = a_frame_dims(cfg)
    m = MARGIN_INCHES
    out = _Collector(version)
    out.add("TABLE_TOP", d['L'], d['W'], 1, top_outline(d).svg_d(m, m))
    outline, cuts = a_frame_panel(d)
    out.add("TRESTLE_PANEL", d['F'], d['Hp'], 2 * TRESTLE_LAYERS, outline.svg_d(m, m),
            [("WINDOW", [create_path(c.svg_d(m, m), COLOR_WINDOW) for c in cuts])])
    out.add("STRETCHER", d['stretcher_len'], d['A'], 2, stretcher_outline(d).svg_d(m, m))
    holes = cleat_holes(d)
    out.add("TOP_CLEAT", CLEAT_W_IN, d['cleat_len'], 2, rect_outline(CLEAT_W_IN, d['cleat_len']).svg_d(m, m),
            [("HOLES_THROUGH", [create_circle(u + m, w + m, BRACE_HOLE_DIA_IN / 2, COLOR_HOLES) for u, w in holes]),
             ("HOLES_CSINK", [create_circle(u + m, w + m, BRACE_COUNTERBORE_DIA_IN / 2, COLOR_POCKETS)
                              for u, w in holes])])
    return out.files, out.parts, d


# ==============================================================================
# WATERFALL BENCH
# ==============================================================================
# The top and two sides of one stock, finger jointed at the two top corners like an
# open box on its side, with a back rail under the top housed in a pocket in each
# side's inner face. Length x, depth (the form's Width) y, height z. The top is drawn
# with x along it and y from the back; a side with x from the back (left side) or the
# front (right side), y down from its top edge. Socket corners carry dogbones.

RAIL_BACK_INSET_IN = 1.0        # the back rail's outer face, in from the back edge


def waterfall_dims(cfg):
    from box_parts import compute_finger_layout
    T, g = cfg['STOCK_IN'], cfg['GLUE_GAP_IN']
    d = {'T': T, 'L': cfg['LENGTH_IN'], 'D': cfg['WIDTH_IN'], 'H': cfg['HEIGHT_IN'], 'A': cfg['APRON_H_IN'],
         'gap': g, 'r': cfg['TOOL_D_IN'] / 2.0}
    cells, cell_mm = compute_finger_layout(d['D'] * 25.4, cfg['FINGER_W_IN'] * 25.4)
    d['cells'], d['cell'] = cells, cell_mm / 25.4
    d['rail_len'] = d['L'] - T                 # half a stock into each side
    return d


def _finger_spans(d, keep_even):
    """The spans across the depth where a part keeps its finger: (from, to) for each
    cell it keeps, narrowed by half the Glue Gap on each inner side."""
    n, c, g = d['cells'], d['cell'], d['gap']
    spans = []
    for i in range(n):
        if (i % 2 == 0) == keep_even:
            a = i * c + (g / 2 if i > 0 else 0.0)
            b = (i + 1) * c - (g / 2 if i < n - 1 else 0.0)
            spans.append((a, b))
    return spans


def _finger_edge(d, keep_even, at_tip, at_root, along):
    """The points of one finger-jointed edge, from depth 0 to depth D: `along(t, h)`
    places a point at depth t and height h (at_tip for a finger, at_root for a socket).
    Socket corners get dogbones."""
    pts = []
    spans = _finger_spans(d, keep_even)
    D, r = d['D'], d['r']
    t = 0.0
    edges = []
    for a, b in spans:
        if a > t + 1e-9:
            edges.append(('socket', t, a))
        edges.append(('finger', a, b))
        t = b
    if t < D - 1e-9:
        edges.append(('socket', t, D))
    for kind, a, b in edges:
        h = at_tip if kind == 'finger' else at_root
        bone = 'dogbone' if kind == 'socket' else None
        first = bone if a > 1e-9 else None
        last = bone if b < D - 1e-9 else None
        pts.append((along(a, h), first))
        pts.append((along(b, h), last))
    return pts


def waterfall_top_outline(d):
    """The top: fingers on the even cells at both ends."""
    L, T, D, r = d['L'], d['T'], d['D'], d['r']
    o = Outline()
    for (x, y), kind in _finger_edge(d, True, 0.0, T, lambda t, h: (h, t)):          # left end, back to front
        o.add(x, y, kind, r)
    for (x, y), kind in reversed(_finger_edge(d, True, L, L - T, lambda t, h: (h, t))):   # right end, front to back
        o.add(x, y, kind, r)
    return o


def waterfall_side_outline(d):
    """A side: fingers on the odd cells along its top edge (y = 0), its foot at y = H."""
    H, T, D, r = d['H'], d['T'], d['D'], d['r']
    o = Outline()
    for (x, y), kind in _finger_edge(d, False, 0.0, T, lambda t, h: (t, h)):
        o.add(x, y, kind, r)
    return o.add(D, H).add(0.0, H)


def waterfall_side_pocket(d, from_back):
    """The back rail's housing in a side's inner face: (x0, x1, y0, y1) in the side's
    drawing, with the Glue Gap round the rail."""
    T, g, A, D = d['T'], d['gap'], d['A'], d['D']
    x0 = RAIL_BACK_INSET_IN - g / 2
    x1 = RAIL_BACK_INSET_IN + T + g / 2
    if not from_back:
        x0, x1 = D - x1, D - x0
    return x0, x1, T, T + A + g


def waterfall_problem(d):
    if d['cells'] < 3:
        return "the Width is under 1.5 Finger Widths, so the corners would have no fingers"
    if d['L'] < 2 * d['T'] + 6:
        return "the bench is too short between its sides"
    if d['H'] < d['A'] + d['T'] + 3:
        return "the bench is too low for its back rail at this Apron Height"
    if RAIL_BACK_INSET_IN + d['T'] + 1 > d['D']:
        return "the bench is too narrow for its back rail"
    return None


def _waterfall_parts(cfg, version):
    d = waterfall_dims(cfg)
    m = MARGIN_INCHES
    out = _Collector(version)
    out.add("BENCH_TOP", d['L'], d['D'], 1, waterfall_top_outline(d).svg_d(m, m))
    side = waterfall_side_outline(d)
    for stem, from_back in (("BENCH_SIDE_LEFT", True), ("BENCH_SIDE_RIGHT", False)):
        x0, x1, y0, y1 = waterfall_side_pocket(d, from_back)
        r = d['r']
        pocket = (Outline().add(x0, y0, 'dogbone', r).add(x1, y0, 'dogbone', r)
                  .add(x1, y1, 'dogbone', r).add(x0, y1, 'dogbone', r))
        out.add(stem, d['D'], d['H'], 1, side.svg_d(m, m),
                [("POCKETS", [create_path(pocket.svg_d(m, m), COLOR_POCKETS)])])
    out.add("BACK_RAIL", d['rail_len'], d['A'], 1, rect_outline(d['rail_len'], d['A']).svg_d(m, m))
    return out.files, out.parts, d



# ==============================================================================
# SMALL SOFA-SIDE TABLES
# ==============================================================================
# Cross-lap pedestal: two panels slotted halfway, one from the top and one from the
# bottom, slide together into an X. Each flares from a waist just inside the top to a
# spread at the floor wider than the top, with an arch between two feet so it stands on
# four points. The X's top edges rise half a stock into a cross-shaped pocket in the
# top's underside, where they are glued. Panel A runs along the Length, B along the
# Width; a panel is drawn with u across it and v up (SVG y = height - v).

PEDESTAL_SPREAD_OF_TOP = 1.4    # the base's spread at the floor, of the top's larger side ...
PEDESTAL_SPREAD_OF_HEIGHT = 0.5  # ... or of the height, whichever is more
PEDESTAL_WAIST_IN = 1.0         # the panels stop this far inside the top's edges
PEDESTAL_FOOT_IN = 1.75
PEDESTAL_ARCH_IN = 1.25


def pedestal_dims(cfg):
    T, g = cfg['STOCK_IN'], cfg['GLUE_GAP_IN']
    L, W, H = cfg['LENGTH_IN'], cfg['WIDTH_IN'], cfg['HEIGHT_IN']
    d = {'T': T, 'L': L, 'W': W, 'H': H, 'gap': g, 'r': cfg['TOOL_D_IN'] / 2.0, 'R': cfg['CORNER_R_IN']}
    d['Hp'] = H - T / 2                            # a panel, its top half a stock into the top's pocket
    d['spread'] = max(PEDESTAL_SPREAD_OF_TOP * max(L, W), PEDESTAL_SPREAD_OF_HEIGHT * H)
    d['waist_a'] = L - 2 * PEDESTAL_WAIST_IN
    d['waist_b'] = W - 2 * PEDESTAL_WAIST_IN
    d['arch_h'] = min(PEDESTAL_ARCH_IN, d['Hp'] * 0.1)
    return d


def pedestal_problem(d):
    if d['waist_b'] < 2 * d['T'] + 1 or d['waist_a'] < 2 * d['T'] + 1:
        return "the top is too small for the X under it"
    if d['Hp'] < 4 * d['arch_h'] + 2:
        return "it is too low"
    return None


def pedestal_panel(d, slot_from_top, waist):
    S, Hp, r, g, T = d['spread'], d['Hp'], d['r'], d['gap'], d['T']
    Y = lambda v: Hp - v          # noqa: E731
    f, ah = PEDESTAL_FOOT_IN, d['arch_h']
    half = (T + g) / 2
    c = S / 2
    ar = min(ah * 0.8, (c - half - f) * 0.5)
    o = Outline().add(0, Y(0)).add(f, Y(0)).add(f, Y(ah), 'round', ar)
    if not slot_from_top:
        top = Hp / 2 + g / 2
        o.add(c - half, Y(ah)).add(c - half, Y(top), 'dogbone', r).add(c + half, Y(top), 'dogbone', r).add(c + half, Y(ah))
    o.add(S - f, Y(ah), 'round', ar).add(S - f, Y(0)).add(S, Y(0)).add(c + waist / 2, Y(Hp))
    if slot_from_top:
        bot = Hp / 2 - g / 2
        o.add(c + half, Y(Hp)).add(c + half, Y(bot), 'dogbone', r).add(c - half, Y(bot), 'dogbone', r).add(c - half, Y(Hp))
    return o.add(c - waist / 2, Y(Hp))


def pedestal_pocket(d):
    """The cross-shaped pocket in the top's underside, centered on the top, in the
    top's drawing: arms as long as each panel's waist and a stock wide, with the Glue
    Gap round them; dogbones where a panel's square end sits."""
    L, W, T, g, r = d['L'], d['W'], d['T'], d['gap'], d['r']
    cx, cy = L / 2, W / 2
    a, b, h = (d['waist_a'] + g) / 2, (d['waist_b'] + g) / 2, (T + g) / 2
    o = Outline()
    for x, y, bone in ((cx - a, cy - h, 1), (cx - h, cy - h, 0), (cx - h, cy - b, 1), (cx + h, cy - b, 1),
                       (cx + h, cy - h, 0), (cx + a, cy - h, 1), (cx + a, cy + h, 1), (cx + h, cy + h, 0),
                       (cx + h, cy + b, 1), (cx - h, cy + b, 1), (cx - h, cy + h, 0), (cx - a, cy + h, 1)):
        o.add(x, y, 'dogbone' if bone else None, r)
    return o


def _pedestal_parts(cfg, version):
    d = pedestal_dims(cfg)
    m = MARGIN_INCHES
    out = _Collector(version)
    out.add("TABLE_TOP", d['L'], d['W'], 1, top_outline(d).svg_d(m, m),
            [("POCKETS", [create_path(pedestal_pocket(d).svg_d(m, m), COLOR_POCKETS)])])
    out.add("PEDESTAL_PANEL_A", d['spread'], d['Hp'], 1, pedestal_panel(d, True, d['waist_a']).svg_d(m, m))
    out.add("PEDESTAL_PANEL_B", d['spread'], d['Hp'], 1, pedestal_panel(d, False, d['waist_b']).svg_d(m, m))
    return out.files, out.parts, d


# C-table: a top, an upright and a base plate, finger jointed into a C at the back. The
# base slides under the sofa so the top reaches over the cushion. It is the waterfall
# bench turned on its side: the upright is drawn as the bench's top (fingers at both
# ends), the top and base as its sides (fingers along one edge), and the joints run
# along the Length.

def c_table_dims(cfg):
    T = cfg['STOCK_IN']
    joint = dict(cfg, LENGTH_IN=cfg['HEIGHT_IN'], WIDTH_IN=cfg['LENGTH_IN'], HEIGHT_IN=cfg['WIDTH_IN'])
    d = waterfall_dims(joint)
    d.update({'Lc': cfg['LENGTH_IN'], 'Wc': cfg['WIDTH_IN'], 'Hc': cfg['HEIGHT_IN']})
    return d


def c_table_problem(d):
    if d['cells'] < 3:
        return "the Length is under 1.5 Finger Widths, so the corners would have no fingers"
    if d['Hc'] < 3 * d['T'] + 4:
        return "it is too low"
    if d['Wc'] < 2 * d['T'] + 2:
        return "it is too narrow"
    return None


def _c_table_parts(cfg, version):
    d = c_table_dims(cfg)
    m = MARGIN_INCHES
    out = _Collector(version)
    upright = waterfall_top_outline(d)          # along the height, fingers at both ends
    plate = waterfall_side_outline(d)           # the joint along one edge
    out.add("C_UPRIGHT", d['L'], d['D'], 1, upright.svg_d(m, m))
    out.add("C_TOP", d['D'], d['H'], 1, plate.svg_d(m, m))
    out.add("C_BASE", d['D'], d['H'], 1, plate.svg_d(m, m))
    return out.files, out.parts, d
