"""The engine's front door, used alike by the window, the command-line run and the tests.

  1. config_from_form   the form's values become a settings dictionary plus warnings
  2. build_all          every output file is built in memory from those settings
  3. write_output       the files are written into a new "Box SVGs vN" folder

generate() runs steps 2 and 3. Nothing here imports the window, Tk or matplotlib."""

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import blender_generator
from utils import convert_to_inches
from box_parts import (CONFIG, BOTTOM_HATCH_HEIGHT_IN,
                       generate_front_bezel_parts, generate_rail_parts,
                       generate_back_panel_parts, generate_french_cleats,
                       generate_combined_visualization, hatch_lid_nests,
                       validate_motor_pocket, validate_bottom_hatch, validate_rear_hatch)
from sheet_layout import generate_master_carbide_layout, verify_dimensions

# The app's name, shown in the window's title and heading and written into the generated
# Blender scripts.
APP_NAME = "JLS CNC Box Creator"

# Shown in the window's title and corner badge. One step per commit that changes the
# output or the window.
APP_VERSION = "1.49"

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
    'motor_x_val': "",                            # millimeters; blank = automatic
    'hatch_enabled': True,
    'hatch_width_pct': "50.0",
    'hatch_height_pct': "33.0",
    'hatch_raise': "0.0", 'hatch_raise_unit': "in",
    'bottom_hatch_enabled': False,
    'bottom_hatch_w': "", 'bottom_hatch_w_unit': "in",
    'bottom_hatch_h': "", 'bottom_hatch_h_unit': "in",   # unused since the height was fixed
    'bottom_hatch_x_pct': "50.0",
}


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

def _to_mm(values, name, unit_name=None):
    """One form field in millimeters. Blank reads as 0. Without a unit field the value is
    inches (the Router Bit field)."""
    val_str = str(values[name]).strip()
    if not val_str:
        return 0.0
    try:
        val = float(val_str)
    except ValueError:
        raise ValueError(f"Invalid value for '{name}': '{val_str}'. Please check for typos (like double decimals).")
    if unit_name is None or values[unit_name] == "in":
        return val * 25.4
    return val


def config_from_form(values):
    """Turn the form's values into (settings, warnings).

    Settings are millimeters except keys ending _IN (inches). A feature that cannot be
    built is switched off in the settings and explained in a warning; a value that cannot
    be read raises ValueError naming the field."""
    cfg = {}
    warnings = []

    cfg['STOCK_THICKNESS'] = _to_mm(values, 'stock_thk', 'stock_unit')
    cfg['TOOL_D_PRIMARY'] = float(values['tool_primary']) * 25.4   # always inches
    cfg['FIT_TOLERANCE'] = _to_mm(values, 'glue_gap', 'glue_gap_unit')
    cfg['TARGET_FINGER_WIDTH'] = _to_mm(values, 'finger_width', 'finger_width_unit')

    stock_thk_in = convert_to_inches(cfg['STOCK_THICKNESS'])
    fit_adj_in = convert_to_inches(_to_mm(values, 'lid_fit_adjustment', 'lid_fit_unit'))

    # The front and back panels are stepped: a rim the width of the stock (plus the
    # Shrink Lid Fit adjustment) is pocketed to half the stock's depth, leaving a plug
    # that drops inside the rails. January v1.29 took the glue gap out of the rim.
    rim_width_in = stock_thk_in + fit_adj_in
    cfg['FRONT_RIM_WIDTH_IN'] = rim_width_in
    cfg['BACK_RIM_WIDTH_IN'] = rim_width_in
    # The Blender scripts still read the older form, stock minus rim.
    cfg['FRONT_RABBET_WIDTH'] = stock_thk_in - rim_width_in
    cfg['BACK_RABBET_WIDTH'] = stock_thk_in - rim_width_in
    cfg['FRONT_RABBET_DEPTH'] = stock_thk_in / 2.0
    cfg['BACK_RABBET_DEPTH'] = stock_thk_in / 2.0

    cfg['MOTOR_POCKET_ENABLED'] = values['motor_enabled']

    # Bottom access panel. Its height is fixed (January v1.28); size and position are
    # checked by validate_bottom_hatch below, once the box dimensions are known.
    cfg['BOTTOM_HATCH_ENABLED'] = values['bottom_hatch_enabled']
    if cfg['BOTTOM_HATCH_ENABLED']:
        try:
            bh_w = _to_mm(values, 'bottom_hatch_w', 'bottom_hatch_w_unit')
            bh_x_pct = float(values['bottom_hatch_x_pct'])
            cfg['BOTTOM_HATCH_WIDTH'] = bh_w
            cfg['BOTTOM_HATCH_HEIGHT'] = BOTTOM_HATCH_HEIGHT_IN * 25.4
            cfg['BOTTOM_HATCH_X_PCT'] = bh_x_pct
        except Exception as e:
            warnings.append(f"Bottom access panel left out: {e}")
            cfg['BOTTOM_HATCH_ENABLED'] = False

    # Rear access panel. A mistyped percentage or raise stops the run with the field
    # named (CNC-18).
    cfg['HATCH_ENABLED'] = values['hatch_enabled']
    if cfg['HATCH_ENABLED']:
        for name, cfg_key, label in (('hatch_width_pct', 'HATCH_WIDTH_PCT', 'Width %'),
                                     ('hatch_height_pct', 'HATCH_HEIGHT_PCT', 'Height %')):
            val_str = str(values[name]).strip()
            try:
                cfg[cfg_key] = float(val_str)
            except ValueError:
                raise ValueError(f"The rear access panel's {label} is not a number: '{val_str}'.")
        cfg['HATCH_RAISE_IN'] = convert_to_inches(_to_mm(values, 'hatch_raise', 'hatch_raise_unit'))

    cfg['TOTAL_WIDTH'] = _to_mm(values, 'width', 'width_unit')
    cfg['TOTAL_HEIGHT'] = _to_mm(values, 'height', 'height_unit')
    cfg['BOX_DEPTH'] = _to_mm(values, 'depth', 'depth_unit')
    total_w_in = convert_to_inches(cfg['TOTAL_WIDTH'])
    total_h_in = convert_to_inches(cfg['TOTAL_HEIGHT'])

    # Front window
    cfg['WINDOW_ENABLED'] = values['window_enabled']
    if cfg['WINDOW_ENABLED']:
        w_in = _to_mm(values, 'window_w', 'window_w_unit') / 25.4
        h_in = _to_mm(values, 'window_h', 'window_h_unit') / 25.4
        if w_in <= 0 or h_in <= 0:
            # A blank or zero window would be a zero-area cut: treat it as switched off.
            cfg['WINDOW_ENABLED'] = False
            cfg['WINDOW_WIDTH_IN'] = 0.0
            cfg['WINDOW_HEIGHT_IN'] = 0.0
            warnings.append("Window is enabled but its width/height is blank or zero - window was skipped.")
        else:
            w_in = min(w_in, total_w_in - 0.5)
            h_in = min(h_in, total_h_in - 0.5)
            # The bezel's full-thickness plug is the panel less the rim on each side. A
            # window wider than the plug cuts the plug away and leaves a half-stock frame.
            plug_w = total_w_in - (2 * rim_width_in)
            plug_h = total_h_in - (2 * rim_width_in)
            if w_in > plug_w - 0.5:
                warnings.append(
                    f"Window width {w_in:.3f}\" meets/exceeds the bezel plug ({plug_w:.3f}\") - "
                    f"little or no full-thickness plug will remain around the window.")
            if h_in > plug_h - 0.5:
                warnings.append(
                    f"Window height {h_in:.3f}\" meets/exceeds the bezel plug ({plug_h:.3f}\") - "
                    f"little or no full-thickness plug will remain around the window.")
            cfg['WINDOW_WIDTH_IN'] = w_in
            cfg['WINDOW_HEIGHT_IN'] = h_in
    else:
        cfg['WINDOW_WIDTH_IN'] = 0.0
        cfg['WINDOW_HEIGHT_IN'] = 0.0

    # Frame width beside the window, in meters, for the Blender scripts.
    cfg['FRONT_RIM_WIDTH_M'] = (total_w_in - cfg.get('WINDOW_WIDTH_IN', 0)) / 2 * 0.0254

    # Motor pocket position along the bottom rail, in millimeters from the rail's outer
    # end. Blank (or unreadable) falls back to 0.4155 of the inside width: an unsourced
    # legacy fraction, kept so existing output does not move (review finding CNC-40).
    inside_width_mm = cfg['TOTAL_WIDTH'] - (2 * cfg['STOCK_THICKNESS'])
    user_x = str(values['motor_x_val']).strip()
    try:
        cfg['MOTOR_POCKET_X'] = float(user_x) if user_x else 0.4155 * inside_width_mm
    except ValueError:
        cfg['MOTOR_POCKET_X'] = 0.4155 * inside_width_mm

    # A feature that does not fit is left out of this run and the dialog says why.
    for problem in validate_motor_pocket(cfg):
        warnings.append("Motor pocket left out: " + problem)
        cfg['MOTOR_POCKET_ENABLED'] = False
    for problem in validate_bottom_hatch(cfg):
        warnings.append("Bottom access panel left out: " + problem)
        cfg['BOTTOM_HATCH_ENABLED'] = False
    cfg['CLEATS_ENABLED'] = values['cleats_enabled']   # the rear-panel check reads it
    for problem in validate_rear_hatch(cfg):
        warnings.append("Rear access panel left out: " + problem)
        cfg['HATCH_ENABLED'] = False

    return cfg, warnings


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

    f_front, geom_front = generate_front_bezel_parts(version)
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
    lid = geom_back.get('hatch')
    if lid and hatch_lid_nests(lid['lid_w'], lid['lid_h'], CONFIG):
        # CNC-13: once the window is cut, the offcut holding a nested lid is loose.
        warnings.append("The rear access lid is cut from the front window's offcut: cut the "
                        "lid before the window, or tab the window, so the offcut stays put.")

    f_cleats, cleat_data = generate_french_cleats(version)
    files.update(f_cleats)

    layout_problems = []   # parts placed past a sheet edge or too big for any sheet
    master = generate_master_carbide_layout(version, f_front, f_back, f_top, f_bot, f_left, f_right,
                                            geom_back, cleat_data, problems=layout_problems)
    files.update(master)
    master_key = f"MASTER_LAYOUT_COMBINED_v{version}.svg"

    files[f"VISUALIZATION_COMBINED_RAILS.v{version}.svg"] = generate_combined_visualization(version, rail_paths)
    files[f"OPEN_ME_IN_BLENDER.v{version}.py"] = blender_generator.generate_blender_script(
        version, CONFIG, rail_paths, geom_front, geom_back)
    files[f"OPEN_ME_IN_TRIVISION_v{version}.py"] = blender_generator.generate_trivision_script(
        version, CONFIG, rail_paths, geom_front, geom_back)

    passed, report = verify_dimensions(files.get(master_key), CONFIG, extra_problems=layout_problems)
    return Build(files, master_key, warnings, layout_problems, passed, report)


# ==============================================================================
# 3. WRITE THE OUTPUT FOLDER
# ==============================================================================

def require_output_folder(raw_path):
    """The chosen output folder as a Path. It must already exist: a stale or mistyped
    path once made a stray project folder and restarted the numbering at v1 (CNC-08)."""
    out_path = Path(raw_path)
    if not out_path.is_dir():
        raise ValueError(f"The output folder does not exist:\n{out_path}\n\nChoose one with Browse.")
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


def set_mac_label(filepath, color_idx):
    """Give a file a Finder color label (6 = green). Does nothing where Finder is absent."""
    try:
        cmd = ['osascript', '-e', f'tell application "Finder" to set label index of (POSIX file "{filepath}") to {str(color_idx)}']
        subprocess.run(cmd, capture_output=True)
    except:
        pass


def write_output(out_dir, build, config):
    """Write every built file, plus config.json, into out_dir."""
    for fname, content in build.files.items():
        full_path = out_dir / fname
        with open(full_path, 'w', encoding='utf-8') as fh:
            fh.write(content)
        # A green Finder label on the two files to open first.
        if "OPEN_ME_IN_BLENDER" in fname or "MASTER_LAYOUT_COMBINED" in fname:
            set_mac_label(str(full_path.absolute()), 6)
    with open(out_dir / "config.json", "w", encoding='utf-8') as fh:
        json.dump(config, fh, indent=4)


def generate(config, warnings, out_path):
    """Build one output set from settings and write it to a new "Box SVGs vN" folder
    inside out_path. Returns (version, folder, Build)."""
    version = next_version(out_path)
    out_dir = out_path / f"Box SVGs v{version}"
    out_dir.mkdir(parents=True, exist_ok=True)
    build = build_all(config, version, warnings)
    write_output(out_dir, build, config)
    return version, out_dir, build
