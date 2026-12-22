"""Tilt-out bins: an option of the box that takes the front panel's place.

The case is the box without its front panel. Fixed shelves divide it into openings one
above the other, and a bin stands in each: a front, a ramp, a ledge at the ramp's low
end and two side pieces. The bin turns on a 3/8 in dowel through each case side, and a
second dowel through each case side rides in a curved slot in the bin's side piece and
stops the bin shut and open. Joel asked for it on 2026-12-21 for a shoe console (heels
on the ledge, soles on the ramp, toes up) and wanted it general: "pivot shelf with
pivoting front doors". His answers that day: wooden pins, their holes cut through the
case sides, so the sides stay outside face up and the machine still rounds their joints.

Everything here is drawn in a bin's side view: u from the back panel's inner face
toward the front, v up from the floor of the bin's opening. `tilt_dims` works out every
size and where the two pins go; it gives 'problem', one sentence, when the bins do not
fit.

Joints, with no dogbone anywhere (Joel's rule):
  - The front's two ends sit in a rabbet along each side piece's front edge, and the
    ramp's and ledge's ends in grooves, all half the stock deep in the side pieces'
    inner faces. The pocket is one shape that runs out through the side piece's edges
    wherever a board ends, so no board seats in an inside corner and none needs a
    roundover. The side pieces are cut inner face up; left and right mirror each other.
  - Each shelf has through tenons into mortises in the case sides. A mortise's corners
    are cut at `seat_radius`; the tenon's four long edges are rounded by hand to seat in
    them, and the mortise's two end rims on the side's inside face are eased for the
    shoulder's corners, as on the A-frame table's stretchers.

Shape, from Joel's answers of 2026-12-21:
  - Each front has a hand slot cut through it (4 x 1.5 in, round ends, 2 in below its
    top edge) and nothing in its top edge. A front too short for the slot to clear the
    ramp behind it keeps a finger notch in its top edge instead.
  - A side piece is as large as the swing allows: level with the front's top, then an
    arc about the pivot that passes 1/8 in under the case above at every angle, then a
    straight edge that lies level under the case when the bin is fully open, down to a
    back edge 1/8 in off the back panel.
  - A front's four corners and a side piece's three outside corners are cut at 1/4 in.
  - The hand slot's rim is rounded 1/8 in on both faces, by hand with the piloted bit
    (Joel, 2026-12-21: "model a gentle 1/8\" roundover for the hand hole"). The model
    draws it; the slot's cut file stays the nominal lozenge.

Dust slots, a switch (Joel, 2026-12-22: "a half inch cutout all the way back so that dust
or dirt brought in by the shoes has a place to fall through the back, and onto the floor
underneath the furniture ... a series of about 4 evenly spaced slots"): four slots in each
ledge's bottom edge, where it meets the ramp, with 1 in of wood between them; openings
under them in the shelves and the case's bottom; and under each shelf a sloped board that
carries the dirt of the bin above to the back panel, behind the bin below and its shoes,
to a second row of slots along the back of the bottom.
"""

import math

from box_parts import f, create_path, create_circle, COLOR_PERIMETER, COLOR_HOLES, COLOR_POCKETS, COLOR_WINDOW
from table_parts import Outline, _Collector, _svg, seat_radius, POCKET_OVERRUN_IN
from utils import MARGIN_INCHES, convert_to_inches

TILT_GAP_IN = 0.125           # between a front and the case above it
TILT_FOOT_GAP_IN = 0.1875     # under a front and its bin: the front's bottom corner dips as it opens
TILT_SIDE_GAP_IN = 0.1        # between a bin's side piece and the case side
TILT_BACK_CLEAR_IN = 0.125    # between a bin and the back panel, at their closest in the swing
TILT_HEAD_CLEAR_IN = 0.1875   # between a bin's highest point in the swing and the case above it
TILT_FLOOR_CLEAR_IN = 0.03    # between the front's bottom corner and the floor, at its lowest
PIN_DIA_IN = 0.375            # both pins: hardwood dowel
PIN_CLEAR_IN = 1 / 32         # the pivot hole and the stop slot are this much wider than a pin
PIN_WOOD_IN = 0.375           # wood kept around a pin's hole and its slot, at least
PIVOT_WOOD_IN = 0.125         # wood between the front's rabbet and the pivot hole
PULL_W_IN, PULL_H_IN = 4.0, 1.5       # the hand slot through each front: four fingers, round ends
PULL_DROP_IN = 2.0                    # from the front's top edge down to the slot (Joel, 2026-12-21)
NOTCH_W_IN, NOTCH_D_IN = 4.5, 0.75    # the finger notch in the top edge, where a slot has no room above the ramp
NOTCH_INNER_R_IN, NOTCH_OUTER_R_IN = 0.375, 0.25
BIN_CORNER_R_IN = 0.25                # a bin's outside corners that show (Joel, 2026-12-21)
DUST_SLOTS = 4                        # in a row across a bin (Joel, 2026-12-22)
DUST_SLOT_IN = 0.5                    # each slot's height in the ledge, and its width along the back panel
DUST_GAP_IN = 1.0                     # the wood between two slots
DUST_CATCH_IN = 0.3                   # the openings below reach this far past where the dirt falls
CHUTE_SIDE_IN = 0.1                   # between a sloped board and the side pieces that swing beside it
CHUTE_END_IN = 0.5                    # wood left at each end of a sloped board's slots
CHUTE_CLEAR_IN = 0.25                 # between a sloped board and the bin under it, at least
LEAST_RAMP_IN = 3.0
MOST_BINS = 6
RAMP_DEGREES = (30.0, 80.0)   # the least and most Ramp Angle
OPEN_DEGREES = (10.0, 60.0)   # the least and most Opens


def _turned(p, pivot, degrees):
    """A point of a bin after the bin has opened by `degrees` about its pivot."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    a, b = p[0] - pivot[0], p[1] - pivot[1]
    return (pivot[0] + a * c + b * s, pivot[1] - a * s + b * c)


def _swing_angles(open_deg):
    steps = max(2, int(math.ceil(open_deg)))
    return [open_deg * k / steps for k in range(steps + 1)]


def _along(p, q, count=8):
    return [(p[0] + (q[0] - p[0]) * k / count, p[1] + (q[1] - p[1]) * k / count) for k in range(count + 1)]


def _clears(q, pivot, angles, top, back):
    """Whether a point of a bin stays under `top` and in front of `back` through the swing."""
    return all(v <= top + 1e-6 and u >= back - 1e-6 for u, v in (_turned(q, pivot, a) for a in angles))


def _inside(ring, q):
    x, y = q
    hit = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (x1 - x0) * (y - y0) / (y1 - y0):
            hit = not hit
    return hit


def _clip(ring, a, b, c):
    """The part of a ring where a*u + b*v <= c."""
    out = []
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        f0, f1 = a * x0 + b * y0 - c, a * x1 + b * y1 - c
        if f0 <= 0:
            out.append((x0, y0))
        if (f0 < 0 < f1) or (f1 < 0 < f0):
            k = f0 / (f0 - f1)
            out.append((x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))
    return out


def _area(ring):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))) / 2.0


def _cheek_corners(front, foot, top, pivot, open_deg, heel, tip):
    """The largest side piece the swing allows, as corners ((u, v), radius) from the heel
    round by the front, and the index of the corner the arc about the pivot ends at."""
    pu, pv = pivot
    reach = top - pv                            # the radius that just passes under the case above
    back = TILT_BACK_CLEAR_IN
    turn = math.radians(open_deg)
    r = BIN_CORNER_R_IN
    corners = [(heel, 0.0), ((front, foot), r), ((front, top), r), ((pu, top), 0.0)]
    if pu - reach * math.sin(turn) > back + 2 * r:
        end = (pu - reach * math.sin(turn), pv + reach * math.cos(turn))
        corners.append((end, 0.0))
        corners.append(((back, end[1] - (end[0] - back) * math.tan(turn)), r))
    else:                                       # the back edge comes before the arc is done
        at = math.asin(max(-1.0, min(1.0, (pu - back) / reach)))
        corners.append(((back, pv + reach * math.cos(at)), 0.0))
    if tip[1] < pv - 0.05:
        corners.append(((back, pv), 0.0))       # below the pivot's height the back edge leans in to the ledge
    corners.append((tip, 0.0))
    return corners, 4


def _outline_pieces(corners, arc_at, center, radius):
    """An outline's pieces as table_parts.Outline gives them, with the edge that arrives
    at corner `arc_at` turned into an arc of `radius` about `center`."""
    o = Outline()
    for (u, v), r in corners:
        o.add(u, v, 'round' if r else None, r)
    pieces = o._pieces()
    if arc_at is not None:
        start, end = corners[arc_at - 1][0], corners[arc_at][0]
        a0 = math.atan2(start[1] - center[1], start[0] - center[0])
        a1 = math.atan2(end[1] - center[1], end[0] - center[0])
        steps = max(2, int(math.ceil(abs(a1 - a0) / math.radians(3.0))))
        pts = [(center[0] + radius * math.cos(a0 + (a1 - a0) * k / steps),
                center[1] + radius * math.sin(a0 + (a1 - a0) * k / steps)) for k in range(1, steps)]
        pieces[arc_at] = ('A', start, end, tuple(center), radius, False, None, pts)
    return pieces


def _pieces_ring(pieces):
    ring = []
    for piece in pieces:
        for q in ([piece[1]] if piece[0] == 'L' else [piece[1]] + list(piece[7]) + [piece[2]]):
            if not ring or math.hypot(q[0] - ring[-1][0], q[1] - ring[-1][1]) > 1e-9:
                ring.append(q)
    return ring


def _pieces_d(pieces, to_file):
    """Pieces as path data with true arcs, through `to_file`, which may mirror them."""
    out, last = [], None
    for piece in pieces:
        first = to_file(piece[1])
        if last is None or math.hypot(first[0] - last[0], first[1] - last[1]) > 1e-9:
            out.append(f"{'M' if not out else 'L'} {f(first[0])} {f(first[1])}")
        last = first
        if piece[0] == 'A':
            _, start, end, center, rad, large, _, pts = piece
            c, m, last = to_file(center), to_file(pts[len(pts) // 2]), to_file(end)
            sweep = 1 if (first[0] - c[0]) * (m[1] - c[1]) - (first[1] - c[1]) * (m[0] - c[0]) > 0 else 0
            out.append(f"A {f(rad)} {f(rad)} 0 {1 if large else 0} {sweep} {f(last[0])} {f(last[1])}")
    return " ".join(out) + " Z"


def _good_side(side, pivot, angles, top, strip_u):
    """Whether a side piece's ring is a sound shape that clears the case through the swing."""
    if len(side) < 5 or any(not _clears(q, pivot, angles, top, TILT_BACK_CLEAR_IN) for q in side):
        return False
    turns = [(x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
             for (x0, y0), (x1, y1), (x2, y2) in zip(side, side[1:] + side[:1], side[2:] + side[:2])]
    return all(t >= -1e-9 for t in turns) or all(t <= 1e-9 for t in turns)     # no dents


def tilt_dims(cfg):
    """Every size of the bins, in inches, from the settings. 'problem' is None, or one
    sentence saying why the bins cannot be built; 'warnings' are sentences for the
    result dialog."""
    T = convert_to_inches(cfg['STOCK_THICKNESS'])
    W = convert_to_inches(cfg['TOTAL_WIDTH'])
    H = convert_to_inches(cfg['TOTAL_HEIGHT'])
    D = convert_to_inches(cfg['BOX_DEPTH'])
    g = convert_to_inches(cfg.get('FIT_TOLERANCE', 0.0))
    bit = convert_to_inches(cfg.get('TOOL_D_PRIMARY', 6.35))
    n = int(cfg['TILT_COUNT'])
    ramp_deg, open_deg, ledge = float(cfg['TILT_RAMP_DEG']), float(cfg['TILT_OPEN_DEG']), float(cfg['TILT_LEDGE_IN'])
    sin, cos = math.sin(math.radians(ramp_deg)), math.cos(math.radians(ramp_deg))
    dv, nv = (cos, sin), (-sin, cos)            # up the ramp, and square off it toward the load
    foot, gap = TILT_FOOT_GAP_IN, TILT_GAP_IN
    d = {'T': T, 'W': W, 'H': H, 'D': D, 'g': g, 'bit': bit, 'n': n, 'ramp_deg': ramp_deg, 'open_deg': open_deg,
         'ledge': ledge, 'dv': dv, 'nv': nv, 'foot': foot, 'gap': gap, 'seat': seat_radius(bit / 2.0),
         'problem': None, 'warnings': []}

    oh = (H - (n + 1) * T) / n                  # each opening's height
    front = D - T / 2.0                         # the case's front edge, from the back panel's inner face
    door_u = front - T                          # the front's inner face
    strip_u = door_u - g                        # where the front's rabbet starts
    bin_w = W - 2 * T - 2 * TILT_SIDE_GAP_IN    # over the two side pieces
    board_w = bin_w - T                         # the front, ramp and ledge: half the stock into each side piece
    hole_r = (PIN_DIA_IN + PIN_CLEAR_IN) / 2.0
    slot_w = PIN_DIA_IN + PIN_CLEAR_IN
    d.update(oh=oh, front=front, door_u=door_u, strip_u=strip_u, bin_w=bin_w, board_w=board_w,
             hole_r=hole_r, slot_w=slot_w, door_h=oh - gap - foot, overall_depth=D + T / 2.0)

    def fail(sentence):
        d['problem'] = sentence
        return d

    if board_w < 4.0:
        return fail(f"Tilt-out bins do not fit: each bin would be {max(board_w, 0.0):.2f} in wide inside. "
                    f"Enter a larger Width.")
    if oh < 6.0 or front < 5.0:
        return fail(f"Tilt-out bins do not fit: each opening would be {max(oh, 0.0):.2f} in high and "
                    f"{max(front, 0.0):.2f} in deep, and a bin needs 6 in of height and 5 in of depth. "
                    f"Enter a larger Height or Depth, or fewer Bins.")

    # --- The pivot: just behind the front's rabbet, and high enough that the front's
    # bottom corner, which swings down and in as the bin starts to open, clears the floor.
    reach = T + g + hole_r + PIVOT_WOOD_IN      # from the case's front edge back to the pivot
    pu = front - reach
    pv = math.ceil((foot + hole_r + PIN_WOOD_IN) * 16) / 16.0
    angles = _swing_angles(open_deg)

    def corner_low(height):
        return min(_turned((front, foot), (pu, height), a)[1] for a in angles)

    while corner_low(pv) < TILT_FLOOR_CLEAR_IN and pv < oh:
        pv += 1 / 16.0
    P = (pu, pv)

    # --- The ramp and the ledge. F is the inside corner where they meet; the lowest
    # corner of the pair rides `foot` above the floor, and the ledge's tip keeps clear
    # of the back panel all through the swing.
    fv = foot + T * (sin + cos)
    fu = TILT_BACK_CLEAR_IN + ledge * sin + T * cos

    def pt(s, t, at=None):
        base = (fu, fv) if at is None else at
        return (base[0] + s * dv[0] + t * nv[0], base[1] + s * dv[1] + t * nv[1])

    for _ in range(6):
        back = _along(pt(-T, ledge), pt(-T, -T)) + _along(pt(-T, -T), (strip_u, foot))
        least_u = min(_turned(p, P, a)[0] for p in back for a in angles)
        if least_u >= TILT_BACK_CLEAR_IN - 1e-9:
            break
        fu += TILT_BACK_CLEAR_IN - least_u
    F = (fu, fv)
    under = (door_u - fu - T * sin) / cos       # along the ramp from F to where its underside meets the front
    board_len = under + T
    sole = (door_u - fu) / cos                  # along the ramp's face from the ledge to the front
    if board_len < LEAST_RAMP_IN or sole < ledge / 2.0:
        short = f"the ramp would be {board_len:.2f} in long" if board_len > 0.5 else "there is no room for the ramp"
        return fail(f"Tilt-out bins do not fit: at a Ramp Angle of {ramp_deg:g} degrees and a Ledge of {ledge:.2f} in "
                    f"{short}. Enter a lower Ramp Angle, a shorter Ledge or a larger Depth.")
    ramp_top = fv + under * sin + T * cos       # the ramp's highest corner, on its face side
    if fv + under * sin > oh - gap - 0.75:
        return fail(f"Tilt-out bins do not fit: at a Ramp Angle of {ramp_deg:g} degrees the ramp rises "
                    f"{fv + under * sin:.2f} in and each opening is {oh:.2f} in high. Enter a lower Ramp Angle, "
                    f"a larger Height or fewer Bins.")
    d.update(P=P, F=F, board_len=board_len, sole=sole, reach=reach, ramp_top=ramp_top)

    # --- The side piece. It is as large as the swing lets it be (Joel, 2026-12-21: "raise
    # the side pieces so that they reach into the corners as far as possible without
    # impacting closure"): level with the front's top, then round the pivot at the
    # radius that just passes under the case above, then down the line that lies level
    # under the case when the bin is fully open, to a back edge that stands off the back
    # panel. Where that shape does not work out, the side piece is the plain wedge.
    tip = pt(-T, ledge)                         # the ledge's outer top corner
    heel = pt(-T, -T)                           # the lowest corner, under the ledge
    top = oh - gap                              # level with the front's top edge
    moving = _along(pt(0.0, 0.0), pt(sole, 0.0)) + [tip, pt(0.0, ledge), pt(under, -T)]
    if any(not _clears(q, P, angles, top, 0.0) for q in moving):
        return fail(f"Tilt-out bins do not fit: each opening is {oh:.2f} in high, which leaves no room for "
                    f"the bin to swing under the case above it. Enter a larger Height, fewer Bins, a "
                    f"lower Ramp Angle or a smaller Opens angle.")
    corners, arc_at = _cheek_corners(front, foot, top, P, open_deg, heel, tip)
    pieces = _outline_pieces(corners, arc_at, P, top - pv)
    side = _pieces_ring(pieces)
    if not _good_side(side, P, angles, top, strip_u):
        v_top = math.floor((oh - gap - 0.5) * 16) / 16.0
        while True:
            K = (tip[0] + (v_top - tip[1]) * cos / sin, v_top)
            if K[0] > strip_u - 1.0:            # a short top edge: stop it an inch behind the front
                v_top = tip[1] + (strip_u - 1.0 - tip[0]) * sin / cos
                K = (strip_u - 1.0, v_top)
            high = max(_turned(q, P, a)[1] for q in (K, (front, v_top)) for a in angles)
            if high <= oh - TILT_HEAD_CLEAR_IN + 1e-9:
                break
            v_top -= 1 / 16.0
            if v_top < fv + under * sin + 0.25:
                break
        if v_top < fv + under * sin + 0.25:
            return fail(f"Tilt-out bins do not fit: each opening is {oh:.2f} in high, which leaves no room for "
                        f"the bin to swing under the case above it. Enter a larger Height, fewer Bins, a "
                        f"lower Ramp Angle or a smaller Opens angle.")
        corners = [(heel, 0.0), ((front, foot), BIN_CORNER_R_IN), ((front, v_top), BIN_CORNER_R_IN),
                   (K, BIN_CORNER_R_IN), (tip, 0.0)]
        pieces = _outline_pieces(corners, None, P, 0.0)
        side = _pieces_ring(pieces)
    v_top = max(q[1] for q in side)
    # The ledge's groove runs on past the ledge until it is out through the side piece's edge.
    run = ledge + POCKET_OVERRUN_IN
    while _inside(side, pt(g / 2.0, run)) and run < ledge + 12.0:
        run += POCKET_OVERRUN_IN
    d.update(tip=tip, heel=heel, v_top=v_top, side=side, side_pieces=pieces, ledge_run=run)

    # --- The hand slot through the front, above the ramp's top end; a notch in the top
    # edge where there is no room for a slot.
    face_v = fv + (door_u - fu) * sin / cos     # where the ramp's face meets the front
    pull_w = min(PULL_W_IN, board_w / 2.0)
    pull_h = min(PULL_H_IN, pull_w / 2.0)
    drop = min(PULL_DROP_IN, foot + d['door_h'] - pull_h - face_v - 0.1)
    d['pull'] = {'slot': drop >= 0.75, 'w': pull_w, 'h': pull_h, 'drop': drop}

    # --- The stop pin and its slot, in the wood under the ramp. The pin is fixed in the
    # case side; as the bin opens, the slot passes over it. The largest radius about
    # the pivot that keeps PIN_WOOD_IN of wood round the slot is used.
    need = slot_w / 2.0 + PIN_WOOD_IN

    def wood_round(p):
        t = (p[0] - fu) * nv[0] + (p[1] - fv) * nv[1]
        return min(-T - g / 2.0 - t, strip_u - p[0], p[1] - foot)

    best = None
    radius = math.floor(min(front, oh) * 0.75 * 8) / 8.0
    along_slot = [open_deg * k / 8.0 for k in range(9)]
    while radius >= hole_r + need + slot_w / 2.0 and best is None:
        for start in range(60, 271, 5):          # the slot's start, degrees from the front, turning up and back
            room = min(wood_round((pu + radius * math.cos(math.radians(start + a)),
                                   pv + radius * math.sin(math.radians(start + a)))) for a in along_slot)
            if room >= need - 1e-9 and (best is None or room > best[2]):
                best = (radius, start, room)
        radius -= 0.125
    if best is None:
        return fail(f"Tilt-out bins do not fit: there is no room under the ramp for the stop pin's slot. "
                    f"Enter a lower Ramp Angle, a larger Depth or a larger Height.")
    slot_r, slot_start = best[0], float(best[1])
    S = (pu + slot_r * math.cos(math.radians(slot_start)), pv + slot_r * math.sin(math.radians(slot_start)))
    d.update(S=S, slot_r=slot_r, slot_start=slot_start)

    # --- The shelves' through tenons, measured back from the case's front edge.
    if front >= 5.0:
        tw = min(3.0, max(1.0, front / 5.0))
        d['tenons'] = [(front * q - tw / 2.0, front * q + tw / 2.0) for q in (0.25, 0.75)]
    else:
        d['tenons'] = [(front * 0.25, front * 0.75)]
    d['bin_floors'] = [T + k * (oh + T) for k in range(n)]          # each opening's floor, up from the box's bottom
    d['shelf_bottoms'] = [T + k * (oh + T) + oh for k in range(n - 1)]

    d['dust'] = _dust(d) if cfg.get('TILT_DUST') else None

    # --- Where the empty bin's weight sits, to say whether it shuts or stays open by itself.
    d['balance'] = _balance(d)

    if bit > PIN_DIA_IN - 1e-9:
        d['warnings'].append(f"The Router Bit ({bit:.4g} in) is too wide to cut the 3/8 in pin holes. "
                             f"Use a 1/4 in bit for them and for the stop pin's slot.")
    elif bit > T + g + 1e-9 and n > 1:
        d['warnings'].append(f"The Router Bit ({bit:.4g} in) is wider than the shelf's mortises "
                             f"({T + g:.3f} in), so it cannot cut them. Use a smaller bit.")
    if d['balance']['shut_u'] > pu - 0.25:
        d['warnings'].append("An empty bin is nearly balanced on its pivot and may fall open by itself. "
                             "Enter a lower Ramp Angle or a longer Ledge to carry its weight farther back.")
    return d


def _dust(d):
    """The dust slots' sizes. 'xs' are the slots across the box, from its middle; 'drop'
    is where the dirt comes down through a shelf or the bottom, as (u0, u1); 'back' says
    that dirt also comes down along the back panel; 'chute' is the sloped board under
    each shelf, or None with one bin. 'problem' is None or a sentence saying why there is
    no room for them."""
    T, P, h = d['T'], d['P'], DUST_SLOT_IN
    inside = d['bin_w'] - 2 * T
    wide = (inside - (DUST_SLOTS - 1) * DUST_GAP_IN) / DUST_SLOTS
    out = {'h': h, 'wide': wide, 'problem': None, 'back': d['n'] > 1, 'chute': None}
    if wide < 2 * h:
        out['problem'] = "the bins are too narrow. Enter a larger Width."
        return out
    out['xs'] = [(-inside / 2.0 + k * (wide + DUST_GAP_IN), -inside / 2.0 + k * (wide + DUST_GAP_IN) + wide)
                 for k in range(DUST_SLOTS)]
    # The dirt leaves over the ramp's low end, through the slot, wherever the bin is in its swing.
    angles = _swing_angles(d['open_deg'])
    falls = [_turned(_pt(d, -T, t), P, a)[0] for t in (0.0, h) for a in angles]
    out['drop'] = (min(falls) - DUST_CATCH_IN, max(falls) + DUST_CATCH_IN)
    if d['n'] > 1:
        # Under the shelf at 45 degrees: its top face starts in front of the shelf's slots and
        # meets the back panel, where its own slots open. Both long edges are beveled at 45.
        root = math.sqrt(2.0)
        top_u = out['drop'][1] + DUST_CATCH_IN / 2.0
        length = top_u * root + 2 * T
        out['chute'] = {'top_u': top_u, 'length': length, 'w': inside - 2 * CHUTE_SIDE_IN,
                        'slot_y': length - T - h * root, 'back_v': d['oh'] - top_u}
        half = out['chute']['w'] / 2.0 - CHUTE_END_IN
        out['chute']['xs'] = [(max(a, -half), min(b, half)) for a, b in out['xs']]
        moving = _along(_pt(d, -T, d['ledge']), _pt(d, 0.0, d['ledge'])) + _along(_pt(d, 0.0, 0.0), _pt(d, 0.0, d['ledge'])) \
            + _along(_pt(d, 0.0, 0.0), _pt(d, d['sole'], 0.0)) + _along((d['door_u'], d['foot']), (d['door_u'], d['oh'] - d['gap']))
        # How far a point lies under the board's lower face, or under the shelf in front of it.
        room = min((d['oh'] - top_u - T * root + u - v) / root if u < top_u + T * root else d['oh'] - v
                   for u, v in (_turned(q, P, a) for q in moving for a in angles))
        if out['chute']['back_v'] < T * root or room < min(CHUTE_CLEAR_IN, d['gap'] - 1e-6):
            out['problem'] = "the sloped board under a shelf would touch the bin below. Enter a larger Height or fewer Bins."
    return out


def _polygon_centroid(points):
    area = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return abs(area) / 2.0, (cx / (3.0 * area), cy / (3.0 * area))


def _balance(d):
    """The empty bin's center of weight in its side view, shut, and whether it lies
    behind the pivot when the bin is fully open (then the bin shuts when let go)."""
    T, fu, fv = d['T'], d['F'][0], d['F'][1]
    dv, nv = d['dv'], d['nv']

    def pt(s, t):
        return (fu + s * dv[0] + t * nv[0], fv + s * dv[1] + t * nv[1])

    pieces = [(d['board_w'] * d['door_h'] * T, (d['front'] - T / 2.0, d['foot'] + d['door_h'] / 2.0)),
              (d['board_w'] * d['board_len'] * T, pt(-T + d['board_len'] / 2.0, -T / 2.0)),
              (d['board_w'] * d['ledge'] * T, pt(-T / 2.0, d['ledge'] / 2.0))]
    area, center = _polygon_centroid(d['side'])
    pieces.append((2 * area * T, center))
    total = sum(w for w, _ in pieces)
    shut = (sum(w * c[0] for w, c in pieces) / total, sum(w * c[1] for w, c in pieces) / total)
    opened = _turned(shut, d['P'], d['open_deg'])
    stays = math.degrees(math.atan2(d['P'][0] - shut[0], shut[1] - d['P'][1]))   # open past this, it stays open
    return {'shut_u': shut[0], 'shut_v': shut[1], 'open_u': opened[0], 'shuts_itself': opened[0] < d['P'][0],
            'stays_open_past': stays}


# ==============================================================================
# SHAPES, IN A BIN'S SIDE VIEW
# ==============================================================================

def _pt(d, s, t):
    fu, fv = d['F']
    return (fu + s * d['dv'][0] + t * d['nv'][0], fv + s * d['dv'][1] + t * d['nv'][1])


def side_pocket(d):
    """The one pocket in a side piece's inner face: the front's rabbet, the ramp's groove
    and the ledge's groove joined, each the board's thickness plus the Glue Gap wide,
    and run out past the side piece's edges by POCKET_OVERRUN_IN."""
    T, g, ov = d['T'], d['g'], POCKET_OVERRUN_IN
    sin, cos = d['dv'][1], d['dv'][0]
    lo_t, hi_t = -T - g / 2.0, g / 2.0
    fu = d['F'][0]
    s_low = (d['strip_u'] - fu + lo_t * sin) / cos       # where the groove's two long edges meet the rabbet
    s_high = (d['strip_u'] - fu + hi_t * sin) / cos
    pocket = [(d['strip_u'], d['foot'] - ov), (d['front'] + ov, d['foot'] - ov),
              (d['front'] + ov, d['v_top'] + ov), (d['strip_u'], d['v_top'] + ov),
              _pt(d, s_high, hi_t), _pt(d, hi_t, hi_t), _pt(d, hi_t, d['ledge_run']),
              _pt(d, -T - ov, d['ledge_run']), _pt(d, -T - ov, lo_t), _pt(d, s_low, lo_t)]
    # Kept within POCKET_OVERRUN_IN of the side piece's own rectangle: the nest leaves 0.5 in between parts.
    back = min(q[0] for q in d['side']) - POCKET_OVERRUN_IN
    for a, b, c in ((-1.0, 0.0, -back), (0.0, -1.0, -(d['foot'] - POCKET_OVERRUN_IN))):
        pocket = _clip(pocket, a, b, c)
    return pocket


def side_islands(d):
    """The wood left at full thickness on a side piece's inner face: the piece under the
    ramp, which carries both pins, and the piece above the ramp, beside the load."""
    T, g = d['T'], d['g']
    (du, dv_), (nu, nv_) = d['dv'], d['nv']
    fu, fv = d['F']
    lo_t, hi_t = -T - g / 2.0, g / 2.0
    along, off = du * fu + dv_ * fv, nu * fu + nv_ * fv
    behind = _clip(d['side'], 1.0, 0.0, d['strip_u'])
    under = _clip(behind, nu, nv_, off + lo_t)
    above = _clip(_clip(behind, -nu, -nv_, -(off + hi_t)), -du, -dv_, -(along + hi_t))
    return under, above


def slot_ring(d, steps=12):
    """The stop pin's slot in a side piece, as points round its edge."""
    (pu, pv), r, w, a0, a1 = d['P'], d['slot_r'], d['slot_w'] / 2.0, d['slot_start'], d['slot_start'] + d['open_deg']

    def at(radius, deg):
        return (pu + radius * math.cos(math.radians(deg)), pv + radius * math.sin(math.radians(deg)))

    def cap(center_deg, from_deg):
        cx, cy = at(r, center_deg)
        return [(cx + w * math.cos(math.radians(from_deg + 180.0 * k / 6)),
                 cy + w * math.sin(math.radians(from_deg + 180.0 * k / 6))) for k in range(1, 6)]

    pts = [at(r + w, a0 + (a1 - a0) * k / steps) for k in range(steps + 1)]
    pts += cap(a1, a1)
    pts += [at(r - w, a1 + (a0 - a1) * k / steps) for k in range(steps + 1)]
    pts += cap(a0, a0 + 180.0)
    return pts


def _slot_d(d, to_file):
    """The slot as path data with true arcs, through `to_file`, which turns a side-view
    point into the file's (and may mirror it)."""
    (pu, pv), r, w, a0, a1 = d['P'], d['slot_r'], d['slot_w'] / 2.0, d['slot_start'], d['slot_start'] + d['open_deg']

    def at(radius, deg, center=None):
        cx, cy = (pu, pv) if center is None else center
        return (cx + radius * math.cos(math.radians(deg)), cy + radius * math.sin(math.radians(deg)))

    def arc(center, radius, start, mid, end):
        c, a, m, b = to_file(center), to_file(start), to_file(mid), to_file(end)
        sweep = 1 if (a[0] - c[0]) * (m[1] - c[1]) - (a[1] - c[1]) * (m[0] - c[0]) > 0 else 0
        return f"A {f(radius)} {f(radius)} 0 0 {sweep} {f(b[0])} {f(b[1])}"

    mid = (a0 + a1) / 2.0
    end_c, start_c = at(r, a1), at(r, a0)
    first = to_file(at(r + w, a0))
    return " ".join([
        f"M {f(first[0])} {f(first[1])}",
        arc((pu, pv), r + w, at(r + w, a0), at(r + w, mid), at(r + w, a1)),
        arc(end_c, w, at(r + w, a1), at(w, a1 + 90.0, end_c), at(r - w, a1)),
        arc((pu, pv), r - w, at(r - w, a1), at(r - w, mid), at(r - w, a0)),
        arc(start_c, w, at(r - w, a0), at(w, a0 - 90.0, start_c), at(r + w, a0)),
        "Z"])


def front_outline(d):
    """A bin's front as it is drawn, top edge up: its four corners rounded, and a finger
    notch in the top edge where the hand slot has no room."""
    w, h, r = d['board_w'], d['door_h'], BIN_CORNER_R_IN
    o = Outline()
    o.add(0, 0, 'round', r)
    if not d['pull']['slot']:
        notch = min(NOTCH_W_IN, w / 3.0)
        x0, x1 = (w - notch) / 2.0, (w + notch) / 2.0
        o.add(x0, 0, 'round', NOTCH_OUTER_R_IN)
        o.add(x0, NOTCH_D_IN, 'round', NOTCH_INNER_R_IN)
        o.add(x1, NOTCH_D_IN, 'round', NOTCH_INNER_R_IN)
        o.add(x1, 0, 'round', NOTCH_OUTER_R_IN)
    o.add(w, 0, 'round', r).add(w, h, 'round', r).add(0, h, 'round', r)
    return o


def front_slot(d, grow=0.0):
    """The hand slot through a bin's front, in the front's drawing: a lozenge wide enough
    for four fingers, its ends full half circles. None where the front has a notch.
    `grow` gives the slot that much larger all round, which is how the model draws the
    roundover on its rim."""
    pull = d['pull']
    if not pull['slot']:
        return None
    x0, y0 = (d['board_w'] - pull['w']) / 2.0 - grow, pull['drop'] - grow
    w, h = pull['w'] + 2 * grow, pull['h'] + 2 * grow
    o = Outline()
    for x, y in ((x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)):
        o.add(x, y, 'round', h / 2.0)
    return o


def n_above(d):
    """Whether some shelf has two bins above it, so dirt also comes down along its back edge."""
    return d['n'] > 2


def ledge_outline(d):
    """A bin's ledge, drawn bottom edge up: the edge that stands on the ramp, with the
    dust slots cut into it where they are on."""
    w, h, r = d['board_w'], d['ledge'], d['seat']
    o = Outline()
    o.add(0, 0)
    if d['dust']:
        for x0, x1 in d['dust']['xs']:
            o.add(w / 2.0 + x0, 0).add(w / 2.0 + x0, d['dust']['h'], 'round', r)
            o.add(w / 2.0 + x1, d['dust']['h'], 'round', r).add(w / 2.0 + x1, 0)
    return o.add(w, 0).add(w, h).add(0, h)


def chute_outline(d):
    """The sloped board under a shelf as it is cut, before its long edges are beveled:
    the edge under the shelf up, the slots in the edge at the back panel."""
    c = d['dust']['chute']
    w, h, y, r = c['w'], c['length'], c['slot_y'], d['seat']
    o = Outline()
    o.add(0, 0).add(w, 0).add(w, h)
    for x0, x1 in reversed(c['xs']):
        o.add(w / 2.0 + x1, h).add(w / 2.0 + x1, y, 'round', r)
        o.add(w / 2.0 + x0, y, 'round', r).add(w / 2.0 + x0, h)
    return o.add(0, h)


def dust_openings(d, bottom=False):
    """The openings through a shelf, or through the case's bottom, as (x0, y0, x1, y1): x
    from the box's middle, y back from the case's front edge. The bottom also has the row
    along the back panel (a shelf's is part of its outline)."""
    if not d['dust']:
        return []
    u0, u1 = d['dust']['drop']
    rows = [(d['front'] - u1, d['front'] - u0)]
    if bottom and d['dust']['back']:
        rows.append((d['front'] - d['dust']['h'], d['front']))
    return [(x0, y0, x1, y1) for y0, y1 in rows for x0, x1 in d['dust']['xs']]


def _openings_body(openings, x_mid, r):
    """Openings as closed paths, in a drawing whose middle is at `x_mid`."""
    body = []
    for x0, y0, x1, y1 in openings:
        o = Outline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.add(x + x_mid, y + MARGIN_INCHES, 'round', r)
        body.append(create_path(o.svg_d(), COLOR_WINDOW))
    return body


def shelf_outline(d):
    """A shelf: its body between the case sides and a through tenon into each side for
    every entry of d['tenons']. Drawn front edge up; the shoulder's corners are cut at
    the seat radius."""
    T, W, depth, r = d['T'], d['W'], d['front'], d['seat']
    o = Outline()
    o.add(T, 0)
    o.add(W - T, 0)
    for y0, y1 in d['tenons']:
        o.add(W - T, y0, 'round', r).add(W, y0).add(W, y1).add(W - T, y1, 'round', r)
    o.add(W - T, depth)
    if d['dust'] and n_above(d):            # dirt from two bins up comes down along the back panel
        for x0, x1 in reversed(d['dust']['xs']):
            y = depth - d['dust']['h']
            o.add(W / 2.0 + x1, depth).add(W / 2.0 + x1, y, 'round', r)
            o.add(W / 2.0 + x0, y, 'round', r).add(W / 2.0 + x0, depth)
    o.add(T, depth)
    for y0, y1 in reversed(d['tenons']):
        o.add(T, y1, 'round', r).add(0, y1).add(0, y0).add(T, y0, 'round', r)
    return o


def rail_features(d):
    """What the bins add to each case side, in the side rail's own drawing with x up
    from the box's bottom and y back from the case's front edge: the pin holes as
    (x, y, radius) and the shelves' mortises as (x0, y0, x1, y1)."""
    g = d['g']
    holes = []
    for floor in d['bin_floors']:
        for u, v in (d['P'], d['S']):
            holes.append((floor + v, d['front'] - u, PIN_DIA_IN / 2.0))
    mortises = []
    for bottom in d['shelf_bottoms']:
        for y0, y1 in d['tenons']:
            mortises.append((bottom - g / 2.0, y0 - g / 2.0, bottom + d['T'] + g / 2.0, y1 + g / 2.0))
    return holes, mortises


# ==============================================================================
# THE CUT FILES
# ==============================================================================

def _poly_d(points):
    return " ".join(f"{'M' if i == 0 else 'L'} {f(x)} {f(y)}" for i, (x, y) in enumerate(points)) + " Z"


def _side_files(d, mirrored):
    """A side piece's outline, pocket, pivot hole and slot as path data, drawn inner
    face up. `mirrored` is the left side piece, whose front edge is at the left."""
    m = MARGIN_INCHES
    u0 = min(p[0] for p in d['side'])
    u1, v1 = d['front'], d['v_top']

    def to_file(p):
        x = (u1 - p[0]) if mirrored else (p[0] - u0)
        return (x + m, (v1 - p[1]) + m)

    perimeter = _pieces_d(d['side_pieces'], to_file)
    pocket = _poly_d([to_file(p) for p in side_pocket(d)])
    hole = to_file(d['P'])
    return (u1 - u0, v1 - d['foot']), perimeter, pocket, hole, _slot_d(d, to_file)


def generate_tilt_parts(cfg, version, rail_pages=None):
    """The bins' cut files. Returns (files, parts, rail_files, dims): every new part
    file, the parts to nest (as table_parts gives them, with a count), the extra files
    for LEFT_RAIL and RIGHT_RAIL (their pin holes and shelf mortises) and, with dust
    slots, for BOTTOM_RAIL, and the sizes.
    `rail_pages` gives each side rail's page size, so the extra files match its own."""
    d = tilt_dims(cfg)
    m = MARGIN_INCHES
    T, n = d['T'], d['n']
    out = _Collector(version)

    if n > 1:
        holes = _openings_body(dust_openings(d), d['W'] / 2.0 + m, d['seat'])
        out.add("BIN_SHELF", d['W'], d['front'], n - 1, shelf_outline(d).svg_d(m, m),
                extra=[("DUST_SLOT_WINDOW", holes)] if holes else [])
        if d['dust']:
            c = d['dust']['chute']
            out.add("BIN_CHUTE", c['w'], c['length'], n - 1, chute_outline(d).svg_d(m, m))
    slot = front_slot(d)
    out.add("BIN_FRONT", d['board_w'], d['door_h'], n, front_outline(d).svg_d(m, m),
            extra=[("HAND_SLOT_WINDOW", [create_path(slot.svg_d(m, m), COLOR_WINDOW)])] if slot else [])
    ramp = Outline().add(0, 0).add(d['board_w'], 0).add(d['board_w'], d['board_len']).add(0, d['board_len'])
    out.add("BIN_RAMP", d['board_w'], d['board_len'], n, ramp.svg_d(m, m))
    out.add("BIN_LEDGE", d['board_w'], d['ledge'], n, ledge_outline(d).svg_d(m, m))
    for stem, mirrored in (("BIN_SIDE_LEFT", True), ("BIN_SIDE_RIGHT", False)):
        (w, h), perimeter, pocket, hole, slot = _side_files(d, mirrored)
        out.add(stem, w, h, n, perimeter, extra=[
            ("POCKETS", [create_path(pocket, COLOR_POCKETS)]),
            ("HOLES", [create_circle(hole[0], hole[1], d['hole_r'], COLOR_HOLES)]),
            ("SLOT_WINDOW", [create_path(slot, COLOR_WINDOW)])])

    # The case sides are cut outside face up: seen so, the right side's front edge is at
    # the top of its drawing and the left side's at the bottom.
    holes, mortises = rail_features(d)
    rail_files = {}
    for rail, flipped in (("LEFT_RAIL", True), ("RIGHT_RAIL", False)):
        page_w, page_h = (rail_pages or {}).get(rail, (d['H'], d['D']))

        def y_of(y):
            return (d['D'] - y if flipped else y) + m

        own = {}
        own[f"{rail}_PIN_HOLES_THROUGH.v{version}.svg"] = _svg(
            f"{rail}_PIN_HOLES_THROUGH", page_w, page_h,
            [create_circle(x + m, y_of(y), r, COLOR_HOLES) for x, y, r in holes])
        if mortises:
            body = []
            for x0, y0, x1, y1 in mortises:
                ya, yb = sorted((y_of(y0), y_of(y1)))
                o = Outline()
                for x, y in ((x0 + m, ya), (x1 + m, ya), (x1 + m, yb), (x0 + m, yb)):
                    o.add(x, y, 'round', d['seat'])
                body.append(create_path(o.svg_d(), COLOR_WINDOW))
            own[f"{rail}_SHELF_MORTISE_WINDOW.v{version}.svg"] = _svg(f"{rail}_SHELF_MORTISE_WINDOW", page_w, page_h, body)
        rail_files[rail] = own
    if d['dust']:
        # In the bottom rail's drawing the body starts at the margin, one stock in from the box's side.
        name = "BOTTOM_RAIL_DUST_SLOT_WINDOW"
        page_w, page_h = (rail_pages or {}).get("BOTTOM_RAIL", (d['W'], d['D']))
        rail_files["BOTTOM_RAIL"] = {f"{name}.v{version}.svg": _svg(
            name, page_w, page_h, _openings_body(dust_openings(d, bottom=True), d['W'] / 2.0 - T + m, d['seat']))}
    return out.files, out.parts, rail_files, d


# ==============================================================================
# THE SHOP NOTES
# ==============================================================================

def assembly_notes(cfg, d, version):
    T, n = d['T'], d['n']
    pin_len = 2 * T + TILT_SIDE_GAP_IN
    P, S = d['P'], d['S']
    bal = d['balance']
    lines = [
        f"TILT-OUT BINS, output set v{version}",
        "",
        f"Case: {d['W']:.3f} in wide, {d['H']:.3f} in high, {d['overall_depth']:.3f} in front to back "
        f"(the Depth of {d['D']:.3f} in plus half the stock for the back panel). No front panel.",
        f"{n} bin{'s' if n != 1 else ''}, each opening {d['oh']:.3f} in high. Ramp at {d['ramp_deg']:g} degrees when shut, "
        f"{d['ramp_deg'] - d['open_deg']:g} degrees when open; the front tips out {d['open_deg']:g} degrees.",
        f"From the ledge to the front along the ramp: {d['sole']:.2f} in. Between the side pieces: "
        f"{d['bin_w'] - 2 * T:.2f} in.",
        "",
        "CUT LIST (added to the box's own parts)",
    ]
    if n > 1:
        lines.append(f"  BIN_SHELF        x{n - 1}   {d['W']:.3f} x {d['front']:.3f} in, tenons included")
    lines += [
        f"  BIN_FRONT        x{n}   {d['board_w']:.3f} x {d['door_h']:.3f} in",
        f"  BIN_RAMP         x{n}   {d['board_w']:.3f} x {d['board_len']:.3f} in",
        f"  BIN_LEDGE        x{n}   {d['board_w']:.3f} x {d['ledge']:.3f} in",
        f"  BIN_SIDE_LEFT    x{n}   and BIN_SIDE_RIGHT x{n}",
    ]
    if d['dust'] and n > 1:
        c = d['dust']['chute']
        lines.append(f"  BIN_CHUTE        x{n - 1}   {c['w']:.3f} x {c['length']:.3f} in, before its bevels")
    lines += [
        f"  Dowel, 3/8 in    x{4 * n}   each {pin_len:.2f} in long (two stock thicknesses plus the {TILT_SIDE_GAP_IN:g} in gap)",
        "",
        "ON THE MACHINE",
        "  Case sides (LEFT_RAIL, RIGHT_RAIL): outside face up, as always. Each now carries HOLE circles for the",
        "    pins" + (" and INSIDE WINDOW mortises for the shelf tenons" if n > 1 else "") + ", all cut through.",
        "  BIN_SIDE_LEFT and BIN_SIDE_RIGHT: inner face up. RABBET is one pocket, half the stock deep, for the",
        "    front, the ramp and the ledge. HOLE is the pivot hole and INSIDE WINDOW the stop pin's slot, both through.",
        "  BIN_FRONT, BIN_RAMP, BIN_LEDGE" + (", BIN_SHELF" if n > 1 else "") + ": either face up." +
        (" INSIDE WINDOW on a front is its hand slot." if d['pull']['slot'] else ""),
        "  A front's corners and a side piece's outside corners are cut round at 1/4 in. A side piece's curved top edge",
        "    passes 1/8 in under the case above as the bin swings.",
        "  No dogbones. The pocket runs out through the side piece's edges wherever a board ends, so the fronts,",
        "    ramps and ledges need no roundover.",
        "",
    ]
    if n > 1:
        lines += [
            "ROUNDOVER BY HAND (1/8 in radius), before glue-up",
            "  Each shelf tenon: all four long edges, to seat in the mortise's round corners.",
            "  Each mortise: its two end rims on the case side's inside face, for the shoulder's corners.",
    ] + ([
        "  Each hand slot: its rim on both faces of the front, all the way round. The piloted bit follows the slot.",
    ] if d['pull']['slot'] else []) + [
            "",
        ]
    if d['dust']:
        lines += [
            "DUST SLOTS",
            f"  Four slots {d['dust']['h']:g} in high in each ledge's bottom edge: that edge stands on the ramp.",
            "  INSIDE WINDOW on BOTTOM_RAIL" + (" and BIN_SHELF" if n > 1 else "") + " is the openings under them.",
            "  Stand the console on feet, about 1 in or more: with its bottom on the floor the dirt stays under it.",
        ]
        if n > 1:
            c = d['dust']['chute']
            lines += [
                "  BIN_CHUTE: bevel both long edges at 45 degrees, so that its top face is the narrower one. Glue the plain",
                f"    edge to the shelf's underside, its front {c['top_u'] + T * math.sqrt(2.0):.2f} in from the back panel, and the slotted edge to the back",
                "    panel, top face up and back, centered side to side. Do this before the bins go in.",
            ]
        lines.append("")
    lines += [
        "GLUE-UP",
        "  1. The case: the four rails and the back panel as on any box" +
        (", with each shelf's tenons in their mortises and its back edge against the back panel." if n > 1 else "."),
        "  2. Each bin: ramp and ledge into their grooves in one side piece, the ledge standing on the ramp's low",
        "     end; then the front into its rabbet, " + ("hand slot" if d['pull']['slot'] else "finger notch") + " toward the top; then the other side piece. Clamp across.",
        f"  3. Stand a bin in its opening, shut, on a {d['foot']:g} in spacer. From outside, drive a dowel through each",
        f"     case side's two holes: the one nearer the front is the pivot ({d['front'] - P[0]:.3f} in back from the front",
        f"     edge, {P[1]:.3f} in above the opening's floor), the other the stop ({d['front'] - S[0]:.3f} in back,",
        f"     {S[1]:.3f} in up). Glue each dowel in the case side only; the bin turns on it.",
        "",
        "HOW IT SITS",
        f"  Empty, a bin {'shuts by itself when let go' if bal['shuts_itself'] else 'stays open when let go'}: "
        f"its weight is {P[0] - bal['shut_u']:.2f} in behind the pivot when shut and "
        f"{abs(P[0] - bal['open_u']):.2f} in {'behind' if bal['shuts_itself'] else 'in front of'} it when open.",
        f"  An empty bin stays open by itself only when Opens is more than {bal['stays_open_past']:.0f} degrees. A load on the",
        "  ramp sits farther back than the bin's own weight, so a loaded bin wants to shut: hold the front while loading.",
        "  A snug dowel left unglued lets a bin come out again.",
    ]
    return "\n".join(lines) + "\n"
