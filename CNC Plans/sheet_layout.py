"""Sheet layout: nests the parts on 48 in wide sheets, writes the master layout that
Carbide Create mills from, and checks that layout for parts off a sheet or overlapping."""

import re
from utils import convert_to_inches
from box_parts import (CONFIG, f, STROKE_WIDTH, COLOR_HOLES, COLOR_RABBETS, COLOR_POCKETS,
                       hatch_lid_nests, bottom_hatch_lid_size_in)

SHEET_W = 48.0        # every sheet is 48 in wide
SHEET_H = 48.0        # and starts 48 in long ...
SHEET_H_LONG = 96.0   # ... growing to a full 48 x 96 in sheet when a part needs it
PART_GAP = 0.5        # between parts, and from a sheet's top and left edges
SHEET_GAP = 4.0       # between sheets on the master layout's page


class BinPacker:
    """Shelf packing: parts are laid in rows ("shelves") across a sheet, longest first,
    each turned whichever way fits. A 48 x 48 in sheet grows to 48 x 96 in before a new
    sheet is opened."""

    def __init__(self, gap=PART_GAP):
        self.gap = gap
        self.sheets = []     # each: {'w', 'h', 'items': [placement], 'shelves': [{'y', 'h', 'current_x'}]}
        self.unplaced = []   # CNC-11: items too big for any 48 x 96 in sheet
        self.add_sheet(SHEET_W, SHEET_H)

    def add_sheet(self, w, h):
        self.sheets.append({'w': w, 'h': h, 'items': [], 'shelves': []})

    def pack_items(self, items):
        """Place every item: {'id', 'w', 'h', ...}. Placements land in each sheet's
        'items' as {'item', 'x', 'y', 'w', 'h', 'rotated'}."""
        for item in sorted(items, key=lambda x: max(x['w'], x['h']), reverse=True):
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

        # An existing shelf with room.
        for w_curr, h_curr, rotated in orientations:
            if w_curr > sheet['w'] or h_curr > sheet['h']:
                continue
            for s_idx, shelf in enumerate(sheet['shelves']):
                if h_curr <= shelf['h'] and shelf['current_x'] + w_curr <= sheet['w']:
                    self._place_in_shelf(sheet, s_idx, w_curr, h_curr, item, rotated)
                    return True

        # Otherwise a new shelf below the last one, in the orientation that makes the
        # lower shelf. A new shelf starts at x = gap, so the part ends at gap + width.
        if sheet['shelves']:
            last_shelf = sheet['shelves'][-1]
            y_start = last_shelf['y'] + last_shelf['h'] + gap
        else:
            y_start = gap
        for w_curr, h_curr, rotated in sorted(orientations, key=lambda o: o[1]):
            if y_start + h_curr <= sheet['h'] and gap + w_curr <= sheet['w']:
                sheet['shelves'].append({'y': y_start, 'h': h_curr, 'current_x': gap})
                self._place_in_shelf(sheet, len(sheet['shelves']) - 1, w_curr, h_curr, item, rotated)
                return True
        return False

    def _place_in_shelf(self, sheet, shelf_idx, w, h, item, rotated):
        shelf = sheet['shelves'][shelf_idx]
        sheet['items'].append({'item': item, 'x': shelf['current_x'], 'y': shelf['y'],
                               'w': w, 'h': h, 'rotated': rotated})
        shelf['current_x'] += w + self.gap


def sheet_edge_problems(sheets):
    """CNC-05: every placed part must lie inside its sheet. Uses the packer's own
    placements (the SVG parse in verify_dimensions misreads rectangles)."""
    problems = []
    for s_idx, sheet in enumerate(sheets):
        for p in sheet['items']:
            x1, y1 = p['x'] + p['w'], p['y'] + p['h']
            if p['x'] < -1e-6 or p['y'] < -1e-6 or x1 > sheet['w'] + 1e-6 or y1 > sheet['h'] + 1e-6:
                problems.append(f"{p['item']['id']} runs past the edge of sheet {s_idx + 1} "
                                f"({sheet['w']:.0f} x {sheet['h']:.0f} in): it spans x {p['x']:.3f} to {x1:.3f} in, "
                                f"y {p['y']:.3f} to {y1:.3f} in.")
    return problems


# The master layout's toolpaths: data-name -> stroke color, in the order they are written
# within each part. Carbide Create's toolpath for each is its data-name.
TOOLPATH_COLORS = {
    "OUTSIDE CUTS": "#ff00ff",
    "HOLE": "#00ffff",
    "RABBET": "#00ff00",
    "INSIDE WINDOW": "#ff0000",
    "SCORE": "#ffe500",
}


def toolpath_for_file(fname):
    """The toolpath a part file's shapes belong to, from the file's name; None for a file
    that is not cut. Most specific names first: HOLES_CSINK must be tested before HOLES,
    or countersink pockets are milled as through holes."""
    if "VISUALIZATION" in fname: return None
    if "PERIMETER" in fname: return "OUTSIDE CUTS"
    if "HATCH_LID" in fname: return "OUTSIDE CUTS"
    if "HOLES_THROUGH" in fname: return "HOLE"
    if "HOLES_CSINK" in fname: return "RABBET"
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


def generate_master_carbide_layout(version, f_front, f_back, f_top, f_bot, f_left, f_right, geom_back, cleat_data, problems=None):
    """The master layout: every part nested on its sheets, as one flat SVG. Each part is
    a group holding one path per toolpath, named and colored for it; there is no text.
    Layout faults (a part past a sheet edge, a part too big for any sheet) are appended
    to `problems` when a list is given."""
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

    parts_to_pack = [_part("FRONT", f_front, total_w, total_h),
                     _part("BACK", f_back_cut, total_w, total_h)]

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
        if hatch_lid_nests(lid_w, lid_h, CONFIG):
            parts_to_pack[0]['nested_hatch'] = hatch_data
        else:
            hatch_files = {f"BACK_PANEL_HATCH_LID.v{version}.svg": hatch_data['svg_content']}
            parts_to_pack.append(_part("BACK_PANEL_HATCH_LID", hatch_files, lid_w, lid_h))

    if bottom_lid_files:
        lid_w_in, lid_h_in = bottom_hatch_lid_size_in()
        parts_to_pack.append(_part("BOTTOM_HATCH_LID", bottom_lid_files, lid_w_in, lid_h_in))

    # 2. NEST THEM
    packer = BinPacker(gap=PART_GAP)
    packer.pack_items(parts_to_pack)
    if problems is not None:
        problems.extend(sheet_edge_problems(packer.sheets))  # CNC-05
        for item in packer.unplaced:                          # CNC-11
            problems.append(f"{item['id']} ({item['w']:.3f} x {item['h']:.3f} in) is too big for a "
                            f"48 x 96 in sheet and is missing from the master layout.")

    # 3. WRITE THE SVG
    # Sheets sit side by side, SHEET_GAP apart.
    total_canvas_w = 0
    max_canvas_h = 0
    sheet_offsets = []
    current_x = 0
    for sheet in packer.sheets:
        sheet_offsets.append(current_x)
        total_canvas_w += sheet['w']
        max_canvas_h = max(max_canvas_h, sheet['h'])
        current_x += sheet['w'] + SHEET_GAP
    canvas_w = max(total_canvas_w, 1.0)
    canvas_h = max(max_canvas_h, 1.0)

    lines = []
    lines.append(f'<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(canvas_w)}in" height="{f(canvas_h)}in" viewBox="0 0 {f(canvas_w)} {f(canvas_h)}">')
    lines.append(f'  <title>MASTER_LAYOUT_COMBINED_v{version}</title>')

    svg_contents = cleat_data.get('svg_contents', {}) if cleat_data else {}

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
                    content = svg_contents[content]
                file_toolpath = toolpath_for_file(fname)
                if not file_toolpath:
                    continue

                for i, line in enumerate(flatten_content_elements(content, tf)):
                    d_attr = get_d_from_tag(line)
                    if not d_attr:
                        continue
                    if "HATCH_CUT" in fname:
                        # An access-panel cut file holds, in order: 0 the through opening,
                        # 1 the shelf pocket, then the lip's screw holes.
                        if i == 0:
                            buffered["INSIDE WINDOW"].append(d_attr)
                        elif i == 1:
                            buffered["RABBET"].append(d_attr)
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

            lines.append('  </g>')

    lines.append('</svg>')

    return {f"MASTER_LAYOUT_COMBINED_v{version}.svg": "\n".join(lines)}


def verify_dimensions(master_svg, config, extra_problems=None):
    """
    M1 FIX: real post-generation check on the master layout (regression net for C1).
    Parses each part's OUTSIDE-CUT perimeter, applies its transform, and asserts that
    (a) no part has geometry off-sheet (negative coordinates) and (b) no two parts'
    perimeters overlap. Returns (True/False, human-readable report).
    Nested elements carry an id suffix (..._OUTSIDE_CUTS_<n>) and are intentionally
    excluded, since a nested hatch lid legitimately sits inside its parent's window.
    CNC-05: problems found by the caller (parts placed past a sheet edge) fail it too.
    """
    problems = list(extra_problems or [])
    if not isinstance(master_svg, str) or "<svg" not in master_svg:
        if problems:
            return False, "LAYOUT CHECK FAILED:\n  - " + "\n  - ".join(problems)
        return True, "Verification skipped (no master layout to check)."

    parts = {}
    for d, tf, pid in re.findall(
            r'<path d="([^"]*)" [^>]*transform="([^"]*)" id="(\w+_OUTSIDE_CUTS)"', master_svg):
        # CNC-01: a part's outside cut must be one closed outline. A second outline on the
        # same path is stray geometry (it cuts a slot through the part), so fail it.
        n_outlines = d.count("M ")
        if n_outlines > 1:
            problems.append(f"{pid} holds {n_outlines} separate outlines; a part's outside cut must be a single outline.")
        nums = [float(x) for x in re.findall(r'-?\d+\.?\d*', d)]
        if len(nums) < 4:
            continue
        tvals = re.findall(r'translate\(([-\d.]+),\s*([-\d.]+)\)', tf)
        if len(tvals) < 2:
            continue
        rotated = 'rotate(90)' in tf
        (a, b) = float(tvals[0][0]), float(tvals[0][1])
        (c, e) = float(tvals[1][0]), float(tvals[1][1])
        pts = list(zip(nums[0::2], nums[1::2]))
        pts = [(x + c, y + e) for x, y in pts]
        if rotated:
            pts = [(-y, x) for x, y in pts]
        pts = [(x + a, y + b) for x, y in pts]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        parts[pid] = (min(xs), min(ys), max(xs), max(ys))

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
