"""The window: the form, the live 3D preview (the plywood Wood view), the Generate
button and the result dialog. A Box / Table switch at the top chooses which of the two
creators the form, the preview and the Generate button serve. All geometry and file
writing is done by box_build and box_model (the box) and by table_build and table_model
(the table); this file only collects the form's values and shows what came back."""

import json
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import font as tkfont
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageTk

import box_build
import box_model
import table_build
import table_model
from box_build import APP_NAME, APP_VERSION
from utils import BOTTOM_HATCH_FLANGE_IN

UI_POINTS = 15                  # the size of the window's type: Joel's rule for a desktop app, never under 14
HEADING_BLUE = "#0b6fa8"        # section headings and the Box / Table switch: 4.8 to 1 on the window's gray
GENERATE_GREEN = "#12821a"      # the Generate button: white type on it reads at 5 to 1 (2.5 to 1 on the old #00be03)
LEFT_COLUMN_W = 590             # the form column, wide enough for its rows at that size

class PillButton(tk.Canvas):
    """Oval pill-shaped button with hover effect."""
    def __init__(self, parent, width, height, color="#00be03", hover_color=None, fg="white", command=None, text="", font=("Lato", UI_POINTS, "bold"), rim=None):
        tk.Canvas.__init__(self, parent, borderwidth=0, relief="flat", highlightthickness=0, bg=parent["bg"])
        self.command = command
        self.fg = fg
        self.rim = rim                  # a 2 pixel outline in this color
        self.normal_color = color
        self.hover_color = hover_color or self._darken_color(color)
        self.btn_width = width
        self.btn_height = height
        self.text_val = text
        self.btn_font = font

        self.configure(width=width, height=height)
        self.draw(self.normal_color)

        self.bind("<Button-1>", self.on_click)
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)

    def _darken_color(self, hex_color):
        """Darken a hex color by 15%."""
        hex_color = hex_color.lstrip('#')
        r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
        r, g, b = int(r * 0.85), int(g * 0.85), int(b * 0.85)
        return f"#{r:02x}{g:02x}{b:02x}"

    def draw(self, fill_color):
        self.delete("all")
        w = self.btn_width
        h = self.btn_height
        r = h // 2  # Radius is half the height for pill shape

        # Draw pill shape: left semicircle + rectangle + right semicircle
        def pill(inset, color):
            self.create_oval(inset, inset, h - inset, h - inset, fill=color, outline=color)
            self.create_oval(w - h + inset, inset, w - inset, h - inset, fill=color, outline=color)
            self.create_rectangle(r, inset, w - r, h - inset, fill=color, outline=color)

        if self.rim:
            pill(0, self.rim)
        pill(2 if self.rim else 0, fill_color)

        # Text
        self.create_text(w / 2, h / 2, text=self.text_val, fill=self.fg, font=self.btn_font)

    def on_click(self, event):
        if self.command:
            self.command()

    def on_enter(self, event):
        self.draw(self.hover_color)
        self.config(cursor="hand2")

    def on_leave(self, event):
        self.draw(self.normal_color)

class RaisedButton(tk.Canvas):
    """A button drawn as a physical key: a domed face lit from above, a dark rim and a
    soft shadow under it. Held down, it sinks one pixel, its shading turns over and its
    shadow closes up. The face is drawn by Pillow at four times size and reduced; the
    label is Tk text, cut into the face by a light copy one pixel below it."""

    SIDE, ABOVE, BELOW = 5, 3, 7        # room around the face for its shadow

    def __init__(self, parent, width, height, text, command, font=("Lato", UI_POINTS, "bold")):
        tk.Canvas.__init__(self, parent, width=width + 2 * self.SIDE, height=height + self.ABOVE + self.BELOW,
                           borderwidth=0, relief="flat", highlightthickness=0, bg=parent["bg"])
        self.face_w, self.face_h, self.text_val, self.command, self.btn_font = width, height, text, command, font
        ground = tuple(c // 257 for c in self.winfo_rgb(parent["bg"]))
        self.faces = {state: ImageTk.PhotoImage(self.face(width, height, state, ground))
                      for state in ("up", "over", "down")}
        self.inside = False
        self.draw("up")
        self.config(cursor="hand2")
        self.bind("<ButtonPress-1>", self.on_press)
        self.bind("<ButtonRelease-1>", self.on_release)
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)

    @classmethod
    def face(cls, width, height, state, ground):
        """The button without its label, as a Pillow picture on the window's background."""
        k = 4
        W, H = (width + 2 * cls.SIDE) * k, (height + cls.ABOVE + cls.BELOW) * k
        down = state == "down"
        x0, y0 = cls.SIDE * k, (cls.ABOVE + (1 if down else 0)) * k
        x1, y1 = x0 + width * k, y0 + height * k
        r = height * k // 2
        picture = Image.new("RGB", (W, H), ground)

        # The shadow the button casts on the window: long when up, short when held down.
        drop, blur, dark = (0.5 * k, 1.0 * k, 70) if down else (2.5 * k, 2.2 * k, 120)
        shade = Image.new("L", (W, H), 0)
        ImageDraw.Draw(shade).rounded_rectangle((x0, y0 + drop, x1, y1 + drop), r, fill=dark)
        picture.paste((0, 0, 0), mask=shade.filter(ImageFilter.GaussianBlur(blur)))

        def shaded(top, bottom, inset, alpha=(255, 255), part=1.0):
            """A pill running from one gray (and opacity) at its top to another at its foot."""
            a, b = x0 + inset, y0 + inset
            w, h = x1 - x0 - 2 * inset, y1 - y0 - 2 * inset
            ramp = Image.linear_gradient("L").resize((w, max(1, int(h * part))))
            gray = ramp.point(lambda v: int(top + (bottom - top) * v / 255))
            see = ramp.point(lambda v: int(alpha[0] + (alpha[1] - alpha[0]) * v / 255))
            shape = Image.new("L", (w, h), 0)
            ImageDraw.Draw(shape).rounded_rectangle((0, 0, w - 1, h - 1), (h - 1) // 2, fill=255)
            mask = Image.new("L", (w, h), 0)
            mask.paste(see, (0, 0))
            mask = Image.composite(mask, Image.new("L", (w, h), 0), shape)
            band = Image.new("L", (w, h), bottom)
            band.paste(gray, (0, 0))
            picture.paste(Image.merge("RGB", (band, band, band)), (a, b), mask)

        shaded(132, 78, 0)                                  # the rim, darker at its foot
        if down:
            shaded(186, 224, k)                             # the face, shading turned over
            shaded(0, 0, k, alpha=(85, 0), part=0.45)       # the rim's shadow on the sunk face
        else:
            lift = 8 if state == "over" else 0
            shaded(250 + min(lift, 5), 204 + lift, k)       # the face, lit from above
            shaded(255, 255, 2 * k, alpha=(190, 0), part=0.5)   # the shine on its upper half
        return picture.resize((W // k, H // k), Image.LANCZOS)

    def draw(self, state):
        self.delete("all")
        self.create_image(0, 0, anchor="nw", image=self.faces[state])
        x = self.SIDE + self.face_w / 2
        y = self.ABOVE + self.face_h / 2 + (1 if state == "down" else 0)
        self.create_text(x, y + 1, text=self.text_val, font=self.btn_font, fill="#ffffff")
        self.create_text(x, y, text=self.text_val, font=self.btn_font, fill="#2b2b2b")

    def on_press(self, event):
        self.inside = True
        self.draw("down")

    def on_release(self, event):
        self.draw("over" if self.inside else "up")
        if self.inside and 0 <= event.x < self.winfo_reqwidth() and 0 <= event.y < self.winfo_reqheight():
            self.command()

    def on_enter(self, event):
        self.inside = True
        self.draw("over")

    def on_leave(self, event):
        self.inside = False
        self.draw("up")

class ScrollableFrame(tk.Frame):
    """
    A scrollable frame using a Canvas.
    """
    def __init__(self, container, *args, **kwargs):
        super().__init__(container, *args, **kwargs)
        
        # Canvas
        self.canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0, bg=kwargs.get('bg', '#f0f0f0'))
        
        # Scrollbar
        self.scrollbar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        
        # Scrollable Frame (Inside Canvas)
        self.scrollable_frame = tk.Frame(self.canvas, bg=kwargs.get('bg', '#f0f0f0'))
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            )
        )
        
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        
        # Bind Mousewheel (Mac Support). Added to, not replacing, the other form's binding:
        # the box's and the table's forms each scroll only while shown.
        self.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _on_mousewheel(self, event):
        if self.winfo_ismapped():
            self.canvas.yview_scroll(int(-1*(event.delta)), "units")

class BoxCreatorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("1100x900")
        # Joel's rule for his apps: type of 15 points, never under 14, and no pale text
        # (create-an-app skill; he named this window as breaking it on 2026-12-21). A
        # widget given no font of its own takes Tk's default, so the default is set too.
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            tkfont.nametofont(name).configure(family="Lato", size=UI_POINTS)
        self.configure(bg="#f0f0f0")
        self.resizable(True, True) # User asked for resizable: "resizable in case it is used on a different machine"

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
        # The line under the bottom access panel's fields saying where the opening lands.
        self.bottom_hatch_status = tk.StringVar(value="")

        # Each measurement field and the in/mm switch beside it.
        self.unit_map = {
            'width': 'width_unit', 'height': 'height_unit', 'depth': 'depth_unit',
            'stock_thk': 'stock_unit', 'glue_gap': 'glue_gap_unit',
            'finger_width': 'finger_width_unit',
            'lid_fit_adjustment': 'lid_fit_unit', 'window_w': 'window_w_unit',
            'window_h': 'window_h_unit', 'hatch_raise': 'hatch_raise_unit',
            'lid_gap': 'lid_gap_unit', 'tilt_ledge': 'tilt_ledge_unit',
            'bottom_hatch_w': 'bottom_hatch_w_unit', 'bottom_hatch_h': 'bottom_hatch_h_unit'
        }
        self.unit_map.update({key[:-5]: key for key in table_build.TABLE_FORM_DEFAULTS if key.endswith('_unit')})
        # The unit each field was last shown in, so a click on in/mm knows what to
        # convert from. Synced once the saved settings have loaded.
        self.last_units = {}

        self.load_settings()
        self.setup_ui()
        
        self._sync_last_units()

    def _sync_last_units(self):
        """Record the unit every measurement field is currently shown in."""
        for val_key, unit_key in self.unit_map.items():
            self.last_units[val_key] = self.vars[unit_key].get()

    def load_settings(self):
        """Load settings from JSON file if it exists."""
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
                            self.vars[key].set(str(val))
                print(f"Loaded settings from {self.settings_file}")
            except Exception as e:
                print(f"Failed to load settings: {e}")

    def save_settings(self):
        """Save current settings to JSON file."""
        data = {}
        for key, var in self.vars.items():
            data[key] = var.get()
        if self.wood_photo:
            data['wood_photo'] = self.wood_photo

        try:
            with open(self.settings_file, 'w') as f:
                json.dump(data, f, indent=4)
            print(f"Saved settings to {self.settings_file}")
        except Exception as e:
            print(f"Failed to save settings: {e}")

    def setup_ui(self):
        # Color scheme
        BG_COLOR = "#f0f0f0"        # Light gray background
        TEXT_PRIMARY = "#333333"     # Dark gray text
        TEXT_SECONDARY = "#666666"   # Medium gray text
        TEXT_HINT = "#71726d"        # Grey hints (CNC-21: #999999 was too pale)
        SECTION_HEADER_COLOR = "#a9d4f0" # Light Blue
        INPUT_BG = "#ffffff"         # White input fields
        
        # Fonts
        FONT_TITLE = ("Lato", 24, "bold")
        FONT_SECTION = ("Lato", 16, "bold") # Headers
        FONT_LABEL = ("Lato", UI_POINTS)
        FONT_INPUT = ("Lato", UI_POINTS)
        FONT_WARNING = FONT_LABEL          # CNC-21: was Futura 9
        FONT_BUTTON = ("Lato", 16, "bold")
        FONT_VERSION = ("Lato", UI_POINTS)        # CNC-21: was 9
        FONT_HINT = ("Lato", UI_POINTS)           # CNC-21: was 9

        self.ui_colors = {
            'bg': BG_COLOR, 'text': TEXT_PRIMARY, 'hint': TEXT_HINT,
            'input_bg': INPUT_BG
        }
        self.ui_fonts = {'label': FONT_LABEL, 'input': FONT_INPUT}

        self.configure(bg=BG_COLOR)

        # Main container
        container = tk.Frame(self, bg=BG_COLOR)
        container.pack(fill=tk.BOTH, expand=True, padx=25, pady=20)

        # TITLE
        tk.Label(container, text=APP_NAME,
                 font=FONT_TITLE, bg=BG_COLOR, fg=TEXT_PRIMARY).pack(anchor="w")

        # The Box / Table switch: two joined halves, the chosen one filled. Drawn with
        # labels, because macOS ignores the colors of Tk's own buttons.
        switch = tk.Frame(container, bg=HEADING_BLUE, padx=1, pady=1)
        switch.pack(anchor="w", pady=(8, 0))
        self.creator_buttons = {}
        for value, text in (("box", "Box"), ("table", "Table")):
            b = tk.Label(switch, text=text, width=9, font=("Lato", UI_POINTS, "bold"), pady=3)
            b.pack(side="left", padx=(0, 1) if value == "box" else 0)
            b.bind("<Button-1>", lambda e, v=value: self.choose_creator(v))
            self.creator_buttons[value] = b

        # Divider
        tk.Frame(container, height=1, bg="#dddddd").pack(fill=tk.X, pady=(10, 15))

        # Main Layout: Left Control Panel | Right Preview Panel
        content = tk.Frame(container, bg=BG_COLOR)
        content.pack(fill=tk.BOTH, expand=True)

        # LEFT COLUMN (Scrollable)
        # We wrap it in a frame that has fixed width or relative width
        left_wrapper = tk.Frame(content, bg=BG_COLOR, width=LEFT_COLUMN_W)
        left_wrapper.pack(side="left", fill=tk.BOTH, expand=True, padx=(0, 20))
        left_wrapper.pack_propagate(False) # Force width respect
        
        self.left_scroll = ScrollableFrame(left_wrapper, bg=BG_COLOR)
        self.left_scroll.pack(fill=tk.BOTH, expand=True)
        # The table's form, shown in the box's place when Table is chosen.
        self.table_scroll = ScrollableFrame(left_wrapper, bg=BG_COLOR)
        self._setup_table_form(self.table_scroll.scrollable_frame, BG_COLOR, TEXT_PRIMARY, FONT_LABEL,
                               FONT_WARNING, FONT_INPUT, INPUT_BG)
        
        left_col = self.left_scroll.scrollable_frame # All widgets go here
        
        # === SECTION 1: DIMENSIONS ===
        self.make_section_header(left_col, "DIMENSIONS")
        
        dim_frame = tk.Frame(left_col, bg=BG_COLOR)
        dim_frame.pack(fill=tk.X, pady=(5, 15))
        
        # Width, Height
        self.make_row_with_units(dim_frame, 0, "Width", self.vars['width'], self.vars['width_unit'])
        self.make_row_with_units(dim_frame, 1, "Height", self.vars['height'], self.vars['height_unit'])
        
        # Depth
        # Spacing: Depth line
        self.make_row_with_units(dim_frame, 2, "Depth", self.vars['depth'], self.vars['depth_unit'])

        # Stock Thickness
        self.make_row_with_units(dim_frame, 3, "Stock Thickness", self.vars['stock_thk'], self.vars['stock_unit'])
        
        # Warning Label: decides whether the joints fit, so label size in the main text color
        # (CNC-21: was Futura 9pt, #8c8c8c)
        # It stands between two frames of rows: as a cell across the rows' own columns its
        # width spread them apart, and the section no longer lined up with the ones below.
        dim_frame.pack_configure(pady=(5, 0))
        tk.Label(left_col, text="Use calipers to measure exact thickness of stock, or joinery will not be tight",
                 font=FONT_WARNING, bg=BG_COLOR, fg=TEXT_PRIMARY).pack(anchor="w", padx=(5, 0), pady=(0, 8))
        dim_frame = tk.Frame(left_col, bg=BG_COLOR)
        dim_frame.pack(fill=tk.X, pady=(0, 15))

        # Router Bit, Glue Gap
        # M2 FIX: geometry is emitted nominal (CAM applies tool compensation), so this value
        # does not change any part's shape. Labelled "(reference)" and still written to
        # config.json for CAM setup, rather than implying it drives the output. CNC-13: it
        # does set the room a rear-hatch lid needs to be cut from the window's offcut.
        self.make_row_fixed_unit(dim_frame, 5, "Router Bit", self.vars['tool_primary'], "in", span=2)
        self.make_row_with_units(dim_frame, 6, "Glue Gap", self.vars['glue_gap'], self.vars['glue_gap_unit'])


        # === SECTION 2: JOINERY ===
        self.make_section_header(left_col, "JOINERY")
        
        join_frame = tk.Frame(left_col, bg=BG_COLOR)
        join_frame.pack(fill=tk.X, pady=(5, 15))
        
        self.make_row_with_units(join_frame, 0, "Finger Width", self.vars['finger_width'], self.vars['finger_width_unit'])
        # Back Panel Holes removed v1.13



        # === SECTION 3: WINDOW ===
        self.make_section_header(left_col, "WINDOW")
        
        win_frame = tk.Frame(left_col, bg=BG_COLOR)
        win_frame.pack(fill=tk.X, pady=(5, 15))

        # Checkbox
        tk.Checkbutton(win_frame, text="Enable Front Window Cutout", variable=self.vars['window_enabled'],
                       bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0,5))
        
        self.make_row_with_units(win_frame, 1, "Width", self.vars['window_w'], self.vars['window_w_unit'])
        self.make_row_with_units(win_frame, 2, "Height", self.vars['window_h'], self.vars['window_h_unit'])
        self.make_row_with_units(win_frame, 3, "Shrink Lid Fit", self.vars['lid_fit_adjustment'], self.vars['lid_fit_unit'])

        # === SECTION: HINGED LID ===
        self.make_section_header(left_col, "HINGED LID")

        lid_frame = tk.Frame(left_col, bg=BG_COLOR)
        lid_frame.pack(fill=tk.X, pady=(5, 0))

        tk.Checkbutton(lid_frame, text="Front Panel Is a Hinged Lid", variable=self.vars['hinged_lid_enabled'],
                       bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0,5))
        self.make_row_with_units(lid_frame, 1, "Lid Gap", self.vars['lid_gap'], self.vars['lid_gap_unit'])
        # The hinge's edge of the front panel: all four choices on show. A row of its
        # own, so its width does not push the Lid Gap row's columns out of line.
        side_row = tk.Frame(left_col, bg=BG_COLOR)
        side_row.pack(fill=tk.X, pady=(0, 15))
        tk.Label(side_row, text="Hinge Side", font=FONT_LABEL, bg=BG_COLOR, fg=TEXT_PRIMARY,
                 width=15, anchor="w").pack(side="left", padx=5, pady=3)
        for side in box_build.HINGE_SIDES:
            tk.Radiobutton(side_row, text=side.capitalize(), variable=self.vars['hinge_side'], value=side,
                           bg=BG_COLOR, activebackground=BG_COLOR, font=FONT_LABEL, takefocus=0).pack(side="left")

        # === SECTION: TILT-OUT BINS ===
        # Bins that tip out of the box's front, in place of the front panel (tilt_parts).
        self.make_section_header(left_col, "TILT-OUT BINS")

        tilt_frame = tk.Frame(left_col, bg=BG_COLOR)
        tilt_frame.pack(fill=tk.X, pady=(5, 15))

        tk.Checkbutton(tilt_frame, text="Tilt-Out Bins in Place of the Front Panel", variable=self.vars['tilt_bins_enabled'],
                       bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0,5))
        self.make_row_fixed_unit(tilt_frame, 1, "Bins", self.vars['tilt_bins_count'], "", span=2)
        self.make_row_fixed_unit(tilt_frame, 2, "Ramp Angle", self.vars['tilt_ramp_angle'], "degrees", span=2)
        self.make_row_fixed_unit(tilt_frame, 3, "Opens", self.vars['tilt_open_angle'], "degrees", span=2)
        self.make_row_with_units(tilt_frame, 4, "Ledge", self.vars['tilt_ledge'], self.vars['tilt_ledge_unit'])


        # === SECTION 4: OUTPUT ===
        self.make_section_header(left_col, "OUTPUT")
        
        out_frame = tk.Frame(left_col, bg=BG_COLOR)
        out_frame.pack(fill=tk.X, pady=(5, 10))

        tk.Label(out_frame, text="Output Folder", font=FONT_LABEL, bg=BG_COLOR, fg=TEXT_PRIMARY).pack(anchor="w")
        
        out_row = tk.Frame(out_frame, bg=BG_COLOR)
        out_row.pack(fill=tk.X)
        
        tk.Entry(out_row, textvariable=self.vars['out_folder'], font=FONT_INPUT,
                 bg=INPUT_BG, relief=tk.SOLID, bd=1, width=32).pack(side="left")
        
        tk.Button(out_row, text="Browse", command=self.browse_folder, font=("Lato", UI_POINTS),
                  bg="#e0e0e0", relief=tk.FLAT).pack(side="left", padx=5)


        # === SECTION: FRENCH CLEATS ===
        cleat_frame = tk.Frame(left_col, bg=BG_COLOR)
        cleat_frame.pack(fill=tk.X, pady=(5, 5))
        tk.Checkbutton(cleat_frame, text="Enable French Cleats (4\" High)", variable=self.vars['cleats_enabled'],
                       bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff").pack(anchor="w")

        # --- BOTTOM AREA: MOTORS & RESET & GENERATE ---
        
        # Motors (User asked to keep) - Placing subtly at bottom
        motor_frame = tk.Frame(left_col, bg=BG_COLOR)
        motor_frame.pack(fill=tk.X, pady=(10, 5))
        tk.Checkbutton(motor_frame, text="Enable Motor Pocket", variable=self.vars['motor_enabled'],
                       bg=BG_COLOR, font=("Lato", UI_POINTS)).pack(side="left")
        # M2 FIX: Motor Pocket X input. The code already read self.vars['motor_x_val'] but no
        # widget ever set it, so the pocket always fell back to the ungrounded 0.4155*width.
        # Blank leaves the auto (centered) fallback. Replaces the never-read Cable Offset field.
        tk.Label(motor_frame, text="Motor X (mm, blank=auto):", bg=BG_COLOR, font=("Lato", UI_POINTS)).pack(side="left", padx=(10,0))
        tk.Entry(motor_frame, textvariable=self.vars['motor_x_val'], width=6).pack(side="left")

        # === SECTION 5: REAR ACCESS PANEL ===
        self.make_section_header(left_col, "REAR ACCESS PANEL")
        
        hatch_frame = tk.Frame(left_col, bg=BG_COLOR)
        hatch_frame.pack(fill=tk.X, pady=(5, 15))

        # Checkbox
        tk.Checkbutton(hatch_frame, text="Enable Rear Access Panel", variable=self.vars['hatch_enabled'],
                       bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0,5))
        
        # Width %, Height %, Raise
        self.make_row_with_units(hatch_frame, 1, "Width %", self.vars['hatch_width_pct'], None) # No unit toggle for %
        self.make_row_with_units(hatch_frame, 2, "Height %", self.vars['hatch_height_pct'], None)
        self.make_row_with_units(hatch_frame, 3, "Raise Panel", self.vars['hatch_raise'], self.vars['hatch_raise_unit'])

        # === SECTION 6: BOTTOM ACCESS PANEL (NEW) ===
        self.make_section_header(left_col, "BOTTOM ACCESS PANEL")
        
        b_hatch_frame = tk.Frame(left_col, bg=BG_COLOR)
        b_hatch_frame.pack(fill=tk.X, pady=(5, 15))
        
        # Checkbox
        tk.Checkbutton(b_hatch_frame, text="Enable Bottom Access Panel", variable=self.vars['bottom_hatch_enabled'],
                       bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff",
                       command=self.update_bottom_hatch_status).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0,5))
        
        # Width, X Pct. Height row removed in January v1.28: fixed at BOTTOM_HATCH_HEIGHT_IN.
        self.make_row_with_units(b_hatch_frame, 1, "Width", self.vars['bottom_hatch_w'], self.vars['bottom_hatch_w_unit'])
        self.make_row_with_units(b_hatch_frame, 3, "X Position %", self.vars['bottom_hatch_x_pct'], None)
        
        # Status Label: black since January v1.28 (the requested #ffe102 yellow was unreadable
        # on the light gray background); label size since CNC-20 (was Futura 10).
        status_lbl = tk.Label(b_hatch_frame, textvariable=self.bottom_hatch_status,
                              font=FONT_LABEL, bg=BG_COLOR, fg="#000000", padx=5, pady=2)
        status_lbl.grid(row=4, column=0, columnspan=4, sticky="w", pady=(5,0))
        
        # Update initially
        self.update_bottom_hatch_status()


        # Reset Button (Left side)
        reset_frame = tk.Frame(left_col, bg=BG_COLOR)
        reset_frame.pack(fill=tk.X, pady=(10, 0))
        PillButton(reset_frame, width=104, height=34, color="#e498c3", fg="#333333", text="RESET",
                   command=self.reset_to_defaults, font=("Lato", UI_POINTS)).pack(anchor="w")


        # --- RIGHT COLUMN (3D PREVIEW) ---
        right_col = tk.Frame(content, bg=BG_COLOR)
        right_col.pack(side="left", fill=tk.BOTH, expand=True, padx=(10,0))

        # The button that opens the box in a large window of its own.
        RaisedButton(right_col, width=118, height=34, text="Enlarge",
                     command=self.open_wood_window).pack()
        self.wood_window = None             # the large Wood view, while it is open

        # 3D Preview: the box as plywood, drawn by the graphics card.
        self.preview_holder = tk.Frame(right_col, bg=BG_COLOR, width=373, height=320)
        self.preview_holder.pack(pady=(0, 4))
        self.preview_holder.grid_propagate(False)
        self.wood_view = None               # made just after the window opens
        self._wood_pending = False

        # Under the picture: why the picture is not the box in the form (a mistake in
        # a field, or a feature left out). Its height is kept so nothing below moves.
        note_holder = tk.Frame(right_col, bg=BG_COLOR, width=373, height=84)
        note_holder.pack()
        note_holder.pack_propagate(False)
        self.preview_note = tk.StringVar(value="")
        tk.Label(note_holder, textvariable=self.preview_note, font=FONT_LABEL, bg=BG_COLOR, fg="#a01515",
                 wraplength=373, justify="left", anchor="nw").pack(fill=tk.BOTH, expand=True)

        # Hint text for interaction
        tk.Label(right_col, text="Drag to turn, scroll to zoom, double-click to reset", font=FONT_HINT, bg=BG_COLOR, fg=TEXT_HINT).pack(anchor="center", pady=(0, 8))

        # Generate Button
        PillButton(right_col, width=220, height=50, color=GENERATE_GREEN, text="GENERATE SVGs",
                   command=self.run_generation, font=("Lato", 15, "bold")).pack(pady=20)


        tk.Label(container, text=f"v{APP_VERSION}", font=FONT_VERSION, bg=BG_COLOR, fg=TEXT_HINT).place(relx=1.0, rely=1.0, anchor="se")
        self.show_creator(redraw=False)

        # Live Updates
        self._setup_live_preview_updates()


    # What each table style is, under its sizes.
    TABLE_STYLE_NOTES = {
        "four_leg": "Each leg is three layers of the stock, glued. The aprons are tenoned into mortises "
                    "cut in the layers; corner braces hold the top.",
        "a_frame": "Two splayed trestles, each two panels glued, joined by two stretchers with through "
                   "tenons. The top is loose: cleats under it keep it in place.",
        "waterfall": "Top and sides finger jointed at the two corners, with a back rail under the top. "
                     "Width is the bench's depth; Apron Height is the rail's.",
        "pedestal": "A small sofa-side table: two slotted panels cross into an X under a 6 to 12 in top, "
                    "their feet spreading wider than the top. A Corner Radius of half the top makes it round.",
    }

    def _setup_table_form(self, col, BG_COLOR, TEXT_PRIMARY, FONT_LABEL, FONT_WARNING, FONT_INPUT, INPUT_BG):
        """Table Creator's form: a style, its sizes (only those it reads are shown), the
        stock and the output folder."""
        v = self.vars
        self.make_section_header(col, "STYLE")
        styles = tk.Frame(col, bg=BG_COLOR)
        styles.pack(fill=tk.X, pady=(2, 12))
        for key in table_build.STYLE_FIELDS:
            tk.Radiobutton(styles, text=table_build.STYLE_NAMES[key], variable=v['table_style'], value=key,
                           bg=BG_COLOR, fg=TEXT_PRIMARY, activebackground=BG_COLOR, font=FONT_LABEL,
                           selectcolor="#ffffff", takefocus=0, command=self._table_style_changed).pack(
                               anchor="w", padx=(5, 0))
        self._table_style_shown = v['table_style'].get()

        self.make_section_header(col, "SIZES")
        self.table_size_box = tk.Frame(col, bg=BG_COLOR)
        self.table_size_box.pack(fill=tk.X, pady=(5, 15))
        self.table_rows = {}
        for key, label in (('table_length', "Length"), ('table_width', "Width"), ('table_height', "Height"),
                           ('table_overhang', "Top Overhang"), ('table_corner_r', "Corner Radius"),
                           ('table_apron_h', "Apron Height"), ('table_finger_width', "Finger Width")):
            row = tk.Frame(self.table_size_box, bg=BG_COLOR)
            self.make_row_with_units(row, 0, label, v[key], v[key + '_unit'])
            self.table_rows[key] = row
        self.table_rows['table_braces'] = tk.Checkbutton(
            self.table_size_box, text="Corner Braces (hold the top on)", variable=v['table_braces'],
            bg=BG_COLOR, fg=TEXT_PRIMARY, font=FONT_LABEL, selectcolor="#ffffff", anchor="w")
        self.table_style_note = tk.Label(self.table_size_box, text="", font=FONT_LABEL, bg=BG_COLOR, fg="#71726d",
                                         wraplength=LEFT_COLUMN_W - 40, justify="left")

        self.make_section_header(col, "STOCK")
        stock = tk.Frame(col, bg=BG_COLOR)
        stock.pack(fill=tk.X, pady=(5, 0))
        self.make_row_with_units(stock, 0, "Stock Thickness", v['table_stock'], v['table_stock_unit'])
        self.make_row_fixed_unit(stock, 1, "Router Bit", v['table_tool'], "in")
        self.make_row_with_units(stock, 2, "Glue Gap", v['table_glue_gap'], v['table_glue_gap_unit'])
        tk.Label(col, text="Use calipers to measure exact thickness of stock, or joinery will not be tight",
                 font=FONT_WARNING, bg=BG_COLOR, fg=TEXT_PRIMARY, wraplength=LEFT_COLUMN_W - 40, justify="left").pack(
                     anchor="w", padx=(5, 0), pady=(0, 15))

        self.make_section_header(col, "OUTPUT")
        out_frame = tk.Frame(col, bg=BG_COLOR)
        out_frame.pack(fill=tk.X, pady=(5, 10))
        tk.Label(out_frame, text="Output Folder", font=FONT_LABEL, bg=BG_COLOR, fg=TEXT_PRIMARY).pack(anchor="w")
        out_row = tk.Frame(out_frame, bg=BG_COLOR)
        out_row.pack(fill=tk.X)
        tk.Entry(out_row, textvariable=v['out_folder'], font=FONT_INPUT,
                 bg=INPUT_BG, relief=tk.SOLID, bd=1, width=32).pack(side="left")
        tk.Button(out_row, text="Browse", command=self.browse_folder, font=("Lato", UI_POINTS),
                  bg="#e0e0e0", relief=tk.FLAT).pack(side="left", padx=5)

        reset_frame = tk.Frame(col, bg=BG_COLOR)
        reset_frame.pack(fill=tk.X, pady=(10, 0))
        PillButton(reset_frame, width=104, height=34, color="#e498c3", fg="#333333", text="RESET",
                   command=self.reset_to_defaults, font=("Lato", UI_POINTS)).pack(anchor="w")
        self._show_table_rows()

    def _show_table_rows(self):
        """Show the size fields the chosen style reads, in the form's order, and its note."""
        style = self.vars['table_style'].get()
        wanted = table_build.STYLE_FIELDS.get(style, table_build.STYLE_FIELDS["four_leg"])
        for widget in (*self.table_rows.values(), self.table_style_note):
            widget.pack_forget()
        for key, widget in self.table_rows.items():
            if key in wanted:
                widget.pack(anchor="w", fill=tk.X, pady=(4, 0) if key == 'table_braces' else 0)
        self.table_style_note.configure(text=self.TABLE_STYLE_NOTES.get(style, ""))
        self.table_style_note.pack(anchor="w", padx=(5, 0), pady=(6, 0))

    def _table_style_changed(self):
        """A new table style: its fields, its note and, while the sizes are still the last
        style's starting ones, its own starting sizes."""
        old, new = self._table_style_shown, self.vars['table_style'].get()
        self._table_style_shown = new
        starts_old = table_build.STYLE_STARTS.get(old, {})
        untouched = all(self.vars[k].get().strip() == val and self.vars[k + '_unit'].get() == "in"
                        for k, val in starts_old.items())
        if untouched:
            for k, val in table_build.STYLE_STARTS.get(new, {}).items():
                self.vars[k].set(val)
        self._show_table_rows()
        self._schedule_wood()

    def choose_creator(self, value):
        """A click on the Box / Table switch."""
        if self.vars['creator'].get() != value:
            self.vars['creator'].set(value)
            self.show_creator()

    def creator(self):
        return "table" if self.vars['creator'].get() == "table" else "box"

    def show_creator(self, redraw=True):
        """Show the chosen creator's form, and draw its piece in the preview."""
        table = self.creator() == "table"
        shown, hidden = (self.table_scroll, self.left_scroll) if table else (self.left_scroll, self.table_scroll)
        hidden.pack_forget()
        shown.pack(fill=tk.BOTH, expand=True)
        for value, button in self.creator_buttons.items():
            on = value == self.creator()
            button.configure(bg=HEADING_BLUE if on else "#ffffff", fg="#ffffff" if on else "#333333")
        if redraw:
            self._schedule_wood()

    def make_section_header(self, parent, text):
        """Create a colored section header."""
        lbl = tk.Label(parent, text=text, font=("Lato", 16, "bold"), bg="#f0f0f0", fg=HEADING_BLUE)
        lbl.pack(anchor="w", pady=(5, 2))
        # Optional colored underline or background? Header requested as text.
    
    def make_row_with_units(self, parent, row, label, var, unit_var):
        """
        Row: Label (Left) ... [Entry] (x) in ( ) mm
        """
        bg = self.ui_colors['bg']
        fg = self.ui_colors['text']
        
        # Label
        tk.Label(parent, text=label, font=self.ui_fonts['label'], bg=bg, fg=fg, width=15, anchor="w").grid(row=row, column=0, padx=5, pady=3)
        
        # Entry
        entry = tk.Entry(parent, textvariable=var, font=self.ui_fonts['input'], bg="#ffffff", relief=tk.SOLID, bd=1, width=8)
        entry.grid(row=row, column=1, padx=5)
        
        # Determine variable name for callback
        # Reverse lookup from self.vars to find the key for 'var' (value variable)
        val_key = None
        for k, v in self.vars.items():
            if v == var:
                val_key = k
                break
        
        # Radio Buttons with Handler
        # Usage: command=lambda: self.handle_unit_toggle(val_key, unit_var)
        if unit_var:
            cmd = lambda: self.handle_unit_toggle(val_key, unit_var)
            tk.Radiobutton(parent, text="in", variable=unit_var, value="in", bg=bg, activebackground=bg, command=cmd, takefocus=0).grid(row=row, column=2)
            tk.Radiobutton(parent, text="mm", variable=unit_var, value="mm", bg=bg, activebackground=bg, command=cmd, takefocus=0).grid(row=row, column=3)
        else:
            # Just a placeholder or specific label for %?
             tk.Label(parent, text="%", font=self.ui_fonts['label'], bg=bg, fg="#666666").grid(row=row, column=2, sticky="w")

    def handle_unit_toggle(self, val_key, unit_var):
        """Convert value when unit changes."""
        if not val_key: return
        
        new_unit = unit_var.get()
        old_unit = self.last_units.get(val_key, new_unit)
        
        if new_unit == old_unit:
            return
            
        # The tracker follows the buttons even when there is nothing to convert, so the
        # next switch converts from the right unit (CNC-33).
        self.last_units[val_key] = new_unit

        try:
            current_val_str = self.vars[val_key].get().strip()
            if not current_val_str: return
            
            val = float(current_val_str)
            
            # Convert
            if old_unit == 'in' and new_unit == 'mm':
                # in -> mm
                new_val = val * 25.4
                self.vars[val_key].set(f"{new_val:.4f}")
            elif old_unit == 'mm' and new_unit == 'in':
                # mm -> in
                new_val = val / 25.4
                self.vars[val_key].set(f"{new_val:.4f}")

        except ValueError:
            pass # Ignore invalid numbers


    def make_row_fixed_unit(self, parent, row, label, var, unit_text, span=1):
        """Row with fixed unit text. `span` 2 lets the text lie across both unit columns of
        the rows beside it, so it does not push their in and mm buttons out of line."""
        bg = self.ui_colors['bg']
        fg = self.ui_colors['text']
        tk.Label(parent, text=label, font=self.ui_fonts['label'], bg=bg, fg=fg, width=15, anchor="w").grid(row=row, column=0, padx=5, pady=3)
        tk.Entry(parent, textvariable=var, font=self.ui_fonts['input'], bg="#ffffff", relief=tk.SOLID, bd=1, width=8).grid(row=row, column=1, padx=5)
        tk.Label(parent, text=unit_text, font=self.ui_fonts['label'], bg=bg, fg="#666666").grid(row=row, column=2, columnspan=span, sticky="w")

    def _setup_live_preview_updates(self):
        """Bind variable changes to update the 3D preview."""
        # The picture is built from every field, so it follows them all.
        for key in (*box_build.FORM_DEFAULTS, *table_build.TABLE_FORM_DEFAULTS):
            self.vars[key].trace_add('write', self._schedule_wood)
        # The graphics card takes most of a second to start, once: let the window appear first.
        self.after(20, self._start_wood_view)

        # Bind for Bottom Access Panel Status Update
        self.vars['bottom_hatch_w'].trace_add('write', self.update_bottom_hatch_status)
        self.vars['bottom_hatch_x_pct'].trace_add('write', self.update_bottom_hatch_status)
        self.vars['width'].trace_add('write', self.update_bottom_hatch_status)
        self.vars['stock_thk'].trace_add('write', self.update_bottom_hatch_status)
        
    def _start_wood_view(self):
        """Make the preview and draw the box in the form."""
        try:
            from wood_view import WoodView
            self.wood_view = WoodView(self.preview_holder, width=373, height=320,
                                      face_tile=self.wood_photo)
            self.wood_view.grid(row=0, column=0)
        except Exception as e:
            # No graphics package, or a graphics card that will not draw off screen.
            print(f"Wood view unavailable: {e!r}")
            self.preview_note.set(f"The picture of the box is not available on this computer: {e}")
            return
        self._update_wood()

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
            # No graphics package, or a graphics card that will not draw off screen.
            print(f"Wood view unavailable: {e!r}")
            self.preview_note.set(f"The picture of the box is not available on this computer: {e}")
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
        """A field changed: redraw the Wood view once the burst of changes is over."""
        shown = self.wood_view is not None or self.wood_window is not None
        if not shown or self._wood_pending:
            return
        self._wood_pending = True
        self.after_idle(self._update_wood)

    def _update_wood(self):
        """Build the box in the form and draw it, in the preview and in the large window
        when it is open. A mistake in the form keeps the last good
        box on screen and says why underneath; a feature that was left out is named there too."""
        self._wood_pending = False
        small = self.wood_view
        large = self.wood_window
        views = [v for v in (small, large.view if large is not None else None) if v is not None]
        if not views:
            return
        try:
            values = {key: var.get() for key, var in self.vars.items()}
            if self.creator() == "table":
                config, warnings = table_build.table_config_from_form(values)
                model = table_model.build_table_model(config)
            else:
                config, warnings = box_build.config_from_form(values)
                model = box_model.build_model(config)
            for view in views:
                view.show(model)
            # Say why a feature that is switched on is missing from the picture. The other
            # warnings wait for the result dialog.
            note = "\n".join(w for w in warnings if " left out: " in w)
        except box_build.InputError as e:
            note = str(e)
        except Exception as e:
            import traceback
            traceback.print_exc()
            note = f"The Wood view could not draw this {self.creator()}: {e}"
        if small is not None:
            self.preview_note.set(note)
        if large is not None:
            large.note.set(note)

    def update_bottom_hatch_status(self, *args):
        """Update the status label for Bottom Access Hatch."""
        if not self.vars['bottom_hatch_enabled'].get():
            self.bottom_hatch_status.set("")
            return

        try:
            # Helper: Get inch value
            def get_val_in(var_name, unit_var_name=None):
                try:
                    val = float(self.vars[var_name].get())
                    if unit_var_name and self.vars[unit_var_name].get() == "mm":
                        return val / 25.4
                    return val
                except:
                    return 0.0

            stock_in = get_val_in('stock_thk', 'stock_unit')
            rail_w_in = get_val_in('width', 'width_unit') - (2 * stock_in)
            hatch_w_in = get_val_in('bottom_hatch_w', 'bottom_hatch_w_unit')
            x_pct = 0.0
            try:
                x_pct = float(self.vars['bottom_hatch_x_pct'].get())
            except:
                pass
            
            if rail_w_in <= 0 or hatch_w_in <= 0:
                self.bottom_hatch_status.set("")
                return
            
            # X Calculation, along the rail body (from the inside face of the left side)
            center_x = rail_w_in * (x_pct / 100.0)
            start_x = center_x - (hatch_w_in / 2.0)
            end_x = center_x + (hatch_w_in / 2.0)

            # CNC-20: positions are reported from the frame's outer left corner, one stock
            # thickness left of the rail body, and an opening whose lip would run past a rail
            # end is reported instead of being clamped to zero.
            lip = BOTTOM_HATCH_FLANGE_IN
            if hatch_w_in > rail_w_in - 2 * lip + 1e-9:
                self.bottom_hatch_status.set(
                    f"Too wide for the bottom rail: the opening can be {max(rail_w_in - 2 * lip, 0):.2f}\" at most")
            elif start_x - lip < -1e-9 or end_x + lip > rail_w_in + 1e-9:
                self.bottom_hatch_status.set(
                    f"Too near a rail end: keep it between {stock_in + lip:.2f}\" and "
                    f"{stock_in + rail_w_in - lip:.2f}\" from the left corner")
            else:
                self.bottom_hatch_status.set(
                    f"Access hatch spans between {start_x + stock_in:.2f}\" and {end_x + stock_in:.2f}\" "
                    f"from the left corner of the frame")
        except:
            self.bottom_hatch_status.set("")

    def browse_folder(self):
        d = filedialog.askdirectory()
        if d:
            self.vars['out_folder'].set(d)

    def reset_to_defaults(self):
        """Reset all parameters to the last saved/generated settings."""
        if self.settings_file.exists():
            self.load_settings()
        else:
            for key, start in {**box_build.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS}.items():
                self.vars[key].set(start)

        # CNC-09: the unit tracker must match the radios after a reload, or the next unit
        # click converts from the pre-reset unit (or not at all: 0.4 mm became 0.4 in).
        self._sync_last_units()
        self.show_creator()
        self._table_style_shown = self.vars['table_style'].get()
        self._show_table_rows()

    def run_generation(self):
        """The Generate button: hand the form to the engine and show what it reports."""
        try:
            values = {key: var.get() for key, var in self.vars.items()}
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

        except Exception as e:
            import traceback
            tb_str = traceback.format_exc()
            print(tb_str)
            messagebox.showerror("Error", f"An error occurred:\n{str(e)}\n\n{tb_str}")
