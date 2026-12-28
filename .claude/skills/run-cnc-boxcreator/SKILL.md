---
name: run-cnc-boxcreator
description: Run, launch, drive, screenshot or test the JLS CNC Box Creator (the Tk window with the Wood view, the Generate button, the SVG cut files) in a Linux container. Use to see a change working in the real window, type into the form, turn or zoom or enlarge the Wood view, press Generate, look at the master layout, or run test_gen.py without the speed limits stopping it.
---

# Run the JLS CNC Box Creator

The app is a Tk window (`CNC Plans/box_window.py`) with a form, a Wood view that the
graphics card draws through `wgpu`, and a GENERATE SVGs button that writes `Box SVGs vN/`
into an output folder. In a container it runs under `xvfb-run`, `wgpu` draws on Mesa's
llvmpipe (Vulkan, software), and `driver.py` builds the real window and takes commands on
stdin. All paths below are relative to the repo root. Verified 2026-12-21 on Ubuntu 24.04,
Python 3.12, wgpu 0.33.0, at app v1.68.

Joel's real machine is a Mac (Metal). Nothing here was run on it: anything Mac-only
(the double-click app, `make_mac_app.sh`, Retina, the speed limits) is his to check.

## Prerequisites

```bash
apt-get install -y python3-tk mesa-vulkan-drivers libvulkan1 fonts-lato
/usr/bin/python3.12 -m venv venv && venv/bin/pip install -q -r requirements.txt
```

`venv/` at the repo root is what CLAUDE.md's `../venv/bin/python3` means; it is gitignored.
Use `/usr/bin/python3.12`, not `/usr/local/bin/python3` (that one has no tkinter). `xvfb-run`,
`tmux`, `node` and Playwright's Chromium are already in the container.

## Run (agent path): the driver

Pipe a script of commands. Screenshots go wherever you name them.

```bash
mkdir -p /tmp/shots
xvfb-run -a -s "-screen 0 1600x1200x24" venv/bin/python3 .claude/skills/run-cnc-boxcreator/driver.py <<'EOF'
wait
ss /tmp/shots/01-start.png
type width 30
type height 18
wait
turn 80 -30
zoom 4
wood /tmp/shots/04-turned.png
click Enlarge
ss-large /tmp/shots/05-large.png
generate /tmp/boxcreator-run/out
type finger_width 0
note
generate
scroll 1.0
ss /tmp/shots/06-bottom.png
quit
EOF
```

About 11 s. Every command answers one line, `ok <cmd>: ...` or `err <cmd>: ...`. The
second `generate` reports `[showerror] Check the form / Finger Width must be above zero...`:
that is the app's form check working, not a driver failure.

Commands (the full list is at the top of `driver.py`):

| Command | What it does |
|---|---|
| `wait` | until the Wood view exists and has drawn; run it first and after each change you will photograph |
| `fields`, `get KEY`, `set KEY VALUE` | form variables by their `FORM_DEFAULTS` key (`set hinged_lid_enabled on` for switches) |
| `type KEY TEXT` | clears that field's Entry and types into it (fires the same traces as typing) |
| `click LABEL` | press and release a button: `GENERATE SVGs`, `Enlarge`, `RESET` |
| `generate [DIR]` | output folder (made if missing), then GENERATE SVGs; prints the dialog it raised |
| `note` | the red text under the preview: form mistakes and features left out |
| `turn DX DY`, `zoom STEPS`, `reset-view` | drag, wheel and double-click on the small Wood view |
| `ss PATH`, `ss-large PATH`, `wood PATH` | main window; Enlarge window; the 373 by 320 picture alone |
| `scroll FRACTION` | the form's scroll position, 0.0 top to 1.0 bottom (the lower sections are off screen) |
| `eval EXPR`, `exec CODE` | Python with `app`, `box_build`, `box_model` in scope |

The driver redirects the window's settings file to `<work>/settings.json` (default work
folder `/tmp/boxcreator-run`, change with `--work DIR`) and starts the output folder at
`<work>/out`, so a run never rewrites `CNC Plans/cnc_generator_settings.json`. Settings
are kept between runs in the same work folder, like the real app: `rm -rf /tmp/boxcreator-run`
for the starting values. Message boxes are recorded and printed instead of shown.

Interactive, in tmux:

```bash
tmux new-session -d -s box -x 200 -y 50 'xvfb-run -a -s "-screen 0 1600x1200x24" venv/bin/python3 .claude/skills/run-cnc-boxcreator/driver.py 2>&1 | tee /tmp/box-driver.log'
sleep 4
tmux send-keys -t box 'wait' Enter 'set hinged_lid_enabled on' Enter 'ss /tmp/shots/08-tmux.png' Enter
sleep 6; tmux capture-pane -p -t box | grep -v '^$' | tail -8
tmux send-keys -t box 'quit' Enter
```

Then Read the PNGs. Look at them: a grey square where the box should be means the Wood
view failed (run `note`).

## Look at the cut files

```bash
node .claude/skills/run-cnc-boxcreator/svg_to_png.mjs "/tmp/boxcreator-run/out/Box SVGs v1/MASTER_LAYOUT_COMBINED_v1.svg" /tmp/shots/07-master.png 1000
```

Colors are toolpath types (`data-name` on each path): magenta outside cuts, green rabbets
and pockets, cyan holes, red inside window, yellow bevel score, blue `#0066ff` the rails'
ROUNDOVER loops. Works on any single part file too.

## Without the window

```bash
cd "CNC Plans" && cp cnc_generator_settings.example.json /tmp/hl.json && mkdir -p /tmp/hl-out && ../venv/bin/python3 generate_headless.py /tmp/hl.json /tmp/hl-out
```

Prints `Wrote v1 to /tmp/hl-out/Box SVGs v1`, the layout check and warnings; exit 0 when
the check passed. Most PRs here change the engine (`box_parts.py`, `box_build.py`,
`sheet_layout.py`, `box_model.py`); `import cnc_generator as C` reaches all of it without Tk.

## Test

```bash
venv/bin/python3 .claude/skills/run-cnc-boxcreator/run_tests.py
```

About 15 s. Ends with `RESULT: OK apart from speed limits` and exit 0 here: 43 test
functions pass, and three speed limits miss because llvmpipe is not a graphics card
(model 64 ms against 50, large frame 215 ms against 40, photo frame 96 ms against 30).
`RESULT: FAILURES` lists the real ones. Plain `cd "CNC Plans" && ../venv/bin/python3 test_gen.py`
stops at the first speed limit (`AssertionError: model takes 69.5 ms`) and never reaches the
hinged lid or roundover tests. The Mac's full `test_gen.py` printing ALL ACCEPTANCE TESTS
PASSED is still the verdict; tell Joel to run it there.

## Run (human path)

On Joel's Mac: `cd "CNC Plans" && ../venv/bin/python3 cnc_generator.py`, or the double-click
`/Applications/JLS CNC Box Creator.app`. Not run here. Headless, the window opens on the
virtual display and waits forever; use the driver.

## Gotchas

- `run_tests.py` lets `test_gen.run_test()` carry on past failures, so `test_gen`'s own
  "ALL ACCEPTANCE TESTS PASSED" line appears even when something failed. Read the
  `RESULT:` line instead.
- The SVGs draw strokes 0.001 in wide for Carbide Create; a browser shows a blank white
  page. `svg_to_png.mjs` inlines the SVG and forces 1.5 px strokes. A file:// `<img>` in
  Playwright's `setContent` page is refused and still reports `.complete === true`.
- The Wood view starts 20 ms after the window and the graphics device takes 1 to 3 s on
  llvmpipe: a screenshot before `wait` shows an empty grey square.
- Under Linux X11 a real mouse wheel sends Button-4/5, and the app binds only `<MouseWheel>`
  (the Mac event), so a wheel does not zoom on Linux. The driver's `zoom` sends `<MouseWheel>`
  with `delta` directly.
- `event_generate` reaches a widget only while the window is mapped. The driver keeps the
  window shown on the virtual display; CLAUDE.md's withdrawn-window checks must call the
  handlers directly instead.
- One app per Python process. Opening a second window in the same process hangs in Tk's
  `update` (SESSION-NOTES, hinged lid). Start a new driver per run.
- The starting form has Enable Front Window Cutout ticked with Width and Height blank, so
  every run with starting values warns "window was skipped". Expected.
- Tk on Linux draws Lato wider than the Mac does: the form's right edge clips "mm" and
  "Router Bit (referenc". It is the container's fonts, not proof of a Mac layout bug.
- A new output folder starts at `Box SVGs v1`; the number counts folders already there, it
  is not `APP_VERSION`.
- Never point the driver's `--work` at `CNC Plans/`: the window would rewrite Joel's
  `cnc_generator_settings.json`, which holds his saved design and his `wood_photo` path.
- `.claude/` is in `.gitignore`. This skill was added with `git add -f`; do the same when
  changing it.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'tkinter'` | wrong Python; make the venv from `/usr/bin/python3.12` after `apt-get install python3-tk` |
| `note` says "The picture of the box is not available on this computer" | `apt-get install -y mesa-vulkan-drivers libvulkan1` (wgpu needs a Vulkan driver) |
| master layout PNG is white | you rendered the SVG yourself; use `svg_to_png.mjs` |
| `err ss-large: no Enlarge window` | `click Enlarge` first |
| `test_gen.py` stops at `model takes NN ms` | expected here; use `run_tests.py` |

## Project rules that touch every run

From CLAUDE.md and the other CNC threads; read CLAUDE.md for the rest.

- The repo is public. Never commit output folders, settings files, logs or a wood photo
  tile without Joel's yes.
- One `APP_VERSION` step per commit that changes output or the window. Parallel threads
  claim the same next number (PRs 3 and 4 were both v1.69 on 2026-12-21): check open PRs.
- "Done" includes the master opening in Carbide Create with one outline per part. That
  cannot be checked here; say so in the PR and ask Joel.
- Mention the open review findings to Joel at the start of a session (list in CLAUDE.md).
