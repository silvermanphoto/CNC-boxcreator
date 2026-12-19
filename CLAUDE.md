# JLS CNC Box Creator — Project Notes

> Open findings waiting on Joel. From the 2026-09 review (~/.claude/overseer/reviews/2026-09/CNC-boxcreator.md): CNC-16, CNC-24, CNC-25, CNC-26, CNC-27. From the 2026-12 whole-app review (~/.claude/overseer/reviews/ad-hoc/CNC-boxcreator/): CNC-39, CNC-40, CNC-44. Mention them to Joel at the start of each session; delete this line once none are open.

## Working on the generator
- Live code, all in `CNC Plans/`: `cnc_generator.py` (start file, opens the window), `box_window.py` (the window), `wood_view.py` (the Wood view's drawing, window side), `box_build.py` (form values to settings, settings to files, files to disk), `box_parts.py` (part geometry), `sheet_layout.py` (nesting, master layout, layout check), `box_model.py` (the assembled box in 3D for the Wood view, engine side), `blender_generator.py`, `utils.py`. The map is `docs/diagrams/architecture.mmd`; after changing it or the structure it shows, run `make diagrams` and `make diagrams-check` from the project root. The January `CNC GENERATOR - CARBIDE-OPTIMIZED v1.2x.py` monoliths and the two `cnc_v1_1x.py` copies are archived in `CNC Plans/ARCHIVED PYTHON CODE/`; do not edit them.
- The engine never imports the window. `cnc_generator.py` re-exports the engine so `import cnc_generator as C` in the tests reaches everything without loading Tk or matplotlib. `box_model.py` loads numpy only when a mesh is asked for; `wood_view.py` loads `wgpu` only when the Wood view is first shown.
- Wood view: `box_model.build_model(settings)` gives the parts, `wood_view.WoodRenderer` draws them off screen on the graphics card through Metal (the `wgpu` package, 0.33.0, in the project's `venv`; shaders are WGSL) and hands Tk a picture at the preview's 373 by 320 pixels. Joel chose Metal over OpenGL on 2026-12-19 because Apple deprecated OpenGL; do not move the drawing back to `moderngl`. Starting the graphics device takes about 0.8 s once, so the window opens first and the Wood view follows 20 ms later (`after` in `_setup_live_preview_updates`). Tk 8.6 cannot show a Retina-resolution picture (`image create nsimage` does not exist in it), so the picture is standard resolution like the sketch. Mouse events made with `event_generate` do not reach a withdrawn window: a hidden-window check calls the handlers directly. The model rounds inside corners to the bit's radius; the SVG files stay nominal. Three assumptions in the model, stated at the top of `box_model.py`: pockets are half the stock deep and countersinks a quarter (Carbide Create sets the real depths), the bottom rail's motor pocket is on its outer face, and the bottom lid's wiring channel points to the back.
- Run: `cd "CNC Plans" && ../venv/bin/python3 cnc_generator.py`. Without the window: `../venv/bin/python3 generate_headless.py <settings.json> <existing output folder>`. Verify: `../venv/bin/python3 test_gen.py` must print ALL ACCEPTANCE TESTS PASSED (it builds in memory and writes nothing to the project). A git worktree has no `venv`; use the main checkout's by absolute path.
- Double-click app: `/Applications/JLS CNC Box Creator.app`, built by `CNC Plans/make_mac_app.sh` from the main checkout. It is a compiled launcher that runs `cnc_generator.py` with the project's `venv` inside its own process (it loads Python's library and calls `Py_BytesMain`; starting `python3` as a separate program puts the window under a second Dock icon named Python), so it always runs the current code and needs no rebuild after a commit; rebuild only if the project folder moves or the icon (`CNC Plans/JLS CNC Box Creator.icns`, taken from the January app) changes. The launcher must be a compiled program: with a shell script as the app's executable, macOS treats the app as `/bin/zsh` and refuses it the Desktop folder without asking. Each rebuild makes macOS ask Joel once more for folder access. Its log is `~/Library/Logs/JLS CNC Box Creator.log`.
- Version: `APP_VERSION` in `box_build.py`, one step per commit that changes output or the window. `APP_NAME` beside it is the name shown in the window and written into the generated Blender scripts.
- A mistake in the form raises `InputError` (in `box_build.py`), which the window shows as one sentence; any other error is shown with its traceback. A feature that does not fit is switched off in the settings and explained in a warning. Do not catch and print an error inside the geometry code: let it reach the dialog.
- The starting values of every form field live in `FORM_DEFAULTS` in `box_build.py`; Joel's saved `cnc_generator_settings.json` overrides them, so changing a starting value moves no existing design.
- Output: each run writes `Box SVGs vN/` into the output folder chosen in the window, which must already exist; the folder is made only after everything is built. `cnc_generator_settings.json` is rewritten on every run and stays out of git. Geometry is nominal: Carbide Create applies the bit offsets, and each master-layout path's data-name is its toolpath type. Parts keep 0.5 in from every sheet edge.
- Done means test_gen passes, the success dialog reports the layout check passed, and the master opens in Carbide Create with one outline per part.
- The review and fix reports in the project root are public along with the repo. New review reports go in the private overseer folder named above.

## Current state (2026-12-19)
- v1.54. v1.53 added the Wood view: a Sketch / Wood switch beside the preview, Wood being the starting choice and the choice kept in the settings file. Under the picture it names a form mistake or a feature left out because it does not fit; the other warnings wait for the result dialog (v1.54). It shows the assembled box as birch plywood and follows the form as Joel types (model about 9 ms, one frame about 13 ms). Six tests in `test_gen.py` cover it. The assembled box measures Depth plus one stock thickness front to back: the rails are as deep as Depth and the front and back panels each stand half the stock proud.
- Offered to Joel and not built: a larger pop-out of the Wood view, and a photograph of his own Baltic birch sheet as the face texture. Measurements, decisions and what failed are in `SESSION-NOTES.md` under BUILD WOOD VIEW.
- v1.52: the December whole-app review and refactor are landed on main: the single 3,685-line generator became the window and engine files listed above, the app is named JLS CNC Box Creator, and 15 of 18 review findings (CNC-28 to CNC-45) are fixed with a test each.
- Open by Joel's decision: CNC-39 (two sizes for the motor screw hole, 3.4 mm in the rail and 3.5 mm in the lid), CNC-40 (Motor X "auto" is an unsourced 0.4155 fraction), CNC-44 (the Blender and TriVision script templates are two near-copies of about 900 lines each).
- Not checked in December: the v1.50 to v1.52 master layout opened in Carbide Create. Nesting positions moved for boxes whose parts sat within 0.5 in of a sheet's right or bottom edge; part shapes did not change.
- `generated_blender_script.py`, `test_layout.py` and `verify_encasement.py` in `CNC Plans/` are leftovers from before the refactor and were left alone (CNC-26 covers the tracked output files).

## Git and GitHub sync

This repo is synced to a PUBLIC GitHub repository (made public 2026-07-12):
https://github.com/silvermanphoto/CNC-boxcreator

Rules:
1. Never force-push (`--force`) without Joel's explicit approval.
2. The repo is PUBLIC — anyone on the internet can read every file and all history.
   Never commit anything sensitive or personal. Only Joel changes visibility.
3. Never commit build artifacts, secrets, or logs. The `.gitignore` covers
   these — if you add a new category of generated or sensitive file, add it
   to `.gitignore` before committing.
4. Do NOT commit files that would push the repo past GitHub's size limits.
   Build outputs, compiled binaries, packaged installers, and bundled
   runtimes are never necessary in the repo — the code should be sufficient
   to rebuild them from scratch. When in doubt, check file sizes before
   committing.
5. Rule 2 overrides the global rule that databases are committed: never
   commit a database (.db, .sqlite, .sqlite3) to this public repo; ask Joel
   where it should be backed up instead.

> Open findings from the 2026-12 code review: ~/.claude/overseer/reviews/2026-12/CNC-boxcreator.md. Mention them to Joel at the start of each session; delete this line once none are open.
