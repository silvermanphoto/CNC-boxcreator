"""The window: the form, the live 3D preview (a flat-panel Sketch or the plywood Wood
view), the Generate button and the result dialog. All geometry and file writing is done
by box_build and box_model; this file only collects the form's values and shows what
came back."""

import json
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path

import matplotlib
matplotlib.use('TkAgg')  # Use Tk backend for embedding
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import box_build
import box_model
from box_build import APP_NAME, APP_VERSION
from box_parts import BOTTOM_HATCH_HEIGHT_IN
from utils import BOTTOM_HATCH_FLANGE_IN

# ==============================================================================
# 3D PREVIEW WIDGET - Live box visualization
# ==============================================================================
class BoxPreview3D(tk.Frame):
    """Embedded 3D preview of the box using matplotlib."""

    # Colors matching the CNC visualization scheme
    PANEL_COLORS = {
        'front': '#e8cf6c',   # Yellow/gold (front frame with window)
        'back': '#49bcf6',    # Light blue
        'left': '#e498c3',    # Pink (like rabbets)
        'right': '#e498c3',
        'top': '#49bcf6',     # Light blue
        'bottom': '#49bcf6',  # Light blue
    }

    def __init__(self, parent, width=373, height=320):  # 33% larger (280*1.33=373, 240*1.33=320)
        super().__init__(parent, bg="#f0f0f0")
        self.width = width
        self.height = height

        # Create matplotlib figure with transparent background
        self.fig = Figure(figsize=(width/100, height/100), dpi=100, facecolor='#f0f0f0')
        self.ax = self.fig.add_subplot(111, projection='3d', facecolor='#f0f0f0')

        # Embed in tkinter
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.pack(fill=tk.BOTH, expand=True)

        # Mouse interaction for rotation
        self.last_x = 0
        self.last_y = 0
        self.canvas_widget.bind("<Button-1>", self.on_mouse_down)
        self.canvas_widget.bind("<B1-Motion>", self.on_mouse_drag)

        # Default view angle - original correct view
        self.elev = 25
        self.azim = -60

        # Window dimensions (will be set by update)
        self.window_w = 0
        self.window_h = 0

        # Initial empty box
        self.update_box(10, 10, 4, 0.59, 0, 0)  # Default dimensions in inches

    def on_mouse_down(self, event):
        self.last_x = event.x
        self.last_y = event.y

    def on_mouse_drag(self, event):
        dx = event.x - self.last_x
        dy = event.y - self.last_y
        self.azim -= dx * 0.5
        self.elev += dy * 0.5
        self.elev = max(-90, min(90, self.elev))
        self.last_x = event.x
        self.last_y = event.y
        self.ax.view_init(elev=self.elev, azim=self.azim)
        self.canvas.draw_idle()

    def update_box(self, width_in, height_in, depth_in, stock_thk_in, window_w=0, window_h=0, 
                   hatch_enabled=False, hatch_w_pct=0, hatch_h_pct=0, hatch_raise_in=0,
                   b_hatch_enabled=False, b_hatch_w=0, b_hatch_h=0, b_hatch_x_pct=0):
        """Update the 3D preview with new dimensions and optional window/hatch."""
        self.ax.clear()

        w = width_in   # X dimension
        d = depth_in   # Y dimension
        h = height_in  # Z dimension
        t = stock_thk_in
        self.window_w = window_w
        self.window_h = window_h
        
        has_window = (window_w > 0 and window_h > 0)

        # Back panel (Y=d plane, XZ rectangle) - solid, away from viewer
        back_verts = [(0, d, 0), (w, d, 0), (w, d, h), (0, d, h)]
        poly = Poly3DCollection([back_verts], alpha=0.7, facecolor=self.PANEL_COLORS['back'],
                                edgecolor='#333333', linewidth=0.5)
        self.ax.add_collection3d(poly)

        # HATCH VISUALIZATION (New v1.17)
        if hatch_enabled:
            # Calculate physical dimensions
            hatch_w = w * (hatch_w_pct / 100.0)
            hatch_h = h * (hatch_h_pct / 100.0)
            
            # Position: Centered Horizontally, Y=d (on Back Panel face)
            hw_x = (w - hatch_w) / 2
            
            # Position Z:
            # Raise=0 -> Flush with Bottom STOCK (Top of Bottom Rail)
            # Origin Z=0 is box bottom.
            # Bottom Rail Height = stock_thk_in.
            # So Bottom of Hatch = stock_thk_in + hatch_raise_in.
            hatch_z = stock_thk_in + hatch_raise_in
            
            # Draw Hatch Rectangle (Darker Blue/Grey to stand out)
            hx1 = hw_x
            hx2 = hw_x + hatch_w
            hz1 = hatch_z
            hz2 = hatch_z + hatch_h
            
            # Slightly offset Y+ to flicker-free draw on top of back panel?
            # Viewer is Y-. Back Panel is Y=d. Back of box is FARTHEST from viewer.
            # If we draw at d-eps, it will be "inside" the box / in front of the back panel.
            # Back Panel is drawn first.
            hy = d - 0.05 # Push slightly "in" towards front
            
            hatch_verts = [(hx1, hy, hz1), (hx2, hy, hz1), (hx2, hy, hz2), (hx1, hy, hz2)]
            # Color: Dark Grey/Blue
            poly_h = Poly3DCollection([hatch_verts], alpha=0.9, facecolor='#2c3e50',
                                    edgecolor='black', linewidth=1.5) # Black outline
            self.ax.add_collection3d(poly_h)

        # BOTTOM ACCESS PANEL VISUALIZATION
        if b_hatch_enabled and b_hatch_w > 0 and b_hatch_h > 0:
            # Dimensions are already in inches
            bh_w = b_hatch_w
            bh_h = b_hatch_h
            
            # X Calculation logic matches update_bottom_hatch_status
            rail_width = w - (2 * t)
            center_x_rel = rail_width * (b_hatch_x_pct / 100.0)
            center_x_abs = t + center_x_rel
            
            bh_x1 = center_x_abs - (bh_w / 2.0)
            bh_x2 = center_x_abs + (bh_w / 2.0)
            
            # Y Position: Centered in Depth (d)
            center_y = d / 2.0
            bh_y1 = center_y - (bh_h / 2.0)
            bh_y2 = center_y + (bh_h / 2.0)
            
            # Z Position: Slightly above 0 to be visible on top of bottom panel
            bh_z = 0.05 
            
            bh_verts = [(bh_x1, bh_y1, bh_z), (bh_x2, bh_y1, bh_z), (bh_x2, bh_y2, bh_z), (bh_x1, bh_y2, bh_z)]
            
            # Color: Matching Hatch Color with same style
            poly_bh = Poly3DCollection([bh_verts], alpha=0.9, facecolor='#2c3e50',
                                    edgecolor='black', linewidth=1.5)
            self.ax.add_collection3d(poly_bh)

        # Left panel (X=0 plane, YZ rectangle)
        left_verts = [(0, t, 0), (0, d-t, 0), (0, d-t, h), (0, t, h)]
        poly = Poly3DCollection([left_verts], alpha=0.7, facecolor=self.PANEL_COLORS['left'],
                                edgecolor='#333333', linewidth=0.5)
        self.ax.add_collection3d(poly)

        # Right panel (X=w plane, YZ rectangle)
        right_verts = [(w, t, 0), (w, d-t, 0), (w, d-t, h), (w, t, h)]
        poly = Poly3DCollection([right_verts], alpha=0.7, facecolor=self.PANEL_COLORS['right'],
                                edgecolor='#333333', linewidth=0.5)
        self.ax.add_collection3d(poly)

        # Top panel (Z=h plane, XY rectangle)
        top_verts = [(t, t, h), (w-t, t, h), (w-t, d-t, h), (t, d-t, h)]
        poly = Poly3DCollection([top_verts], alpha=0.7, facecolor=self.PANEL_COLORS['top'],
                                edgecolor='#333333', linewidth=0.5)
        self.ax.add_collection3d(poly)

        # Bottom panel (Z=0 plane, XY rectangle)
        bottom_verts = [(t, t, 0), (w-t, t, 0), (w-t, d-t, 0), (t, d-t, 0)]
        poly = Poly3DCollection([bottom_verts], alpha=0.7, facecolor=self.PANEL_COLORS['bottom'],
                                edgecolor='#333333', linewidth=0.5)
        self.ax.add_collection3d(poly)

        # Front panel (Y=0 plane, XZ rectangle) - FACING THE VIEWER - with optional window
        if has_window and window_w < w and window_h < h:
            # Window centered on front panel
            win_x = (w - window_w) / 2
            win_z = (h - window_h) / 2

            # Four strips around the window (at Y=0) - NO internal edges
            # Bottom strip
            bottom_strip = [(0, 0, 0), (w, 0, 0), (w, 0, win_z), (0, 0, win_z)]
            # Top strip
            top_strip = [(0, 0, win_z + window_h), (w, 0, win_z + window_h), (w, 0, h), (0, 0, h)]
            # Left strip
            left_strip = [(0, 0, win_z), (win_x, 0, win_z), (win_x, 0, win_z + window_h), (0, 0, win_z + window_h)]
            # Right strip
            right_strip = [(win_x + window_w, 0, win_z), (w, 0, win_z), (w, 0, win_z + window_h), (win_x + window_w, 0, win_z + window_h)]

            # Draw strips without edges (no internal lines)
            for strip in [bottom_strip, top_strip, left_strip, right_strip]:
                poly = Poly3DCollection([strip], alpha=0.7, facecolor=self.PANEL_COLORS['front'],
                                        edgecolor=self.PANEL_COLORS['front'], linewidth=0)
                self.ax.add_collection3d(poly)

            # Draw only the outer border of the front panel
            outer_border = [(0, 0, 0), (w, 0, 0), (w, 0, h), (0, 0, h), (0, 0, 0)]
            ox = [p[0] for p in outer_border]
            oy = [p[1] for p in outer_border]
            oz = [p[2] for p in outer_border]
            self.ax.plot(ox, oy, oz, color='#333333', linewidth=0.5)

            # Black window border
            border = [(win_x, 0, win_z), (win_x + window_w, 0, win_z),
                      (win_x + window_w, 0, win_z + window_h), (win_x, 0, win_z + window_h), (win_x, 0, win_z)]
            bx = [p[0] for p in border]
            by = [p[1] for p in border]
            bz = [p[2] for p in border]
            self.ax.plot(bx, by, bz, color='black', linewidth=2.5)
            
            # DEBUG: VISUALIZE CENTER
            # Green Center vertical line on Front Panel
            cx = w / 2.0
            cz = h / 2.0
            self.ax.plot([cx, cx], [0, 0], [0, h], color='#00ff00', linewidth=1.0, linestyle='--')
            
            # Red Dot at Window Center
            wcx = win_x + (window_w / 2.0)
            wcz = win_z + (window_h / 2.0)
            self.ax.scatter([wcx], [0], [wcz], color='red', s=20)
            
        else:
            # Solid front panel
            front_verts = [(0, 0, 0), (w, 0, 0), (w, 0, h), (0, 0, h)]
            poly = Poly3DCollection([front_verts], alpha=0.7, facecolor=self.PANEL_COLORS['front'],
                                    edgecolor='#333333', linewidth=0.5)
            self.ax.add_collection3d(poly)
            
            # Draw Center Line even if no window, for reference
            cx = w / 2.0
            self.ax.plot([cx, cx], [0, 0], [0, h], color='#00ff00', linewidth=1.0, linestyle='--')

        # Set equal aspect ratio
        max_dim = max(w, h, d)
        self.ax.set_xlim([0, max_dim * 1.1])
        self.ax.set_ylim([0, max_dim * 1.1])
        self.ax.set_zlim([0, max_dim * 1.1])

        # Clean up axes - remove all axis lines and ticks
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        self.ax.set_zticks([])
        self.ax.xaxis.pane.fill = False
        self.ax.yaxis.pane.fill = False
        self.ax.zaxis.pane.fill = False
        self.ax.xaxis.pane.set_edgecolor('none')
        self.ax.yaxis.pane.set_edgecolor('none')
        self.ax.zaxis.pane.set_edgecolor('none')
        # Hide the axis lines completely
        self.ax.xaxis.line.set_color('none')
        self.ax.yaxis.line.set_color('none')
        self.ax.zaxis.line.set_color('none')

        self.ax.view_init(elev=self.elev, azim=self.azim)
        self.canvas.draw_idle()

    def _make_panel_vertices(self, x, y, z, dx, dy, dz, plane):
        """Create vertices for a rectangular panel."""
        if plane == 'xy':  # Front/back panels
            return [(x, y, z), (x+dx, y, z), (x+dx, y+dy, z), (x, y+dy, z)]
        elif plane == 'yz':  # Left/right panels
            return [(x, y, z), (x, y+dy, z), (x, y+dy, z+dz), (x, y, z+dz)]
        elif plane == 'xz':  # Top/bottom panels
            return [(x, y, z), (x+dx, y, z), (x+dx, y, z+dz), (x, y, z+dz)]

class PillButton(tk.Canvas):
    """Oval pill-shaped button with hover effect."""
    def __init__(self, parent, width, height, color="#00be03", hover_color=None, fg="white", command=None, text="", font=("Lato", 14, "bold"), rim=None):
        tk.Canvas.__init__(self, parent, borderwidth=0, relief="flat", highlightthickness=0, bg=parent["bg"])
        self.command = command
        self.fg = fg
        self.rim = rim                  # a 2 pixel outline in this color, as the Sketch / Wood switch has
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

class ChoiceSwitch(tk.Canvas):
    """Two choices side by side in one pill, both always visible; the chosen one is
    filled. `variable` holds the chosen value."""

    def __init__(self, parent, variable, choices, width=190, height=28, font=("Lato", 12, "bold")):
        tk.Canvas.__init__(self, parent, width=width, height=height, borderwidth=0, relief="flat",
                           highlightthickness=0, bg=parent["bg"])
        self.variable = variable
        self.choices = choices          # [(value, label), (value, label)]
        self.w, self.h, self.font = width, height, font
        self.bind("<Button-1>", self._click)
        self.config(cursor="hand2")
        variable.trace_add('write', lambda *_: self.draw())
        self.draw()

    def _click(self, event):
        self.variable.set(self.choices[0 if event.x < self.w / 2 else 1][0])

    def draw(self):
        self.delete("all")
        w, h = self.w, self.h
        dark, light = "#333333", "#ffffff"
        chosen = self.variable.get()

        def pill(x0, x1, color):
            self.create_oval(x0, 0, x0 + h, h, fill=color, outline=color)
            self.create_oval(x1 - h, 0, x1, h, fill=color, outline=color)
            self.create_rectangle(x0 + h // 2, 0, x1 - h // 2, h, fill=color, outline=color)

        pill(0, w, dark)                        # the rim
        pill(2, w - 2, light)                   # the track
        for i, (value, label) in enumerate(self.choices):
            x0, x1 = (2, w / 2) if i == 0 else (w / 2, w - 2)
            if value == chosen:
                pill(x0, x1, dark)
            self.create_text((x0 + x1) / 2, h / 2, text=label, font=self.font,
                             fill=light if value == chosen else dark)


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
        
        # Bind Mousewheel (Mac Support)
        self.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1*(event.delta)), "units")

class BoxCreatorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("900x850") 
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
        for key, start in box_build.FORM_DEFAULTS.items():
            self.vars[key] = tk.BooleanVar(value=start) if isinstance(start, bool) else tk.StringVar(value=start)
        # The line under the bottom access panel's fields saying where the opening lands.
        self.bottom_hatch_status = tk.StringVar(value="")

        # Each measurement field and the in/mm switch beside it.
        self.unit_map = {
            'width': 'width_unit', 'height': 'height_unit', 'depth': 'depth_unit',
            'stock_thk': 'stock_unit', 'glue_gap': 'glue_gap_unit',
            'finger_width': 'finger_width_unit',
            'lid_fit_adjustment': 'lid_fit_unit', 'window_w': 'window_w_unit',
            'window_h': 'window_h_unit', 'hatch_raise': 'hatch_raise_unit',
            'lid_gap': 'lid_gap_unit',
            'bottom_hatch_w': 'bottom_hatch_w_unit', 'bottom_hatch_h': 'bottom_hatch_h_unit'
        }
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
        FONT_SECTION = ("Lato", 12, "bold") # Headers
        FONT_LABEL = ("Lato", 11)
        FONT_INPUT = ("Lato", 11)
        FONT_WARNING = FONT_LABEL          # CNC-21: was Futura 9
        FONT_BUTTON = ("Lato", 13, "bold")
        FONT_VERSION = ("Lato", 12)        # CNC-21: was 9
        FONT_HINT = ("Lato", 12)           # CNC-21: was 9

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

        # Divider
        tk.Frame(container, height=1, bg="#dddddd").pack(fill=tk.X, pady=(5, 15))

        # Main Layout: Left Control Panel | Right Preview Panel
        content = tk.Frame(container, bg=BG_COLOR)
        content.pack(fill=tk.BOTH, expand=True)

        # LEFT COLUMN (Scrollable)
        # We wrap it in a frame that has fixed width or relative width
        left_wrapper = tk.Frame(content, bg=BG_COLOR, width=420) 
        left_wrapper.pack(side="left", fill=tk.BOTH, expand=True, padx=(0, 20))
        left_wrapper.pack_propagate(False) # Force width respect
        
        self.left_scroll = ScrollableFrame(left_wrapper, bg=BG_COLOR)
        self.left_scroll.pack(fill=tk.BOTH, expand=True)
        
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
        tk.Label(dim_frame, text="Use calipers to measure exact thickness of stock, or joinery will not be tight",
                 font=FONT_WARNING, bg=BG_COLOR, fg=TEXT_PRIMARY).grid(row=4, column=0, columnspan=5, sticky="w", padx=(5,0), pady=(0, 8))

        # Router Bit, Glue Gap
        # M2 FIX: geometry is emitted nominal (CAM applies tool compensation), so this value
        # does not change any part's shape. Labelled "(reference)" and still written to
        # config.json for CAM setup, rather than implying it drives the output. CNC-13: it
        # does set the room a rear-hatch lid needs to be cut from the window's offcut.
        self.make_row_fixed_unit(dim_frame, 5, "Router Bit (reference)", self.vars['tool_primary'], "in")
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


        # === SECTION 4: OUTPUT ===
        self.make_section_header(left_col, "OUTPUT")
        
        out_frame = tk.Frame(left_col, bg=BG_COLOR)
        out_frame.pack(fill=tk.X, pady=(5, 10))

        tk.Label(out_frame, text="Output Folder", font=FONT_LABEL, bg=BG_COLOR, fg=TEXT_PRIMARY).pack(anchor="w")
        
        out_row = tk.Frame(out_frame, bg=BG_COLOR)
        out_row.pack(fill=tk.X)
        
        tk.Entry(out_row, textvariable=self.vars['out_folder'], font=FONT_INPUT,
                 bg=INPUT_BG, relief=tk.SOLID, bd=1, width=32).pack(side="left")
        
        tk.Button(out_row, text="Browse", command=self.browse_folder, font=("Lato", 10),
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
                       bg=BG_COLOR, font=("Lato", 10)).pack(side="left")
        # M2 FIX: Motor Pocket X input. The code already read self.vars['motor_x_val'] but no
        # widget ever set it, so the pocket always fell back to the ungrounded 0.4155*width.
        # Blank leaves the auto (centered) fallback. Replaces the never-read Cable Offset field.
        tk.Label(motor_frame, text="Motor X (mm, blank=auto):", bg=BG_COLOR, font=("Lato", 10)).pack(side="left", padx=(10,0))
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
                              font=FONT_LABEL, fg="#000000", padx=5, pady=2)
        status_lbl.grid(row=4, column=0, columnspan=4, sticky="w", pady=(5,0))
        
        # Update initially
        self.update_bottom_hatch_status()


        # Reset Button (Left side)
        reset_frame = tk.Frame(left_col, bg=BG_COLOR)
        reset_frame.pack(fill=tk.X, pady=(10, 0))
        PillButton(reset_frame, width=80, height=28, color="#e498c3", text="RESET",
                   command=self.reset_to_defaults, font=("Lato", 10)).pack(anchor="w")


        # --- RIGHT COLUMN (3D PREVIEW) ---
        right_col = tk.Frame(content, bg=BG_COLOR)
        right_col.pack(side="left", fill=tk.BOTH, expand=True, padx=(10,0))

        # Sketch (flat colored panels) or Wood (the parts as plywood, joints and all),
        # and beside it the button that opens the Wood view in a large window of its own.
        switch_row = tk.Frame(right_col, bg=BG_COLOR)
        switch_row.pack(pady=(0, 8))
        ChoiceSwitch(switch_row, self.vars['preview_mode'],
                     [("sketch", "Sketch"), ("wood", "Wood")]).pack(side="left")
        PillButton(switch_row, width=88, height=28, color="#ffffff", rim="#333333", fg="#333333",
                   text="Enlarge", command=self.open_wood_window,
                   font=("Lato", 12, "bold")).pack(side="left", padx=(10, 0))
        self.wood_window = None             # the large Wood view, while it is open

        # 3D Preview: both views share one place; the chosen one is on top.
        self.preview_holder = tk.Frame(right_col, bg=BG_COLOR, width=373, height=320)
        self.preview_holder.pack(pady=(0, 4))
        self.preview_3d = BoxPreview3D(self.preview_holder, width=373, height=320)
        self.preview_3d.grid(row=0, column=0)
        self.wood_view = None               # made the first time Wood is chosen
        self._wood_pending = False

        # Under the Wood view: why the picture is not the box in the form (a mistake in
        # a field, or a feature left out). Its height is kept so nothing below moves.
        note_holder = tk.Frame(right_col, bg=BG_COLOR, width=373, height=66)
        note_holder.pack()
        note_holder.pack_propagate(False)
        self.preview_note = tk.StringVar(value="")
        tk.Label(note_holder, textvariable=self.preview_note, font=FONT_LABEL, bg=BG_COLOR, fg="#a01515",
                 wraplength=373, justify="left", anchor="nw").pack(fill=tk.BOTH, expand=True)

        # Hint text for interaction
        tk.Label(right_col, text="Click and drag to rotate object", font=FONT_HINT, bg=BG_COLOR, fg=TEXT_HINT).pack(anchor="center", pady=(0, 8))

        # Generate Button
        PillButton(right_col, width=220, height=50, color="#00be03", text="GENERATE SVGs",
                   command=self.run_generation, font=("Lato", 15, "bold")).pack(pady=20)


        tk.Label(container, text=f"v{APP_VERSION}", font=FONT_VERSION, bg=BG_COLOR, fg=TEXT_HINT).place(relx=1.0, rely=1.0, anchor="se")

        # Live Updates
        self._setup_live_preview_updates()


    def make_section_header(self, parent, text):
        """Create a colored section header."""
        lbl = tk.Label(parent, text=text, font=("Lato", 12, "bold"), bg="#f0f0f0", fg="#49bcf6")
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


    def make_row_fixed_unit(self, parent, row, label, var, unit_text):
        """Row with fixed unit text."""
        bg = self.ui_colors['bg']
        fg = self.ui_colors['text']
        tk.Label(parent, text=label, font=self.ui_fonts['label'], bg=bg, fg=fg, width=15, anchor="w").grid(row=row, column=0, padx=5, pady=3)
        tk.Entry(parent, textvariable=var, font=self.ui_fonts['input'], bg="#ffffff", relief=tk.SOLID, bd=1, width=8).grid(row=row, column=1, padx=5)
        tk.Label(parent, text=unit_text, font=self.ui_fonts['label'], bg=bg, fg="#666666").grid(row=row, column=2, sticky="w")

    def _setup_live_preview_updates(self):
        """Bind variable changes to update the 3D preview."""
        def on_change(*args):
            if self.vars['preview_mode'].get() == "wood":
                return      # the Wood view follows the form through _schedule_wood
            try:
                # Helper to get inches
                def get_inches(val_var, unit_var):
                    try:
                        val = float(val_var.get())
                        if unit_var.get() == "mm":
                            return val / 25.4
                        return val
                    except:
                        return 0.0

                w = get_inches(self.vars['width'], self.vars['width_unit'])
                h = get_inches(self.vars['height'], self.vars['height_unit'])
                d = get_inches(self.vars['depth'], self.vars['depth_unit'])
                s = get_inches(self.vars['stock_thk'], self.vars['stock_unit'])
                
                win_w = get_inches(self.vars['window_w'], self.vars['window_w_unit'])
                win_h = get_inches(self.vars['window_h'], self.vars['window_h_unit'])
                
                if not self.vars['window_enabled'].get():
                    win_w = 0; win_h = 0
                
                # Retrieve Hatch Variables
                hatch_enabled = self.vars['hatch_enabled'].get()
                hatch_w_pct = 0.0
                hatch_h_pct = 0.0
                hatch_raise = 0.0
                
                if hatch_enabled:
                    try:
                        hatch_w_pct = float(self.vars['hatch_width_pct'].get())
                        hatch_h_pct = float(self.vars['hatch_height_pct'].get())
                        hatch_raise = get_inches(self.vars['hatch_raise'], self.vars['hatch_raise_unit'])
                    except:
                        pass

                # Bottom Access Panel
                b_hatch_enabled = self.vars['bottom_hatch_enabled'].get()
                b_hatch_w = get_inches(self.vars['bottom_hatch_w'], self.vars['bottom_hatch_w_unit'])
                b_hatch_h = BOTTOM_HATCH_HEIGHT_IN  # fixed since January v1.28
                b_hatch_x_pct = 0.0
                try:
                    b_hatch_x_pct = float(self.vars['bottom_hatch_x_pct'].get())
                except:
                    pass

                self.preview_3d.update_box(w, h, d, s, win_w, win_h, 
                                          hatch_enabled, hatch_w_pct, hatch_h_pct, hatch_raise,
                                          b_hatch_enabled, b_hatch_w, b_hatch_h, b_hatch_x_pct)
            except Exception as e:
                print(f"Preview Error: {e}")

        # Trace
        traces = ['width', 'height', 'depth', 'stock_thk', 'window_w', 'window_h', 
                  'width_unit', 'height_unit', 'depth_unit', 'stock_unit', 
                  'window_w_unit', 'window_h_unit', 'window_enabled',
                   'hatch_enabled', 'hatch_width_pct', 'hatch_height_pct', 'hatch_raise', 'hatch_raise_unit',
                  'bottom_hatch_enabled', 'bottom_hatch_w', 'bottom_hatch_h', 'bottom_hatch_x_pct']
        for t in traces:
            if t in self.vars:
                self.vars[t].trace_add('write', on_change)
        self._update_sketch = on_change

        # The Wood view is built from every field, so it follows them all.
        for key in box_build.FORM_DEFAULTS:
            if key != 'preview_mode':
                self.vars[key].trace_add('write', self._schedule_wood)
        self.vars['preview_mode'].trace_add('write', self._preview_mode_changed)
        # The graphics card takes most of a second to start, once: let the window appear first.
        self.after(20, self._show_preview_mode)
        
        # Bind for Bottom Access Panel Status Update
        self.vars['bottom_hatch_w'].trace_add('write', self.update_bottom_hatch_status)
        self.vars['bottom_hatch_x_pct'].trace_add('write', self.update_bottom_hatch_status)
        self.vars['width'].trace_add('write', self.update_bottom_hatch_status)
        self.vars['stock_thk'].trace_add('write', self.update_bottom_hatch_status)
        
    def _preview_mode_changed(self, *args):
        """Sketch or Wood was clicked: show it, and remember the choice at once (the
        other settings are remembered when Generate runs)."""
        self._show_preview_mode()
        try:
            data = json.loads(self.settings_file.read_text()) if self.settings_file.exists() else {}
            data['preview_mode'] = self.vars['preview_mode'].get()
            self.settings_file.write_text(json.dumps(data, indent=4))
        except (OSError, ValueError) as e:
            print(f"Failed to save the preview choice: {e}")

    def _show_preview_mode(self):
        """Put the chosen view on top and bring it up to date with the form."""
        if self.vars['preview_mode'].get() == "wood":
            if self.wood_view is None:
                try:
                    from wood_view import WoodView
                    self.wood_view = WoodView(self.preview_holder, width=373, height=320,
                                              face_tile=self.wood_photo)
                    self.wood_view.grid(row=0, column=0)
                except Exception as e:
                    # No graphics package, or a graphics card that will not draw off screen.
                    print(f"Wood view unavailable: {e!r}")
                    self.vars['preview_mode'].set("sketch")
                    self.preview_note.set(f"The Wood view is not available on this computer: {e}")
                    return
            self.wood_view.tkraise()
            self._update_wood()
        else:
            self.preview_3d.tkraise()
            if not self.preview_note.get().startswith("The Wood view is not available"):
                self.preview_note.set("")
            self._update_sketch()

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
            self.preview_note.set(f"The Wood view is not available on this computer: {e}")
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
        shown = self.vars['preview_mode'].get() == "wood" or self.wood_window is not None
        if not shown or self._wood_pending:
            return
        self._wood_pending = True
        self.after_idle(self._update_wood)

    def _update_wood(self):
        """Build the box in the form and draw it, in the preview when Wood is chosen there
        and in the large window when it is open. A mistake in the form keeps the last good
        box on screen and says why underneath; a feature that was left out is named there too."""
        self._wood_pending = False
        small = self.wood_view if self.vars['preview_mode'].get() == "wood" else None
        large = self.wood_window
        views = [v for v in (small, large.view if large is not None else None) if v is not None]
        if not views:
            return
        try:
            values = {key: var.get() for key, var in self.vars.items()}
            config, warnings = box_build.config_from_form(values)
            model = box_model.build_model(config)
            for view in views:
                view.show(model)
            # Say why a feature that is switched on is missing from the picture. The other
            # warnings wait for the result dialog, as they do with the sketch.
            note = "\n".join(w for w in warnings if " left out: " in w)
        except box_build.InputError as e:
            note = str(e)
        except Exception as e:
            import traceback
            traceback.print_exc()
            note = f"The Wood view could not draw this box: {e}"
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
            for key, start in box_build.FORM_DEFAULTS.items():
                self.vars[key].set(start)

        # CNC-09: the unit tracker must match the radios after a reload, or the next unit
        # click converts from the pre-reset unit (or not at all: 0.4 mm became 0.4 in).
        self._sync_last_units()

    def run_generation(self):
        """The Generate button: hand the form to the engine and show what it reports."""
        try:
            values = {key: var.get() for key, var in self.vars.items()}
            raw_out = values['out_folder'].strip()
            if not raw_out:
                raise box_build.InputError("Choose an Output Folder with Browse.")

            config, warnings = box_build.config_from_form(values)
            out_path = box_build.require_output_folder(raw_out)
            self.save_settings()   # remembered once the form has been read without error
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
