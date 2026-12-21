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
from table_parts import (table_dims, top_outline, leg_outer_outline, leg_middle_outline,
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
