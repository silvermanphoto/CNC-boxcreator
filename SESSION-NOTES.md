# Session notes — JLS CNC Box Creator

Newest entry first. Each entry holds what a later session cannot rebuild from the code or git:
measurements with their conditions, Joel's decisions and reasons, what was tried and failed, what is open.

## 2026-12-23 — FOUR REVIEW FINDINGS SETTLED (v1.86)

- Joel, on the summary of CNC-40, 26, 39 and 44: "1-3 yes and you choose but RESOLVE the blender decision".
- Which Blender script he uses, read from his files: `OUTSIDE_TOP_RAIL` and `OUTSIDE_FRONT_BEZEL`, the names
  OPEN_ME_IN_TRIVISION gives its parts, are in the TriVision files v19, v20 (Feb to June 2026) and v21 (July);
  `Box_Top_Rail`, the other's name, is in none of the five files looked at (v15, v16, v19 to v21).
- Both run in Blender 5.3.1 (bpy, no window) on a 24 x 18 x 6 in box: OPEN_ME_IN_BLENDER stopped at the first
  cleat (`create_french_cleat` is not defined) and set the scene to Cycles, inches and exposure 4;
  OPEN_ME_IN_TRIVISION ran, but drew cleats on a box without them, 2 in too high and one behind the other
  instead of hooked, and never drew an access panel. All of that is fixed in the one that is left.
- Compared with v1.85 on four boxes, only the motor's files, the bottom lid's and the script differ; with a
  number typed in Motor X no cut file differs.

## 2026-12-22 — PLAY (v1.85)

- Joel: "can movable part models (like hinged lids and tilt-out bin furniture have a Play button under the
  model to animate the opening and closing like the Blender file does".
- The order (top bin, then the lower one, then both shut) is from the note on his Blender file under REAL
  SHOES below; `CNC Shoe Table v6.blend` itself could not be read from the cloud (no Blender path set).
- My choices, not asked: the lid plays to 90 degrees, 1.4 s a swing, 0.3 s between, 0.9 s standing open and
  shut; Pause leaves everything where it stands; Enlarge takes the playing over from the small picture.
- In the container (software drawing) about 4 pictures a second, so its speed there says nothing.

## 2026-12-22 — THE PICTURE HANDLED AS IN BLENDER (v1.84)

- Joel: "Can the CNC box creator have a better center of rotation and adopt Blender's two finger rotational
  view scheme". He did not say what was wrong with the center; found in the code: `_framed` centered the
  outline again and refitted the size on every frame, so the center slid while turning, and a close view
  turned about the piece's far-off center.
- Read in Blender's own source (main, 2026-12-22): the keymap gives TRACKPADPAN to rotate, with Shift to move,
  with Ctrl to zoom (`keyconfig_data_oskey_from_ctrl_for_macos` adds Command on a Mac), TRACKPADZOOM (pinch) to
  zoom; turntable at 0.4 degrees a point; the piece follows the fingers whichever way the Mac scrolls; events
  that coast on after the fingers lift ignore a key pressed meanwhile. Not taken over: the two-finger double
  tap (Blender's local view) and the twist.
- Different from Blender on purpose: Blender turns about the middle of the view unless Auto Depth is on; here a
  close view turns about the wood under the pointer, which is Auto Depth's rule and matches the zoom.
- Tk 8.6 (`tkMacOSXMouseEvent.c`): a sideways swipe arrives as MouseWheel with the Shift bit, deltas are
  rounded to at least 1, magnify events are ignored. It hands every event on to `sendEvent:`, which is where an
  NSEvent local monitor sees them.

- Checked on Joel's Mac (Tk 8.6.13) with NSEvents posted to a scratch window: swipes, Shift, Command, pinches
  and coasting events each arrived exactly once; closing the window with events still coming was clean; the
  whole suite passed. 700 x 640 picture at 4x zoom: 30 ms a picture with the Mac busy (load 7), finding the
  wood under the pointer 5 to 35 ms, once a swipe. Not checked: real fingers, a clicking wheel, natural
  scrolling switched off. A posted event needs its window number in CGEvent field 51.

## 2026-12-22 — SUPERFLUOUS TEXT OUT, CONSOLE BALANCE (v1.81)

- Joel on the Blender scripts notice: "what is this AI generated superflulous text BS"; on the Joint
  layout block: "this is superfluous slop too". Both gone, and the rest gone through by the same test.
- Shoe console, 40 x 33 x 12 in, 0.5984 in stock: Joel took the 56 degree ramp for the hand slot ("I don't
  want to hit my shoes when I reach inside"). Slot 2.0 in below the edge; its lower edge 0.1 in above the
  ramp. Drawn size 11 profile (12.1 in): toe 0.23 in below the slot and 1.3 in behind the front; at 58
  degrees 0.8 in below, slot 1.24 in under the edge.
- Balance, birch at 0.0246 lb per cubic inch, 22.4 lb a bin, shoes' weight 45% along and 1.7 in up: a bin
  stays open past 37 degrees empty, 44.7 with 9 lb, 47.5 with 16 lb, so at Opens 35 it always falls shut.
  At Opens 52 it stays open to 24 lb. Let go, 9 lb falls 1.4 in (44 in-lb), top edge about 59 in/s.
  A pivot 0.5 in farther back has to rise to 6.75 in and then falls shut from any angle; 1 in does not fit.
  Swing sampled at 52 degrees: no two parts share a point.
- Joel's choices that day: 58 degrees (after measuring the modeled shoes: longest shoe 0.56 in under the slot,
  level with it at 56) and "52 degrees, plus soft-close". Damper candidate, not bought: ACE MC150MH, one per
  bin upright under the ramp; its length and speed limit are not confirmed. Weight on an open front that tips
  the console: about 45 lb empty, 50 lb with 16 lb a bin. It needs a wall anchor.
- Dust slots (v1.83), his console: four slots 8.60 x 0.5 in in each ledge (his formula gave 8.95 from the
  case's width). v1.82 carried the dirt on to the floor and needed feet; he turned the feet down.

## 2026-12-22 — CODEX REVIEW: ten faults in the one-page window fixed (v1.77)

- Joel asked for the review himself (his tap on "Yes, review the v1.76 window"). Exchange 4f5086b9.
  Codex's verdict: keep the design, fix the number and warning faults first. All ten held up.
- Codex's cases, now in `test_codex_review_of_the_one_page_window`: Depth 125.55 mm with Finger Width
  9.3 mm (window 13 divisions, rails 15); Depth 70.4 mm with 12.8 mm (7 became 5 after a unit click);
  the nested lid and the Blender scripts warned of only after Generate; 1.2.3 in a hidden Motor X.
  The faults that need a window (retyped number, saved mistake, table style units, failed picture,
  Tab to Motor X) were driven by a script in the cloud and have no test in the suite.
- Sweep of the layout change: 275,000 mm sizes and 4,437 inch sizes; 78 and 4 give another count, all
  exact halves, such as 27.75 in deep with 0.5 in fingers (55 before, 57 now).
- v1.76 and v1.77 passed the whole suite on Joel's Mac when it was quiet, and his saved 14 x 14 x 2.5 in
  box gives 21 SVG files identical to v1.75's. v1.78 only thins the wall shadow at the picture's edges. The model takes about 33 ms there alone
  and 47 ms inside the suite, against a limit of 50: a busy Mac can miss it.

- Codex's second look, at v1.77, found five fixes incomplete; all five are finished in v1.79. Its cases:
  a waterfall bench 42 x 24 x 24 in whose sides turned 90 degrees on the sheet after Height went to mm;
  a square 24 in table refused after the same click; Depth 54.999999995 mm with 10 mm fingers; an Apron
  Height of 4.0 typed for the bench and lost on the way through Pedestal; a failed drawing followed by
  a bad number; the assembled line at 1,240 points wide. The first three are in the suite, the rest in
  the cloud script. Cut files of four designs (starting, example, 14 in box, bins) match v1.75.

- Codex's third look, at v1.79: the Apron Height typed for the bench was still lost by way of Pedestal and
  then Four legs, and a failure in the Enlarge window alone mislabeled the preview. Both closed in v1.80
  and driven by the cloud script; neither has a test in the suite.

## 2026-12-22 — ONE PAGE: the window redesigned with Codex (v1.76)

- Joel asked for a design consultation with Codex, readable whole in his Team Chat. Exchange
  6076bb34, three of its four messages used. Codex answered the first two and declined the third,
  which asked it to judge pictures of the built window: by Joel's rules it reviews Claude's work only
  when Joel asks for that himself. He did later that day: see the entry above.
- From Codex: options grouped by the face they belong to, in sections of fixed height; bins as a
  choice against the front panel; Shrink Lid Fit moved out of Window, since it sets the back panel's
  rim too; the joint drawing; the assembled size; full precision through a unit switch; the order of
  the warnings; a floor-contact shadow for tables (built in v1.77).
- Claude's side where they differed: one click on the unit in place of a menu; no renaming (Codex
  suggested Panel fit for Shrink Lid Fit, Stretcher height and Back rail height for Apron Height; the
  names are Joel's to change); no Fit button; one warm ground in place of white cards, which Codex
  came to prefer.
- The old box form was 1,396 points tall in a 763 point opening.
- Codex's hard case: FORM_DEFAULTS with Finger Width 5 mm, Window 41 x 41 in, Rear 99% x 99%, Raise 0,
  Bottom access on at 40 in gives 13 warnings, 2,041 characters. Now a test.
- Tk 8.6.13 on Joel's Mac: ("Cormorant Garamond", n, "bold") is the Bold; "Cormorant Garamond SemiBold"
  falls back to Regular; Lato has no Semibold there.
- `make diagrams` was not run (its tool is on the Mac); `architecture.mmd` is updated.
- Open: `Generate`'s result still comes in a Mac dialog.

## 2026-12-22 — REAL SHOES IN SHOE CONSOLE (Blender file only, no app change)

- Joel, typed: "regarding the open Blender file with the shoe holder. Swap the Minecraft shoes with
  actual shoes, sneakers, etc". The 16 stand-ins (18 vertices each) are replaced by 16 modeled shoes,
  eight kinds as pairs. Upper bin, 12 in long: white leather sneaker, brown leather oxford, navy
  running shoe, tan suede loafer (11.8 in). Lower bin, 9.8 to 10.4 in: black canvas sneaker, coral
  running shoe, gray canvas slip-on, black leather flat. The mix of sizes was my call, not asked.
- File: `~/Desktop/CNC Projects/CNC Shoe Table v2.blend` (17 MB, 427,000 triangles of shoe), built
  by a headless Blender from the 02:24 autosave of the window showing
  `Sketches/shoe-console-as-built-v174.blend` (process 74656). `CNC Shoe Table.blend` is untouched.
  Pictures: `Sketches/shoe-console-real-shoes-*.jpg`. Not yet on Joel's screen: no link reaches that
  window (the Blender link belongs to his Hyperview window), so he was asked how to show it.
- The shoes are modeled from scratch by `Sketches/shoe_models.py` (sole, upper with a real opening,
  tongue, laces, eyelets, collar; a right shoe and its mirror), placed by
  `Sketches/shoe_models_install.py <new file> <picture folder>`. Nothing was downloaded. Not used:
  Shopify's sample sneaker on Khronos's GitHub (7.8 MB, CC BY 4.0; a download needs Joel's yes) and
  Meshy (not signed in; price not checked).
- Each shoe sits sole on the ramp, heel on the ledge, and stays parented to its bin's pivot. Checked
  on the mesh: tallest 4.07 in off the ramp (limit 4.4), longest 12.12 in along it, widest 4.46 in in
  a 4.62 in slot, at least 2.9 in under the case above through the 35 degree swing.
- The bins' pivots are animated in that file: frame 0 shut, upper open at frame 30, both at frame 80.
  Setting a pivot's rotation by hand is overwritten; set the frame.

## 2026-12-21 — BUILD WOOD VIEW: CNC SHOE TABLE FILE, LEGIBLE TYPE (v1.74, v1.75)

- Joel, typed: "Please save this file in a Desktop folder called CNC Projects.  This file is to be
  called CNC Shoe Table". Taken to mean the console's Blender file. Saved as
  `~/Desktop/CNC Projects/CNC Shoe Table.blend` (3.2 MB, birch texture packed inside) from the
  20:13 autosave of the Blender window that showed `Sketches/shoe-console-as-built-v174.blend`
  (process 74656), by a headless Blender; 49 objects, read back. That window still carries the
  v174 name. The headless builds in `Sketches/` are 21 MB because they carry unused pictures from
  Joel's Blender startup file, other projects' included; the window's autosave had dropped them.
- Blender windows left open that evening: 34681 (Hyperview, his), 60534 (first sketch), 68380
  (v1.73 console), 74656 (v1.74 console); the three consoles hold unsaved view changes.
- Joel, typed: "the handholes are not rounded over" (his window held the v1.73 file) and, by voice,
  that the lozenge holes had been asked for for 30 minutes; v1.74 has them (CLAUDE.md).
- Boots are out (his typed "We will keep all boots in the closet to save weight and size."). Still
  his to choose: the depth for a men's size 11 shoe (figures in the entry below), the bins' corner
  radius (1/4 in now; 1/2 in offered), and whether his Dieter Rams preference for 3D modeling goes
  into his global instructions (saved in this project's memory meanwhile).
- Toes-down boot height limit by console height at 11.5 in deep, 60 degrees (model, no boot
  measured): 33 in 5.63; 34 in 6.25; 35 in 6.85; 35.25 in 7.00; 36 in 7.45; 37 in 8.03.

## 2026-12-21 — BUILD WOOD VIEW: BINS RESHAPED, FORM FIXES (v1.73)

- Joel's four wizard answers after seeing v1.72: hand cutout "Lozenge slot near the top, but not one
  inch below the top edge, more like 2 inches below the top edge." (the question offered 4 x 1.5 in with
  fully round ends, cut through, centered); side pieces "Raise as far as the swing allows
  (Recommended)"; boots "Boots toes down, no change (Recommended)"; corners "Round them 1/4 in
  (Recommended)". His voice line the same hour: "Can you please adjust the box creator UI, which has
  some screwed up elements to it? For one thing, when I mouse over the word box or table, it changes
  my arrow to be some random pointing icon, which I don't like. And also, I don't see the hinge
  options that you just described. I'm looking at version 1.72 right now."
- The "missing" section: one background picture of his running window (v1.72, Box form) showed
  HINGED LID and TILT-OUT BINS both present, OUTPUT below them. Not explained; the Table form has
  neither section, and he had been at the Box / Table switch. What was wrong in that section: its
  unit words ("one above the other", "degrees, shut") sat in the narrow in-button column and pushed
  the Ledge row's in and mm buttons right. Now all three option sections measure the same columns
  (121, 76, 39, 51 points).
- Side piece, numbers for his console: top 15.312 in (level with the front, 1/8 in under the case
  above), arc radius 11.625 in about the pivot (9.735, 3.688), arc ends at (3.07, 13.21), straight
  edge down to (0.125, 11.15) with a 1/4 in corner, back edge to (0.125, 3.688), then in to the
  ledge's tip (0.194, 2.542). v1.72's top was 14.75 in with a straight back edge from (7.24, 14.75).
  The empty bin's weight is now 2.15 in behind the pivot shut and 0.24 in open; it stays open past
  39 degrees.
- Boot check, a stiff 12 in boot with a 4.5 in shaft, followed through the swing with 1/8 in kept
  from the case above and the back panel. 33 in tall, 11.5 deep, 60 degrees: heels first 4.5 in tall
  at most, toes down 5.6 in. 12 in deep changes neither much (4.5 and 5.4). 36 in tall: toes down
  7.4 in (7.2 at 12 in deep). Lower ramp angles shorten the ramp below 12 in. My earlier "fits toes
  down" followed the wrong point, and Joel's "no change" answer rested on it.
- Checked: 70 tests; 400 random boxes with bins (no crash; 19 layout failures, all a back panel too
  big for a sheet); swing sampled on his console and four other sizes, no two parts share a point; a
  real Generate from a scratch copy (16 parts, layout check passed, 36 files); Wood view looked at
  from three angles; form columns and the switch's pointer in a hidden copy of the app.
- Blender, later the same day: `Sketches/shoe-console-as-built-v173.blend` is the v1.73 console (headless
  build; stills and a six-view picture beside it). Joel by voice: "Open a new instance of Blender so
  that the Hyperview Blender instance is not affected." It was opened in a third Blender (process
  68380). The second (process 60534, the first sketch) was left open because its autosave (18:12) is
  newer than its file (17:23), so it holds unsaved changes. The first is his Hyperview viewer.
- Depth for a men's size 11 shoe (Joel's typed message above the v1.74 line in CLAUDE.md). Sources
  for the outside length: brand charts give a size 11 outsole from 12.0 in (wiseatoms.ca canvas shoe
  chart) and 12 1/8 in (wiseatoms.ca high-top chart) to 12 3/4 in (topzmart.com size guides); the
  foot itself is about 11 in (Nordstrom size guide). No published standard for outsole length was
  found. Ramp length the bin gives, 33 in tall, shoe plus 0.1 in: at 60 degrees 11.5 in deep gives
  12.14 in and 11.875 in deep gives 12.90 in; at 65 degrees 11.0625 in deep gives 12.94 in (the
  empty bin still shuts by itself); at 70 degrees 10.1875 in deep gives 12.94 in (the empty bin
  stays open past 30 degrees). So at his 60 degrees the depth cannot come down for a 12.75 in
  shoe; only a steeper ramp makes the cabinet shallower. Both steeper bins were sampled through
  the swing with no two parts sharing a point. Heels first, a shoe can be 4.4 to 4.5 in tall in
  all of them. Picture: `Sketches/shoe-console-depth-options.png`. Open: which he wants.
- Calls made without asking: the slot shrinks on a narrow bin (at most half the front's width, half
  as high as wide) and gives way to the v1.72 notch where it would come within 0.1 in of the ramp;
  the side piece falls back to the v1.72 wedge where the raised shape has a dent or leaves the
  opening; Generate's and Enlarge's hand pointer left alone.

## 2026-12-21 — BUILD WOOD VIEW: TILT-OUT BINS BUILT (v1.72)

- Joel's go-ahead, to "Should I build the tilt-out bins into Box Creator as that model shows, as an
  option that is off to start?": "Yes, build it (Recommended)". He never answered Box side or Table
  module directly; the question named Box Creator and it is on the Box side.
- What differs from the sketch he approved, and why (none of it asked; all named to him in the report):
  - Joints. The sketch had butt joints and the front set between full-thickness side pieces. Built:
    the front, ramp and ledge are housed half the stock deep in one pocket in each side piece's inner
    face, so the machine locates every joint. The pocket runs out past the outline (0.25 in) wherever a
    board ends, so no board seats in an inside corner: no roundover, no dogbone. A strip of each side
    piece half the stock wide shows beside the front.
  - Pivot. The sketch had it 0.4 in behind the front edge and 1.125 in up, which left 0.21 in of wood in
    front of the hole. It must sit behind the front's housing: stock + Glue Gap + hole radius + 1/8 in
    = 1.056 in back on his console. From there the front's bottom corner dips as the bin opens, so the
    pivot is raised a sixteenth at a time until the corner clears the floor by 0.03 in: 3.688 in up,
    with 3/16 in under the bin (1/8 in above the front).
  - Stop slot: largest radius about the pivot with 3/8 in of wood round the slot, found by search:
    3.5 in radius, starting 200 degrees from the front. Pin 3/8 in, hole and slot 1/32 in wider.
  - A finger notch 4.5 x 0.75 in in each front's top edge; nothing else opens a bin.
  - Shelf: two through tenons each end, mortise corners at 1/8 in; hand roundover on the tenons' long
    edges and the mortises' end rims (the same hand step as the A-frame table's stretchers).
- Numbers for his console (40 x 33 in, Depth 11.146 in so 11.5 in overall, 18 mm, Glue Gap 0.0197 in):
  openings 15.437 in; front 37.674 x 15.125 in; ramp 37.674 x 11.623 in; ledge 4 in; 12.14 in of ramp
  from the ledge to the front; 36.97 in between the side pieces; eight dowels 1.52 in long; 16 parts
  on two 48 x 96 in sheets. Balance: the empty bin's weight is 1.91 in behind the pivot shut and
  0.15 in behind it open, so it shuts by itself; it would stay open past 38 degrees. A load on the
  ramp sits farther back, so a loaded bin always wants to shut.
- Which way up, worked out from the model's frames and held by a test: case sides outside face up,
  the right one as drawn (front edge at the top of its drawing), the left one mirrored front to back;
  bin side pieces inner face up, the left one the right one mirrored.
- Checked: 70 tests; 400 random boxes with bins (no crash; every refusal one sentence); no two parts
  share a sampled point at 0 to 35 degrees in 5 degree steps on his console and at four other sizes; a
  real Generate into a scratch folder; the form section in a hidden copy of the app (it asks for
  348 points of width, the column is 358); the Wood view and a Blender render looked at.
- Not checked: Carbide Create, a cut, a measured shoe, the form on Joel's screen. Considered and dropped:
  the sketch's pivot 0.4 in from the front edge (0.21 in of wood in front of the hole, and no joint the
  machine locates); finger-jointing the front to the side pieces (changes the look he approved);
  separate overlapping pocket paths (Carbide Create may read them as islands; one outline instead).
- `Sketches/shoe-console-as-built.blend` is the built console (headless build, not opened in any
  window). `Sketches/shoe-console-sketch.blend`, the earlier sketch, is still open in the second
  Blender this session started on his instruction; the first Blender is his Hyperview wood viewer.
  Scripts in the shared notes folder: tilt_export.py (parts for Blender), tilt_view.py (a Wood view
  picture from any angle), tilt_files_view.py (the cut files drawn), tilt_clash.py (the swing sampled).

## 2026-12-21 — BUILD WOOD VIEW: TILT-OUT SHOE CONSOLE (sketch only, nothing built)

- Joel, by voice: a console about 40 in wide, about 10 in deep, 30 to 36 in tall, with two tilt-out
  shoe bins one above the other. First a one-time fork, then: "maybe it wouldn't be bad for this to
  be a option within the main box creator. Let's just try it, and we can always get rid of it later".
  It must be general: "I can imagine a situation where I want to create pivot shelf with pivoting
  front doors again. So let's create this as an option that can be like clicked on and off".
- Shoes: "we'd put the heels in first, and the toes could be pointing up. Because the weight of the
  shoe is distributed better that way" (this reverses his first description, toes down). Size:
  "we won't put our largest boots in there, but any normal size shoe ought to be in there"; drawn
  for a 12 in long low shoe.
- I advised the Box side over the Table module (the case is a finger-jointed box; the Hinged Lid
  already swings a front panel). He has not answered that directly.
- My first advice that 60 degrees fits a 10 in deep case was wrong: with the front and back panels
  counted, a 12 in shoe needs 70 degrees there. Wizard answers, 2026-12-21: "60 degrees, 11.5 in
  deep"; "Wooden pins (Recommended)" (a pivot pin and a stop pin in a curved slot, 3/8 in dowels,
  in each case side); "Through holes (Recommended)" (dowel ends show on the outer sides, which stay
  outside face up so the machine still rounds their joints); go-ahead: "Change the sketch first".
  No code starts before his yes on a sketch.
- Geometry of the second sketch (18 mm stock, 33 in tall, two openings 15.44 in high): ramp at
  60 degrees shut, 25 degrees open; the front tips out 35 degrees; heel ledge 4.0 in; 12.29 in of
  ramp from the ledge to the door; pivot 0.4 in behind the case's front edge and 1 in above the
  bin's floor; each bin is a front, a ramp, a heel ledge and two side pieces. The shoe-fit numbers
  are arithmetic on a drawn shoe outline, not a measured shoe.
- Asked what else to change, Joel answered "show me a sketch in blender first". Built
  `Sketches/shoe-console-sketch.blend` (the `Sketches` folder is kept out of git): the sketch's
  parts as triangles from box_model, birch material with the face tile and striped edges, 3/8 in
  dowel pins, eight stand-in shoes per bin, each bin parented to an empty at its pivot and keyed to
  open and shut over frames 1 to 150, four cameras. Built and rendered headless in Blender 5.3.1.
- His Blender was open on the Hyperview wood viewer. Asked whether to load the console in that
  window, he answered: "Open a new instance of Blender so that the Hyperview Blender instance is
  not affected." Done with `open -n`, on his instruction for this once; the one-Blender rule stands.
  The Blender connector still reaches the Hyperview instance, not the new one.
- The three scripts and the pictures are in the session's shared notes folder: shoe_console.py
  (six views and cutaway), shoe_export.py (parts to triangles), shoe_blender.py (the .blend and its
  stills). They build their own model from box_model parts and change nothing in the app.

## 2026-12-21 — BUILD WOOD VIEW: NO DOGBONES IN TABLE CREATOR (v1.70, v1.71)

- Table Creator (v1.69) was built in another session and merged on GitHub as pull request 7; this
  Mac's copy was still at v1.68 until it was fast-forwarded this day. That session gave every
  inside corner of every table style a dogbone, the waterfall bench's finger joints included.
- Joel, on a Wood view picture of the bench: "Oh no, why does it model do bones in when I
  specifically use the 1/8 inch pilotless roundover in order to avoid dogbones?" The roundover is
  how he avoids dogbones; a finger joint in this app never gets one.
- v1.70: the bench's corners use the box's joint in the cut files and the model (details in
  CLAUDE.md Current state). Calls made without asking, told to Joel: the sides stay inner face up
  (their rail pocket is in that face), so the machine's ROUNDOVER loops are on the top only and the
  sides' outer face is hand work; the rail pocket lost its dogbones and the back rail's four long
  edges are rounded 1/8 in by hand instead.
- Starting bench (44 x 14 x 18 in, 18 mm stock, 15 cells): pocket probe 20,000 points, 75 in the
  side (the pocket's round floor corners), 19,638 in the rail, none in both.
- Asked by wizard whether to take the dogbones out of the four-leg, A-frame and pedestal styles
  too, Joel answered "Yes, all three (Recommended)". v1.71 did it. The rule used: a seat's inside
  corner is cut at 1/8 in; where the edge that sits in it is a corner of the mating part's own
  outline the machine rounds that too (no hand work: the long aprons), and where it is an edge
  between a face and a cut edge it is a hand roundover (short apron tenons, stretcher tenons, slot
  and mortise rims under a shoulder, the pedestal's slot ends and panel tops). Calls made without
  asking: which edges are hand work, as listed in each style's assembly notes; a warning for a
  Router Bit over 1/4 in; three seats hidden inside joints drawn square in the Wood view.

## 2026-12-21 — BUILD WOOD VIEW: THE ROUNDOVER IN THE CUT FILES (v1.68)

### What was found before building

- Joel's machine is a Shapeoko 5 Pro and his January Carbide Create file was saved by build 838
  (read from the file `01.26.26 CARBIDE File.c2d`, an SQLite database; its sheet is 96 x 48 in).
- Carbide Create has no roundover tool shape (forum, staff replies): the workaround is a Contour
  with No Offset on a line drawn where the bit's center must run. The preview does not show the
  rounded edge. https://community.carbide3d.com/t/using-unsupported-tooling-in-carbide-create-roundover-cove-radius-bits/43723
- His hand bit, Whiteside #1980, has a 5/32 in brass pilot and is 3/8 in across
  (https://www.whitesiderouterbits.com/products/1980), so it cannot run in the 1/8 in cut around
  a rail. A point-cutting roundover bit has no pilot and its point sits on the part's edge:
  Whiteside 1568 (1/8 in radius, 1/4 in across, 1/4 in shank, $38.06 at
  https://www.eoasaw.com/shop/1568/ and $45.99 coated at https://bitsbits.com/product/1568/) and
  Amana 56125 ($33.31 at https://eoasaw.com/shop/56125), prices read 2026-12-20. Both are sold
  with no guarantee against breaking the fine point.
- Reach: from above the machine can make every corner seen in the outline (socket foot corners,
  the two corners of a finger's end) and the rounding of the upper face along each socket. It
  cannot make the three edges under each finger (two long seating edges and the end's inside
  edge), which let the finger seat in the socket's rounded corners.

### Joel's answers (question wizard, 2026-12-21)

- Underside edges: "By hand, as now". Bit: "I have one already". Face up: "Outside face up".
  Plan as drawn: "Yes, build it".

### What was built

- Outline corners at 1/8 in and one closed ROUNDOVER loop around each socket; details in
  CLAUDE.md Current state. A first version found no sockets on any box whose stock thickness is
  not a round number at four decimal places (15 mm is 0.5906 in), because the outline's numbers
  are written to four places; the new test caught it.

### Open

- Not opened in Carbide Create and not cut. Whether to run the roundover pass before or after
  the outside cut is Joel's call at the machine: before, the sheet is whole but the bit's fine
  point plunges into solid wood; after, the point runs in the cut already made but the rails are
  held only by their tabs.

## 2026-12-20 — BUILD WOOD VIEW: ROUNDOVER FROM PHOTOGRAPHS (v1.63 to v1.67)

### Joel's words, in order

- On a zoomed screenshot with red lines along each socket's outline on the side panel: "you are
  truly not rounding over all the desired edges. See the red lines. I do not want the corner
  edges rounded over but the internal cuts must be rounded over".
- Asked to choose between sockets rounded in plan to fit the finger (1) and the outside face edge
  rounded along the cut (2), he chose 2, then: "wait I meant BOTH joint edges only not the corner".
- Shown that at 1/4 in on both faces (fingers became round bars): "nonono look at the pictures I
  am giving you", with two photographs of finished boxes on a wall, then: "CORRECTION: it is not
  a 1/4" roundover. It is a Whiteside #1980 Pilot Roundover with a 1/8" radius".

### What the photographs show (enlarged five times)

- Each finger end on a side panel is a rounded rectangle of end grain with a shadowed groove
  around it; the inner corners have a radius of about a quarter of the finger's width.
- The end finger's edge against the back or front panel is straight.
- The faces between the joints are flat.

### What was built

- `ROUNDOVER_RADIUS` 0.25 to 0.125, and the outside-face rounding along every internal cut.
  A hidden-window render of his saved box at the photographs' angle shows the same rounded
  rectangles with a groove around each. Model 14.7 ms, one frame 4.5 ms, 14,052 triangles
  (8,452 before) for the starting 40 in box.

### Tried and rejected

- Reading the red lines as plan corners only (sockets rounded to fit): not what he meant.
- 1/4 in on both faces: round bars. The radius came from the label on his January drawing,
  which is not the roundover's radius.

### Open

- Settled in v1.64. Told that the model's socket corners were 1/16 in (his Router Bit field is
  0.125 in) and that a 1/8 in finger edge left a crescent in each, Joel said: "I DO want 1/8 \"
  round over not 1/16. Render this now here for me to see in this Claude page".

### v1.65: the finger's own tip (what Joel meant all along)

- After v1.64 Joel marked the seams in yellow twice. First, lines along the sides of each finger
  and tab end on both faces: "No you are still missing several rounded edges". Then, painted
  over a close-up of one finger end, a U along its left side, bottom and right side, inside the
  striped end grain: "Dude no,- please really think about what I am asking. See you missed the
  yellow sides. Why is this so hard".
- Meaning: at every seam BOTH shoulders are round, the socket's face edge and the finger's own
  tip edge. "BOTH joint edges only not the corner" said this on the first day; I read it as both
  panels and built only the socket side. The reading I had set aside was the right one.
- Built: tip rounded by 1/8 in along its seated sides and its inside-face edge, corner edge
  square, end finger's free side square. Which tool makes the tip's side edges on the real box
  was not asked; a router riding the face cannot reach them.
- After the v1.65 picture Joel gave the rule in one line: "BOTH rails get the roundover
  treatment. Just leave the actual resulting corner unrounded". So "BOTH" is both rails: on
  either face of the box, the socket's edges belong to one rail and the finger ends to the
  other, and both are round. Checked on his saved box: all four rails carry rounded finger
  ends (6, 6, 4, 4), rounded feet and corner sweeps, and the corner edge is wood to within
  0.004 in at all four corners.
- Still different from that rule, not built: the foot of each gap on the inside face (the box's
  inside corners), and the one corner of each outermost socket, which keeps a miter.
- Then, on his first marked picture with a red line added along the box's corner edge: "See
  yellow should be round but red lines not rounded do you get it now". To my restatement
  "Yellow seams round, the red corner edge square" he answered: "YES! Memorize this and bake it
  into the box creator render. But also memorize this because i want this performed by the cnc
  itself when rails are cut from Box Creator".
- v1.66: the one corner of each outermost socket now turns in a curve like the rest (`foot_at`
  in `_rail` also covers a gap that runs out to the rail's own edge). Model 31.0 ms, 32,628
  triangles for the starting 40 in box. At his marked view v1.64 barely shows the side seams as
  round; v1.65 and v1.66 show them as valleys.
- The CNC roundover is not started. It reverses the January decision ("manual roundover", cut
  files square).
- Told that the seams inside the box were still drawn square, Joel settled it: "The box's inside
  corners - DO NOT ROUND" and "corner edge: DO NOT ROUND".
- v1.67. Probing his saved box 0.004 in from each line found two departures. Inside: 16% of
  each inside corner line was empty, small holes left where the top and bottom rails' root
  corners stopped one radius short of the inside face; with a Glue Gap of zero they now run the
  full thickness, and all four lines are whole with nothing counted twice. Outside: 62% of each
  corner edge was missing in v1.65 and v1.66, because the finger end's side rounding and the
  roundover along the finger's length each took 1/8 in beside every seam and added up. Now the
  side rounding stops at the lengthwise roundover's arc, 30% is missing (0.19 in per seam, the
  valley running out through the edge, as his photographs show at each seam), and the edge is
  square along each finger and tab. The first try showed a crease down each side of the finger
  end: the shading was blending the side with the lengthwise roundover, which now meet at an
  angle of up to 90 degrees; the blend limit for finger ends went from 0.6 to 0.85. Model
  29.7 ms, 32,348 triangles for the starting 40 in box.
- Lesson: when Joel marks a picture, the marks sit on the surface he means. His yellow was on
  the end grain, mine was looking at the panel beside it.

### v1.64: socket corners at 1/8 in

- `_rail` rounds its outline's inside corners to the larger of the machine bit's radius and
  `ROUNDOVER_RADIUS`. That alone left a crescent at the face: in the outer 1/8 in of the stock
  the two rounded face edges met in a square miter while the finger's corner was round.
- `_corner_sweep` carries the rounded face edge round the corner: the cut's arc is 1/8 in at the
  groove's bottom and 1/4 in at the face about the same center, as a pilot of 3/32 in radius
  following a 1/8 in corner would leave it (the pilot's size is from memory of the bit, not
  checked). Five flat-sided quarter-disc pieces, 18 degrees apart, and a block behind them;
  `Solid.turns_about` shades the five as one curve.
- A corner at the open end of a rail's outermost gap, and a corner whose finger and gap have
  different face radii (fingers under 1/4 in wide), keep the miter.
- Starting 40 in box: model 25.1 ms (14.7 before), one frame 5.3 ms, 23,652 triangles, 437 solids.
  Most of the model's time is the per-wall loop in `_mesh`.
- Not raised with Joel beyond one sentence: the cut files are unchanged, so with a 1/8 in machine
  bit the real socket corner is 1/16 in unless he cuts the joints with a 1/4 in bit.

## 2026-12-20 — BUILD WOOD VIEW: zoom

Landed as v1.62, after Joel asked why the 1/4 in finger roundover (v1.61, from the pop-out
session) did not show.

- Cause, measured: the roundover is drawn, but the preview shows his 14 x 14 x 2.5 in box at
  about 18 pixels per inch, so a 1/4 in radius is about 4 pixels; about 12 in the large window.
- Joel chose "Add zoom". Scrolling zooms on the spot under the pointer, 6% per scroll unit, 1 to
  12 times. Hidden-window check: 12 scroll events of 3 units reach 9.2 times; one frame at that
  zoom takes 4.7 ms in the preview and 15.7 ms at 1,000 by 860 at 12 times; dragging while
  zoomed turns the box, slower by the zoom; double-click resets angle and size.
- A picture zoomed 2 times differs from the same view drawn at twice the size by 0.57 of 255.
- Not checked on screen: the feel of two-finger scrolling on the trackpad, and its direction.

## 2026-12-20 — WOOD VIEW POP-OUT: finger roundover (v1.61)

Joel saw the large Wood view on screen ("it looks fucking amazing") and asked for the finger
joints to be shown as he finishes them.

### Joel's decisions

- He rounds the finger joints' edges with a handheld trim router after the CNC cut, always. "You can
  assume that I will ALWAYS do this, so it does not need to be an optional setting."
- The bit is a 1/4 in roundover bit. Found in his records and confirmed by him ("YES you found it"):
  the drawing `PROJECT CLOSET/new roundover profile.jpg` (2026-01-21) is labeled "new roundover
  profile allows for 1/4" roundover inside profile", and the January plan written with Gemini says
  the fingers are rounded over by hand with a roundover bit.
- Which edges: shown a close-up of one corner with two arrows (1 the box's outside corner, 2 where a
  finger seats in its socket), he chose "Finger seats (2)": each finger's two edges on the box's
  inside face, rounded before glue-up. He also answered that the router does not touch the front
  and back panels. The box's outside corners stay sharp.

### What was built

- `ROUNDOVER_RADIUS = 0.25` in `box_model.py`. A finger edge that seats in a socket is rounded by
  that, or by the socket's corner radius where a large machine bit makes that greater, and by no
  more than the stock's thickness or the finger's width has room for. Before v1.61 the finger was
  rounded by the machine bit's radius (1/8 in with the 1/4 in bit), which is what the Woodcraft
  stills in the project root show.
- With Joel's saved settings (14 by 14 by 2.5 in, 0.5984 in stock, 1/8 in machine bit, no glue gap)
  the fingers are 0.5 in wide, so each is an exact half-round, the January "Half-Round Box Joint".
- The socket's corners keep the machine bit's radius, so a crescent of space is left in each socket
  corner: about 0.05 in across with a 1/4 in machine bit, about 0.08 in with Joel's 1/8 in bit. This
  is what the two radii give; Joel has not said whether his finished boxes show it.
- Rails lose 0.06 to 0.1 cubic inches to the roundovers; the triangle count (8,452 for the starting
  box) and the frame time are unchanged.

### Open

- Joel has seen a rendered close-up, not the running app, with the roundover.

## 2026-12-20 — BUILD WOOD VIEW: wood picture only, raised Enlarge button

Landed as v1.60.

- Joel's words, with a screenshot of the preview's controls: "Remove 'sketch' option. And
  accordingly, 'wood' label is unnecessary because that will be the only rendering. Keep
  'Enlarge' button but make it a skeuomorphic button".
- Calls made without asking: the Sketch view's code and the window's use of matplotlib were
  removed, since nothing reaches them once the switch is gone (git keeps them at 2d3ed19); with no
  graphics card the preview is now empty with a note, where it used to fall back to the sketch.
  The button is a neutral light key (rim, domed face lit from above, shadow beneath), 100 by 28.
- Checked in a hidden window: one raised button and no switch, the picture appears and follows
  the form, press and release opens the large window, a second press keeps the same one, a
  release outside the button opens nothing, matplotlib is not loaded, the settings file is not
  written. Not seen on screen: the button's label is Tk text, so its exact look over the face
  was judged from a Pillow drawing in the same font.

## 2026-12-20 — BOX MAKER OTHER USES: hinged lid (v1.56)

Joel asked for five other things the app could make with minor changes, then whether a hinged lid
would be easy, then said "Add hinged lid".

### Offered and not built

- Shadow box frame, lightbox, shelf cabinet or display niche, open tray or drawer (a "no front
  panel" switch), a case with a round opening. Joel took up none of them.

### How the lid works

- The front panel is left unglued. Its plug is cut smaller by the Lid Gap on every side; the back
  panel keeps its own rim.
- Swing clearance, with the hinge pin at the outside corner where the lid's outer face meets the
  box's side (the position that needs the most room): least gap = wall - fit - sqrt(wall^2 - stock^2),
  where wall = span - stock, span is Height for a top or bottom hinge and Width for left or right,
  and fit is Shrink Lid Fit.
- On 15 mm stock: a 40 in span needs 0.0044 in, a 3 in span needs 0.074 in. The starting gap of
  1/16 in clears any span above about 3.4 in.
- In the model the lid's hinge edge stays at span/2 and its far extreme, open 30 degrees, is the far
  rim's inside corner.

### Decisions (mine unless stated)

- No hinge screw holes. The front panel is cut inside face up, so the router cannot reach the outer
  face where the hinge sits, a through hole in the half-thickness rim would show, and the app does
  not know a hinge's hole spacing. I had told Joel pilot holes would be cut and corrected that.
- Lid Gap starts at 1/16 in; the Wood view shows the lid open 30 degrees; a gap too small stops the
  run and names the least that works; the switch is off to start with.
- The Sketch view and the Blender scripts still show the panel shut.

### Traps told to Joel

- The lid's rim is half the stock thick (7.5 mm on 15 mm plywood): hinge screws there must be
  shorter, or the leaf must reach the full-thickness center.
- A hinge set into a side panel's top edge screws into edge plies.
- A 40 by 40 in lid in 15 mm birch weighs about 23 lb before the window is cut; a large lid wants a stay.

### Photographing the window without taking the screen

- Start the window from a script, find its window number with a short Swift program
  (`CGWindowListCopyWindowInfo` filtered by process id), then `screencapture -x -o -l<number>`.
  `Quartz` is not installed in the project's `venv`.
- macOS moves a window placed off screen back on: `+4000+200` became `+1688+200`, so the window
  showed at the screen's right edge for about 7 seconds per capture.

### Open

- The v1.56 master layout has not been opened in Carbide Create.
- The enlarged Wood view was not looked at with a hinged lid (same model as the small view).

## 2026-12-19 — WOOD VIEW PHOTO GRAIN

Landed as v1.57: the Wood view's faces show grain from a photograph of a sheet.

### Joel's decisions

- Asked which picture to use, he chose "Use the January picture": `Baltic Birch Plywood Texture
  63.5x40.tiff` in `25-033 Trivision Kinetic Sculpture/Blender Files/` (5,115 by 3,613 pixels, saved
  from Photoshop on 2026-01-30, no camera data in the file). It was found on his Mac; he was not
  asked to shoot one.
- 2026-12-20: asked again whether a grain-only copy may be published in the public repo, with the
  note that it is right only if the picture is his own photograph, Joel answered "Publish it".
  The tile went into the repo as `CNC Plans/birch_face.jpg` in v1.59. It carries no camera or
  location data, only the inches it covers.
- Two questions asked with the first one came back unanswered on 2026-12-19, so the cautious choice
  was taken for each then:
  - May a grain-only copy go in the public repo? Not answered, so the tile is kept outside the repo.
    The file's own data does not say whether the picture is Joel's photograph or a stock texture.
  - How much wood does the picture show across? Not answered; 63.5 in is used, from the file's name.
    At that size the oval figures are about 5 in long on the box. At 300 pixels per inch (the figure
    stored in the file) the picture would be 17 in across and the figure 3.7 times smaller.

### Where the tile is

- `~/Library/Application Support/JLS CNC Box Creator/birch_face.jpg`, 496 KB, 2,048 by 1,447 pixels,
  covering 56.7 by 40.0 in (the picture less a 12% margin used to hide the seam). Joel's
  `cnc_generator_settings.json` names it as `wood_photo`.
- To change the picture or its size: `cd "CNC Plans" && ../venv/bin/python3 wood_view.py <photo>
  <inches across> <tile to write>`, then reopen the app.

### Measurements (Joel's MacBook, Apple M4 Max, preview 373 by 320 pixels)

- One frame of the starting 40 in box: 4.4 ms with the photograph and 4.5 ms without, after v1.55's
  faster drawing; before that merge, 13.6 to 13.9 ms with and 13.8 to 14.0 ms without.
- Making the tile from the 55 MB picture: 0.26 s, once. Loading it when the Wood view starts: 6 ms.
- The photograph changes a face by about 6 of 255 per pixel and the average birch color by about
  2 of 255; cut edges are unchanged to the last digit.

### How it works, where the code does not say why

- The tile stores each spot divided by the average of the wood within a fifth of the picture, less
  one. Uneven light and the camera's color cast drop out, and the view keeps the birch color that was
  matched to Joel's stills. Broad light and dark bands wider than that are lost with the uneven light.
- The seam is hidden by folding a margin over the opposite side with a blend that keeps the contrast
  (a plain cross-fade leaves a soft band).
- Faces of inner plies (pocket floors, rabbets) take the photograph too, along that ply's grain.

### Traps

- A copy of the app already open when the settings file gains `wood_photo` holds the old settings
  in memory: pressing Generate in it rewrites the file without the key. Quit and reopen first.
- Pushing main for v1.57 also sent up the hinged lid commit (v1.56, `c53a7ff`), which another
  session had left on main unpushed.

### Tried and failed

- `patch` is a reserved word in the shader language; a variable of that name stops the shader loading.
- Opening the app twice in one Python process for a hidden-window check hangs in Tk's `update` on
  the second window. One process per check works.

## 2026-12-19 — BUILD WOOD VIEW: joinery review

Joel asked whether the joinery logic works at every size and proportion. No code was changed.

### Measurements (v1.54 code, 15 mm fingers and 15 mm stock unless stated)

- Joint sweep: 124 depths (0.13 to 96 in) x 16 finger widths (1 to 300 mm) x 8 stocks (3 to 25.4 mm)
  x 9 glue gaps (-0.25 to 25.4 mm). 113,372 boxes built, 28,656 refused by the form's size checks.
  Each finger of the top rail was measured against its socket in the side rail, at both ends.
- With a glue gap from zero up to less than the finger width drawn, and 3 or more fingers and gaps:
  63,603 of 63,877 joints correct (half the glue gap each side of every finger, none at the two
  outer edges, same count on both parts, symmetric front to back). The other 274 had a gap within
  0.5% of the finger width, which rounds the finger away at four decimals.
- Full builds: 22 widths x 22 heights (1.3 to 200 in) x 13 depths x 3 stocks, plain and with every
  feature on: 37,752 boxes, no crash. Each was refused with one sentence, passed the layout check,
  or was reported as too big for a sheet. Width and height do not enter the joint.
- Finger count rule: depth / finger width asked, rounded, and an even count is raised to the next
  odd one. One finger (a butt joint) below a ratio of 1.5; 3 fingers and gaps from 1.5 to 3.5; 5
  from 3.5 to 5.5. Finger width drawn against asked: 0.50 to 1.16 with 3, 0.70 to 1.10 with 5,
  0.79 to 1.07 with 7.
- Limits that follow: a butt joint below 0.886 in deep; a 1/8 or 1/4 in bit always fits; a 3/8 in
  bit does not fit between 0.886 and about 1.1 in deep (the gap between the two fingers is the
  finger width plus the glue gap). Safe rule: finger width asked at least twice the bit.
- Glue gap at or above the finger width: 15,846 boxes written with fingers missing or inside out
  under "layout check passed"; 820 stopped with "TOP EDGE NOT STRAIGHT". 0.5 typed with inches
  chosen on a 2.5 in deep box removes the middle finger and halves the outer two.
- Shrink Lid Fit 200 mm on a 14 in box writes a front plug -2.93 in wide under "passed"; -20 mm
  removes the step.

### What it means

- Nothing new in kind: these are the December review's open findings CNC-102 (glue gap) and
  CNC-106 (finger width, shallow depth, bit, Shrink Lid Fit). This pass adds the limits above.
- About 60 lines in `generate_perimeter_with_fingers` draw fingers along a part's top and bottom
  edges; no part asks for them.

### Open

- Joel said "Add the checks" on 2026-12-20; landed as v1.58. Glue Gap below zero or at half a
  finger's drawn width or more is refused; a butt joint and a bit wider than the narrowest cut
  each build with a warning. Checked against the sweep's rows: of 57,808 boxes the new rule
  accepts with three or more cells, none had a wrong joint, and the narrowest-cut formula matched
  the measured outline within 0.0001 in on all of them; 38,932 rows are now refused.
- Calls made without asking: the ceiling is half a finger (the December review's figure; Joel may
  want a lower one), and the shallow box and the bit are warnings so a run still writes files (a
  butt joint can be wanted, and a second, smaller bit can cut the joints).
- Joel said "Add them" for the rest of CNC-106; landed as v1.59. Measured first on a 14 x 14 x
  2.5 in box with the Glue Gap at zero: Finger Width 0.01, 0.1 and 0.2 mm stopped the run with
  "TOP EDGE NOT STRAIGHT", 0.3 mm and up built. Shrink Lid Fit of -15 mm or less built with a rim
  of zero or less, and 163 mm or more built with a plug of negative width; a hinged lid's Lid Gap
  of 7 in did the same. All are now refused by name. The Finger Width floor is 1 mm, the December
  review's figure.

## 2026-12-19 — WOOD VIEW POP-OUT

Built and landed as v1.55: an Enlarge button beside the Sketch / Wood switch opens the Wood view in
its own resizable window.

### Joel's decision

- Shown one picture (the button to the right of the switch; a window titled "Wood view", 1,000 by
  860 to start, resizable, drag to turn, following the form) and asked yes or no: "Yes, build it".

### Measurements (Joel's MacBook, Apple M4 Max, macOS 26.2, Python 3.12, the starting 40 in box)

- Before any change, one frame at 1,000 by 860 drawn at double size took 73 ms. The graphics card's
  share, including reading the picture back, was 3 ms. The rest was arithmetic on the picture in
  numpy: reducing the double-size picture 52 ms, laying it over the background 14 ms, blurring the
  wall shadow 5 ms.
- With Pillow doing the reducing and the laying-over in whole numbers: 15 ms at 1,000 by 860,
  28.5 ms at 1,728 by 1,050, and 4.6 ms at the preview's 373 by 320 (13.6 ms before).
- Against the old pictures at 373 by 320 over nine angles: the largest difference is 2 levels of
  255, and 0.33% of values differ at all (pixels on the box's outline, where rounding differs).
- In the hidden-window check, one drag step at 1,000 by 860, drawn and handed to Tk: median
  18.7 ms, worst 21.3 ms. One frame at 1,400 by 900: about 25 ms. Opening the window: 52 ms.
- A second graphics device in a running app starts in 3 ms (the first takes about 0.6 s).
- The hand-over to Tk was timed with the window hidden; on screen Tk also has to paint the picture,
  which a hidden window cannot measure.

### What the build does that the brief did not spell out

- The large view starts at the angle the small view is turned to; after that each turns on its own.
- The same sweep of the mouse across the picture turns the box the same amount at any picture size.
- In a picture taller than wide the box is fitted to the width, so a narrow window does not crop it.
- The large view follows the form with Sketch chosen in the app too, and shows a form mistake or a
  left-out feature in a strip over the picture's bottom edge, only while there is one.
- Above 2,400,000 points (larger than a 16 in MacBook's whole screen) the picture is drawn at its own
  size and not at double, to bound time and graphics memory.

### Tried and failed

- A numpy version that summed whole numbers and reused arrays gave pictures identical to before but
  still took 37 ms at the large size.
- Tk does not lay out the app's inner widgets while the window is withdrawn: the switch, the button
  and the preview all report 1 by 1. The check reads the sizes Tk will ask for and the packing order.
  A withdrawn `Toplevel` does report its own size after `geometry(...)`, so resizing is checked for real.
- The closed window's graphics device was destroyed but its Python objects stayed alive, held by the
  Tk callback on the window's note text. `WoodWindow.destroy` now removes that callback; the check
  confirms the renderer and device objects are freed.

### Open

- Joel has not yet seen the large window on screen; everything above was checked with hidden windows.

## 2026-12-19 — BUILD WOOD VIEW

Built and landed as v1.53. The Wood view entry below this one records the request and Joel's choices.

### Joel's decision in this session

- Asked which drawing route he wanted, with the Wood view finished and passing on OpenGL (`moderngl`):
  he chose "Port to Metal, then land". The drawing was rewritten for the `wgpu` package (0.33.0) and
  `moderngl` and `glcontext` were removed from the project's Python environment.

### Measurements (Joel's MacBook, Apple M4 Max, macOS 26.2, Python 3.12, preview 373 by 320 pixels)

- The starting 40 in box with a 36 in window: model and mesh 9 ms, 8,452 triangles.
- One frame, drawn at double size and reduced: OpenGL 11 to 12 ms, Metal 13.5 ms. A change typed in
  the form reaches the picture in about 24 ms.
- Starting the graphics device, once per launch: OpenGL about 30 ms inside the app, Metal about 0.6 s
  plus 0.2 s for the first picture. The window therefore opens first (ready in about 0.2 s) and the
  Wood view appears about 0.8 s later.
- The Metal pictures match the OpenGL ones: mean difference 0.014 of 255 per channel over ten
  renders, 0.02% of pixels differing by more than 8.
- Colors measured in Joel's front-on still, scaled so its wall matches the app's background: the
  bezel face reads about (235, 200, 154) and a side in shade about 0.64 of the face. The Wood view's
  face reads about (225, 196, 151) and a side turned 44 degrees about 0.76 of the face.

### What the model does that the brief did not spell out

- Front to back the assembled box measures Depth plus one stock thickness: the rails are as deep as
  Depth and the front and back panels each stand half the stock proud. The brief said the outer size
  equals the form's Depth; the engine's parts say otherwise, and the test asserts what the parts say.
- The rounded corner at a finger's root and the rounded corner of the socket it sits in both reach
  into the glue gap and would overlap there. The top and bottom rails' root corners stop one radius
  short of their inside face, which leaves that spot to the side rail.
- Both cleats are shown hooked together on the back, as they hang.

### Tried and failed

- Tk 8.6.13 cannot show a Retina-resolution picture: `image create nsimage` does not exist in it. The
  Wood view is shown at standard resolution, like the sketch.
- Mouse events made with `event_generate` are not delivered to a withdrawn window. A hidden-window
  check calls the handlers directly and confirms the bindings exist.
- A message to the session that started this one could not be delivered: it was archived.

### Open

- Offered to Joel, not built: a photograph of his own Baltic birch sheet as the face texture. (The
  larger pop-out was built in v1.55; see WOOD VIEW POP-OUT above.)

## 2026-12-19 — RENAME CNC BOX CREATOR

### The folder rename

- The project folder is now `26-005 CNC Box Creator` (Joel's choice: the old name with its first two
  words removed, nothing else changed).
- Joel's decisions: the GitHub repo keeps the name `CNC-boxcreator`; the inner folder holding the
  McTell box plans keeps its name.
- What a folder rename breaks here, and what was done:
  - the Python environment stores its own path in 13 text files (`venv/bin/*`, `venv/pyvenv.cfg`):
    replaced in place, `pip` and `test_gen.py` then ran clean;
  - the Mac app's launcher has the project path compiled in: rebuilt with `CNC Plans/make_mac_app.sh`
    (macOS asks Joel once for folder access after every rebuild);
  - git worktrees: `git worktree repair` from the main checkout, naming each worktree's new path;
  - the home shortcut `~/cnc-boxcreator` was repointed;
  - Claude's saved notes for the project are keyed by folder path and were moved to the new key;
  - the overseer's catalog was regenerated by its own refresh script.
- The app must be quit before the folder moves: the open app keeps the old path in memory.
- A Claude session working inside the folder loses its working folder when the folder is renamed,
  and Claude Desktop asks Joel to trust the renamed folder before a new session can start there.
- Left alone: two build logs from the January app in `PROJECT CLOSET/build/` still contain the old
  path as text.
- No tracked file changed for the rename.

### The Wood view (being built in the session BUILD WOOD VIEW, branch `claude/wood-view-*`)

- Joel's request: an alternative to the colorful sketch that looks like his real boxes: Baltic birch,
  the actual joints modeled, true thickness and proportions, a 3D object he can rotate freely, no
  wait, no Blender.
- Joel's decisions:
  - it lives inside the app where the sketch is, behind a Sketch / Wood switch. He chose this over
    the suggested large separate window drawn with web 3D, knowing the preview area is small;
  - live view only, no saved copy with each run's files;
  - assembled only, no slider that pulls the parts apart;
  - "Build it", including one added package (`moderngl`).
- Approach: 3D parts are made from the outlines the engine already computes (new `box_model.py`),
  drawn off screen by the graphics card (new `wood_view.py`) and handed to the Tk window. Cuts that
  go part-way (rabbets, pockets, hatch shelves) are stacked slices of the outline. Inside corners
  are rounded to the cutter's radius in the picture only; SVG output stays nominal.
- Later the same day Joel asked why a new feature should sit on OpenGL, which Apple deprecated,
  and chose Metal: the drawing uses the `wgpu` package (0.33.0, 2.8 MB build for Apple Silicon,
  needs Python 3.11 or later) in place of `moderngl`. OpenGL had been proposed first for its
  114 KB package and least code.
- Stop rule: a small proof inside the real app comes first. If off-screen drawing through `wgpu`
  will not start, the build stops and asks Joel; there is no approved fallback.
- Measurements (default form values, Joel's MacBook, Python 3.12, 2026-12-19):
  - all part outlines: 0.2 ms; a full build of all 30 output files in memory: 1.5 ms;
  - the preview area is 373 by 320 pixels;
  - default stock is 15 mm, primary cutter 6.35 mm (corner radius 3.175 mm);
  - `moderngl` 5.13.0 has a build for Python 3.12 on Apple Silicon (114 KB); `glcontext` 3.3.0 too;
  - macOS 26.2 still ships the OpenGL framework, which Apple deprecated in favor of Metal.
- Baltic birch ply counts used for the edge stripes: 6 mm 5 plies, 9 mm 7, 12 mm 9, 18 mm 13
  (retailer pages agree; 15 mm 11 follows the same step of two plies per 3 mm). Face plies are
  thinner than core plies (about 0.8 mm against about 1.4 mm). Counts vary a little by mill.
- What the stills of the real boxes show, to match: ply stripes on every cut edge; three finger
  joints per corner with rounded socket ends and darker striped finger ends; the bezel set inside
  the rails; rounded window corners; pale warm birch with a satin finish.
- Reference video (H.264 copy): https://media.joelsilverman.com/Deepdene%20Swan%20Website%20Loop%20v2.mp4

### Tried and failed

- The app's built-in browser pane would not play the video (neither the HEVC file nor the H.264
  copy loaded while the pane was hidden). Frames pulled with `ffmpeg` straight from the H.264
  address worked.
- The Claude extension in Chrome was not connected at the time; Joel has since signed it in.

### Open

- The Wood view build itself.
- Offered to Joel, not included: a larger pop-out of the Wood view; a photograph of his own Baltic
  birch sheet as the face texture.
- Suggested: a skill for renaming a project folder, since the same repairs recur across projects.
