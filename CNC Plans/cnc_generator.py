#!/usr/bin/env python3
"""JLS CNC Box Creator: start here.

Run:   cd "CNC Plans" && ../venv/bin/python3 cnc_generator.py
Test:  ../venv/bin/python3 test_gen.py

The work is done by the files beside this one:
  box_window.py     the window: one page with the form, the picture and Generate
  window_widgets.py the window's controls: fields, switches, buttons, small drawings
  form_state.py     which fields are in play, the readouts and the gathered warnings
  box_build.py      form values -> settings, every output file, the output folder
  box_parts.py      the geometry of each part and the checks that a feature fits
  sheet_layout.py   nesting on 48 in sheets, the master layout and its check
  box_model.py      the box as 3D parts, for the window's Wood view
Table Creator, chosen by the Box / Table switch at the top of the window:
  table_build.py    table form values -> settings, every output file, the output folder
  table_parts.py    the table's parts: top, laminated leg layers, aprons, corner braces
  table_model.py    the table as 3D parts, for the Wood view
blender_generator.py writes the 3D preview scripts; utils.py holds shared constants;
wood_view.py draws the Wood view for the window.

Everything in the engine is re-exported below, so a script or test that does
`import cnc_generator` keeps working, and does so without opening a window or loading
Tk.
"""

import sys

from box_parts import *       # noqa: F401,F403
from sheet_layout import *    # noqa: F401,F403
from box_build import *       # noqa: F401,F403
import box_model              # noqa: F401  (reached as cnc_generator.box_model)
from box_model import build_model, ply_count, triangulate, round_inside_corners   # noqa: F401


def _get_blender_generator():
    from blender_generator import generate_blender_script, generate_trivision_script
    return generate_blender_script, generate_trivision_script


def ensure_dependencies():
    """Stop with the real import error if a package the window needs does not load.

    CNC-03: never runs pip. A failed import is as likely to be a broken install as a
    missing package, and reinstalling would hide that behind a network call. Pillow's Tk
    bridge is checked too, because `import PIL` alone can succeed while it fails. The
    graphics package is not checked here: without it the window says so and still works.
    """
    if getattr(sys, 'frozen', False):
        return
    required = ['PIL', 'PIL.ImageTk']
    problems = []
    for pkg in required:
        try:
            __import__(pkg)
        except ImportError as e:
            problems.append(f"{pkg}: {e}")

    if problems:
        print(
            "Cannot start: a required package failed to import.\n  "
            + "\n  ".join(problems) + "\n"
            "Using: " + sys.executable + "\n"
            "Run the app with the project's own Python. To (re)build it, from the project folder:\n"
            "    python3 -m venv venv && venv/bin/pip install -r requirements.txt\n"
            "(use a python.org Python 3, which includes tkinter), then:\n"
            "    cd \"CNC Plans\" && ../venv/bin/python3 cnc_generator.py")
        sys.exit(1)


def main():
    ensure_dependencies()
    from box_window import BoxCreatorApp
    BoxCreatorApp().mainloop()


if __name__ == "__main__":
    main()
