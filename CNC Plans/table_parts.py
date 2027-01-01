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

No joint has a dogbone (Joel, 2026-12-21: the 1/8 in roundover is how he avoids them).
Every inside corner where two parts meet is cut at `seat_radius`, ROUNDOVER_RADIUS
unless the Router Bit is larger, and the edge that seats in it is rounded to match: by
the machine where that edge is a corner of the mating part's own outline (a long
apron's tenon in the leg's notch), by hand with the roundover bit where it is an edge
between a part's face and its cut edge (a tenon passing through a slot or mortise).
The waterfall bench's finger joints are the box's joint (see WATERFALL BENCH).

The table stands on the floor at z = 0, centered on x = 0 (along its length) and y = 0
(across its width, front at -y).
"""

import math

from box_parts import (f, create_svg_header, create_svg_footer, create_path, create_circle,
                       COLOR_PERIMETER, COLOR_HOLES, COLOR_POCKETS, COLOR_WINDOW, COLOR_ROUNDOVER,
                       ROUNDOVER_RADIUS, joint_cut_paths)
from utils import MARGIN_INCHES, POCKET_OVERRUN_IN

# The styles Table Creator builds. Joel chose the first on 2026-12-21 and approved the
# other two from the picker of eight styles the same day.
# The small sofa-side table (a top of 6 to 12 in for a drink, a phone or a remote) was
# asked for the same day; Joel kept the cross-lap pedestal and rejected a C-table.
# On 2026-12-23 Joel set the order: A-frame trestles first and the starting style,
# four legs with aprons last.
FOUR_LEG, A_FRAME, WATERFALL = "four_leg", "a_frame", "waterfall"
PEDESTAL = "pedestal"
STYLES = (A_FRAME, WATERFALL, PEDESTAL, FOUR_LEG)
STYLE_NAMES = {FOUR_LEG: "Four legs with aprons", A_FRAME: "A-frame trestles", WATERFALL: "Waterfall bench",
               PEDESTAL: "Cross-lap pedestal"}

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
    d['seat'] = seat_radius(d['r'])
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


def seat_radius(bit_radius):
    """The radius an inside corner at a joint is cut to: the hand roundover's, so the
    rounded edge of the mating part fills it, or the bit's own where that is larger."""
    return max(bit_radius, ROUNDOVER_RADIUS)


def brace_problem(cfg):
    """Why corner braces cannot be fitted, or None."""
    d = table_dims(dict(cfg, BRACES=True))
    if d['braces']:
        return None
    return (f"the aprons leave a seat of {max(d['brace_seat'], 0):.2f} in for each brace, "
            f"and a brace needs {LEAST_BRACE_SEAT_IN} in")


# ==============================================================================
# OUTLINES WITH ROUNDED CORNERS
# ==============================================================================

def _unit(dx, dy):
    n = math.hypot(dx, dy)
    return dx / n, dy / n


class Outline:
    """A closed outline built from corners, each plain or rounded (turned by an arc of a
    radius tangent to both edges, whichever way the corner turns; the radius is cut down
    where an edge is too short for it). Gives the SVG path, with true arcs, and a
    sampled ring for the model."""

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
            # A fillet tangent to both edges, taking at most half of each.
            cross = ux * vy - uy * vx
            turn = math.acos(max(-1.0, min(1.0, ux * vx + uy * vy)))
            t = min(rad * math.tan(turn / 2), math.hypot(px - ax_, py - ay_) / 2, math.hypot(bx_ - px, by_ - py) / 2)
            rad = t / math.tan(turn / 2)
            start = (px - ux * t, py - uy * t)
            end = (px + vx * t, py + vy * t)
            side = 1 if cross > 0 else -1
            cx, cy = start[0] - uy * rad * side, start[1] + ux * rad * side
            a0 = math.atan2(start[1] - cy, start[0] - cx)
            a1 = math.atan2(end[1] - cy, end[0] - cx)
            ccw = (a1 - a0) % (2 * math.pi)          # turning the way atan2 increases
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
    (x from T to S), which faces the table's middle. The notch's inside corner takes the
    rounded corner of the tenon's end; its outside corner is rounded to sit in the
    apron's shoulder corner."""
    T, S, Hl, m, r = d['T'], d['S'], d['Hl'], d['mortise_h'], d['seat']
    return (Outline().add(0, 0).add(T, 0).add(T, m, 'round', r).add(S, m, 'round', r)
            .add(S, Hl).add(0, Hl))


def leg_inner_outline(d):
    """The inner layer: the short apron's slot through its middle third, from the top."""
    T, S, Hl, m, r, g = d['T'], d['S'], d['Hl'], d['mortise_h'], d['seat'], d['gap']
    a, b = T - g / 2, 2 * T + g / 2
    return (Outline().add(0, 0).add(a, 0).add(a, m, 'round', r).add(b, m, 'round', r)
            .add(b, 0).add(S, 0).add(S, Hl).add(0, Hl))


def apron_outline(d, length, tenon, round_ends=False):
    """An apron with a tenon at each end, its top edge at y = 0. The tenons run up to
    the top edge; a shoulder is left under each. `round_ends` (the long aprons) rounds
    each tenon's lower end corner, which seats in the corner of the leg's notch."""
    A, s, r = d['A'], d['s'], d['seat']
    end = 'round' if round_ends else None
    return (Outline().add(0, 0).add(length, 0).add(length, A - s, end, r)
            .add(length - tenon, A - s, 'round', r).add(length - tenon, A)
            .add(tenon, A).add(tenon, A - s, 'round', r).add(0, A - s, end, r))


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
        add(stem, length, d['A'], 2, apron_outline(d, length, tenon, stem == "LONG_APRON").svg_d(m, m),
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
# Two trestles under a top that screws to them. Each trestle is two A-shaped panels glued face to
# face: splayed legs, a cap band under the top, a spreader band lower down, an arched
# opening between the legs and a window between the bands. Two stretchers join the
# trestles, each with a through tenon at both ends that passes through a mortise in the
# cap or spreader band and stands TRESTLE_TENON_PROUD_IN proud of the trestle's outer
# face. A cleat is glued to each trestle's inner face, level with its top, and screws up
# through the cleats hold the top, which comes off with a screwdriver. A loose top tipped
# under 29 lb on its long edge and slid front to back (CNC-204). Lengths along the table
# are x, across it y; a panel is drawn with u across the table and v up from the floor
# (SVG y = height - v).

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
# The screws, as fractions of the cleat's length: two each side of the upper stretcher, which
# passes 1/8 in under the cleat's middle and would block a screwdriver there.
CLEAT_HOLE_FRACTIONS = (1 / 8, 5 / 16, 11 / 16, 7 / 8)


def a_frame_dims(cfg):
    T, g = cfg['STOCK_IN'], cfg['GLUE_GAP_IN']
    L, W, H, o = cfg['LENGTH_IN'], cfg['WIDTH_IN'], cfg['HEIGHT_IN'], cfg['OVERHANG_IN']
    A = cfg['APRON_H_IN']
    d = {'T': T, 'L': L, 'W': W, 'H': H, 'o': o, 'A': A, 'gap': g, 'r': cfg['TOOL_D_IN'] / 2.0,
         'R': cfg['CORNER_R_IN']}
    d['seat'] = seat_radius(d['r'])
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
    Hp, F, r = d['Hp'], d['F'], d['seat']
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
        cuts.append(Outline().add(F / 2 - half, Y(lo), 'round', r).add(F / 2 + half, Y(lo), 'round', r)
                    .add(F / 2 + half, Y(hi), 'round', r).add(F / 2 - half, Y(hi), 'round', r))
    return outline, cuts


def stretcher_outline(d):
    """A stretcher, top edge at y = 0, a through tenon at each end with a shoulder above
    and below it. Each tenon's four long edges are rounded over by hand to seat in the
    mortise's round corners."""
    Ls, t, A, s, r = d['stretcher_len'], d['tenon_len'], d['A'], STRETCHER_SHOULDER_IN, d['seat']
    return (Outline().add(t, 0).add(Ls - t, 0).add(Ls - t, s, 'round', r).add(Ls, s).add(Ls, A - s)
            .add(Ls - t, A - s, 'round', r).add(Ls - t, A).add(t, A).add(t, A - s, 'round', r)
            .add(0, A - s).add(0, s).add(t, s, 'round', r))


def cleat_holes(d):
    return [(CLEAT_W_IN / 2, d['cleat_len'] * k) for k in CLEAT_HOLE_FRACTIONS]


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
# side's inner face. Length x, depth (the form's Width) y, height z.
#
# The corners are the box's joint and follow Joel's rule for it (2026-12-20): no
# dogbones. Every joint corner is cut at ROUNDOVER_RADIUS, both parts are rounded over
# by that radius along every seam that runs from the corner edge, and the corner edge
# itself stays square. The top is cut show face up, so its file carries the ROUNDOVER
# loops a roundover bit with no pilot follows, as a box rail's does. The sides are cut
# inner face up, because the rail pocket is in that face, so their outer face is rounded
# over by hand. The rail pocket has no dogbones either: the rail's four long edges are
# rounded over by hand and seat in the pocket's round corners.
#
# The top is drawn with x along its length and y across the depth. A side is drawn as a
# box rail is, its fingers at the left: x down from its top edge, y across the depth
# from the back (left side) or the front (right side).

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
    cell it keeps, narrowed by a quarter of the Glue Gap on each inner side. The mating
    part is narrowed alike, so each socket is wider than its finger by the Glue Gap, as in
    a box (CNC-208: half on each side made it twice the gap)."""
    n, c, g = d['cells'], d['cell'], d['gap']
    spans = []
    for i in range(n):
        if (i % 2 == 0) == keep_even:
            a = i * c + (g / 4 if i > 0 else 0.0)
            b = (i + 1) * c - (g / 4 if i < n - 1 else 0.0)
            spans.append((a, b))
    return spans


def _finger_edge(d, keep_even, at_tip, at_root):
    """One finger-jointed edge from depth 0 to depth D, as (height, depth) points:
    `at_tip` along each finger the part keeps, `at_root` along each socket. Square
    corners: the cut outline's rounding is joint_cut_paths' work."""
    pts = []
    t = 0.0
    for a, b in _finger_spans(d, keep_even):
        if a > t + 1e-9:
            pts += [(at_root, t), (at_root, a)]
        pts += [(at_tip, a), (at_tip, b)]
        t = b
    if t < d['D'] - 1e-9:
        pts += [(at_root, t), (at_root, d['D'])]
    return pts


def waterfall_top_points(d):
    """The top's nominal outline: fingers on the even cells at both ends."""
    L, T = d['L'], d['T']
    return _finger_edge(d, True, 0.0, T) + _finger_edge(d, True, L, L - T)[::-1]


def waterfall_side_points(d):
    """A side's nominal outline, drawn as a box rail is: fingers on the odd cells at
    its top edge (x = 0), its foot at x = H."""
    return _finger_edge(d, False, 0.0, d['T']) + [(d['H'], d['D']), (d['H'], 0.0)]


def _path_d(points, dx=0.0, dy=0.0):
    return " ".join(f"{'L' if i else 'M'} {f(x + dx)} {f(y + dy)}" for i, (x, y) in enumerate(points)) + " Z"


def waterfall_side_pocket(d, from_back):
    """The back rail's housing in a side's inner face: (x0, y0, x1, y1) in the side's
    drawing, from the foot of the sockets down, with the Glue Gap round the rail."""
    T, g, A, D = d['T'], d['gap'], d['A'], d['D']
    y0 = RAIL_BACK_INSET_IN - g / 2
    y1 = RAIL_BACK_INSET_IN + T + g / 2
    if not from_back:
        y0, y1 = D - y1, D - y0
    return T, y0, T + A + g, y1


def waterfall_roundover_problem(d):
    """Why the machine cannot cut the joint roundover on the bench's top, as one
    sentence; None when it can. The same limits as the box's joint_roundover_problem."""
    need = 2 * ROUNDOVER_RADIUS
    if d['T'] < need - 1e-9:
        return f"the stock is {d['T']:.3f} in thick and the roundover needs {need:g} in"
    finger = d['cell'] - d['gap'] / 2
    if finger < need - 1e-9:
        return f"each finger is {finger:.3f} in wide and the roundover bit needs {need:g} in"
    return None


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
    T = d['T']
    out = _Collector(version)
    top_d, loops = joint_cut_paths(_path_d(waterfall_top_points(d), m, m), T,
                                   waterfall_roundover_problem(d) is None)
    out.add("BENCH_TOP", d['L'], d['D'], 1, top_d,
            [("ROUNDOVER", [create_path(loop, COLOR_ROUNDOVER) for loop in loops])] if loops else [])
    side_d, _ = joint_cut_paths(_path_d(waterfall_side_points(d), m, m), T, False)
    for stem, from_back in (("BENCH_SIDE_LEFT", True), ("BENCH_SIDE_RIGHT", False)):
        x0, y0, x1, y1 = waterfall_side_pocket(d, from_back)
        pocket = f"M {f(x0 + m)} {f(y0 + m)} H {f(x1 + m)} V {f(y1 + m)} H {f(x0 + m)} Z"
        out.add(stem, d['H'], d['D'], 1, side_d, [("POCKETS", [create_path(pocket, COLOR_POCKETS)])])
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
    d['seat'] = seat_radius(d['r'])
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


def pedestal_panel(d, slot_from_top, waist, seats=True):
    """A panel of the X. The slot's two end corners are cut at the seat radius; the
    other panel's slot end, its edges rounded over by hand, sits in them. `seats` false
    leaves them square (the model, where they are hidden in the crossing). The side
    edges stand upright where they sit in the top's pocket: sloping all the way up, they
    were wider than its arms below the very top and stopped the X short (CNC-203)."""
    S, Hp, r, g, T = d['spread'], d['Hp'], d['seat'] if seats else 0.0, d['gap'], d['T']
    Y = lambda v: Hp - v          # noqa: E731
    f, ah = PEDESTAL_FOOT_IN, d['arch_h']
    half = (T + g) / 2
    c = S / 2
    ar = min(ah * 0.8, (c - half - f) * 0.5)
    seat_v = Hp - T / 2 - 1 / 32
    o = Outline().add(0, Y(0)).add(f, Y(0)).add(f, Y(ah), 'round', ar)
    if not slot_from_top:
        top = Hp / 2 + g / 2
        o.add(c - half, Y(ah)).add(c - half, Y(top), 'round', r).add(c + half, Y(top), 'round', r).add(c + half, Y(ah))
    o.add(S - f, Y(ah), 'round', ar).add(S - f, Y(0)).add(S, Y(0))
    o.add(c + waist / 2, Y(seat_v)).add(c + waist / 2, Y(Hp))
    if slot_from_top:
        bot = Hp / 2 - g / 2
        o.add(c + half, Y(Hp)).add(c + half, Y(bot), 'round', r).add(c - half, Y(bot), 'round', r).add(c - half, Y(Hp))
    return o.add(c - waist / 2, Y(Hp)).add(c - waist / 2, Y(seat_v))


def pedestal_pocket(d):
    """The cross-shaped pocket in the top's underside, centered on the top, in the
    top's drawing: arms as long as each panel's waist and a stock wide, with the Glue
    Gap round them. Its corners are left to the bit; the top of each panel's side edges
    is rounded over by hand to sit in them."""
    L, W, T, g = d['L'], d['W'], d['T'], d['gap']
    cx, cy = L / 2, W / 2
    a, b, h = (d['waist_a'] + g) / 2, (d['waist_b'] + g) / 2, (T + g) / 2
    o = Outline()
    for x, y in ((cx - a, cy - h), (cx - h, cy - h), (cx - h, cy - b), (cx + h, cy - b),
                 (cx + h, cy - h), (cx + a, cy - h), (cx + a, cy + h), (cx + h, cy + h),
                 (cx + h, cy + b), (cx - h, cy + b), (cx - h, cy + h), (cx - a, cy + h)):
        o.add(x, y)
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
