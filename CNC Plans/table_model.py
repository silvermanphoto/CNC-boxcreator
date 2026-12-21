"""The table as 3D parts, for the Wood view. Engine side: no window, no graphics.

build_table_model(settings) makes a box_model.Model from the same outlines the table's
cut files are drawn from (table_parts), so the Wood view draws a table exactly as it
draws a box. Lengths are inches; the table stands on z = 0, centered on x and y, with
its length along x and its front at -y.

As in the box's model, an inside corner the cut files leave square is rounded to the
bit's radius here: a pocket's floor corners and the small corners where a dogbone meets
its edges. Pockets are half the stock deep, as Carbide Create is set to cut them.
"""

from box_model import Part, Model, Solid, sliced, clean_ring, rect_ring, circle_ring, ply_count
from table_parts import (PEDESTAL, C_TABLE, pedestal_dims, pedestal_panel, pedestal_pocket, c_table_dims,
                         FOUR_LEG, A_FRAME, WATERFALL, TRESTLE_LAYERS, CLEAT_W_IN, RAIL_BACK_INSET_IN,
                         a_frame_dims, a_frame_panel, stretcher_outline, cleat_holes,
                         waterfall_dims, waterfall_top_outline, waterfall_side_outline, waterfall_side_pocket,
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
    if style == C_TABLE:
        return _c_table_model(cfg)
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
        sliced(st, ring, [], r)
        parts.append(st)
    holes = cleat_holes(d)
    for xs, side in ((-1, "LEFT"), (1, "RIGHT")):
        inner = xs * (Lf / 2 - TRESTLE_LAYERS * T - 1 / 32)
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
    top = _place("BENCH_TOP", T, 0, (-L / 2, D / 2, H), X, _neg(Y), down)
    ring, _ = _flat(top, waterfall_top_outline(d))
    sliced(top, ring, [], r)
    parts.append(top)
    side = waterfall_side_outline(d)
    for name, corner, ex, inward, from_back in (
            ("BENCH_SIDE_LEFT", (-L / 2, D / 2, H), _neg(Y), X, True),
            ("BENCH_SIDE_RIGHT", (L / 2, -D / 2, H), Y, _neg(X), False)):
        part = _place(name, T, 1, corner, ex, down, inward)
        x0, x1, y0, y1 = waterfall_side_pocket(d, from_back)
        z = _face_z(part, True)
        ring, cuts = _flat(part, side, half_cuts=[(rect_ring(x0, y0, x1 - x0, y1 - y0), *z)])
        sliced(part, ring, cuts, r)
        parts.append(part)
    rail = _place("BACK_RAIL", T, 0, (-L / 2 + T / 2, D / 2 - RAIL_BACK_INSET_IN - T, H - T), X, down, Y)
    ring, _ = _flat(rail, rect_outline(d['rail_len'], A))
    sliced(rail, ring, [], r)
    parts.append(rail)
    return Model(parts, T, ply_count(cfg['STOCK_MM']), L, H, D)


def _pedestal_model(cfg):
    d = pedestal_dims(cfg)
    T, Hp, S, r = d['T'], d['Hp'], d['spread'], d['r']
    down = _neg(Z)
    top = _place("TABLE_TOP", T, 0, (-d['L'] / 2, d['W'] / 2, d['H']), X, _neg(Y), down)
    z = _face_z(top, True)
    ring, cuts = _flat(top, top_outline(d), half_cuts=[(pedestal_pocket(d).ring(), *z)])
    sliced(top, ring, cuts, r)
    parts = [top]
    for name, ex, toward, from_top, waist in (("PEDESTAL_PANEL_A", X, Y, True, d['waist_a']),
                                              ("PEDESTAL_PANEL_B", Y, X, False, d['waist_b'])):
        corner = tuple(-S / 2 * e - T / 2 * t for e, t in zip(ex, toward))
        part = _place(name, T, 1, (corner[0], corner[1], Hp), ex, down, toward)
        ring, _ = _flat(part, pedestal_panel(d, from_top, waist))
        sliced(part, ring, [], r)
        parts.append(part)
    return Model(parts, T, ply_count(cfg['STOCK_MM']), d['L'], d['H'], d['W'])


def _c_table_model(cfg):
    d = c_table_dims(cfg)
    T, Lc, Wc, Hc, r = d['T'], d['Lc'], d['Wc'], d['Hc'], d['r']
    parts = []
    # Drawn with its length (the height) along x and the joint along y: turn it so.
    upright = _place("C_UPRIGHT", T, 0, (-Lc / 2, Wc / 2, 0.0), Z, X, _neg(Y))
    ring, _ = _flat(upright, waterfall_top_outline(d))
    sliced(upright, ring, [], r)
    parts.append(upright)
    plate = waterfall_side_outline(d)
    for name, z0, toward in (("C_TOP", Hc, _neg(Z)), ("C_BASE", 0.0, Z)):
        part = _place(name, T, 1, (-Lc / 2, Wc / 2, z0), X, _neg(Y), toward)
        ring, _ = _flat(part, plate)
        sliced(part, ring, [], r)
        parts.append(part)
    return Model(parts, T, ply_count(cfg['STOCK_MM']), Lc, Hc, Wc)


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
    def apron(name, length, tenon, corner, ex, inward):
        part = _place(name, T, 0, corner, ex, down, inward)
        outline = apron_outline(d, length, tenon)
        ring = clean_ring(outline.ring())
        part.nominal = ring
        pockets = apron_pockets(d, length, tenon)
        if not pockets:
            sliced(part, ring, [], r)
            return part
        # The pockets bite down into the top edge, which runs from (0, 0) to (length, 0).
        cut = [(0.0, 0.0)]
        for x0, x1, depth in sorted(pockets):
            cut += [(x0, 0.0), (x0, depth), (x1, depth), (x1, 0.0)]
        cut.append((length, 0.0))
        notched = cut + [p for p in outline.ring() if p[1] > 1e-9]
        z_in = _face_z(part, True)
        z_out = (0.0, T / 2) if z_in[0] > 0 else (T / 2, T)
        sliced(part, None, [], r, steps=[(ring, *z_out), (clean_ring(notched), *z_in)])
        return part

    yb = Wf / 2 - T                                # each long apron's outer face
    parts.append(apron("LONG_APRON_FRONT", d['long_len'], d['tl_long'],
                       (-d['long_len'] / 2, -yb, Hl), X, Y))
    parts.append(apron("LONG_APRON_BACK", d['long_len'], d['tl_long'],
                       (d['long_len'] / 2, yb, Hl), neg(X), neg(Y)))
    xb = Lf / 2 - T
    parts.append(apron("SHORT_APRON_LEFT", d['short_len'], d['tl_short'],
                       (-xb, d['short_len'] / 2, Hl), neg(Y), X))
    parts.append(apron("SHORT_APRON_RIGHT", d['short_len'], d['tl_short'],
                       (xb, -d['short_len'] / 2, Hl), Y, neg(X)))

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
