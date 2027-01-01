# JLS CNC Box Creator

A desktop tool that turns box dimensions into CNC-ready cut files. Enter stock
thickness, tool diameter, joint sizing, and panel options in a GUI; get back a
folder of labeled SVG toolpath files — one per part plus a nested master layout —
ready to import into a CAM package that reads SVG (VCarve, Aspire or Carveco, for
example) and cut on a 4 x 4 foot CNC router. The reach it checks against is that of a
Onefinity Gen 2 Elite Foreman.

Built to fabricate museum-style **shadowbox frames**: four rails joined with CNC-cut
box (finger) joints, a rabbeted front bezel with a display window, and a rabbeted
back panel. The project grew around a particular build for a kinetic artwork by artist
Joel Silverman — so it also supports motor pockets, access hatches, and cleats.

## What it generates

Each run writes a versioned output folder (`Box SVGs vNNN/`) containing:

- **Per-part SVGs** — perimeter, rabbet, and window/pocket operations as separate
  files per part (left/right/top/bottom rails, front bezel, back panel), so each
  toolpath can be assigned its own depth and tool in CAM.
- **A combined master layout** — all parts bin-packed onto 48×48-inch artboards
  (auto-rotated for best fit, expandable to 48×96). On a 48×96 sheet a part stays on one
  side of the middle whenever that takes no more plywood, and the result says where to
  slide the sheet. Each part's paths are grouped
  under its name, and each path's color and name give the toolpath to apply:
  outside cut, hole, rabbet pocket, rabbet pocket in the other face, inside window
  cut, countersink or score. The layout carries no text.
- **One layout per toolpath** (`TOOLPATH_*.svg`) — the master's shapes for that
  toolpath alone, on the same page and in the same places, with a black outline of
  each sheet to line them up. Import each onto a layer of its own if your CAM package
  drops the master's names and colors. The sheet outline is not a cut.
- **`config.json`** — the exact parameters that produced the run, so any output
  set can be regenerated or audited later.
- **A Blender script** (`OPEN_ME_IN_TRIVISION_*.py`) that adds the assembled box to
  the Blender scene that is open, in a collection of its own, and leaves the scene's
  lights and units alone.

## Running it

```
cd "CNC Plans"
../venv/bin/python3 cnc_generator.py
```

Requires Python 3 with tkinter (present in the standard python.org installers)
and the packages listed in `requirements.txt`: wgpu, numpy and Pillow. Create the project's own Python
environment once, from the project folder:

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```

If a package fails to load, the generator prints the import error and stops; it
never installs anything itself. Settings persist between sessions in
`cnc_generator_settings.json`, which stays out of git;
`cnc_generator_settings.example.json` shows its format. The output folder must
already exist: choose it with Browse.

The window is one page and never scrolls. At the left are the sizes, the stock and
the joinery. At the right
are the options, under the face of the box they belong to (or the table styles); an
option's fields show while it is on. Click the in or mm in a field to see the same
length in the other unit. What the maker must know, such as a feature left out, is
listed under the picture.

In the middle the picture shows the
assembled box as Baltic birch plywood, drawn by the graphics card (through
Metal on a Mac) from the same part outlines the SVG files use, and redrawn as you type. It is handled
as Blender's 3D view is: swipe with two fingers to turn the piece, with Shift to move it, with Command or
Ctrl to zoom, or pinch. With a mouse, drag to turn, drag with Shift to move, and use the wheel to zoom. The
whole piece turns about its own center; zoomed in (up to 12 times), it turns about the wood under the pointer;
double-click to return to the last view chosen above the picture. The Wood view rounds every inside
corner to the bit's radius, as the router will cut it; the SVG files keep square
corners for the CAM program, except at the finger joints of the four rails (see
"Joint roundover on the machine" below) and on the access panels' lids, whose corners are round so that
they drop into their recesses. A socket's corners are drawn at 1/8 in, the radius of the
hand roundover, or at the bit's radius where that is larger, so each rounded finger fills its socket. It also shows the joints as they are after the hand
step that follows the cut: every internal cut rounded over on both faces
with a 1/8 in radius pilot roundover bit (Whiteside #1980) in a trim router, down each finger's side,
across the foot of the gap and up the next finger. Each finger's own end is rounded the same way where it meets
its socket, along its two sides and its inside edge, so both sides of every seam are round. The box's corner edges stay square. A form mistake leaves the last good box on screen
with the reason beneath it. On a computer whose graphics card cannot draw off
screen, the app says so and shows no picture.

### Joint roundover on the machine

The rails are cut outside face up, and the machine cuts the part of the roundover it can
reach from above. Each rail's outline is drawn with its joint corners rounded to 1/8 in:
the foot corners of every socket and the two corners of every finger's end. Corners on a
rail's two long edges stay square. Each rail also has a `ROUNDOVER` file, and the master
layout a `ROUNDOVER` path for each rail, in bright blue: one closed loop around each
socket. In the CAM program give it a toolpath that runs on the line, with no offset, 0.125 in deep, and
a point-cutting roundover bit of 1/8 in radius with no pilot (Whiteside 1568 and Amana
56125 are two). The bit's point follows the loop and rounds the outside face along
both sides and the foot of the socket. Each side of a loop runs straight to the
finger's end and the loop closes across the socket's mouth, which is waste, so the bit
never turns along a finger's end: that edge is the box's corner edge and stays square.

Out of the machine's reach, and still done by hand with a pilot roundover bit: the three
edges under each finger (its two long edges and its end, on the inside face).

A box whose stock or fingers are under 1/4 in gets no `ROUNDOVER` loops, and the result
dialog says so. Cut one rail from scrap first: the depth of the roundover pass decides
whether the curve meets the face cleanly.

The faces show the grain of a real sheet of Baltic birch, from the tile
`CNC Plans/birch_face.jpg`. To use a sheet of your own, photograph it square-on in
even light, then prepare it once, giving the inches of wood the photograph
shows from side to side:

    cd "CNC Plans" && ../venv/bin/python3 wood_view.py <photo> <inches across> <tile to write>

and name the written tile in `cnc_generator_settings.json` as `"wood_photo"`.
The tile holds the grain only, with the light evened and the edges made to
repeat, and it is drawn at true size along each part's grain. Cut edges and end
grain stay computed. With no tile named, or with the named file missing, the
faces show the tile that comes with the project; with that removed too, the
grain is computed.

The Enlarge button above the preview opens the Wood view in a window of its
own, 1,000 by 860 to start. The picture is as large as the window is made, the
box turns the same way, and it follows the form as the small view does.

A mistake in the form (a blank Width, a depth thinner than the stock, a typo in
a number) stops the run with one sentence naming the field, and nothing is
written. A feature that does not fit the box, such as a hanging cleat on a box
under 6 inches high, is left out and listed under WARNINGS in the result dialog.
On the master layout every part keeps half an inch from each edge of its sheet.
A part longer than the 49 inches a Onefinity Gen 2 Elite Foreman can reach is named in a
warning: move the sheet partway through its cut, or enter a smaller size.
If the layout check fails, the set is still written, but its folder's name ends in
`DO NOT CUT` and a text file at its top says what is wrong.

**Rear access panel.** The back panel is cut from both faces. Cut its edge step,
opening, holes and outline with the inside face up. Then turn the panel about its own
vertical centerline, its top edge still at the top, line it up again on its edges, and
cut the lid's recess, which is the `RABBET OTHER FACE` path. The layout may have turned
the panel on the sheet, so go by the panel's top and not the sheet's.

**Hinged lid.** With "Hinged lid" switched on, the front panel is
cut to swing on a hinge in place of being glued in: its stepped plug is made
smaller by the Lid Gap on every side (1/16 inch to start with) so it drops in and
out of the rails freely. Hinge Side is the edge that carries the hinge. The app
checks that the plug's far corner clears the opposite side panel as the lid starts
to open, taking the hinge pin at the outside corner where the lid's face meets the
box's side, and names the least gap that works when the entered one is too small.
The Wood view shows the lid standing open 30 degrees. The hinge itself is fitted
by hand: the panel is cut inside face up, so the router cannot reach the outer
face where the hinge sits. Lying on its back the box is a chest; hung on the wall
it is a cabinet with a door.

On a Mac, `make_mac_app.sh` builds a double-click app, `JLS CNC Box Creator.app`,
into `/Applications`:

```
cd "CNC Plans"
./make_mac_app.sh
```

The app is a launcher for the code in this folder, so it always runs the
current version; rebuild it only if the project folder is moved or renamed.
The first time it opens, macOS asks whether it may read the folder the project
lives in.

To build an output set without the window, from a saved settings file:

```
cd "CNC Plans"
../venv/bin/python3 generate_headless.py cnc_generator_settings.example.json "/path/to/an existing folder"
```

To check the generator after a change (it builds in memory and writes nothing
to the project):

```
cd "CNC Plans"
../venv/bin/python3 test_gen.py
```

It must end with `ALL ACCEPTANCE TESTS PASSED`.

The generator understands the practical constraints of a real CNC workflow:
finger widths are recomputed to divide the rail evenly, joint fit tolerance is a
parameter rather than an afterthought, and every operation is labeled for the
person standing at the machine.

## How it is built

The window and the engine are separate. The engine turns settings into files
and knows nothing about the window, so the command-line run and the tests use
the same code the Generate button does.

[Diagram source](docs/diagrams/architecture.mmd)

![How the window, the engine and the output files connect](docs/diagrams/rendered/mermaid/architecture.png)

## Repository tour

```
CNC Plans/                   the live generator, its output sets, and
                             fabrication support files
  cnc_generator.py           start here: opens the window
  box_window.py              the window: one page with the form, the picture
                             and Generate
  window_widgets.py          the window's controls and small drawings
  form_state.py              which fields are in play, the readouts, and the
                             warnings gathered by feature
  wood_view.py               the Wood view: draws the box as birch plywood,
                             in the preview and in its own large window, and
                             plays the opening of lids and tilt-out bins
  box_build.py               the engine's front door: form values to settings,
                             settings to files, files to disk; holds the
                             app's name and version
  box_parts.py               the geometry of every part
  sheet_layout.py            nesting on 48-inch sheets, the master layout
                             and the layout check
  blender_generator.py       writes the Blender script
  box_model.py               the assembled box in 3D, for the Wood view
  utils.py                   shared measurements and helpers
  generate_headless.py       the command-line run
  make_mac_app.sh            builds the double-click Mac app
  test_gen.py                the acceptance tests
  ARCHIVED PYTHON CODE/      earlier generator versions (v1.03 … v1.29)
  For Fabrication/           final DWG drawings sent to fabrication
  JOINERY_MATH_FIXES.md      notes on the joint-math corrections
ARCHIVED PYTHON CODE/        oldest archived version
docs/diagrams/               the structure map above and its source
PROJECT CLOSET/              reference material, incl. an MIT-licensed box-joint
                             project (Vectric's Box Creator gadget, which this
                             project outgrew, is not published here)
Full_Blind_Box_Joint.jpg     joinery reference photos
Woodcraft Example *.png      shadowbox style references
17HM19-2004S.STEP            CAD model of the stepper motor the housing pockets fit
```

## Author

Joel Silverman — [joelsilverman.com](https://joelsilverman.com) — Atlanta visual
artist. This tool was written to fabricate housings for kinetic sculpture; use
anything here that's useful for your own boxes.
