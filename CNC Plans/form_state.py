"""What the window works out from the form besides the piece itself: which fields are in
play, the size of the finished piece, the joint layout, and the engine's warnings gathered
by the feature they are about. No Tk and no geometry of its own: every number comes from
the engine, so what the window says is what the cut files hold."""

import re
from dataclasses import dataclass, field

import box_build
import table_build
from box_parts import box_joint
from table_parts import FOUR_LEG, A_FRAME, WATERFALL, PEDESTAL, pedestal_dims, waterfall_dims

# The fields that belong to each of the box's options.
OPTION_FIELDS = {
    'window_enabled': ('window_w', 'window_h'),
    'hinged_lid_enabled': ('lid_gap', 'hinge_side'),
    'tilt_bins_enabled': ('tilt_bins_count', 'tilt_ramp_angle', 'tilt_open_angle', 'tilt_ledge'),
    'motor_enabled': ('motor_x_val',),
    'hatch_enabled': ('hatch_width_pct', 'hatch_height_pct', 'hatch_raise'),
    'bottom_hatch_enabled': ('bottom_hatch_w', 'bottom_hatch_x_pct'),
}
# Each measurement field and the in/mm switch beside it.
UNIT_FIELDS = {
    'width': 'width_unit', 'height': 'height_unit', 'depth': 'depth_unit',
    'stock_thk': 'stock_unit', 'glue_gap': 'glue_gap_unit',
    'finger_width': 'finger_width_unit',
    'lid_fit_adjustment': 'lid_fit_unit', 'window_w': 'window_w_unit',
    'window_h': 'window_h_unit', 'hatch_raise': 'hatch_raise_unit',
    'lid_gap': 'lid_gap_unit', 'tilt_ledge': 'tilt_ledge_unit',
    'bottom_hatch_w': 'bottom_hatch_w_unit', 'bottom_hatch_h': 'bottom_hatch_h_unit',
    **{key[:-5]: key for key in table_build.TABLE_FORM_DEFAULTS if key.endswith('_unit')},
}
FRONT_PANEL_OPTIONS = ('window_enabled', 'hinged_lid_enabled')      # tilt-out bins take the front panel's place
STYLED_FIELDS = ('table_overhang', 'table_corner_r', 'table_apron_h', 'table_braces', 'table_finger_width')


def fields_out_of_play(values):
    """The fields the window hides for these values: those of an option that is off, of
    the front panel when bins take its place, and those the table style does not read."""
    hidden = set()
    bins = bool(values['tilt_bins_enabled'])
    for option, names in OPTION_FIELDS.items():
        if not values[option] or (bins and option in FRONT_PANEL_OPTIONS):
            hidden.update(names)
    read = table_build.STYLE_FIELDS.get(values['table_style'], ())
    hidden.update(name for name in STYLED_FIELDS if name not in read)
    return hidden


def values_in_play(values):
    """The form's values as the engine should read them. A hidden field gives its starting
    value, so a mistake typed there earlier cannot stop a design it has no part in, and
    bins switch the front panel's own options off. The form keeps what was typed.

    A number shown in another unit than it was typed in is read as it was typed, so a click
    on a unit moves no cut. 'typed_as' holds those: field -> [the number in the unit shown,
    that unit, the number typed, its unit]. An entry that no longer fits its field, as in a
    settings file changed by hand, is passed over."""
    starts = {**box_build.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS}
    used = dict(values, finger_width_shown_unit=values['finger_width_unit'])
    for name, (number, unit, typed, typed_unit) in (values.get('typed_as') or {}).items():
        switch = UNIT_FIELDS.get(name)
        if switch and str(values[name]) == number and values[switch] == unit:
            used[name], used[switch] = typed, typed_unit
    for name in fields_out_of_play(values):
        used[name] = starts[name]
        if name in UNIT_FIELDS:
            used[UNIT_FIELDS[name]] = starts[UNIT_FIELDS[name]]
    if values['tilt_bins_enabled']:
        for option in FRONT_PANEL_OPTIONS:
            used[option] = False
    return used


# ------------------------------------------------------------------------------
# Readouts
# ------------------------------------------------------------------------------

def plain(value, digits=3):
    """A number with no trailing zeros: 40, 4.591."""
    text = f"{value:.{digits}f}"
    return text.rstrip('0').rstrip('.') if '.' in text else text


def assembled_size(cfg):
    """The finished piece's outside sizes as one line, moving pieces shut. With French
    cleats the depth on the wall is given too: the box's cleat stands one stock thickness
    behind the back panel, and the wall's cleat hooks into the same space."""
    if 'TOTAL_WIDTH' in cfg:
        stock, depth = cfg['STOCK_THICKNESS'] / 25.4, cfg['BOX_DEPTH'] / 25.4
        # The rails are as deep as Depth; the front and back panels each stand half the
        # stock proud of them. Bins shut flush with the rails' front edges.
        depth += stock / 2.0 if cfg.get('TILT_BINS') else stock
        w, h = cfg['TOTAL_WIDTH'] / 25.4, cfg['TOTAL_HEIGHT'] / 25.4
        line = f"{plain(w)} in wide  ×  {plain(h)} in high  ×  {plain(depth)} in deep"
        if cfg.get('CLEATS_ENABLED'):
            line += f",  {plain(depth + stock)} in with cleats"
        return line
    line = f"{plain(cfg['LENGTH_IN'])} in long  ×  {plain(cfg['WIDTH_IN'])} in wide  ×  {plain(cfg['HEIGHT_IN'])} in high"
    if cfg['STYLE'] == PEDESTAL:
        line += f",  feet {plain(pedestal_dims(cfg)['spread'])} in across"
    return line


@dataclass
class JointLayout:
    """The finger joint as the generator will cut it, for the drawing in the left column."""
    cells: int              # fingers and sockets together, always odd; 1 is a butt joint
    spacing: str            # one cell's width, in the unit of the Finger Width field
    gap_share: float        # the Glue Gap as a part of one cell
    bit_too_wide: bool


def joint_layout(cfg, warnings, finger_unit):
    """The layout for a box or a waterfall bench; None for a piece with no finger joints."""
    if 'TOTAL_WIDTH' in cfg:
        cells, cell_mm = box_joint(cfg)
        gap_mm = cfg['FIT_TOLERANCE']
    elif cfg['STYLE'] == WATERFALL:
        d = waterfall_dims(cfg)
        cells, cell_mm, gap_mm = d['cells'], d['cell'] * 25.4, d['gap'] * 25.4
    else:
        return None
    spacing = f"{plain(cell_mm, 2)} mm" if finger_unit == "mm" else f"{plain(cell_mm / 25.4, 3)} in"
    too_wide = any(w.startswith("The Router Bit") and ("finger joints" in w or "socket in the corners" in w)
                   for w in warnings)
    return JointLayout(cells, spacing, gap_mm / cell_mm, too_wide)


# ------------------------------------------------------------------------------
# The engine's sentences, gathered for the window
# ------------------------------------------------------------------------------

@dataclass
class Notice:
    """One feature's news: what happened to it, and every sentence the engine gave."""
    rank: int               # 2 a cut the bit cannot make, 3 a feature left out, 4 a size changed, 5 the rest
    title: str
    details: list = field(default_factory=list)
    order: int = 0


# (rank, how the engine's sentence starts or a phrase in it, the title). First match wins.
_KINDS = (
    (2, r"^The Router Bit .*(finger joints|socket in the corners)", "Router bit too wide for the joint"),
    (5, r"^The Router Bit .*wider than 1/4 in", "Router bit wider than 1/4 in"),
    (2, r"^The Router Bit ", "Router bit too wide"),
    (3, r"^The corners have no fingers", "No finger joints"),
    (3, r"^(?P<what>[A-Z][a-z -]+?) left out: ", None),
    (3, r"^Window is enabled but", "Window left out"),
    (4, r"^Window \w+ reduced", "Window made smaller"),
    (4, r"^Window \w+ [\d.]+", "Thin edge around the window"),
    (5, r"^The joint roundover is left out", "Machine roundover left out"),
    (4, r"^The rear access lid is cut from", "Cut the rear access lid before the window"),
    (5, r"^The two Blender scripts are left out", "No Blender scripts with bins"),
    (5, r"^An empty bin is nearly balanced", "Bins may fall open"),
)


def gather(warnings):
    """The engine's warnings as Notices, one for each feature and kind, the gravest first
    and otherwise in the engine's order. Every sentence is kept word for word, less a
    "left out:" that the title already says."""
    found = {}
    for warning in warnings:
        rank, title, detail = 5, "", warning
        for kind_rank, pattern, kind_title in _KINDS:
            match = re.match(pattern, warning)
            if match:
                rank, title = kind_rank, kind_title
                if title is None:
                    title = match['what'] + " left out"
                    detail = warning[match.end():]
                    detail = detail[0].upper() + detail[1:]
                break
        notice = found.setdefault((title or warning), Notice(rank, title or "Note", order=len(found)))
        notice.details.append(detail)
    smaller = found.get("Window made smaller")
    if smaller:         # the size it was given belongs in the title
        now = [re.match(r'Window (\w+) reduced from .* to ([\d.]+)"', d) for d in smaller.details]
        smaller.title = "Window made smaller: " + ", ".join(f"{m[1]} {plain(float(m[2]))} in" for m in now if m)
    return sorted(found.values(), key=lambda n: (n.rank, n.order))


def field_named_in(message, in_play):
    """The field an InputError is about, from its opening words, or None."""
    labels = {**box_build.FIELD_LABELS, **table_build.TABLE_FIELD_LABELS}
    best = None
    for name, label in labels.items():
        if name in in_play and message.lower().startswith(label.lower()):
            if best is None or len(label) > len(labels[best]):
                best = name
    return best
