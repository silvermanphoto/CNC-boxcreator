"""Table Creator's front door, like box_build is the box's:

  1. table_config_from_form   the table form's values become settings plus warnings
  2. build_table              every output file, built in memory
  3. generate_table           the files written into a new "Table SVGs vN" folder

The table's settings are inches throughout (keys end _IN), except STOCK_MM, which the
Wood view uses to count the plies. Nothing here imports the window or Tk."""

import json
import math
import re

from box_build import Build, InputError, require_output_folder, set_mac_label
from sheet_layout import _part, nest_and_write, verify_dimensions
from table_parts import (generate_table_parts, table_dims, brace_problem, LEG_LAYERS,
                         LEAST_APRON_SPAN_IN, LEAST_TENON_HEIGHT_IN, LEAST_LEG_BELOW_APRON_IN,
                         TENON_SHOULDER_IN, BRACE_COUNTERBORE_DIA_IN)

# The table form's fields: name -> starting value, as box_build.FORM_DEFAULTS. Every
# name starts with table_, so the box's and the table's fields share one settings file.
TABLE_FORM_DEFAULTS = {
    'table_length': "42.0", 'table_length_unit': "in",
    'table_width': "24.0", 'table_width_unit': "in",
    'table_height': "30.0", 'table_height_unit': "in",
    'table_stock': "18.0", 'table_stock_unit': "mm",        # 3/4 in Baltic birch measures about 18 mm
    'table_tool': "0.25",                                   # router bit, always inches
    'table_glue_gap': "0.01", 'table_glue_gap_unit': "in",
    'table_overhang': "1.5", 'table_overhang_unit': "in",
    'table_apron_h': "4.0", 'table_apron_h_unit': "in",
    'table_corner_r': "0.5", 'table_corner_r_unit': "in",
    'table_braces': True,
}

TABLE_FIELD_LABELS = {
    'table_length': "Length", 'table_width': "Width", 'table_height': "Height",
    'table_stock': "Stock Thickness", 'table_tool': "Router Bit", 'table_glue_gap': "Glue Gap",
    'table_overhang': "Top Overhang", 'table_apron_h': "Apron Height",
    'table_corner_r': "Corner Radius",
}


def _label(name):
    return TABLE_FIELD_LABELS.get(name, name)


def _inches(values, name):
    """One field in inches. Blank reads as 0. The Router Bit has no unit field: inches."""
    raw = str(values[name]).strip()
    if not raw:
        return 0.0
    try:
        val = float(raw)
    except ValueError:
        val = float('nan')
    if val != val or val in (float('inf'), float('-inf')):
        raise InputError(f"{_label(name)} is not a number: '{raw}'. "
                         f"Check for a typo such as a second decimal point.")
    unit = values.get(name + '_unit', "in")
    return val / 25.4 if unit == "mm" else val


def _most(limit_in):
    """A limit written for a message, rounded down to the thousandth."""
    return f"{math.floor(round(limit_in * 1000, 6) - 1e-6) / 1000:.3f} in"


def table_config_from_form(values):
    """Turn the table form's values into (settings, warnings). A table that cannot be
    built raises InputError naming the field; a corner brace that does not fit is left
    out with a warning."""
    for name in ('table_length', 'table_width', 'table_height', 'table_stock', 'table_tool', 'table_apron_h'):
        if _inches(values, name) <= 0:
            what = "is blank" if not str(values[name]).strip() else "must be above zero"
            raise InputError(f"{_label(name)} {what}. Enter a size above zero.")
    cfg = {
        'LENGTH_IN': _inches(values, 'table_length'),
        'WIDTH_IN': _inches(values, 'table_width'),
        'HEIGHT_IN': _inches(values, 'table_height'),
        'STOCK_IN': _inches(values, 'table_stock'),
        'TOOL_D_IN': _inches(values, 'table_tool'),
        'GLUE_GAP_IN': _inches(values, 'table_glue_gap'),
        'OVERHANG_IN': _inches(values, 'table_overhang'),
        'APRON_H_IN': _inches(values, 'table_apron_h'),
        'CORNER_R_IN': _inches(values, 'table_corner_r'),
        'BRACES': bool(values['table_braces']),
    }
    cfg['STOCK_MM'] = cfg['STOCK_IN'] * 25.4
    warnings = []
    T = cfg['STOCK_IN']
    S = LEG_LAYERS * T

    # The length is along the long aprons; a table entered wider than long is turned.
    if cfg['WIDTH_IN'] > cfg['LENGTH_IN']:
        raise InputError(f"{_label('table_width')} ({cfg['WIDTH_IN']:.3f} in) is more than the "
                         f"{_label('table_length')} ({cfg['LENGTH_IN']:.3f} in). Enter the longer side as the Length.")
    for name, key in (('table_glue_gap', 'GLUE_GAP_IN'), ('table_overhang', 'OVERHANG_IN'),
                      ('table_corner_r', 'CORNER_R_IN')):
        if cfg[key] < 0:
            raise InputError(f"{_label(name)} must be zero or more.")
    if cfg['GLUE_GAP_IN'] >= T / 4:
        raise InputError(f"{_label('table_glue_gap')} ({cfg['GLUE_GAP_IN']:.4f} in) must be less than a quarter of the "
                         f"Stock Thickness ({T / 4:.4f} in). Check its in/mm switch.")

    # The legs must leave room for an apron between them on both sides.
    for name, key in (('table_length', 'LENGTH_IN'), ('table_width', 'WIDTH_IN')):
        least = 2 * cfg['OVERHANG_IN'] + 2 * S + LEAST_APRON_SPAN_IN
        if cfg[key] < least - 1e-9:
            raise InputError(f"{_label(name)} ({cfg[key]:.3f} in) leaves less than {LEAST_APRON_SPAN_IN:g} in of apron "
                             f"between the legs. Enter at least {least:.3f} in, or a smaller Top Overhang.")

    # The apron: a tenon at least an inch high above its shoulder, and leg below it.
    leg = cfg['HEIGHT_IN'] - T
    least_apron = TENON_SHOULDER_IN + LEAST_TENON_HEIGHT_IN
    if cfg['APRON_H_IN'] < least_apron - 1e-9:
        raise InputError(f"{_label('table_apron_h')} ({cfg['APRON_H_IN']:.3f} in) leaves the tenons less than "
                         f"{LEAST_TENON_HEIGHT_IN:g} in high. Enter at least {least_apron:.3f} in.")
    if cfg['APRON_H_IN'] > leg - LEAST_LEG_BELOW_APRON_IN + 1e-9:
        if leg - LEAST_LEG_BELOW_APRON_IN < least_apron:
            raise InputError(f"{_label('table_height')} ({cfg['HEIGHT_IN']:.3f} in) is too low for legs and aprons. "
                             f"Enter at least {T + LEAST_LEG_BELOW_APRON_IN + least_apron:.3f} in.")
        raise InputError(f"{_label('table_apron_h')} ({cfg['APRON_H_IN']:.3f} in) leaves less than "
                         f"{LEAST_LEG_BELOW_APRON_IN:g} in of leg under the aprons. "
                         f"Enter {_most(leg - LEAST_LEG_BELOW_APRON_IN)} or less.")

    # A rounded corner of the top must still cover the leg's outer corner.
    o, R = cfg['OVERHANG_IN'], cfg['CORNER_R_IN']
    most_r = o / (1 - 1 / math.sqrt(2))
    if R > most_r + 1e-9:
        raise InputError(f"{_label('table_corner_r')} ({R:.3f} in) cuts the top's corner back past the leg's corner. "
                         f"Enter {_most(most_r)} or less, or a larger Top Overhang.")
    if R > min(cfg['LENGTH_IN'], cfg['WIDTH_IN']) / 2:
        raise InputError(f"{_label('table_corner_r')} ({R:.3f} in) is more than half the top's width.")

    # The bit must enter the inner layer's slot, which is one stock thickness wide.
    if cfg['TOOL_D_IN'] > T + cfg['GLUE_GAP_IN'] + 1e-9:
        warnings.append(f"The {_label('table_tool')} ({cfg['TOOL_D_IN']:.4g} in) is wider than the slot in each leg's "
                        f"inner layer ({T + cfg['GLUE_GAP_IN']:.3f} in), so it cannot cut it. Use a smaller bit.")

    if cfg['BRACES']:
        problem = brace_problem(cfg)
        if problem:
            warnings.append(f"Corner braces left out: {problem}. Fix the top with tabletop fasteners instead.")
            cfg['BRACES'] = False
    return cfg, warnings


def assembly_notes(cfg, d, version, sheets_report):
    """The shop notes written beside the cut files: what each part is, which face goes
    up on the machine, and the order of the glue-up."""
    T, S = d['T'], d['S']
    lines = [
        f"TABLE v{version}: {d['L']:.3f} x {d['W']:.3f} in top, {d['H']:.3f} in high, "
        f"Baltic birch {cfg['STOCK_MM']:.2f} mm ({T:.4f} in) thick",
        "",
        "CUT LIST",
        f"  1  TABLE_TOP          {d['L']:.3f} x {d['W']:.3f} in, corners rounded {d['R']:.3f} in",
        f"  4  LEG_OUTER_LAYER    {S:.3f} x {d['Hl']:.3f} in, plain",
        f"  4  LEG_MIDDLE_LAYER   {S:.3f} x {d['Hl']:.3f} in, notch for the long apron's tenon",
        f"  4  LEG_INNER_LAYER    {S:.3f} x {d['Hl']:.3f} in, slot for the short apron's tenon",
        f"  2  LONG_APRON         {d['long_len']:.3f} x {d['A']:.3f} in, tenons {d['tl_long']:.3f} in long",
        f"  2  SHORT_APRON        {d['short_len']:.3f} x {d['A']:.3f} in, tenons {d['tl_short']:.3f} in long",
    ]
    if d['braces']:
        lines.append("  4  CORNER_BRACE       two counterbored screw holes each")
    lines += [
        "",
        "TOOLPATHS (the master layout's data-names)",
        "  OUTSIDE CUTS  every outline, through the stock, with tabs",
        "  RABBET        the aprons' brace pockets and the braces' counterbores, half the stock deep",
        "  HOLE          the braces' screw holes, through",
        "  Mortise and shoulder corners carry dogbones for the Router Bit, so square parts seat fully.",
        "",
        "FACE UP ON THE MACHINE",
        "  Aprons: inner face up (the brace pockets are on it).",
        "  Braces: underside up (the counterbores are on it). A brace is the same either way round.",
        "  Leg layers and top: either face; put the best face of the outer layers and the top up.",
        "",
        "GLUE-UP",
        "  1. Each leg: outer, middle, inner layer, edges and top ends flush. The middle layer's notch",
        "     faces the table's middle along its length; the inner layer goes toward the table's middle",
        "     across its width. Clamp flat and check the mortises stay clean of squeeze-out.",
        "  2. The two ends: a short apron into the inner-layer slots of two legs. Then the long aprons",
        "     into the middle-layer notches. Tops of aprons flush with the tops of the legs.",
    ]
    if d['braces']:
        lines += [
            "  3. A brace into the two pockets at each corner, glued, flush with the aprons' tops.",
            f"  4. Top face down on a blanket, base upside down on it, centered with {d['o']:.3f} in overhang;",
            f"     #8 pan head screws up through the braces, {T / 2 + 0.6 * T:.2f} in long at most "
            f"(half the stock of brace plus {0.6 * T:.2f} in into the top); 3/4 in screws suit 18 mm stock.",
            f"     The counterbores are {BRACE_COUNTERBORE_DIA_IN} in across.",
        ]
    else:
        lines.append("  3. Fix the top with tabletop fasteners or blocks screwed to the aprons.")
    lines += ["", sheets_report]
    return "\n".join(lines) + "\n"


def build_table(cfg, version, warnings=()):
    """Every output file for one table, in memory: the part files, the master layout,
    the shop notes. Returns a box_build.Build."""
    warnings = list(warnings)
    files, parts, d = generate_table_parts(cfg, version)
    to_pack = []
    for p in parts:
        for i in range(p['count']):
            name = p['id'] if p['count'] == 1 else f"{p['id']}_{i + 1}"
            to_pack.append(_part(name, p['files'], p['w'], p['h']))
    problems = []
    master_key = f"TABLE_MASTER_LAYOUT_v{version}.svg"
    files[master_key] = nest_and_write(to_pack, f"TABLE_MASTER_LAYOUT_v{version}", problems=problems)
    passed, report = verify_dimensions(files[master_key], cfg, extra_problems=problems)
    files[f"TABLE_ASSEMBLY_NOTES.v{version}.txt"] = assembly_notes(cfg, d, version, report)
    return Build(files, master_key, warnings, problems, passed, report)


def next_table_version(out_path):
    """One more than the highest "Table SVGs vN" folder already in the output folder."""
    found = [int(m.group(1)) for child in out_path.iterdir() if child.is_dir()
             for m in [re.match(r'Table SVGs v(\d+)$', child.name)] if m]
    return max(found) + 1 if found else 1


def generate_table(cfg, warnings, out_path):
    """Build one table and write it to a new "Table SVGs vN" folder inside out_path.
    The folder is made only once everything is built. Returns (version, folder, Build)."""
    version = next_table_version(out_path)
    build = build_table(cfg, version, warnings)
    out_dir = out_path / f"Table SVGs v{version}"
    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, content in build.files.items():
        with open(out_dir / fname, 'w', encoding='utf-8') as fh:
            fh.write(content)
        if fname == build.master_key:
            set_mac_label(str((out_dir / fname).absolute()), 6)
    with open(out_dir / "config.json", "w", encoding='utf-8') as fh:
        json.dump(cfg, fh, indent=4)
    return version, out_dir, build


__all__ = ['TABLE_FORM_DEFAULTS', 'TABLE_FIELD_LABELS', 'table_config_from_form', 'build_table',
           'generate_table', 'next_table_version', 'table_dims', 'require_output_folder']
