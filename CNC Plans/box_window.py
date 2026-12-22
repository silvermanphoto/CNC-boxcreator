"""The window: one page, nothing scrolls. What every piece has is at the left, the plywood
picture is in the middle, what happens on each face of the box (or the table's style) is at
the right, and the output folder and Generate run along the foot. A Box / Table switch at
the top chooses which of the two creators the form, the picture and Generate serve.

All geometry and file writing is done by box_build and box_model (the box) and by
table_build and table_model (the table); form_state works out the readouts and gathers the
warnings; window_widgets draws the controls. The layout was worked out with Codex on
2026-12-22 (see SESSION-NOTES.md under ONE PAGE)."""

import json
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import font as tkfont
from pathlib import Path

import box_build
import box_model
import form_state
import table_build
import table_model
from box_build import APP_NAME, APP_VERSION
from box_parts import BOTTOM_HATCH_HEIGHT_IN
from window_widgets import (
    GROUND, RULE, TEXT, MUTED, ERROR, WARNING, BODY, FIELD_H, ROW_H, font, heading_font,
    Button, Choice, Switch, Measure, PathField, InfoDot, JointDrawing, StyleRow)

# The layout, in points. Everything but the picture keeps its size; the picture takes what
# is left. At the least size the window fits a 1440 by 820 laptop screen, title bar included.
LEAST_W, LEAST_H = 1240, 786
MARGIN = 24
LEFT_W, RIGHT_W = 290, 336
GUTTER = 28                     # between a column and the picture
SECTION_H = {"front": 240, "back": 212, "bottom": 206}      # each sized for its fullest state
LEAST_PICTURE_H = 290           # the notices under the picture may take the rest


def rounded_number(value):
    """A converted length as its field shows it: four decimals at most, no trailing zeros."""
    return form_state.plain(value, 4)


class BoxCreatorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION}")
        wide = min(1680, max(LEAST_W, self.winfo_screenwidth() - 48))
        high = min(980, max(LEAST_H, self.winfo_screenheight() - 34))
        self.geometry(f"{wide}x{high}")
        self.minsize(LEAST_W, LEAST_H)
        # Joel's rule for his apps: type of 15 points, never under 14, and no pale text
        # (create-an-app skill; he named this window as breaking it on 2026-12-21). A
        # widget given no font of its own takes Tk's default, so the default is set too.
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            tkfont.nametofont(name).configure(family="Lato", size=BODY)
        self.configure(bg=GROUND)

        # Default output next to the script, wherever it lives (January v1.28)
        current_path = Path(__file__).resolve().parent
        default_out = str(current_path)

        # Settings file path
        self.settings_file = current_path / "cnc_generator_settings.json"
        # A face photograph for the Wood view kept outside the project: the settings
        # file's "wood_photo" names the prepared tile (wood_view.make_face_tile). It has
        # no form field, so it is carried from each load to the next save.
        self.wood_photo = ""

        # One Tk variable per form field, from the engine's list of fields and starting
        # values, plus the output folder. These are what the settings file remembers.
        self.vars = {'out_folder': tk.StringVar(value=default_out)}
        for key, start in {**box_build.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS}.items():
            self.vars[key] = tk.BooleanVar(value=start) if isinstance(start, bool) else tk.StringVar(value=start)
        # Which creator the window serves: "box" or "table". Remembered with the form.
        self.vars['creator'] = tk.StringVar(value="box")

        # Each measurement field and the in/mm switch beside it.
        self.unit_map = form_state.UNIT_FIELDS
        # The unit each field was last shown in, so a click on in/mm knows what to
        # convert from. Synced once the saved settings have loaded.
        self.last_units = {}
        # Numbers known more closely than the field shows them, after a change of unit:
        # field -> (what the field shows, the number in full, the number and unit it was
        # typed as). See typed(). Any other change to the field forgets the entry, so it
        # is made after the field is set.
        self.exact = {}
        # The fields typed by hand and not set by the window. See _table_style_changed.
        self.sized = set()
        # What each style was left with of those: style -> {field: [shown, unit, exact]}.
        self.style_sizes = {}
        self.placing = False                # a field is being set by the window, not typed in
        for key in self.unit_map:
            self.vars[key].trace_add('write', lambda *_, k=key: self._written(k))

        self.load_settings()
        self.setup_ui()

        self._sync_last_units()

    def _written(self, key):
        self.exact.pop(key, None)
        if not self.placing:
            self.sized.add(key)

    def _sync_last_units(self):
        """Record the unit every measurement field is currently shown in."""
        for val_key, unit_key in self.unit_map.items():
            self.last_units[val_key] = self.vars[unit_key].get()

    def typed(self, key):
        """A field's value: what it shows, or the number in full where the field shows a
        converted number rounded."""
        shown = self.vars[key].get()
        known = self.exact.get(key)
        return known[1] if known and known[0] == shown else shown

    def form_values(self):
        """Every field as the form holds it, hidden ones included, and under 'typed_as' how
        the numbers were typed that are now shown in another unit (see values_in_play).
        This is what is saved."""
        values = {key: self.typed(key) for key in self.vars}
        values['typed_as'] = {key: [full, self.vars[self.unit_map[key]].get(), *typed_as]
                              for key, (shown, full, typed_as) in self.exact.items()
                              if typed_as and self.vars[key].get() == shown}
        return values

    def load_settings(self):
        """Load settings from JSON file if it exists."""
        self.placing = True
        try:
            self._load_settings()
        finally:
            self.placing = False

    def _load_settings(self):
        if self.settings_file.exists():
            try:
                with open(self.settings_file, 'r') as f:
                    data = json.load(f)
                self.wood_photo = str(data.get('wood_photo') or "")

                for key, val in data.items():
                    if key in self.vars:
                        # CNC-08: a remembered output folder that no longer exists (renamed or
                        # moved) is dropped, so the field keeps the script-folder default.
                        if key == 'out_folder' and not Path(str(val)).is_dir():
                            print(f"Saved output folder not found, using the default instead: {val}")
                            continue
                        # Handle BooleanVar specifically
                        if isinstance(self.vars[key], tk.BooleanVar):
                            self.vars[key].set(bool(val))
                        # Handle StringVar (default)
                        else:
                            shown = str(val)
                            in_full = None
                            if key in self.unit_map and len(shown.partition('.')[2]) > 6:
                                try:                                    # saved in full after a change of unit
                                    shown, in_full = rounded_number(float(shown)), shown
                                except ValueError:
                                    pass                                # a mistake, kept as it was typed
                            self.vars[key].set(shown)
                            if in_full is not None:
                                self.exact[key] = (shown, in_full, None)
                for key, (number, unit, typed, typed_unit) in (data.get('typed_as') or {}).items():
                    if key in self.unit_map and (self.typed(key), self.vars[self.unit_map[key]].get()) == (number, unit):
                        shown = rounded_number(float(number))
                        self.vars[key].set(shown)
                        self.exact[key] = (shown, number, (typed, typed_unit))
                # Files from before v1.79 do not say which sizes were typed: one that is no
                # style's starting size was.
                starting = {(k, v) for starts in table_build.STYLE_STARTS.values() for k, v in starts.items()}
                self.style_sizes = dict(data.get('style_sizes') or {})
                self.sized = set(data['sized'] if 'sized' in data else
                                 (k for k in self.unit_map if (k, self.typed(k)) not in starting))
                print(f"Loaded settings from {self.settings_file}")
            except Exception as e:
                print(f"Failed to load settings: {e}")

    def save_settings(self):
        """Save current settings to JSON file."""
        data = self.form_values()
        data['sized'], data['style_sizes'] = sorted(self.sized), self.style_sizes
        if self.wood_photo:
            data['wood_photo'] = self.wood_photo

        try:
            with open(self.settings_file, 'w') as f:
                json.dump(data, f, indent=4)
            print(f"Saved settings to {self.settings_file}")
        except Exception as e:
            print(f"Failed to save settings: {e}")

    # --------------------------------------------------------------------------
    # The page
    # --------------------------------------------------------------------------

    def setup_ui(self):
        self.heading = heading_font(23)
        self.fields = {}                    # field name -> its Measure, to mark a mistake
        self.option_rows = {}               # option -> the rows shown only while it is on
        self.wood_view = self.wood_window = None
        self._wood_pending = False
        self.notices, self.problem = [], ""
        self.old_design = False             # the form cannot be read: picture and notices are of the last that could
        self._saying = self._say_again = False
        self.bad_field = None               # the field a mistake is in

        page = tk.Frame(self, bg=GROUND)
        page.pack(fill=tk.BOTH, expand=True, padx=MARGIN)

        header = tk.Frame(page, bg=GROUND, height=56)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text=APP_NAME, font=heading_font(28), bg=GROUND, fg=TEXT).pack(side="left", pady=(4, 0))
        Choice(header, self.vars['creator'], {"box": "Box", "table": "Table"}, command=self.show_creator,
               width=180, height=34).place(relx=0.5, rely=0.5, anchor="center")

        self._setup_footer(page)

        work = tk.Frame(page, bg=GROUND)
        work.pack(fill=tk.BOTH, expand=True)
        left = self._column(work, LEFT_W, "left")
        right = self._column(work, RIGHT_W, "right")
        self.center = tk.Frame(work, bg=GROUND)
        self.center.pack(side="left", fill=tk.BOTH, expand=True, padx=GUTTER)

        self.sides = {}                     # creator -> its frames at the left and right
        for creator, at_left, at_right in (("box", self._box_left, self._box_right),
                                           ("table", self._table_left, self._table_right)):
            frames = tk.Frame(left, bg=GROUND), tk.Frame(right, bg=GROUND)
            at_left(frames[0])
            at_right(frames[1])
            self.sides[creator] = frames
        self._setup_center(self.center)
        self.show_creator(redraw=False)
        self._setup_live_preview_updates()

    def _column(self, parent, width, side):
        column = tk.Frame(parent, bg=GROUND, width=width)
        column.pack(side=side, fill=tk.Y)
        column.pack_propagate(False)
        return column

    def _heading(self, parent, text, above=0):
        row = tk.Frame(parent, bg=GROUND, height=34 + above)
        row.pack(fill=tk.X)
        row.pack_propagate(False)
        tk.Label(row, text=text, font=self.heading, bg=GROUND, fg=TEXT, bd=0, padx=0).pack(side="left", anchor="s", pady=(above, 0))
        return row

    def _row(self, parent, key, label, info="", unit="", blank="", indent=0):
        """One measurement: its label, an info dot, and the field at the right edge. The
        in and mm of the field is `key`'s unit variable, else the fixed `unit`."""
        row = tk.Frame(parent, bg=GROUND, height=ROW_H)
        row.pack(fill=tk.X)
        row.pack_propagate(False)
        tk.Label(row, text=label, font=font(), bg=GROUND, fg=TEXT, bd=0, padx=0).pack(side="left", padx=(indent, 0))
        if info:
            InfoDot(row, info).pack(side="left", padx=(3, 0))
        unit_key = self.unit_map.get(key)
        if unit_key:
            self.fields[key] = Measure(row, self.vars[key], unit_variable=self.vars[unit_key],
                                       toggle=lambda: self.switch_unit(key), blank=blank)
        else:
            self.fields[key] = Measure(row, self.vars[key], unit=unit, blank=blank)
        self.fields[key].pack(side="right")
        return row

    def _option(self, parent, key, text, info=""):
        row = tk.Frame(parent, bg=GROUND, height=ROW_H)
        row.pack(fill=tk.X)
        row.pack_propagate(False)
        Switch(row, text, self.vars[key]).pack(side="left")
        if info:
            InfoDot(row, info).pack(side="left", padx=(3, 0))
        return row

    # --- The box -----------------------------------------------------------------

    CALIPERS = "Measure with calipers for a tight joint"
    ROUTER_BIT = ("The bit you cut the parts with. It does not change their shape, because Carbide Create "
                  "applies the bit's offset. It is checked against the narrowest cut in the joints.")
    GLUE_GAP = "Room left for glue in each joint: how much wider a socket is than its finger."

    def _stock_rows(self, parent, stock, bit, gap):
        self._row(parent, stock, "Stock Thickness")
        tk.Label(parent, text=self.CALIPERS, font=font(), bg=GROUND, fg=MUTED, bd=0, padx=0).pack(anchor="w", pady=(0, 3))
        self._row(parent, bit, "Router Bit", self.ROUTER_BIT, unit="in")

    def _box_left(self, col):
        self._heading(col, "Dimensions")
        self._row(col, 'width', "Width")
        self._row(col, 'height', "Height")
        self._row(col, 'depth', "Depth",
                  "Front to back along the sides, top and bottom. The front and back panels each stand half the "
                  "stock's thickness proud of it. Tilt-out bins shut flush instead. French cleats hold the box one stock "
                  "thickness off the wall. The assembled size under the picture counts all of this.")
        self._heading(col, "Material", 10)
        self._stock_rows(col, 'stock_thk', 'tool_primary', 'glue_gap')
        self._heading(col, "Joinery", 10)
        self._row(col, 'finger_width', "Finger Width",
                  "The width you would like. The Depth is divided into an odd number of equal fingers and sockets "
                  "as near to it as fits; the drawing below shows the result.")
        self._row(col, 'glue_gap', "Glue Gap", self.GLUE_GAP)
        self._row(col, 'lid_fit_adjustment', "Shrink Lid Fit",
                  "Makes the raised plug on the inside of the front and back panels smaller by this much on every "
                  "side, for an easier fit into the box. Zero matches the stock exactly; a minus number is tighter.")
        self._joint_block(col, "box")

    def _joint_block(self, col, creator):
        block = tk.Frame(col, bg=GROUND)
        self._heading(block, "Joint layout", 8)
        drawing = JointDrawing(block)
        drawing.pack(anchor="w", pady=(4, 0))
        block.pack(fill=tk.X)
        self.joints = getattr(self, 'joints', {})
        self.joints[creator] = (block, drawing)

    def _section(self, parent, name, title, last=False):
        """One face of the box: a heading and a fixed height, so the next never moves."""
        frame = tk.Frame(parent, bg=GROUND, height=SECTION_H[name])
        frame.pack(fill=tk.X)
        frame.pack_propagate(False)
        if name != "front":
            tk.Frame(frame, bg=RULE, height=1).pack(fill=tk.X)
        return frame, self._heading(frame, title, 0 if name == "front" else 2)

    def _box_right(self, col):
        v = self.vars
        front, head = self._section(col, "front", "Front")
        Choice(head, v['tilt_bins_enabled'], {False: "Panel", True: "Tilt-out bins"}, height=30, pad=12).pack(side="right")

        self.panel_rows = tk.Frame(front, bg=GROUND)
        self._option(self.panel_rows, 'window_enabled', "Window")
        self._rows_of('window_enabled', self.panel_rows, (
            dict(key='window_w', label="Width"), dict(key='window_h', label="Height")))
        self._option(self.panel_rows, 'hinged_lid_enabled', "Hinged lid",
                     "The front panel is left unglued and swings on a hinge. No screw holes are cut for the hinge.")
        lid = self._rows_of('hinged_lid_enabled', self.panel_rows, (
            dict(key='lid_gap', label="Lid Gap", info="Clearance on each side of the lid's plug, so it swings freely."),))
        side = tk.Frame(lid, bg=GROUND, height=ROW_H)
        side.pack(fill=tk.X)
        side.pack_propagate(False)
        tk.Label(side, text="Hinge", font=font(), bg=GROUND, fg=TEXT, bd=0, padx=0).pack(side="left", padx=(self.INDENT, 0))
        Choice(side, v['hinge_side'], {s: s.capitalize() for s in box_build.HINGE_SIDES}, height=30, pad=7).pack(side="right")

        self.bin_rows = tk.Frame(front, bg=GROUND)
        self._row(self.bin_rows, 'tilt_bins_count', "Bins")
        self._row(self.bin_rows, 'tilt_ramp_angle', "Ramp Angle", "The slope of a bin's floor, from level, with the bin shut.", unit="deg")
        self._row(self.bin_rows, 'tilt_open_angle', "Opens", "How far a bin's front tips out.", unit="deg")
        self._row(self.bin_rows, 'tilt_ledge', "Ledge", "The board across the low end of the ramp, which holds what is in the bin.")
        tk.Label(self.bin_rows, text="The bins take the place of the front panel, with its window and hinged lid.",
                 font=font(), bg=GROUND, fg=MUTED, wraplength=RIGHT_W - 8, justify="left", bd=0, padx=0).pack(anchor="w", pady=(7, 0))

        back, _ = self._section(col, "back", "Back")
        self._option(back, 'cleats_enabled', "French cleats", "A pair of 4 in high cleats that hang the box on a wall.")
        self._option(back, 'hatch_enabled', "Rear access panel", "An opening in the back panel with its own lid.")
        self._rows_of('hatch_enabled', back, (
            dict(key='hatch_width_pct', label="Width", unit="%", info="The opening's width as a share of the box's."),
            dict(key='hatch_height_pct', label="Height", unit="%", info="The opening's height as a share of the box's."),
            dict(key='hatch_raise', label="Raise Panel", info="Moves the opening up from its lowest place.")))

        bottom, _ = self._section(col, "bottom", "Bottom")
        self._option(bottom, 'motor_enabled', "Motor pocket")
        self._rows_of('motor_enabled', bottom, (
            dict(key='motor_x_val', label="Motor X", unit="mm", blank="auto",
                 info="The pocket's place along the bottom, from its left end. Left blank, it is placed for you."),))
        self._option(bottom, 'bottom_hatch_enabled', "Bottom access panel",
                     f"An opening in the bottom with its own lid. It is always {BOTTOM_HATCH_HEIGHT_IN} in front to back.")
        self._rows_of('bottom_hatch_enabled', bottom, (
            dict(key='bottom_hatch_w', label="Width"),
            dict(key='bottom_hatch_x_pct', label="X Position", unit="%",
                 info="The middle of the opening, along the inside of the bottom from its left end.")))

    INDENT = 50                 # an option's fields line up under its name

    def _rows_of(self, option, parent, rows):
        """The fields that show only while `option` is on, in a holder that keeps its
        place, so switching an option off leaves everything else where it was."""
        holder = tk.Frame(parent, bg=GROUND, height=ROW_H * (len(rows) + (option == 'hinged_lid_enabled')))
        holder.pack(fill=tk.X)
        holder.pack_propagate(False)
        inner = tk.Frame(holder, bg=GROUND)
        for row in rows:
            self._row(inner, indent=self.INDENT, **row)
        self.option_rows[option] = inner
        return inner

    # --- The table ---------------------------------------------------------------

    # What each table style is, behind its info dot.
    TABLE_STYLE_NOTES = {
        "four_leg": "Each leg is three layers of the stock, glued. The aprons are tenoned into mortises "
                    "cut in the layers; corner braces hold the top.",
        "a_frame": "Two splayed trestles, each two panels glued, joined by two stretchers with through "
                   "tenons. The top is loose: cleats under it keep it in place. Apron Height is the stretchers'.",
        "waterfall": "Top and sides finger jointed at the two corners, with a back rail under the top. "
                     "Width is the bench's depth; Apron Height is the rail's.",
        "pedestal": "A small sofa-side table: two slotted panels cross into an X under a 6 to 12 in top, "
                    "their feet spreading wider than the top. A Corner Radius of half the top makes it round.",
    }

    def _table_left(self, col):
        self._heading(col, "Dimensions")
        self._row(col, 'table_length', "Length")
        self._row(col, 'table_width', "Width")
        self._row(col, 'table_height', "Height")
        self._heading(col, "Material", 10)
        self._stock_rows(col, 'table_stock', 'table_tool', 'table_glue_gap')
        self._row(col, 'table_glue_gap', "Glue Gap", self.GLUE_GAP)
        self._joint_block(col, "table")

    def _table_right(self, col):
        self._heading(col, "Style")
        for key in table_build.STYLE_FIELDS:
            row = tk.Frame(col, bg=GROUND)
            row.pack(fill=tk.X, pady=(0, 4))
            StyleRow(row, RIGHT_W - 30, self.vars['table_style'], key, table_build.STYLE_NAMES[key],
                     self._table_style_changed).pack(side="left")
            InfoDot(row, self.TABLE_STYLE_NOTES[key]).pack(side="right")
        self._table_style_shown = self.vars['table_style'].get()
        self._heading(col, "Details", 8)
        self.table_rows = {}
        for key, label in (('table_overhang', "Top Overhang"), ('table_corner_r', "Corner Radius"),
                           ('table_apron_h', "Apron Height"), ('table_finger_width', "Finger Width")):
            self.table_rows[key] = self._row(col, key, label)
        self.table_rows['table_braces'] = self._option(col, 'table_braces', "Corner braces",
                                                       "Blocks in the four inside corners that the top is screwed to.")
        self._show_table_rows()

    def _show_table_rows(self):
        """Show the fields the chosen style reads, in the form's order."""
        style = self.vars['table_style'].get()
        wanted = table_build.STYLE_FIELDS.get(style, table_build.STYLE_FIELDS["four_leg"])
        for row in self.table_rows.values():
            row.pack_forget()
        for key, row in self.table_rows.items():
            if key in wanted:
                row.pack(fill=tk.X)

    def _table_style_changed(self):
        """A new table style: its fields, its note and its sizes. What was typed by hand for
        a style is kept for it, through any other styles and through a save. Where nothing
        was typed, it takes its own starting sizes if the last style still had its own, and
        the last style's sizes if not. Length, Width and Height, which every style has,
        follow from style to style once they are changed."""
        old, new = self._table_style_shown, self.vars['table_style'].get()
        self._table_style_shown = new
        starts_old = table_build.STYLE_STARTS.get(old, {})
        untouched = all(self.typed(k).strip() == val and self.vars[k + '_unit'].get() == "in"
                        for k, val in starts_old.items())
        self.style_sizes[old] = {k: [self.vars[k].get(), self.vars[k + '_unit'].get(), self.exact.get(k)]
                                 for k in starts_old if k in self.sized}
        kept = self.style_sizes.get(new, {})
        self.placing = True
        for k, val in table_build.STYLE_STARTS.get(new, {}).items():
            if k in kept and (untouched or k in form_state.STYLED_FIELDS):
                shown, unit, exact = kept[k]
                self.sized.add(k)
            elif untouched:
                shown, unit, exact = val, "in", None
                self.sized.discard(k)
            else:
                continue
            self.vars[k].set(shown)
            self.vars[k + '_unit'].set(unit)
            self.last_units[k] = unit
            if exact:
                self.exact[k] = tuple(exact)
        self.placing = False
        self._show_table_rows()
        self._schedule_wood()

    # --- The middle and the foot ---------------------------------------------------

    def _setup_center(self, center):
        bar = tk.Frame(center, bg=GROUND, height=36)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)
        self.view = tk.StringVar(value="perspective")
        self.view_names = {"perspective": "Perspective", "front": "Front", "back": "Back", "bottom": "Bottom"}
        Choice(bar, self.view, self.view_names, command=self.look, quiet=True).place(x=-14, y=2)     # its first word on the column's edge
        Button(bar, "Enlarge", self.open_wood_window, height=30).pack(side="right")

        # From the foot up: the notices, the assembled size, and the picture in what is left.
        self.notice_box = tk.Frame(center, bg=GROUND)
        self.notice_box.pack(side="bottom", fill=tk.X)
        self.size_line = tk.StringVar(value="")
        self.size_text = ""
        self.size_label = tk.Label(center, textvariable=self.size_line, font=font(16, "bold"), bg=GROUND, fg=TEXT)
        self.size_label.pack(side="bottom", pady=(6, 10))
        self.preview_holder = tk.Frame(center, bg=GROUND)
        self.preview_holder.pack(fill=tk.BOTH, expand=True)
        self.details = None                 # the full warnings, over the picture, while asked for
        self.showing_details, self.details_page = False, 0
        self._center_size = None
        center.bind("<Configure>", self._center_resized)

    def _center_resized(self, event):
        if (event.width, event.height) != self._center_size:
            self._center_size = (event.width, event.height)
            self._fit_size_line()
            self.after_idle(self._show_notices)

    def _fit_size_line(self):
        """The assembled size on one line, or with its last part whole on a second one."""
        room, text = self.center.winfo_width() - 8, self.size_text
        if tkfont.Font(font=self.size_label.cget("font")).measure(text) > room:
            text = ",\n".join(text.rsplit(",  ", 1))
        self.size_label.configure(wraplength=max(room, 300))
        self.size_line.set(text)

    def _setup_footer(self, page):
        foot = tk.Frame(page, bg=GROUND, height=66)
        foot.pack(side="bottom", fill=tk.X)
        foot.pack_propagate(False)
        tk.Frame(foot, bg=RULE, height=1).pack(fill=tk.X)
        tk.Label(foot, text="Output Folder", font=font(BODY, "bold"), bg=GROUND, fg=TEXT, bd=0, padx=0).pack(side="left", padx=(0, 12))
        Button(foot, "Generate SVGs", self.run_generation, kind="filled", height=44, width=184, size=16).pack(side="right")
        self.reset_button = Button(foot, "Restore saved settings", self.reset_to_defaults, kind="plain")
        self.reset_button.pack(side="right", padx=(24, 20))
        self.path_field = PathField(foot, self.vars['out_folder'])
        Button(foot, "Browse", self.browse_folder).pack(side="right", padx=(8, 0))
        self.path_field.pack(side="left", fill=tk.X, expand=True)
        self._name_reset()

    def _name_reset(self):
        """The button says what it does: bring back what was last saved, or, before the
        first Generate, the starting values."""
        self.reset_button.set_text("Restore saved settings" if self.settings_file.exists() else "Restore starting values")

    def creator(self):
        return "table" if self.vars['creator'].get() == "table" else "box"

    def show_creator(self, redraw=True):
        """Show the chosen creator's form, and draw its piece."""
        for creator, frames in self.sides.items():
            for frame in frames:
                if creator == self.creator():
                    frame.pack(fill=tk.BOTH, expand=True)
                else:
                    frame.pack_forget()
        self._show_options()
        if redraw:
            self.view.set("perspective")
            self.look()
            self._schedule_wood()

    def _show_options(self, *_):
        """Show the fields of the options that are on. Their places are kept when hidden."""
        bins = self.vars['tilt_bins_enabled'].get()
        shown, hidden = (self.bin_rows, self.panel_rows) if bins else (self.panel_rows, self.bin_rows)
        hidden.pack_forget()
        shown.pack(fill=tk.X)
        for option, rows in self.option_rows.items():
            if self.vars[option].get():
                rows.pack(fill=tk.X)
            else:
                rows.pack_forget()

    def look(self):
        """A click on one of the views."""
        if self.wood_view is not None and self.view.get() in self.view_names:
            from wood_view import start_rotation, facing
            angle = {"perspective": start_rotation, "front": lambda: facing(0, 0), "back": lambda: facing(180, 0),
                     "bottom": lambda: facing(0, -90)}[self.view.get()]
            self.wood_view.look(angle())

    # --------------------------------------------------------------------------
    # Units
    # --------------------------------------------------------------------------

    def switch_unit(self, key):
        """A click on a field's unit: show the same length in the other one."""
        unit = self.vars[self.unit_map[key]]
        unit.set("mm" if unit.get() == "in" else "in")
        self.handle_unit_toggle(key, unit)

    def handle_unit_toggle(self, val_key, unit_var):
        """Convert a field's number when its unit changes. The number is kept in full, so
        there and back gives the number as it was typed. A field that cannot be read keeps
        the unit it had: a change would say something about a number that is not there."""
        new_unit = unit_var.get()
        old_unit = self.last_units.get(val_key, new_unit)
        if new_unit == old_unit:
            return
        shown = self.vars[val_key].get()
        known = self.exact.get(val_key)
        text, typed_as = shown.strip(), None
        if known and known[0] == shown:
            text, typed_as = known[1].strip(), known[2]
        try:
            value = float(text) if text else None
        except ValueError:
            unit_var.set(old_unit)
            return
        # The tracker follows the switch even when there is nothing to convert, so the
        # next switch converts from the right unit (CNC-33).
        self.last_units[val_key] = new_unit
        if value is None:
            return
        if typed_as is None:
            typed_as = (text, old_unit)
        if typed_as[1] == new_unit:
            full = typed_as[0]
            shown = full if len(full.partition('.')[2]) <= 6 else rounded_number(float(full))
        else:
            full = repr(value * 25.4 if new_unit == "mm" else value / 25.4)
            shown = rounded_number(float(full))
        self.placing = True
        self.vars[val_key].set(shown)
        self.placing = False
        self.exact[val_key] = (shown, full, typed_as)

    # --------------------------------------------------------------------------
    # The live picture and what is said under it
    # --------------------------------------------------------------------------

    def _setup_live_preview_updates(self):
        """Bind variable changes to update the picture."""
        for option in form_state.OPTION_FIELDS:
            self.vars[option].trace_add('write', self._show_options)
        # The picture is built from every field, so it follows them all.
        for key in (*box_build.FORM_DEFAULTS, *table_build.TABLE_FORM_DEFAULTS):
            self.vars[key].trace_add('write', self._schedule_wood)
        self._update_wood()
        # The graphics card takes most of a second to start, once: let the window appear first.
        self.after(20, self._start_wood_view)

    def _start_wood_view(self):
        """Make the preview and draw the piece in the form."""
        self.update_idletasks()
        try:
            from wood_view import WoodView
            self.wood_view = WoodView(self.preview_holder, width=max(200, self.preview_holder.winfo_width()),
                                      height=max(200, self.preview_holder.winfo_height()), fills=True,
                                      face_tile=self.wood_photo)
            self.wood_view.turned = lambda: self.view.get() and self.view.set("")
            self.wood_view.pack(fill=tk.BOTH, expand=True)
        except Exception as e:
            self._no_picture(e)
            return
        self._update_wood()

    def _no_picture(self, e):
        # No graphics package, or a graphics card that will not draw off screen.
        print(f"Wood view unavailable: {e!r}")
        if not self.preview_holder.winfo_children():
            tk.Label(self.preview_holder, text=f"The picture is not available on this computer: {e}", font=font(),
                     bg=GROUND, fg=ERROR, wraplength=560, justify="left").place(relx=0.5, rely=0.5, anchor="center")

    def open_wood_window(self):
        """The Enlarge button: the Wood view in a large window of its own, turned the way
        the small one is and following the form as it does. With the window already
        open, the button brings it forward."""
        if self.wood_window is not None:
            self.wood_window.deiconify()
            self.wood_window.lift()
            self.wood_window.focus_set()
            return
        try:
            from wood_view import WoodWindow
            self.wood_window = WoodWindow(self, face_tile=self.wood_photo)
        except Exception as e:
            self._no_picture(e)
            return
        if self.wood_view is not None:
            self.wood_window.view.rotation = self.wood_view.rotation.copy()
        self.wood_window.protocol("WM_DELETE_WINDOW", self.close_wood_window)
        self._update_wood()

    def close_wood_window(self):
        """Close the large Wood view. Its graphics device is given back as it goes."""
        window, self.wood_window = self.wood_window, None
        if window is not None:
            window.destroy()

    def _schedule_wood(self, *args):
        """A field changed: redraw once the burst of changes is over."""
        if not self._wood_pending:
            self._wood_pending = True
            self.after_idle(self._update_wood)

    def _update_wood(self):
        """Read the form and show everything that follows from it: the picture, here and in
        the large window, the assembled size, the joint layout and the notices. A mistake
        in the form keeps the last good piece and its notices on screen, names the mistake
        and marks its field, and leaves the numbers out."""
        self._wood_pending = False
        large = self.wood_window
        views = [v for v in (self.wood_view, large.view if large is not None else None) if v is not None]
        values = self.form_values()
        used = form_state.values_in_play(values)
        table = self.creator() == "table"
        layout, bad = None, None
        self.problem = ""
        self.size_text = ""
        config = None
        try:
            if table:
                config, warnings = table_build.table_config_from_form(used)
            else:
                config, warnings = box_build.config_from_form(used)
            self.notices = form_state.gather(warnings)
            self.size_text = "Assembled:  " + form_state.assembled_size(config)
            finger_unit = values['table_finger_width_unit' if table else 'finger_width_unit']
            layout = form_state.joint_layout(config, warnings, finger_unit)
            if config.get('BOTTOM_HATCH_ENABLED'):
                self.notices.append(form_state.Notice(9, "", [self.bottom_hatch_span(config)]))
        except box_build.InputError as e:
            self.problem = str(e)
            hidden = form_state.fields_out_of_play(values)
            own = {k for k in self.fields if k not in hidden and k.startswith('table_') == table}
            bad = form_state.field_named_in(self.problem, own)
        # Drawn last and on its own: a picture that fails takes no warning with it.
        self.old_design = config is None
        model, trouble = None, {}
        if config is not None:
            for view in views:              # each picture on its own: one can fail and the other not
                view.current = False
                try:
                    if model is None:
                        model = table_model.build_table_model(config) if table else box_model.build_model(config)
                    view.show(model, floor=table)
                    view.current = view.drawn = True
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    trouble[view] = f"The {self.creator()} could not be drawn: {e}"
        self.problem = self.problem or trouble.get(self.wood_view, "")
        self._fit_size_line()
        self.bad_field = bad
        for key, measure in self.fields.items():
            measure.mark(key == bad)
        self._show_joint(layout, table)
        self._show_notices()
        if large is not None:
            problem = trouble.get(large.view, "") if config is not None else self.problem
            titles = "\n".join(n.title for n in self.notices if n.title)
            large.note.set("\n".join(filter(None, (problem, self._whose(large.view), titles))) if problem else titles)

    def _show_joint(self, layout, table):
        block, drawing = self.joints["table" if table else "box"]
        drawing.show(layout)
        # Away while the form cannot be read, and for tables with no finger joints.
        if layout is None:
            block.pack_forget()
        else:
            block.pack(fill=tk.X)

    def _notice_rows(self, parent, notices, full, wrap):
        """Notices as rows: a bold title, and under it what the engine said. Labels here
        need their point of `pady`: Lato's tails reach past the line Tk gives them on a Mac."""
        for notice in notices:
            row = tk.Frame(parent, bg=GROUND)
            row.pack(fill=tk.X, pady=(0, 12 if full else 3))
            if notice.title:
                count = f"  ({len(notice.details)})" if len(notice.details) > 1 and not full else ""
                tk.Label(row, text=notice.title + count, font=font(BODY, "bold"), bg=GROUND, fg=WARNING, bd=0, padx=0, pady=1,
                         wraplength=wrap, justify="left").pack(anchor="w")
            if full or not notice.title:
                for n, detail in enumerate(notice.details):
                    tk.Label(row, text=detail, font=font(), bg=GROUND, fg=TEXT, wraplength=wrap, justify="left",
                             bd=0, padx=0, pady=1).pack(anchor="w", pady=(6 if n else 0, 0))

    def _show_notices(self):
        """What the maker must know, under the picture. In full where that leaves the
        picture its room; else every title, and Show details puts the full sentences in
        the picture's place. Nothing is cut short and nothing scrolls."""
        if self._saying:                # measuring the rows let another change in: say it after
            self._say_again = True
            return
        self._saying, self._say_again = True, False
        try:
            self._say()
        finally:
            self._saying = False
        if self._say_again:
            self.after_idle(self._show_notices)

    def _say(self):
        box, wrap = self.notice_box, max(300, self.center.winfo_width() - 8)
        for child in box.winfo_children():
            child.destroy()
        box.configure(height=1)
        if self.problem:
            trouble = tk.Frame(box, bg=GROUND)
            trouble.pack(fill=tk.X, pady=(0, 8))
            tk.Label(trouble, text=self.problem, font=font(BODY, "bold"), bg=GROUND, fg=ERROR, wraplength=wrap,
                     justify="left", bd=0, padx=0, pady=1).pack(anchor="w")
            told = self._whose(self.wood_view)
            if told:
                tk.Label(trouble, text=told, font=font(), bg=GROUND, fg=TEXT, wraplength=wrap, justify="left",
                         bd=0, padx=0, pady=1).pack(anchor="w")
        rows = tk.Frame(box, bg=GROUND)
        rows.pack(fill=tk.X, pady=(0, 4))
        self._notice_rows(rows, self.notices, True, wrap)
        rows.update_idletasks()
        room = self.center.winfo_height() - 36 - 16 - self.size_label.winfo_reqheight() - LEAST_PICTURE_H
        if self.problem:
            room -= trouble.winfo_reqheight() + 8
        if rows.winfo_reqheight() <= max(room, 60):
            self._hide_details()
            return
        rows.destroy()
        head = tk.Frame(box, bg=GROUND)
        head.pack(side="right", anchor="n", pady=(0, 8))
        count = sum(len(n.details) for n in self.notices if n.title)
        button = Button(head, "Show picture" if self.showing_details else f"Show all {count} warnings" if count > 1
                        else "Show details", self._flip_details, height=30)
        button.pack()
        rows = tk.Frame(box, bg=GROUND)
        rows.pack(side="left", fill=tk.X, expand=True, pady=(0, 12))
        if self.showing_details:        # the titles are over the picture's place, with their sentences
            self._show_details()
        else:
            self._notice_rows(rows, self.notices, False, wrap - button.winfo_reqwidth() - 16)

    def _whose(self, view):
        """Which design this view's picture and the notes are of, while there is a problem."""
        if view is not None and view.current:
            return "The picture and notes are of the last valid design." if self.notices else \
                "The picture shows the last valid design."
        told = []
        if self.notices:
            told.append("The notes are of the last valid design." if self.old_design else "The notes are of this design.")
        if view is not None and view.drawn:
            told.append("The picture is of an earlier design.")
        return "  ".join(told)

    def _flip_details(self):
        self.showing_details, self.details_page = not self.showing_details, 0
        if not self.showing_details:
            self._hide_details()
        self._show_notices()

    def _hide_details(self):
        self.showing_details = False
        if self.details is not None:
            self.details.destroy()
            self.details = None

    def _show_details(self):
        """Every warning word for word, over the picture, in pages if it takes more than one."""
        if self.details is not None:
            self.details.destroy()
        self.update_idletasks()
        w, h = self.preview_holder.winfo_width(), self.preview_holder.winfo_height()
        self.details = tk.Frame(self.preview_holder, bg=GROUND)
        self.details.place(x=0, y=0, relwidth=1, relheight=1)
        self.details.lift()
        told = [n for n in self.notices if n.title]
        pages, page, used = [], [], 0
        for notice in told:
            trial = tk.Frame(self.details, bg=GROUND)
            self._notice_rows(trial, [notice], True, w - 8)
            trial.update_idletasks()
            need = trial.winfo_reqheight()
            trial.destroy()
            if page and used + need > h - 60:
                pages.append(page)
                page, used = [], 0
            page.append(notice)
            used += need
        pages.append(page)
        self.details_page %= len(pages)
        body = tk.Frame(self.details, bg=GROUND)
        body.pack(fill=tk.X, pady=(10, 0))
        self._notice_rows(body, pages[self.details_page], True, w - 8)
        if len(pages) > 1:
            turn = tk.Frame(self.details, bg=GROUND)
            turn.pack(side="bottom", anchor="w", pady=(0, 6))
            Button(turn, "Previous", lambda: self._turn_page(-1), height=30).pack(side="left")
            tk.Label(turn, text=f"{self.details_page + 1} of {len(pages)}", font=font(), bg=GROUND, fg=TEXT).pack(side="left", padx=12)
            Button(turn, "Next", lambda: self._turn_page(1), height=30).pack(side="left")

    def _turn_page(self, by):
        self.details_page += by
        self._show_details()

    @staticmethod
    def bottom_hatch_span(config):
        """Where the bottom access panel's opening lands, from the box's outer left corner,
        one stock thickness left of the rail's body (CNC-20)."""
        stock = config['STOCK_THICKNESS'] / 25.4
        middle = (config['TOTAL_WIDTH'] / 25.4 - 2 * stock) * config['BOTTOM_HATCH_X_PCT'] / 100.0 + stock
        half = config['BOTTOM_HATCH_WIDTH'] / 25.4 / 2.0
        return (f"The bottom access opening runs from {middle - half:.2f} to {middle + half:.2f} in, "
                f"measured from the box's left corner.")

    def browse_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.vars['out_folder'].set(d)
            self.path_field.show_end()

    def reset_to_defaults(self):
        """Bring back the last saved settings, or the starting values when there are none."""
        self.exact.clear()
        if self.settings_file.exists():
            self.load_settings()
        else:
            for key, start in {**box_build.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS}.items():
                self.vars[key].set(start)
            self.sized, self.style_sizes = set(), {}

        # CNC-09: the unit tracker must match the units after a reload, or the next unit
        # click converts from the pre-reset unit (or not at all: 0.4 mm became 0.4 in).
        self._sync_last_units()
        self._table_style_shown = self.vars['table_style'].get()
        self._show_table_rows()
        self.show_creator()

    def run_generation(self):
        """The Generate button: hand the form to the engine and show what it reports."""
        try:
            values = form_state.values_in_play(self.form_values())     # what the picture shows
            raw_out = values['out_folder'].strip()
            if not raw_out:
                raise box_build.InputError("Choose an Output Folder with Browse.")

            table = self.creator() == "table"
            if table:
                config, warnings = table_build.table_config_from_form(values)
            else:
                config, warnings = box_build.config_from_form(values)
            out_path = box_build.require_output_folder(raw_out)
            self.save_settings()   # remembered once the form has been read without error
            self._name_reset()
            if table:
                version, out_dir, build = table_build.generate_table(config, warnings, out_path)
            else:
                version, out_dir, build = box_build.generate(config, warnings, out_path)

            warn_block = ""
            if build.warnings:
                warn_block = "\n\nWARNINGS:\n- " + "\n- ".join(build.warnings)
            box = messagebox.showwarning if (build.warnings or not build.passed) else messagebox.showinfo
            box("Success" if build.passed else "Generation Complete (check warnings)",
                f"Generation Complete!\n\nVersion: v{version}\nLocation: {out_dir}\n\n{build.report}{warn_block}")
            print(build.report)
            for w in build.warnings:
                print("WARNING:", w)

        except box_build.InputError as e:
            # A mistake in the form: its own sentence, nothing else (CNC-38).
            messagebox.showerror("Check the form", str(e))
            if self.bad_field:
                self.fields[self.bad_field].entry.focus_set()

        except Exception as e:
            import traceback
            tb_str = traceback.format_exc()
            print(tb_str)
            messagebox.showerror("Error", f"An error occurred:\n{str(e)}\n\n{tb_str}")
