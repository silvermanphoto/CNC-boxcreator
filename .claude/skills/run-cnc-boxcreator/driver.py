#!/usr/bin/env python3
"""Drive the running JLS CNC Box Creator window from stdin, one command per line.

Run from the repo root, under a virtual X display on Linux:

    xvfb-run -a -s "-screen 0 1600x1200x24" venv/bin/python3 \
        .claude/skills/run-cnc-boxcreator/driver.py [--work DIR] < commands.txt

or interactively inside tmux (see SKILL.md). Each command prints one line that starts
with "ok" or "err"; end of input quits. The real window is built (BoxCreatorApp), so the
form, the Wood view on the graphics card (llvmpipe in a container), the Enlarge window
and the Generate button are the app's own code.

The driver never touches Joel's settings: the window's settings file is redirected to
<work>/settings.json (default work folder /tmp/boxcreator-run), and the output folder
starts as <work>/out. Message boxes are recorded instead of shown, since a real one
would block the event loop with nobody to press OK.

Commands
  wait                      until the Wood view exists and has drawn (first start ~1-3 s)
  fields                    every form field and its value
  get KEY | set KEY VALUE   read or set a field's variable (FORM_DEFAULTS key, or out_folder)
  type KEY TEXT             clear the field's Entry widget and type TEXT into it
  click LABEL               press and release a button by its label (GENERATE SVGs, Enlarge, RESET)
  generate [DIR]            set the output folder (made if missing) and click GENERATE SVGs
  dialogs                   the message boxes shown since the last 'dialogs'
  note                      the red note under the preview (form mistakes, features left out)
  scroll FRACTION           scroll the form to 0.0 (top) .. 1.0 (bottom)
  turn DX DY                drag across the small Wood view by DX, DY pixels
  zoom STEPS [X Y]          mouse wheel over the small Wood view (positive zooms in)
  reset-view                double-click the small Wood view
  ss PATH                   screenshot of the main window
  ss-large PATH             screenshot of the Enlarge window (click Enlarge first)
  wood PATH                 the small Wood view's own picture, 373 by 320
  eval EXPR | exec CODE     Python with `app`, `box_build`, `box_model` in scope
  sleep SECONDS             let the event loop run
  quit
"""

import argparse
import os
import queue
import shlex
import sys
import threading
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PLANS = REPO / "CNC Plans"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/tmp/boxcreator-run",
                    help="folder for the redirected settings file and the default output")
    args = ap.parse_args()
    work = Path(args.work).resolve()
    (work / "out").mkdir(parents=True, exist_ok=True)

    os.chdir(PLANS)
    sys.path.insert(0, str(PLANS))
    import box_build
    import box_model
    import box_window
    from PIL import Image, ImageGrab

    # --- keep the app off the real settings file -----------------------------------
    real_load = box_window.BoxCreatorApp.load_settings

    def load_settings(self):
        self.settings_file = work / "settings.json"
        real_load(self)
    box_window.BoxCreatorApp.load_settings = load_settings

    # --- record message boxes instead of blocking on them --------------------------
    dialogs = []

    def recorder(kind):
        def show(title=None, message=None, **_):
            dialogs.append((kind, title, message))
            return "ok"
        return show
    for kind in ("showinfo", "showwarning", "showerror"):
        setattr(box_window.messagebox, kind, recorder(kind))

    app = box_window.BoxCreatorApp()
    if not (work / "settings.json").exists():
        app.vars["out_folder"].set(str(work / "out"))
    app.update()

    # --- helpers --------------------------------------------------------------------
    def settle(seconds=0.3):
        end = time.time() + seconds
        while time.time() < end:
            app.update()
            time.sleep(0.02)

    def walk(w):
        yield w
        for c in w.winfo_children():
            yield from walk(c)

    def button(label):
        want = label.strip().lower()
        for w in walk(app):
            if getattr(w, "text_val", "").strip().lower() == want and hasattr(w, "command"):
                return w
        raise KeyError(f"no button labelled {label!r}")

    def entry_for(key):
        name = str(app.vars[key])
        for w in walk(app):
            if w.winfo_class() == "Entry" and str(w.cget("textvariable")) == name:
                return w
        raise KeyError(f"no Entry for {key!r} (a switch or a menu? use set)")

    def click(label):
        b = button(label)
        app.update()
        x, y = b.winfo_reqwidth() // 2, b.winfo_reqheight() // 2
        b.event_generate("<Enter>", x=x, y=y)
        b.event_generate("<ButtonPress-1>", x=x, y=y)
        b.event_generate("<ButtonRelease-1>", x=x, y=y)
        settle()

    def grab(window, path):
        window.update()
        window.lift()
        settle(0.4)
        x, y = window.winfo_rootx(), window.winfo_rooty()
        w, h = window.winfo_width(), window.winfo_height()
        kw = {"xdisplay": os.environ["DISPLAY"]} if sys.platform.startswith("linux") else {}
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h), **kw)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        img.save(path)
        return f"{w}x{h} -> {path}"

    def small_view():
        if app.wood_view is None:
            raise RuntimeError("the Wood view is not up yet: run 'wait' (or see 'note')")
        return app.wood_view

    def run(line):
        parts = shlex.split(line)
        cmd, rest = parts[0], parts[1:]
        if cmd == "wait":
            end = time.time() + 30
            while time.time() < end:
                app.update()
                v = app.wood_view
                if v is not None and v.renderer.model is not None and v._pending is None:
                    return f"Wood view drawn on {v.renderer.graphics}"
                if app.preview_note.get().startswith("The picture of the box is not available"):
                    raise RuntimeError(app.preview_note.get())
                time.sleep(0.05)
            raise TimeoutError("Wood view did not draw within 30 s")
        if cmd == "fields":
            return "\n".join(f"  {k} = {v.get()!r}" for k, v in sorted(app.vars.items()))
        if cmd == "get":
            return repr(app.vars[rest[0]].get())
        if cmd == "set":
            var, value = app.vars[rest[0]], " ".join(rest[1:])
            var.set(value.lower() in ("1", "true", "yes", "on") if isinstance(var.get(), bool) else value)
            settle()
            return f"{rest[0]} = {var.get()!r}"
        if cmd == "type":
            e = entry_for(rest[0])
            e.focus_force()
            e.delete(0, "end")
            e.insert(0, " ".join(rest[1:]))
            settle()
            return f"{rest[0]} = {app.vars[rest[0]].get()!r}"
        if cmd == "click":
            click(" ".join(rest))
            return "clicked"
        if cmd == "generate":
            if rest:
                Path(rest[0]).mkdir(parents=True, exist_ok=True)
                app.vars["out_folder"].set(str(Path(rest[0]).resolve()))
            before = len(dialogs)
            click("GENERATE SVGs")
            new = dialogs[before:]
            return "\n".join(f"  [{k}] {t}\n" + "\n".join("    " + s for s in str(m).splitlines())
                             for k, t, m in new) or "no dialog"
        if cmd == "dialogs":
            out = "\n".join(f"  [{k}] {t}: {m}" for k, t, m in dialogs) or "none"
            dialogs.clear()
            return out
        if cmd == "note":
            return repr(app.preview_note.get())
        if cmd == "scroll":
            app.left_scroll.canvas.yview_moveto(float(rest[0]))
            settle()
            return "scrolled"
        if cmd == "turn":
            lbl = small_view().label
            dx, dy = int(rest[0]), int(rest[1])
            x0, y0, n = 186, 160, 10
            lbl.event_generate("<Button-1>", x=x0, y=y0)
            for i in range(1, n + 1):
                lbl.event_generate("<B1-Motion>", x=x0 + dx * i // n, y=y0 + dy * i // n)
                app.update()
            settle()
            return "turned"
        if cmd == "zoom":
            lbl = small_view().label
            steps = float(rest[0])
            x, y = (int(rest[1]), int(rest[2])) if len(rest) >= 3 else (186, 160)
            lbl.event_generate("<MouseWheel>", x=x, y=y, delta=int(steps * 120))
            settle()
            return f"zoom {small_view().zoom:.2f}"
        if cmd == "reset-view":
            small_view().label.event_generate("<Double-Button-1>", x=186, y=160)
            settle()
            return "reset"
        if cmd == "ss":
            return grab(app, rest[0])
        if cmd == "ss-large":
            if app.wood_window is None:
                raise RuntimeError("no Enlarge window: 'click Enlarge' first")
            settle(1.0)   # its first frame waits for the window to settle (40 ms) and a GPU start
            return grab(app.wood_window, rest[0])
        if cmd == "wood":
            v = small_view()
            r = v.renderer
            img = r.render(v.rotation, scale=2, zoom=v.zoom, shift=v.shift)
            img = img if isinstance(img, Image.Image) else Image.fromarray(img)
            img.save(rest[0])
            return f"{img.size[0]}x{img.size[1]} -> {rest[0]}"
        if cmd == "eval":
            return repr(eval(line.split(None, 1)[1], scope))
        if cmd == "exec":
            exec(line.split(None, 1)[1], scope)
            return "done"
        if cmd == "sleep":
            settle(float(rest[0]))
            return "slept"
        if cmd == "quit":
            raise SystemExit
        raise ValueError(f"unknown command {cmd!r}")

    scope = {"app": app, "box_build": box_build, "box_model": box_model}

    # stdin is read on a thread; every command runs on Tk's own thread.
    lines = queue.Queue()

    def reader():
        for raw in sys.stdin:
            lines.put(raw)
        lines.put(None)
    threading.Thread(target=reader, daemon=True).start()

    print(f"ready: {box_build.APP_NAME} v{box_build.APP_VERSION}, work folder {work}", flush=True)
    while True:
        try:
            raw = lines.get(timeout=0.02)
        except queue.Empty:
            app.update()
            continue
        if raw is None:
            break
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            print(f"ok {line.split()[0]}: {run(line)}", flush=True)
        except SystemExit:
            break
        except Exception as e:
            print(f"err {line.split()[0]}: {e!r}", flush=True)
            traceback.print_exc(limit=3)
            sys.stderr.flush()
    try:
        if app.wood_window is not None:
            app.close_wood_window()
        app.destroy()
    except Exception:
        pass
    print("bye", flush=True)


if __name__ == "__main__":
    main()
