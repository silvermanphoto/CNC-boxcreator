"""The engine's front door, used alike by the window, the command-line run and the tests.

  1. config_from_form   the form's values become a settings dictionary plus warnings
  2. build_all          every output file is built in memory from those settings
  3. write_output       the files are written into a new "Box SVGs vN" folder

generate() runs steps 2 and 3. Nothing here imports the window or Tk."""

import json
import math
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import blender_generator
from utils import MARGIN_INCHES, convert_to_inches
from box_parts import (CONFIG, BOTTOM_HATCH_HEIGHT_IN, CLEAT_HEIGHT_IN, joint_roundover_problem,
                       compute_finger_layout, box_joint,
                       generate_front_bezel_parts, generate_rail_parts,
                       generate_back_panel_parts, generate_french_cleats,
                       generate_combined_visualization, hatch_lid_nests, rear_hatch_lid_in,
                       bottom_hatch_lid_size_in,
                       validate_motor_pocket, validate_bottom_hatch, validate_rear_hatch)
from sheet_layout import _part, generate_master_layout, reach_notes, reach_warnings, verify_dimensions
import tilt_parts

# The app's name, shown in the window's title and heading and written into the generated
# Blender script.
APP_NAME = "JLS CNC Box Creator"

# Shown in the window's title and corner badge. One step per commit that changes the
# output or the window.
APP_VERSION = "1.105"

# The form's fields: name -> starting value. Values are text exactly as typed; switches
# are True/False. A *_unit field holds "in" or "mm" for the field it follows.
FORM_DEFAULTS = {
    'width': "40.0", 'width_unit': "in",
    'height': "40.0", 'height_unit': "in",
    'depth': "4.0", 'depth_unit': "in",
    'stock_thk': "15.0", 'stock_unit': "mm",
    'tool_primary': "0.25",                       # router bit, always inches
    'glue_gap': "0.0197", 'glue_gap_unit': "in",  # about 0.5 mm
    'finger_width': "15.0", 'finger_width_unit': "mm",
    'lid_fit_adjustment': "0.0", 'lid_fit_unit': "mm",
    'window_enabled': True,
    'window_w': "", 'window_w_unit': "in",
    'window_h': "", 'window_h_unit': "in",
    'cleats_enabled': True,
    'motor_enabled': True,
    'motor_x_val': "",                            # millimeters; blank = the middle
    'hatch_enabled': True,
    'hatch_width_pct': "50.0",
    'hatch_height_pct': "33.0",
    'hatch_raise': "0.27", 'hatch_raise_unit': "in",   # clears the back panel's glue ledge on 15 mm stock
    'bottom_hatch_enabled': False,
    'bottom_hatch_w': "", 'bottom_hatch_w_unit': "in",
    'bottom_hatch_h': "", 'bottom_hatch_h_unit': "in",   # unused since the height was fixed
    'bottom_hatch_x_pct': "50.0",
    'hinged_lid_enabled': False,                  # the front panel swings on a hinge in place of being glued in
    'lid_gap': "0.0625", 'lid_gap_unit': "in",    # clearance each side of a hinged lid's plug
    'hinge_side': "top",                          # the front panel's edge that carries the hinge
    'tilt_bins_enabled': False,                   # tilt-out bins take the front panel's place (tilt_parts)
    'tilt_bins_count': "2",                       # bins, one above the other
    'tilt_ramp_angle': "60",                      # degrees from level, with the bin shut
    'tilt_open_angle': "35",                      # degrees the front tips out
    'tilt_ledge': "4.0", 'tilt_ledge_unit': "in",   # the board across the ramp's low end
    'tilt_dust_slots': False,                     # slots in the ledge that let the shoes' dirt out of the bin
}

# What each field is called in the window, for messages about it.
FIELD_LABELS = {
    'width': "Width", 'height': "Height", 'depth': "Depth",
    'stock_thk': "Stock Thickness", 'tool_primary': "Router Bit", 'glue_gap': "Glue Gap",
    'finger_width': "Finger Width", 'lid_fit_adjustment': "Shrink Lid Fit",
    'window_w': "the window's Width", 'window_h': "the window's Height",
    'motor_x_val': "Motor X",
    'hatch_width_pct': "the rear access panel's Width %",
    'hatch_height_pct': "the rear access panel's Height %",
    'hatch_raise': "the rear access panel's Raise Panel",
    'bottom_hatch_w': "the bottom access panel's Width",
    'bottom_hatch_x_pct': "the bottom access panel's X Position %",
    'lid_gap': "Lid Gap",
    'tilt_bins_count': "Bins", 'tilt_ramp_angle': "Ramp Angle", 'tilt_open_angle': "Opens",
    'tilt_ledge': "Ledge",
}


class InputError(ValueError):
    """A mistake in the form. The window shows its message alone, as a plain sentence;
    any other error is unexpected and is shown with its traceback."""


@dataclass
class Build:
    """Everything one run produces, before anything is written to disk."""
    files: dict       # file name -> text, in the order the files are written
    master_key: str   # the master layout's file name
    warnings: list    # plain sentences for the result dialog
    layout_problems: list   # parts past a sheet edge or too big for any sheet
    passed: bool      # whether the layout check passed
    report: str       # the layout check's own wording


# ==============================================================================
# 1. FORM VALUES -> SETTINGS
# ==============================================================================

HINGE_SIDES = ('top', 'bottom', 'left', 'right')
LEAST_FINGER_WIDTH_MM = 1.0


def least_lid_gap_in(span_in, stock_in, fit_adj_in=0.0):
    """The smallest Lid Gap (inches) that lets a hinged lid open. The hinge pin is taken
    to sit at the outside corner where the lid's outer face meets the box's side: the
    position that asks for the most room. From there the plug's far inside corner is
    `reach` across and one stock thickness down, and swings on a circle through both; the
    circle must stay inside the far side panel's inner face, `span - stock` from the pin."""
    wall = span_in - stock_in
    return max(0.0, wall - fit_adj_in - math.sqrt(max(wall * wall - stock_in * stock_in, 0.0)))


def _label(name):
    label = FIELD_LABELS.get(name, name)
    return label[0].upper() + label[1:]


def _number(values, name):
    """One form field as a number. Blank reads as 0; anything else unreadable is an
    InputError naming the field as the window labels it."""
    val_str = str(values[name]).strip()
    if not val_str:
        return 0.0
    try:
        val = float(val_str)
    except ValueError:
        val = float('nan')
    if val != val or val in (float('inf'), float('-inf')):
        raise InputError(f"{_label(name)} is not a number: '{val_str}'. "
                         f"Check for a typo such as a second decimal point.")
    return val


def _to_mm(values, name, unit_name=None):
    """One form field in millimeters. Blank reads as 0. Without a unit field the value is
    inches (the Router Bit field)."""
    val = _number(values, name)
    if unit_name is None or values[unit_name] == "in":
        return val * 25.4
    return val


def _percent(values, name):
    """A percentage field. Blank is a mistake here, where a size's blank means none."""
    if not str(values[name]).strip():
        raise InputError(f"{_label(name)} is blank. Enter a percentage.")
    return _number(values, name)


def _require_above_zero(values, *names):
    for name in names:
        if _number(values, name) <= 0:
            what = "is blank" if not str(values[name]).strip() else "must be above zero"
            raise InputError(f"{_label(name)} {what}. Enter a size above zero.")


def config_from_form(values):
    """Turn the form's values into (settings, warnings).

    Settings are millimeters except keys ending _IN (inches). A feature that cannot be
    built is switched off in the settings and explained in a warning; a value that cannot
    be read, or a box that cannot be built, raises InputError naming the field."""
    cfg = {}
    warnings = []

    # The sizes every part depends on must be present before any geometry (CNC-29).
    _require_above_zero(values, 'width', 'height', 'depth', 'stock_thk', 'finger_width', 'tool_primary')

    cfg['STOCK_THICKNESS'] = _to_mm(values, 'stock_thk', 'stock_unit')
    cfg['TOOL_D_PRIMARY'] = _to_mm(values, 'tool_primary')   # always inches
    cfg['FIT_TOLERANCE'] = _to_mm(values, 'glue_gap', 'glue_gap_unit')
    cfg['TARGET_FINGER_WIDTH'] = _to_mm(values, 'finger_width', 'finger_width_unit')
    # Fingers under about 0.25 mm are read as a crooked edge by the straightness check, and
    # no bit cuts fingers that small (CNC-106).
    if cfg['TARGET_FINGER_WIDTH'] < LEAST_FINGER_WIDTH_MM:
        raise InputError(f"{_label('finger_width')} ({cfg['TARGET_FINGER_WIDTH']:.3f} mm) must be at least "
                         f"{LEAST_FINGER_WIDTH_MM:g} mm ({convert_to_inches(LEAST_FINGER_WIDTH_MM):.3f} in).")

    stock_thk_in = convert_to_inches(cfg['STOCK_THICKNESS'])
    fit_adj_in = convert_to_inches(_to_mm(values, 'lid_fit_adjustment', 'lid_fit_unit'))

    # The front and back panels are stepped: a rim the width of the stock (plus the
    # Shrink Lid Fit adjustment) is pocketed to half the stock's depth, leaving a plug
    # that drops inside the rails. January v1.29 took the glue gap out of the rim.
    rim_width_in = stock_thk_in + fit_adj_in
    # A hinged lid: the front panel is left unglued, and its plug is cut smaller by the
    # Lid Gap on every side so it swings in and out of the rails freely.
    cfg['HINGED_LID'] = bool(values['hinged_lid_enabled'])
    # Tilt-out bins take the front panel's place, so the panel's own options are left out.
    cfg['TILT_BINS'] = bool(values.get('tilt_bins_enabled', False))
    if cfg['TILT_BINS'] and cfg['HINGED_LID']:
        warnings.append("Hinged lid left out: with tilt-out bins the box has no front panel.")
        cfg['HINGED_LID'] = False
    lid_gap_in = 0.0
    if cfg['HINGED_LID']:
        lid_gap_in = convert_to_inches(_to_mm(values, 'lid_gap', 'lid_gap_unit'))
        if lid_gap_in < 0:
            raise InputError(f"{_label('lid_gap')} must be zero or more.")
        if values['hinge_side'] not in HINGE_SIDES:
            raise InputError(f"Hinge Side is '{values['hinge_side']}'. Choose top, bottom, left or right.")
        cfg['HINGE_SIDE'] = values['hinge_side']
        cfg['LID_GAP_IN'] = lid_gap_in
    front_rim_in = rim_width_in + lid_gap_in
    cfg['FRONT_RIM_WIDTH_IN'] = front_rim_in
    cfg['BACK_RIM_WIDTH_IN'] = rim_width_in
    # The Blender script still reads the older form, stock minus rim.
    cfg['FRONT_RABBET_WIDTH'] = stock_thk_in - front_rim_in
    cfg['BACK_RABBET_WIDTH'] = stock_thk_in - rim_width_in
    cfg['FRONT_RABBET_DEPTH'] = stock_thk_in / 2.0
    cfg['BACK_RABBET_DEPTH'] = stock_thk_in / 2.0

    cfg['MOTOR_POCKET_ENABLED'] = values['motor_enabled']

    # Bottom access panel. Its height is fixed (January v1.28); size and position are
    # checked by validate_bottom_hatch below, once the box dimensions are known.
    cfg['BOTTOM_HATCH_ENABLED'] = values['bottom_hatch_enabled']
    if cfg['BOTTOM_HATCH_ENABLED']:
        cfg['BOTTOM_HATCH_WIDTH'] = _to_mm(values, 'bottom_hatch_w', 'bottom_hatch_w_unit')
        cfg['BOTTOM_HATCH_HEIGHT'] = BOTTOM_HATCH_HEIGHT_IN * 25.4
        cfg['BOTTOM_HATCH_X_PCT'] = _percent(values, 'bottom_hatch_x_pct')

    # Rear access panel. A mistyped percentage or raise stops the run with the field
    # named (CNC-18).
    cfg['HATCH_ENABLED'] = values['hatch_enabled']
    if cfg['HATCH_ENABLED']:
        cfg['HATCH_WIDTH_PCT'] = _percent(values, 'hatch_width_pct')
        cfg['HATCH_HEIGHT_PCT'] = _percent(values, 'hatch_height_pct')
        cfg['HATCH_RAISE_IN'] = convert_to_inches(_to_mm(values, 'hatch_raise', 'hatch_raise_unit'))

    cfg['TOTAL_WIDTH'] = _to_mm(values, 'width', 'width_unit')
    cfg['TOTAL_HEIGHT'] = _to_mm(values, 'height', 'height_unit')
    cfg['BOX_DEPTH'] = _to_mm(values, 'depth', 'depth_unit')
    total_w_in = convert_to_inches(cfg['TOTAL_WIDTH'])
    total_h_in = convert_to_inches(cfg['TOTAL_HEIGHT'])

    # Each side panel is one stock thick, so the box must be wider and taller than two of
    # them; the front and back plugs each take half the stock out of the depth (CNC-29).
    for name, key, least, why in (
            ('width', 'TOTAL_WIDTH', 2 * cfg['STOCK_THICKNESS'], "twice the Stock Thickness"),
            ('height', 'TOTAL_HEIGHT', 2 * cfg['STOCK_THICKNESS'], "twice the Stock Thickness"),
            ('depth', 'BOX_DEPTH', cfg['STOCK_THICKNESS'], "the Stock Thickness")):
        if cfg[key] <= least:
            raise InputError(f"{_label(name)} ({convert_to_inches(cfg[key]):.3f} in) must be more than {why} "
                             f"({convert_to_inches(least):.3f} in), or the box has no inside.")

    # The front and back panels each need a rim to sit on the rails and a plug to drop
    # inside them: the rim must be above zero and two rims must be less than the panel's
    # smaller side (CNC-106).
    smaller_in = min(total_w_in, total_h_in)

    def under(limit_in):
        return f"{math.floor(round(limit_in * 1000, 6) - 1e-6) / 1000:.3f} in"

    if rim_width_in <= 1e-9:
        raise InputError(f"{_label('lid_fit_adjustment')} ({fit_adj_in:.3f} in) takes away the whole rim of the front "
                         f"and back panels, so they have no step to sit on. Enter more than "
                         f"{-stock_thk_in:.3f} in, which is minus the Stock Thickness.")
    if 2 * rim_width_in >= smaller_in - 1e-9:
        raise InputError(f"{_label('lid_fit_adjustment')} ({fit_adj_in:.3f} in) leaves no plug on the front and back "
                         f"panels. Enter {under(smaller_in / 2.0 - stock_thk_in)} or less.")
    if 2 * front_rim_in >= smaller_in - 1e-9:
        raise InputError(f"{_label('lid_gap')} ({lid_gap_in:.3f} in) leaves no plug on the front panel. "
                         f"Enter {under(smaller_in / 2.0 - rim_width_in)} or less.")

    # The finger joints run along the Depth. Each finger is one cell of the layout less
    # half the Glue Gap on each inner side, so a gap of half a cell or more cuts the
    # fingers to slivers, removes them or turns them inside out (CNC-102).
    cells, cell_mm = box_joint(cfg)
    gap_mm = cfg['FIT_TOLERANCE']
    if gap_mm < 0:
        raise InputError(f"{_label('glue_gap')} must be zero or more.")
    if gap_mm >= cell_mm / 2.0:
        raise InputError(f"{_label('glue_gap')} ({gap_mm:.3f} mm, {convert_to_inches(gap_mm):.4f} in) must be less than "
                         f"half the width of a finger ({cell_mm / 2.0:.3f} mm), or the fingers are cut away. "
                         f"Check its in/mm switch.")
    finger_unit = values.get('finger_width_shown_unit') or values['finger_width_unit']      # as the field shows it

    def in_finger_unit(mm, up):
        """A finger width in the unit chosen for Finger Width, rounded the safe way."""
        step, digits, size = (0.001, 3, convert_to_inches(mm)) if finger_unit == "in" else (0.1, 1, mm)
        steps = size / step
        steps = math.ceil(round(steps, 6)) if up else math.floor(round(steps, 6))
        return f"{steps * step:.{digits}f} {finger_unit}"

    if cells < 3:
        # One finger the full depth: the top and bottom rails are plain planks (CNC-106).
        warnings.append(f"The corners have no fingers: {_label('depth')} ({convert_to_inches(cfg['BOX_DEPTH']):.3f} in) "
                        f"is less than 1.5 times the {_label('finger_width')}. Enter a {_label('finger_width')} of "
                        f"{in_finger_unit(cfg['BOX_DEPTH'] / 1.5, up=False)} or less.")
    else:
        # What the bit must enter: the gap between two fingers of a top or bottom rail (a
        # cell plus the Glue Gap) and, from five cells up, a closed socket of a side
        # rail (one cell) (CNC-106).
        narrowest_mm = cell_mm + gap_mm if cells == 3 else cell_mm
        bit_mm = cfg['TOOL_D_PRIMARY']
        if bit_mm > narrowest_mm + 1e-9:
            # A finger is never drawn under half the width asked for, so asking for twice
            # the bit fits wherever that still leaves three cells. A shallower box can
            # only have three cells, which fit when a third of the Depth plus the Glue
            # Gap is as wide as the bit.
            if cfg['BOX_DEPTH'] >= 3 * bit_mm:
                remedy = (f"Use a smaller bit, or enter a {_label('finger_width')} of "
                          f"{in_finger_unit(2 * bit_mm, up=True)} or more.")
            elif cfg['BOX_DEPTH'] / 3.0 + gap_mm >= bit_mm:
                remedy = (f"Use a smaller bit, or enter a {_label('finger_width')} of "
                          f"{in_finger_unit(cfg['BOX_DEPTH'] / 1.5, up=False)}.")
            else:
                remedy = (f"Use a smaller bit: at this {_label('depth')} no {_label('finger_width')} "
                          f"gives fingers it can cut.")
            warnings.append(f"The {_label('tool_primary')} ({convert_to_inches(bit_mm):.4g} in) is wider than "
                            f"the narrowest cut in the finger joints ({convert_to_inches(narrowest_mm):.3f} in), so it "
                            f"cannot cut them. {remedy}")

    # The joint roundover the machine cuts is one fixed bit, so it is left out where the
    # stock or the fingers are too small for it.
    if cells >= 3:
        problem = joint_roundover_problem(cfg)
        if problem:
            warnings.append(f"The joint roundover is left out of the cut files: {problem}. "
                            f"Round the joints by hand.")

    # A hinged lid must clear the side panel opposite its hinge as it starts to open.
    if cfg['HINGED_LID']:
        span_in = total_h_in if cfg['HINGE_SIDE'] in ('top', 'bottom') else total_w_in
        least = least_lid_gap_in(span_in, stock_thk_in, fit_adj_in)
        if lid_gap_in < least - 1e-9:
            raise InputError(f"{_label('lid_gap')} ({lid_gap_in:.4f} in) is too small for the lid to swing open: "
                             f"its far edge would rub the side panel opposite the hinge. "
                             f"Enter at least {math.ceil(round(least * 1000, 6)) / 1000:.3f} in.")

    # Front window
    cfg['WINDOW_ENABLED'] = values['window_enabled']
    if cfg['TILT_BINS'] and cfg['WINDOW_ENABLED']:
        if _number(values, 'window_w') > 0 and _number(values, 'window_h') > 0:
            warnings.append("Window left out: with tilt-out bins the box has no front panel.")
        cfg['WINDOW_ENABLED'] = False
    if cfg['WINDOW_ENABLED']:
        w_in = _to_mm(values, 'window_w', 'window_w_unit') / 25.4
        h_in = _to_mm(values, 'window_h', 'window_h_unit') / 25.4
        if w_in <= 0 or h_in <= 0:
            # A blank or zero window would be a zero-area cut: treat it as switched off.
            cfg['WINDOW_ENABLED'] = False
            cfg['WINDOW_WIDTH_IN'] = 0.0
            cfg['WINDOW_HEIGHT_IN'] = 0.0
            warnings.append("Window left out: its Width or Height is blank or zero.")
        else:
            # A window cannot leave less than 0.25 in of panel on each side (CNC-37: say
            # so when the entered size was reduced).
            for side, entered, most in (("width", w_in, total_w_in - 0.5), ("height", h_in, total_h_in - 0.5)):
                if entered > most:
                    warnings.append(f"Window {side} reduced from {entered:.3f}\" to {most:.3f}\", "
                                    f"the most that leaves 0.25\" of panel on each side.")
            w_in = min(w_in, total_w_in - 0.5)
            h_in = min(h_in, total_h_in - 0.5)
            # The bezel's full-thickness plug is the panel less the rim on each side. A
            # window wider than the plug cuts the plug away and leaves a half-stock frame.
            plug_w = total_w_in - (2 * front_rim_in)
            plug_h = total_h_in - (2 * front_rim_in)
            for side, size, plug in (("width", w_in, plug_w), ("height", h_in, plug_h)):
                left = (plug - size) / 2.0
                if left <= 0:
                    warnings.append(f"Window {side} {size:.3f}\" is as large as the bezel's full-thickness plug "
                                    f"({plug:.3f}\") or larger: only the half-thickness rim is left beside the window.")
                elif left <= 0.25 + 1e-9:
                    warnings.append(f"Window {side} {size:.3f}\" leaves {left:.3f}\" of full-thickness plug "
                                    f"on each side (the plug is {plug:.3f}\").")
            cfg['WINDOW_WIDTH_IN'] = w_in
            cfg['WINDOW_HEIGHT_IN'] = h_in
    else:
        cfg['WINDOW_WIDTH_IN'] = 0.0
        cfg['WINDOW_HEIGHT_IN'] = 0.0

    # Motor pocket position along the bottom rail, in millimeters from the rail's outer
    # end. Blank is the middle of the rail (CNC-40: it was 0.4155 of the inside width, 3.9 in
    # off the middle of a 40 in box). A value that is not a number stops the run (CNC-38).
    user_x = str(values['motor_x_val']).strip()
    cfg['MOTOR_POCKET_X'] = _number(values, 'motor_x_val') if user_x else cfg['TOTAL_WIDTH'] / 2.0

    # A feature that does not fit is left out of this run and the dialog says why.
    for problem in validate_motor_pocket(cfg):
        warnings.append("Motor pocket left out: " + problem)
        cfg['MOTOR_POCKET_ENABLED'] = False
    for problem in validate_bottom_hatch(cfg):
        warnings.append("Bottom access panel left out: " + problem)
        cfg['BOTTOM_HATCH_ENABLED'] = False
    cfg['CLEATS_ENABLED'] = values['cleats_enabled']   # the rear-panel check reads it
    # The box cleat is centered on a screw row a third of the way down the back panel, so
    # half its height must fit above that row (CNC-41).
    least_h_in = 1.5 * CLEAT_HEIGHT_IN
    if cfg['CLEATS_ENABLED'] and total_h_in < least_h_in - 1e-6:
        warnings.append(f'French cleats left out: a {CLEAT_HEIGHT_IN:g}" high cleat needs a box at least '
                        f'{least_h_in:g}" high, and this one is {total_h_in:.3f}".')
        cfg['CLEATS_ENABLED'] = False
    for problem in validate_rear_hatch(cfg):
        warnings.append("Rear access panel left out: " + problem)
        cfg['HATCH_ENABLED'] = False
    if cfg['HATCH_ENABLED']:
        # CNC-201: the edge step is in the panel's inside face and the lid's recess in its
        # outside face. "Top", not "side to side": the layout may have turned the panel.
        warnings.append("Turn the back panel over for the lid's recess. Cut everything else on it with the inside face "
                        "up. Then turn it about its vertical centerline, its top edge still at the top, line it up "
                        "again on its edges, and cut RABBET OTHER FACE.")
    if cfg['HATCH_ENABLED'] and hatch_lid_nests(*rear_hatch_lid_in(cfg), cfg):
        # CNC-13: once the window is cut, the offcut holding a nested lid is loose.
        warnings.append("Cut the rear access lid before the window, or tab the window: the lid comes out of its offcut.")

    if cfg['TILT_BINS']:
        _tilt_bins_from_form(values, cfg, warnings)

    warnings.extend(reach_warnings(_part_sizes(cfg), convert_to_inches(cfg['TOOL_D_PRIMARY'])))
    return cfg, warnings


def _part_sizes(cfg):
    """(name, width, height) in inches of every part the master layout nests, but the
    cleats, which are never over CLEAT_MAX_LEN_IN."""
    w, h, d = (convert_to_inches(cfg[key]) for key in ('TOTAL_WIDTH', 'TOTAL_HEIGHT', 'BOX_DEPTH'))
    sizes = [("back panel", w, h), ("top rail", w, d), ("bottom rail", w, d), ("left rail", h, d), ("right rail", h, d)]
    if cfg['TILT_BINS']:
        _, parts, _, _ = tilt_parts.generate_tilt_parts(cfg, "SIZES")
        sizes += [(p['id'].lower().replace('_', ' '), p['w'], p['h']) for p in parts]
    else:
        sizes.insert(0, ("front panel", w, h))
    if cfg['HATCH_ENABLED']:
        sizes.append(("rear access lid", *rear_hatch_lid_in(cfg)))
    if cfg['BOTTOM_HATCH_ENABLED']:
        sizes.append(("bottom access lid", *bottom_hatch_lid_size_in(cfg)))
    return sizes


def _tilt_bins_from_form(values, cfg, warnings):
    """The tilt-out bins' fields into the settings, with their checks."""
    for name in ('tilt_bins_count', 'tilt_ramp_angle', 'tilt_open_angle', 'tilt_ledge'):
        if not str(values[name]).strip():
            raise InputError(f"{_label(name)} is blank. Enter a number.")
    count = _number(values, 'tilt_bins_count')
    if count != int(count) or not 1 <= count <= tilt_parts.MOST_BINS:
        raise InputError(f"{_label('tilt_bins_count')} must be a whole number from 1 to {tilt_parts.MOST_BINS}.")
    cfg['TILT_COUNT'] = int(count)
    for name, key, (least, most) in (('tilt_ramp_angle', 'TILT_RAMP_DEG', tilt_parts.RAMP_DEGREES),
                                     ('tilt_open_angle', 'TILT_OPEN_DEG', tilt_parts.OPEN_DEGREES)):
        cfg[key] = _number(values, name)
        if not least <= cfg[key] <= most:
            raise InputError(f"{_label(name)} ({cfg[key]:g} degrees) must be from {least:g} to {most:g} degrees.")
    cfg['TILT_LEDGE_IN'] = convert_to_inches(_to_mm(values, 'tilt_ledge', 'tilt_ledge_unit'))
    least_ledge = convert_to_inches(cfg['STOCK_THICKNESS']) + 0.5
    if cfg['TILT_LEDGE_IN'] < least_ledge - 1e-9:
        raise InputError(f"{_label('tilt_ledge')} ({cfg['TILT_LEDGE_IN']:.3f} in) must be at least "
                         f"{math.ceil(round(least_ledge * 1000, 6)) / 1000:.3f} in, the Stock Thickness plus 0.5 in.")
    cfg['TILT_DUST'] = bool(values.get('tilt_dust_slots', False))
    dims = tilt_parts.tilt_dims(cfg)
    if dims['problem']:
        raise InputError(dims['problem'])
    warnings.extend(dims['warnings'])
    if cfg['TILT_DUST'] and not dims['dust']:
        cfg['TILT_DUST'] = False
        warnings.append("Dust slots left out: the bins are too narrow. Enter a larger Width.")
    if not dims['pull']['slot']:
        # The ramp's top end leaves no room for the hand slot, so the fronts are cut with a
        # notch. Name the steepest ramp that brings the slot, where one is near.
        remedy, steep = "", math.ceil(cfg['TILT_RAMP_DEG']) - 1
        for ramp in range(steep, max(steep - 10, math.ceil(tilt_parts.RAMP_DEGREES[0]) - 1), -1):
            other = tilt_parts.tilt_dims(dict(cfg, TILT_RAMP_DEG=float(ramp)))
            if not other['problem'] and other['pull']['slot']:
                remedy = f"a {_label('tilt_ramp_angle')} of {ramp} degrees or less, "
                break
        warnings.append(f"The bin fronts get a notch in the top edge: there is no room for the hand slot. "
                        f"For the slot, enter {remedy}a larger {_label('height')} or a smaller {_label('depth')}.")


# ==============================================================================
# 2. SETTINGS -> EVERY OUTPUT FILE
# ==============================================================================

def build_all(config, version, warnings=()):
    """Build every output file in memory for one settings dictionary. `version` is the
    output set's number and goes into each file name."""
    # The part generators read the shared CONFIG; start it fresh so nothing from an
    # earlier run in the same session carries over.
    CONFIG.clear()
    CONFIG.update(config)
    warnings = list(warnings)
    files = {}
    rail_paths = {}

    tilt = bool(config.get('TILT_BINS'))
    f_front, geom_front = generate_front_bezel_parts(version)
    if tilt:
        f_front = None      # the bins take the front panel's place
    else:
        files.update(f_front)

    f_top, rail_paths['TOP'] = generate_rail_parts("TOP_RAIL", True, False, version)
    files.update(f_top)
    f_bot, rail_paths['BOTTOM'] = generate_rail_parts("BOTTOM_RAIL", True, True, version)
    files.update(f_bot)
    f_left, rail_paths['LEFT'] = generate_rail_parts("LEFT_RAIL", False, False, version)
    files.update(f_left)
    f_right, rail_paths['RIGHT'] = generate_rail_parts("RIGHT_RAIL", False, False, version)
    files.update(f_right)

    f_back, geom_back = generate_back_panel_parts(version)
    files.update(f_back)

    f_cleats, cleat_data = generate_french_cleats(version)
    files.update(f_cleats)

    extra_parts = []
    if tilt:
        # The bins' own parts, and the pin holes and shelf mortises they add to the case sides.
        pages = {}
        for rail, own in (("LEFT_RAIL", f_left), ("RIGHT_RAIL", f_right)):
            size = re.search(r'width="([\d.]+)in"\s+height="([\d.]+)in"', own[f"{rail}_PERIMETER.v{version}.svg"])
            pages[rail] = (float(size.group(1)) - 2 * MARGIN_INCHES, float(size.group(2)) - 2 * MARGIN_INCHES)
        tilt_files, tilt_list, rail_files, tilt_dims = tilt_parts.generate_tilt_parts(CONFIG, version, pages)
        files.update(tilt_files)
        for own, more in ((f_left, rail_files["LEFT_RAIL"]), (f_right, rail_files["RIGHT_RAIL"])):
            own.update(more)
            files.update(more)
        for p in tilt_list:
            for i in range(p['count']):
                name = p['id'] if p['count'] == 1 else f"{p['id']}_{i + 1}"
                extra_parts.append(_part(name, p['files'], p['w'], p['h']))

    layout_problems = []   # parts placed past a sheet edge or too big for any sheet
    slides = []            # where to slide each sheet the router does not reach the end of
    master = generate_master_layout(version, f_front, f_back, f_top, f_bot, f_left, f_right,
                                            geom_back, cleat_data, problems=layout_problems,
                                            extra_parts=extra_parts, slides=slides)
    files.update(master)
    if tilt:
        files[f"TILT_BINS_ASSEMBLY_NOTES.v{version}.txt"] = (
            tilt_parts.assembly_notes(CONFIG, tilt_dims, version) + "".join(f"\n{s}\n" for s in slides)
            + reach_notes(warnings))
    master_key = f"MASTER_LAYOUT_COMBINED_v{version}.svg"

    files[f"VISUALIZATION_COMBINED_RAILS.v{version}.svg"] = generate_combined_visualization(version, rail_paths)
    if not tilt:
        # The Blender script draws the box with its front panel, so it is left out with bins.
        files[f"OPEN_ME_IN_TRIVISION_v{version}.py"] = blender_generator.generate_trivision_script(
            version, CONFIG, rail_paths, geom_front, geom_back)

    passed, report = verify_dimensions(files.get(master_key), CONFIG, extra_problems=layout_problems)
    report = "\n".join([report] + slides)
    return Build(files, master_key, warnings, layout_problems, passed, report)


# ==============================================================================
# 3. WRITE THE OUTPUT FOLDER
# ==============================================================================

def require_output_folder(raw_path):
    """The chosen output folder as a Path. It must already exist: a stale or mistyped
    path once made a stray project folder and restarted the numbering at v1 (CNC-08)."""
    out_path = Path(raw_path)
    if not out_path.is_dir():
        raise InputError(f"The output folder does not exist:\n{out_path}\n\nChoose one with Browse.")
    return out_path


def next_version(out_path):
    """One more than the highest "Box SVGs vN" folder already in the output folder."""
    existing = []
    for child in out_path.iterdir():
        if child.is_dir() and "Box SVGs v" in child.name:
            match = re.search(r'v(\d+)', child.name)
            if match:
                existing.append(int(match.group(1)))
    return max(existing) + 1 if existing else 1


def mac_label_command(filepath, color_idx):
    """The command that gives a file a Finder color label. The path and the color travel
    as arguments, never as script text, so no folder name can alter the script (CNC-42)."""
    return ['osascript',
            '-e', 'on run argv',
            '-e', 'set theFile to (POSIX file (item 1 of argv)) as alias',
            '-e', 'tell application "Finder" to set label index of theFile to ((item 2 of argv) as integer)',
            '-e', 'end run',
            str(filepath), str(int(color_idx))]


def set_mac_label(filepath, color_idx):
    """Give a file a Finder color label (6 = green). The label is a convenience: where
    Finder is absent, slow or not permitted, the file is simply left unlabeled."""
    try:
        subprocess.run(mac_label_command(filepath, color_idx), capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass


FAILED_MARK = " DO NOT CUT"        # ends the name of a folder whose layout check failed


def output_folder(out_path, name, passed):
    """The new folder for one output set. A set whose layout check failed says so in the
    folder's own name, where the files are picked up days later (CNC-107)."""
    return out_path / (name if passed else name + FAILED_MARK)


def write_failed_check(out_dir, build):
    """In a set whose layout check failed, a text file at the top of the folder with what
    the check found (CNC-107)."""
    if not build.passed:
        with open(out_dir / "0 DO NOT CUT - layout check failed.txt", 'w', encoding='utf-8') as fh:
            fh.write(build.report + "\n")


def write_output(out_dir, build, config):
    """Write every built file, plus config.json, into out_dir."""
    write_failed_check(out_dir, build)
    for fname, content in build.files.items():
        full_path = out_dir / fname
        with open(full_path, 'w', encoding='utf-8') as fh:
            fh.write(content)
        # A green Finder label on the files to open first; none on a layout not to be cut.
        if build.passed and ("OPEN_ME_IN_TRIVISION" in fname or "MASTER_LAYOUT_COMBINED" in fname or "TILT_BINS_ASSEMBLY_NOTES" in fname):
            set_mac_label(str(full_path.absolute()), 6)
    with open(out_dir / "config.json", "w", encoding='utf-8') as fh:
        json.dump(config, fh, indent=4)


def generate(config, warnings, out_path):
    """Build one output set from settings and write it to a new "Box SVGs vN" folder
    inside out_path. Returns (version, folder, Build)."""
    version = next_version(out_path)
    build = build_all(config, version, warnings)
    out_dir = output_folder(out_path, f"Box SVGs v{version}", build.passed)
    # The folder is made only once everything is built, so a run that fails leaves no
    # empty folder behind and does not use up the number (CNC-35).
    out_dir.mkdir(parents=True, exist_ok=True)
    write_output(out_dir, build, config)
    return version, out_dir, build
