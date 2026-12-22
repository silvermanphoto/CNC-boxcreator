"""The controls the window is built from: measurement fields, choices, switches, buttons,
info dots, and the two kinds of working drawing (the joint layout and the table styles).
Each is a Tk canvas drawn with lines and shapes, so it is sharp on a Retina screen, where
Tk 8.6 cannot show a sharp picture. They all take the keyboard: Tab reaches them, Space or
Return works them. Nothing here knows about boxes or tables."""

import tkinter as tk
from tkinter import font as tkfont

# Joel's palette for his apps (create-an-app skill): warm and light, terracotta for the accent.
GROUND = "#f3f1ec"          # the window and the picture's background (wood_view.BACKGROUND)
FIELD = "#ffffff"           # white means: type here
LINE = "#c9c3b8"            # the edge of a field or an outlined button
RULE = "#dcd7cd"            # between two sections
UNIT = "#ebe6dc"            # the unit's end of a field
UNIT_OVER = "#ddd5c6"
TEXT = "#1f1e1c"
MUTED = "#5f5e59"           # 5.8 to 1 on the ground; nothing is written paler
ACCENT = "#b4543a"          # white type on it reads at 4.9 to 1
ACCENT_OVER = "#9c4630"
FOCUS = "#d97757"
ERROR = "#a01515"
ERROR_FILL = "#fdf1ee"
WARNING = "#7d4308"
BIRCH = "#ead2a4"
BIRCH_EDGE = "#5d4524"

BODY = 15                   # points. Joel's rule: about 15 on a desktop app, never under 14
FIELD_H = 30
ROW_H = 34


def font(size=BODY, weight="normal"):
    return ("Lato", size, weight)


def heading_font(size=22):
    """Cormorant Garamond, the headings of his apps, where it is installed; else Lato."""
    families = set(tkfont.families())
    if "Cormorant Garamond" in families:
        return ("Cormorant Garamond", size, "bold")
    return ("Lato", round(size * 0.8), "bold")


def text_width(text, face):
    return tkfont.Font(font=face).measure(text)


def rounded(canvas, x0, y0, x1, y1, r, **look):
    """A rectangle with round corners, as one smoothed polygon."""
    pts = []
    for x, y, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x1, y1, -1, -1), (x0, y1, 1, -1)):
        before, after = (x, y + dy * r), (x + dx * r, y)
        if dx * dy < 0:
            before, after = after, before
        # A point given twice holds the curve to the straight edge there.
        pts += [*before, *before, x, y, *after, *after]
    return canvas.create_polygon(pts, smooth=True, **look)


class Control(tk.Canvas):
    """A canvas with no border of its own that redraws when it is pointed at or focused."""

    def __init__(self, parent, width, height, takefocus=1):
        super().__init__(parent, width=width, height=height, bd=0, highlightthickness=0,
                         bg=parent["bg"], takefocus=takefocus)
        self.w, self.h = width, height
        self.over = self.focused = False
        for event, name, value in (("<Enter>", "over", True), ("<Leave>", "over", False),
                                   ("<FocusIn>", "focused", True), ("<FocusOut>", "focused", False)):
            self.bind(event, lambda e, n=name, v=value: self._state(n, v))

    def _state(self, name, value):
        setattr(self, name, value)
        self.draw()

    def draw(self):
        raise NotImplementedError


class Button(Control):
    """kind "filled" for the window's one main action, "outlined" for the rest, "plain" for a quiet one."""

    def __init__(self, parent, text, command, kind="outlined", height=34, pad=16, size=BODY, width=None):
        self.text, self.command, self.kind = text, command, kind
        self.face = font(size, "bold")
        super().__init__(parent, width or text_width(text, self.face) + 2 * pad, height)
        self.held = False
        self.bind("<ButtonPress-1>", lambda e: self._state("held", True))
        self.bind("<ButtonRelease-1>", self._release)
        for key in ("<space>", "<Return>"):
            self.bind(key, lambda e: self.command())
        self.draw()

    def set_text(self, text):
        self.text = text
        self.draw()

    def _release(self, event):
        held, self.held = self.held, False
        self.draw()
        if held and 0 <= event.x < self.w and 0 <= event.y < self.h:
            self.command()

    def draw(self):
        self.delete("all")
        lit = self.over or self.held
        if self.kind == "filled":
            fill, edge, ink = ACCENT_OVER if lit else ACCENT, ACCENT_OVER if lit else ACCENT, "#ffffff"
        elif self.kind == "outlined":
            fill, edge, ink = UNIT if lit else FIELD, LINE, TEXT
        else:
            fill, edge, ink = UNIT if lit else self["bg"], UNIT if lit else self["bg"], TEXT
        if self.focused:
            edge = TEXT if self.kind == "filled" else FOCUS
        rounded(self, 1, 1, self.w - 1, self.h - 1, 6, fill=fill, outline=edge, width=2 if self.focused else 1)
        self.create_text(self.w / 2, self.h / 2, text=self.text, font=self.face, fill=ink)


class Choice(Control):
    """Two to four choices side by side, the chosen one filled. `names` maps value to label."""

    def __init__(self, parent, variable, names, command=None, height=32, pad=14, width=None, quiet=False):
        self.variable, self.names, self.command, self.quiet = variable, dict(names), command, quiet
        self.face = font(BODY, "bold")
        needs = [text_width(t, self.face) + 2 * pad for t in self.names.values()]
        if width:
            spare = (width - sum(needs)) / len(needs)
            needs = [n + spare for n in needs]
        self.edges = [0.0]
        for n in needs:
            self.edges.append(self.edges[-1] + n)
        super().__init__(parent, int(round(self.edges[-1])), height)
        self.bind("<Button-1>", self._click)
        self.bind("<Left>", lambda e: self._step(-1))
        self.bind("<Right>", lambda e: self._step(1))
        self.bind("<space>", lambda e: self._step(1))
        self._trace = variable.trace_add("write", lambda *_: self.draw())
        self.draw()

    def destroy(self):
        self.variable.trace_remove("write", self._trace)
        super().destroy()

    def choose(self, value):
        """Always reports: choosing a view again returns the picture to it."""
        self.variable.set(value)
        if self.command:
            self.command()

    def _click(self, event):
        for value, a, b in zip(self.names, self.edges, self.edges[1:]):
            if a <= event.x < b:
                self.choose(value)

    def _step(self, by):
        values = list(self.names)
        at = values.index(self.variable.get()) if self.variable.get() in values else -by
        self.choose(values[(at + by) % len(values)])

    def draw(self):
        self.delete("all")
        w, h = self.w, self.h
        if not self.quiet:
            rounded(self, 1, 1, w - 1, h - 1, 6, fill=FIELD, outline=FOCUS if self.focused else LINE,
                    width=2 if self.focused else 1)
        for (value, text), a, b in zip(self.names.items(), self.edges, self.edges[1:]):
            on = value == self.variable.get()
            if on and self.quiet:
                self.create_line(a + 12, h - 3, b - 12, h - 3, fill=ACCENT, width=2)
            elif on:
                rounded(self, round(a) + 3, 3, round(b) - 3, h - 3, 5, fill=ACCENT, outline=ACCENT)
            self.create_text((a + b) / 2, h / 2, text=text, font=self.face,
                             fill="#ffffff" if on and not self.quiet else TEXT if on else MUTED if self.quiet else TEXT)
        if self.quiet and self.focused:
            rounded(self, 1, 1, w - 1, h - 1, 6, fill="", outline=FOCUS, width=2)


class Switch(Control):
    """An option that is on or off: a sliding switch and its name, all of it clickable."""

    def __init__(self, parent, text, variable, command=None):
        self.text, self.variable, self.command = text, variable, command
        self.face = font(BODY, "bold")
        super().__init__(parent, 50 + text_width(text, self.face) + 4, FIELD_H)
        self.bind("<Button-1>", self._flip)
        self.bind("<space>", self._flip)
        self._trace = variable.trace_add("write", lambda *_: self.draw())
        self.draw()

    def destroy(self):
        self.variable.trace_remove("write", self._trace)
        super().destroy()

    def _flip(self, _event=None):
        self.variable.set(not self.variable.get())
        if self.command:
            self.command()

    def draw(self):
        self.delete("all")
        on, y = bool(self.variable.get()), self.h / 2
        fill = (ACCENT_OVER if self.over else ACCENT) if on else (UNIT_OVER if self.over else FIELD)
        edge = FOCUS if self.focused else fill if on else MUTED
        rounded(self, 2, y - 10, 40, y + 10, 10, fill=fill, outline=edge, width=2 if self.focused else 1)
        x = 30 if on else 12
        self.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#ffffff" if on else MUTED, outline="")
        self.create_text(50, y, anchor="w", text=self.text, font=self.face, fill=TEXT)


class Measure(Control):
    """A number and its unit in one bordered field. The unit's end is tinted; where the
    unit can change, a click or Space on it calls `toggle`, which converts the number."""

    UNIT_W = 50

    def __init__(self, parent, variable, unit="", unit_variable=None, toggle=None, blank="", width=148):
        self.variable, self.unit_text, self.unit_variable, self.toggle = variable, unit, unit_variable, toggle
        self.blank, self.bad, self.unit_over, self.changed = blank, False, False, None
        self.tip = Tip(self)
        super().__init__(parent, width, FIELD_H, takefocus=1 if toggle else 0)
        ends = self.UNIT_W if (unit or unit_variable) else 0
        self.split = width - ends
        self.entry = tk.Entry(self, textvariable=variable, font=font(BODY + 1), justify="right", bd=0, relief="flat",
                              highlightthickness=0, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                              selectbackground="#f0d3c7", selectforeground=TEXT)
        self.create_window(8, FIELD_H / 2, anchor="w", window=self.entry, width=self.split - 16, height=FIELD_H - 8,
                           tags="entry")
        self.entry.bind("<FocusIn>", self._entered)
        self.entry.bind("<FocusOut>", lambda e: self.draw())
        self.bind("<Motion>", lambda e: self._point(e.x >= self.split))
        self.bind("<Leave>", lambda e: self._point(False))
        self.bind("<Button-1>", self._click)
        if toggle:
            self.bind("<space>", self._switch_unit)
        self._traces = [(v, v.trace_add("write", lambda *_: self.draw())) for v in (variable, unit_variable) if v]
        self.draw()

    def destroy(self):
        for variable, trace in self._traces:
            variable.trace_remove("write", trace)
        self._traces = []
        if self.changed is not None:
            self.after_cancel(self.changed)
        self.tip.hide()
        super().destroy()

    def _entered(self, _event):
        self.entry.select_range(0, "end")       # a new number replaces the old one
        self.draw()

    def _point(self, over):
        if over != self.unit_over:
            self.unit_over = over
            self.draw()
            if over and self.toggle:
                other = "millimeters" if self.unit_variable.get() == "in" else "inches"
                self.tip.show(f"Show in {other}", self.split + self.UNIT_W / 2)
            else:
                self.tip.hide()

    def _switch_unit(self, _event=None):
        """Convert, and mark the number and its new unit together for a moment, so the
        next number is not typed in the old unit."""
        self.tip.hide()
        self.toggle()
        if self.changed is not None:
            self.after_cancel(self.changed)
        self.changed = self.after(900, self._settle)
        self.draw()

    def _settle(self):
        self.changed = None
        self.draw()

    def _click(self, event):
        if event.x >= self.split and self.toggle:
            self._switch_unit()
        else:
            self.entry.focus_set()

    def mark(self, bad):
        if bad != self.bad:
            self.bad = bad
            self.draw()

    def draw(self):
        self.delete("look")
        w, h, s = self.w, self.h, self.split
        typing = self.focus_get() is self.entry if self.winfo_exists() else False
        fill = ERROR_FILL if self.bad else FIELD
        edge, thick = (ERROR, 2) if self.bad else (ACCENT, 2) if self.changed else (FOCUS, 2) if typing else (LINE, 1)
        self.entry.configure(bg=fill)
        rounded(self, 1, 1, w - 1, h - 1, 6, fill=fill, outline="", tags="look")
        if s < w:
            tint = UNIT_OVER if self.toggle and self.unit_over else UNIT
            rounded(self, s, 1, w - 1, h - 1, 6, fill=tint, outline="", tags="look")
            self.create_rectangle(s, 1, s + 8, h - 1, fill=tint, outline="", tags="look")
            unit = self.unit_variable.get() if self.unit_variable else self.unit_text
            self.create_text((s + w) / 2, h / 2, text=unit, tags="look", fill=ACCENT_OVER if self.toggle else TEXT,
                             font=font(BODY, "bold" if self.toggle else "normal"))
        rounded(self, 1, 1, w - 1, h - 1, 6, fill="", outline=edge, width=thick, tags="look")
        if self.focused and self.toggle:
            rounded(self, s, 2, w - 2, h - 2, 5, fill="", outline=FOCUS, width=2, tags="look")
        # What a blank field stands for, until it is typed in. The entry steps aside for
        # it but stays on screen: Tab passes over a hidden one.
        if self.blank and not typing and not self.variable.get().strip():
            self.itemconfigure("entry", width=8)
            self.create_text(s - 10, h / 2, anchor="e", text=self.blank, font=font(BODY + 1), fill=MUTED, tags="look")
        else:
            self.itemconfigure("entry", width=s - 16)


class PathField(Control):
    """A folder's path in a bordered field. Not being typed in, it shows the path's end,
    which is the part that tells two folders apart."""

    def __init__(self, parent, variable, width=460):
        super().__init__(parent, width, 34, takefocus=0)
        self.entry = tk.Entry(self, textvariable=variable, font=font(), bd=0, relief="flat", highlightthickness=0,
                              bg=FIELD, fg=TEXT, insertbackground=TEXT, selectbackground="#f0d3c7", selectforeground=TEXT)
        self.create_window(10, 17, anchor="w", window=self.entry, width=width - 20, height=24, tags="entry")
        self.entry.bind("<FocusIn>", lambda e: self.draw())
        self.entry.bind("<FocusOut>", lambda e: (self.draw(), self.show_end()))
        self.bind("<Configure>", self._resized)
        self.draw()

    def _resized(self, event):
        self.w = event.width
        self.itemconfigure("entry", width=max(20, event.width - 20))
        self.draw()
        self.after_idle(self.show_end)

    def show_end(self):
        self.entry.xview_moveto(1.0)

    def draw(self):
        self.delete("look")
        typing = self.focus_get() is self.entry
        rounded(self, 1, 1, self.w - 1, self.h - 1, 6, fill=FIELD, outline=FOCUS if typing else LINE,
                width=2 if typing else 1, tags="look")


class InfoDot(Control):
    """A small i beside a label. What the control does shows while the dot is pointed at or
    has the keyboard; a click pins it open, Escape or a click elsewhere closes it."""

    SHOWN = None            # the one dot whose note is open

    def __init__(self, parent, text):
        super().__init__(parent, 22, FIELD_H)
        self.text, self.note, self.pinned = text, None, False
        self.bind("<Button-1>", self._pin)
        self.bind("<space>", self._pin)
        self.bind("<Escape>", lambda e: self.close())
        self.draw()

    def _state(self, name, value):
        super()._state(name, value)
        if self.over or self.focused or self.pinned:
            self.open()
        else:
            self.close()

    def _pin(self, _event=None):
        self.pinned = not self.pinned
        self.open() if self.pinned else self.close()
        return "break"

    def open(self):
        if self.note is not None:
            return
        if InfoDot.SHOWN is not None:
            InfoDot.SHOWN.close()
        InfoDot.SHOWN = self
        window = self.winfo_toplevel()
        self.note = tk.Frame(window, bg=TEXT, padx=1, pady=1)
        tk.Label(self.note, text=self.text, font=font(), bg=FIELD, fg=TEXT, justify="left", wraplength=300,
                 padx=14, pady=11).pack()
        self.note.update_idletasks()
        w, h = self.note.winfo_reqwidth(), self.note.winfo_reqheight()
        x = self.winfo_rootx() - window.winfo_rootx()
        y = self.winfo_rooty() - window.winfo_rooty()
        # Under the dot, or over it where there is no room; never past the window's edge.
        top = y + FIELD_H if y + FIELD_H + h < window.winfo_height() - 8 else y - h
        self.note.place(x=max(8, min(x - 12, window.winfo_width() - w - 8)), y=max(8, top))
        self.note.lift()
        window.bind("<Button-1>", self._elsewhere, add="+")

    def _elsewhere(self, event):
        if self.note is not None and event.widget is not self:
            self.close()

    def close(self):
        self.pinned = False
        if self.note is not None:
            self.note.destroy()
            self.note = None
        if InfoDot.SHOWN is self:
            InfoDot.SHOWN = None

    def destroy(self):
        self.close()
        super().destroy()

    def draw(self):
        self.delete("all")
        lit = self.over or self.focused or self.pinned
        y = self.h / 2
        self.create_oval(3, y - 8, 19, y + 8, outline=ACCENT if lit else MUTED, width=2 if self.focused else 1,
                         fill=ACCENT if lit else self["bg"])
        self.create_text(11, y, text="i", font=font(14, "bold"), fill="#ffffff" if lit else MUTED)


class Tip:
    """A short word beside a control while it is pointed at, such as "Show in inches"."""

    def __init__(self, control):
        self.control, self.label = control, None

    def show(self, text, x):
        if self.label is None:
            window = self.control.winfo_toplevel()
            self.label = tk.Label(window, text=text, font=font(), bg=TEXT, fg="#ffffff", padx=9, pady=4)
            left = self.control.winfo_rootx() - window.winfo_rootx() + x - self.label.winfo_reqwidth() / 2
            self.label.place(x=max(8, min(left, window.winfo_width() - self.label.winfo_reqwidth() - 8)),
                             y=self.control.winfo_rooty() - window.winfo_rooty() + FIELD_H + 3)
            self.label.lift()

    def hide(self):
        if self.label is not None:
            self.label.destroy()
            self.label = None


class JointDrawing(tk.Canvas):
    """The finger joint seen square on: one edge of a rail across the full depth, its
    fingers up, with the count and spacing the generator will cut. Its width is to
    proportion; its height is only a sketch. After Codex's specification."""

    W, H = 290, 88
    MOST = 81               # more cells than this and a run of nine is drawn instead

    def __init__(self, parent):
        super().__init__(parent, width=self.W, height=self.H, bd=0, highlightthickness=0, bg=parent["bg"])

    def show(self, layout):
        """`layout` is a form_state.JointLayout, or None while the form cannot be read."""
        self.delete("all")
        if layout is None:
            return
        left, right, tip, socket, foot = 1, self.W - 1, 5, 30, 42
        if layout.cells < 3:
            self.create_rectangle(left, socket - 8, right, foot, fill=BIRCH, outline=BIRCH_EDGE)
            self._words("Butt joint", "", "No fingers at this depth")
            return
        detail = layout.cells > self.MOST
        cells = 9 if detail else layout.cells
        cell = (right - left) / cells
        ease = layout.gap_share * cell / 2.0
        pts = [left, foot]
        for k in range(0, cells, 2):
            a = left + k * cell + (ease if k else 0.0)
            b = left + (k + 1) * cell - (ease if k < cells - 1 else 0.0)
            pts += [a, socket, a, tip, b, tip, b, socket]
        pts += [right, foot]
        self.create_polygon(pts, fill=BIRCH, outline=BIRCH_EDGE, width=1.25 if cells <= 31 else 1)
        if detail:          # ends left open: the joint runs on past both
            for x in (left, right):
                self.create_line(x, tip - 2, x, foot + 2, fill=self["bg"], width=3)
        if layout.bit_too_wide:
            k = cells // 2 if (cells // 2) % 2 else cells // 2 - 1      # the socket nearest the middle
            a, b = left + k * cell - ease, left + (k + 1) * cell + ease
            self.create_line(a, tip, a, socket, b, socket, b, tip, fill=ERROR, width=2)
        self._words(f"{layout.cells} divisions", f"{layout.spacing} spacing",
                    "Router bit too wide" if layout.bit_too_wide else "Detail of nine divisions" if detail else "",
                    ERROR if layout.bit_too_wide else MUTED)

    def _words(self, first, right, second, ink=MUTED):
        self.create_text(0, 59, anchor="w", text=first, font=font(BODY, "bold"), fill=TEXT)
        self.create_text(self.W - 1, 59, anchor="e", text=right, font=font(), fill=TEXT)
        self.create_text(0, 79, anchor="w", text=second, font=font(), fill=ink)


# The four table styles as small drawings, 64 by 44: each a list of (points, tone), the
# farthest piece first. Tones: "top", "front" and "far" (wood turned from the light).
_TONES = {"top": "#ecd6b3", "front": "#cfa978", "far": "#a67c50"}
_TABLES = {
    "four_leg": [
        ((19, 9, 23, 9, 23, 34, 19, 34), "far"), ((53, 9, 57, 9, 57, 34, 53, 34), "far"),
        ((45, 14, 56, 9, 56, 15, 45, 20), "far"), ((9, 14, 45, 14, 45, 20, 9, 20), "front"),
        ((7, 14, 12, 14, 12, 41, 7, 41), "front"), ((41, 14, 46, 14, 46, 41, 41, 41), "front"),
        ((3, 11, 49, 11, 49, 14, 3, 14), "front"), ((49, 11, 61, 5, 61, 8, 49, 14), "far"),
        ((3, 11, 15, 5, 61, 5, 49, 11), "top")],
    "a_frame": [
        ((42, 10, 50, 10, 58, 35, 53, 35, 51, 29, 41, 29, 39, 35, 34, 35), "far"),
        ((23, 26, 45, 21, 45, 25, 23, 30), "far"),
        ((13, 14, 25, 14, 34, 41, 28, 41, 26, 35, 12, 35, 10, 41, 4, 41), "front"),
        ((16, 18, 22, 18, 25, 29, 13, 29), "ground"),
        ((3, 11, 35, 11, 35, 14, 3, 14), "front"), ((35, 11, 61, 5, 61, 8, 35, 14), "far"),
        ((3, 11, 29, 5, 61, 5, 35, 11), "top")],
    "waterfall": [
        ((14, 13, 58, 13, 58, 19, 14, 19), "far"),
        ((49, 13, 61, 7, 61, 31, 49, 37), "far"),
        ((3, 13, 6, 13, 6, 37, 3, 37), "front"), ((6, 16, 15, 16, 15, 32, 6, 37), "far"),
        ((46, 13, 49, 13, 49, 37, 46, 37), "front"), ((3, 13, 49, 13, 49, 16, 3, 16), "front"),
        ((3, 13, 15, 7, 61, 7, 49, 13), "top")],
    "pedestal": [
        ((27, 13, 39, 11, 52, 34, 46, 36, 41, 31, 25, 35, 20, 39, 14, 41), "far"),
        ((25, 11, 37, 13, 50, 41, 44, 40, 39, 35, 23, 31, 18, 35, 12, 34), "front")],
}


class StyleRow(Control):
    """One table style: its drawing and its name, the whole row clickable."""

    HEIGHT = 56

    def __init__(self, parent, width, variable, value, name, command):
        self.variable, self.value, self.name, self.command = variable, value, name, command
        super().__init__(parent, width, self.HEIGHT)
        self.bind("<Button-1>", self._choose)
        self.bind("<space>", self._choose)
        self._trace = variable.trace_add("write", lambda *_: self.draw())
        self.draw()

    def destroy(self):
        self.variable.trace_remove("write", self._trace)
        super().destroy()

    def _choose(self, _event=None):
        self.variable.set(self.value)
        self.command()

    def draw(self):
        self.delete("all")
        on = self.variable.get() == self.value
        ground = "#f0dfd4" if on else UNIT if self.over else self["bg"]
        rounded(self, 1, 1, self.w - 1, self.h - 1, 6, fill=ground, outline=FOCUS if self.focused else ground,
                width=2 if self.focused else 1)
        if on:
            self.create_rectangle(1, 8, 4, self.h - 8, fill=ACCENT, outline="")
        x, y = 14, (self.h - 46) / 2
        for points, tone in _TABLES[self.value]:
            moved = [p + (y if i % 2 else x) for i, p in enumerate(points)]
            self.create_polygon(moved, fill=_TONES.get(tone, ground), outline=BIRCH_EDGE, width=1)
        if self.value == "pedestal":        # its top is round, so it is drawn here
            self.create_line(x + 31, y + 14, x + 31, y + 32, fill=BIRCH_EDGE)
            self.create_oval(x + 16, y + 7, x + 48, y + 16, fill=_TONES["front"], outline=BIRCH_EDGE)
            self.create_oval(x + 16, y + 4, x + 48, y + 13, fill=_TONES["top"], outline=BIRCH_EDGE)
        self.create_text(x + 76, self.h / 2, anchor="w", text=self.name, font=font(BODY, "bold" if on else "normal"),
                         fill=TEXT)
