"""Part geometry for the box: rails with finger joints, the front bezel, the back panel,
both access panels and the hanging cleats, plus the checks that say whether a feature fits.

Every generate_* function reads the shared CONFIG dictionary (millimeters, except keys
ending _IN, which are inches) and returns {file name: SVG text} for one part. Geometry is
nominal: Carbide Create applies the bit offsets. The one exception is the finger joints
of a rail's cut file, which carry Joel's 1/8 in roundover (ROUNDOVER_RADIUS): the outline's
joint corners are rounded and a ROUNDOVER file holds the line a roundover bit follows.
Nothing here imports the window."""

import math
from utils import (convert_to_inches, MARGIN_INCHES, CLEAT_MAX_LEN_IN, CLEAT_HOLE_FRACTIONS,
                   REAR_HATCH_FLANGE_IN, BOTTOM_HATCH_FLANGE_IN, POCKET_OVERRUN_IN)

# ==============================================================================
# CONSTANTS - Carbide Create Color Coding
# ==============================================================================
COLOR_PERIMETER = "#ff0000"  # Red - outer cuts and finger joints
COLOR_HOLES = "#0000ff"      # Blue - circular holes
COLOR_POCKETS = "#8fea00"    # Green - shallow pockets (motors)
COLOR_RABBETS = "#e09500"    # Orange - rabbet channels
COLOR_WINDOW = "#af00af"     # Purple - window cutout
COLOR_ROUNDOVER = "#0066ff"  # Bright blue - the line a roundover bit follows around each socket

# Joel's joint roundover, in inches: a constant, never a setting, and not the Router Bit
# field. By hand it is a Whiteside #1980 pilot roundover bit in a trim router; on the
# machine it is a point-cutting roundover bit of the same radius with no pilot, whose
# point follows the ROUNDOVER line at this depth below the face that is up (the outside
# face). The edges under each finger are out of the machine's reach and stay hand work
# (Joel, 2026-12-21).
ROUNDOVER_RADIUS = 0.125

STROKE_WIDTH = "0.001"  # inches - thin stroke for CNC precision

# Rear access panel (January v1.26 spec): fixed lip (rabbet) width and screw holes.
# REAR_HATCH_FLANGE_IN (0.64" lip around the opening) is in utils.py, shared with the preview.
REAR_HATCH_PANEL_HOLE_DIA_IN = 0.28125  # 9/32" holes in the back panel's lip, centered in it
REAR_HATCH_LID_HOLE_DIA_IN = 0.2        # holes in the lid, on the same centers
# CNC-10: solid wood kept between the hatch shelf (pocketed from the outside face) and the
# back panel's edge rebate (pocketed from the inside face); where the two meet, the panel
# is cut through.
REAR_HATCH_EDGE_CLEAR_IN = 0.125
BACK_PANEL_CLEAT_HOLE_R_IN = 0.1        # #10 screw through holes for the box cleat (~0.2" dia)
NEST_CLEAR_EXTRA_IN = 0.125             # CNC-13: wood kept between the window's cut and a nested lid

# Bottom access panel (January v1.27-v1.28 spec).
BOTTOM_HATCH_HEIGHT_IN = 3.395          # fixed opening height across the rail's depth (v1.28)
CLEAT_HEIGHT_IN = 4.0   # both French cleats; the window's checkbox says the same
# BOTTOM_HATCH_FLANGE_IN (0.6" lip around the opening) is in utils.py, shared with the preview.
BOTTOM_HATCH_RAIL_HOLE_DIA_IN = 0.28125 # 9/32" holes in the rail's lip
BOTTOM_HATCH_LID_HOLE_DIA_IN = 0.2      # holes in the lid, on the same centers
BOTTOM_HATCH_HOLE_INSET_IN = 0.25       # from the lip's outer edge to the hole's edge
# NEMA 17 motor mount cut into the bottom lid (v1.28)
NEMA17_BODY_MM = 42.5                   # square body, with clearance
NEMA17_CORNER_R_MM = 4.0
NEMA17_MOUNT_SPACING_MM = 31.0          # hole pattern, square
NEMA17_MOUNT_HOLE_DIA_MM = 3.4          # M3 screw clearance, through; the rail's and the lid's (CNC-39)
NEMA17_WIRE_CHANNEL_IN = 0.5            # 0.5" x 0.5" wiring channel off the body's top edge
# CNC-12: the bottom rail's motor pocket takes the same body size (it was 42.0 mm, with no
# clearance). Its center hole must clear the motor's front boss: the 17HM19-2004S datasheet
# gives a 22 mm boss, 2 mm high (https://www.oyostepper.com/images/upload/File/17HM19-2004S.pdf),
# and the maker's model in this folder (17HM19-2004S Stepper Motor.obj) measures a 42.32 mm
# body and a boss root fillet reaching 22.74 mm at the face. The old 12.7 mm hole held
# the motor about 2 mm off the pocket floor.
MOTOR_POCKET_SIZE_MM = NEMA17_BODY_MM
MOTOR_BOSS_HOLE_DIA_MM = 23.0


# ==============================================================================
# GLOBAL CONFIG
# ==============================================================================
CONFIG = {}

def f(val):
    """Format float to 4 decimal places"""
    return f"{val:.4f}"


# ==============================================================================
# SVG HELPER FUNCTIONS
# ==============================================================================

def create_svg_header(width_in, height_in, title):
    """Create SVG header with inches units for Carbide Create compatibility."""
    # The group's id and data-name become the layer name when Illustrator imports the file.
    layer_name = title

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" 
     width="{f(width_in)}in" 
     height="{f(height_in)}in" 
     viewBox="0 0 {f(width_in)} {f(height_in)}">
  <title>{title}</title>
  <g id="{layer_name}" data-name="{layer_name}">'''

def create_svg_footer():
    return "  </g>\n</svg>"

def create_path(d, color):
    """Create stroke-only path element."""
    return f'  <path d="{d}" fill="none" stroke="{color}" stroke-width="{STROKE_WIDTH}"/>'

def create_circle(cx, cy, r, color):
    """Create stroke-only circle element."""
    return f'  <circle cx="{f(cx)}" cy="{f(cy)}" r="{f(r)}" fill="none" stroke="{color}" stroke-width="{STROKE_WIDTH}"/>'

def create_rect(x, y, w, h, color):
    """Create stroke-only rectangle element."""
    return f'  <rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" fill="none" stroke="{color}" stroke-width="{STROKE_WIDTH}"/>'

# ==============================================================================
# GEOMETRY GENERATION - Carbide Optimized
# ==============================================================================

def compute_finger_layout(edge_len_mm, target_width_mm):
    """Calculate finger count and width for symmetrical odd layout."""
    # Ensure odd number of fingers for symmetry (F-S-F...F or S-F-S...S). The quotient is
    # rounded first: a length that has been to inches and back differs in its last digit,
    # and at an exact half that digit alone would decide between two layouts.
    count = round(round(edge_len_mm / target_width_mm, 9))
    if count % 2 == 0:
        count += 1
    actual_width_mm = edge_len_mm / count
    return count, actual_width_mm

def box_joint(cfg):
    """The box's finger joint as (cells, one cell's width in mm). Every finger edge of the
    box runs along its Depth, and the checks, the joint drawing and the rails all take the
    joint from here: worked out from a depth in inches it could come out a count apart."""
    return compute_finger_layout(cfg['BOX_DEPTH'], cfg.get('TARGET_FINGER_WIDTH', 15.0))

def validate_rail_edge_straightness(path_data, rail_name):
    """
    Check that top and bottom edges are perfectly straight lines.
    Call this AFTER generating each rail perimeter path, BEFORE writing to SVG.
    """
    if not path_data:
        return True

    # Simple parsing of "M x y L x y ..." string
    # Remove commands and split
    clean_data = path_data.replace('M', ' ').replace('L', ' ').replace('Z', ' ')
    tokens = clean_data.split()
    
    coords = []
    # Parse pairs
    for k in range(0, len(tokens), 2):
        if k+1 < len(tokens):
            try:
                # Store as object or tuple with accessors
                coords.append((float(tokens[k]), float(tokens[k+1])))
            except ValueError:
                pass
                
    if not coords:
        return True
    
    # Identify edge Y-values (the main horizontal lines)
    ys = [c[1] for c in coords]
    top_edge_y = min(ys)      # Topmost Y (min Y in SVG)
    bottom_edge_y = max(ys)   # Bottommost Y (max Y in SVG)
    
    # Find all points that SHOULD be on the top edge
    # (points with Y within tolerance of top_edge_y)
    top_edge_points = [y for y in ys if abs(y - top_edge_y) < 0.01]
    
    # Find all points that SHOULD be on the bottom edge
    bottom_edge_points = [y for y in ys if abs(y - bottom_edge_y) < 0.01]
    
    # VALIDATION: All top edge points must have EXACTLY the same Y (within rounding)
    top_y_values = set(round(y, 4) for y in top_edge_points)
    if len(top_y_values) > 1:
        raise ValueError(
            f"{rail_name}: TOP EDGE NOT STRAIGHT! "
            f"Found multiple Y-values: {top_y_values}. "
            f"Expected single value: {top_edge_y}"
        )
    
    # VALIDATION: All bottom edge points must have EXACTLY the same Y
    bottom_y_values = set(round(y, 4) for y in bottom_edge_points)
    if len(bottom_y_values) > 1:
        raise ValueError(
            f"{rail_name}: BOTTOM EDGE NOT STRAIGHT! "
            f"Found multiple Y-values: {bottom_y_values}. "
            f"Expected single value: {bottom_edge_y}"
        )
    
    return True

def joint_roundover_problem(cfg=None):
    """Why the machine cannot cut the joint roundover on this box, as one sentence; None
    when it can. The bit is 2 x ROUNDOVER_RADIUS across, so it needs sockets that wide to
    run in, fingers that wide to leave wood between two roundovers, and stock that thick
    to leave room for the hand roundover on the other face."""
    cfg = CONFIG if cfg is None else cfg
    need = 2 * ROUNDOVER_RADIUS
    stock = convert_to_inches(cfg['STOCK_THICKNESS'])
    if stock < need - 1e-9:
        return f'the stock is {stock:.3f} in thick and the roundover needs {need:g} in'
    count, cell_mm = box_joint(cfg)
    if count < 3:
        return 'the corners have no fingers'
    finger = convert_to_inches(cell_mm - cfg.get('FIT_TOLERANCE', 0.254))
    if finger < need - 1e-9:
        return f'each finger is {finger:.3f} in wide and the roundover bit needs {need:g} in'
    return None


def _outline_corners(path_d):
    """The corners of an outline written as 'M x y L x y ... Z': repeated points and
    points along a straight run are dropped."""
    numbers = [float(t) for t in path_d.replace('M', ' ').replace('L', ' ').replace('Z', ' ').split()]
    points = []
    for x, y in zip(numbers[0::2], numbers[1::2]):
        if not points or abs(x - points[-1][0]) > 1e-7 or abs(y - points[-1][1]) > 1e-7:
            points.append((x, y))
    if len(points) > 1 and abs(points[0][0] - points[-1][0]) < 1e-7 and abs(points[0][1] - points[-1][1]) < 1e-7:
        points.pop()
    changed = True
    while changed:
        changed = False
        for i in range(len(points)):
            (ax_, ay_), (bx, by), (cx, cy) = points[i - 1], points[i], points[(i + 1) % len(points)]
            if abs((bx - ax_) * (cy - by) - (by - ay_) * (cx - bx)) < 1e-9:
                del points[i]
                changed = True
                break
    return points


def _rounded_path(points, radii, closed=True):
    """Path data through `points`, each corner with a radius cut back and joined by an
    arc. Coordinates are SVG's (y down), so a positive turn is a clockwise arc."""
    cmds = []
    n = len(points)
    for i, ((px, py), r) in enumerate(zip(points, radii)):
        if r <= 0 or (not closed and i in (0, n - 1)):
            cmds.append(f"{'L' if cmds else 'M'} {f(px)} {f(py)}")
            continue
        (qx, qy), (nx, ny) = points[i - 1], points[(i + 1) % n]
        din = (px - qx, py - qy)
        dout = (nx - px, ny - py)
        lin, lout = math.hypot(*din), math.hypot(*dout)
        sx, sy = px - din[0] / lin * r, py - din[1] / lin * r
        ex, ey = px + dout[0] / lout * r, py + dout[1] / lout * r
        sweep = 1 if din[0] * dout[1] - din[1] * dout[0] > 0 else 0
        cmds.append(f"{'L' if cmds else 'M'} {f(sx)} {f(sy)}")
        cmds.append(f"A {f(r)} {f(r)} 0 0 {sweep} {f(ex)} {f(ey)}")
    if closed:
        cmds.append("Z")
    return " ".join(cmds)


def lid_outline_d(x, y, w, h):
    """An access lid's outline or its plug's, as one path with rounded corners. The recess
    and the opening it drops into are cut with corners as round as the bit, so the lid's
    are drawn at ROUNDOVER_RADIUS, or at the bit's radius where that is larger (CNC-207)."""
    r = min(lid_corner_radius_in(), w / 2.0, h / 2.0)
    return _rounded_path([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], [r] * 4)


def lid_corner_radius_in():
    return max(ROUNDOVER_RADIUS, convert_to_inches(CONFIG.get('TOOL_D_PRIMARY', 6.35)) / 2.0)


def lid_step_boundary(x, y, w, h):
    """The outer boundary of a lid's step, drawn past the lid's outline into the waste. With
    the plug's line inside it, the pocket is the lip between the two (CNC-202: the plug's
    line alone pocketed the plug). It is the last shape of a lid's file."""
    o = POCKET_OVERRUN_IN
    return create_rect(x - o, y - o, w + 2 * o, h + 2 * o, COLOR_RABBETS)


def joint_cut_paths(path_d, stock_thk, with_roundover=True):
    """A rail's outline as it is cut, and the lines its roundover bit follows.

    `path_d` is the nominal outline, all square corners. Returned first is the same
    outline with every corner of its finger joints rounded to ROUNDOVER_RADIUS (less
    where a side is too short): the foot corners of each socket and the two corners of
    each finger's end. Corners on the rail's two long edges stay square: the end
    finger's free side, and the box's front and back edges.

    Returned second is one closed loop for each socket: down one side, across the
    foot and up the other, on the cut outline, then straight across the socket's mouth,
    which is waste. Each side runs straight on to the finger's end, so the valley runs
    out through the box's corner edge and the bit never turns onto that edge. A bit of
    ROUNDOVER_RADIUS with no pilot, its point on the loop and ROUNDOVER_RADIUS deep,
    rounds the outside face along every internal cut of the joint. Empty when
    `with_roundover` is false."""
    points = _outline_corners(path_d)
    ys = [p[1] for p in points]
    y_lo, y_hi = min(ys), max(ys)
    xs = [p[0] for p in points]

    def on_long_edge(y):
        return abs(y - y_lo) < 1e-7 or abs(y - y_hi) < 1e-7

    radii = []
    for i, (px, py) in enumerate(points):
        if on_long_edge(py):
            radii.append(0.0)
            continue
        (qx, qy), (nx, ny) = points[i - 1], points[(i + 1) % len(points)]
        radii.append(min(ROUNDOVER_RADIUS, math.hypot(px - qx, py - qy) / 2.0, math.hypot(nx - px, ny - py) / 2.0))
    radius_at = {(round(px, 6), round(py, 6)): r for (px, py), r in zip(points, radii)}
    cut_d = _rounded_path(points, radii)

    loops = []
    if with_roundover:
        for tip, foot in ((min(xs), min(xs) + stock_thk), (max(xs), max(xs) - stock_thk)):
            for i, (px, py) in enumerate(points):
                nx, ny = points[(i + 1) % len(points)]
                # The outline's numbers are written to four decimal places.
                if abs(px - foot) > 2e-4 or abs(nx - foot) > 2e-4:
                    continue        # not a socket's foot
                loop = [(tip, py), (px, py), (nx, ny), (tip, ny)]
                loop_r = [0.0, radius_at.get((round(px, 6), round(py, 6)), 0.0),
                          radius_at.get((round(nx, 6), round(ny, 6)), 0.0), 0.0]
                loops.append(_rounded_path(loop, loop_r))
    return cut_d, loops


def generate_perimeter_with_fingers(part_name, width_in, height_in, finger_config):
    """
    Generate perimeter path with HALF-ROUND FINGER JOINTS.
    """
    
    # 1. HELPER CONSTANTS
    stock_thk = convert_to_inches(CONFIG['STOCK_THICKNESS'])
    
    # Protrusion set to 0.0 for flush fingers (Manual Roundover does not add length)
    # Fingers are exactly stock_thk long (flush with the mating side's outer face);
    # the glue gap is taken from the finger WIDTH only (fit_tol/2 each side).
    protrusion = 0.0
    
    # Canvas definitions required for return
    canvas_w = width_in + 4.0
    canvas_h = height_in + 4.0
    
    # Tolerance: Shrink MALE Fingers
    fit_tol = convert_to_inches(CONFIG.get('FIT_TOLERANCE', 0.254)) # Defaults to 0.010" (0.254mm) 
    
    # 2. PATH GENERATION STATE
    path_cmds = []
    
    left_type = finger_config.get('left')
    right_type = finger_config.get('right')
    top_type = finger_config.get('top')
    bottom_type = finger_config.get('bottom')

    ax = MARGIN_INCHES
    ay = MARGIN_INCHES
    
    # Store exact Y-coordinates for snapping
    top_edge_y = ay
    bottom_edge_y = ay + height_in
    
    # Determine Start Point (Top-Left)
    start_x = ax
    start_y = ay
    
    # If Left Edge starts with Socket (Top-Left is Socket)
    if left_type == 'sockets':
        start_x += stock_thk
        
    path_cmds.append(f"M {f(start_x)} {f(start_y)}")
    
    # -------------------------------------------------------------------------
    # TOP EDGE (Left to Right)
    # -------------------------------------------------------------------------
    if top_type:
        count, finger_w_mm = box_joint(CONFIG)
        finger_w = convert_to_inches(finger_w_mm)
        
        for i in range(count):
            x_start = ax + (i * finger_w)
            x_end = ax + ((i + 1) * finger_w)
            is_active = (i % 2 == 0)
            
            if top_type == 'fingers' and is_active:
                # PROUD FINGER (UP)
                f_start = x_start + (fit_tol / 2.0)
                f_end = x_end - (fit_tol / 2.0)
                # January v1.26 port: length decoupled from the glue gap (flush fit)
                f_height = (stock_thk + protrusion)
                
                # Snap Check? Usually Top/Bottom fingers are not the corner issue, 
                # but let's be consistent if needed. 
                # Guidance focused on Rail Perimeter corners (Left/Right fingers).
                # Leaving Top/Bottom logic as is unless issues arise.
                
                path_cmds.append(f"L {f(f_start)} {f(ay)}")
                path_cmds.append(f"L {f(f_start)} {f(ay - f_height)}")
                path_cmds.append(f"L {f(f_end)} {f(ay - f_height)}")
                path_cmds.append(f"L {f(f_end)} {f(ay)}")
                path_cmds.append(f"L {f(x_end)} {f(ay)}")
            else:
                path_cmds.append(f"L {f(x_end)} {f(ay)}")
    else:
        target_x = ax + width_in
        if right_type == 'sockets':
            target_x -= stock_thk
        path_cmds.append(f"L {f(target_x)} {f(ay)}")

    # -------------------------------------------------------------------------
    # RIGHT EDGE (Top to Bottom)
    # -------------------------------------------------------------------------
    rx = ax + width_in
    if right_type:
        count, finger_w_mm = box_joint(CONFIG)
        finger_w = convert_to_inches(finger_w_mm)
        
        for i in range(count):
            y_start = ay + (i * finger_w)
            y_end = ay + ((i + 1) * finger_w)
            is_active = (i % 2 == 0)
            
            if right_type == 'fingers' and is_active:
                f_start = y_start + (fit_tol / 2.0)
                f_end = y_end - (fit_tol / 2.0)
                
                # FIX: Snap First and Last Fingers to Exact Edge Y
                if i == 0:
                    f_start = top_edge_y
                if i == count - 1:
                    f_end = bottom_edge_y
                    
                # January v1.26 port: length decoupled from the glue gap (flush fit)
                f_len = (stock_thk + protrusion)
                path_cmds.append(f"L {f(rx)} {f(f_start)}")
                path_cmds.append(f"L {f(rx + f_len)} {f(f_start)}")
                path_cmds.append(f"L {f(rx + f_len)} {f(f_end)}")
                path_cmds.append(f"L {f(rx)} {f(f_end)}")
                path_cmds.append(f"L {f(rx)} {f(y_end)}")
            
            elif right_type == 'sockets' and is_active:
                f_len = stock_thk
                if i > 0:
                    path_cmds.append(f"L {f(rx)} {f(y_start)}")
                    path_cmds.append(f"L {f(rx - f_len)} {f(y_start)}")
                
                path_cmds.append(f"L {f(rx - f_len)} {f(y_end)}")
                
                if i < count - 1:
                    path_cmds.append(f"L {f(rx)} {f(y_end)}")
            else:
                path_cmds.append(f"L {f(rx)} {f(y_end)}")
    else:
        target_y = ay + height_in
        if bottom_type == 'sockets':
            target_y -= stock_thk
        path_cmds.append(f"L {f(rx)} {f(target_y)}")

    # -------------------------------------------------------------------------
    # BOTTOM EDGE (Right to Left)
    # -------------------------------------------------------------------------
    by = ay + height_in
    if bottom_type:
        count, finger_w_mm = box_joint(CONFIG)
        finger_w = convert_to_inches(finger_w_mm)
        
        for i in range(count):
            x_start = ax + width_in - (i * finger_w)
            x_end = ax + width_in - ((i + 1) * finger_w)
            is_active = (i % 2 == 0)
            
            if bottom_type == 'fingers' and is_active:
                f_start = x_start - (fit_tol / 2.0)
                f_end = x_end + (fit_tol / 2.0)
                # January v1.26 port: length decoupled from the glue gap (flush fit)
                f_height = (stock_thk + protrusion)
                path_cmds.append(f"L {f(f_start)} {f(by)}")
                path_cmds.append(f"L {f(f_start)} {f(by + f_height)}")
                path_cmds.append(f"L {f(f_end)} {f(by + f_height)}")
                path_cmds.append(f"L {f(f_end)} {f(by)}")
                path_cmds.append(f"L {f(x_end)} {f(by)}")
            else:
                path_cmds.append(f"L {f(x_end)} {f(by)}")
    else:
        target_x = ax
        if left_type == 'sockets':
            target_x += stock_thk
        path_cmds.append(f"L {f(target_x)} {f(by)}")

    # -------------------------------------------------------------------------
    # LEFT EDGE (Bottom to Top)
    # -------------------------------------------------------------------------
    lx = ax
    if left_type:
        count, finger_w_mm = box_joint(CONFIG)
        finger_w = convert_to_inches(finger_w_mm)
        
        for i in range(count):
            y_start = ay + height_in - (i * finger_w)
            y_end = ay + height_in - ((i + 1) * finger_w)
            is_active = (i % 2 == 0)
            
            if left_type == 'fingers' and is_active:
                f_start = y_start - (fit_tol / 2.0)
                f_end = y_end + (fit_tol / 2.0)
                
                # FIX: Snap First and Last Fingers to Exact Edge Y
                if i == 0:
                    f_start = bottom_edge_y
                if i == count - 1:
                    f_end = top_edge_y
                    
                # January v1.26 port: length decoupled from the glue gap (flush fit)
                f_len = (stock_thk + protrusion)
                path_cmds.append(f"L {f(lx)} {f(f_start)}")
                path_cmds.append(f"L {f(lx - f_len)} {f(f_start)}")
                path_cmds.append(f"L {f(lx - f_len)} {f(f_end)}")
                path_cmds.append(f"L {f(lx)} {f(f_end)}")
                path_cmds.append(f"L {f(lx)} {f(y_end)}")
            
            elif left_type == 'sockets' and is_active:
                f_len = stock_thk
                if i > 0:
                    path_cmds.append(f"L {f(lx)} {f(y_start)}")
                    path_cmds.append(f"L {f(lx + f_len)} {f(y_start)}")
                
                path_cmds.append(f"L {f(lx + f_len)} {f(y_end)}")
                
                if i < count - 1:
                    path_cmds.append(f"L {f(lx)} {f(y_end)}")
            else:
                path_cmds.append(f"L {f(lx)} {f(y_end)}")
    else:
        path_cmds.append(f"L {f(lx)} {f(ay)}")
        
    path_cmds.append("Z")
        
    return " ".join(path_cmds), canvas_w, canvas_h

def generate_combined_visualization(version, paths):
    """
    Generate a combined visualization of all 4 rails side-by-side.
    """
    canvas_w = 30.0
    canvas_h = 9.0
    
    # Coordinates (X, Y)
    coords = {
        'TOP': (2.3765, 2.0),
        'LEFT': (9.7922, 2.0),
        'BOTTOM': (15.1527, 2.0),
        'RIGHT': (22.4568, 2.0)
    }
    
    # Colors
    colors = {
        'TOP': "#e5db1f",
        'LEFT': "#1abce8",
        'BOTTOM': "#f975e6",
        'RIGHT': "#14f4af"
    }
    
    lines = []
    lines.append(f'<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{f(canvas_w)}in" height="{f(canvas_h)}in" viewBox="0 0 {f(canvas_w)} {f(canvas_h)}">')
    lines.append(f'  <title>COMBINED_RAILS_VISUALIZATION</title>')
    # Each rail is its own top-level group, so every part stays individually selectable.
    for key in ['TOP', 'LEFT', 'BOTTOM', 'RIGHT']:
        if key in paths:
            path_d = paths[key]
            x, y = coords[key]
            fill = colors[key]
            
            # Named Group for the Part
            lines.append(f'    <g id="{key}" data-name="{key}" transform="translate({f(x)}, {f(y)})">')
            lines.append(f'      <path d="{path_d}" fill="{fill}" stroke="#000000" stroke-width="{STROKE_WIDTH}"/>')
            lines.append(f'    </g>')
            
    lines.append('</svg>')
    
    return "\n".join(lines)

def generate_front_bezel_parts(version):
    """Generate FRONT_BEZEL SVGs (PERIMETER, WINDOW, RABBETS)."""
    # Outer Dimensions = Total Box Width/Height (covers outer extent)
    width_in = convert_to_inches(CONFIG['TOTAL_WIDTH'])
    height_in = convert_to_inches(CONFIG['TOTAL_HEIGHT'])
    
    stock_thk = convert_to_inches(CONFIG['STOCK_THICKNESS'])

    # M5 FIX: prefer the physical rim width (inches). Fall back to the legacy proxy
    # (stock - FRONT_RABBET_WIDTH) so old configs still behave identically.
    if 'FRONT_RIM_WIDTH_IN' in CONFIG:
        rim_width = CONFIG['FRONT_RIM_WIDTH_IN']
    else:
        rim_width = stock_thk - CONFIG.get('FRONT_RABBET_WIDTH', 0.3)

    # Check for validity
    if rim_width < 0: rim_width = 0
    
    inner_w = width_in - (2 * rim_width)
    inner_h = height_in - (2 * rim_width)
    
    canvas_w = width_in + (2 * MARGIN_INCHES)
    canvas_h = height_in + (2 * MARGIN_INCHES)
    
    finger_config = {'top': None, 'right': None, 'bottom': None, 'left': None}
    
    files = {}
    
    # PERIMETER
    perimeter_elements = []
    perimeter_elements.append(create_svg_header(canvas_w, canvas_h, f"FRONT_BEZEL_PERIMETER"))
    path_d, _, _ = generate_perimeter_with_fingers("FRONT_BEZEL", width_in, height_in, finger_config)
    
    validate_rail_edge_straightness(path_d, "FRONT_BEZEL_PERIMETER")   # raises on a crooked edge
    perimeter_elements.append(create_path(path_d, COLOR_PERIMETER))
    perimeter_elements.append(create_svg_footer())
    files[f"FRONT_BEZEL_PERIMETER.v{version}.svg"] = "\n".join(perimeter_elements)
    
    # WINDOW
    ax = MARGIN_INCHES
    ay = MARGIN_INCHES
    
    # Check if enabled
    window_enabled = CONFIG.get('WINDOW_ENABLED', True)
    
    window_elements = []
    
    if window_enabled and 'WINDOW_WIDTH_IN' in CONFIG and 'WINDOW_HEIGHT_IN' in CONFIG:
        win_w = CONFIG['WINDOW_WIDTH_IN']
        win_h = CONFIG['WINDOW_HEIGHT_IN']
        
        # Center the window
        # Explicit Centering Logic
        win_x = ax + (width_in / 2.0) - (win_w / 2.0)
        win_y = ay + (height_in / 2.0) - (win_h / 2.0)
        
        window_elements.append(create_svg_header(canvas_w, canvas_h, f"FRONT_BEZEL_WINDOW"))
        window_d = f"M {f(win_x)} {f(win_y)} L {f(win_x)} {f(win_y + win_h)} L {f(win_x + win_w)} {f(win_y + win_h)} L {f(win_x + win_w)} {f(win_y)} Z"
        window_elements.append(create_path(window_d, COLOR_WINDOW))
        window_elements.append(create_svg_footer())
        files[f"FRONT_BEZEL_WINDOW.v{version}.svg"] = "\n".join(window_elements)
    else:
        window_d = ""   # no window: nothing is drawn for it

    # RABBETS (Stepped Plug)
    # This defines the area to be machined to create the "Plug". 
    # Usually this is the 'Outer Ring' between Perimeter and Inner Rect.
    # We will provide BOTH rectangles so CAM user can select region.
    rabbets_elements = []
    rabbets_elements.append(create_svg_header(canvas_w, canvas_h, f"FRONT_BEZEL_RABBETS"))
    
    # 1. Outer Rect (Perimeter)
    rabbets_elements.append(create_rect(ax, ay, width_in, height_in, COLOR_RABBETS))
    
    # 2. Inner Rect (Plug)
    rab_x = ax + rim_width
    rab_y = ay + rim_width
    rabbets_elements.append(create_rect(rab_x, rab_y, inner_w, inner_h, COLOR_RABBETS))
    
    rabbets_elements.append(create_svg_footer())
    files[f"FRONT_BEZEL_RABBETS.v{version}.svg"] = "\n".join(rabbets_elements)
    
    # VISUALIZATION
    viz_elements = []
    viz_elements.append(create_svg_header(canvas_w, canvas_h, f"VISUALIZATION_FRONT_BEZEL.v{version}"))
    viz_elements.append(create_path(path_d, COLOR_PERIMETER))
    if window_d:
        viz_elements.append(create_path(window_d, COLOR_WINDOW))
    # Visualize Rabbet Inner Line
    viz_elements.append(create_rect(rab_x, rab_y, inner_w, inner_h, COLOR_RABBETS))
    viz_elements.append(create_svg_footer())
    files[f"VISUALIZATION_FRONT_BEZEL.v{version}.svg"] = "\n".join(viz_elements)
    
    geometry_data = {
        'perimeter_d': path_d,
        'window_d': window_d,
        'rabbet_outer_rect': (ax, ay, width_in, height_in),
        'rabbet_inner_rect': (rab_x, rab_y, inner_w, inner_h),
        'rim_width': rim_width
    }
    
    return files, geometry_data

def bottom_hatch_lid_size_in(cfg=None):
    """Outer size (inches) of the bottom-hatch lid: opening plus the lip on each side, less
    the fit clearance (H7). Shared by the rail generator and the master layout's packing."""
    cfg = CONFIG if cfg is None else cfg
    bh_w_in = convert_to_inches(cfg.get('BOTTOM_HATCH_WIDTH', 0))
    gg_in = convert_to_inches(cfg.get('FIT_TOLERANCE', 0.5))
    return (bh_w_in + 2 * BOTTOM_HATCH_FLANGE_IN - gg_in,
            BOTTOM_HATCH_HEIGHT_IN + 2 * BOTTOM_HATCH_FLANGE_IN - gg_in)

def validate_motor_pocket(cfg):
    """CNC-06: the bottom rail's motor pocket is centered in the rail's depth and must fit
    between the front and back panels' plugs (stock/2 each). Returns problems as plain
    sentences for the dialog; empty when it fits or is switched off."""
    if not cfg.get('MOTOR_POCKET_ENABLED', False):
        return []
    stock = convert_to_inches(cfg['STOCK_THICKNESS'])
    clear = convert_to_inches(cfg['BOX_DEPTH']) - stock
    pocket = convert_to_inches(cfg.get('MOTOR_POCKET_SIZE', MOTOR_POCKET_SIZE_MM))
    if pocket > clear + 1e-9:
        return [f'the {pocket:.3f}" motor pocket is wider than the {clear:.3f}" of bottom rail '
                f'left clear between the front and back panels.']
    # CNC-101: it must also lie along the rail body, between the corner fingers. Same origin
    # as generate_rail_parts: Motor X is millimeters from the box's outer left face, one stock
    # thickness left of the rail body.
    rail_w = convert_to_inches(cfg['TOTAL_WIDTH']) - 2 * stock
    m_c = convert_to_inches(cfg.get('MOTOR_POCKET_X', 0)) - stock
    if m_c - pocket / 2.0 < -1e-9 or m_c + pocket / 2.0 > rail_w + 1e-9:
        return [f'it would span {m_c - pocket / 2.0:.3f}" to {m_c + pocket / 2.0:.3f}" along a bottom rail '
                f'that is {rail_w:.3f}" long inside the box. Motor X is millimeters from the box\'s '
                f'outer left face.']
    return []

def validate_bottom_hatch(cfg):
    """CNC-06: problems that make the bottom access panel unbuildable, as plain sentences
    for the dialog; empty when it fits or is switched off. Its shelf (opening plus lip)
    must fit the bottom rail's depth less one stock thickness (each panel's plug takes
    stock/2), stay within the rail body's length, and clear the motor pocket."""
    if not cfg.get('BOTTOM_HATCH_ENABLED', False):
        return []
    stock = convert_to_inches(cfg['STOCK_THICKNESS'])
    clear = convert_to_inches(cfg['BOX_DEPTH']) - stock
    rail_w = convert_to_inches(cfg['TOTAL_WIDTH']) - 2 * stock
    bh_w = convert_to_inches(cfg.get('BOTTOM_HATCH_WIDTH', 0))
    if bh_w <= 0:
        return ['its width is blank or zero.']
    problems = []
    shelf_w = bh_w + 2 * BOTTOM_HATCH_FLANGE_IN
    shelf_h = BOTTOM_HATCH_HEIGHT_IN + 2 * BOTTOM_HATCH_FLANGE_IN
    if shelf_h > clear + 1e-9:
        problems.append(f'it needs {shelf_h:.3f}" of the bottom rail\'s depth (the {BOTTOM_HATCH_HEIGHT_IN}" '
                        f'opening plus a {BOTTOM_HATCH_FLANGE_IN}" lip on each side), but only {clear:.3f}" '
                        f'is clear between the front and back panels.')
    center_x = rail_w * cfg.get('BOTTOM_HATCH_X_PCT', 50.0) / 100.0
    left, right = center_x - shelf_w / 2.0, center_x + shelf_w / 2.0
    if left < -1e-9 or right > rail_w + 1e-9:
        problems.append(f'its lip would run from {left:.3f}" to {right:.3f}" along a bottom rail that is '
                        f'{rail_w:.3f}" long inside the box.')
    if cfg.get('MOTOR_POCKET_ENABLED', False):
        # Same origin as generate_rail_parts: the pocket center sits MOTOR_POCKET_X from the
        # rail's outer end, one stock thickness left of the rail body. Both features are
        # centered in the rail's depth, so they collide whenever their lengths overlap.
        m_c = convert_to_inches(cfg.get('MOTOR_POCKET_X', 0)) - stock
        m_half = convert_to_inches(cfg.get('MOTOR_POCKET_SIZE', MOTOR_POCKET_SIZE_MM)) / 2.0
        if m_c + m_half > left and m_c - m_half < right:
            problems.append(f'it overlaps the motor pocket, which spans {m_c - m_half:.3f}" to '
                            f'{m_c + m_half:.3f}" along the same rail.')
    return problems

def back_rim_width_in(cfg):
    """Width (inches) of the back panel's edge rebate, as generate_back_panel_parts cuts it."""
    # M5 FIX: prefer the physical rim width (inches); fall back to the legacy proxy.
    if 'BACK_RIM_WIDTH_IN' in cfg:
        rim = cfg['BACK_RIM_WIDTH_IN']
    else:
        rim = convert_to_inches(cfg['STOCK_THICKNESS']) - cfg.get('BACK_RABBET_WIDTH', 0.3)
    return max(rim, 0)

def rear_hatch_layout_in(cfg):
    """Rear access panel geometry in inches, shared by the back-panel cut files, the
    rear-hatch check and the Blender preview. The Width/Height percentages set the shelf
    (lid) footprint by the pre-v1.26 rule: opening plus a lip of stock/2 - glue gap each
    side. January v1.26 fixed the lip at REAR_HATCH_FLANGE_IN and shrank the opening to
    match, so the shelf stays where it was. The opening is centered across the panel, its
    bottom edge one stock thickness + 0.5" + the raise above the panel's bottom edge."""
    width_in = convert_to_inches(cfg['TOTAL_WIDTH'])
    stock = convert_to_inches(cfg['STOCK_THICKNESS'])
    fit = convert_to_inches(cfg.get('FIT_TOLERANCE', 0.254))
    old_flange = (stock / 2.0) - fit
    shelf_w = width_in * (cfg.get('HATCH_WIDTH_PCT', 50.0) / 100.0) + (2 * old_flange)
    shelf_h = convert_to_inches(cfg['TOTAL_HEIGHT']) * (cfg.get('HATCH_HEIGHT_PCT', 33.0) / 100.0) + (2 * old_flange)
    open_bottom = stock + 0.5 + cfg.get('HATCH_RAISE_IN', 0.0)
    return {
        'shelf_w': shelf_w, 'shelf_h': shelf_h,
        'open_w': shelf_w - (2 * REAR_HATCH_FLANGE_IN),
        'open_h': shelf_h - (2 * REAR_HATCH_FLANGE_IN),
        'open_bottom': open_bottom,                         # from the panel's bottom edge
        'shelf_left': (width_in - shelf_w) / 2.0,           # from the panel's left edge
        'shelf_bottom': open_bottom - REAR_HATCH_FLANGE_IN, # from the panel's bottom edge
        'old_flange': old_flange,
        'fit': fit,
    }

def rear_hatch_lid_in(cfg):
    """The rear access lid's outer size in inches: its shelf less the Glue Gap."""
    L = rear_hatch_layout_in(cfg)
    return L['shelf_w'] - L['fit'], L['shelf_h'] - L['fit']

def hatch_lid_nests(lid_w, lid_h, cfg):
    """CNC-13: whether the rear-hatch lid is cut from the front window's offcut. The window
    is an inside contour, so its bit runs up to one diameter inside the window line; the
    lid nests only when that leaves NEST_CLEAR_EXTRA_IN of wood before the lid on every
    side. The Router Bit field (TOOL_D_PRIMARY) sets the diameter."""
    if not cfg.get('WINDOW_ENABLED', False):
        return False
    need = convert_to_inches(cfg.get('TOOL_D_PRIMARY', 6.35)) + NEST_CLEAR_EXTRA_IN
    return ((cfg.get('WINDOW_WIDTH_IN', 0) - lid_w) / 2.0 >= need - 1e-9 and
            (cfg.get('WINDOW_HEIGHT_IN', 0) - lid_h) / 2.0 >= need - 1e-9)

def validate_rear_hatch(cfg):
    """CNC-10: problems that make the rear access panel unbuildable, as plain sentences for
    the dialog; empty when it fits or is switched off. Its shelf must keep
    REAR_HATCH_EDGE_CLEAR_IN of solid wood inside the back panel's edge rebate on every
    side, and must stay clear of the hanging cleat, centered on a screw row a third of the
    way down (CNC-103)."""
    if not cfg.get('HATCH_ENABLED', False):
        return []
    L = rear_hatch_layout_in(cfg)
    if L['open_w'] <= 0 or L['open_h'] <= 0:
        return [f'its opening would be {L["open_w"]:.3f}" x {L["open_h"]:.3f}" once the '
                f'{REAR_HATCH_FLANGE_IN}" lip is taken off each side. Raise Width % or Height %.']
    width_in = convert_to_inches(cfg['TOTAL_WIDTH'])
    height_in = convert_to_inches(cfg['TOTAL_HEIGHT'])
    rim = back_rim_width_in(cfg)
    need = rim + REAR_HATCH_EDGE_CLEAR_IN

    def near(dist, where):
        gap = dist - rim
        if gap < 0:
            return (f'its lip runs {-gap:.3f}" into the back panel\'s {rim:.3f}" edge rebate at the {where}, '
                    f'which is cut from the other face, so the panel would be cut through there')
        return (f'its lip comes within {gap:.3f}" of the back panel\'s {rim:.3f}" edge rebate at the {where}, '
                f'which is cut from the other face; it needs {REAR_HATCH_EDGE_CLEAR_IN}" of solid wood there')

    problems = []
    if L['shelf_left'] < need - 1e-9:
        max_pct = (width_in - 2 * need - 2 * L['old_flange']) / width_in * 100.0
        hint = f' Use a Width % of {math.floor(round(max_pct * 10, 6)) / 10:.1f} or less.' if max_pct > 0 else ''
        problems.append(near(L['shelf_left'], 'left and right') + '.' + hint)
    if L['shelf_bottom'] < need - 1e-9:
        min_raise = cfg.get('HATCH_RAISE_IN', 0.0) + (need - L['shelf_bottom'])
        problems.append(near(L['shelf_bottom'], 'bottom') +
                        f'. Set Raise Panel to at least {math.ceil(round(min_raise * 1000, 6)) / 1000:.3f}".')
    top = height_in - (L['shelf_bottom'] + L['shelf_h'])
    if top < need - 1e-9:
        problems.append(near(top, 'top') + f'. Lower Raise Panel by {need - top:.3f}" or reduce Height %.')
    if cfg.get('CLEATS_ENABLED', True):
        row = height_in * 2.0 / 3.0            # the cleat screw holes, from the bottom edge
        # CNC-103: the box cleat is CLEAT_HEIGHT_IN high and centered on its screw row, so it
        # covers half its height either side of the row; the lid must clear the whole body.
        reach = CLEAT_HEIGHT_IN / 2.0 + REAR_HATCH_EDGE_CLEAR_IN
        if L['shelf_bottom'] - reach < row < L['shelf_bottom'] + L['shelf_h'] + reach:
            problems.append(f'it would sit under the hanging cleat, which is screwed on {height_in / 3.0:.3f}" '
                            f'below the top of the back panel and covers {CLEAT_HEIGHT_IN / 2.0:g}" above and '
                            f'below that line; keep the lid {REAR_HATCH_EDGE_CLEAR_IN}" clear of it.')
    return problems

def generate_rail_parts(rail_name, is_horizontal, has_motor_pocket, version):
    """Generate rail SVGs (PERIMETER, HOLES, POCKETS)."""
    stock_thk = convert_to_inches(CONFIG['STOCK_THICKNESS'])

    # Calculate Base Width for Perimeter Generation
    if is_horizontal:
        rail_w_in = convert_to_inches(CONFIG['TOTAL_WIDTH']) - (2 * stock_thk)
        rail_h_in = convert_to_inches(CONFIG['BOX_DEPTH'])
        finger_config = {'top': None, 'right': 'fingers', 'bottom': None, 'left': 'fingers'}
        
        feature_start_x = -stock_thk  # Relative to ax
        feature_width = convert_to_inches(CONFIG['TOTAL_WIDTH'])
        
    else:
        rail_w_in = convert_to_inches(CONFIG['TOTAL_HEIGHT'])
        rail_h_in = convert_to_inches(CONFIG['BOX_DEPTH'])
        finger_config = {'top': None, 'right': 'sockets', 'bottom': None, 'left': 'sockets'}
        
        feature_start_x = 0
        feature_width = rail_w_in

    path_d, p_width, p_height = generate_perimeter_with_fingers(rail_name, rail_w_in, rail_h_in, finger_config)
    
    validate_rail_edge_straightness(path_d, f"{rail_name}_PERIMETER")   # raises on a crooked edge
    
    canvas_w = p_width
    canvas_h = p_height
    ax = MARGIN_INCHES
    ay = MARGIN_INCHES
    
    files = {}
    
    # PERIMETER, as it is cut: the joints' corners rounded. `path_d`, returned to the
    # caller for the 3D model and the overview drawing, stays the nominal outline.
    cut_d, roundover_loops = joint_cut_paths(path_d, stock_thk, with_roundover=joint_roundover_problem() is None)
    perimeter_elements = []
    perimeter_elements.append(create_svg_header(canvas_w, canvas_h, f"{rail_name}_PERIMETER"))
    perimeter_elements.append(create_path(cut_d, COLOR_PERIMETER))
    perimeter_elements.append(create_svg_footer())
    files[f"{rail_name}_PERIMETER.v{version}.svg"] = "\n".join(perimeter_elements)

    # ROUNDOVER: the line a pilotless roundover bit follows around each socket.
    if roundover_loops:
        roundover_elements = [create_svg_header(canvas_w, canvas_h, f"{rail_name}_ROUNDOVER")]
        roundover_elements.extend(create_path(d, COLOR_ROUNDOVER) for d in roundover_loops)
        roundover_elements.append(create_svg_footer())
        files[f"{rail_name}_ROUNDOVER.v{version}.svg"] = "\n".join(roundover_elements)
    
    # HOLES / POCKETS
    holes_elements = []
    pockets_elements = []
    motor_x_in = 0
    motor_y_in = 0
    pocket_in = 0
    
    if has_motor_pocket and CONFIG.get('MOTOR_POCKET_ENABLED', False):
        holes_elements.append(create_svg_header(canvas_w, canvas_h, f"{rail_name}_HOLES"))
        pockets_elements.append(create_svg_header(canvas_w, canvas_h, f"{rail_name}_POCKETS"))
        
        # Calculate Motor Center X
        # CONFIG['MOTOR_POCKET_X'] is user-defined distance from Left Edge.
        # Our Physical Left Edge is at `ax + feature_start_x`.
        user_x = convert_to_inches(CONFIG.get('MOTOR_POCKET_X', 0))
        motor_x_in = feature_start_x + user_x
        
        motor_y_in = rail_h_in / 2
        
        pocket_mm = CONFIG.get('MOTOR_POCKET_SIZE', MOTOR_POCKET_SIZE_MM)
        pocket_in = convert_to_inches(pocket_mm)
        pockets_elements.append(create_rect(ax + motor_x_in - pocket_in/2, ay + motor_y_in - pocket_in/2, pocket_in, pocket_in, COLOR_POCKETS))
        
        # Centre hole: clears the motor's front boss and shaft (CNC-12; was r 0.25").
        boss_r_in = convert_to_inches(MOTOR_BOSS_HOLE_DIA_MM / 2.0)
        holes_elements.append(create_circle(ax + motor_x_in, ay + motor_y_in, boss_r_in, COLOR_HOLES))
        
        pattern_mm = CONFIG.get('MOTOR_MOUNT_PATTERN', 31.0)
        pattern_in = convert_to_inches(pattern_mm)
        
        offset = pattern_in / 2.0
        hole_locs = [(-offset, -offset), (offset, -offset), (-offset, offset), (offset, offset)]
        for dx, dy in hole_locs:
            mount_r = convert_to_inches(NEMA17_MOUNT_HOLE_DIA_MM / 2.0)
            holes_elements.append(create_circle(ax + motor_x_in + dx, ay + motor_y_in + dy, mount_r, COLOR_HOLES))
            
        holes_elements.append(create_svg_footer())
        pockets_elements.append(create_svg_footer())
        files[f"{rail_name}_HOLES.v{version}.svg"] = "\n".join(holes_elements)
        files[f"{rail_name}_POCKETS.v{version}.svg"] = "\n".join(pockets_elements)

    # VISUALIZATION
    viz_elements = []
    viz_elements.append(create_svg_header(canvas_w, canvas_h, f"VISUALIZATION_{rail_name}.v{version}"))
    viz_elements.append(create_path(path_d, COLOR_PERIMETER))
    # No Rabbets in Viz
    if has_motor_pocket and CONFIG.get('MOTOR_POCKET_ENABLED', False):
        viz_elements.append(create_rect(ax + motor_x_in - pocket_in/2, ay + motor_y_in - pocket_in/2, pocket_in, pocket_in, COLOR_POCKETS))
        viz_elements.append(create_circle(ax + motor_x_in, ay + motor_y_in, convert_to_inches(MOTOR_BOSS_HOLE_DIA_MM / 2.0), COLOR_HOLES))
    viz_elements.append(create_svg_footer())
    files[f"VISUALIZATION_{rail_name}.v{version}.svg"] = "\n".join(viz_elements)
    
    # BOTTOM HATCH LOGIC (January v1.27-v1.28 spec, with the July H7 lid fit kept)
    if rail_name == "BOTTOM_RAIL" and CONFIG.get('BOTTOM_HATCH_ENABLED', False):
        bh_w_mm = CONFIG.get('BOTTOM_HATCH_WIDTH', 0)
        bh_x_pct = CONFIG.get('BOTTOM_HATCH_X_PCT', 50.0)

        bh_w_in = convert_to_inches(bh_w_mm)
        bh_h_in = BOTTOM_HATCH_HEIGHT_IN   # fixed since January v1.28 (no Height field)

        # Position: the center is X% along the rail body (the box's inside width),
        # measured from the inside face of the left side. `ax` is already that point:
        # the corner fingers protrude to the LEFT of ax. January v1.27 also added one
        # stock thickness here on the belief that ax was the finger tip; that would
        # shift the hatch a second time and part it from the 3D preview, so the extra
        # offset is not carried over.
        center_x = rail_w_in * (bh_x_pct / 100.0)

        # Y Position: Centered in Depth (rail_h_in = Box Depth)
        center_y = rail_h_in / 2.0

        bx = ax + center_x - (bh_w_in / 2.0)
        by = ay + center_y - (bh_h_in / 2.0)

        # Hatch Geometry
        # 1. CUT on the rail: through opening, shelf (pocket) around it, and four screw
        #    holes in the lip. Rail/Panel has "Opening"(Through) and "Shelf"(Pocket);
        #    Lid has "Perimeter"(Outer) and "Rabbet"(Step).
        gg_in = convert_to_inches(CONFIG.get('FIT_TOLERANCE', 0.5))  # H5 FIX: was GLUE_GAP (never set)
        flange_w = BOTTOM_HATCH_FLANGE_IN

        shelf_x = bx - flange_w
        shelf_y = by - flange_w
        shelf_w = bh_w_in + (2 * flange_w)
        shelf_h = bh_h_in + (2 * flange_w)

        rail_r = BOTTOM_HATCH_RAIL_HOLE_DIA_IN / 2.0
        lid_r = BOTTOM_HATCH_LID_HOLE_DIA_IN / 2.0
        # Holes sit 1/4" in from the lip's outer edge to the hole's edge.
        center_offset = BOTTOM_HATCH_HOLE_INSET_IN + rail_r

        hatch_elements = []
        hatch_elements.append(create_svg_header(canvas_w, canvas_h, f"{rail_name}_HATCH_CUT"))
        # Order matters for the master routing: 0 opening (through), 1 shelf (pocket), then holes.
        hatch_elements.append(create_rect(bx, by, bh_w_in, bh_h_in, COLOR_PERIMETER)) # Through
        hatch_elements.append(create_rect(shelf_x, shelf_y, shelf_w, shelf_h, COLOR_RABBETS)) # Shelf
        for hx, hy in ((shelf_x + center_offset, shelf_y + center_offset),
                       (shelf_x + shelf_w - center_offset, shelf_y + center_offset),
                       (shelf_x + center_offset, shelf_y + shelf_h - center_offset),
                       (shelf_x + shelf_w - center_offset, shelf_y + shelf_h - center_offset)):
            hatch_elements.append(create_circle(hx, hy, rail_r, COLOR_HOLES))
        hatch_elements.append(create_svg_footer())
        files[f"{rail_name}_HATCH_CUT.v{version}.svg"] = "\n".join(hatch_elements)

        # 2. LID (Separate Part)
        # H7 FIX: shrink the lid outer AND plug by the fit tolerance (gg_in) so the lid
        # drops into the nominal shelf recess. Shelf/opening cut above stay nominal.
        lid_w, lid_h = bottom_hatch_lid_size_in()   # = shelf size - gg_in

        # Lid Canvas
        l_can_w = lid_w + 4.0
        l_can_h = lid_h + 4.0
        lx = 2.0
        ly = 2.0

        lid_elements = []
        lid_elements.append(create_svg_header(l_can_w, l_can_h, f"{rail_name}_HATCH_LID"))

        # Perimeter (shrunk for fit)
        lid_elements.append(create_path(lid_outline_d(lx, ly, lid_w, lid_h), COLOR_PERIMETER))

        # Rabbet (Plug). Inner = Opening - fit so the plug enters the hole;
        # flange width preserved because outer and plug shrink equally.
        lr_x = lx + flange_w
        lr_y = ly + flange_w
        lid_elements.append(create_path(lid_outline_d(lr_x, lr_y, bh_w_in - gg_in, bh_h_in - gg_in), COLOR_RABBETS))

        # Lid holes on the rail holes' centers (smaller diameter). The lid is gg_in
        # smaller than the shelf, so from its own corner the offset is
        # center_offset - gg_in/2; centered in the shelf, the holes line up exactly.
        lid_hole_off = center_offset - (gg_in / 2.0)
        for hx, hy in ((lx + lid_hole_off, ly + lid_hole_off),
                       (lx + lid_w - lid_hole_off, ly + lid_hole_off),
                       (lx + lid_hole_off, ly + lid_h - lid_hole_off),
                       (lx + lid_w - lid_hole_off, ly + lid_h - lid_hole_off)):
            lid_elements.append(create_circle(hx, hy, lid_r, COLOR_HOLES))

        # NEMA 17 motor mount, centered on the lid (January v1.28): body pocket with
        # rounded corners joined to a wiring channel (one closed path, pocket color),
        # and four through holes on the mounting pattern. No center pilot hole.
        nema_body_in = convert_to_inches(NEMA17_BODY_MM)
        nema_mount_in = convert_to_inches(NEMA17_MOUNT_SPACING_MM)
        nema_hole_r_in = convert_to_inches(NEMA17_MOUNT_HOLE_DIA_MM / 2.0)
        corner_r_in = convert_to_inches(NEMA17_CORNER_R_MM)
        wire_w_in = NEMA17_WIRE_CHANNEL_IN
        wire_l_in = NEMA17_WIRE_CHANNEL_IN

        cx = lx + (lid_w / 2.0)
        cy = ly + (lid_h / 2.0)

        m_left = cx - nema_body_in / 2
        m_right = cx + nema_body_in / 2
        m_top = cy - nema_body_in / 2
        m_bot = cy + nema_body_in / 2

        c_left = cx - wire_w_in / 2
        c_right = cx + wire_w_in / 2
        c_top = m_top - wire_l_in

        # Clockwise, starting at the channel's top-left corner. Named nema_d: reusing
        # path_d replaced the rail outline this function returns (CNC-19).
        nema_d = (
            f"M {f(c_left)} {f(c_top)} "
            f"L {f(c_right)} {f(c_top)} "
            f"L {f(c_right)} {f(m_top)} "
            f"L {f(m_right - corner_r_in)} {f(m_top)} "
            f"A {f(corner_r_in)} {f(corner_r_in)} 0 0 1 {f(m_right)} {f(m_top + corner_r_in)} "
            f"L {f(m_right)} {f(m_bot - corner_r_in)} "
            f"A {f(corner_r_in)} {f(corner_r_in)} 0 0 1 {f(m_right - corner_r_in)} {f(m_bot)} "
            f"L {f(m_left + corner_r_in)} {f(m_bot)} "
            f"A {f(corner_r_in)} {f(corner_r_in)} 0 0 1 {f(m_left)} {f(m_bot - corner_r_in)} "
            f"L {f(m_left)} {f(m_top + corner_r_in)} "
            f"A {f(corner_r_in)} {f(corner_r_in)} 0 0 1 {f(m_left + corner_r_in)} {f(m_top)} "
            f"L {f(c_left)} {f(m_top)} "
            f"Z"
        )
        lid_elements.append(create_path(nema_d, COLOR_POCKETS))

        m_off = nema_mount_in / 2.0
        for dx, dy in ((-m_off, -m_off), (m_off, -m_off), (-m_off, m_off), (m_off, m_off)):
            lid_elements.append(create_circle(cx + dx, cy + dy, nema_hole_r_in, COLOR_HOLES))

        lid_elements.append(lid_step_boundary(lx, ly, lid_w, lid_h))

        lid_elements.append(create_svg_footer())

        # We add this to `files` but we want to pack it separately.
        # We'll detect it in `generate_master_carbide_layout` by name "BOTTOM_RAIL_HATCH_LID".
        files[f"{rail_name}_HATCH_LID.v{version}.svg"] = "\n".join(lid_elements)

    return files, path_d

def generate_back_panel_parts(version):
    """Generate BACK_PANEL SVGs (PERIMETER, HATCH, RABBETS)."""
    width_in = convert_to_inches(CONFIG['TOTAL_WIDTH'])
    height_in = convert_to_inches(CONFIG['TOTAL_HEIGHT'])
    
    # Back Panel Rabbet (Perimeter Plug) logic; shared with the rear-hatch check (CNC-10).
    rim_width = back_rim_width_in(CONFIG)
    inner_w = width_in - (2 * rim_width)
    inner_h = height_in - (2 * rim_width)
    
    canvas_w = width_in + (2 * MARGIN_INCHES)
    canvas_h = height_in + (2 * MARGIN_INCHES)
    ax = MARGIN_INCHES
    ay = MARGIN_INCHES
    
    files = {}
    
    # PERIMETER
    perimeter_elements = []
    perimeter_elements.append(create_svg_header(canvas_w, canvas_h, f"BACK_PANEL_PERIMETER"))
    path_d = f"M {f(ax)} {f(ay)} L {f(ax + width_in)} {f(ay)} L {f(ax + width_in)} {f(ay + height_in)} L {f(ax)} {f(ay + height_in)} Z"
    perimeter_elements.append(create_path(path_d, COLOR_PERIMETER))
    perimeter_elements.append(create_svg_footer())
    files[f"BACK_PANEL_PERIMETER.v{version}.svg"] = "\n".join(perimeter_elements)
    
    # RABBETS (Stepped Plug for Main Panel)
    rabbets_elements = []
    rabbets_elements.append(create_svg_header(canvas_w, canvas_h, f"BACK_PANEL_RABBETS"))
    # Outer
    rabbets_elements.append(create_rect(ax, ay, width_in, height_in, COLOR_RABBETS))
    # Inner
    rab_x = ax + rim_width
    rab_y = ay + rim_width
    rabbets_elements.append(create_rect(rab_x, rab_y, inner_w, inner_h, COLOR_RABBETS))
    rabbets_elements.append(create_svg_footer())
    files[f"BACK_PANEL_RABBETS.v{version}.svg"] = "\n".join(rabbets_elements)
    
    # HOLES - Mounting Holes for Box Cleat
    # User Request v1.09:
    # "The Cleat... must have holes drilled... to mount... to the French cleat."
    # "placed at 5% in, 33% of the way in, 66% of the way in, and 95% of the way"
    # "centered at 1/3 of the way from the top of the back of the artwork"
    
    hole_positions = []
    hole_r = BACK_PANEL_CLEAT_HOLE_R_IN # #10 Screw Through Hole (~0.2" dia)
    
    if CONFIG.get('CLEATS_ENABLED', True):
        # Calculate Cleat Width (Same logic as generate_french_cleats)
        cleat_w = min(width_in * 0.80, CLEAT_MAX_LEN_IN)  # CNC-05: was 48.0, past the sheet margin
        
        # Vertical Position: "1/3 of the way from the top"
        # SVG Origin is Top-Left. 
        # Height from Top = Height / 3.
        # Y = ay + (height_in / 3.0)
        hole_y = ay + (height_in / 3.0)
        
        # Horizontal Position
        # Cleat is Centered horizontally relative to Back Panel.
        # Back Panel Center = ax + width_in / 2
        # Hole Global X = (Center) - (Cleat_W/2) + (Percent * Cleat_W)
        panel_cx = ax + (width_in / 2.0)
        cleat_start_x = panel_cx - (cleat_w / 2.0)
        
        h_pcts = CLEAT_HOLE_FRACTIONS  # CNC-14: was 0.33/0.66, not mirror-symmetric
        
        for pct in h_pcts:
            hx = cleat_start_x + (pct * cleat_w)
            hole_positions.append((hx, hole_y))

        # Generate BACK_PANEL_HOLES (Through for T-nut)
        if hole_positions:
            hp_elements = []
            hp_elements.append(create_svg_header(canvas_w, canvas_h, f"BACK_PANEL_HOLES_THROUGH"))  # L3 FIX: title now matches filename
            for hx, hy in hole_positions:
                hp_elements.append(create_circle(hx, hy, hole_r, COLOR_HOLES))
            hp_elements.append(create_svg_footer())
            files[f"BACK_PANEL_HOLES_THROUGH.v{version}.svg"] = "\n".join(hp_elements)
            

    # HATCH LOGIC (January v1.26 spec, with the July H7 lid fit kept)
    hatch_data = None
    if CONFIG.get('HATCH_ENABLED', False):
        # 1. Calc Dimensions
        # The width/height percentages set the lid footprint by the pre-v1.26 rule
        # (opening + a flange of stock/2 - glue gap each side). v1.26 fixed the flange
        # (rabbet) at REAR_HATCH_FLANGE_IN and shrinks the opening to match, so the shelf
        # footprint stays where it was. CNC-10: computed in rear_hatch_layout_in, which the
        # rear-hatch check and the Blender preview share.
        L = rear_hatch_layout_in(CONFIG)
        hatch_lid_w, hatch_lid_h = L['shelf_w'], L['shelf_h']   # shelf footprint (nominal lid size)

        flange_w = REAR_HATCH_FLANGE_IN
        hatch_open_w, hatch_open_h = L['open_w'], L['open_h']   # opening shrunk to the fixed flange
        
        # 2. Position: centered across the panel; the opening's bottom edge is one stock
        # thickness + 0.5" + the Raise above the panel's bottom edge. SVG y runs downward.
        dist_from_bottom = L['open_bottom']   # Stock_Thk + 0.5" + Raise

        hatch_y = (ay + height_in) - dist_from_bottom - hatch_open_h
        hatch_x = ax + (width_in - hatch_open_w) / 2 # Centered Horizontally
        
        # 3. HATCH_CUT on the back panel: the through opening and, around it, the shelf
        # the lid sits on (pocketed between the two rectangles).
        cut_elements = []
        cut_elements.append(create_svg_header(canvas_w, canvas_h, f"BACK_PANEL_HATCH_CUT"))
        
        # Opening (Through Hole)
        cut_elements.append(create_rect(hatch_x, hatch_y, hatch_open_w, hatch_open_h, COLOR_PERIMETER))
        
        # Shelf Boundary (Pocket Limit)
        shelf_x = hatch_x - flange_w
        shelf_y = hatch_y - flange_w
        shelf_w = hatch_open_w + (2 * flange_w)
        shelf_h = hatch_open_h + (2 * flange_w)
        
        cut_elements.append(create_rect(shelf_x, shelf_y, shelf_w, shelf_h, COLOR_RABBETS))

        # January v1.26: four 9/32" holes in the back panel's lip, centered in the lip.
        # (Order matters: index 0 opening, 1 shelf, then holes; see the master routing.)
        hole_offset = flange_w / 2.0
        panel_hole_r = REAR_HATCH_PANEL_HOLE_DIA_IN / 2.0
        for hx, hy in ((shelf_x + hole_offset, shelf_y + hole_offset),
                       (shelf_x + shelf_w - hole_offset, shelf_y + hole_offset),
                       (shelf_x + hole_offset, shelf_y + shelf_h - hole_offset),
                       (shelf_x + shelf_w - hole_offset, shelf_y + shelf_h - hole_offset)):
            cut_elements.append(create_circle(hx, hy, panel_hole_r, COLOR_HOLES))

        cut_elements.append(create_svg_footer())

        files[f"BACK_PANEL_HATCH_CUT.v{version}.svg"] = "\n".join(cut_elements)

        # 4. Generate HATCH_LID (Separate Part; file named HATCH_LID since January v1.26)
        # H7 FIX: shrink the lid outer AND plug by FIT_TOLERANCE so the lid drops into the
        # nominal shelf recess (previously line-to-line -> unassemblable). The shelf/opening
        # cut above stays nominal; only the lid loses material.
        lid_fit = convert_to_inches(CONFIG.get('FIT_TOLERANCE', 0.254))
        lid_out_w, lid_out_h = rear_hatch_lid_in(CONFIG)

        # Use standard MARGIN_INCHES so Master Layout logic works uniformly
        lid_canvas_w = lid_out_w + (2 * MARGIN_INCHES)
        lid_canvas_h = lid_out_h + (2 * MARGIN_INCHES)
        lx = MARGIN_INCHES
        ly = MARGIN_INCHES

        lid_elements = []
        lid_elements.append(create_svg_header(lid_canvas_w, lid_canvas_h, f"HATCH_LID"))

        # Perimeter (Outer Size of Lid, shrunk for fit)
        lid_elements.append(create_path(lid_outline_d(lx, ly, lid_out_w, lid_out_h), COLOR_PERIMETER))

        # Rabbet (Inner Cut to make the Step). Plug = opening - fit so it enters the hole;
        # flange width is preserved (= flange_w) because both outer and plug shrink equally.
        lid_rab_x = lx + flange_w
        lid_rab_y = ly + flange_w
        lid_elements.append(create_path(lid_outline_d(lid_rab_x, lid_rab_y, hatch_open_w - lid_fit, hatch_open_h - lid_fit), COLOR_RABBETS))

        # January v1.26: 0.2" lid holes on the same centers as the panel holes. The lid is
        # lid_fit smaller than the shelf, so measured from its own corner the offset is
        # hole_offset - lid_fit/2; centered in the shelf, the holes line up exactly.
        lid_hole_off = hole_offset - (lid_fit / 2.0)
        lid_hole_r = REAR_HATCH_LID_HOLE_DIA_IN / 2.0
        for hx, hy in ((lx + lid_hole_off, ly + lid_hole_off),
                       (lx + lid_out_w - lid_hole_off, ly + lid_hole_off),
                       (lx + lid_hole_off, ly + lid_out_h - lid_hole_off),
                       (lx + lid_out_w - lid_hole_off, ly + lid_out_h - lid_hole_off)):
            lid_elements.append(create_circle(hx, hy, lid_hole_r, COLOR_HOLES))

        lid_elements.append(lid_step_boundary(lx, ly, lid_out_w, lid_out_h))

        lid_elements.append(create_svg_footer())
        files[f"HATCH_LID.v{version}.svg"] = "\n".join(lid_elements)

        # Store Data for Nesting Logic (actual lid outer size, post-fit)
        hatch_data = {
            'lid_w': lid_out_w,
            'lid_h': lid_out_h,
            'svg_content': "\n".join(lid_elements), # Raw content effectively
            # CNC-19: the Blender preview draws the panel from these (inches).
            'open_w': hatch_open_w,
            'open_h': hatch_open_h,
            'open_bottom': L['open_bottom'],   # opening's bottom edge above the panel's bottom edge
            'flange': flange_w,
        }

    # VISUALIZATION
    viz_elements = []
    viz_elements.append(create_svg_header(canvas_w, canvas_h, f"VISUALIZATION_BACK_PANEL.v{version}"))
    viz_elements.append(create_path(path_d, COLOR_PERIMETER))
    # Visualize Rabbet Inner Line
    viz_elements.append(create_rect(rab_x, rab_y, inner_w, inner_h, COLOR_RABBETS))
    
    if hatch_data:
        # Visualize access panel cutout
        # Red Hole
        viz_elements.append(create_rect(hatch_x, hatch_y, hatch_open_w, hatch_open_h, COLOR_PERIMETER))
        # Orange Shelf
        viz_elements.append(create_rect(shelf_x, shelf_y, shelf_w, shelf_h, COLOR_RABBETS))
    
    viz_elements.append(create_svg_footer())
    files[f"VISUALIZATION_BACK_PANEL.v{version}.svg"] = "\n".join(viz_elements)
    
    geometry_data = {
        'perimeter_d': path_d,
        'holes': hole_positions, # Empty now
        'hole_r': hole_r,
        'rabbet_outer_rect': (ax, ay, width_in, height_in),
        'rabbet_inner_rect': (rab_x, rab_y, inner_w, inner_h),
        'rim_width': rim_width,
        'hatch': hatch_data # Pass to Master Layout
    }
    
    return files, geometry_data

def generate_french_cleats(version):
    """Generate French Cleat SVGs (Wall + Box parts) including Bevel Score and Holes."""
    if not CONFIG.get('CLEATS_ENABLED', True):
        return {}, None

    width_in = convert_to_inches(CONFIG['TOTAL_WIDTH'])
    stock_thk = convert_to_inches(CONFIG['STOCK_THICKNESS'])
    
    # 80% of the back panel's width, up to the longest that fits a sheet.
    cleat_w = min(width_in * 0.80, CLEAT_MAX_LEN_IN)  # CNC-05: was 48.0, past the sheet margin
    cleat_h = CLEAT_HEIGHT_IN
    
    canvas_w = cleat_w + (2 * MARGIN_INCHES)
    canvas_h = cleat_h + (2 * MARGIN_INCHES)
    ax = MARGIN_INCHES
    ay = MARGIN_INCHES
    
    files = {}
    
    # --- PART 1: WALL CLEAT ---
    # Pairs of holes every 2" out from the center, 1.25" in from the top and bottom edges.
    # Wall Cleat Elements
    wc_elements = []
    wc_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_WALL_PERIMETER"))
    # Perimeter
    wc_elements.append(create_rect(ax, ay, cleat_w, cleat_h, COLOR_PERIMETER))
    wc_elements.append(create_svg_footer())
    files[f"CLEAT_WALL_PERIMETER.v{version}.svg"] = "\n".join(wc_elements)
    
    # Each hole is a 0.188" through hole with a 0.375" countersink pocket.

    # Box-cleat hole positions, as fractions of the cleat's length.
    cleat_offsets = CLEAT_HOLE_FRACTIONS  # CNC-14: was 0.33/0.66, not mirror-symmetric
    
    # 1. WALL CLEAT HOLES
    wall_hole_positions = []
    cx = cleat_w / 2
    y_bot = 1.25
    y_top = cleat_h - 1.25
    
    offsets = [0.0]
    curr_off = 2.0
    while (cx + curr_off) <= (cleat_w - 1.0):
        offsets.append(curr_off)
        curr_off += 2.0
        
    for off in offsets:
        if off == 0:
            wall_hole_positions.append((ax + cx, ay + y_bot))
            wall_hole_positions.append((ax + cx, ay + y_top))
        else:
            wall_hole_positions.append((ax + cx + off, ay + y_bot))
            wall_hole_positions.append((ax + cx + off, ay + y_top))
            wall_hole_positions.append((ax + cx - off, ay + y_bot))
            wall_hole_positions.append((ax + cx - off, ay + y_top))
            
    # 2. BOX CLEAT HOLES (New v1.09)
    # 4 Holes at specific percentages.
    box_hole_positions = []
    box_hole_y = ay + (cleat_h / 2.0) # Centered Vertically (2")
    
    for pct in cleat_offsets:
        hx = ax + (pct * cleat_w)
        box_hole_positions.append((hx, box_hole_y))
            
    # WALL CLEAT Generated Hole SVGs
    # Through
    wc_th_elements = []
    wc_th_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_WALL_HOLES_THROUGH"))
    r_thru = 0.188 / 2
    for hx, hy in wall_hole_positions:
        wc_th_elements.append(create_circle(hx, hy, r_thru, COLOR_HOLES))
    wc_th_elements.append(create_svg_footer())
    files[f"CLEAT_WALL_HOLES_THROUGH.v{version}.svg"] = "\n".join(wc_th_elements)
    
    # Countersink
    wc_cs_elements = []
    wc_cs_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_WALL_HOLES_CSINK"))
    r_cs = 0.375 / 2
    for hx, hy in wall_hole_positions:
        wc_cs_elements.append(create_circle(hx, hy, r_cs, COLOR_POCKETS)) 
    wc_cs_elements.append(create_svg_footer())
    files[f"CLEAT_WALL_HOLES_CSINK.v{version}.svg"] = "\n".join(wc_cs_elements)
    
    # Bevel score: a shallow marking pass one stock thickness down from the top edge,
    # where the 45-degree bevel is sawn.
    score_y = ay + stock_thk
    
    bs_elements = []
    bs_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_BEVEL_SCORE"))
    # Line from (ax, score_y) to (ax + cleat_w, score_y)
    bs_elements.append(f'<line x1="{f(ax)}" y1="{f(score_y)}" x2="{f(ax + cleat_w)}" y2="{f(score_y)}" stroke="blue" stroke-width="{STROKE_WIDTH}" fill="none" />')
    bs_elements.append(create_svg_footer())
    files[f"CLEAT_BEVEL_SCORE.v{version}.svg"] = "\n".join(bs_elements)
    
    
    # --- PART 2: BOX CLEAT (With Mounting Holes) ---
    # Perimeter
    bc_elements = []
    bc_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_BOX_PERIMETER"))
    bc_elements.append(create_rect(ax, ay, cleat_w, cleat_h, COLOR_PERIMETER))
    bc_elements.append(create_svg_footer())
    files[f"CLEAT_BOX_PERIMETER.v{version}.svg"] = "\n".join(bc_elements)

    # Box cleat holes: same sizes as the wall cleat's.

    # Through
    bc_th_elements = []
    bc_th_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_BOX_HOLES_THROUGH"))
    for hx, hy in box_hole_positions:
        bc_th_elements.append(create_circle(hx, hy, r_thru, COLOR_HOLES))
    bc_th_elements.append(create_svg_footer())
    files[f"CLEAT_BOX_HOLES_THROUGH.v{version}.svg"] = "\n".join(bc_th_elements)

    # Countersink
    bc_cs_elements = []
    bc_cs_elements.append(create_svg_header(canvas_w, canvas_h, f"CLEAT_BOX_HOLES_CSINK"))
    for hx, hy in box_hole_positions:
        bc_cs_elements.append(create_circle(hx, hy, r_cs, COLOR_POCKETS))
    bc_cs_elements.append(create_svg_footer())
    files[f"CLEAT_BOX_HOLES_CSINK.v{version}.svg"] = "\n".join(bc_cs_elements)
    
    # Each cleat's files are listed by name; 'svg_contents' holds the text for the layout.
    cleat_data = {
        'cleat_w': cleat_w,
        'cleat_h': cleat_h,
        'wall_cleat_files': {
            'PERIMETER': f"CLEAT_WALL_PERIMETER.v{version}.svg",
            'HOLES_THROUGH': f"CLEAT_WALL_HOLES_THROUGH.v{version}.svg",
            'HOLES_CSINK': f"CLEAT_WALL_HOLES_CSINK.v{version}.svg",
            'SCORE': f"CLEAT_BEVEL_SCORE.v{version}.svg"
        },
        'box_cleat_files': {
            'PERIMETER': f"CLEAT_BOX_PERIMETER.v{version}.svg",
            'HOLES_THROUGH': f"CLEAT_BOX_HOLES_THROUGH.v{version}.svg",
            'HOLES_CSINK': f"CLEAT_BOX_HOLES_CSINK.v{version}.svg",
            'SCORE': f"CLEAT_BEVEL_SCORE.v{version}.svg"
        },
        'svg_contents': files # Raw content access
    }
    
    return files, cleat_data
