"""The table as 3D parts, for the Wood view. Engine side: no window, no graphics.

build_table_model(settings) makes a box_model.Model from the same outlines the table's
cut files are drawn from (table_parts), so the Wood view draws a table exactly as it
draws a box. Lengths are inches; the table stands on z = 0, centered on x and y, with
its length along x and its front at -y.

As in the box's model, an inside corner the cut files leave square is rounded to the
bit's radius here. Pockets are half the stock deep, as the CAM program is set to cut
them. No joint has a dogbone (see table_parts).

The waterfall bench's corners are the box's joint and are built by the box's own
`_rail`: every seam rounded over by ROUNDOVER_RADIUS on both parts, the corner edge
square. Its back rail's four long edges are rounded over the same.

A tenon that passes through a slot or mortise (a short apron's, a stretcher's) is drawn
with the hand roundover on the long edges that seat in the round corners: `_with_tenons`.
Three seats are hidden inside their joints and drawn square on both parts instead: the
corner under a tenon's shoulder with the eased rim it meets, the ends of the pedestal's
two slots, and the pocket under the pedestal's top with the panel ends in it.
"""

from box_model import (Part, Model, Solid, sliced, clean_ring, rect_ring, circle_ring, ply_count,
                       _rail, _finger_section, _clip, ACROSS, ROUNDOVER_RADIUS)
from table_parts import (PEDESTAL, pedestal_dims, pedestal_panel, pedestal_pocket,
                         FOUR_LEG, A_FRAME, WATERFALL, TRESTLE_LAYERS, CLEAT_W_IN, RAIL_BACK_INSET_IN,
                         a_frame_dims, a_frame_panel, stretcher_outline, cleat_holes, STRETCHER_SHOULDER_IN,
                         waterfall_dims, waterfall_top_points, waterfall_side_points, waterfall_side_pocket,
                         rect_outline, table_dims, top_outline, leg_outer_outline, leg_middle_outline,
                         leg_inner_outline, apron_outline, apron_pockets, brace_outline, brace_holes,
                         BRACE_HOLE_DIA_IN, BRACE_COUNTERBORE_DIA_IN)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _place(name, T, grain, corner, ex, ey, toward):
    """A part whose drawing's x and y run along `ex` and `ey` from `corner`, and whose
    thickness fills the stock from `corner` in the direction `toward`."""
    ez = _cross(ex, ey)
    flip = sum(a * b for a, b in zip(ez, toward)) < 0
    origin = tuple(c + (T * t if flip else 0.0) for c, t in zip(corner, toward))
    part = Part(name, T, grain, origin, ex, ey, ez)
    part.flip = flip        # z = T is the face toward `toward` when False, away from it when True
    return part


def _face_z(part, toward_face):
    """The z range of a cut half the stock deep into the face that looks `toward_face`
    (True: the `toward` direction the part was placed with)."""
    T = part.thickness
    on_high = toward_face != part.flip
    return (T / 2, T) if on_high else (0.0, T / 2)


def build_table_model(cfg):
    """The assembled table, bench or trestle table for one settings dictionary."""
    style = cfg.get('STYLE', FOUR_LEG)
    if style == A_FRAME:
        return _a_frame_model(cfg)
    if style == WATERFALL:
        return _waterfall_model(cfg)
    if style == PEDESTAL:
        return _pedestal_model(cfg)
    return _four_leg_model(cfg)


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def _neg(v):
    return tuple(-a for a in v)


def _flat(part, outline, holes=(), half_cuts=()):
    """Give a part its outline through the stock, with through holes and cuts half the
    stock deep: each half cut is (ring, z0, z1)."""
    ring = clean_ring(outline.ring())
    part.nominal = ring
    cuts = [(clean_ring(h, hole=True), 0.0, part.thickness, True) for h in holes]
    cuts += [(clean_ring(h, hole=True), z0, z1, True) for h, z0, z1 in half_cuts]
    return ring, cuts


def _with_tenons(part, layers, radius, lo, hi, y0, y1, ease):
    """Give a part its body between x = lo and x = hi and a tenon beyond each end.

    `layers` is the part's outline through the stock, as sliced's steps: (ring, z0, z1).
    Each tenon runs from y0 to y1 and is a solid of its own, so that the long edges
    Joel rounds over by hand can be drawn: `ease` is the radius at (y0, y1), on both
    faces; zero leaves that side square. The body ends square at lo and hi."""
    xs = [p[0] for ring, _, _ in layers for p in ring]
    sliced(part, None, [], radius,
           steps=[(_clip(_clip(ring, 0, lo, True), 0, hi, False), z0, z1) for ring, z0, z1 in layers])
    section = _finger_section(y0, y1, part.thickness, ease[0], ease[1], ease[0], ease[1])
    part.solids.append(Solid([section], min(xs), lo, ACROSS))
    part.solids.append(Solid([section], hi, max(xs), ACROSS))


def _a_frame_model(cfg):
    d = a_frame_dims(cfg)
    T, Hp, F, Lf, r = d['T'], d['Hp'], d['F'], d['Lf'], d['r']
    parts = []
    down = _neg(Z)
    top = _place("TABLE_TOP", T, 0, (-d['L'] / 2, d['W'] / 2, d['H']), X, _neg(Y), down)
    ring, _ = _flat(top, top_outline(d))
    sliced(top, ring, [], r)
    parts.append(top)
    outline, inside = a_frame_panel(d)
    for xs, side in ((-1, "LEFT"), (1, "RIGHT")):
        for k in range(TRESTLE_LAYERS):
            x_face = xs * Lf / 2 - xs * k * T            # this layer's outer face
            inward = X if xs < 0 else _neg(X)
            panel = _place(f"TRESTLE_{side}_{k + 1}", T, 1, (x_face, -F / 2, Hp), Y, down, inward)
            ring, cuts = _flat(panel, outline, [c.ring() for c in inside])
            sliced(panel, ring, cuts, r)
            parts.append(panel)
    Ls = d['stretcher_len']
    for name, mt_bot in (("STRETCHER_LOW", d['low_mt_bot']), ("STRETCHER_HIGH", d['cap_mt_bot'])):
        top_z = mt_bot + d['gap'] / 2 + d['tenon_h'] + 0.5     # the tenon's top plus its shoulder
        st = _place(name, T, 0, (-Ls / 2, -T / 2, top_z), X, down, Y)
        ring, _ = _flat(st, stretcher_outline(d))
        e = min(ROUNDOVER_RADIUS, T / 2, d['tenon_h'] / 2)
        _with_tenons(st, [(ring, 0.0, T)], r, d['tenon_len'], Ls - d['tenon_len'],
                     STRETCHER_SHOULDER_IN, d['A'] - STRETCHER_SHOULDER_IN, (e, e))
        parts.append(st)
    holes = cleat_holes(d)
    for xs, side in ((-1, "LEFT"), (1, "RIGHT")):
        inner = xs * (Lf / 2 - TRESTLE_LAYERS * T)         # glued to the trestle
        x0 = inner if xs < 0 else inner - CLEAT_W_IN
        cleat = _place(f"TOP_CLEAT_{side}", T, 1, (x0, -d['cleat_len'] / 2, Hp - T), X, Y, Z)
        ring, _ = _flat(cleat, rect_outline(CLEAT_W_IN, d['cleat_len']))
        lo = (0.0, T / 2) if not cleat.flip else (T / 2, T)
        cuts = []
        for u, w in holes:
            cuts.append((circle_ring(u, w, BRACE_HOLE_DIA_IN / 2), 0.0, T, False))
            cuts.append((circle_ring(u, w, BRACE_COUNTERBORE_DIA_IN / 2), *lo, False))
        sliced(cleat, ring, cuts, r)
        parts.append(cleat)
    return Model(parts, T, ply_count(cfg['STOCK_MM']), d['L'], d['H'], d['W'])


def _waterfall_model(cfg):
    d = waterfall_dims(cfg)
    T, L, D, H, A, r = d['T'], d['L'], d['D'], d['H'], d['A'], d['r']
    parts = []
    down = _neg(Z)
    # Each jointed part's z = 0 is its inside face, as a box rail's is.
    top = Part("BENCH_TOP", T, 0, (-L / 2, -D / 2, H - T), X, Y, Z)
    _rail(top, waterfall_top_points(d), T, L - T, [], r, clear_sockets=d['gap'] > 0)
    parts.append(top)
    side = waterfall_side_points(d)
    for name, origin, ey, outward, from_back in (
            ("BENCH_SIDE_LEFT", (-L / 2 + T, D / 2, H), _neg(Y), _neg(X), True),
            ("BENCH_SIDE_RIGHT", (L / 2 - T, -D / 2, H), Y, X, False)):
        part = Part(name, T, 0, origin, down, ey, outward)
        _rail(part, side, T, H, [], r, under=[(*waterfall_side_pocket(d, from_back), T / 2)])
        parts.append(part)
    rail = _place("BACK_RAIL", T, 0, (-L / 2 + T / 2, D / 2 - RAIL_BACK_INSET_IN - T, H - T), X, down, Y)
    rail.nominal = clean_ring(rect_outline(d['rail_len'], A).ring())
    e = min(ROUNDOVER_RADIUS, T / 2, A / 2)
    rail.solids.append(Solid([_finger_section(0.0, A, T, e, e, e, e)], 0.0, d['rail_len'], ACROSS))
    parts.append(rail)
    return Model(parts, T, ply_count(cfg['STOCK_MM']), L, H, D)


def _pedestal_model(cfg):
    d = pedestal_dims(cfg)
    T, Hp, S, r = d['T'], d['Hp'], d['spread'], d['r']
    down = _neg(Z)
    top = _place("TABLE_TOP", T, 0, (-d['L'] / 2, d['W'] / 2, d['H']), X, _neg(Y), down)
    z = _face_z(top, True)
    ring, _ = _flat(top, top_outline(d))
    sliced(top, ring, [(clean_ring(pedestal_pocket(d).ring(), hole=True), *z, False)], r)
    parts = [top]
    for name, ex, toward, from_top, waist in (("PEDESTAL_PANEL_A", X, Y, True, d['waist_a']),
                                              ("PEDESTAL_PANEL_B", Y, X, False, d['waist_b'])):
        corner = tuple(-S / 2 * e - T / 2 * t for e, t in zip(ex, toward))
        part = _place(name, T, 1, (corner[0], corner[1], Hp), ex, down, toward)
        ring, _ = _flat(part, pedestal_panel(d, from_top, waist, seats=False))
        sliced(part, ring, [], r)
        parts.append(part)
    return Model(parts, T, ply_count(cfg['STOCK_MM']), d['L'], d['H'], d['W'])


def _four_leg_model(cfg):
    d = table_dims(cfg)
    T, S, Hl, A = d['T'], d['S'], d['Hl'], d['A']
    Lf, Wf, L, W, H = d['Lf'], d['Wf'], d['L'], d['W'], d['H']
    r = d['r']
    parts = []
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    neg = lambda v: tuple(-a for a in v)          # noqa: E731
    down = neg(Z)

    # The top, its upper face at the table's height.
    top = _place("TABLE_TOP", T, 0, (-L / 2, W / 2, H), X, neg(Y), down)
    ring = clean_ring(top_outline(d).ring())
    top.nominal = ring
    sliced(top, ring, [], r)
    parts.append(top)

    # The legs: three layers each, stacked across the width from the outer face inward.
    # A left leg's drawing runs +x from its outer edge, a right leg's -x, so both
    # notches face the table's middle.
    shapes = (("OUTER", leg_outer_outline(d)), ("MIDDLE", leg_middle_outline(d)), ("INNER", leg_inner_outline(d)))
    rings = {k: clean_ring(o.ring()) for k, o in shapes}
    for xs, xname in ((-1, "LEFT"), (1, "RIGHT")):
        for ys, yname in ((-1, "FRONT"), (1, "BACK")):
            ex = X if xs < 0 else neg(X)
            inward = Y if ys < 0 else neg(Y)
            for k, (layer, _) in enumerate(shapes):
                y_face = ys * Wf / 2 + (-ys) * k * T       # this layer's outer face
                part = _place(f"LEG_{yname}_{xname}_{layer}", T, 1, (xs * Lf / 2, y_face, Hl), ex, down, inward)
                part.nominal = rings[layer]
                sliced(part, rings[layer], [], r)
                parts.append(part)

    # The aprons, inner face toward the middle, pockets in it. A pocket is a step in the
    # outline through the inner half of the stock.
    def apron(name, length, tenon, corner, ex, inward, long_apron):
        part = _place(name, T, 0, corner, ex, down, inward)
        outline = apron_outline(d, length, tenon, long_apron)
        ring = clean_ring(outline.ring())
        part.nominal = ring
        layers = [(ring, 0.0, T)]
        pockets = apron_pockets(d, length, tenon)
        if pockets:
            # The pockets bite down into the top edge, which runs from (0, 0) to (length, 0).
            cut = [(0.0, 0.0)]
            for x0, x1, depth in sorted(pockets):
                cut += [(x0, 0.0), (x0, depth), (x1, depth), (x1, 0.0)]
            cut.append((length, 0.0))
            notched = cut + [p for p in outline.ring() if p[1] > 1e-9]
            z_in = _face_z(part, True)
            z_out = (0.0, T / 2) if z_in[0] > 0 else (T / 2, T)
            layers = [(ring, *z_out), (clean_ring(notched), *z_in)]
        if long_apron:
            # Its tenon lies in the leg's middle layer: the machine rounds both corners.
            sliced(part, None, [], r, steps=layers)
        else:
            # Its tenon passes through the inner layer's slot, whose round corners take
            # the two lower edges of the tenon, rounded over by hand.
            e = min(ROUNDOVER_RADIUS, T / 2, d['tenon_h'] / 2)
            _with_tenons(part, layers, r, tenon, length - tenon, 0.0, A - d['s'], (0.0, e))
        return part

    yb = Wf / 2 - T                                # each long apron's outer face
    parts.append(apron("LONG_APRON_FRONT", d['long_len'], d['tl_long'],
                       (-d['long_len'] / 2, -yb, Hl), X, Y, True))
    parts.append(apron("LONG_APRON_BACK", d['long_len'], d['tl_long'],
                       (d['long_len'] / 2, yb, Hl), neg(X), neg(Y), True))
    xb = Lf / 2 - T
    parts.append(apron("SHORT_APRON_LEFT", d['short_len'], d['tl_short'],
                       (-xb, d['short_len'] / 2, Hl), neg(Y), X, False))
    parts.append(apron("SHORT_APRON_RIGHT", d['short_len'], d['tl_short'],
                       (xb, -d['short_len'] / 2, Hl), Y, neg(X), False))

    # The braces: plates flush with the aprons' tops, counterbored from below.
    if d['braces']:
        ring = clean_ring(brace_outline(d).ring())
        holes = brace_holes(d)
        for xs, xname in ((-1, "LEFT"), (1, "RIGHT")):
            for ys, yname in ((-1, "FRONT"), (1, "BACK")):
                ex = X if xs < 0 else neg(X)
                ey = Y if ys < 0 else neg(Y)
                part = _place(f"CORNER_BRACE_{yname}_{xname}", T, 0, (xs * Lf / 2, ys * Wf / 2, Hl - T),
                              ex, ey, Z)
                part.nominal = ring
                lo = (0.0, T / 2) if not part.flip else (T / 2, T)     # the underside half
                cuts = []
                for u, w in holes:
                    cuts.append((circle_ring(u, w, BRACE_HOLE_DIA_IN / 2), 0.0, T, False))
                    cuts.append((circle_ring(u, w, BRACE_COUNTERBORE_DIA_IN / 2), *lo, False))
                sliced(part, ring, cuts, r)
                parts.append(part)

    return Model(parts, T, ply_count(cfg['STOCK_MM']), L, H, W)
