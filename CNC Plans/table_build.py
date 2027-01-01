"""Table Creator's front door, like box_build is the box's:

  1. table_config_from_form   the table form's values become settings plus warnings
  2. build_table              every output file, built in memory
  3. generate_table           the files written into a new "Table SVGs vN" folder

The table's settings are inches throughout (keys end _IN), except STOCK_MM, which the
Wood view uses to count the plies. Nothing here imports the window or Tk."""

import json
import math
import re

from box_build import (Build, InputError, output_folder, require_output_folder, set_mac_label,
                       write_failed_check)
from sheet_layout import _part, nest_and_write, reach_notes, reach_warnings, toolpath_files, verify_dimensions
from table_parts import (ROUNDOVER_RADIUS, generate_table_parts, table_dims, brace_problem, LEG_LAYERS,
                         LEAST_APRON_SPAN_IN, LEAST_TENON_HEIGHT_IN, LEAST_LEG_BELOW_APRON_IN,
                         TENON_SHOULDER_IN, BRACE_COUNTERBORE_DIA_IN, STYLES, STYLE_NAMES,
                         FOUR_LEG, A_FRAME, WATERFALL, STRETCHER_SHOULDER_IN, TRESTLE_LAYERS,
                         TRESTLE_TENON_PROUD_IN, a_frame_dims, a_frame_problem, waterfall_dims,
                         waterfall_problem, waterfall_roundover_problem, RAIL_BACK_INSET_IN, PEDESTAL, pedestal_dims,
                         pedestal_problem)

# The table form's fields: name -> starting value, as box_build.FORM_DEFAULTS. Every
# name starts with table_, so the box's and the table's fields share one settings file.
TABLE_FORM_DEFAULTS = {
    'table_style': A_FRAME,                                 # one of table_parts.STYLES
    'table_length': "46.0", 'table_length_unit': "in",
    'table_width': "28.0", 'table_width_unit': "in",
    'table_height': "30.0", 'table_height_unit': "in",
    'table_stock': "18.0", 'table_stock_unit': "mm",        # 3/4 in Baltic birch measures about 18 mm
    'table_tool': "0.25",                                   # router bit, always inches
    'table_glue_gap': "0.01", 'table_glue_gap_unit': "in",
    'table_overhang': "1.5", 'table_overhang_unit': "in",
    'table_apron_h': "4.0", 'table_apron_h_unit': "in",
    'table_corner_r': "0.5", 'table_corner_r_unit': "in",
    'table_braces': True,
    'table_finger_width': "1.0", 'table_finger_width_unit': "in",   # the waterfall bench's corners
}

TABLE_FIELD_LABELS = {
    'table_length': "Length", 'table_width': "Width", 'table_height': "Height",
    'table_stock': "Stock Thickness", 'table_tool': "Router Bit", 'table_glue_gap': "Glue Gap",
    'table_overhang': "Top Overhang", 'table_apron_h': "Apron Height",
    'table_corner_r': "Corner Radius", 'table_finger_width': "Finger Width",
}

# The fields each style reads, for the window to show; the rest are hidden.
STYLE_FIELDS = {
    A_FRAME: ('table_length', 'table_width', 'table_height', 'table_overhang', 'table_corner_r',
              'table_apron_h'),
    WATERFALL: ('table_length', 'table_width', 'table_height', 'table_apron_h', 'table_finger_width'),
    PEDESTAL: ('table_length', 'table_width', 'table_height', 'table_corner_r'),
    FOUR_LEG: ('table_length', 'table_width', 'table_height', 'table_overhang', 'table_corner_r',
               'table_apron_h', 'table_braces'),
}

# Each style's starting sizes; every part of each fits a 48 in sheet on a 4 x 4 ft machine. Choosing a style in the window moves the size fields to
# these only while they still hold the starting sizes of the style left behind.
STYLE_STARTS = {
    A_FRAME: {'table_length': "46.0", 'table_width': "28.0", 'table_height': "30.0", 'table_overhang': "1.5",
              'table_corner_r': "0.5", 'table_apron_h': "4.0"},
    WATERFALL: {'table_length': "44.0", 'table_width': "14.0", 'table_height': "18.0", 'table_apron_h': "3.0",
                'table_finger_width': "1.0"},
    PEDESTAL: {'table_length': "10.0", 'table_width': "10.0", 'table_height': "24.0", 'table_corner_r': "5.0"},
    FOUR_LEG: {'table_length': "42.0", 'table_width': "24.0", 'table_height': "30.0", 'table_overhang': "1.5",
               'table_corner_r': "0.5", 'table_apron_h': "4.0"},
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
    """The table's settings from the form's values, and the warnings to show with the
    result: (cfg, warnings). A mistake in the form raises InputError."""
    cfg, warnings = _config_from_form(values)
    if cfg['TOOL_D_IN'] > 2 * ROUNDOVER_RADIUS + 1e-9:
        warnings.append(f"The {_label('table_tool')} ({cfg['TOOL_D_IN']:.4g} in) is wider than 1/4 in, so it leaves the "
                        f"joints' corners larger than the 1/8 in roundover that seats in them. "
                        f"Use a 1/4 in bit or smaller.")
    _, parts, _ = generate_table_parts(cfg, "SIZES")
    warnings.extend(reach_warnings([(p['id'].lower().replace('_', ' '), p['w'], p['h']) for p in parts], cfg['TOOL_D_IN']))
    return cfg, warnings


def _config_from_form(values):
    """Turn the table form's values into (settings, warnings). A table that cannot be
    built raises InputError naming the field; a corner brace that does not fit is left
    out with a warning."""
    style = values.get('table_style', A_FRAME)
    if style not in STYLES:
        raise InputError(f"Style is '{style}'. Choose one of: {', '.join(STYLE_NAMES.values())}.")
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
        'STYLE': style,
        'FINGER_W_IN': _inches(values, 'table_finger_width'),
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
    if style == A_FRAME:
        return _a_frame_checks(cfg, warnings)
    if style == WATERFALL:
        return _waterfall_checks(cfg, warnings)
    if style == PEDESTAL:
        _top_corner_check(cfg)
        problem = pedestal_problem(pedestal_dims(cfg))
        if problem:
            raise InputError(f"The pedestal cannot be built: {problem}.")
        _bit_in_slot(cfg, warnings, "the X's slots")
        return cfg, warnings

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


def _bit_in_slot(cfg, warnings, what):
    T = cfg['STOCK_IN']
    if cfg['TOOL_D_IN'] > T + cfg['GLUE_GAP_IN'] + 1e-9:
        warnings.append(f"The {_label('table_tool')} ({cfg['TOOL_D_IN']:.4g} in) is wider than {what} "
                        f"({T + cfg['GLUE_GAP_IN']:.3f} in), so it cannot cut them. Use a smaller bit.")


def _finger_checks(cfg, warnings, d):
    if cfg['GLUE_GAP_IN'] >= d['cell'] / 2:
        raise InputError(f"{_label('table_glue_gap')} ({cfg['GLUE_GAP_IN']:.4f} in) must be less than half a finger "
                         f"({d['cell'] / 2:.4f} in).")
    socket = d['cell'] + cfg['GLUE_GAP_IN'] / 2
    if cfg['TOOL_D_IN'] > socket + 1e-9:
        warnings.append(f"The {_label('table_tool')} ({cfg['TOOL_D_IN']:.4g} in) is wider than a socket in the corners "
                        f"({socket:.3f} in), so it cannot cut them. Use a smaller bit or "
                        f"a larger {_label('table_finger_width')}.")


def _top_corner_check(cfg):
    R = cfg['CORNER_R_IN']
    if R > min(cfg['LENGTH_IN'], cfg['WIDTH_IN']) / 2:
        raise InputError(f"{_label('table_corner_r')} ({R:.3f} in) is more than half the top's width.")


def _a_frame_checks(cfg, warnings):
    T = cfg['STOCK_IN']
    _top_corner_check(cfg)
    if cfg['APRON_H_IN'] < 2 * STRETCHER_SHOULDER_IN + LEAST_TENON_HEIGHT_IN - 1e-9:
        raise InputError(f"{_label('table_apron_h')} ({cfg['APRON_H_IN']:.3f} in) leaves the stretchers' tenons less "
                         f"than {LEAST_TENON_HEIGHT_IN:g} in high. Enter at least "
                         f"{2 * STRETCHER_SHOULDER_IN + LEAST_TENON_HEIGHT_IN:.3f} in.")
    least = 2 * cfg['OVERHANG_IN'] + 2 * TRESTLE_LAYERS * T + LEAST_APRON_SPAN_IN
    if cfg['LENGTH_IN'] < least - 1e-9:
        raise InputError(f"{_label('table_length')} ({cfg['LENGTH_IN']:.3f} in) leaves less than {LEAST_APRON_SPAN_IN:g} in "
                         f"between the trestles. Enter at least {least:.3f} in, or a smaller Top Overhang.")
    d = a_frame_dims(cfg)
    problem = a_frame_problem(d)
    if problem:
        raise InputError(f"The trestles cannot be built: {problem}. Enter a larger Width or Height, "
                         f"a smaller Top Overhang, or a lower Apron Height.")
    if cfg['TOOL_D_IN'] > T + cfg['GLUE_GAP_IN'] + 1e-9:
        warnings.append(f"The {_label('table_tool')} ({cfg['TOOL_D_IN']:.4g} in) is wider than the stretchers' mortises "
                        f"({T + cfg['GLUE_GAP_IN']:.3f} in), so it cannot cut them. Use a smaller bit.")
    return cfg, warnings


def _waterfall_checks(cfg, warnings):
    if cfg['FINGER_W_IN'] <= 0:
        raise InputError(f"{_label('table_finger_width')} must be above zero.")
    d = waterfall_dims(cfg)
    problem = waterfall_problem(d)
    if problem:
        raise InputError(f"The bench cannot be built: {problem}.")
    _finger_checks(cfg, warnings, d)
    problem = waterfall_roundover_problem(d)
    if problem:
        warnings.append(f"The joint roundover is left out of the top's cut file: {problem}. "
                        f"Round the joints by hand.")
    return cfg, warnings


def assembly_notes(cfg, d, version, sheets_report):
    if cfg.get('STYLE') == A_FRAME:
        return _a_frame_notes(cfg, d, version, sheets_report)
    if cfg.get('STYLE') == WATERFALL:
        return _waterfall_notes(cfg, d, version, sheets_report)
    if cfg.get('STYLE') == PEDESTAL:
        return _pedestal_notes(cfg, d, version, sheets_report)
    return _four_leg_notes(cfg, d, version, sheets_report)


def _head(cfg, d, version, what):
    return [f"{what} v{version}: {cfg['LENGTH_IN']:.3f} x {cfg['WIDTH_IN']:.3f} in, {cfg['HEIGHT_IN']:.3f} in high, "
            f"Baltic birch {cfg['STOCK_MM']:.2f} mm ({cfg['STOCK_IN']:.4f} in) thick", ""]


def _a_frame_notes(cfg, d, version, sheets_report):
    T = d['T']
    lines = _head(cfg, d, version, "A-FRAME TRESTLE TABLE") + [
        "CUT LIST",
        f"  1  TABLE_TOP          {d['L']:.3f} x {d['W']:.3f} in, corners rounded {d['R']:.3f} in; screwed on, comes off",
        f"  4  TRESTLE_PANEL      {d['F']:.3f} x {d['Hp']:.3f} in; two glued face to face make each trestle",
        f"  2  STRETCHER          {d['stretcher_len']:.3f} x {d['A']:.3f} in, through tenons {TRESTLE_TENON_PROUD_IN} in proud",
        f"  2  TOP_CLEAT          {1.5:.3f} x {d['cleat_len']:.3f} in, four counterbored screw holes each",
        "",
        "TOOLPATHS (the master layout's data-names; each is also a file of its own, TOOLPATH_...)",
        "  OUTSIDE CUTS   every outline, through the stock, with tabs",
        "  INSIDE WINDOW  each trestle panel's window and its two mortises, through",
        "  RABBET         the cleats' counterbores, half the stock deep",
        "  HOLE           the cleats' screw holes, through",
        "  No dogbones. Every inside corner at a joint is cut at 1/8 in radius, and the edge that",
        "  seats in it is rounded over 1/8 in: by the machine where it is a corner of an outline,",
        "  by hand where listed below.",
        "",
        "ROUNDOVER BY HAND (1/8 in radius, piloted bit in a trim router), before glue-up",
        "  1. Each stretcher's two tenons: all four long edges of each, from the shoulder to the end.",
        "     They seat in the mortises' round corners and show where the tenons stand proud.",
        "  2. The face of each trestle that looks toward the table's middle: the top and bottom edge",
        "     of each mortise, where the stretcher's shoulders meet it.",
        "",
        "GLUE-UP",
        "  1. Each trestle: two panels face to face, edges flush and mortises lined up (a stretcher",
        "     offcut through both mortises keeps them true while the glue sets).",
        "  2. The stretchers through both trestles, tenons standing out evenly; glue in the mortises.",
        "     Ease the tenons' proud ends with a block plane or sandpaper.",
        "  3. A cleat on each trestle's inner face, between the trestle's sloping edges: counterbores",
        "     facing the floor, its upper face level with the trestle's top. Glue its long edge to the",
        "     trestle, clamp it, and let it dry before the top goes on.",
        "  4. Top face down on a blanket, the base upside down on it with the overhang even. Do not glue",
        f"     the top. Fasten it to both trestles with #8 pan head screws through the cleats, all eight,",
        f"     {T / 2 + 0.6 * T:.2f} in long at most; 3/4 in screws suit 18 mm stock. Without them the top tips when",
        "     someone leans on its edge. To take the top off, undo the eight screws.",
        "", sheets_report]
    return "\n".join(lines) + "\n"


def _waterfall_notes(cfg, d, version, sheets_report):
    lines = _head(cfg, d, version, "WATERFALL BENCH") + [
        "CUT LIST",
        f"  1  BENCH_TOP          {d['L']:.3f} x {d['D']:.3f} in, fingers at both ends",
        f"  1  BENCH_SIDE_LEFT    {d['H']:.3f} x {d['D']:.3f} in, drawn on its side: fingers at the left, "
        f"rail pocket below them",
        f"  1  BENCH_SIDE_RIGHT   the same, its rail pocket mirrored",
        f"  1  BACK_RAIL          {d['rail_len']:.3f} x {d['A']:.3f} in",
        f"  The corners have {d['cells']} fingers of {d['cell']:.3f} in across the depth.",
        "",
        "TOOLPATHS (the master layout's data-names; each is also a file of its own, TOOLPATH_...)",
        "  OUTSIDE CUTS  every outline, through the stock, with tabs",
        "  RABBET        each side's rail pocket, half the stock deep",
        *(["  ROUNDOVER     the top's joints: Contour, No Offset, 0.125 in deep, with a 1/8 in radius",
           "                roundover bit that has no pilot"] if waterfall_roundover_problem(d) is None else []),
        "  No dogbones. Every joint corner is cut at 1/8 in radius, and the edges that seat in",
        "  those corners are rounded over 1/8 in: see below.",
        "",
        "FACE UP ON THE MACHINE",
        "  Sides: inner face up (the rail pocket is on it). Top: its show face up.",
        "",
        "ROUNDOVER BY HAND (1/8 in radius, piloted bit in a trim router), before glue-up",
        "  1. Each side's outer face, round each socket: down one finger, across the foot, up the next.",
        "  2. Top and sides: the three edges under each finger (its two long edges and its end's",
        "     edge, on the inside face). Leave the edge at the bench's corner square.",
        "  3. The back rail's four long edges, so its ends seat in the pockets' round corners.",
        "",
        "GLUE-UP",
        "  1. The back rail into both sides' pockets, then the top's fingers into the sides' sockets.",
        "  2. Clamp across the length at the top and check the sides stand square to the top.",
        "", sheets_report]
    return "\n".join(lines) + "\n"


def _pedestal_notes(cfg, d, version, sheets_report):
    lines = _head(cfg, d, version, "CROSS-LAP PEDESTAL TABLE") + [
        "CUT LIST",
        f"  1  TABLE_TOP          {d['L']:.3f} x {d['W']:.3f} in, corners rounded {d['R']:.3f} in;",
        "                         a cross-shaped pocket in its underside",
        f"  1  PEDESTAL_PANEL_A   {d['spread']:.3f} x {d['Hp']:.3f} in, slotted from the top, runs along the Length",
        f"  1  PEDESTAL_PANEL_B   {d['spread']:.3f} x {d['Hp']:.3f} in, slotted from the bottom, runs along the Width",
        f"  The feet spread {d['spread']:.3f} in, wider than the top, so a drink stays upright.",
        "",
        "TOOLPATHS (the master layout's data-names; each is also a file of its own, TOOLPATH_...)",
        "  OUTSIDE CUTS  every outline, through the stock, with tabs",
        "  RABBET        the top's cross-shaped pocket, half the stock deep",
        "  No dogbones. Every inside corner at a joint is cut at 1/8 in radius, and the edge that",
        "  seats in it is rounded over 1/8 in: by the machine where it is a corner of an outline,",
        "  by hand where listed below.",
        "",
        "FACE UP ON THE MACHINE",
        "  Top: underside up (the pocket is on it). Panels: either face.",
        "",
        "ROUNDOVER BY HAND (1/8 in radius, piloted bit in a trim router), before glue-up",
        "  1. Each panel's slot: the edge across the slot's end, on both faces. The two slot ends",
        "     meet in the middle of the X, each in the other's round corners.",
        f"  2. Each panel's two side edges, on both faces, for the top {d['T'] / 2 + 0.125:.2f} in: they sit in",
        "     the round corners of the pocket under the top.",
        "",
        "GLUE-UP",
        "  1. Slide panel B's slot down over panel A's until their feet stand level: the X.",
        "     Glue the slots or leave them dry to come apart flat.",
        "  2. Glue the X's top edges into the top's pocket, top face down on a blanket.",
        "", sheets_report]
    return "\n".join(lines) + "\n"


def _four_leg_notes(cfg, d, version, sheets_report):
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
        "TOOLPATHS (the master layout's data-names; each is also a file of its own, TOOLPATH_...)",
        "  OUTSIDE CUTS  every outline, through the stock, with tabs",
        "  RABBET        the aprons' brace pockets and the braces' counterbores, half the stock deep",
        "  HOLE          the braces' screw holes, through",
        "  No dogbones. Every inside corner at a joint is cut at 1/8 in radius, and the edge that",
        "  seats in it is rounded over 1/8 in: by the machine where it is a corner of an outline,",
        "  by hand where listed below.",
        "",
        "FACE UP ON THE MACHINE",
        "  Aprons: inner face up (the brace pockets are on it).",
        "  Braces: underside up (the counterbores are on it). A brace is the same either way round.",
        "  Leg layers and top: either face; put the best face of the outer layers and the top up.",
        "",
        "ROUNDOVER BY HAND (1/8 in radius, piloted bit in a trim router), before glue-up",
        "  1. Each short apron's two tenons: the two lower long edges of each. They seat in the round",
        "     corners of the slot in the leg's inner layer.",
        "  2. Each leg's inner layer: the edge across the bottom of its slot, on the face the short",
        "     apron's shoulder meets (the face toward the table's middle).",
        "  The long aprons need none: the machine rounds their tenons' corners and the leg's to match.",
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
    problems, slides = [], []
    master_key = f"TABLE_MASTER_LAYOUT_v{version}.svg"
    files[master_key], by_toolpath = nest_and_write(to_pack, f"TABLE_MASTER_LAYOUT_v{version}", problems=problems,
                                                    slides=slides, bit_in=cfg['TOOL_D_IN'])
    files.update(toolpath_files(by_toolpath, version))
    passed, report = verify_dimensions(files[master_key], cfg, extra_problems=problems)
    report = "\n".join([report] + slides)
    files[f"TABLE_ASSEMBLY_NOTES.v{version}.txt"] = assembly_notes(cfg, d, version, report) + reach_notes(warnings)
    return Build(files, master_key, warnings, problems, passed, report)


def next_table_version(out_path):
    """One more than the highest "Table SVGs vN" folder already in the output folder."""
    found = [int(m.group(1)) for child in out_path.iterdir() if child.is_dir()
             for m in [re.match(r'Table SVGs v(\d+)\b', child.name)] if m]
    return max(found) + 1 if found else 1


def generate_table(cfg, warnings, out_path):
    """Build one table and write it to a new "Table SVGs vN" folder inside out_path.
    The folder is made only once everything is built. Returns (version, folder, Build)."""
    version = next_table_version(out_path)
    build = build_table(cfg, version, warnings)
    out_dir = output_folder(out_path, f"Table SVGs v{version}", build.passed)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_failed_check(out_dir, build)
    for fname, content in build.files.items():
        with open(out_dir / fname, 'w', encoding='utf-8') as fh:
            fh.write(content)
        if fname == build.master_key and build.passed:
            set_mac_label(str((out_dir / fname).absolute()), 6)
    with open(out_dir / "config.json", "w", encoding='utf-8') as fh:
        json.dump(cfg, fh, indent=4)
    return version, out_dir, build


__all__ = ['TABLE_FORM_DEFAULTS', 'TABLE_FIELD_LABELS', 'STYLE_FIELDS', 'STYLE_NAMES', 'STYLE_STARTS', 'table_config_from_form', 'build_table',
           'generate_table', 'next_table_version', 'table_dims', 'require_output_folder']
