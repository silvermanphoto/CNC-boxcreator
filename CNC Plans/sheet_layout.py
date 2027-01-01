"""Sheet layout: nests the parts on 48 in wide sheets, writes the master layout that
the CAM program takes, and checks that layout for parts off a sheet or overlapping."""

import random
import re
from utils import convert_to_inches, POCKET_OVERRUN_IN
from box_parts import (CONFIG, f, STROKE_WIDTH, COLOR_HOLES, COLOR_RABBETS, COLOR_POCKETS,
                       hatch_lid_nests, bottom_hatch_lid_size_in)

SHEET_W = 48.0        # every sheet is 48 in wide
SHEET_H = 48.0        # and starts 48 in long ...
SHEET_H_LONG = 96.0   # ... growing to a full 48 x 96 in sheet when a part needs it
PART_GAP = 0.5        # between parts, and from every edge of a sheet; a pocket may run POCKET_OVERRUN_IN into it
SHEET_GAP = 4.0       # between sheets on the master layout's page
HALVES_TRIES = 1500   # nestings tried to keep every part on one side of a sheet's middle; under half a second
# How far the bit travels on Joel's Onefinity Gen 2 Elite Foreman (4 x 4). The maker gives a cutting
# area of 49 in across by 49.125 in front to back (onefinitycnc.com/product-page/gen2eliteseries,
# read 2027-01-01); the smaller figure serves both ways, since a sheet can lie either way.
MACHINE_REACH_IN = 49.0


class BinPacker:
    """Shelf packing: parts are laid in rows ("shelves") across a sheet, longest first,
    each turned whichever way fits. A 48 x 48 in sheet grows to 48 x 96 in before a new
    sheet is opened. Every part keeps `gap` from its neighbors and from all four edges of
    the sheet (CNC-28: the right and bottom edges had none, so an outside cut could run
    off the plywood).

    With `halves`, a row on a 96 in sheet that would lie across its middle goes wholly to
    one side of it where there is room (CNC-210). `order` ranks the parts, largest first."""

    def __init__(self, gap=PART_GAP, halves=False, order=max):
        self.gap = gap
        self.halves = halves
        self.order = order
        self.sheets = []     # each: {'w', 'h', 'items': [placement], 'shelves': [{'y', 'h', 'current_x'}]}
        self.unplaced = []   # CNC-11: items too big for any 48 x 96 in sheet
        self.add_sheet(SHEET_W, SHEET_H)

    def add_sheet(self, w, h):
        self.sheets.append({'w': w, 'h': h, 'items': [], 'shelves': []})

    def pack_items(self, items):
        """Place every item: {'id', 'w', 'h', ...}. Placements land in each sheet's
        'items' as {'item', 'x', 'y', 'w', 'h', 'rotated'}."""
        for item in sorted(items, key=lambda x: self.order(x['w'], x['h']), reverse=True):
            if any(self._fit_item_in_sheet(sheet, item) for sheet in self.sheets):
                continue
            if self._fit_by_growing_a_sheet(item):
                continue
            # A new sheet, grown at once if the part needs the length.
            self.add_sheet(SHEET_W, SHEET_H)
            new_sheet = self.sheets[-1]
            if self._fit_item_in_sheet(new_sheet, item):
                continue
            new_sheet['h'] = SHEET_H_LONG
            if not self._fit_item_in_sheet(new_sheet, item):
                # CNC-11: too big for any sheet. Record it for the layout check and drop
                # the empty sheet opened for it.
                self.sheets.pop()
                self.unplaced.append(item)

    def _fit_by_growing_a_sheet(self, item):
        """Try the item on each 48 x 48 in sheet grown to 48 x 96 in. A sheet the growth
        does not help goes back to 48 in, so it is not left with a phantom lower half."""
        for sheet in self.sheets:
            if abs(sheet['w'] - SHEET_W) < 0.1 and abs(sheet['h'] - SHEET_H) < 0.1:
                sheet['h'] = SHEET_H_LONG
                if self._fit_item_in_sheet(sheet, item):
                    return True
                sheet['h'] = SHEET_H
        return False

    def _fit_item_in_sheet(self, sheet, item):
        """Place the item on this sheet if it fits, turning it if need be."""
        w, h = item['w'], item['h']
        # Lying flat first (the shorter side across the shelf's height), then on end.
        orientations = [(w, h, False), (h, w, True)] if h <= w else [(h, w, True), (w, h, False)]
        if w == h:
            orientations = orientations[:1]
        gap = self.gap
        right_limit = sheet['w'] - gap + 1e-9
        bottom_limit = sheet['h'] - gap + 1e-9
        by_height = sorted(orientations, key=lambda o: o[1])

        # An existing shelf with room.
        for w_curr, h_curr, rotated in orientations:
            for s_idx, shelf in enumerate(sheet['shelves']):
                if (h_curr <= shelf['h'] and shelf['current_x'] + w_curr <= right_limit
                        and shelf['y'] + h_curr <= bottom_limit):
                    self._place_in_shelf(sheet, s_idx, w_curr, h_curr, item, rotated)
                    return True

        # Otherwise a new shelf below the last one, in the orientation that makes the
        # lower shelf. A new shelf starts at x = gap, so the part ends at gap + width.
        # Each space is where a shelf may lie, from its first inch to its last.
        spaces = [(gap, bottom_limit)]
        if self.halves and sheet['h'] > SHEET_H:
            spaces = [(gap, SHEET_H - gap + 1e-9), (SHEET_H + gap, bottom_limit)] + spaces
        for first, last in spaces:
            y_start = max([first] + [s['y'] + s['h'] + gap for s in sheet['shelves'] if s['y'] < last])
            for w_curr, h_curr, rotated in by_height:
                if y_start + h_curr <= last and gap + w_curr <= right_limit:
                    sheet['shelves'].append({'y': y_start, 'h': h_curr, 'current_x': gap})
                    self._place_in_shelf(sheet, len(sheet['shelves']) - 1, w_curr, h_curr, item, rotated)
                    return True
        return False

    def _place_in_shelf(self, sheet, shelf_idx, w, h, item, rotated):
        shelf = sheet['shelves'][shelf_idx]
        sheet['items'].append({'item': item, 'x': shelf['current_x'], 'y': shelf['y'],
                               'w': w, 'h': h, 'rotated': rotated})
        shelf['current_x'] += w + self.gap

    def plywood(self):
        """What the nesting takes: parts left out, square inches of sheet, sheets."""
        return len(self.unplaced), sum(s['w'] * s['h'] for s in self.sheets), len(self.sheets)

    def across_the_middle(self, sheets=None):
        """How many parts lie across the middle of a 96 in sheet that could lie to one side."""
        return sum(1 for s in sheets or self.sheets if s['h'] > SHEET_H for p in s['items']
                   if p['y'] < SHEET_H < p['y'] + p['h'] and max(p['w'], p['h']) <= SHEET_H - 2 * self.gap)


def nest(parts):
    """The parts nested: a BinPacker. Joel's rule (CNC-210): a piece stays on one side of the
    sheet's middle whenever that takes no more plywood, so that he cuts one half, slides the
    sheet 48 in and cuts the other. The plain nesting stays where no part crosses the middle.
    Rows by halves are tried first, then nest_in_halves, which finds what rows cannot."""
    plain = BinPacker()
    plain.pack_items(parts)
    if not plain.across_the_middle():
        return plain
    def by_halves(parts):
        """Nested by halves, ranked by the longer side as the plain nesting is, and by the shorter."""
        tries = [BinPacker(halves=True, order=order) for order in (max, min)]
        for t in tries:
            t.pack_items(parts)
        return tries

    tries = [plain] + [t for t in by_halves(parts) if all(a <= b for a, b in zip(t.plywood(), plain.plywood()))]
    # Where the whole job will not go by halves in that much plywood, one sheet of it may.
    for t in tries:
        for i, sheet in enumerate(t.sheets):
            if not t.across_the_middle([sheet]):
                continue
            for alone in by_halves([p['item'] for p in sheet['items']]):
                if (not alone.unplaced and len(alone.sheets) == 1
                        and alone.across_the_middle() < t.across_the_middle([t.sheets[i]])):
                    t.sheets[i] = alone.sheets[0]
    best = min(tries, key=lambda t: t.across_the_middle())
    return nest_in_halves(parts, best) or best


def nest_in_halves(parts, best, tries=HALVES_TRIES):
    """The parts nested in no more plywood than `best` with fewer of them across a sheet's
    middle, or None where no try does that. Here a part goes into any free rectangle of a half
    sheet, not only into a row; many orders of the parts are tried, the same ones every time.
    Parts longer than half a sheet have to cross and go first."""
    gap = best.gap
    parts = [p for p in parts if not any(p is u for u in best.unplaced)]
    halves = round(sum(s['h'] for s in best.sheets) / SHEET_H)
    lengths = [SHEET_H_LONG] * (halves // 2) + [SHEET_H] * (halves % 2)
    half_space = SHEET_H - 2 * gap + 1e-9
    long_parts = [p for p in parts if max(p['w'], p['h']) > half_space]
    short = [p for p in parts if max(p['w'], p['h']) <= half_space]
    # Two parts over half as wide as a half sheet, both ways, never share one.
    big = sum(1 for p in short if 2 * min(p['w'], p['h']) + gap > half_space)
    fewest_possible = max(0, big - halves)
    fewest, sheets = best.across_the_middle(), None

    def one_try(order, rank, outward):
        """Every part placed in turn: (sheets, parts that had to cross), or (None, the part that
        found no room). A free rectangle is (left, top, right, bottom) and holds a part and the
        gap to its right and below it. With `outward`, parts in a second half go to its far end,
        so that a part which has to cross finds the room left about the middle."""
        laid = [{'w': SHEET_W, 'h': h, 'items': [], 'shelves': []} for h in lengths]
        whole = [[(gap, gap, SHEET_W, h)] for h in lengths]
        half = [[(gap, top + gap, SHEET_W, top + SHEET_H) for top in (0.0, SHEET_H) if top < h] for h in lengths]
        crossed = []
        for part in order:
            is_long = max(part['w'], part['h']) > half_space
            for free in ((whole,) if is_long else (half, whole)):
                spot = None
                for n, rects in enumerate(free):
                    for left, top, right, bottom in rects:
                        for w, h, rotated in ((part['w'], part['h'], False), (part['h'], part['w'], True)):
                            spare_w, spare_h = right - left - w - gap, bottom - top - h - gap
                            if spare_w >= -1e-9 and spare_h >= -1e-9:
                                score = rank(n, left, top, w, h, spare_w, spare_h)
                                if spot is None or score < spot[0]:
                                    y = bottom - h - gap if outward and top >= SHEET_H else top
                                    spot = (score, n, left, y, w, h, rotated)
                if spot:
                    break
            if not spot:
                return None, [part]
            _, n, x, y, w, h, rotated = spot
            laid[n]['items'].append({'item': part, 'x': x, 'y': y, 'w': w, 'h': h, 'rotated': rotated})
            if not is_long and y < SHEET_H < y + h:
                crossed.append(part)
                if len(crossed) >= fewest:
                    return None, crossed
            for free in (whole, half):
                free[n] = _free_after(free[n], x, y, x + w + gap, y + h + gap)
        return laid, crossed

    ranks = (lambda n, x, y, w, h, sw, sh: (min(sw, sh), max(sw, sh)),        # the closest fit
             lambda n, x, y, w, h, sw, sh: (n, y >= SHEET_H, y + h, x),       # the nearest the top
             lambda n, x, y, w, h, sw, sh: (n, y >= SHEET_H, min(sw, sh)))    # the closest fit in the first half with room
    sizes = (lambda p: max(p['w'], p['h']), lambda p: min(p['w'], p['h']), lambda p: p['w'] * p['h'])
    orders = [sorted(short, key=size, reverse=True) for size in sizes]
    long_parts.sort(key=sizes[0], reverse=True)
    shuffler = random.Random(210)
    for n in range(tries):
        if fewest <= fewest_possible:
            break
        order = orders[n // len(ranks) % len(orders)]
        laid, trouble = one_try(long_parts + order, ranks[n % len(ranks)],
                                outward=n // len(ranks) % 2 == 1)
        if laid:
            fewest, sheets = len(trouble), laid
        # Next time round this order, the part that found no room goes earlier, and two others trade places.
        if n % len(ranks) == len(ranks) - 1 and len(order) > 1:
            for part in trouble:
                at = next((i for i, p in enumerate(order) if p is part), 0)
                order.insert(shuffler.randint(0, at), order.pop(at))
            i, j = shuffler.sample(range(len(order)), 2)
            order[i], order[j] = order[j], order[i]
    if sheets is None:
        return None
    packer = BinPacker(gap)
    packer.sheets = [s for s in sheets if s['items']]
    for s in packer.sheets:
        if all(p['y'] + p['h'] < SHEET_H for p in s['items']):
            s['h'] = SHEET_H
    packer.unplaced = best.unplaced
    return packer


def _free_after(rects, left, top, right, bottom):
    """The free rectangles once the one given is taken: each as large as it can be."""
    pieces = []
    for x0, y0, x1, y1 in rects:
        if left >= x1 or right <= x0 or top >= y1 or bottom <= y0:
            pieces.append((x0, y0, x1, y1))
            continue
        pieces += [r for r in ((x0, y0, left, y1), (right, y0, x1, y1), (x0, y0, x1, top), (x0, bottom, x1, y1))
                   if r[2] - r[0] > 1e-9 and r[3] - r[1] > 1e-9]
    pieces = list(dict.fromkeys(pieces))
    return [a for a in pieces if not any(b is not a and b[0] <= a[0] and b[1] <= a[1] and b[2] >= a[2] and b[3] >= a[3]
                                         for b in pieces)]


def slide_lines(sheet, bit_in):
    """Where to slide a sheet longer than the bit travels: the fewest lines across it, in inches
    from its top edge on the layout, that no part crosses and that leave each part between two
    of them within the bit's reach. The sheet's middle is used where it is clear."""
    rows = []                       # [top, bottom] of each band of parts
    for top, bottom in sorted((p['y'], p['y'] + p['h']) for p in sheet['items']):
        if rows and top < rows[-1][1]:
            rows[-1][1] = max(rows[-1][1], bottom)
        else:
            rows.append([top, bottom])
    lines = []
    start = rows[0][0] if rows else 0
    for above, row in zip(rows, rows[1:]):
        if row[1] - start + bit_in > MACHINE_REACH_IN + 1e-9:
            lines.append(SHEET_H if above[1] < SHEET_H < row[0] else (above[1] + row[0]) / 2)
            start = row[0]
    return lines


def slide_notes(sheets, bit_in):
    """A sentence for each sheet that must be slid, for the result and the shop notes (CNC-210)."""
    notes = []
    for n, sheet in enumerate(sheets, 1):
        lines = slide_lines(sheet, bit_in)
        if lines:
            at = " and ".join(f"{round(y, 2):g}" for y in lines)
            notes.append(f"Slide sheet {n} at {at} in, measured from the top of the layout. No part crosses there.")
    return notes


def reach_warnings(sizes, bit_in):
    """A sentence naming the parts too long to cut with the sheet in one place, as a list of
    one, or an empty list (CNC-209). `sizes` holds (name, width, height) in inches. A warning
    and not a layout problem: a long part can still be cut by sliding the sheet."""
    long = [name for name, w, h in sizes if max(w, h) + bit_in > MACHINE_REACH_IN + 1e-9]
    if not long:
        return []
    return [f"Parts longer than the router reaches: {', '.join(long)}. The bit travels {MACHINE_REACH_IN:g} in, and its "
            f"own width comes out of that. Move the sheet partway through the cut, or enter a smaller size."]


def reach_notes(warnings):
    """The same sentence for the end of the shop notes."""
    return "".join(f"\n{w}\n" for w in warnings if w.startswith("Parts longer than the router reaches"))


def sheet_edge_problems(sheets, margin=PART_GAP):
    """CNC-05, CNC-28: every placed part must lie inside its sheet with `margin` to spare
    on all four sides. Read from the packer's own placements."""
    problems = []
    for s_idx, sheet in enumerate(sheets):
        for p in sheet['items']:
            x1, y1 = p['x'] + p['w'], p['y'] + p['h']
            where = (f"sheet {s_idx + 1} ({sheet['w']:.0f} x {sheet['h']:.0f} in): it spans x {p['x']:.3f} to "
                     f"{x1:.3f} in, y {p['y']:.3f} to {y1:.3f} in.")
            if p['x'] < -1e-6 or p['y'] < -1e-6 or x1 > sheet['w'] + 1e-6 or y1 > sheet['h'] + 1e-6:
                problems.append(f"{p['item']['id']} runs past the edge of {where}")
            elif (p['x'] < margin - 1e-6 or p['y'] < margin - 1e-6 or
                  x1 > sheet['w'] - margin + 1e-6 or y1 > sheet['h'] - margin + 1e-6):
                problems.append(f"{p['item']['id']} sits within {margin} in of the edge of {where}")
    return problems


# The master layout's toolpaths: data-name -> stroke color, in the order they are written
# within each part. The toolpath for each is its data-name.
TOOLPATH_COLORS = {
    "OUTSIDE CUTS": "#ff00ff",
    "HOLE": "#00ffff",
    "RABBET": "#00ff00",
    "RABBET OTHER FACE": "#ff8000",     # half the stock deep, cut after the part is turned over (CNC-201)
    "COUNTERSINK": "#9900ff",           # the cleats' screw heads: a quarter of the stock deep, not half (CNC-206)
    "INSIDE WINDOW": "#ff0000",
    "SCORE": "#ffe500",
    "ROUNDOVER": "#0066ff",     # contour with no offset, 1/8 in deep, pilotless 1/8 in roundover bit
}


def toolpath_for_file(fname):
    """The toolpath a part file's shapes belong to, from the file's name; None for a file
    that is not cut. Most specific names first: HOLES_CSINK must be tested before HOLES,
    or countersink pockets are milled as through holes."""
    if "VISUALIZATION" in fname: return None
    if "ROUNDOVER" in fname: return "ROUNDOVER"
    if "PERIMETER" in fname: return "OUTSIDE CUTS"
    if "HATCH_LID" in fname: return "OUTSIDE CUTS"
    if "HOLES_THROUGH" in fname: return "HOLE"
    if fname.startswith("CLEAT_") and "HOLES_CSINK" in fname: return "COUNTERSINK"
    if "HOLES_CSINK" in fname: return "RABBET"      # a table's counterbores, half the stock deep
    if "HOLES" in fname: return "HOLE"
    if "RABBETS" in fname: return "RABBET"
    if "POCKETS" in fname: return "RABBET"
    if "SCORE" in fname: return "SCORE"
    if "HATCH_CUT" in fname: return "INSIDE WINDOW"
    if "WINDOW" in fname: return "INSIDE WINDOW"
    return None


def toolpath_for_stroke(stroke):
    """The toolpath for one shape in a lid file, which mixes cut types: holes, the step
    (and the motor pocket) and the outline are told apart by stroke color."""
    if stroke == COLOR_HOLES:
        return "HOLE"
    if stroke in (COLOR_RABBETS, COLOR_POCKETS):
        return "RABBET"
    return "OUTSIDE CUTS"


def flatten_content_elements(svg_content, transform_str):
    """The shape elements of one part file, each given the transform that places it on
    the sheet."""
    body_match = re.search(r'(?s)<svg[^>]*>(.*?)<\/svg>', svg_content)
    if not body_match:
        return []
    flat_lines = []
    for tag_str, tname in re.findall(r'(<(path|circle|rect|line|polygon|polyline)[^>]*/>)',
                                     body_match.group(1), re.DOTALL):
        if 'transform="' in tag_str:
            new_tag = re.sub(r'transform="([^"]*)"', f'transform="{transform_str} \\1"', tag_str)
        else:
            new_tag = tag_str.replace(f"<{tname}", f'<{tname} transform="{transform_str}"', 1)
        flat_lines.append(f"    {new_tag}")
    return flat_lines


def get_d_from_tag(tag_line):
    """Path data for a path, rect, circle or line element; None for anything else."""
    d_match = re.search(r'd="([^"]*)"', tag_line)
    if d_match:
        return d_match.group(1)

    def num(attr):
        return float(re.search(attr + r'="([^"]*)"', tag_line).group(1))

    if "<rect" in tag_line:
        x, y, w, h = num('x'), num('y'), num('width'), num('height')
        return f"M {x} {y} h {w} v {h} h -{w} z"
    if "<circle" in tag_line:
        cx, cy, r = num('cx'), num('cy'), num('r')
        return f"M {cx-r} {cy} a {r} {r} 0 1 0 {2*r} 0 a {r} {r} 0 1 0 -{2*r} 0"
    if "<line" in tag_line:
        return f"M {num('x1')} {num('y1')} L {num('x2')} {num('y2')}"
    return None


def _stroke_of(tag_line):
    m = re.search(r'stroke="([^"]*)"', tag_line)
    return m.group(1) if m else None


def _part(name, files, w_in, h_in, x_shift=0):
    """One thing to nest: its files, the size of the cell it needs, and how far its
    drawing sits right of the cell's left edge (corner fingers overhang a rail's body)."""
    return {'id': name, 'files': files, 'w': w_in, 'h': h_in, 'x_shift': x_shift}


def generate_master_layout(version, f_front, f_back, f_top, f_bot, f_left, f_right, geom_back, cleat_data,
                                   problems=None, extra_parts=(), slides=None):
    """The master layout: every part nested on its sheets, as one flat SVG. Each part is
    a group holding one path per toolpath, named and colored for it; there is no text.
    Layout faults (a part past a sheet edge, a part too big for any sheet) are appended
    to `problems` when a list is given. `f_front` is None for a box with no front panel
    (tilt-out bins); `extra_parts` are further parts to nest, made by _part; `slides` is
    nest_and_write's."""
    total_w = convert_to_inches(CONFIG['TOTAL_WIDTH'])
    total_h = convert_to_inches(CONFIG['TOTAL_HEIGHT'])
    box_d = convert_to_inches(CONFIG['BOX_DEPTH'])
    stock_thk = convert_to_inches(CONFIG['STOCK_THICKNESS'])

    # 1. COLLECT THE PARTS
    # Both lids are parts of their own (packed below, or nested in the window), so they
    # are kept out of the BACK panel's and BOTTOM rail's cells (CNC-01).
    f_back_cut = {k: v for k, v in f_back.items() if "HATCH_LID" not in k}
    f_bot_cut = {k: v for k, v in f_bot.items() if "BOTTOM_RAIL_HATCH_LID" not in k}
    bottom_lid_files = {k: v for k, v in f_bot.items() if "BOTTOM_RAIL_HATCH_LID" in k}

    parts_to_pack = [_part("FRONT", f_front, total_w, total_h)] if f_front else []
    parts_to_pack.append(_part("BACK", f_back_cut, total_w, total_h))

    # The top and bottom rails carry corner fingers one stock thickness beyond the body
    # at each end. They are packed on the true width, and the drawing is shifted right
    # by the overhang so the leftmost finger tip sits at the cell's edge.
    overhang = stock_thk
    w_topbot = (total_w - (2 * stock_thk)) + (2 * overhang)
    parts_to_pack.append(_part("TOP", f_top, w_topbot, box_d, x_shift=overhang))
    parts_to_pack.append(_part("BOTTOM", f_bot_cut, w_topbot, box_d, x_shift=overhang))
    parts_to_pack.append(_part("LEFT", f_left, total_h, box_d))
    parts_to_pack.append(_part("RIGHT", f_right, total_h, box_d))

    if cleat_data:
        # A cleat's files are listed by name; the SVG text is in cleat_data['svg_contents'].
        cw, ch = cleat_data['cleat_w'], cleat_data['cleat_h']
        parts_to_pack.append(_part("CLEAT_WALL", cleat_data['wall_cleat_files'], cw, ch))
        parts_to_pack.append(_part("CLEAT_BOX", cleat_data['box_cleat_files'], cw, ch))

    # The rear access lid is cut from the front window's offcut when there is room for
    # the bit around it (CNC-13); otherwise it is a part of its own.
    hatch_data = geom_back.get('hatch')
    if hatch_data:
        lid_w, lid_h = hatch_data['lid_w'], hatch_data['lid_h']
        if f_front and hatch_lid_nests(lid_w, lid_h, CONFIG):
            parts_to_pack[0]['nested_hatch'] = hatch_data
        else:
            hatch_files = {f"BACK_PANEL_HATCH_LID.v{version}.svg": hatch_data['svg_content']}
            parts_to_pack.append(_part("BACK_PANEL_HATCH_LID", hatch_files, lid_w, lid_h))

    if bottom_lid_files:
        lid_w_in, lid_h_in = bottom_hatch_lid_size_in()
        parts_to_pack.append(_part("BOTTOM_HATCH_LID", bottom_lid_files, lid_w_in, lid_h_in))
    parts_to_pack.extend(extra_parts)

    svg_contents = cleat_data.get('svg_contents', {}) if cleat_data else {}
    svg, by_toolpath = nest_and_write(parts_to_pack, f"MASTER_LAYOUT_COMBINED_v{version}", svg_contents, problems,
                                      slides, convert_to_inches(CONFIG['TOOL_D_PRIMARY']))
    return {f"MASTER_LAYOUT_COMBINED_v{version}.svg": svg, **toolpath_files(by_toolpath, version)}


def toolpath_files(by_toolpath, version):
    """The one-toolpath layouts of nest_and_write under their file names."""
    return {f"TOOLPATH_{name.replace(' ', '_')}.v{version}.svg": svg for name, svg in by_toolpath.items()}


def nest_and_write(parts_to_pack, title, svg_contents=None, problems=None, slides=None, bit_in=0.25):
    """Nest the parts (each made by _part) on their sheets and write the master layout
    as one flat SVG. Shared by the box and the table. A part's files may name an entry of
    `svg_contents` in place of their text (the cleats do). Where to slide each sheet, with a
    bit `bit_in` wide, is appended to `slides` when a list is given.

    Returns (master, by_toolpath): the layout's text, and for each toolpath in it a layout
    of that toolpath's shapes alone. A CAM program may drop the master's names and
    colors on import, so each of these can go on a layer of its own (CNC-206). All have the master's
    page and positions, and one outline of each sheet, which is not cut, to line them up."""
    svg_contents = svg_contents or {}
    # 2. NEST THEM
    packer = nest(parts_to_pack)
    if slides is not None:
        slides.extend(slide_notes(packer.sheets, bit_in))
    if problems is not None:
        problems.extend(sheet_edge_problems(packer.sheets))  # CNC-05
        for item in packer.unplaced:                          # CNC-11
            problems.append(f"{item['id']} ({item['w']:.3f} x {item['h']:.3f} in) is too big for a "
                            f"48 x 96 in sheet with {PART_GAP} in kept clear at every edge, and is "
                            f"missing from the master layout.")

    # 3. WRITE THE SVG
    # Sheets sit side by side, SHEET_GAP apart.
    # CNC-34: the page runs to the last sheet's far edge (it used to stop SHEET_GAP short
    # for every sheet after the first).
    sheet_offsets = []
    current_x = 0
    canvas_w = 1.0
    canvas_h = 1.0
    for sheet in packer.sheets:
        sheet_offsets.append(current_x)
        canvas_w = max(canvas_w, current_x + sheet['w'])
        canvas_h = max(canvas_h, sheet['h'])
        current_x += sheet['w'] + SHEET_GAP

    def page(title):
        return [f'<?xml version="1.0" encoding="UTF-8"?>',
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(canvas_w)}in" height="{f(canvas_h)}in" viewBox="0 0 {f(canvas_w)} {f(canvas_h)}">',
                f'  <title>{title}</title>']

    lines = page(title)
    shapes = {name: [] for name in TOOLPATH_COLORS}     # each toolpath's elements, as written in the master

    for s_idx, sheet in enumerate(packer.sheets):
        sheet_x_offset = sheet_offsets[s_idx]

        for p_info in sheet['items']:
            part = p_info['item']
            global_x = sheet_x_offset + p_info['x']
            global_y = p_info['y']
            rotated = p_info['rotated']
            x_shift = part['x_shift']

            # Part files are drawn with a 2 in margin; the last translate removes it.
            if rotated:
                tf = f'translate({f(global_x + part["h"])}, {f(global_y + x_shift)}) rotate(90) translate(-2.0, -2.0)'
            else:
                tf = f'translate({f(global_x + x_shift)}, {f(global_y)}) translate(-2.0, -2.0)'

            lines.append(f'  <g id="{part["id"]}" data-name="{part["id"]}">')

            # Gather every shape's path data under its toolpath.
            buffered = {name: [] for name in TOOLPATH_COLORS}
            for fname, content in part['files'].items():
                if isinstance(content, str) and content in svg_contents:
                    fname, content = content, svg_contents[content]
                file_toolpath = toolpath_for_file(fname)
                if not file_toolpath:
                    continue

                for i, line in enumerate(flatten_content_elements(content, tf)):
                    d_attr = get_d_from_tag(line)
                    if not d_attr:
                        continue
                    if "HATCH_CUT" in fname:
                        # An access-panel cut file holds, in order: 0 the through opening,
                        # 1 the shelf pocket, then the lip's screw holes. The back panel's
                        # shelf is in its outside face and its edge step in its inside face,
                        # so the shelf has a toolpath of its own (CNC-201).
                        if i == 0:
                            buffered["INSIDE WINDOW"].append(d_attr)
                        elif i == 1:
                            shelf = "RABBET OTHER FACE" if fname.startswith("BACK_PANEL") else "RABBET"
                            buffered[shelf].append(d_attr)
                        elif _stroke_of(line) == COLOR_HOLES:
                            buffered["HOLE"].append(d_attr)
                    elif "HATCH_LID" in fname:
                        buffered[toolpath_for_stroke(_stroke_of(line))].append(d_attr)
                    else:
                        buffered[file_toolpath].append(d_attr)

            # One combined path per toolpath.
            for name, d_list in buffered.items():
                if not d_list:
                    continue
                combined_d = " ".join(d_list)
                obj_id = f"{part['id']}_{name.replace(' ', '_')}"
                style = f'fill="none" stroke="{TOOLPATH_COLORS[name]}" stroke-width="{STROKE_WIDTH}"'
                lines.append(f'    <path d="{combined_d}" {style} transform="{tf}" id="{obj_id}" data-name="{name}" />')
                shapes[name].append(lines[-1])

            # A rear access lid nested in the window, centered in it. Its shapes are
            # written one by one, numbered, so the layout check can tell them from the
            # panel's own outline.
            if part.get('nested_hatch'):
                h_data = part['nested_hatch']
                element_counts = {}
                off_x = (part['w'] - h_data['lid_w']) / 2
                off_y = (part['h'] - h_data['lid_h']) / 2

                if rotated:
                    h_tf = f'translate({f(global_x + part["h"])}, {f(global_y)}) rotate(90) translate({f(off_x)}, {f(off_y)}) translate(-2.0, -2.0)'
                else:
                    h_tf = f'translate({f(global_x)}, {f(global_y)}) translate({f(off_x)}, {f(off_y)}) translate(-2.0, -2.0)'

                for line in flatten_content_elements(h_data['svg_content'], h_tf):
                    name = toolpath_for_stroke(_stroke_of(line))
                    line = re.sub(r'\s+fill="[^"]*"', '', line)
                    line = re.sub(r'\s+stroke="[^"]*"', '', line)
                    line = re.sub(r'\s+stroke-width="[^"]*"', '', line)
                    line = re.sub(r'\s+id="[^"]*"', '', line)

                    element_counts[name] = element_counts.get(name, 0) + 1
                    obj_id = f"{part['id']}_{name.replace(' ', '_')}_{element_counts[name]}"
                    style = f' fill="none" stroke="{TOOLPATH_COLORS[name]}" stroke-width="{STROKE_WIDTH}"'
                    lines.append(line.replace("/>", f'{style} id="{obj_id}" data-name="{name}" />'))
                    shapes[name].append(lines[-1])

            lines.append('  </g>')

    lines.append('</svg>')
    edges = [f'    <rect x="{f(x)}" y="{f(0)}" width="{f(sheet["w"])}" height="{f(sheet["h"])}" fill="none" '
             f'stroke="#000000" stroke-width="{STROKE_WIDTH}" id="SHEET_EDGE_{i}" data-name="SHEET EDGE" />'
             for i, (x, sheet) in enumerate(zip(sheet_offsets, packer.sheets), 1)]
    by_toolpath = {name: "\n".join(page(name) + edges + own + ['</svg>']) for name, own in shapes.items() if own}
    return "\n".join(lines), by_toolpath


def path_points(d):
    """The points an SVG path visits, in the path's own coordinates. Understands the
    commands the generator writes: M and L (absolute), h and v (relative lengths, used
    for rectangles), a and A (arcs, by their end point) and z."""
    points = []
    x = y = 0.0
    tokens = re.findall(r'[MLHVAZmlhvaz]|-?\d+\.?\d*(?:[eE][-+]?\d+)?', d)
    i = 0
    cmd = None
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in 'zZ':
                continue
        if cmd in 'ML':
            x, y = float(tokens[i]), float(tokens[i + 1]); i += 2
        elif cmd in 'ml':
            x, y = x + float(tokens[i]), y + float(tokens[i + 1]); i += 2
        elif cmd == 'H':
            x = float(tokens[i]); i += 1
        elif cmd == 'h':
            x += float(tokens[i]); i += 1
        elif cmd == 'V':
            y = float(tokens[i]); i += 1
        elif cmd == 'v':
            y += float(tokens[i]); i += 1
        elif cmd == 'A':
            x, y = float(tokens[i + 5]), float(tokens[i + 6]); i += 7
        elif cmd == 'a':
            x, y = x + float(tokens[i + 5]), y + float(tokens[i + 6]); i += 7
        else:
            raise ValueError(f"Unreadable path data near '{tokens[i]}' in: {d[:60]}")
        points.append((x, y))
    return points


def outline_box(d, transform):
    """Where an outline lands on the master layout: (min x, min y, max x, max y) in
    inches, after the part's transform `translate(a, b) [rotate(90)] translate(c, e)`.
    None when the transform is not in that form."""
    tvals = re.findall(r'translate\(([-\d.]+),\s*([-\d.]+)\)', transform)
    pts = path_points(d)
    if len(tvals) < 2 or not pts:
        return None
    (a, b), (c, e) = (float(tvals[0][0]), float(tvals[0][1])), (float(tvals[1][0]), float(tvals[1][1]))
    pts = [(x + c, y + e) for x, y in pts]
    if 'rotate(90)' in transform:
        pts = [(-y, x) for x, y in pts]
    pts = [(x + a, y + b) for x, y in pts]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def verify_dimensions(master_svg, config, extra_problems=None):
    """The layout check quoted in the result dialog. Reads each part's shapes back
    from the master layout and fails if a part has geometry off the sheet, if any shape of
    one part reaches another's, or if a part's outside cut is more than one outline (CNC-01: a second
    outline is stray geometry that cuts a slot through the part). Problems the caller
    found (a part at a sheet edge, a part too big to place) fail it too, and so does any
    shape of a part that reaches outside that part's outside cut (CNC-101).
    Returns (passed, report).

    A lid nested in the front window carries a numbered id (..._OUTSIDE_CUTS_<n>) and is
    left out on purpose: it sits inside its parent's outline.
    CNC-31: outlines are measured by walking the path. Reading every number as an x,y
    pair took a rectangle's width and height for a second corner, so a 32 x 4 in cleat
    was checked as 30 x 2 in."""
    problems = list(extra_problems or [])
    if not isinstance(master_svg, str) or "<svg" not in master_svg:
        if problems:
            return False, "LAYOUT CHECK FAILED:\n  - " + "\n  - ".join(problems)
        return True, "Verification skipped (no master layout to check)."

    parts = {}
    outlines = {}       # each part's outside cut alone
    features = []       # (part, toolpath, box) for every other shape
    toolpaths = "|".join(name.replace(' ', '_') for name in TOOLPATH_COLORS)
    for d, tf, part, name in re.findall(
            rf'<path d="([^"]*)" [^>]*transform="([^"]*)" id="(\w+?)_({toolpaths})"', master_svg):
        n_outlines = d.count("M ")
        if name == "OUTSIDE_CUTS" and n_outlines > 1:
            problems.append(f"{part} holds {n_outlines} separate outlines; a part's outside cut must be a single outline.")
        box = outline_box(d, tf)
        if box:
            had = parts.get(part, box)
            parts[part] = tuple(min(p) for p in zip(had[:2], box[:2])) + tuple(max(p) for p in zip(had[2:], box[2:]))
            if name == "OUTSIDE_CUTS":
                outlines[part] = box
            else:
                features.append((part, name, box))

    # CNC-101: a hole, pocket, rebate, window or score that reaches past its own part's
    # outside cut is cut into a neighbor or into bare sheet. A pocket that runs out through
    # an edge may pass it by POCKET_OVERRUN_IN, as the table and bin parts draw them.
    for part, name, box in features:
        o = outlines.get(part)
        tol = POCKET_OVERRUN_IN + 1e-4 if name == "RABBET" else 1e-4
        if o and (box[0] < o[0] - tol or box[1] < o[1] - tol or box[2] > o[2] + tol or box[3] > o[3] + tol):
            problems.append(f"{part}'s {name.replace('_', ' ').lower()} shapes reach outside its outline.")

    if not parts and not problems:
        return True, "Verification: no parts found to check."

    for k, v in parts.items():
        if v[0] < -1e-6 or v[1] < -1e-6:
            problems.append(f"{k} extends off-sheet (min corner {v[0]:.3f}, {v[1]:.3f}).")

    keys = list(parts)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            A, B = parts[keys[i]], parts[keys[j]]
            if not (A[2] <= B[0] + 1e-6 or B[2] <= A[0] + 1e-6 or
                    A[3] <= B[1] + 1e-6 or B[3] <= A[1] + 1e-6):
                problems.append(f"{keys[i]} overlaps {keys[j]} on the sheet.")

    if problems:
        return False, "LAYOUT CHECK FAILED:\n  - " + "\n  - ".join(problems)
    return True, f"Layout check passed: {len(parts)} parts, none off-sheet, no overlaps."
