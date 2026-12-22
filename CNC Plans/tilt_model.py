"""The tilt-out bins as 3D parts, for the Wood view. Engine side: no window, no graphics.

box_model's `_build` leaves the front panel out of a box with tilt-out bins, adds
`rail_cuts` to its two side rails and `bin_parts` to its parts. Every shape comes from
tilt_parts, which draws the cut files from the same numbers. The top bin is shown open,
the others shut. Lengths are inches, in the box's own directions: X across the width, Y
from the front (-) to the back (+), Z up, the box centered on the origin.

A bin's side piece is two layers: the half toward the bin, which the pocket for the
front, ramp and ledge cuts into two pieces, and the half toward the case side, which is
whole. Each shelf's through tenons are drawn with the hand roundover on their long edges.
The dowels are drawn as plywood, flush with the case's outside.
"""

import math

from box_model import (Part, Solid, sliced, clean_ring, rect_ring, circle_ring, _swing, _finger_section,
                       ACROSS, ROUNDOVER_RADIUS)
from tilt_parts import (PIN_DIA_IN, TILT_SIDE_GAP_IN, side_islands, slot_ring, front_outline, front_slot,
                        shelf_outline, rail_features, n_above, ledge_outline, dust_openings)

X = (1, 0, 0)


def rail_cuts(d):
    """The pin holes and shelf mortises through a case side, as sliced's cuts, in the
    rail's own coordinates (x up from the box's bottom, y back from its front edge)."""
    T = d['T']
    holes, mortises = rail_features(d)
    cuts = [(circle_ring(x, y, r), 0.0, T, False) for x, y, r in holes]
    cuts += [(rect_ring(x0, y0, x1 - x0, y1 - y0, hole=True), 0.0, T, True) for x0, y0, x1, y1 in mortises]
    return cuts


def bottom_cuts(d):
    """The dust slots through the case's bottom, as sliced's cuts, in the bottom rail's own
    coordinates (x from the left side's inner face, y back from the front edge)."""
    mid = d['W'] / 2.0 - d['T']
    return [(rect_ring(x0 + mid, y0, x1 - x0, y1 - y0, hole=True), 0.0, d['T'], True)
            for x0, y0, x1, y1 in dust_openings(d, bottom=True)]


def _chute(d, name, origin):
    """The sloped board under a shelf: y down its slope from the shelf, z up from its
    lower face, both long edges beveled at 45 degrees. Between its slots it runs on to
    the back panel."""
    c, T = d['dust']['chute'], d['T']
    r = math.sqrt(0.5)
    part = Part(name, T, 0, origin, X, (0, r, -r), (0, r, r))
    w, h, y = c['w'], c['length'], c['slot_y']
    part.nominal = rect_ring(0.0, 0.0, w, h)
    part.solids.append(Solid([clean_ring([(0.0, 0.0), (y, 0.0), (y, T), (T, T)])], 0.0, w, ACROSS))
    ends = [0.0] + [w / 2.0 + x for slot in c['xs'] for x in slot] + [w]
    for x0, x1 in zip(ends[::2], ends[1::2]):
        part.solids.append(Solid([clean_ring([(y, 0.0), (h, 0.0), (h - T, T), (y, T)])], x0, x1, ACROSS))
    return part


HAND_ROUND_STEPS = 6       # layers the model draws the hand slot's rounded rim in, on each face


def _hand_slot_cuts(d, T):
    """The hand slot through a front as cuts for `sliced`: the lozenge through the middle
    of the stock, and on each face a rim rounded by ROUNDOVER_RADIUS, drawn as layers in
    which the slot grows along a quarter circle toward the face."""
    if front_slot(d) is None:
        return []
    r = min(ROUNDOVER_RADIUS, T / 2.0)
    cuts = [(clean_ring(front_slot(d).ring(), True), r, T - r, False)]
    for k in range(HAND_ROUND_STEPS):
        za, zb = r * k / HAND_ROUND_STEPS, r * (k + 1) / HAND_ROUND_STEPS
        deep = r - (za + zb) / 2.0                       # from this layer up to where the rounding ends
        ring = clean_ring(front_slot(d, r - math.sqrt(r * r - deep * deep)).ring(), True)
        cuts += [(ring, za, zb, False), (ring, T - zb, T - za, False)]
    return cuts


def bin_parts(d, radius, open_degrees=None):
    """The shelves, every bin's five parts and the dowels. `open_degrees` lists how far
    each bin is open, bottom bin first; left out, the top bin is open and the rest shut."""
    T, W, H, D, n = d['T'], d['W'], d['H'], d['D'], d['n']
    y_back = D / 2.0 - T / 2.0          # the back panel's inner face
    half = T / 2.0
    dv, nv = d['dv'], d['nv']
    if open_degrees is None:
        open_degrees = [0.0] * (n - 1) + [d['open_deg']]
    parts = []

    # --- Shelves: the body between the case sides, a tenon through each side.
    ease = min(ROUNDOVER_RADIUS, T / 2.0)
    for k, bottom in enumerate(d['shelf_bottoms']):
        shelf = Part(f"BIN_SHELF_{k + 1}", T, 0, (-W / 2.0, -D / 2.0, -H / 2.0 + bottom), X, (0, 1, 0), (0, 0, 1))
        shelf.nominal = clean_ring(shelf_outline(d).ring())
        cuts = [(rect_ring(x0 + W / 2.0, y0, x1 - x0, y1 - y0, hole=True), 0.0, T, True)
                for x0, y0, x1, y1 in dust_openings(d)]
        body = [(T, 0.0), (W - T, 0.0), (W - T, d['front'])]
        if d['dust'] and n_above(d):
            for x0, x1 in reversed(d['dust']['xs']):
                y = d['front'] - d['dust']['h']
                body += [(W / 2.0 + x1, d['front']), (W / 2.0 + x1, y), (W / 2.0 + x0, y), (W / 2.0 + x0, d['front'])]
        sliced(shelf, body + [(T, d['front'])], cuts, radius)
        for y0, y1 in d['tenons']:
            section = _finger_section(y0, y1, T, ease, ease, ease, ease)
            shelf.solids.append(Solid([section], 0.0, T, ACROSS))
            shelf.solids.append(Solid([section], W - T, W, ACROSS))
        parts.append(shelf)
        if d['dust']:
            c = d['dust']['chute']
            parts.append(_chute(d, f"BIN_CHUTE_{k + 1}", (-c['w'] / 2.0, y_back - c['top_u'] - T * math.sqrt(2.0), -H / 2.0 + bottom)))

    under, above = side_islands(d)
    slot = list(reversed(slot_ring(d)))
    pin_r = PIN_DIA_IN / 2.0 * 0.98
    pin_len = 2 * T + TILT_SIDE_GAP_IN
    for k, floor in enumerate(d['bin_floors']):
        z0 = -H / 2.0 + floor

        def box(u, v, x=0.0):
            return (x, y_back - u, z0 + v)

        own = []
        # Side pieces, drawn in the side view: x toward the front, y up, z from the inner face out.
        x_in = d['bin_w'] / 2.0 - T
        for name, sx in (("LEFT", -1.0), ("RIGHT", 1.0)):
            side = Part(f"BIN_SIDE_{name}_{k + 1}", T, 1, box(0.0, 0.0, sx * x_in), (0, -1, 0), (0, 0, 1), (sx, 0, 0))
            side.nominal = clean_ring(d['side'])
            through = [(circle_ring(d['P'][0], d['P'][1], d['hole_r']), 0.0, T, False), (slot, 0.0, T, False)]
            sliced(side, None, through, radius, steps=[(clean_ring(under), 0.0, half)])
            sliced(side, None, [], radius, steps=[(clean_ring(above), 0.0, half)])
            sliced(side, None, through, radius, steps=[(side.nominal, half, T)])
            own.append(side)

        # The front: drawn top edge up; its inner face is z = 0.
        w, h = d['board_w'], d['door_h']
        front = Part(f"BIN_FRONT_{k + 1}", T, 0, box(d['door_u'], d['foot'] + h, -w / 2.0), X, (0, 0, -1), (0, -1, 0))
        front.nominal = clean_ring(front_outline(d).ring())
        sliced(front, front.nominal, _hand_slot_cuts(d, T), radius)
        own.append(front)

        # The ramp, from its low end up, and the ledge standing on it.
        d_box, n_box = (0.0, -dv[0], dv[1]), (0.0, -nv[0], nv[1])
        fu, fv = d['F']

        def pt(s, t):
            return box(fu + s * dv[0] + t * nv[0], fv + s * dv[1] + t * nv[1], -w / 2.0)

        ramp = Part(f"BIN_RAMP_{k + 1}", T, 0, pt(-T, -T), X, d_box, n_box)
        ramp.nominal = rect_ring(0.0, 0.0, w, d['board_len'])
        sliced(ramp, ramp.nominal, [], radius)
        ledge = Part(f"BIN_LEDGE_{k + 1}", T, 0, pt(-T, 0.0), X, n_box, d_box)
        ledge.nominal = clean_ring(ledge_outline(d).ring())
        sliced(ledge, ledge.nominal, [], radius)
        own += [ramp, ledge]

        if open_degrees[k]:
            pivot = box(d['P'][0], d['P'][1])
            for part in own:
                _swing(part, pivot, X, open_degrees[k])
        parts += own

        # The dowels, fixed in the case sides.
        for what, (u, v) in (("PIVOT", d['P']), ("STOP", d['S'])):
            for name, sx in (("LEFT", -1.0), ("RIGHT", 1.0)):
                pin = Part(f"BIN_{what}_PIN_{name}_{k + 1}", pin_len, 0, box(u, v, sx * W / 2.0),
                           (0, 1, 0), (0, 0, 1), (-sx, 0, 0))
                pin.nominal = circle_ring(0.0, 0.0, pin_r, hole=False)
                sliced(pin, pin.nominal, [], radius)
                parts.append(pin)
    return parts
