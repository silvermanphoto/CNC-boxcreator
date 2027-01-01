#!/usr/bin/env python3
"""
Acceptance tests for the generator's engine (box_build, box_parts, sheet_layout, box_model),
reached through cnc_generator, which re-exports them. One test per review finding that
changed the output or the form's checks, then the Wood view's: its 3D model, and one
picture drawn off screen by the graphics card. Builds in memory and writes nothing to the
project. No window opens; one test (CNC-33) loads the window's code to call its unit
switch on stand-in fields.

Run:  ../venv/bin/python3 test_gen.py     (from the "CNC Plans" folder)
"""
import contextlib, io, os, re, json, copy, sys, math, tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import cnc_generator as C
import box_parts
import sheet_layout

# A representative CONFIG (14x14x2.5", 15.2mm stock, 13x13 window). Mirrors the v134 output.
BASE = {
    "STOCK_THICKNESS": 15.19936, "TOOL_D_PRIMARY": 3.175, "FIT_TOLERANCE": 0.0,
    "TARGET_FINGER_WIDTH": 15.2, "TOTAL_WIDTH": 355.6, "TOTAL_HEIGHT": 355.6, "BOX_DEPTH": 63.5,
    "WINDOW_ENABLED": True, "WINDOW_WIDTH_IN": 13.0, "WINDOW_HEIGHT_IN": 13.0,
    "FRONT_RABBET_WIDTH": 0.0, "BACK_RABBET_WIDTH": 0.0,
    "FRONT_RABBET_DEPTH": 0.2992, "BACK_RABBET_DEPTH": 0.2992,
    "MOTOR_POCKET_ENABLED": False, "CLEATS_ENABLED": False,
    "HATCH_ENABLED": False, "BOTTOM_HATCH_ENABLED": False,
}


def build(cfg, problems=None):
    """The master layout for one settings dictionary, built the way the app builds it."""
    b = C.build_all(cfg, "TEST")
    if problems is not None:
        problems.extend(b.layout_problems)
    return b.files[b.master_key]


def part_boxes(svg, suffix="_OUTSIDE_CUTS"):
    """Each part's outline box on the master layout, by path id."""
    out = {}
    for d, tf, pid in re.findall(r'<path d="([^"]*)" [^>]*transform="([^"]*)" id="(\w+' + suffix + r')"', svg):
        out[pid] = C.outline_box(d, tf)
    return out


def assert_no_overlap(svg, label):
    parts = part_boxes(svg)
    assert parts, f"[{label}] no parts parsed"
    for k, v in parts.items():
        assert v[0] >= -1e-6 and v[1] >= -1e-6, f"[{label}] {k} off-sheet at ({v[0]:.3f},{v[1]:.3f})"
    ks = list(parts)
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            A, B = parts[ks[i]], parts[ks[j]]
            assert (A[2] <= B[0] + 1e-6 or B[2] <= A[0] + 1e-6 or
                    A[3] <= B[1] + 1e-6 or B[3] <= A[1] + 1e-6), f"[{label}] overlap {ks[i]} x {ks[j]}"
    print(f"  PASS [{label}] C1: {len(parts)} parts, on-sheet, no overlap")


def run_test():
    # C1: exact repro of the shipped v134 configuration.
    assert_no_overlap(build(copy.deepcopy(BASE)), "v134-repro")

    # C2/C3/H2: cleats + rear hatch on (nested lid path + mixed-content routing).
    cfg = copy.deepcopy(BASE)
    cfg.update({"CLEATS_ENABLED": True, "HATCH_ENABLED": True,
                "HATCH_WIDTH_PCT": 50.0, "HATCH_HEIGHT_PCT": 33.0, "HATCH_RAISE_IN": 0.0})
    svg = build(cfg)  # C3: must not raise NameError
    print("  PASS [hatch+cleats] C3: generation completed")
    assert_no_overlap(svg, "hatch+cleats")

    # C2: the back-panel hatch opening -> INSIDE WINDOW (through); shelf -> RABBET (pocket).
    assert any("BACK" in k for k in part_boxes(svg, "_INSIDE_WINDOW")), "C2: no BACK through-cut path"
    assert any("BACK" in k for k in part_boxes(svg, "_RABBET")), "C2: no BACK rabbet path"
    print("  PASS [hatch+cleats] C2: back hatch opening and shelf routed to distinct toolpaths")

    # H2: cleat countersinks route to a pocket path of their own, not the through-HOLE path.
    assert len(part_boxes(svg, "_COUNTERSINK")) == 2, "H2: no cleat pocket path"
    print("  PASS [hatch+cleats] H2: cleat countersinks in a pocket path")

    # M1: the real layout verifier agrees the master is clean.
    ok, report = C.verify_dimensions(svg, C.CONFIG)
    assert ok, f"M1: verify_dimensions failed: {report}"
    print(f"  PASS [M1] verify_dimensions: {report}")

    test_cnc01_no_lid_in_back_panel()
    test_cnc02_flush_fingers()
    test_cnc02_rear_hatch()
    test_cnc02_bottom_hatch()
    test_cnc04_nested_lid_routing()
    test_cnc202_cnc207_access_lids()
    test_cnc201_back_panel_is_cut_from_both_faces()
    test_cnc203_pedestal_seats_under_its_top()
    test_cnc208_bench_sockets_are_one_glue_gap_wider()
    test_cnc209_parts_past_the_machine_reach_are_named()
    test_cnc206_one_layout_for_each_toolpath()
    test_cnc05_sheet_edges()
    test_cnc06_bottom_rail_checks()
    test_cnc10_rear_hatch_checks()
    test_cnc11_oversize_parts()
    test_cnc210_parts_keep_to_one_half_of_a_sheet()
    test_cnc12_motor_pocket_fits_motor()
    test_cnc13_nesting_clearance()
    test_cnc14_cleat_holes_symmetric()
    test_cnc19_preview_hatch_matches_cut()
    test_cnc39_cnc40_motor_holes_and_center()
    test_cnc44_one_blender_script()
    test_cnc211_blender_script_keeps_the_selection()
    test_cnc212_blender_window_is_cut()
    test_cnc213_blender_box_is_as_deep_as_the_real_one()
    test_cnc28_sheet_margins()
    test_cnc31_layout_check_measures_rectangles()
    test_cnc34_page_spans_every_sheet()
    test_cnc29_impossible_sizes_are_refused()
    test_cnc30_starting_values_keep_the_rear_panel()
    test_cnc33_unit_switch_tracks_blank_fields()
    test_cnc215_closing_keeps_an_unfinished_design()
    test_form_state_reads_only_the_fields_in_play()
    test_form_state_readouts()
    test_codex_review_of_the_one_page_window()
    test_cnc37_window_warnings_state_what_is_left()
    test_cnc38_form_mistakes_are_plain_sentences()
    test_cnc41_short_box_leaves_cleats_out()
    test_cnc32_bottom_panel_errors_surface()
    test_cnc35_failed_run_leaves_no_folder()
    test_cnc107_a_failed_layout_check_marks_the_folder()
    test_cnc101_motor_x_stays_on_the_rail()
    test_cnc102_glue_gap_is_kept_under_half_a_finger()
    test_cnc103_rear_panel_clears_the_cleat_body()
    test_cnc106_shallow_box_is_named_a_butt_joint()
    test_cnc106_router_bit_is_checked_against_the_joint()
    test_cnc106_finger_width_has_a_floor()
    test_cnc106_lid_fit_keeps_a_rim_and_a_plug()
    test_cnc36_crooked_edge_stops_the_run()
    test_cnc42_finder_label_takes_the_path_as_an_argument()
    test_wood_triangles_cover_their_outline()
    test_wood_model_sizes()
    test_wood_inside_corners_are_rounded_in_the_model_only()
    test_wood_fingers_fill_their_sockets()
    test_wood_fingers_are_rounded_over_by_hand()
    test_wood_face_edges_are_rounded_along_each_internal_cut()
    test_wood_view_draws_off_screen()
    test_wood_view_is_fast_enough()
    test_wood_view_draws_at_any_size()
    test_wood_view_zooms_on_the_pointer()
    test_wood_view_turns_about_the_right_spot()
    test_two_fingers_do_what_they_do_in_blender()
    test_wood_face_photograph()
    print("--- Hinged lid ---")
    test_joint_roundover_is_in_the_cut_files()
    test_hinged_lid_cut()
    test_hinged_lid_gap_lets_it_swing()
    test_hinged_lid_stands_open_in_the_model()
    print("--- Table Creator ---")
    test_table_builds_and_its_layout_passes()
    test_table_joints_have_no_dogbones()
    test_table_parts_meet_without_overlap()
    test_table_form_mistakes_are_refused()
    test_table_generate_writes_a_table_folder()
    test_table_draws_off_screen()
    test_table_styles_build_and_pass_the_layout_check()
    test_cnc204_a_frame_top_is_screwed_to_both_trestles()
    test_table_styles_parts_meet_without_overlap()
    test_table_styles_joints_are_filled()
    test_bench_joints_are_rounded_with_no_dogbones()
    test_table_styles_refuse_what_cannot_be_built()
    test_table_styles_draw_off_screen()
    test_tilt_bins_off_change_nothing_and_on_build()
    test_tilt_bins_cut_files_mirror_and_have_no_dogbones()
    test_tilt_bins_swing_without_touching()
    test_tilt_bins_dust_slots_in_the_ledge()
    test_play_opens_and_shuts_what_swings()
    test_tilt_bins_refuse_what_cannot_be_built()

    print("ALL ACCEPTANCE TESTS PASSED")


def back_outside_d(svg):
    return re.search(r'<path d="([^"]*)"[^>]*id="BACK_OUTSIDE_CUTS"', svg).group(1)


def test_cnc01_no_lid_in_back_panel():
    # CNC-01: the rear-hatch lid must not also be drawn inside the BACK panel's cell,
    # whether the lid nests in the front window or is packed as its own part.
    cfg = copy.deepcopy(BASE)
    cfg.update({"HATCH_ENABLED": True, "HATCH_WIDTH_PCT": 50.0, "HATCH_HEIGHT_PCT": 33.0, "HATCH_RAISE_IN": 0.0})
    for win in (True, False):
        cfg["WINDOW_ENABLED"] = win
        svg = build(cfg)
        assert back_outside_d(svg).count("M ") == 1, f"CNC-01: stray outline inside the back panel (window={win})"
        ok, report = C.verify_dimensions(svg, C.CONFIG)
        assert ok, f"CNC-01: layout check failed (window={win}): {report}"
    # The guard itself: a second outline planted on the back panel's outside cut must fail.
    d = back_outside_d(svg)
    bad = svg.replace(f'd="{d}"', f'd="{d} M 3 3 h 1 v 1 h -1 z"', 1)
    ok, report = C.verify_dimensions(bad, C.CONFIG)
    assert not ok and "separate outlines" in report, f"CNC-01: guard did not fire: {report}"
    print("  PASS [CNC-01] back panel holds one outline (lid nested and packed); guard rejects a second")



def test_cnc02_flush_fingers():
    # CNC-02 port of the January v1.26 flush fit: finger length is the full stock thickness
    # (the glue gap comes off the finger width only), and the C1 packing overhang matches it.
    cfg = copy.deepcopy(BASE)
    cfg["FIT_TOLERANCE"] = 0.4
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    _, top_d = C.generate_rail_parts("TOP_RAIL", True, False, "T")
    xs = [float(x) for x in re.findall(r'-?\d+\.?\d*', top_d)][0::2]
    stock_in = cfg["STOCK_THICKNESS"] / 25.4
    assert abs(min(xs) - (2.0 - stock_in)) < 1e-4, f"finger tip at {min(xs):.4f}, expected {2.0 - stock_in:.4f}"
    svg = build(cfg)
    assert_no_overlap(svg, "glue gap 0.4 mm")
    x0, y0, x1, y1 = part_boxes(svg)["TOP_OUTSIDE_CUTS"]
    span = max(x1 - x0, y1 - y0)
    assert abs(span - cfg["TOTAL_WIDTH"] / 25.4) < 1e-3, f"packed TOP rail spans {span:.4f} in"
    print("  PASS [CNC-02 fingers] finger ends flush at a 0.4 mm glue gap; packed rail spans the outer width")



def rects(svg):
    return [tuple(float(v) for v in m) for m in re.findall(
        r'<rect x="([-\d.]+)" y="([-\d.]+)" width="([-\d.]+)" height="([-\d.]+)"', svg)]


def circles(svg):
    return [tuple(float(v) for v in m) for m in re.findall(
        r'<circle cx="([-\d.]+)" cy="([-\d.]+)" r="([-\d.]+)"', svg)]


def lid_rects(svg):
    """A lid file's outline and plug as (x, y, w, h), and the outer boundary of its step."""
    outer, plug = [(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)) for xs, ys in
                   (zip(*C.box_model.path_points(d)) for d in re.findall(r'<path d="([^"]*)"', svg)[:2])]
    (boundary,) = rects(svg)
    return outer, plug, boundary


def test_cnc02_rear_hatch():
    # CNC-02 port of the January v1.26 rear access panel: 0.64" lip, four 9/32" holes centered
    # in the back panel's lip, 0.2" lid holes on the same centers, lid file named HATCH_LID;
    # the July H7 lid fit clearance is kept.
    cfg = copy.deepcopy(BASE)
    cfg.update({"HATCH_ENABLED": True, "HATCH_WIDTH_PCT": 50.0, "HATCH_HEIGHT_PCT": 33.0,
                "HATCH_RAISE_IN": 0.0, "FIT_TOLERANCE": 0.4})
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    fb, _ = C.generate_back_panel_parts("T")
    assert "HATCH_LID.vT.svg" in fb and "BACK_PANEL_HATCH_LID.vT.svg" not in fb, sorted(fb)
    (ox, oy, ow, oh), (sx, sy, sw, sh) = rects(fb["BACK_PANEL_HATCH_CUT.vT.svg"])
    assert abs((ox - sx) - 0.64) < 2e-4 and abs((sw - ow) / 2 - 0.64) < 2e-4, "lip is not 0.64 in"
    holes = circles(fb["BACK_PANEL_HATCH_CUT.vT.svg"])
    assert len(holes) == 4 and all(abs(r - 0.140625) < 2e-4 for _, _, r in holes), holes
    assert abs(holes[0][0] - (sx + 0.32)) < 2e-4 and abs(holes[0][1] - (sy + 0.32)) < 2e-4
    (lx, ly, lw, lh), (px, py, pw, ph), _ = lid_rects(fb["HATCH_LID.vT.svg"])
    fit = 0.4 / 25.4
    assert abs(lw - (sw - fit)) < 2e-4 and abs(pw - (ow - fit)) < 2e-4 and abs((px - lx) - 0.64) < 2e-4
    lid_holes = circles(fb["HATCH_LID.vT.svg"])
    assert len(lid_holes) == 4 and all(abs(r - 0.1) < 2e-4 for _, _, r in lid_holes), lid_holes
    dx, dy = sx + fit / 2 - lx, sy + fit / 2 - ly      # lid centered in the shelf
    for (hx, hy, _), (qx, qy, _) in zip(holes, lid_holes):
        assert abs(hx - (qx + dx)) < 3e-4 and abs(hy - (qy + dy)) < 3e-4, "lid and panel holes not concentric"
    svg = build(cfg)
    hole_d = re.search(r'<path d="([^"]*)"[^>]*id="BACK_HOLE"', svg).group(1)
    assert hole_d.count("M ") == 4, "the four lip holes did not reach the back panel's hole path"
    print("  PASS [CNC-02 rear hatch] 0.64 in lip, 9/32 in panel holes, concentric 0.2 in lid holes, routed to HOLE")



def path_of(svg, pid):
    m = re.search(r'<path d="([^"]*)"[^>]*id="' + pid + '"', svg)
    return m.group(1) if m else ""


def test_cnc02_bottom_hatch():
    # CNC-02 port of the January v1.27-v1.28 bottom access panel: opening fixed at 3.395"
    # high, 0.6" lip, 9/32" rail holes 1/4" in from the lip edge, 0.2" lid holes on the same
    # centers, NEMA 17 mount in the lid; the July H7 lid fit clearance is kept.
    cfg = copy.deepcopy(BASE)
    cfg.update({"BOX_DEPTH": 6.1 * 25.4, "FIT_TOLERANCE": 0.4, "BOTTOM_HATCH_ENABLED": True,
                "BOTTOM_HATCH_WIDTH": 3.0 * 25.4, "BOTTOM_HATCH_HEIGHT": 76.12, "BOTTOM_HATCH_X_PCT": 50.0})
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    fbot, _ = C.generate_rail_parts("BOTTOM_RAIL", True, True, "T")
    cut, lid = fbot["BOTTOM_RAIL_HATCH_CUT.vT.svg"], fbot["BOTTOM_RAIL_HATCH_LID.vT.svg"]
    (ox, oy, ow, oh), (sx, sy, sw, sh) = rects(cut)
    stock_in = cfg["STOCK_THICKNESS"] / 25.4
    rail_w = cfg["TOTAL_WIDTH"] / 25.4 - 2 * stock_in
    assert abs(oh - 3.395) < 2e-4 and abs(ow - 3.0) < 2e-4, (ow, oh)
    assert abs((ox + ow / 2) - (2.0 + rail_w * 0.5)) < 2e-4, "opening not centered on the rail body"
    assert abs((ox - sx) - 0.6) < 2e-4 and abs((sh - oh) / 2 - 0.6) < 2e-4, "lip is not 0.6 in"
    holes = circles(cut)
    assert len(holes) == 4 and all(abs(r - 0.140625) < 2e-4 for _, _, r in holes), holes
    assert abs(holes[0][0] - (sx + 0.390625)) < 2e-4 and abs(holes[0][1] - (sy + 0.390625)) < 2e-4
    fit = 0.4 / 25.4
    (lx, ly, lw, lh), (px, py, pw, ph), _ = lid_rects(lid)
    assert abs(lw - (sw - fit)) < 2e-4 and abs(lh - (sh - fit)) < 2e-4 and abs((px - lx) - 0.6) < 2e-4
    lid_c = circles(lid)
    lid_holes = [c for c in lid_c if abs(c[2] - 0.1) < 2e-4]
    mount = [c for c in lid_c if abs(c[2] - 1.7 / 25.4) < 2e-4]
    assert len(lid_holes) == 4 and len(mount) == 4, lid_c
    dx, dy = sx + fit / 2 - lx, sy + fit / 2 - ly      # lid centered in the shelf
    for (hx, hy, _), (qx, qy, _) in zip(holes, lid_holes):
        assert abs(hx - (qx + dx)) < 3e-4 and abs(hy - (qy + dy)) < 3e-4, "lid and rail holes not concentric"
    cx, cy = lx + lw / 2, ly + lh / 2
    assert all(abs(abs(mx - cx) - 15.5 / 25.4) < 2e-4 and abs(abs(my - cy) - 15.5 / 25.4) < 2e-4 for mx, my, _ in mount)
    nema = re.findall(r'<path d="([^"]*)" fill="none" stroke="' + C.COLOR_POCKETS + '"', lid)
    assert len(nema) == 1 and nema[0].count("A ") == 4, "NEMA 17 pocket path missing"
    svg = build(cfg)
    assert path_of(svg, "BOTTOM_HATCH_LID_OUTSIDE_CUTS").count("M ") == 1
    assert path_of(svg, "BOTTOM_HATCH_LID_RABBET").count("M ") == 3, "the plug's line, the motor pocket and the step's outer boundary should be pockets"
    assert path_of(svg, "BOTTOM_HATCH_LID_HOLE").count("M ") == 8, "4 lid holes + 4 motor holes"
    assert path_of(svg, "BOTTOM_HOLE").count("M ") == 4, "the rail's four lip holes"
    ok, report = C.verify_dimensions(svg, C.CONFIG)
    assert ok, report
    print("  PASS [CNC-02 bottom hatch] 3.395 in opening, 0.6 in lip, rail/lid holes concentric, NEMA 17 mount routed")



def test_cnc04_nested_lid_routing():
    # CNC-04: a rear-hatch lid nested in the front window keeps its toolpath types:
    # one outside cut (the lid outline), its step (the plug's line and the outer boundary)
    # and four holes.
    cfg = copy.deepcopy(BASE)
    cfg.update({"HATCH_ENABLED": True, "HATCH_WIDTH_PCT": 50.0, "HATCH_HEIGHT_PCT": 33.0,
                "HATCH_RAISE_IN": 0.0, "WINDOW_ENABLED": True})
    svg = build(cfg)
    names = [re.search(r'data-name="([^"]*)"', l).group(1)
             for l in svg.splitlines() if re.search(r'id="FRONT_\w+_\d+"', l)]
    assert names.count("OUTSIDE CUTS") == 1 and names.count("RABBET") == 2 and names.count("HOLE") == 4, names
    print("  PASS [CNC-04] nested lid: 1 outside cut, 1 step of two lines, 4 holes")


def test_cnc202_cnc207_access_lids():
    # CNC-202: between a lid's two RABBET lines lies its whole lip and none of its plug, on
    # the rear lid, a lid nested in the window and the bottom lid. CNC-207: each corner of
    # the lid and its plug goes into the recess or opening the bit leaves for it.
    for bit in ("0.125", "0.25", "0.5"):
        for label, changes in (("both", dict(depth="8", bottom_hatch_enabled=True, bottom_hatch_w="4", bottom_hatch_x_pct="15")),
                               ("nested", dict(window_w="30", window_h="30"))):
            cfg, _ = C.config_from_form(form(tool_primary=bit, **changes))
            b = C.build_all(cfg, "T")
            assert b.passed, b.report
            pairs = [("HATCH_LID.vT.svg", "BACK_PANEL_HATCH_CUT.vT.svg")]
            pairs += [("BOTTOM_RAIL_HATCH_LID.vT.svg", "BOTTOM_RAIL_HATCH_CUT.vT.svg")] if label == "both" else []
            for lid, cut in pairs:
                outer, plug, step = lid_rects(b.files[lid])
                assert all(abs(outer[i] - step[i] - o) < 2e-4 for i, o in ((0, 0.2), (1, 0.2), (2, -0.4), (3, -0.4))), (lid, outer, step)
                assert plug[0] > outer[0] and plug[2] < outer[2], (lid, outer, plug)
                opening, shelf = rects(b.files[cut])[:2]
                radii = [float(r) for d in re.findall(r'<path d="([^"]*)"', b.files[lid])[:2] for r in re.findall(r"A ([\d.]+) ", d)]
                assert len(radii) == 8 and min(radii) >= float(bit) / 2 - 1e-4, (lid, radii)
                for piece, hole in ((outer, shelf), (plug, opening)):
                    gap = (hole[2] - piece[2]) / 2      # the arc's middle against the recess's round corner
                    assert gap >= -1e-4 and (min(radii) - float(bit) / 2) * (2 ** 0.5 - 1) + gap * 2 ** 0.5 >= -1e-4, (lid, bit, gap)
            lines = [l for l in b.files[b.master_key].splitlines() if re.search(r'id="FRONT_RABBET_\d+"', l)]
            assert len(lines) == (2 if label == "nested" else 0), lines
    print("  PASS [CNC-202, CNC-207] each access lid's step is the lip round its plug, and its corners enter their recess")



def test_cnc201_back_panel_is_cut_from_both_faces():
    # CNC-201: the lid's recess, in the back panel's outside face, has a toolpath of its own;
    # the edge step, in the inside face, stays in RABBET, and a warning says to turn the panel.
    cfg, warnings = C.config_from_form(form())
    b = C.build_all(cfg, "T", warnings)
    svg = b.files[b.master_key]
    assert path_of(svg, "BACK_RABBET").count("M ") == 2, "the panel's edge and the plug's line"
    shelf = rects(b.files["BACK_PANEL_HATCH_CUT.vT.svg"])[1]
    x0, y0, x1, y1 = part_boxes(svg, "_RABBET_OTHER_FACE")["BACK_RABBET_OTHER_FACE"]
    assert abs(x1 - x0 - shelf[2]) < 2e-4 and abs(y1 - y0 - shelf[3]) < 2e-4 and b.passed, b.report
    assert sum(w.startswith(TURN_BACK_OVER) for w in b.warnings) == 1, b.warnings
    cfg, warnings = C.config_from_form(form(hatch_enabled=False, depth="8", bottom_hatch_enabled=True, bottom_hatch_w="4",
                                            bottom_hatch_x_pct="15"))
    b = C.build_all(cfg, "T", warnings)
    assert "OTHER_FACE" not in b.files[b.master_key] and not any(w.startswith(TURN_BACK_OVER) for w in b.warnings)
    print("  PASS [CNC-201] the lid's recess in the back panel is its own toolpath, with the warning to turn the panel over")


def test_cnc203_pedestal_seats_under_its_top():
    # CNC-203: each panel of the X is no wider, half a stock below its top edge, than the
    # arm of the pocket it sits in.
    for changes in ({}, dict(table_length="12", table_width="6", table_height="22", table_corner_r="1")):
        cfg, _ = TB.table_config_from_form(style_form("pedestal", **changes))
        files = TB.build_table(cfg, "T").files

        def points(stem):
            return C.box_model.path_points(re.search(r'<path d="([^"]*)"', files[stem + ".vT.svg"]).group(1))

        pocket = points("TABLE_TOP_POCKETS")
        for panel, axis in (("A", 0), ("B", 1)):
            arm = max(p[axis] for p in pocket) - min(p[axis] for p in pocket)
            ring = points(f"PEDESTAL_PANEL_{panel}_PERIMETER")
            y = min(p[1] for p in ring) + cfg['STOCK_IN'] / 2
            xs = [x0 + (x1 - x0) * (y - y0) / (y1 - y0) for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])
                  if (y0 > y) != (y1 > y)]
            assert max(xs) - min(xs) <= arm + 1e-9, (changes, panel, max(xs) - min(xs), arm)
    print("  PASS [CNC-203] the pedestal's X goes the full half stock into the pocket under its top")


def test_cnc208_bench_sockets_are_one_glue_gap_wider():
    # CNC-208: a socket in the bench's top is wider than the side's finger by the Glue Gap,
    # and a socket in the side than the top's finger, as in a box. Read from the cut files.
    for gap in (0.0, 0.01, 0.03):
        cfg, _ = TB.table_config_from_form(style_form("waterfall", table_glue_gap=str(gap)))
        files = TB.build_table(cfg, "T").files

        def widths(stem):
            """The widths across the depth of an end's fingers and of the sockets between
            them, half a stock in from the end. The two outer spans are left out: the top's
            are fingers at the bench's edges, narrowed on one side only."""
            ring = C.box_model.path_points(re.search(r'<path d="([^"]*)"', files[stem + "_PERIMETER.vT.svg"]).group(1))
            x = min(p[0] for p in ring) + cfg['STOCK_IN'] / 2
            ys = sorted(y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]) if (x0 > x) != (x1 > x))
            spans = [b - a for a, b in zip(ys, ys[1:])]
            return spans[2:-1:2], spans[1:-1:2]

        top_fingers, top_sockets = widths("BENCH_TOP")
        side_fingers, side_sockets = widths("BENCH_SIDE_LEFT")
        assert min(map(len, (top_fingers, top_sockets, side_fingers, side_sockets))) > 3
        for sockets, fingers in ((top_sockets, side_fingers), (side_sockets, top_fingers)):
            for s in sockets:
                for fw in fingers:
                    assert abs(s - fw - gap) < 3e-4, (gap, sockets, fingers)
    print("  PASS [CNC-208] each of the bench's sockets is wider than its finger by the Glue Gap")


def test_cnc209_parts_past_the_machine_reach_are_named():
    # CNC-209: a part the bit cannot cut end to end without moving the sheet is named in one
    # warning; the layout check still passes. Which parts is checked on the master layout.
    import form_state
    named = {"FRONT": "front panel", "BACK": "back panel", "TOP": "top rail", "BOTTOM": "bottom rail", "LEFT": "left rail",
             "RIGHT": "right rail", "BACK_PANEL_HATCH_LID": "rear access lid", "BOTTOM_HATCH_LID": "bottom access lid"}
    bins = dict(width="60", height="40", depth="11.5", stock_thk="18", tilt_bins_enabled=True)
    cases = [(C, form(), 0), (C, form(width="50"), 4), (C, form(width="48.7"), 0), (C, form(width="48.7", tool_primary="0.5"), 4),
             (C, form(width="90", hatch_width_pct="60"), 5), (C, form(**bins), 7), (C, form(width="24", height="90"), 4)]
    cases += [(TB, style_form(style), 0) for style in TB.STYLE_STARTS]
    cases += [(TB, style_form("four_leg", table_length="60", table_width="30", table_height="30"), 2)]
    for module, values, count in cases:
        cfg, warnings = (module.config_from_form if module is C else module.table_config_from_form)(values)
        b = C.build_all(cfg, "T", warnings) if module is C else TB.build_table(cfg, "T", warnings)
        bit = cfg['TOOL_D_PRIMARY'] / 25.4 if module is C else cfg['TOOL_D_IN']
        long = set()
        for pid, (x0, y0, x1, y1) in part_boxes(b.files[b.master_key]).items():
            if max(x1 - x0, y1 - y0) + bit > 49:
                pid = pid[:-len("_OUTSIDE_CUTS")]
                long.add(named.get(pid) or re.sub(r"_\d+$", "", pid).lower().replace("_", " "))
        said = [w for w in b.warnings if w.startswith("Parts longer than the router reaches: ")]
        assert len(said) == bool(count) and len(long) == count and b.passed, (long, b.warnings, b.report)
        if said:
            assert set(said[0].split(": ")[1].split(". The bit")[0].split(", ")) == long, (said, long)
            assert "Parts longer than the router reaches" in [n.title for n in form_state.gather(warnings)]
        notes = [text for name, text in b.files.items() if name.endswith(".txt")]
        assert all((said[0] in text) if said else "router reaches" not in text for text in notes), notes
    print(f"  PASS [CNC-209] parts past 49 in are named in one warning and in the notes: {len(cases)} designs")


def test_cnc206_one_layout_for_each_toolpath():
    # CNC-206: beside the master, one file for each toolpath in it, holding that toolpath's
    # elements exactly as the master does, on the same page and with the same sheet edges.
    both = dict(depth="8", bottom_hatch_enabled=True, bottom_hatch_w="4", bottom_hatch_x_pct="15")
    builds = [C.build_all(C.config_from_form(form(**changes))[0], "T") for changes in ({}, both, dict(window_w="30", window_h="30"))]
    builds += [TB.build_table(TB.table_config_from_form(style_form(style))[0], "T") for style in TB.STYLE_STARTS]
    shape = re.compile(r'<(?:path|rect|circle)\b[^>]*data-name="([^"]*)"[^>]*>')
    total = 0
    for b in builds:
        master = b.files[b.master_key]
        want = {}
        for m in shape.finditer(master):
            want.setdefault(m.group(1), []).append(m.group(0))
        own = {name: text for name, text in b.files.items() if name.startswith("TOOLPATH_")}
        assert set(own) == {f"TOOLPATH_{name.replace(' ', '_')}.vT.svg" for name in want}, (sorted(own), sorted(want))
        pages, edges = {re.search(r"<svg [^>]*>", master).group(0)}, set()
        for name, elements in want.items():
            text = own[f"TOOLPATH_{name.replace(' ', '_')}.vT.svg"]
            found = [(m.group(1), m.group(0)) for m in shape.finditer(text)]
            assert [e for n, e in found if n != "SHEET EDGE"] == elements, name
            edges.add(tuple(e for n, e in found if n == "SHEET EDGE"))
            pages.add(re.search(r"<svg [^>]*>", text).group(0))
        assert len(pages) == 1 and len(edges) == 1 and len(next(iter(edges))) >= 1, (pages, edges)
        total += len(own)
    cleats = [k for k in part_boxes(builds[0].files["TOOLPATH_COUNTERSINK.vT.svg"], "")]
    assert cleats == ["CLEAT_WALL_COUNTERSINK", "CLEAT_BOX_COUNTERSINK"], cleats
    print(f"  PASS [CNC-206] {len(builds)} designs: {total} one-toolpath files hold the master's shapes, each once, on its page")


def test_cnc05_sheet_edges():
    # CNC-05: no part placed past its sheet's edge.
    cases = [(68.25, 43.9, 6.1, (62.18, 36.83), True), (47.75, 20, 2.5, (40, 14), False)]
    for w, h, d, win, cleats in cases:
        cfg = copy.deepcopy(BASE)
        cfg.update({"TOTAL_WIDTH": w * 25.4, "TOTAL_HEIGHT": h * 25.4, "BOX_DEPTH": d * 25.4,
                    "WINDOW_WIDTH_IN": win[0], "WINDOW_HEIGHT_IN": win[1], "CLEATS_ENABLED": cleats})
        probs = []
        svg = build(cfg, problems=probs)
        assert probs == [], probs
        ok, report = C.verify_dimensions(svg, C.CONFIG, extra_problems=probs)
        assert ok, report
        for pid, (x0, y0, x1, y1) in part_boxes(svg).items():   # the report's check 5
            left = (x0 // 52) * 52          # 48 in sheets with 4 in between
            assert x1 - left <= 48 + 1e-6, f"CNC-05: {pid} ends {x1 - left:.3f} in along a 48 in sheet"
    _, cd = C.generate_french_cleats("T")                        # last case had no cleats
    assert cd is None
    C.CONFIG["CLEATS_ENABLED"] = True; C.CONFIG["TOTAL_WIDTH"] = 68.25 * 25.4
    _, cd = C.generate_french_cleats("T")
    assert abs(cd["cleat_w"] - 47.0) < 1e-9, cd["cleat_w"]
    # The edge check itself catches an overrun, and the overrun fails the layout check.
    fake = [{"w": 48.0, "h": 48.0, "items": [{"item": {"id": "CLEAT_BOX"}, "x": 0.5, "y": 0.5, "w": 48.0, "h": 4.0}]}]
    probs = C.sheet_edge_problems(fake)
    assert len(probs) == 1 and "CLEAT_BOX runs past" in probs[0], probs
    ok, report = C.verify_dimensions(svg, C.CONFIG, extra_problems=probs)
    assert not ok and "CLEAT_BOX runs past" in report, report
    print("  PASS [CNC-05] both boxes stay on their sheets; cleat capped at 47 in; an overrun fails the check")



def test_cnc06_bottom_rail_checks():
    # CNC-06: the bottom access panel (3.395" opening + 0.6" lip each side = 4.595") must fit
    # the rail's depth less one stock thickness, stay on the rail, and clear the motor pocket;
    # the motor pocket gets the same depth bound. The saved settings (2.5" deep) must fail.
    stock_in, rail_w = 0.5984, 14.0 - 2 * 0.5984
    saved = {"STOCK_THICKNESS": stock_in * 25.4, "TOTAL_WIDTH": 14 * 25.4, "BOX_DEPTH": 2.5 * 25.4,
             "BOTTOM_HATCH_ENABLED": True, "BOTTOM_HATCH_WIDTH": 76.2, "BOTTOM_HATCH_X_PCT": 40.0,
             "MOTOR_POCKET_ENABLED": False}
    msgs = C.validate_bottom_hatch(saved)
    assert len(msgs) == 1 and "clear between the front and back panels" in msgs[0], msgs
    deep = dict(saved, BOX_DEPTH=6.1 * 25.4)
    assert C.validate_bottom_hatch(deep) == [], C.validate_bottom_hatch(deep)
    assert any("long inside the box" in m for m in C.validate_bottom_hatch(dict(deep, BOTTOM_HATCH_X_PCT=5.0)))
    on_hatch = dict(deep, MOTOR_POCKET_ENABLED=True, MOTOR_POCKET_X=(0.4 * rail_w + stock_in) * 25.4)
    assert any("overlaps the motor pocket" in m for m in C.validate_bottom_hatch(on_hatch))
    clear_of_hatch = dict(deep, MOTOR_POCKET_ENABLED=True, MOTOR_POCKET_X=(0.9 * rail_w + stock_in) * 25.4)
    assert C.validate_bottom_hatch(clear_of_hatch) == []
    centered = dict(saved, MOTOR_POCKET_ENABLED=True, MOTOR_POCKET_X=7.0 * 25.4)   # the form's blank Motor X
    assert C.validate_motor_pocket(centered) == []          # 42 mm in 1.902"
    assert C.validate_motor_pocket(dict(centered, BOX_DEPTH=2.0 * 25.4))
    print("  PASS [CNC-06] saved settings rejected (4.595 in needed, 1.902 in clear); deep box, rail ends and motor pocket checked")



def test_cnc10_rear_hatch_checks():
    # CNC-10: the rear access panel's shelf (pocketed from the outside face) must keep 0.125"
    # of solid wood inside the back panel's edge rebate (pocketed from the inside face) on
    # every side, and must not cross the cleat screw row. Report's check 10: on a 14" box,
    # 90 % is refused and 85 % accepted (raised 3", 25 % high, as in Joel's January v132 run).
    stock_in = 0.5984
    base = {"STOCK_THICKNESS": stock_in * 25.4, "TOTAL_WIDTH": 14 * 25.4, "TOTAL_HEIGHT": 14 * 25.4,
            "FIT_TOLERANCE": 0.0, "BACK_RIM_WIDTH_IN": stock_in, "HATCH_ENABLED": True,
            "HATCH_WIDTH_PCT": 85.0, "HATCH_HEIGHT_PCT": 25.0, "HATCH_RAISE_IN": 3.0, "CLEATS_ENABLED": False}
    V = C.validate_rear_hatch
    assert V(base) == [], V(base)
    wide = V(dict(base, HATCH_WIDTH_PCT=90.0))
    assert len(wide) == 1 and '0.198" into' in wide[0] and "85.3 or less" in wide[0], wide
    assert V(dict(base, HATCH_WIDTH_PCT=85.3)) == [] and V(dict(base, HATCH_WIDTH_PCT=85.4))
    # At raise 0 the January 0.64" lip reaches 0.14" into the rebate along the bottom.
    low = V(dict(base, HATCH_RAISE_IN=0.0))
    assert len(low) == 1 and '0.140" into' in low[0] and 'at least 0.265"' in low[0], low
    assert V(dict(base, HATCH_RAISE_IN=0.265)) == []
    assert any("at the top" in m for m in V(dict(base, HATCH_RAISE_IN=9.0)))
    # CNC-103: the 4" cleat is centered on its screw row 4.667" below the top, so its body
    # starts 7.333" up; the lid's top (raise + 4.558") must stay 0.125" under that.
    cleats = dict(base, CLEATS_ENABLED=True)
    assert V(dict(cleats, HATCH_RAISE_IN=2.6)) == []
    for raise_in in (2.7, 3.0, 5.0):
        assert any("under the hanging cleat" in m for m in V(dict(cleats, HATCH_RAISE_IN=raise_in))), raise_in
    assert any("opening would be" in m for m in V(dict(base, HATCH_WIDTH_PCT=4.0)))
    assert V(dict(base, HATCH_ENABLED=False, HATCH_WIDTH_PCT=99.0)) == []
    # Joel's January v131 settings (12 x 24", 85 %): the lip ends 0.002" from the rebate.
    v131 = V(dict(base, TOTAL_WIDTH=12 * 25.4, TOTAL_HEIGHT=24 * 25.4, CLEATS_ENABLED=True))
    assert len(v131) == 1 and "82.9 or less" in v131[0], v131
    # The cut file draws the shelf where the check measured it.
    C.CONFIG.clear(); C.CONFIG.update(dict(BASE, **{k: base[k] for k in base if k.startswith("HATCH")}))
    fb, _ = C.generate_back_panel_parts("T")
    (ox, oy, ow, oh), (sx, sy, sw, sh) = rects(fb["BACK_PANEL_HATCH_CUT.vT.svg"])
    L = C.rear_hatch_layout_in(C.CONFIG)
    assert abs((sx - 2.0) - L["shelf_left"]) < 1e-4 and abs((2.0 + 14.0 - (sy + sh)) - L["shelf_bottom"]) < 1e-4
    print("  PASS [CNC-10] 90 % refused, 85 % accepted on a 14 in box; bottom, top, cleat row and tiny openings checked")



def test_cnc11_oversize_parts():
    # CNC-11: a part too big for a 48 x 96 in sheet is reported (the layout check fails)
    # instead of silently missing from the master, and no empty sheet is left behind.
    cfg = copy.deepcopy(BASE)
    cfg.update({"TOTAL_WIDTH": 50 * 25.4, "TOTAL_HEIGHT": 50 * 25.4, "WINDOW_WIDTH_IN": 40.0, "WINDOW_HEIGHT_IN": 40.0})
    probs = []
    svg = build(cfg, problems=probs)
    missing = sorted(p.split(" ")[0] for p in probs if "too big for a 48 x 96 in sheet" in p)
    assert missing == ["BACK", "FRONT"], probs
    ok, report = C.verify_dimensions(svg, C.CONFIG, extra_problems=probs)
    assert not ok and "FRONT (50.000 x 50.000 in) is too big" in report, report
    packer = C.BinPacker()
    packer.pack_items([{"id": "BIG", "w": 50.0, "h": 50.0}, {"id": "RAIL", "w": 50.0, "h": 2.5}])
    assert [i["id"] for i in packer.unplaced] == ["BIG"] and len(packer.sheets) == 1, (packer.unplaced, packer.sheets)
    assert all(s["items"] for s in packer.sheets), "an empty sheet was left in the layout"
    print("  PASS [CNC-11] 50 x 50 in box: FRONT and BACK reported as missing, check fails, no empty sheet left")



def test_cnc12_motor_pocket_fits_motor():
    # CNC-12: the bottom rail's motor pocket is wider than the 17HM19-2004S body (42.32 mm)
    # and its center hole clears the 22 mm front boss; the M3 holes stay on 31 mm centers.
    cfg = copy.deepcopy(BASE)
    cfg.update({"MOTOR_POCKET_ENABLED": True, "MOTOR_POCKET_X": 7.0 * 25.4})
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    fbot, _ = C.generate_rail_parts("BOTTOM_RAIL", True, True, "T")
    (px, py, pw, ph), = rects(fbot["BOTTOM_RAIL_POCKETS.vT.svg"])
    assert pw >= 42.3 / 25.4 and ph >= 42.3 / 25.4, (pw, ph)
    cx, cy = px + pw / 2, py + ph / 2
    holes = circles(fbot["BOTTOM_RAIL_HOLES.vT.svg"])
    center = [h for h in holes if abs(h[0] - cx) < 1e-4 and abs(h[1] - cy) < 1e-4]
    assert len(center) == 1 and center[0][2] >= 11.0 / 25.4, holes
    mounts = [h for h in holes if h not in center]
    assert len(mounts) == 4 and all(abs(abs(x - cx) - 15.5 / 25.4) < 2e-4 for x, _, _ in mounts), mounts
    svg = build(cfg)
    assert path_of(svg, "BOTTOM_HOLE").count("M ") == 5 and path_of(svg, "BOTTOM_RABBET").count("M ") == 1
    print("  PASS [CNC-12] motor pocket 42.5 mm, center hole 23 mm (boss 22 mm), M3 holes on 31 mm")



def test_cnc13_nesting_clearance():
    # CNC-13: the rear-hatch lid nests in the window's offcut only with one bit diameter plus
    # 1/8" of room on every side (the window is an inside cut). Report's check 13: 1/4" bit,
    # 14" box, 13 x 13" window, rear hatch 50 x 33 %.
    cfg = copy.deepcopy(BASE)
    cfg.update({"TOOL_D_PRIMARY": 6.35, "HATCH_ENABLED": True, "HATCH_WIDTH_PCT": 50.0,
                "HATCH_HEIGHT_PCT": 33.0, "HATCH_RAISE_IN": 3.0})
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    _, gb = C.generate_back_panel_parts("T")
    lid_w = gb["hatch"]["lid_w"]
    nested = lambda svg: bool(re.search(r'id="FRONT_\w+_\d+"', svg))
    packed = lambda svg: 'id="BACK_PANEL_HATCH_LID"' in svg
    assert (13 - lid_w) / 2 >= 0.375 and nested(build(cfg))      # 2.70 in of room each side
    cfg["WINDOW_WIDTH_IN"] = lid_w + 2 * 0.37                    # room for a 1/8" bit, not a 1/4" one
    svg = build(cfg)
    assert not nested(svg) and packed(svg), "lid nested with 0.37 in of room and a 1/4 in bit"
    ok, report = C.verify_dimensions(svg, C.CONFIG)
    assert ok, report
    cfg["TOOL_D_PRIMARY"] = 3.175
    assert nested(build(cfg))
    print("  PASS [CNC-13] lid nests only with bit + 1/8 in of room (0.37 in: yes for 1/8 in bit, no for 1/4 in)")



def test_cnc28_sheet_margins():
    # CNC-28: every part keeps 0.5 in from all four edges of its sheet. A 12 in box used
    # to nest its RIGHT rail from x 45 to 48 in, flush with the sheet's right edge.
    for w, h, d, stock in ((12, 12, 3, 12.7), (40, 40, 4, 15.0), (63.6, 46.2, 5.1, 15.2)):
        cfg = copy.deepcopy(BASE)
        cfg.update({"TOTAL_WIDTH": w * 25.4, "TOTAL_HEIGHT": h * 25.4, "BOX_DEPTH": d * 25.4,
                    "STOCK_THICKNESS": stock, "WINDOW_WIDTH_IN": w - 3.0, "WINDOW_HEIGHT_IN": h - 3.0,
                    "CLEATS_ENABLED": True})
        probs = []
        svg = build(cfg, problems=probs)
        assert probs == [], probs
        boxes = part_boxes(svg)
        assert len(boxes) == 8, sorted(boxes)
        for pid, (x0, y0, x1, y1) in boxes.items():
            left = (x0 // 52) * 52          # 48 in sheets with 4 in between
            assert x0 - left >= 0.5 - 1e-6 and x1 - left <= 47.5 + 1e-6, f"CNC-28: {pid} spans x {x0 - left:.3f} to {x1 - left:.3f}"
            assert y0 >= 0.5 - 1e-6 and y1 <= 95.5 + 1e-6, f"CNC-28: {pid} spans y {y0:.3f} to {y1:.3f}"
    # A 47.3 in panel cannot keep the margin on a 48 in sheet: it is reported, not nested.
    cfg = copy.deepcopy(BASE)
    cfg.update({"TOTAL_WIDTH": 47.3 * 25.4, "TOTAL_HEIGHT": 47.3 * 25.4, "WINDOW_WIDTH_IN": 40.0, "WINDOW_HEIGHT_IN": 40.0})
    probs = []
    svg = build(cfg, problems=probs)
    assert len(probs) == 2 and all("too big" in p for p in probs), probs
    assert not C.verify_dimensions(svg, C.CONFIG, extra_problems=probs)[0]
    # The edge check reports a part inside the sheet but within the margin.
    fake = [{"w": 48.0, "h": 48.0, "items": [{"item": {"id": "FRONT"}, "x": 0.5, "y": 0.5, "w": 47.3, "h": 30.0}]}]
    probs = C.sheet_edge_problems(fake)
    assert len(probs) == 1 and "FRONT sits within 0.5 in of the edge" in probs[0], probs
    print("  PASS [CNC-28] 0.5 in kept at every sheet edge on three box sizes; a 47.3 in panel is reported")


def test_cnc210_parts_keep_to_one_half_of_a_sheet():
    """A part stays on one side of a 96 in sheet's middle where that takes no more plywood,
    and the result and the shop notes say where to slide the sheet."""
    import sheet_layout, table_build
    nested = []
    nest = sheet_layout.nest

    def watched(parts):
        nested.append((parts, nest(parts)))
        return nested[-1][1]

    def across(packer):
        return [p['item']['id'] for s in packer.sheets for p in s['items'] if p['y'] < 48 < p['y'] + p['h']]

    sheet_layout.nest = watched
    try:
        cfg, warnings = C.config_from_form(dict(C.FORM_DEFAULTS))
        box = C.build_all(cfg, "S", warnings)
        cfg, warnings = table_build.table_config_from_form(dict(table_build.TABLE_FORM_DEFAULTS))
        table = table_build.build_table(cfg, "S", warnings)
        cfg, warnings = C.config_from_form(form(width="42", height="40", depth="12", tilt_bins_enabled=True))
        bins = C.build_all(cfg, "S", warnings)
    finally:
        sheet_layout.nest = nest
    (parts, packer), (_, a_frame), (_, _) = nested
    assert [s['h'] for s in packer.sheets] == [96.0, 48.0] and not across(packer), across(packer)
    plain = C.BinPacker()
    plain.pack_items(parts)
    assert across(plain) and plain.plywood() == packer.plywood()
    assert box.passed and "Slide sheet 1 at 48 in, measured" in box.report and "sheet 2" not in box.report
    # The A-frame's five big parts do not go one to a half in two sheets: the second sheet does.
    assert len(a_frame.sheets) == 2 and len(across(a_frame)) == 1, across(a_frame)
    # Where rows cannot keep every part to one side, other places for them are tried. In the last
    # box seven parts do not go beside the two big ones in three halves, so one lies between those.
    for left, sizes in ((0, dict(width="20", height="41", depth="12")),
                        (0, dict(width="46", height="41", depth="12", tilt_bins_enabled=True)),
                        (1, dict(width="40", height="40", depth="10"))):
        sheet_layout.nest = watched
        try:
            cfg, warnings = C.config_from_form(form(**sizes))
            assert C.build_all(cfg, "S", warnings).passed
        finally:
            sheet_layout.nest = nest
        parts, packer = nested[-1]
        plain = C.BinPacker()
        plain.pack_items(parts)
        assert len(across(plain)) > left == len(across(packer)), (sizes, across(packer))
        assert packer.plywood() == plain.plywood()
        assert sorted(p["item"]["id"] for s in packer.sheets for p in s["items"]) == sorted(p["id"] for p in parts)
        for s in packer.sheets:
            for i, a in enumerate(s["items"]):
                assert min(a["x"], a["y"], 48 - a["x"] - a["w"], s["h"] - a["y"] - a["h"]) >= 0.5 - 1e-6
                assert all(max(b["x"] - a["x"] - a["w"], a["x"] - b["x"] - b["w"],
                               b["y"] - a["y"] - a["h"], a["y"] - b["y"] - b["h"]) >= 0.5 - 1e-6
                           for b in s["items"][i + 1:])
    for n in (1, 2):
        assert f"Slide sheet {n} at " in table.report
        assert f"Slide sheet {n} at " in table.files["TABLE_ASSEMBLY_NOTES.vS.txt"]
        assert f"Slide sheet {n} at " in bins.files["TILT_BINS_ASSEMBLY_NOTES.vS.txt"]
    # The lines cross no part and leave no more between them than the bit travels.
    for _, p in nested:
        for sheet in p.sheets:
            lines = [0] + sheet_layout.slide_lines(sheet, 0.25) + [sheet['h']]
            for lo, hi in zip(lines, lines[1:]):
                here = [i for i in sheet['items'] if lo < i['y'] + i['h'] / 2 < hi]
                assert all(lo < i['y'] and i['y'] + i['h'] < hi for i in here)
                assert max(i['y'] + i['h'] for i in here) - min(i['y'] for i in here) + 0.25 <= 49
    print("  PASS [CNC-210] parts keep to one half of a sheet, and the result says where to slide it")


def test_cnc31_layout_check_measures_rectangles():
    # CNC-31: a rectangle-drawn part (cleats, both lids) is measured at its real size.
    cleat = "M 2.0 2.0 h 32.0 v 4.0 h -32.0 z"
    box = C.outline_box(cleat, "translate(0.5000, 0.5000) translate(-2.0, -2.0)")
    assert all(abs(a - b) < 1e-9 for a, b in zip(box, (0.5, 0.5, 32.5, 4.5))), box
    box = C.outline_box(cleat, "translate(10.0000, 0.5000) rotate(90) translate(-2.0, -2.0)")
    assert all(abs(a - b) < 1e-9 for a, b in zip(box, (6.0, 0.5, 10.0, 32.5))), box
    # Two cleats overlapping only in their last inch: the old reading (30 x 2 in) passed it.
    def cleat_path(pid, x):
        return (f'<path d="{cleat}" fill="none" stroke="#ff00ff" stroke-width="0.001" '
                f'transform="translate({x:.4f}, 0.5000) translate(-2.0, -2.0)" id="{pid}_OUTSIDE_CUTS" data-name="OUTSIDE CUTS" />')
    svg = "<svg>\n" + cleat_path("CLEAT_WALL", 0.5) + "\n" + cleat_path("CLEAT_BOX", 31.5) + "\n</svg>"
    ok, report = C.verify_dimensions(svg, {})
    assert not ok and "CLEAT_WALL overlaps CLEAT_BOX" in report, report
    svg = "<svg>\n" + cleat_path("CLEAT_WALL", 0.5) + "\n" + cleat_path("CLEAT_BOX", 33.0) + "\n</svg>"
    assert C.verify_dimensions(svg, {})[0]
    # In a real layout the cleats' and lids' boxes are their true sizes.
    cfg = copy.deepcopy(BASE)
    cfg.update({"TOTAL_WIDTH": 40 * 25.4, "TOTAL_HEIGHT": 40 * 25.4, "BOX_DEPTH": 5.0 * 25.4, "STOCK_THICKNESS": 15.0,
                "WINDOW_WIDTH_IN": 30.0, "WINDOW_HEIGHT_IN": 30.0, "CLEATS_ENABLED": True,
                "BOTTOM_HATCH_ENABLED": True, "BOTTOM_HATCH_WIDTH": 4.559 * 25.4, "BOTTOM_HATCH_X_PCT": 50.0})
    boxes = part_boxes(build(cfg))
    size = lambda pid: tuple(sorted((round(boxes[pid][2] - boxes[pid][0], 4), round(boxes[pid][3] - boxes[pid][1], 4))))
    assert size("CLEAT_WALL_OUTSIDE_CUTS") == (4.0, 32.0), size("CLEAT_WALL_OUTSIDE_CUTS")
    lid_w, lid_h = C.bottom_hatch_lid_size_in()
    assert size("BOTTOM_HATCH_LID_OUTSIDE_CUTS") == tuple(sorted((round(lid_w, 4), round(lid_h, 4))))
    print("  PASS [CNC-31] cleats and lids are measured at full size; a one-inch overlap fails the check")


def test_cnc34_page_spans_every_sheet():
    # CNC-34: the master layout's page reaches the last sheet's far edge. Two sheets sit at
    # 0 and 52 in, so the page is 100 in wide (it was 96).
    cfg = copy.deepcopy(BASE)
    cfg.update({"TOTAL_WIDTH": 40 * 25.4, "TOTAL_HEIGHT": 40 * 25.4, "BOX_DEPTH": 4 * 25.4,
                "WINDOW_WIDTH_IN": 30.0, "WINDOW_HEIGHT_IN": 30.0, "CLEATS_ENABLED": True})
    svg = build(cfg)
    page_w = float(re.search(r'<svg[^>]*width="([\d.]+)in"', svg).group(1))
    right = max(b[2] for b in part_boxes(svg).values())
    assert page_w == 100.0 and right <= page_w, (page_w, right)
    print("  PASS [CNC-34] a two-sheet layout's page is 100 in wide and holds every part")


def form(**changes):
    """The form's starting values with some fields changed, as config_from_form takes them."""
    return dict(C.FORM_DEFAULTS, **changes)


def input_error(values):
    """The sentence the window would show for a mistake in the form."""
    try:
        C.config_from_form(values)
    except C.InputError as e:
        return str(e)
    raise AssertionError("no InputError was raised")


def test_cnc29_impossible_sizes_are_refused():
    # CNC-29: a blank, zero or impossible main size stops the run before any geometry,
    # with a sentence that names the field as the window labels it.
    cases = (
        (form(width=""), "Width is blank"),
        (form(height="0"), "Height must be above zero"),
        (form(depth="-2"), "Depth must be above zero"),
        (form(stock_thk=""), "Stock Thickness is blank"),
        (form(finger_width="0"), "Finger Width must be above zero"),
        (form(depth="0.3"), "Depth (0.300 in) must be more than the Stock Thickness (0.591 in)"),
        (form(width="1.0"), "Width (1.000 in) must be more than twice the Stock Thickness (1.181 in)"),
        (form(height="30", height_unit="mm"), "Height (1.181 in) must be more than twice the Stock Thickness"),
    )
    for values, expected in cases:
        msg = input_error(values)
        assert expected in msg, msg
    print(f"  PASS [CNC-29] {len(cases)} blank, zero or impossible sizes are refused with the field named")


LID_IN_OFFCUT = "Cut the rear access lid before the window"    # known before Generate since v1.77
TURN_BACK_OVER = "Turn the back panel over for the lid's recess"


def test_cnc30_starting_values_keep_the_rear_panel():
    # CNC-30: the starting values build with the rear access panel in place.
    assert C.FORM_DEFAULTS['hatch_raise'] == "0.27"
    cfg, warnings = C.config_from_form(form(window_w="30", window_h="30"))
    assert cfg['HATCH_ENABLED'] and all(w.startswith((LID_IN_OFFCUT, TURN_BACK_OVER)) for w in warnings), warnings
    b = C.build_all(cfg, "TEST", warnings)
    assert b.passed, b.report
    assert "BACK_PANEL_HATCH_CUT.vTEST.svg" in b.files and "HATCH_LID.vTEST.svg" in b.files, list(b.files)
    print("  PASS [CNC-30] the starting values (Raise 0.27 in) keep the rear access panel")


def test_cnc33_unit_switch_tracks_blank_fields():
    # CNC-33: switching units on a blank field is remembered, so the next switch converts.
    # On a field that cannot be read the switch is refused (v1.76), and a number keeps its
    # full precision there and back. Calls the window's own method on stand-in fields; no
    # window opens.
    import box_window

    class Field:
        def __init__(self, v): self.v = v
        def get(self): return self.v
        def set(self, v): self.v = v

    class Stub:
        pass

    def stand_in(start):
        app, unit = Stub(), Field("in")
        app.vars, app.last_units, app.exact = {"window_w": Field(start)}, {"window_w": "in"}, {}
        return app, unit, lambda: box_window.BoxCreatorApp.handle_unit_toggle(app, "window_w", unit)

    app, unit, toggle = stand_in("")
    unit.set("mm"); toggle()
    assert app.vars["window_w"].get() == "" and app.last_units["window_w"] == "mm"
    app.vars["window_w"].set("25.4")
    unit.set("in"); toggle()
    assert app.vars["window_w"].get() == "1", app.vars["window_w"].get()

    app, unit, toggle = stand_in("abc")
    unit.set("mm"); toggle()
    assert unit.get() == app.last_units["window_w"] == "in" and app.vars["window_w"].get() == "abc"

    app, unit, toggle = stand_in("0.59")
    for i in range(20):
        unit.set("mm" if unit.get() == "in" else "in"); toggle()
    assert unit.get() == "in" and app.vars["window_w"].get() == "0.59"
    assert abs(float(box_window.BoxCreatorApp.typed(app, "window_w")) - 0.59) < 1e-12
    print("  PASS [CNC-33] a blank field follows the unit switch, an unreadable one refuses it, and 0.59 in is "
          "still 0.59 in after 20 switches")


def test_cnc215_closing_keeps_an_unfinished_design():
    """What was typed since the last Generate is kept when the window closes and shown by
    the next one; Restore brings back the last design generated. The window's own methods on
    stand-in fields; no window opens."""
    import tempfile
    from pathlib import Path
    import box_window

    class Field:
        def __init__(self, v): self.v = v
        def get(self): return self.v
        def set(self, v): self.v = v

    class Tk:
        closed = False
        def call(self, *words): self.closed = words == ("destroy", ".")

    def window(folder):
        app = box_window.BoxCreatorApp.__new__(box_window.BoxCreatorApp)
        app.tk, app.wood_photo = Tk(), ""
        app.settings_file = folder / "cnc_generator_settings.json"
        app.unfinished_file = folder / "cnc_generator_unfinished.json"
        app.vars = {'width': Field("40"), 'width_unit': Field("in"), 'table_style': Field("a_frame")}
        app.unit_map, app.exact, app.sized, app.style_sizes = {'width': 'width_unit'}, {}, set(), {}
        app._sync_last_units = app._show_table_rows = app.show_creator = lambda: None
        app.load_last_design()
        return app

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        app = window(folder)
        app.vars['width'].set("42")
        app.save_settings()                             # what Generate does
        app.vars['width'].set("37.5")
        app.close()
        assert app.tk.closed
        app = window(folder)
        assert app.vars['width'].get() == "37.5"
        app.reset_to_defaults()
        assert app.vars['width'].get() == "42"
        app.vars['width'].set("31")
        app.reset_to_defaults()                         # typed over by Restore: written first
        app.reset_to_defaults()                         # nothing typed since: left as it is
        assert app.vars['width'].get() == "42" and json.loads(app.unfinished_file.read_text())['width'] == "31"
        app.close()
        assert window(folder).vars['width'].get() == "42", "a design put back with Restore did not stay"
        # A design generated since, or an unfinished one that cannot be read: the settings file.
        app.vars['width'].set("29")
        app.save_settings()
        assert window(folder).vars['width'].get() == "29"
        app.unfinished_file.write_text('{"width": "9')
        assert window(folder).vars['width'].get() == "29"
        assert sorted(p.name for p in folder.iterdir()) == ["cnc_generator_settings.json", "cnc_generator_unfinished.json"]
    print("  PASS [CNC-215] closing keeps an unfinished design and Restore brings back the last one generated")


def test_form_state_reads_only_the_fields_in_play():
    """v1.76: a mistake in a hidden field cannot stop a design it has no part in, and the
    design is the one the visible fields describe."""
    import form_state, table_build
    F, T = C.FORM_DEFAULTS, table_build.TABLE_FORM_DEFAULTS
    good = {**F, **T, 'window_w': "20", 'window_h': "20"}
    # Motor off with nonsense in Motor X: refused as typed, built as the window reads it.
    bad = dict(good, motor_enabled=False, motor_x_val="1.2.3", hatch_enabled=False, hatch_raise="x")
    try:
        C.config_from_form(bad)
        raise AssertionError("the engine took 1.2.3 as a number")
    except C.InputError:
        pass
    cfg, _ = C.config_from_form(form_state.values_in_play(bad))
    assert not cfg['MOTOR_POCKET_ENABLED'] and not cfg['HATCH_ENABLED'] and cfg['WINDOW_WIDTH_IN'] == 20
    # With everything in play nothing is replaced, and the caller's values are not touched.
    every = dict(good, hinged_lid_enabled=True, bottom_hatch_enabled=True)
    assert {k: v for k, v in form_state.values_in_play(every).items() if k in F and not k.startswith('tilt')} == \
        {k: v for k, v in every.items() if k in F and not k.startswith('tilt')}
    assert bad['motor_x_val'] == "1.2.3"
    # Bins switch the front panel's options off without a warning about them.
    bins = dict(good, width="40", height="33", depth="11.5", tilt_bins_enabled=True, hinged_lid_enabled=True, window_w="x")
    cfg, warnings = C.config_from_form(form_state.values_in_play(bins))
    assert cfg['TILT_BINS'] and not cfg['WINDOW_ENABLED'] and not any("no front panel" in w for w in warnings)
    # A pedestal reads no apron height.
    small = {**good, **table_build.STYLE_STARTS["pedestal"], 'table_style': "pedestal", 'table_apron_h': "oops"}
    table_build.table_config_from_form(form_state.values_in_play(small))
    print("  PASS [Form] hidden fields never stop a design, and never change the one on screen")


def test_form_state_readouts():
    """v1.76: the assembled size is the model's own, the joint layout is the generator's,
    and every warning reaches the window word for word under a title."""
    import form_state, table_build, table_model
    good = {**C.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS, 'window_w': "20", 'window_h': "20"}
    cfg, warnings = C.config_from_form(dict(good, cleats_enabled=False))
    lo, hi = C.build_model(cfg).bounds()
    said = [float(x) for x in re.findall(r"([\d.]+) in", form_state.assembled_size(cfg))]
    assert all(abs(a - b) < 0.001 for a, b in zip(said, (hi[0] - lo[0], hi[2] - lo[2], hi[1] - lo[1]))), said
    for style, starts in table_build.STYLE_STARTS.items():
        t, w = table_build.table_config_from_form({**good, **starts, 'table_style': style})
        lo, hi = table_model.build_table_model(t).bounds()
        said = [float(x) for x in re.findall(r"([\d.]+) in", form_state.assembled_size(t))]
        assert abs(said[2] - (hi[2] - lo[2])) < 0.001, (style, said)
        assert abs((said[3] if style == "pedestal" else said[0]) - (hi[0] - lo[0])) < 0.001, (style, said)
    cfg, warnings = C.config_from_form(dict(good, depth="12", stock_thk="15.2", finger_width="15.2"))
    cells, cell_mm = box_parts.box_joint(cfg)
    assert (cells, round(cell_mm, 2), len(warnings)) == (21, 14.51, 1), (cells, cell_mm, warnings)
    # Codex's hard case: 13 warnings at once.
    hard = dict(good, finger_width="5", window_w="41", window_h="41", hatch_width_pct="99", hatch_height_pct="99",
                hatch_raise="0", bottom_hatch_enabled=True, bottom_hatch_w="40")
    cfg, warnings = C.config_from_form(hard)
    notices = form_state.gather(warnings)
    assert len(warnings) == 13 and sum(len(n.details) for n in notices) == 13
    for warning in warnings:
        rest = warning.split(" left out: ")[-1][1:]
        assert any(d.endswith(rest) for n in notices for d in n.details), warning
    assert all(n.title and n.title != "Note" for n in notices) and [n.rank for n in notices] == sorted(n.rank for n in notices)
    assert any(n.title == "Router bit too wide for the joint" for n in notices)
    assert form_state.field_named_in("Stock Thickness is not a number: '1.2.3'.", {'stock_thk', 'width'}) == 'stock_thk'
    print(f"  PASS [Form] assembled sizes match the model, and 13 warnings "
          f"are told whole under {len(notices)} titles")



def test_codex_review_of_the_one_page_window():
    """v1.77: faults Codex found in v1.76, each with its own case. The joint drawing, the
    checks and the rails count the same fingers; warnings are known before Generate; the
    depth counts the box's cleat; the headless run reads a saved design as the window does."""
    import form_state, table_build, generate_headless
    good = {**C.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS}

    def rail_cells(cfg):
        """Fingers and sockets along the end of the top rail as it is cut: the long steps
        of its outline that run along the Depth."""
        C.CONFIG.clear()
        C.CONFIG.update(cfg)
        _, path = C.generate_rail_parts("TOP_RAIL", True, False, "T")
        at = [tuple(map(float, p)) for p in re.findall(r"[ML] (-?[\d.]+) (-?[\d.]+)", path)]
        left = min(x for x, _ in at) + cfg['STOCK_THICKNESS'] / 25.4 + 0.01
        return sum(1 for a, b in zip(at, at[1:] + at[:1]) if a[0] < left and b[0] < left and abs(a[1] - b[1]) > 0.05)

    # A Depth that is an exact half number of fingers: 13.5 of them, and 5.5.
    for depth, finger, bit, cells in (("125.55", "9.3", "0.375", 15), ("70.4", "12.8", "0.25", 7),
                                      ("54.999999995", "10", "0.375", 5)):
        cfg, warnings = C.config_from_form(dict(good, window_enabled=False, depth=depth, depth_unit="mm",
                                                finger_width=finger, tool_primary=bit, glue_gap="0"))
        counted = box_parts.box_joint(cfg)[0]
        assert counted == rail_cells(cfg) == cells, (depth, counted, rail_cells(cfg))
        assert any("narrowest cut in the finger joints" in w for w in warnings) == (cfg['BOX_DEPTH'] / cells < cfg['TOOL_D_PRIMARY'])
        if depth == "54.999999995":
            continue                    # a hair under the half: no unit but its own can hold it
        there = float(finger) / 25.4
        for back in (repr(there), repr(there * 25.4)):      # shown in inches, and back
            unit = "in" if back == repr(there) else "mm"
            again, _ = C.config_from_form(dict(good, window_enabled=False, depth=depth, depth_unit="mm", glue_gap="0",
                                               finger_width=back, finger_width_unit=unit, tool_primary=bit))
            assert box_parts.box_joint(again)[0] == rail_cells(again) == cells, (depth, back)

    # A number shown in another unit than it was typed in is read as it was typed: a square
    # table stays square, and 24 in high through millimeters is the same master layout.
    def shown_in_mm(values, name):
        full = repr(float(values[name]) * 25.4)
        return dict(values, **{name: full, name + '_unit': "mm", 'typed_as': {name: [full, "mm", values[name], "in"]}})

    bench = {**good, **table_build.STYLE_STARTS["waterfall"], 'table_style': "waterfall", 'table_length': "42",
             'table_width': "24", 'table_height': "24"}
    square = dict(good, table_length="24", table_width="24")
    for values, name in ((bench, 'table_height'), (square, 'table_length')):
        built = [table_build.build_table(table_build.table_config_from_form(form_state.values_in_play(v))[0], "T").files
                 for v in (values, shown_in_mm(values, name))]
        assert built[0] == built[1], f"{name} through millimeters changed a file"
    stale = dict(shown_in_mm(square, 'table_length'), table_length="700")       # typed over since
    assert form_state.values_in_play(stale)['table_length'] == "700"

    # What Generate warns of is known before it, and each has a title.
    bins = dict(good, width="40", height="33", depth="11.5", tilt_bins_enabled=True)
    nested = dict(good, window_enabled=True, window_w="30", window_h="30", hatch_enabled=True)
    # The deeper console has no room for the hand slot; the ramp the warning names has.
    notched = dict(bins, depth="12")
    for values, title in ((notched, "No hand slot in the bins"), (nested, "Cut the rear access lid before the window")):
        cfg, warnings = C.config_from_form(form_state.values_in_play(values))
        assert list(C.build_all(cfg, "TEST", warnings).warnings) == warnings, warnings
        assert title in [n.title for n in form_state.gather(warnings)], warnings

    cfg, warnings = C.config_from_form(form_state.values_in_play(notched))
    ramp = re.search(r"Ramp Angle of (\d+) degrees", next(w for w in warnings if "notch" in w))[1]
    for angle, told in ((ramp, 0), (str(int(ramp) + 1), 1)):
        _, warnings = C.config_from_form(form_state.values_in_play(dict(notched, tilt_ramp_angle=angle)))
        assert sum("notch" in w for w in warnings) == told, (angle, warnings)

    # The box with its own cleat, the wall's half hooked into the same space.
    cfg, _ = C.config_from_form(dict(good, cleats_enabled=True))
    lo, hi = C.build_model(cfg).bounds()
    said = [float(x) for x in re.findall(r"([\d.]+) in", form_state.assembled_size(cfg))]
    assert cfg['CLEATS_ENABLED'] and abs(said[3] - (hi[1] - lo[1])) < 0.001 and said[2] < said[3], said

    # A mistake left in a field of an option that is off.
    with tempfile.TemporaryDirectory() as folder:
        saved = Path(folder) / "saved.json"
        saved.write_text(json.dumps(dict(good, motor_enabled=False, motor_x_val="1.2.3")))
        out = Path(folder) / "out"
        out.mkdir()
        assert generate_headless.main(["", str(saved), str(out)]) == 0 and list(out.iterdir())
    print("  PASS [Form] one finger count everywhere, warnings before Generate, cleats in the depth, hidden mistakes "
          "harmless without the window too")


def test_cnc37_window_warnings_state_what_is_left():
    # CNC-37: the warning gives the full-thickness wood left beside the window, and a
    # window larger than the panel is reported as reduced.
    small = dict(width="12", height="12", depth="3", stock_thk="0.5", stock_unit="in")
    cfg, warnings = C.config_from_form(form(window_w="10.5", window_h="10.5", **small))
    assert 'Window width 10.500" leaves 0.250" of full-thickness plug on each side (the plug is 11.000").' in warnings, warnings
    assert not any("meets/exceeds" in w for w in warnings)
    cfg, warnings = C.config_from_form(form(window_w="9", window_h="9", **small))
    assert not any(w.startswith("Window") for w in warnings), warnings
    cfg, warnings = C.config_from_form(form(window_w="60", window_h="20"))
    assert cfg['WINDOW_WIDTH_IN'] == 39.5 and cfg['WINDOW_HEIGHT_IN'] == 20.0
    assert any(w.startswith('Window width reduced from 60.000" to 39.500"') for w in warnings), warnings
    assert any("only the half-thickness rim is left" in w for w in warnings), warnings
    assert not any("height" in w for w in warnings if w.startswith("Window")), warnings
    print("  PASS [CNC-37] window warnings give the wood left each side; an oversize window is reported as reduced")


def test_cnc38_form_mistakes_are_plain_sentences():
    # CNC-38: every unreadable field raises InputError (which the window shows without a
    # traceback) and is named as the window labels it; none is silently ignored.
    cases = (
        (form(width="4..0"), "Width is not a number: '4..0'"),
        (form(tool_primary=""), "Router Bit is blank"),
        (form(tool_primary="1/4"), "Router Bit is not a number: '1/4'"),
        (form(motor_x_val="left"), "Motor X is not a number: 'left'"),
        (form(hatch_width_pct="abc"), "The rear access panel's Width % is not a number: 'abc'"),
        (form(hatch_height_pct=""), "The rear access panel's Height % is blank"),
        (form(hatch_raise="1,5"), "The rear access panel's Raise Panel is not a number"),
        (form(bottom_hatch_enabled=True, bottom_hatch_w="4.x"), "The bottom access panel's Width is not a number"),
        (form(bottom_hatch_enabled=True, bottom_hatch_w="4.559", bottom_hatch_x_pct="mid"),
         "The bottom access panel's X Position % is not a number: 'mid'"),
        (form(width="nan"), "Width is not a number"),
    )
    for values, expected in cases:
        msg = input_error(values)
        assert expected in msg and "Traceback" not in msg, msg
    assert issubclass(C.InputError, ValueError)
    try:
        C.require_output_folder(os.path.join(HERE, "no such folder"))
        raise AssertionError("a missing output folder was accepted")
    except C.InputError:
        pass
    # A switched-off feature's fields are not read.
    C.config_from_form(form(hatch_enabled=False, hatch_width_pct="abc", motor_enabled=False))
    print(f"  PASS [CNC-38] {len(cases)} form mistakes each raise one sentence naming the field")


def test_cnc41_short_box_leaves_cleats_out():
    # CNC-41: a 4 in high cleat is centered a third of the way down the back panel, so a
    # box under 6 in high cannot carry it: the cleats are left out and the dialog says so.
    short = dict(width="20", depth="3", window_enabled=False, hatch_enabled=False, motor_enabled=False)
    cfg, warnings = C.config_from_form(form(height="5", **short))
    assert cfg['CLEATS_ENABLED'] is False
    assert any(w.startswith('French cleats left out: a 4" high cleat needs a box at least 6" high') for w in warnings), warnings
    b = C.build_all(cfg, "TEST", warnings)
    assert not any("CLEAT" in name.upper() for name in b.files), list(b.files)
    assert "CLEAT" not in b.files[b.master_key]
    cfg, warnings = C.config_from_form(form(height="6", **short))
    assert cfg['CLEATS_ENABLED'] is True and warnings == [], warnings
    print("  PASS [CNC-41] a 5 in high box leaves the cleats out with a warning; a 6 in high box keeps them")


def test_cnc32_bottom_panel_errors_surface():
    # CNC-32: an error while drawing the bottom access panel stops the run; it used to be
    # printed, and the rail came back without its opening, shelf, holes or lid.
    cfg = copy.deepcopy(BASE)
    cfg.update({"BOTTOM_HATCH_ENABLED": True, "BOTTOM_HATCH_WIDTH": None, "BOTTOM_HATCH_X_PCT": 50.0})
    try:
        C.build_all(cfg, "TEST")
    except TypeError:
        print("  PASS [CNC-32] an error inside the bottom access panel stops the run")
        return
    raise AssertionError("CNC-32: a bottom access panel that cannot be drawn was passed over")


def test_cnc35_failed_run_leaves_no_folder():
    # CNC-35: the output folder is made only after everything is built.
    import tempfile
    cfg = copy.deepcopy(BASE)
    cfg.update({"BOTTOM_HATCH_ENABLED": True, "BOTTOM_HATCH_WIDTH": None, "BOTTOM_HATCH_X_PCT": 50.0})
    with tempfile.TemporaryDirectory() as tmp:
        out = C.require_output_folder(tmp)
        try:
            C.generate(cfg, [], out)
            raise AssertionError("the broken run did not fail")
        except TypeError:
            pass
        assert os.listdir(tmp) == [], os.listdir(tmp)
        assert C.next_version(out) == 1
    print("  PASS [CNC-35] a run that fails leaves no folder and does not use up the number")


def test_cnc107_a_failed_layout_check_marks_the_folder():
    # CNC-107: a set that failed the layout check says so on disk, in the folder's name and in
    # a text file, and still uses up its number; a set that passed is named as before.
    sign = "0 DO NOT CUT - layout check failed.txt"
    with tempfile.TemporaryDirectory() as tmp:
        out = C.require_output_folder(tmp)
        for module, make, bad, good, name in (
                (C, C.generate, form(width="100"), form(), "Box SVGs"),
                (TB, TB.generate_table, table_form(table_length="100"), table_form(), "Table SVGs")):
            read = module.config_from_form if module is C else module.table_config_from_form
            _, d1, b1 = make(*read(bad), out)
            _, d2, b2 = make(*read(good), out)
            assert not b1.passed and b2.passed, (b1.report, b2.report)
            assert (d1.name, d2.name) == (f"{name} v1 DO NOT CUT", f"{name} v2"), (d1, d2)
            assert "LAYOUT CHECK FAILED" in (d1 / sign).read_text(encoding="utf-8")
            assert sorted(os.listdir(d1))[0] == sign and not (d2 / sign).exists()
    print("  PASS [CNC-107] a set that fails the layout check says DO NOT CUT in its folder's name and in a file")


def test_cnc101_motor_x_stays_on_the_rail():
    # CNC-101: Motor X is checked along the bottom rail, between the corner fingers.
    for x in ("16", "10", "2000", "-50"):
        cfg, warnings = C.config_from_form(form(motor_x_val=x))
        assert any(w.startswith("Motor pocket left out") and "along a bottom rail" in w for w in warnings), (x, warnings)
        b = C.build_all(cfg, "TEST", warnings)
        assert b.passed and not any("BOTTOM_RAIL_POCKETS" in f or "BOTTOM_RAIL_HOLES" in f for f in b.files), x
    cfg, warnings = C.config_from_form(form())          # blank: the middle of the rail
    assert not any("Motor pocket" in w for w in warnings), warnings
    b = C.build_all(cfg, "TEST", warnings)
    assert b.passed and any("BOTTOM_RAIL_POCKETS" in f for f in b.files)
    # The layout check fails a hole moved outside its part's outline.
    svg = b.files[b.master_key]
    m = re.search(r'(<path d=")([^"]*)(" [^>]*id="BOTTOM_HOLE")', svg)
    assert m, "no bottom rail hole path in the master layout"
    bad = svg.replace(m.group(0), m.group(1) + m.group(2) + " M -30 -30 h 0.2 v 0.2 h -0.2 z" + m.group(3), 1)
    ok, report = C.verify_dimensions(bad, C.CONFIG)
    assert not ok and "reach outside its outline" in report, report
    print("  PASS [CNC-101] Motor X 16, 10, 2000 and -50 leave the pocket out; blank builds it; a stray hole fails the layout check")


def test_cnc103_rear_panel_clears_the_cleat_body():
    # CNC-103: 40 in box, Raise 0.27 in: Height % 60 reaches under the cleat, 55 does not.
    for pct, cleats, kept in (("60", True, False), ("55", True, True), ("60", False, True)):
        cfg, warnings = C.config_from_form(form(hatch_height_pct=pct, cleats_enabled=cleats))
        left_out = any(w.startswith("Rear access panel left out") for w in warnings)
        assert left_out != kept and cfg['HATCH_ENABLED'] == kept, (pct, cleats, warnings)
    print("  PASS [CNC-103] the rear access panel is kept clear of the cleat's whole body")


def test_cnc102_glue_gap_is_kept_under_half_a_finger():
    # CNC-102: a Glue Gap of half a finger or more thins, removes or inverts the fingers.
    # 0.5 typed with inches chosen, where 0.5 mm was meant, is the likely slip.
    cases = (
        (form(glue_gap="0.5", glue_gap_unit="in"), "Glue Gap (12.700 mm, 0.5000 in) must be less than half the width of a finger"),
        (form(glue_gap="8", glue_gap_unit="mm"), "Check its in/mm switch"),
        (form(glue_gap="-0.5", glue_gap_unit="mm"), "Glue Gap must be zero or more"),
        (form(depth="2.5", glue_gap="6.35", glue_gap_unit="mm"), "half the width of a finger (6.350 mm)"),
    )
    for values, expected in cases:
        msg = input_error(values)
        assert expected in msg, msg
    for gap in ("0", "0.5", "6.3"):
        cfg, _ = C.config_from_form(form(depth="2.5", glue_gap=gap, glue_gap_unit="mm"))
        build = C.build_all(cfg, "TEST")
        assert build.passed, (gap, build.report)
    print(f"  PASS [CNC-102] {len(cases)} glue gaps that ruin the fingers are refused; zero to under half a finger builds")


def joint_warnings(values):
    return [w for w in C.config_from_form(values)[1] if "have no fingers" in w or "narrowest cut" in w]


def test_cnc106_shallow_box_is_named_a_butt_joint():
    # CNC-106: under 1.5 finger widths deep the layout has one finger the full depth, so
    # nothing interlocks. The run goes on and the result says so.
    w = joint_warnings(form(depth="0.8"))
    assert len(w) == 1 and "Depth (0.800 in) is less than 1.5 times the Finger Width" in w[0], w
    assert "Finger Width of 13.5 mm or less" in w[0], w
    assert C.compute_finger_layout(0.8 * 25.4, 13.5)[0] == 3
    w = joint_warnings(form(depth="0.8", finger_width="0.6", finger_width_unit="in"))
    assert "Finger Width of 0.533 in or less" in w[0], w
    assert C.compute_finger_layout(0.8 * 25.4, 0.533 * 25.4)[0] == 3
    # 22.5 mm is 1.5 times 15 mm: three cells, no warning.
    assert not joint_warnings(form(depth="22.5", depth_unit="mm"))
    assert not joint_warnings(form())
    print("  PASS [CNC-106] a box too shallow for fingers is named a butt joint, with the finger width that fixes it")


def test_cnc106_router_bit_is_checked_against_the_joint():
    # CNC-106: the bit must enter the gap between two fingers (a cell plus the Glue Gap)
    # and, from five cells up, a side rail's closed socket (one cell).
    w = joint_warnings(form(depth="1", tool_primary="0.375"))            # 3 cells of 8.47 mm, gap 0.5 mm
    assert len(w) == 1 and "Router Bit (0.375 in) is wider than the narrowest cut in the finger joints (0.353 in)" in w[0], w
    assert "at this Depth no Finger Width gives fingers it can cut" in w[0], w
    # Each finger width the warning names clears it.
    w = joint_warnings(form(depth="2.5", finger_width="3", tool_primary="0.25"))     # 21 cells of 3.02 mm
    assert len(w) == 1 and "Finger Width of 12.7 mm or more" in w[0], w
    assert not joint_warnings(form(depth="2.5", finger_width="12.7", tool_primary="0.25"))
    w = joint_warnings(form(depth="28", depth_unit="mm", finger_width="5", tool_primary="0.375"))   # only 3 cells fit
    assert len(w) == 1 and w[0].endswith("Finger Width of 18.6 mm."), w
    assert not joint_warnings(form(depth="28", depth_unit="mm", finger_width="18.6", tool_primary="0.375"))
    assert not joint_warnings(form(depth="1", tool_primary="0.25"))
    # Asking for twice the bit always fits, at every depth that gets fingers.
    for bit in (0.0625, 0.125, 0.25, 0.375, 0.5):
        for tenth_mm in range(int(3 * bit * 254) + 1, 3000, 7):
            values = form(depth=str(tenth_mm / 10), depth_unit="mm", stock_thk="3", stock_unit="mm",
                          tool_primary=str(bit), finger_width=str(2 * bit), finger_width_unit="in", glue_gap="0")
            assert not [x for x in joint_warnings(values) if "narrowest cut" in x], (bit, tenth_mm)
    print("  PASS [CNC-106] a router bit wider than the joint's narrowest cut is named, with the finger width that fits")


def test_cnc106_finger_width_has_a_floor():
    # CNC-106: a Finger Width near zero used to stop the run with a crooked-edge traceback.
    for width, unit in (("0.01", "mm"), ("0.2", "mm"), ("0.99", "mm"), ("0.03", "in")):
        msg = input_error(form(finger_width=width, finger_width_unit=unit, glue_gap="0"))
        assert "Finger Width (" in msg and "must be at least 1 mm (0.039 in)" in msg, msg
    cfg, _ = C.config_from_form(form(finger_width="1", glue_gap="0"))
    assert C.build_all(cfg, "TEST").passed
    print("  PASS [CNC-106] a Finger Width under 1 mm is refused by name; 1 mm builds")


def test_cnc106_lid_fit_keeps_a_rim_and_a_plug():
    # CNC-106: Shrink Lid Fit used to accept a rim of zero or less (no step) and a rim of
    # half the panel or more (a plug with a negative width, under "layout check passed").
    box = dict(width="14", height="20", depth="2.5", lid_fit_unit="mm")       # stock 15 mm, 0.591 in
    cases = (
        (form(lid_fit_adjustment="-15", **box), "Shrink Lid Fit (-0.591 in) takes away the whole rim"),
        (form(lid_fit_adjustment="-20", **box), "Enter more than -0.591 in, which is minus the Stock Thickness"),
        (form(lid_fit_adjustment="200", **box), "Shrink Lid Fit (7.874 in) leaves no plug on the front and back panels. Enter 6.409 in or less."),
        (form(lid_fit_adjustment="6.41", lid_fit_unit="in", width="14", height="20", depth="2.5"), "leaves no plug"),
        (form(hinged_lid_enabled=True, lid_gap="7", **box), "Lid Gap (7.000 in) leaves no plug on the front panel. Enter 6.409 in or less."),
    )
    for values, expected in cases:
        msg = input_error(values)
        assert expected in msg, msg
    # Each limit the messages name builds, with a plug of positive size.
    for values in (form(lid_fit_adjustment="6.409", lid_fit_unit="in", width="14", height="20", depth="2.5"),
                   form(lid_fit_adjustment="-14.9", **box),
                   form(hinged_lid_enabled=True, lid_gap="6.409", **box),
                   form(lid_fit_adjustment="0.5", **box)):
        cfg, _ = C.config_from_form(values)
        assert 0 < cfg['BACK_RIM_WIDTH_IN'] and 2 * cfg['FRONT_RIM_WIDTH_IN'] < 14, cfg['FRONT_RIM_WIDTH_IN']
        b = C.build_all(cfg, "TEST")
        assert b.passed, b.report
        assert "--" not in b.files[b.master_key], "a negative length in the master layout"
    print(f"  PASS [CNC-106] {len(cases)} Shrink Lid Fit and Lid Gap values that leave no rim or no plug are refused; the limits build")


def test_cnc36_crooked_edge_stops_the_run():
    # CNC-36: a failed straightness check on a rail or the bezel reaches the caller.
    import box_parts
    real = box_parts.validate_rail_edge_straightness
    for part in ("FRONT_BEZEL_PERIMETER", "TOP_RAIL_PERIMETER"):
        def crooked(path_d, name, part=part):
            if name == part:
                raise ValueError(f"{name}: edge is not straight")
            return real(path_d, name)
        box_parts.validate_rail_edge_straightness = crooked
        try:
            C.build_all(copy.deepcopy(BASE), "TEST")
            raise AssertionError(f"CNC-36: a crooked {part} was passed over")
        except ValueError as e:
            assert "edge is not straight" in str(e)
        finally:
            box_parts.validate_rail_edge_straightness = real
    print("  PASS [CNC-36] a crooked bezel or rail edge stops the run")


def test_cnc42_finder_label_takes_the_path_as_an_argument():
    # CNC-42: the file's path is handed to osascript as an argument; no line of the
    # script contains it, so a quote in a folder name cannot change the script.
    path = '/Users/someone/My "CNC" folder/MASTER_LAYOUT_COMBINED_v1.svg'
    cmd = C.mac_label_command(path, 6)
    assert cmd[0] == "osascript" and cmd[-2:] == [path, "6"], cmd
    assert not any("CNC" in part or "someone" in part for part in cmd[:-2]), cmd
    print("  PASS [CNC-42] the Finder label script receives the path as an argument")


def blender_script(cfg):
    """The Blender script for cfg, generated in memory."""
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    rails = {k: C.generate_rail_parts(n, hz, m, "T")[1] for k, n, hz, m in (
        ("TOP", "TOP_RAIL", True, False), ("BOTTOM", "BOTTOM_RAIL", True, True),
        ("LEFT", "LEFT_RAIL", False, False), ("RIGHT", "RIGHT_RAIL", False, False))}
    _, gf = C.generate_front_bezel_parts("T")
    _, gb = C.generate_back_panel_parts("T")
    return C._get_blender_generator()("T", C.CONFIG, rails, gf, gb)


def test_cnc14_cleat_holes_symmetric():
    # CNC-14: the box cleat's four screw holes and the back panel's matching holes use a
    # mirror-symmetric pattern (5 %, 1/3, 2/3, 95 %), so they line up whichever face each
    # part is cut from. Report's check 14, then the geometry itself.
    pcts = C.CLEAT_HOLE_FRACTIONS
    assert sorted(round(1 - p, 4) for p in pcts) == sorted(round(p, 4) for p in pcts), pcts
    cfg = dict(copy.deepcopy(BASE), CLEATS_ENABLED=True)
    C.CONFIG.clear(); C.CONFIG.update(cfg)
    _, gb = C.generate_back_panel_parts("T")
    fc, cd = C.generate_french_cleats("T")
    W, cw = 14.0, cd["cleat_w"]
    start = (W - cw) / 2.0
    cleat_x = sorted(x - 2.0 for x, _, _ in circles(fc["CLEAT_BOX_HOLES_THROUGH.vT.svg"]))
    panel_from_back = sorted(W - (x - 2.0) - start for x, _ in gb["holes"])   # panel seen from its other face
    assert len(cleat_x) == 4 and all(abs(a - b) < 2e-4 for a, b in zip(panel_from_back, cleat_x)), (panel_from_back, cleat_x)
    script = blender_script(cfg)
    assert "hole_pcts = [0.05, 0.3333333333333333, 0.6666666666666666, 0.95]" in script
    print("  PASS [CNC-14] cleat and back-panel holes symmetric (5 %, 1/3, 2/3, 95 %) and meet when mirrored")



def test_cnc19_preview_hatch_matches_cut():
    # CNC-19: the Blender preview draws both access panels from the cut files' numbers: the
    # entered glue gap (not a fixed 0.5 mm), the 0.64" and 0.6" lips, and the rear opening's
    # size and height above the bottom edge.
    cfg = copy.deepcopy(BASE)
    cfg.update({"FIT_TOLERANCE": 0.4, "BOX_DEPTH": 6.1 * 25.4, "HATCH_ENABLED": True,
                "HATCH_WIDTH_PCT": 50.0, "HATCH_HEIGHT_PCT": 33.0, "HATCH_RAISE_IN": 3.0,
                "BOTTOM_HATCH_ENABLED": True, "BOTTOM_HATCH_WIDTH": 3.0 * 25.4,
                "BOTTOM_HATCH_HEIGHT": C.BOTTOM_HATCH_HEIGHT_IN * 25.4, "BOTTOM_HATCH_X_PCT": 50.0})
    main = blender_script(cfg)
    compile(main, "OPEN_ME_IN_TRIVISION", "exec")
    val = lambda k: float(re.search(r"'" + k + r"': ([-\d.e]+)", main).group(1))
    fb, _ = C.generate_back_panel_parts("T")
    (ox, oy, ow, oh), _shelf = rects(fb["BACK_PANEL_HATCH_CUT.vT.svg"])
    assert abs(val("FIT_TOLERANCE_M") - 0.0004) < 1e-9
    assert abs(val("REAR_HATCH_FLANGE_M") - 0.64 * 0.0254) < 1e-6 and abs(val("BOTTOM_HATCH_FLANGE_M") - 0.6 * 0.0254) < 1e-6
    assert abs(val("REAR_HATCH_OPEN_W_M") - ow * 0.0254) < 5e-6 and abs(val("REAR_HATCH_OPEN_H_M") - oh * 0.0254) < 5e-6
    assert abs(val("REAR_HATCH_OPEN_BOTTOM_M") - (2.0 + 14.0 - (oy + oh)) * 0.0254) < 5e-6
    assert "glue_gap = 0.0005" not in main
    # The bottom rail's outline came back as the motor pocket's.
    _, with_hatch = C.generate_rail_parts("BOTTOM_RAIL", True, True, "T")
    C.CONFIG["BOTTOM_HATCH_ENABLED"] = False
    _, without = C.generate_rail_parts("BOTTOM_RAIL", True, True, "T")
    assert with_hatch == without, "the bottom rail's outline changed when the access panel was switched on"
    print("  PASS [CNC-19] the Blender script uses the entered glue gap, the 0.64/0.6 in lips and the cut rear opening")


def test_cnc44_one_blender_script():
    # CNC-44: one Blender script, the one that adds the box to the open scene. Every name it
    # calls is defined in it (the script taken out stopped at the first cleat, undefined),
    # and it is told which of the cleats and access panels this box has.
    import ast, builtins
    form = dict(C.FORM_DEFAULTS, width="24", height="18", depth="6", window_w="20", window_h="14")
    for cleats, rear, bottom in ((True, True, False), (False, False, True), (False, False, False)):
        cfg, warnings = C.config_from_form(dict(form, cleats_enabled=cleats, hatch_enabled=rear, hatch_width_pct="50",
                                                hatch_height_pct="33", hatch_raise="0.5", motor_enabled=False,
                                                bottom_hatch_enabled=bottom, bottom_hatch_w="6"))
        files = C.build_all(cfg, "T", warnings).files
        assert [n for n in files if n.endswith(".py")] == ["OPEN_ME_IN_TRIVISION_vT.py"], sorted(files)
        tree = ast.parse(files["OPEN_ME_IN_TRIVISION_vT.py"])
        defined = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        imported = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        called = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert called <= defined | imported | set(dir(builtins)), called - defined
        for key, on in (("CLEATS_ENABLED", cleats), ("HATCH_ENABLED", rear), ("BOTTOM_HATCH_ENABLED", bottom)):
            assert f"'{key}': {on}," in files["OPEN_ME_IN_TRIVISION_vT.py"], (key, on)
    print("  PASS [CNC-44] one Blender script; it draws the cleats and access panels the box has, and no others")


def test_cnc211_blender_script_keeps_the_selection():
    # CNC-211: the script works in Object mode with nothing of the scene selected, and puts
    # the mode, the selection and the active object back, also when it stops with an error.
    # The function is run from the generated script on a stand-in for Blender.
    import ast
    from types import SimpleNamespace as NS

    class Thing:
        def __init__(self, chosen):
            self.chosen, self.mode = chosen, 'OBJECT'

        def select_get(self):
            return self.chosen

        def select_set(self, on):
            self.chosen = on

    class Things(list):
        active = None

    cfg, warnings = C.config_from_form(form(width="24", height="18", depth="6"))
    tree = ast.parse(C.build_all(cfg, "T", warnings).files["OPEN_ME_IN_TRIVISION_vT.py"])
    keep = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "add_box_keeping_the_selection")
    assert ast.unparse(tree.body[-1].body[0]) == "add_box_keeping_the_selection()"
    for mode, has_active, fails in (('OBJECT', True, False), ('EDIT', True, False), ('EDIT', True, True), ('OBJECT', False, False)):
        prism, twin, other = Thing(True), Thing(True), Thing(False)
        things = Things([prism, twin, other])
        things.active = prism if has_active else None
        prism.mode = twin.mode = mode

        def mode_set(mode):
            for t in things:
                if t.chosen or t is things.active:
                    t.mode = mode

        space = {'bpy': NS(context=NS(view_layer=NS(objects=things)), ops=NS(object=NS(mode_set=mode_set)))}
        exec(compile(ast.Module([keep], []), "script", "exec"), space)
        seen = []

        def work():
            seen.append([(t.chosen, t.mode) for t in things])
            part = Thing(True)
            things.append(part)
            things.active = part
            if fails:
                raise RuntimeError("stopped")

        space['create_shadowbox_assembly'] = work
        try:
            space['add_box_keeping_the_selection']()
            assert not fails
        except RuntimeError:
            assert fails
        assert seen == [[(False, 'OBJECT')] * 3], (mode, seen)
        assert [t.chosen for t in things] == [True, True, False, False] and things.active is (prism if has_active else None)
        assert [t.mode for t in things] == [mode, mode, 'OBJECT', 'OBJECT'], [t.mode for t in things]
    print("  PASS [CNC-211] the Blender script leaves what was selected alone, and selected again, in the mode it found")


class ScriptMesh:
    """Stands in for one bmesh of the generated Blender script: it keeps the points and the
    faces, and turns the faces outward when the script asks."""
    def __init__(self):
        from types import SimpleNamespace as NS
        self.points, self.loops, self.outward = [], [], False
        self.verts = NS(new=lambda co: self.points.append(co) or len(self.points) - 1)
        self.faces = type("Faces", (list,), {"new": lambda _, loop: self.loops.append(list(loop))})()

    def to_mesh(self, mesh):
        self.saved_volume = abs(self.volume()) if self.outward else self.volume()

    def free(self):
        pass

    def volume(self):
        """Below zero when the faces point inward."""
        total = 0.0
        for loop in self.loops:
            a = self.points[loop[0]]
            for j, k in zip(loop[1:], loop[2:]):
                b, c = self.points[j], self.points[k]
                total += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2])
                          + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
        return total

    def closed(self):
        """Every edge is shared by two faces that run along it in opposite directions."""
        edges = [(a, b) for loop in self.loops for a, b in zip(loop, loop[1:] + loop[:1])]
        return len(set(edges)) == len(edges) and all((b, a) in edges for a, b in edges)


def script_names(script):
    """What the generated Blender script defines, with stand-ins for Blender's modules and
    the meshes it builds from here on in the list `meshes`."""
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock, patch
    meshes = []

    def recalc(bm, faces):
        bm.outward = True

    bmesh = NS(new=lambda: meshes.append(ScriptMesh()) or meshes[-1], ops=NS(recalc_face_normals=recalc))
    space = {"__name__": "script"}
    with patch.dict(sys.modules, bpy=MagicMock(), bmesh=bmesh, mathutils=MagicMock()):
        exec(compile(script, "script", "exec"), space)
    return space, meshes


def test_cnc212_blender_window_is_cut():
    # CNC-212: Blender 5.3 cuts nothing with a cutter whose faces point inward.
    from unittest.mock import MagicMock
    cfg, warnings = C.config_from_form(form(width="40", height="30", depth="7", window_w="20", window_h="12"))
    space, meshes = script_names(C.build_all(cfg, "T", warnings).files["OPEN_ME_IN_TRIVISION_vT.py"])
    m, conf, cuts = 0.0254, space["CONFIG"], []
    space["create_stepped_panel"] = MagicMock()
    space["min"] = space["max"] = lambda values: 0.0
    space["apply_boolean_difference"] = lambda part, cutter, delete_cutter: cuts.append(meshes[-1])
    space["create_front_bezel_with_window"]("F", 40 * m, 30 * m, 15 / 1000, conf["WINDOW_WIDTH_M"], conf["WINDOW_HEIGHT_M"],
                                            conf["FRONT_RIM_WIDTH_M"], MagicMock())
    assert len(cuts) == 1 and cuts[0].closed()
    want = 20 * 12 * 3 * 15 / 25.4
    assert abs(cuts[0].saved_volume / m ** 3 - want) < 0.01, (cuts[0].saved_volume / m ** 3, want)
    print("  PASS [CNC-212] the window's cutter in the Blender script is the window's size, its faces outward")


def test_cnc213_blender_box_is_as_deep_as_the_real_one():
    # CNC-213: in the Blender script each panel sits half its thickness inside the rails, as
    # cut, and its inner half is smaller by the panel's own edge step. The assembly is run
    # with a stand-in for each part that keeps its place; Y is front to back, front below 0.
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock
    m = 0.0254

    class Part:
        def __init__(self, name, *args):
            self.name, self.args, self.rotation_euler = name, args, NS(z=0.0)
            self.dimensions, self.location, self.matrix_world = NS(x=1.0), (0, 0, 0), MagicMock()

        def __setattr__(self, name, value):
            if isinstance(value, tuple) and name in ("location", "rotation_euler"):
                value = NS(x=value[0], y=value[1], z=value[2])
            object.__setattr__(self, name, value)

        def select_set(self, on):
            pass

    for lid, gap in ((False, "0"), (True, "0.5")):
        cfg, warnings = C.config_from_form(form(
            width="40", height="30", depth="7", window_w="20", window_h="12", cleats_enabled=True, hinged_lid_enabled=lid,
            glue_gap=gap, glue_gap_unit="mm", hatch_enabled=True, hatch_width_pct="50", hatch_height_pct="33", hatch_raise="0.5"))
        T = C.convert_to_inches(cfg["STOCK_THICKNESS"])
        space, meshes = script_names(C.build_all(cfg, "T", warnings).files["OPEN_ME_IN_TRIVISION_vT.py"])
        stepped_panel, front, back = (space.get(n) for n in ("create_stepped_panel", "create_front_bezel_with_window",
                                                             "create_back_panel_with_holes"))
        made, cuts = {}, []

        def keep(name, *args, **kwargs):
            made[name] = Part(name, *args)
            return made[name]

        for name in ("create_rail_with_rabbets", "create_front_bezel_with_window", "create_back_panel_with_holes",
                     "create_french_cleat", "create_hatch_lid", "create_simple_box", "create_cylinder_cutter"):
            space[name] = keep
        space["create_plywood_materials"] = lambda: (None, None)
        space["apply_end_grain_materials"] = lambda *args: None
        space["parse_svg_path"] = lambda path: []
        space["apply_boolean_difference"] = lambda part, cutter, delete_cutter: cuts.append((part.name, cutter))
        space["bpy"].data.objects.new = lambda name, data: Part(name)
        with contextlib.redirect_stdout(io.StringIO()):
            space["create_shadowbox_assembly"]()
        assert cfg["HATCH_ENABLED"] and cfg["CLEATS_ENABLED"] and bool(cfg["HINGED_LID"]) is lid, warnings
        # The script turns the finished box half round, so front and back have changed sides.
        y = {name: -part.location.y / m for name, part in made.items()}
        near = lambda a, b: abs(a - b) < 1e-4
        front_y, back_y = y["OUTSIDE_FRONT_BEZEL"], y["OUTSIDE_BACK_PANEL"]
        assert near(back_y - front_y + T, 7 + T) and near(back_y - front_y - T, 7 - T), (front_y, back_y)
        assert near(y["OUTSIDE_HATCH_LID"], back_y), "the rear lid is flush with the back panel"
        assert near(y["OUTSIDE_CLEAT_BOX"], back_y + T / 2) and near(y["OUTSIDE_CLEAT_WALL"], back_y + T / 2)
        opening, shelf = (cutter for part, cutter in cuts if part == "OUTSIDE_BACK_PANEL")
        assert near(opening.location.y / m, back_y) and near(shelf.location.y / m - shelf.args[2] / m / 2, back_y)

        # Each panel as built: a closed solid, full size outside and stepped in on the inside.
        space["create_stepped_panel"], space["bpy"].data.objects = stepped_panel, MagicMock()
        for build, part, out, rim in ((front, made["OUTSIDE_FRONT_BEZEL"], -1, cfg["FRONT_RIM_WIDTH_IN"]),
                                      (back, made["OUTSIDE_BACK_PANEL"], 1, cfg["BACK_RIM_WIDTH_IN"])):
            meshes.clear()
            space["min"] = space["max"] = lambda values: 0.0
            build(part.name, *part.args)
            panel = meshes[0]
            assert panel.closed()
            for side, step in ((out, 0.0), (-out, rim)):
                face = [p for p in panel.points if near(p[1] / m, side * T / 2)]
                assert len(face) == 4 and all(near(abs(p[0]) / m, 20 - step) and near(abs(p[2]) / m, 15 - step) for p in face), (part.name, face)
            want = T / 2 * (40 * 30 + (40 - 2 * rim) * (30 - 2 * rim))
            assert abs(panel.saved_volume / m ** 3 - want) < 0.01, (panel.saved_volume / m ** 3, want)
    print("  PASS [CNC-213] a 7 in box in 15 mm stock is 7.591 in front to back in the Blender script, 6.409 in clear inside")


def test_cnc39_cnc40_motor_holes_and_center():
    # CNC-40: with Motor X blank the motor sits in the middle of the box; a number typed is
    # kept. CNC-39: its four screw holes are 3.4 mm in the rail and in the bottom lid.
    for width, glue in (("40", "0.5"), ("24", "0"), ("14", "0.2")):
        form = dict(C.FORM_DEFAULTS, width=width, height="18", depth="6", glue_gap=glue, glue_gap_unit="mm", window_enabled=False,
                    cleats_enabled=False, hatch_enabled=False, motor_enabled=True)
        for typed in ("", "100"):
            cfg, warnings = C.config_from_form(dict(form, motor_x_val=typed))
            files = C.build_all(cfg, "T", warnings).files
            (px, _, pw, _), = rects(files["BOTTOM_RAIL_POCKETS.vT.svg"])
            ends = [float(x) for x in re.findall(r"[ML] ([-\d.]+) [-\d.]+", files["BOTTOM_RAIL_PERIMETER.vT.svg"])]
            low, high = min(ends), max(ends)
            want = (low + high) / 2 if not typed else low + 100 / 25.4
            assert abs(px + pw / 2 - want) < 2e-3 + float(glue) / 25.4 * bool(typed), (width, typed, px + pw / 2, want)
            radii = sorted(r for _, _, r in circles(files["BOTTOM_RAIL_HOLES.vT.svg"]))[:4]
            assert all(abs(2 * r * 25.4 - 3.4) < 6e-3 for r in radii), radii
    cfg, warnings = C.config_from_form(dict(form, width="24", motor_enabled=False, bottom_hatch_enabled=True, bottom_hatch_w="6"))
    lid = C.build_all(cfg, "T", warnings).files["BOTTOM_RAIL_HATCH_LID.vT.svg"]
    assert sum(abs(2 * r * 25.4 - 3.4) < 6e-3 for _, _, r in circles(lid)) == 4, circles(lid)
    print("  PASS [CNC-39, CNC-40] motor in the middle when Motor X is blank; 3.4 mm screw holes in the rail and the lid")


# ==============================================================================
# The Wood view: the 3D model (box_model) and its picture (wood_view)
# ==============================================================================

# Four boxes that between them switch every feature on and off.
WOOD_BOXES = {
    "40 in, 15 mm": dict(window_w="36", window_h="36"),
    "14 in, no glue gap": dict(width="14", height="14", depth="2.5", window_w="12", window_h="12",
                               glue_gap="0", hatch_raise="0.5"),
    "24 x 18 x 6 in, half-inch stock, both access panels": dict(
        width="24", height="18", depth="6", stock_thk="0.5", stock_unit="in", finger_width="20",
        window_w="20", window_h="14", motor_enabled=False, bottom_hatch_enabled=True, bottom_hatch_w="6"),
    "12 mm, wide fingers, plain": dict(width="18", height="10", depth="3", stock_thk="12", finger_width="30",
                                       window_enabled=False, cleats_enabled=False, hatch_enabled=False,
                                       motor_enabled=False),
}


# What a rounded corner takes off a square one, as a share of the radius squared: the
# model's arc is ARC_STEPS_PER_QUARTER (five) straight pieces, a little inside the true curve.
ARC_CORNER = 1 - 2.5 * math.sin(math.radians(18))


def wood_model(changes):
    cfg, _ = C.config_from_form(form(**changes))
    return cfg, C.build_model(cfg)


def test_wood_triangles_cover_their_outline():
    """The model's own polygon-to-triangles routine: the triangles of a shape add up to its
    area, cover every point inside it once and no point outside it."""
    M = C.box_model
    comb = [(0, 0), (9, 0), (9, 4), (7, 4), (7, 2), (5, 2), (5, 4), (3, 4), (3, 1.5), (1, 1.5), (1, 4), (0, 4)]
    plate = [(0, 0), (10, 0), (10, 6), (0, 6)]
    shapes = {
        "comb": [comb],
        "plate with a round and a square hole": [plate, M.circle_ring(3, 3, 1.25), M.rect_ring(6, 1, 2.5, 3, hole=True)],
        "plate with thirty holes": [plate] + [M.circle_ring(0.8 + 0.6 * (i % 15), 2 + 2 * (i // 15), 0.2) for i in range(30)],
        "rounded L": [M.round_inside_corners(M.clean_ring([(0, 0), (6, 0), (6, 2), (2, 2), (2, 5), (0, 5)]), 0.5)],
    }
    for label, rings in shapes.items():
        tris, refined = M.triangulate(rings)
        want = abs(M.ring_area(rings[0])) - sum(abs(M.ring_area(h)) for h in rings[1:])
        got = M.triangles_area(tris)
        # (points are kept to seven decimals, so a shape with many holes can differ in the sixth)
        assert abs(got - want) < 1e-5, f"{label}: triangles cover {got}, the shape is {want}"
        assert abs(sum(M.ring_area(r) for r in refined) - sum(M.ring_area(r) for r in rings)) < 1e-5, label

        def covered(x, y):
            n = 0
            for ax, ay, bx, by, cx, cy in tris:
                d1 = (x - bx) * (ay - by) - (ax - bx) * (y - by)
                d2 = (x - cx) * (by - cy) - (bx - cx) * (y - cy)
                d3 = (x - ax) * (cy - ay) - (cx - ax) * (y - ay)
                if not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0)):
                    n += 1
            return n
        for i in range(40):
            for j in range(24):
                x, y = 0.123 + i * 0.2531, 0.071 + j * 0.2517
                inside = M.point_in_ring(x, y, rings[0]) and not any(M.point_in_ring(x, y, h) for h in rings[1:])
                assert covered(x, y) == (1 if inside else 0), f"{label}: point ({x:.3f}, {y:.3f}) covered {covered(x, y)} times"

    # Every part of every test box: each solid's triangles equal its outline less its holes,
    # and the outline the SVG file draws triangulates to its own area.
    for label, changes in WOOD_BOXES.items():
        cfg, model = wood_model(changes)
        solids = 0
        for part in model.parts:
            for solid in part.solids:
                want = abs(M.ring_area(solid.rings[0])) - sum(abs(M.ring_area(h)) for h in solid.rings[1:])
                got = M.triangles_area(solid.tris)
                assert abs(got - want) < 1e-5, f"{label} {part.name}: triangles {got} vs outline {want}"
                solids += 1
            tris, _ = M.triangulate([part.nominal])
            assert abs(M.triangles_area(tris) - abs(M.ring_area(part.nominal))) < 1e-6, f"{label} {part.name}: nominal outline"
        # A rail is its outline's volume less what the roundover bit takes off: its fingers'
        # seating edges on the inside face (the rounded socket corners beside them put a
        # little back), and on the outside face the edge of every internal cut, which runs
        # down each finger's side, one radius back into the body and across the foot of
        # each gap. No rail is ever more than its outline, and none loses more than a full
        # roundover on all of those. The top rail also gives up a sliver at each finger
        # root (see _rail), well under a thousandth of its volume.
        count, _ = C.compute_finger_layout(cfg['BOX_DEPTH'], cfg['TARGET_FINGER_WIDTH'])
        for name in ("TOP_RAIL", "LEFT_RAIL", "RIGHT_RAIL"):
            rail = model.part(name)
            T = rail.thickness
            want = abs(M.ring_area(rail.nominal)) * T
            edges = 2 * 2 * ((count + 1) // 2)       # both ends of the rail, both edges of each finger
            roundovers = edges * ARC_CORNER * min(M.ROUNDOVER_RADIUS, T) ** 2 * T
            roundovers += ARC_CORNER * M.ROUNDOVER_RADIUS ** 2 * (edges * (T + M.ROUNDOVER_RADIUS)
                                                                 + 2 * cfg['BOX_DEPTH'] / 25.4)
            # and off each finger's tip, along its two sides and its inside edge
            roundovers += ARC_CORNER * M.ROUNDOVER_RADIUS ** 2 * (edges * T + 2 * cfg['BOX_DEPTH'] / 25.4)
            slack = 1e-6 if name != "TOP_RAIL" else 1e-3
            assert -(roundovers + slack * want) < rail.volume() - want < 1e-6 * want, \
                f"{label} {name}: volume {rail.volume()} vs outline x stock {want}, roundovers allow {roundovers}"
    print(f"  PASS [Wood] triangles equal each outline's area: {len(shapes)} test shapes and every part of {len(WOOD_BOXES)} boxes")


def test_wood_model_sizes():
    """The assembled model is the box in the form: its width and height, rails as deep as
    the Depth field, the front and back panels each half the stock proud of the rails, and
    every part one stock thickness."""
    tol = 2e-4      # the part files round to four decimals
    assert [C.ply_count(mm) for mm in (6, 9, 12, 15, 18)] == [5, 7, 9, 11, 13]
    for label, changes in WOOD_BOXES.items():
        cfg, model = wood_model(changes)
        W, H, D, T = (cfg[k] / 25.4 for k in ('TOTAL_WIDTH', 'TOTAL_HEIGHT', 'BOX_DEPTH', 'STOCK_THICKNESS'))
        rails = ("TOP_RAIL", "BOTTOM_RAIL", "LEFT_RAIL", "RIGHT_RAIL")
        box = rails + ("FRONT_BEZEL", "BACK_PANEL", "HATCH_LID", "BOTTOM_HATCH_LID")
        lo, hi = model.bounds(box)
        assert abs(hi[0] - lo[0] - W) < tol and abs(hi[2] - lo[2] - H) < tol, f"{label}: {hi[0] - lo[0]} x {hi[2] - lo[2]}"
        assert abs(lo[0] + W / 2) < tol and abs(lo[2] + H / 2) < tol, f"{label}: not centered"
        rlo, rhi = model.bounds(rails)
        assert abs(rhi[1] - rlo[1] - D) < tol and abs(rhi[0] - rlo[0] - W) < tol and abs(rhi[2] - rlo[2] - H) < tol, \
            f"{label}: the rails span {rhi[0] - rlo[0]} x {rhi[1] - rlo[1]} x {rhi[2] - rlo[2]}"
        assert abs(hi[1] - lo[1] - (D + T)) < tol, f"{label}: front to back {hi[1] - lo[1]}, expected depth + stock {D + T}"
        for part in model.parts:
            z0, z1 = part.z_range()
            assert abs(z0) < 1e-6 and abs(z1 - T) < 1e-6 and abs(part.thickness - T) < 1e-12, \
                f"{label} {part.name}: runs from {z0} to {z1} through a {T} in sheet"
            plo, phi = part.bounds()
            thin = min(phi[i] - plo[i] for i in range(3))
            assert abs(thin - T) < tol, f"{label} {part.name}: {thin} in thick, stock is {T}"
        names = {p.name for p in model.parts}
        for name, key in (("HATCH_LID", 'HATCH_ENABLED'), ("BOTTOM_HATCH_LID", 'BOTTOM_HATCH_ENABLED'),
                          ("CLEAT_BOX", 'CLEATS_ENABLED'), ("CLEAT_WALL", 'CLEATS_ENABLED')):
            assert (name in names) == bool(cfg[key]), f"{label}: {name} present is {name in names}, {key} is {cfg[key]}"
        # The two cleats hook together: they share a 45 degree face and do not overlap.
        if cfg['CLEATS_ENABLED']:
            a, b = model.part("CLEAT_BOX"), model.part("CLEAT_WALL")
            (alo, ahi), (blo, bhi) = a.bounds(), b.bounds()
            assert abs(alo[1] - (D / 2 + T / 2)) < tol and abs(blo[1] - alo[1]) < tol and abs(bhi[2] - alo[2] - T) < tol
            # (test points sit off the shared face itself: j + 0.3, not j + 0.5)
            pts = [(0.3, alo[1] + T * (i + 0.5) / 40, alo[2] + T * (j + 0.3) / 40) for i in range(40) for j in range(40)]
            both = sum(1 for p in pts if a.contains(*p) and b.contains(*p))
            neither = sum(1 for p in pts if not a.contains(*p) and not b.contains(*p))
            assert both == 0 and neither == 0, f"{label}: of 1600 points where the cleats hook, {both} are in both and {neither} in neither"
    print(f"  PASS [Wood] {len(WOOD_BOXES)} boxes: width and height as entered, rails as deep as Depth, "
          f"panels half the stock proud, every part one stock thick")


def test_wood_inside_corners_are_rounded_in_the_model_only():
    """The window's corners are round in the model, by the router bit's radius, while the
    SVG files stay square: building the model changes nothing in what Generate writes."""
    M = C.box_model
    cfg, _ = C.config_from_form(form(window_w="30", window_h="20"))
    before = C.build_all(cfg, "TEST").files
    model = C.build_model(cfg)
    after = C.build_all(cfg, "TEST").files
    assert before == after, "building the 3D model changed the generated files"
    assert "M 7.0000 12.0000 L 7.0000 32.0000 L 37.0000 32.0000 L 37.0000 12.0000 Z" in \
        before["FRONT_BEZEL_WINDOW.vTEST.svg"], "the window's SVG outline is not the plain rectangle"
    r = cfg['TOOL_D_PRIMARY'] / 25.4 / 2
    hole = next(s.rings[1] for s in model.part("FRONT_BEZEL").solids if len(s.rings) == 2)
    square, lost = 30.0 * 20.0, (4 - 3.14159265) * r * r
    # (each arc is five straight pieces, which take off about 6% more than the true curve)
    assert len(hole) > 12 and abs(square - abs(M.ring_area(hole)) - lost) < 0.08 * lost, \
        f"window corners: area short by {square - abs(M.ring_area(hole))}, a {r} in radius gives {lost}"
    # Every point of a corner's arc is one radius from the arc's center, a radius in from
    # each side of the square corner at (5, 10).
    arc = [(x, y) for x, y in hole if x < 5.0 + r + 1e-9 and y < 10.0 + r + 1e-9]
    assert len(arc) == M.ARC_STEPS_PER_QUARTER + 1, f"{len(arc)} points on one corner's arc"
    for x, y in arc:
        d = ((x - (5.0 + r)) ** 2 + (y - (10.0 + r)) ** 2) ** 0.5
        assert abs(d - r) < 1e-6, f"arc point ({x}, {y}) is {d} from the arc's center, the radius is {r}"
    # A bigger bit rounds more.
    cfg2, _ = C.config_from_form(form(window_w="30", window_h="20", tool_primary="0.5"))
    hole2 = next(s.rings[1] for s in C.build_model(cfg2).part("FRONT_BEZEL").solids if len(s.rings) == 2)
    assert abs(M.ring_area(hole2)) < abs(M.ring_area(hole)) - 0.03
    print(f"  PASS [Wood] inside corners are rounded to the bit's radius ({r} in) in the model; the SVG files are unchanged")


def test_wood_fingers_fill_their_sockets():
    """At all four corners the top and bottom rails' fingers and the side rails' wood fill
    the corner block between them: no point is in both parts, and the only space left is
    the glue gap beside each finger and what the roundover bit takes off: the outside face
    along each finger's sides, and each finger's tip along its two sides and its inside
    edge. A socket's corners are drawn at the roundover's radius or
    the machine bit's, whichever is larger, so the rounded finger fills them."""
    M = C.box_model
    assert M.ARC_STEPS_PER_QUARTER == 5      # ARC_CORNER is worked out for five pieces
    for label, changes in WOOD_BOXES.items():
        cfg, model = wood_model(changes)
        W, H, D, T = (cfg[k] / 25.4 for k in ('TOTAL_WIDTH', 'TOTAL_HEIGHT', 'BOX_DEPTH', 'STOCK_THICKNESS'))
        gap = cfg['FIT_TOLERANCE'] / 25.4
        count, _ = C.compute_finger_layout(cfg['BOX_DEPTH'], cfg['TARGET_FINGER_WIDTH'])
        fingers = (count + 1) // 2
        sides = 2 * fingers - 2                      # the two end fingers have one free side each
        # Two rounded edges where each finger meets the next: one on each rail's finger.
        bit_r = cfg['TOOL_D_PRIMARY'] / 25.4 / 2
        over = min(M.ROUNDOVER_RADIUS, T)
        socket_r = max(bit_r, over)
        crescents = 2 * (count - 1) * ARC_CORNER * max(0.0, over ** 2 - socket_r ** 2) / (T * D)
        assert crescents == 0.0
        # On the outside face the same edges are rounded again, with nothing beside them.
        faces = 2 * (count - 1) * ARC_CORNER * min(M.ROUNDOVER_RADIUS, max(0.0, T - over)) ** 2 / (T * D)
        # Each finger's tip is rounded along its two sides and its inside edge.
        tips = ARC_CORNER * min(M.ROUNDOVER_RADIUS, T / 2) ** 2 * (2 * (count - 1) * T + D) / (T * T * D)
        allowed = sides * (gap / 2) / D + crescents + faces + tips + 0.012      # their share of the block, plus sampling error
        nx, ny, nz = 6, 160, 6
        for rail, side, sx, sz in (("TOP_RAIL", "LEFT_RAIL", -1, 1), ("TOP_RAIL", "RIGHT_RAIL", 1, 1),
                                   ("BOTTOM_RAIL", "LEFT_RAIL", -1, -1), ("BOTTOM_RAIL", "RIGHT_RAIL", 1, -1)):
            a, b = model.part(rail), model.part(side)
            both = empty = 0
            for i in range(nx):
                x = sx * (W / 2 - T * (i + 0.5) / nx)
                for k in range(nz):
                    z = sz * (H / 2 - T * (k + 0.5) / nz)
                    for j in range(ny):
                        y = -D / 2 + D * (j + 0.5) / ny
                        in_a, in_b = a.contains(x, y, z), b.contains(x, y, z)
                        both += in_a and in_b
                        empty += not (in_a or in_b)
            total = nx * ny * nz
            assert both == 0, f"{label}: {rail} and {side} overlap at {both} of {total} test points"
            assert empty / total <= allowed, \
                f"{label}: {rail} into {side} leaves {empty / total:.2%} empty; the glue gap allows {allowed:.2%}"
        top = model.part("TOP_RAIL")
        ends = [s for s in top.solids if s.axes == C.box_model.ACROSS]
        # One solid for each finger, and at an end whose face edges are rounded one more
        # for the stretch of each finger that runs back into the body.
        assert len(ends) in (2 * fingers, 3 * fingers, 4 * fingers), f"{label}: {len(ends)} finger solids for {fingers} fingers an end"
    print(f"  PASS [Wood] fingers fill their sockets at all four corners of {len(WOOD_BOXES)} boxes, with no overlap")


def test_wood_fingers_are_rounded_over_by_hand():
    """Joel rounds every finger's two seating edges with a 1/8 in radius roundover bit in a trim
    router, so the model does too, whatever bit the machine cuts with: a quarter circle of
    that radius at each edge a socket touches, the free edge of an end finger left square,
    and less than 1/8 in only where the finger's width or the stock has no room for it."""
    M = C.box_model
    R = M.ROUNDOVER_RADIUS
    assert R == 0.125, f"the roundover bit is {R} in"

    def fingers(changes, rail="TOP_RAIL"):
        """Each finger of one rail seen end on: (radius at one edge, at the other, width, stock)."""
        cfg, model = wood_model(changes)
        T = cfg['STOCK_THICKNESS'] / 25.4
        seen = []
        part = model.part(rail)
        runs = {round(loft.xs[0], 6) for loft in part.lofts}
        for solid in part.solids:
            # A finger's straight run ends where its rounded tip begins; the short piece
            # behind it, where its face edges run back into the body, is not one.
            if solid.axes != M.ACROSS or not {round(solid.c0, 6), round(solid.c1, 6)} & runs:
                continue
            ring = solid.rings[0]
            a0, a1 = min(p[0] for p in ring), max(p[0] for p in ring)
            radii = []
            for corner, inward in ((a0, 1), (a1, -1)):
                # The inside face (b = 0) starts one radius from a rounded corner.
                r = min(abs(a - corner) for a, b in ring if abs(b) < 1e-6)
                radii.append(r)
                # Every point of that corner's arc is one radius from the arc's center.
                arc = [(a, b) for a, b in ring if b < r - 1e-6 and abs(a - corner) < r - 1e-6]
                for a, b in arc:
                    d = math.hypot(a - (corner + inward * r), b - r)
                    assert abs(d - r) < 1e-5, f"{changes}: arc point ({a}, {b}) is {d} from its center, radius {r}"
                assert r < 1e-6 or len(arc) >= M.ARC_STEPS_PER_QUARTER - 1, f"{changes}: {len(arc)} points on a {r} in arc"
            assert abs(max(p[1] for p in ring) - T) < 1e-6, f"{changes}: a finger is not the stock's thickness"
            seen.append((radii[0], radii[1], a1 - a0, T))
        return seen

    # The starting box: 15 mm stock, 15 mm fingers. Inner fingers get the full 1/8 in on
    # both edges; the first and last finger of each end keep their free edge square.
    for bit in ("0.25", "0.125"):
        top = fingers(dict(tool_primary=bit))
        side = fingers(dict(tool_primary=bit), "LEFT_RAIL")
        assert all(abs(r - R) < 1e-6 or r < 1e-6 for f in top + side for r in f[:2]), f"bit {bit}: {top + side}"
        assert all(abs(f[0] - R) < 1e-6 and abs(f[1] - R) < 1e-6 for f in side), f"bit {bit}: side rail {side}"
        square = sum(1 for f in top for r in f[:2] if r < 1e-6)
        assert square == 4, f"bit {bit}: {square} square finger edges on the top rail, expected its 4 free ones"
        assert not any(f[0] < 1e-6 and f[1] < 1e-6 for f in top), f"bit {bit}: a finger with no roundover"
    # A finger narrower than two radii is rounded to half its width: a half-round end.
    for a, b, width, T in fingers(dict(finger_width="5", tool_primary="0.125"), "LEFT_RAIL"):
        assert width < 2 * R and abs(a - width / 2) < 1e-6 and abs(b - width / 2) < 1e-6, (a, b, width)
    # Joel's own 14 in box: its 0.5 in fingers get the full radius on both seating edges.
    joel = dict(width="14", height="14", depth="2.5", stock_thk="0.5984", stock_unit="in", finger_width="15.2",
                glue_gap="0", glue_gap_unit="mm", tool_primary="0.125", window_w="12", window_h="12", hatch_raise="0.5")
    for a, b, width, T in fingers(joel, "LEFT_RAIL"):
        assert abs(width - 0.5) < 1e-4 and abs(a - R) < 1e-4 and abs(b - R) < 1e-4, (a, b, width)
    # Stock thinner than the bit's radius is rounded through its whole thickness.
    for a, b, width, T in fingers(dict(stock_thk="3"), "LEFT_RAIL"):
        assert T < R and abs(a - T) < 1e-6 and abs(b - T) < 1e-6, (a, b, T)
    # A machine bit whose corners are larger than 1/8 in: the finger is rounded to fit them.
    for a, b, width, T in fingers(dict(tool_primary="0.75"), "LEFT_RAIL"):
        assert R + 0.02 < a <= width / 2 + 1e-6 and abs(a - b) < 1e-6, (a, b, width)
    print(f"  PASS [Wood] every finger's seating edges are rounded over by {R} in, with a 1/8 or a 1/4 in machine bit; "
          f"free edges stay square; narrow fingers and thin stock are rounded as far as they have room")


def test_wood_face_edges_are_rounded_along_each_internal_cut():
    """The same roundover bit runs along every internal cut on the outside face: down each
    finger's side, across the foot of the gap and up the next finger. A finger's free
    edge and its tip, at the box's corner edge, stay square."""
    M = C.box_model
    R = M.ROUNDOVER_RADIUS
    joel = dict(width="14", height="14", depth="2.5", stock_thk="0.5984", stock_unit="in", finger_width="15.2",
                glue_gap="0", glue_gap_unit="mm", tool_primary="0.125", window_w="12", window_h="12", hatch_raise="0.5")
    cfg, model = wood_model(joel)
    T = cfg['STOCK_THICKNESS'] / 25.4
    # (gaps at each end, ends of gaps that run on under a finger): 3 fingers and 2 gaps on
    # the top rail; 2 fingers and 3 gaps, the outer two open at one side, on a side rail.
    for name, gaps, run_ons, square in (("TOP_RAIL", 2, 4, 4), ("LEFT_RAIL", 3, 4, 0)):
        rail = model.part(name)
        tips = (min(p[0] for p in rail.nominal), max(p[0] for p in rail.nominal))
        feet = [s for s in rail.solids if s.axes == M.ALONG]
        assert sum(1 for s in feet if not s.overlaid) == 2 * gaps, f"{name}: {len(feet)} foot pieces"
        assert sum(1 for s in feet if s.overlaid) == 2 * run_ons, f"{name}: {len(feet)} foot pieces"
        for s in feet:      # one radius deep, the stock thick, less the rounded corner
            assert abs(abs(M.ring_area(s.rings[0])) - (R * T - ARC_CORNER * R * R)) < 1e-6, (name, M.ring_area(s.rings[0]))
        faces = []
        runs = {round(loft.xs[0], 6) for loft in rail.lofts}
        for s in rail.solids:
            if s.axes == M.ACROSS and {round(s.c0, 6), round(s.c1, 6)} & runs:
                ring = s.rings[0]
                for corner in (min(p[0] for p in ring), max(p[0] for p in ring)):
                    faces.append(min(abs(a - corner) for a, b in ring if abs(b - T) < 1e-6))
        assert all(abs(f - R) < 1e-4 or f < 1e-6 for f in faces), f"{name}: {faces}"
        assert sum(1 for f in faces if f < 1e-6) == square, f"{name}: {faces}"
        # The body stops one radius short of each end, where the rounded pieces take over.
        body = max((s for s in rail.solids if s.axes == M.SHEET), key=lambda s: abs(M.ring_area(s.rings[0])))
        xs = [p[0] for p in body.rings[0]]
        assert abs((max(xs) - min(xs)) - (tips[1] - tips[0] - 2 * T - 2 * R)) < 1e-4, (name, min(xs), max(xs))
    # Seen in the box: on the left panel's outside face, the wood beside a socket is gone
    # at the face and there a little way in; the box's corner edge above a finger's tip is wood.
    W, H, D = (cfg[k] / 25.4 for k in ('TOTAL_WIDTH', 'TOTAL_HEIGHT', 'BOX_DEPTH'))
    left = model.part("LEFT_RAIL")
    top = model.part("TOP_RAIL")
    x_face = -W / 2 + 0.01
    y_side = -D / 2 + 0.5 + 0.01                  # just inside the first tab, beside the end socket
    assert not left.contains(x_face, y_side, H / 2 - 0.3) and left.contains(x_face + R, y_side, H / 2 - 0.3)
    assert not left.contains(x_face, 0.0, H / 2 - T - 0.01) and left.contains(x_face, 0.0, H / 2 - T - R - 0.01)
    assert top.contains(-W / 2 + 0.01, 0.0, H / 2 - 0.01)       # the middle finger's tip, at the corner edge
    # A socket's inside corners are drawn at the roundover's radius, though the 1/8 in
    # machine bit would leave them at 1/16 in, and the rounded face edge turns each corner
    # with them: five pieces and a block at every socket corner.
    left = model.part("LEFT_RAIL")
    turned = [s for s in left.solids if s.turns_about is not None]
    assert len(turned) == 5 * 8, f"{len(turned)} turned pieces on the left rail"      # every socket corner, the two end sockets' included
    assert all(s.overlaid for s in turned)
    x_face = -W / 2 + 0.005
    corner = (0.25 - R, H / 2 - T + R)             # the center of the middle socket's corner arc, in y and z
    for reach, wood in ((R + R + 0.01, True), (R + 0.02, False), (R - 0.01, False)):
        y, z = corner[0] + reach * math.sqrt(0.5), corner[1] - reach * math.sqrt(0.5)
        assert left.contains(x_face, y, z) == wood, f"{reach} in from the corner arc's center at the face: wood {not wood}"
    # Below the rounded face edge the corner's arc is 1/8 in: wood just outside it, the finger just inside.
    for reach, wood in ((R + 0.01, True), (R - 0.01, False)):
        y, z = corner[0] + reach * math.sqrt(0.5), corner[1] - reach * math.sqrt(0.5)
        assert left.contains(-W / 2 + 0.3, y, z) == wood, f"{reach} in from the corner arc's center, deep in the stock"
        assert top.contains(-W / 2 + 0.3, y, z) != wood
    # Each finger's own tip is rounded where it meets the socket: along its two sides and
    # its inside edge. Its edge at the box's corner stays square. Seen on the top rail's
    # middle finger, whose tip is flush with the left panel's outside face.
    assert len(top.lofts) == 6 and len(left.lofts) == 4, (len(top.lofts), len(left.lofts))
    for loft in top.lofts + left.lofts:
        assert abs(loft.radius - R) < 1e-9 and len({len(ring) for ring in loft.sections}) == 1
        assert abs(abs(loft.xs[-1] - loft.xs[0]) - R) < 1e-9
    near = -W / 2 + 0.01
    assert top.contains(near, 0.0, H / 2 - 0.3)                    # the middle of the tip
    assert top.contains(near, 0.0, H / 2 - 0.01)                   # its edge at the box's corner
    assert not top.contains(near, 0.25 - 0.01, H / 2 - 0.3)        # its side edges
    assert not top.contains(near, -0.25 + 0.01, H / 2 - 0.3)
    assert not top.contains(near, 0.0, H / 2 - T + 0.01)           # its inside edge
    assert top.contains(near + R, 0.25 - 0.01, H / 2 - 0.3)        # behind the tip the side is whole
    # An end finger's side against the front or back panel has no socket and stays square.
    assert top.contains(near, -D / 2 + 0.01, H / 2 - 0.3) and not top.contains(near, -D / 2 + 0.5 - 0.01, H / 2 - 0.3)
    # Joel, 2026-12-20: "The box's inside corners - DO NOT ROUND" and "corner edge: DO NOT
    # ROUND". Along each of the four inside corner lines the wood is whole, with no gap
    # and no two parts in one place. Along each outside corner edge every finger keeps its
    # square edge, broken only where a seam's rounded valley runs out through it: the
    # roundover along a finger and the one on its tip do not add up there.
    rails = [model.part(n) for n in ("TOP_RAIL", "BOTTOM_RAIL", "LEFT_RAIL", "RIGHT_RAIL")]
    ys = [-D / 2 + D * (j + 0.5) / 500 for j in range(500)]
    seams = [-0.75, -0.25, 0.25, 0.75]
    for sx, sz in ((-1, 1), (1, 1), (-1, -1), (1, -1)):
        for y in ys:
            inside = sum(p.contains(sx * (W / 2 - T + 0.004), y, sz * (H / 2 - T + 0.004)) for p in rails)
            assert inside == 1, f"inside corner {sx, sz} at depth {y:.3f}: {inside} parts"
            outside = sum(p.contains(sx * (W / 2 - 0.004), y, sz * (H / 2 - 0.004)) for p in rails)
            from_seam = min(abs(y - seam) for seam in seams)
            assert outside == (1 if from_seam > 0.10 else outside) and (outside == 0 or from_seam > 0.085), \
                f"corner edge {sx, sz} at depth {y:.3f}: {outside} parts, {from_seam:.3f} in from a seam"
    # Stock too thin to carry a second roundover keeps its face edges square.
    _, thin = wood_model(dict(stock_thk="3"))
    assert not [s for s in thin.part("LEFT_RAIL").solids if s.axes == M.ALONG]
    print(f"  PASS [Wood] the outside face is rounded over by {R} in along every internal cut and round each "
          f"socket's {R} in corners; each finger's tip is rounded along its sides and inside edge; "
          f"the box's corner edges, its inside corners and free edges stay square")


def test_wood_view_draws_off_screen():
    """The graphics card draws the box off screen: the picture is not blank, is birch
    colored, shows the background around the box, and changes when the box is turned.
    Importing the engine loads no window or graphics code."""
    import subprocess
    loaded = subprocess.run([sys.executable, "-c", "import sys, cnc_generator; print([m for m in "
                             "('numpy', 'tkinter', 'matplotlib', 'wgpu', 'PIL') if m in sys.modules])"],
                            capture_output=True, text=True, cwd=HERE).stdout.strip()
    assert loaded == "[]", f"importing cnc_generator loaded {loaded}"
    import wood_view
    cfg, model = wood_model(WOOD_BOXES["14 in, no glue gap"])
    renderer = wood_view.WoodRenderer(373, 320)
    try:
        renderer.set_model(model)
        front = renderer.render()
        back = renderer.render(wood_view.facing(160, 10))
    finally:
        renderer.release()
    assert front.size == (373, 320)
    px = list(front.getdata())
    wood = [p for p in px if p[0] > p[1] + 15 > p[2] + 30 and p[0] > 120]
    ground = [p for p in px if max(p) - min(p) < 12 and p[0] > 150]
    assert len(wood) > 0.2 * len(px), f"only {len(wood) / len(px):.0%} of the picture is wood colored"
    assert len(ground) > 0.2 * len(px), f"only {len(ground) / len(px):.0%} of the picture is background"
    assert front.getpixel((2, 2)) == wood_view.BACKGROUND, f"corner pixel is {front.getpixel((2, 2))}"
    differ = sum(1 for p, q in zip(px, back.getdata()) if abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) > 30)
    assert differ > 0.05 * len(px), "the picture did not change when the box was turned"
    print(f"  PASS [Wood] drawn off screen by the graphics card: {len(wood) / len(px):.0%} wood, "
          f"{len(ground) / len(px):.0%} background, {differ / len(px):.0%} of pixels change when turned")


def test_wood_face_photograph():
    """A photograph of the sheet becomes a tile that repeats with no seam, has its
    grain running left to right and its light evened, and remembers the inches of wood
    it covers. The Wood view draws its figure on the faces, at true size, and leaves the
    cut edges as they were. With no tile the grain is computed, and a frame with the
    photograph is still fast enough."""
    import tempfile
    import time
    import numpy as np
    from PIL import Image
    import wood_view
    # A stand-in photograph, 30 in of wood across: grain lines running up and down, one
    # dark knot, and light falling off from left to right.
    rng = np.random.default_rng(7)
    lines = np.repeat(rng.normal(0.0, 12.0, 300), 3)[None, :, None]               # 900 across
    shot = 190.0 + lines + np.zeros((600, 900, 3)) - np.linspace(0, 60, 900)[None, :, None]
    shot[280:320, 430:470] -= 70.0
    with tempfile.TemporaryDirectory() as folder:
        Image.fromarray(np.clip(shot, 0, 255).astype(np.uint8), 'RGB').save(f"{folder}/sheet.png")
        wood_view.make_face_tile(f"{folder}/sheet.png", 30.0, f"{folder}/tile.jpg", across=512)
        face = wood_view.load_face_tile(f"{folder}/tile.jpg")
        assert wood_view.load_face_tile(f"{folder}/sheet.png") is None, "a plain picture was taken for a tile"
        assert wood_view.load_face_tile(f"{folder}/missing.jpg") is None
        assert wood_view.face_tile_path(f"{folder}/tile.jpg").name == "tile.jpg"
        beside = wood_view.face_tile_path(f"{folder}/missing.jpg")
        assert beside is None or beside.name == wood_view.FACE_TILE, f"a missing tile gave {beside}"
    tile, wide, high = face
    a = np.asarray(tile, dtype=np.float32)
    # Turned so the grain runs left to right: 20 in of the stand-in's wood across, less the folded margin.
    assert tile.size[0] == 512 and abs(wide - 20.0 / 1.12) < 0.05 and abs(high - 30.0 / 1.12) < 0.05, (tile.size, wide, high)
    assert np.abs(np.diff(a, axis=0)).mean() > 3 * np.abs(np.diff(a, axis=1)).mean(), "the grain does not run left to right"
    # Evened light: no half of the tile is brighter than the other.
    half = a.shape[0] // 2
    assert abs(a[:half].mean() - a[half:].mean()) < 2.0 and abs(a.mean() - 127.5) < 2.0, (a[:half].mean(), a[half:].mean())
    # No seam: the step across each wrap-around edge is no larger than between neighbors inside.
    inside = max(np.abs(np.diff(a, axis=0)).mean(), np.abs(np.diff(a, axis=1)).mean())
    assert np.abs(a[0] - a[-1]).mean() < 1.5 * inside and np.abs(a[:, 0] - a[:, -1]).mean() < 1.5 * inside, "the tile has a seam"

    cfg, _ = C.config_from_form(form(window_w="36", window_h="36"))
    model = C.build_model(cfg)
    _, small = wood_model(WOOD_BOXES["14 in, no glue gap"])
    front, side = {}, {}
    for name, given in (("computed", None), ("photograph", face)):
        renderer = wood_view.WoodRenderer(373, 320, face=given)
        try:
            renderer.set_model(small)
            side[name] = np.asarray(renderer.render(wood_view.facing(90, 0)), dtype=np.float32)
            renderer.set_model(model)
            front[name] = np.asarray(renderer.render(wood_view.facing(0, 0)), dtype=np.float32)
            frame_ms = []
            for i in range(10):
                t = time.perf_counter()
                renderer.render(wood_view.facing(10 + 7 * i, 12))
                frame_ms.append((time.perf_counter() - t) * 1000)
        finally:
            renderer.release()
    # Front on, the back panel seen through the window is a face: its figure changes and
    # its birch color stays.
    patch = (slice(140, 200), slice(150, 230))
    changed = np.abs(front["photograph"][patch] - front["computed"][patch]).mean()
    assert changed > 1.0, f"the photograph changed the face by only {changed:.2f} of 255"
    tone = np.abs(front["photograph"][patch].mean(axis=(0, 1)) - front["computed"][patch].mean(axis=(0, 1))).max()
    assert tone < 6.0, f"the photograph moved the birch color by {tone:.1f} of 255"
    # Side on, the middle row crosses the back panel's cut edge, the side rail's face and
    # the front panel's cut edge: only the face changes.
    row = side["computed"][160]
    wood = np.where(row[:, 0] > row[:, 2] + 30)[0]
    step = np.abs(side["photograph"][160] - row).mean(axis=1)[wood[0]:wood[-1] + 1]
    assert step[:4].max() < 0.5 and step[-4:].max() < 0.5, f"the photograph changed a cut edge: {step[:4]}, {step[-4:]}"
    assert step[len(step) // 3:-len(step) // 3].mean() > 1.0, "the photograph did not reach the side rail's face"
    assert min(frame_ms) < 30, f"a frame with the photograph takes {min(frame_ms):.1f} ms"
    print(f"  PASS [Wood] a sheet photograph becomes a seamless tile of {wide:.1f} by {high:.1f} in; it changes the faces "
          f"by {changed:.1f} of 255, the birch color by {tone:.1f} and no cut edge; one frame {min(frame_ms):.1f} ms (limit 30)")


def test_wood_view_is_fast_enough():
    """Fast enough to follow typing and dragging: the model in under 50 ms, a frame in
    under 30 ms, for the starting 40 in box with every default feature."""
    import time
    import wood_view
    cfg, _ = C.config_from_form(form(window_w="36", window_h="36"))
    model_ms = []
    for _ in range(5):
        t = time.perf_counter()
        model = C.build_model(cfg)
        mesh = model.mesh()
        model_ms.append((time.perf_counter() - t) * 1000)
    renderer = wood_view.WoodRenderer(373, 320)
    try:
        renderer.set_model(model)
        renderer.render()
        frame_ms = []
        for i in range(10):
            t = time.perf_counter()
            renderer.render(wood_view.facing(10 + 7 * i, 12))
            frame_ms.append((time.perf_counter() - t) * 1000)
    finally:
        renderer.release()
    assert min(model_ms) < 50, f"model takes {min(model_ms):.1f} ms"
    assert min(frame_ms) < 30, f"a frame takes {min(frame_ms):.1f} ms"
    print(f"  PASS [Wood] model {min(model_ms):.1f} ms (limit 50), one frame {min(frame_ms):.1f} ms (limit 30), "
          f"{len(mesh) // 3} triangles")


def test_wood_view_zooms_on_the_pointer():
    """The spot under the pointer stays put, the zoom stays between 1 and its limit,
    zooming all the way out brings the piece back to the middle, and a zoomed picture is
    the same view drawn larger, not an enlarged picture."""
    import wood_view
    from PIL import ImageChops, ImageStat
    zoom, shift = 1.0, (0.0, 0.0)
    for new, px, py in ((2.0, 0.5, -0.25), (5.0, -0.8, 0.6), (3.0, 0.1, 0.1), (11.0, 0.9, 0.9)):
        spot = ((px - shift[0]) / zoom, (py - shift[1]) / zoom)
        zoom, shift = wood_view.zoom_about(zoom, shift, new, px, py)
        assert zoom == new and all(abs(s) <= zoom - 1 + 1e-12 for s in shift), (zoom, shift)
        assert abs(zoom * spot[0] + shift[0] - px) < 1e-9 and abs(zoom * spot[1] + shift[1] - py) < 1e-9
    out, off = wood_view.zoom_about(3.0, (1.5, -2.0), 0.2, 0.7, 0.7)
    assert out == 1.0 and max(map(abs, off)) < 1e-3, (out, off)
    assert wood_view.zoom_about(10.0, (0.0, 0.0), 500.0, 0.0, 0.0)[0] == wood_view.MOST_ZOOM
    assert wood_view.zoom_about(1.0, (0.0, 0.0), 4.0, 1.0, -1.0) == (4.0, (-3.0, 3.0))   # a corner stays a corner

    cfg, _ = C.config_from_form(form(width="14", height="14", depth="2.5", window_w="", window_h=""))
    model = C.build_model(cfg)
    renderer = wood_view.WoodRenderer(400, 340)
    try:
        renderer.set_model(model)
        plain = renderer.render()
        zoom, shift = wood_view.zoom_about(1.0, (0.0, 0.0), 2.0, -0.5, 0.5)     # pointer a quarter in from the top left
        close = renderer.render(zoom=zoom, shift=shift)
        renderer.resize(800, 680)
        # Zoomed 2 times about that spot, the picture shows the fitted view from -0.75 to 0.25
        # across and -0.25 to 0.75 up: that part of the same view drawn at twice the size.
        double = renderer.render().crop((100, 85, 500, 425))
    finally:
        renderer.release()
    same = sum(ImageStat.Stat(ImageChops.difference(close, double)).mean) / 3
    other = sum(ImageStat.Stat(ImageChops.difference(close, plain)).mean) / 3
    assert same < 2.0 < other / 3, (same, other)
    print(f"  PASS [Wood] zoom keeps the spot under the pointer; a picture zoomed 2 times differs from the same view "
          f"drawn at twice the size by {same:.2f} of 255 (from the unzoomed picture by {other:.1f})")


def _view_without_a_window(renderer, model):
    """A WoodView that draws nothing on screen: its handling of the picture alone."""
    import wood_view

    class Still(wood_view.WoodView):
        def __init__(self):
            self.renderer, self.rotation, self.home = renderer, wood_view.start_rotation(), wood_view.start_rotation()
            self.framed, self.turned, self._about, self._pending = True, None, None, None
            self._side, self._swiped = 1.0, (0.0, 0, 0)
            self.clock = self._ticking = None
            self._widening, self._ticked, self.play_row, self.fills = 0.0, 0.0, 0, True

        def _redraw(self):
            self._pending = None
            self.renderer.render(self.rotation, scale=1, zoom=self.size, shift=self.place)

        def _redraw_soon(self):
            self._pending = True

        def after_cancel(self, _waiting):
            pass

        def _offer_play(self, _moves):
            pass

        def spot_of(self, point):
            return self.renderer.seen_at(point, self.rotation)[0] * self.size + self.place

    view = Still()
    view.show(model)
    return view


def test_wood_view_turns_about_the_right_spot():
    """Joel, 2026-12-22: "a better center of rotation". With the whole piece in the picture
    its center stays where it is and the piece stays whole at every angle; closer in, the
    wood under the pointer stays under the pointer. The piece never leans to one side."""
    import numpy as np
    import wood_view
    cfg, _ = C.config_from_form(form(window_w="36", window_h="36"))
    model = C.build_model(cfg)
    renderer = wood_view.WoodRenderer(700, 640)
    try:
        view = _view_without_a_window(renderer, model)
        view.look(wood_view.facing(0, 0))           # the closest framing, and so the hardest to keep whole
        middle = view.spot_of((0, 0, 0))
        view._take_hold(90, 80)                     # wherever the pointer is
        for dx, dy in [(9, 0)] * 100 + [(7, 5)] * 200:
            view._orbit(dx, dy)
            lo, hi = view._outline()
            assert np.allclose(view.spot_of((0, 0, 0)), middle, atol=1e-9), "the center moved"
            assert min(*lo, *-hi) > -1.0, f"the piece runs out of the picture: {lo}, {hi}"
            assert abs(view.rotation[0, 2]) < 1e-9, "the piece leans"
        assert np.allclose(view.rotation @ view.rotation.T, np.eye(3), atol=1e-12)

        # Close in on the box's top left corner: the wood there is found and held.
        view.look(wood_view.start_rotation())
        corner = view._spot(110, 85)
        view._zoom(5.0, 110, 85)
        view._take_hold(110, 85)
        point, held = view._about
        assert np.abs(held - corner).max() < 0.01, f"the pointer is at {corner}, the wood held at {held}"
        assert np.all(np.abs(point) <= renderer.corners.max(axis=0) + 1e-3), f"{point} is not on the box"
        assert point[0] < -18 and point[2] > 16, f"{point} is not the top left corner"
        for _ in range(60):
            view._orbit(3, 1)
        assert np.abs(view.spot_of(point) - held).max() < 1e-9, "the wood under the pointer moved"

        # Moved as far as it goes, some of it still shows; zoomed out, it is whole and in the middle again.
        view._pan(5000, -5000)
        lo, hi = view._outline()
        assert lo[0] < 0.61 and lo[1] < 0.61 and not view.framed, (lo, hi)
        steps = [view.size]
        while not view.framed and len(steps) < 200:
            view._zoom(0.95, 500, 500)
            steps.append(view.size)
        assert view.framed and np.allclose(view.place, renderer.framing(view.rotation)[1])
        assert min(b / a for a, b in zip(steps, steps[1:])) > 0.94, "the zoom jumped"
    finally:
        renderer.release()
    print(f"  PASS [Wood] the piece turns about its center, or close in about the wood under the pointer; "
          f"{len(steps)} steps of zooming out bring it back whole")


def test_two_fingers_do_what_they_do_in_blender():
    """A swipe turns, with Shift it moves the piece, with Command or Ctrl it zooms, and so do
    a pinch and a mouse's wheel. The piece goes the way the fingers go, upside down too."""
    import time
    import trackpad
    import wood_view
    shift, control, command, option = 1 << 17, 1 << 18, 1 << 20, 1 << 19
    assert [trackpad.swipe_kind(keys) for keys in (0, option, shift, control, command, shift | command)] == \
        ["orbit", "orbit", "pan", "zoom", "zoom", "zoom"]
    cfg, _ = C.config_from_form(form(width="14", height="14", depth="2.5", window_w="", window_h=""))
    renderer = wood_view.WoodRenderer(400, 340)
    try:
        view = _view_without_a_window(renderer, C.build_model(cfg))

        def do(kind, x, y, when=[time.monotonic()]):
            when[0] += 1.0
            view._do(trackpad.Gesture(kind, x, y, when[0]), 200, 170)

        front = renderer.corners[renderer.corners[:, 1] < 0].mean(axis=0)
        for tilt in (0, 180):                                   # upright, and upside down
            view.look(wood_view.facing(180 if tilt else 0, tilt))
            facing_us = front if view.rotation[2, 1] < 0 else -front
            before = view.spot_of(facing_us)
            do("orbit", 50, 0)
            assert view.spot_of(facing_us)[0] > before[0] + 0.01, f"tilt {tilt}: fingers right, the near face went left"
            before = view.spot_of(facing_us)
            do("orbit", 0, 50)
            assert view.spot_of(facing_us)[1] < before[1] - 0.01, f"tilt {tilt}: fingers down, the near face went up"
        view.look(wood_view.start_rotation())
        turned = view.rotation.copy()
        size, place = view.size, view.place
        do("pan", 40, 17)
        assert abs(view.place[0] - place[0] - 0.2) < 1e-9 and abs(view.place[1] - place[1] + 0.1) < 1e-9 and view.size == size
        view._reset(None)
        for kind, y in (("pinch", 0.3), ("zoom", 60.0), ("wheel", 3.0)):
            size = view.size
            do(kind, 0.0, y)
            assert view.size > size * 1.1, f"{kind} did not zoom in"
        assert (view.rotation == turned).all(), "moving or zooming turned the piece"
        view._reset(None)
        assert view.framed and view.size == renderer.framing()[0]
    finally:
        renderer.release()
    print("  PASS [Wood] two fingers turn, Shift moves, Command or Ctrl or a pinch zooms, and the piece follows the fingers")


def test_wood_view_draws_at_any_size():
    """The large Wood view: one graphics device draws at the large window's size as well
    as the preview's. After a change of size the picture is the new size and shows the
    box; a frame at the window's opening size takes under 40 ms; a picture taller than
    wide still holds the whole box; releasing gives the device back, and twice is harmless."""
    import time
    import wood_view
    cfg, _ = C.config_from_form(form(window_w="36", window_h="36"))
    model = C.build_model(cfg)

    def is_wood(p):
        return p[0] > p[1] + 15 > p[2] + 30 and p[0] > 120

    renderer = wood_view.WoodRenderer(373, 320)
    try:
        renderer.set_model(model)
        small = renderer.render()
        renderer.resize(1000, 860)
        large = renderer.render()
        frame_ms = []
        for i in range(10):
            t = time.perf_counter()
            renderer.render(wood_view.facing(10 + 7 * i, 12))
            frame_ms.append((time.perf_counter() - t) * 1000)
        coarse = renderer.render(scale=1)
        renderer.resize(400, 900)
        tall = renderer.render(wood_view.facing(0, 0))
    finally:
        renderer.release()
        renderer.release()
    assert renderer.device is None
    assert small.size == (373, 320) and large.size == (1000, 860) and coarse.size == (1000, 860)
    share = {name: sum(map(is_wood, im.getdata())) / (im.width * im.height)
             for name, im in (("small", small), ("large", large), ("coarse", coarse))}
    assert abs(share["large"] - share["small"]) < 0.02, f"the box fills {share['small']:.1%} of the small picture and {share['large']:.1%} of the large"
    assert abs(share["coarse"] - share["large"]) < 0.005, "drawn at its own size the picture differs from the one drawn at double"
    assert min(frame_ms) < 40, f"a large frame takes {min(frame_ms):.1f} ms"
    # Front on, the 40 in box is nearly as wide as the tall picture and touches neither side.
    columns = [x for x in range(tall.width) if any(is_wood(tall.getpixel((x, y))) for y in range(0, tall.height, 4))]
    assert 4 < columns[0] and columns[-1] < tall.width - 5, f"the box runs from column {columns[0]} to {columns[-1]} of {tall.width}"
    assert columns[-1] - columns[0] > 0.6 * tall.width
    print(f"  PASS [Wood] one device draws 373 by 320 and 1,000 by 860 (box {share['small']:.0%} and {share['large']:.0%} of the picture), "
          f"a large frame {min(frame_ms):.1f} ms (limit 40), a tall picture holds the whole box, release gives the device back")
# ==============================================================================
# The hinged lid
# ==============================================================================

def test_joint_roundover_is_in_the_cut_files():
    """Joel, 2026-12-20: "i want this performed by the cnc itself when rails are cut from
    Box Creator". Each rail's outline has its joint corners rounded to 1/8 in, and a
    ROUNDOVER file holds one closed loop around each socket for a pilotless roundover bit.
    The loops never run along a finger's end, which is the box's corner edge."""
    import box_model as M
    import box_parts as P
    from sheet_layout import path_points
    R = P.ROUNDOVER_RADIUS
    assert R == 0.125 and M.ROUNDOVER_RADIUS is P.ROUNDOVER_RADIUS, "the model and the cut files must round by one radius"

    def inside(points, x, y):
        hit = False
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                hit = not hit
        return hit

    for label, changes in (("14 in, no glue gap", dict(width="14", height="14", depth="2.5", window_w="12", window_h="12",
                                                         glue_gap="0", hatch_raise="0.5")),
                           ("40 in starting box", dict(window_w="36", window_h="36"))):
        cfg, warnings = C.config_from_form(form(**changes))
        assert not any("roundover" in w for w in warnings), f"{label}: {warnings}"
        b = C.build_all(cfg, "TEST", warnings)
        assert b.passed, f"{label}: {b.report}"
        T = cfg['STOCK_THICKNESS'] / 25.4
        cells, _ = P.compute_finger_layout(cfg['BOX_DEPTH'], cfg['TARGET_FINGER_WIDTH'])
        master = b.files[b.master_key]
        for rail, sockets_per_end in (("TOP_RAIL", (cells - 1) // 2), ("BOTTOM_RAIL", (cells - 1) // 2),
                                      ("LEFT_RAIL", (cells + 1) // 2), ("RIGHT_RAIL", (cells + 1) // 2)):
            nominal = path_points(P.generate_rail_parts(rail, "RAIL" in rail and rail[0] in "TB", False, "T")[1])
            cut_d, = re.findall(r'<path d="([^"]*)"', b.files[f"{rail}_PERIMETER.vTEST.svg"])
            assert cut_d.count("M ") == 1 and cut_d.rstrip().endswith("Z"), f"{label} {rail}: the outline is not one closed path"
            arcs = re.findall(r'A (\S+) (\S+) 0 0 [01] ', cut_d)
            assert len(arcs) == 2 * 2 * (cells - 1), f"{label} {rail}: {len(arcs)} rounded corners, expected {4 * (cells - 1)}"
            assert all(abs(float(a) - R) < 1e-4 and abs(float(c) - R) < 1e-4 for a, c in arcs), f"{label} {rail}: {set(arcs)}"
            cut = path_points(cut_d)
            for axis in (0, 1):
                assert abs(min(p[axis] for p in cut) - min(p[axis] for p in nominal)) < 1e-4 \
                    and abs(max(p[axis] for p in cut) - max(p[axis] for p in nominal)) < 1e-4, f"{label} {rail}: the outline changed size"
            y_lo, y_hi = min(p[1] for p in nominal), max(p[1] for p in nominal)
            x_lo, x_hi = min(p[0] for p in nominal), max(p[0] for p in nominal)
            loops = re.findall(r'<path d="([^"]*)"', b.files[f"{rail}_ROUNDOVER.vTEST.svg"])
            assert len(loops) == 2 * sockets_per_end, f"{label} {rail}: {len(loops)} roundover loops, expected {2 * sockets_per_end}"
            for d in loops:
                assert d.count("M ") == 1 and d.rstrip().endswith("Z"), f"{label} {rail}: a roundover loop is not closed"
                pts = path_points(d)
                tip = x_lo if min(p[0] for p in pts) < x_lo + 1e-4 else x_hi
                foot = tip + T if tip == x_lo else tip - T
                assert all(min(tip, foot) - 1e-4 <= x <= max(tip, foot) + 1e-4 for x, _ in pts), f"{label} {rail}: a loop leaves its socket"
                mouth = sorted(y for x, y in pts if abs(x - tip) < 1e-4)
                assert len(mouth) == 2, f"{label} {rail}: a loop meets the finger ends {len(mouth)} times"
                # The loop is the socket: wood nowhere inside it, and along its mouth no finger end.
                for t in (0.1, 0.5, 0.9):
                    y = mouth[0] + (mouth[1] - mouth[0]) * t
                    for x in (tip + (foot - tip) * 0.02, (tip + foot) / 2, foot - (foot - tip) * 0.02):
                        assert not inside(nominal, x, y), f"{label} {rail}: a roundover loop crosses wood at {x:.3f}, {y:.3f}"
                # Its sides and foot lie on the cut outline: wood just beyond each of them.
                for y_side in mouth:
                    if y_lo + 1e-4 < y_side < y_hi - 1e-4:
                        out = -0.01 if y_side == mouth[0] else 0.01
                        assert inside(nominal, (tip + foot) / 2, y_side + out), f"{label} {rail}: no finger beside a loop's side"
                step = 0.01 if foot > tip else -0.01
                assert inside(nominal, foot + step, (mouth[0] + mouth[1]) / 2), f"{label} {rail}: no wood behind a loop's foot"
            name = rail.split("_")[0]
            assert len(re.findall(rf'id="{name}_ROUNDOVER" data-name="ROUNDOVER"', master)) == 1, f"{label}: {name} has no ROUNDOVER path in the master layout"
            outline, = re.findall(rf'<path d="([^"]*)" [^>]*id="{name}_OUTSIDE_CUTS"', master)
            assert outline.count("M ") == 1, f"{label}: {name}'s outside cut is more than one outline"

    # Too small for the bit: the loops are left out, a warning says why, and the corners
    # are still rounded as far as they fit.
    for label, changes, word in (("fingers under 1/4 in", dict(finger_width="5"), "finger"),
                                 ("stock under 1/4 in", dict(stock_thk="5"), "stock")):
        cfg, warnings = C.config_from_form(form(**changes))
        told = [w for w in warnings if "joint roundover is left out" in w]
        assert len(told) == 1 and word in told[0], f"{label}: {warnings}"
        b = C.build_all(cfg, "TEST", warnings)
        assert b.passed and not any("ROUNDOVER" in k for k in b.files), f"{label}: {[k for k in b.files if 'ROUND' in k]}"
        assert 'data-name="ROUNDOVER"' not in b.files[b.master_key], f"{label}: the master layout still has a roundover"
        cut_d, = re.findall(r'<path d="([^"]*)"', b.files["TOP_RAIL_PERIMETER.vTEST.svg"])
        radii = {round(float(a), 4) for a in re.findall(r'A (\S+) ', cut_d)}
        assert radii and max(radii) <= R + 1e-9, f"{label}: corner radii {radii}"
    print("  PASS [Roundover] each rail's cut outline has its joint corners at 1/8 in and a closed roundover loop around "
          "each socket that never runs along a finger's end; a box too small for the bit gets a warning and no loops")


def test_hinged_lid_cut():
    """Switched off (the starting value), the hinged lid changes no file. Switched on, the
    front panel's plug is cut smaller by the Lid Gap on every side; its outline, the back
    panel and every other part stay as they were, and the layout check still passes."""
    import box_model
    # Cleats off: on a 10 in box the 4 in cleat covers the starting rear access panel (CNC-103).
    base = dict(width="14", height="10", depth="5", window_w="10", window_h="6", cleats_enabled=False)
    off_cfg, _ = C.config_from_form(form(**base))
    assert off_cfg['HINGED_LID'] is False and off_cfg['FRONT_RIM_WIDTH_IN'] == off_cfg['BACK_RIM_WIDTH_IN']
    off = C.build_all(off_cfg, "TEST")
    # The gap and side fields are not read while the switch is off.
    idle_cfg, _ = C.config_from_form(form(lid_gap="0.3", hinge_side="left", **base))
    assert C.build_all(idle_cfg, "TEST").files == off.files, "the Lid Gap changed a file with the lid switched off"

    gap = 0.08
    on_cfg, warnings = C.config_from_form(form(hinged_lid_enabled=True, lid_gap=str(gap), hinge_side="left", **base))
    assert on_cfg['HINGED_LID'] and on_cfg['HINGE_SIDE'] == "left"
    assert all(w.startswith((LID_IN_OFFCUT, TURN_BACK_OVER)) for w in warnings), warnings
    on = C.build_all(on_cfg, "TEST")
    assert on.passed, on.report
    changed = {name for name in off.files if off.files[name] != on.files[name]}
    cut_files = {name for name in changed if name.endswith(".svg") and "VISUALIZATION" not in name}
    assert cut_files == {"FRONT_BEZEL_RABBETS.vTEST.svg", "TOOLPATH_RABBET.vTEST.svg", on.master_key}, f"cut files that changed: {sorted(cut_files)}"
    (_, off_plug), (on_outer, on_plug) = (box_model._rects(b.files["FRONT_BEZEL_RABBETS.vTEST.svg"])[:2] for b in (off, on))
    assert abs(on_outer[2] - 14) < 1e-4 and abs(on_outer[3] - 10) < 1e-4, f"the lid's outline is {on_outer[2]} x {on_outer[3]}"
    for i, name in enumerate(("left edge", "top edge")):
        assert abs(on_plug[i] - off_plug[i] - gap) < 1e-4, f"plug {name} moved {on_plug[i] - off_plug[i]}, gap is {gap}"
    for i, name in ((2, "width"), (3, "height")):
        assert abs(off_plug[i] - on_plug[i] - 2 * gap) < 1e-4, f"plug {name} shrank {off_plug[i] - on_plug[i]}, twice the gap is {2 * gap}"
    print(f"  PASS [Lid] off changes no file; on, the plug is {gap} in smaller on every side and only "
          f"the front panel's step and the master layout change")


def test_hinged_lid_gap_lets_it_swing():
    """The least Lid Gap is the gap at which the plug's far corner, traced through the
    whole swing about the hinge pin, just clears the side panel opposite; the form
    refuses a smaller one and names the least that works. The span is the box's size
    across the hinge, so the hinge side decides it."""
    import math
    for span, stock, fit in ((40.0, 0.5906, 0.0), (10.0, 0.75, 0.0), (3.0, 0.5906, 0.0), (6.0, 0.5, 0.01), (2.0, 0.25, -0.005)):
        least = C.least_lid_gap_in(span, stock, fit)
        wall = span - stock

        def furthest(gap):
            x, y = span - stock - fit - gap, -stock     # the plug's far inside corner, from the pin
            return max(x * math.cos(a) - y * math.sin(a) for a in (math.radians(i / 100.0) for i in range(9001)))
        assert furthest(least) <= wall + 1e-9, f"span {span}: at the least gap {least:.5f} the corner reaches {furthest(least) - wall:.6f} past the panel"
        if least > 0.002:
            assert furthest(least - 0.002) > wall, f"span {span}: a gap 0.002 under the least ({least:.5f}) still clears"
    small = dict(hinged_lid_enabled=True, width="40", height="3", depth="2", window_enabled=False, hatch_enabled=False)
    msg = input_error(form(hinge_side="top", **small))
    assert msg.startswith("Lid Gap (0.0625 in) is too small") and "at least 0.074 in" in msg, msg
    C.config_from_form(form(hinge_side="top", lid_gap="0.074", **small))
    C.config_from_form(form(hinge_side="left", **small))        # 40 in across the hinge: the starting gap is plenty
    assert "Lid Gap must be zero or more" in input_error(form(hinged_lid_enabled=True, lid_gap="-0.01"))
    assert "Lid Gap is not a number" in input_error(form(hinged_lid_enabled=True, lid_gap="1/16"))
    assert "Hinge Side" in input_error(form(hinged_lid_enabled=True, hinge_side="front"))
    print("  PASS [Lid] the least gap just clears the far side panel through the whole swing (5 sizes); "
          "a smaller gap is refused with the least that works")


def test_hinged_lid_stands_open_in_the_model():
    """In the Wood view's model a hinged lid stands open 30 degrees about the chosen edge
    of its outer face: that edge stays where it was, the opposite edge comes forward by
    sin(30) of the span, and the lid's wood passes through no other part."""
    import math
    tol = 2e-4
    base = dict(width="14", height="10", depth="5", window_w="10", window_h="6", motor_enabled=False)
    shut = C.build_model(C.config_from_form(form(**base))[0]).part("FRONT_BEZEL")
    assert abs(shut.volume() - C.build_model(C.config_from_form(form(hinge_side="right", **base))[0]).part("FRONT_BEZEL").volume()) < 1e-12
    for side in C.HINGE_SIDES:
        cfg, _ = C.config_from_form(form(hinged_lid_enabled=True, hinge_side=side, **base))
        W, H, D, T = (cfg[k] / 25.4 for k in ('TOTAL_WIDTH', 'TOTAL_HEIGHT', 'BOX_DEPTH', 'STOCK_THICKNESS'))
        model = C.build_model(cfg)
        lid = model.part("FRONT_BEZEL")
        lo, hi = lid.bounds()
        s, c = math.sin(math.radians(30)), math.cos(math.radians(30))
        front = -D / 2 - T / 2
        span, axis, sign = {'top': (H, 2, 1), 'bottom': (H, 2, -1), 'left': (W, 0, -1), 'right': (W, 0, 1)}[side]
        assert abs(lo[1] - (front - span * s)) < tol, f"{side}: the lid's far edge is at {lo[1]}, expected {front - span * s}"
        hinge_end = (hi if sign > 0 else lo)[axis]
        assert abs(hinge_end - sign * span / 2) < tol, f"{side}: the hinge edge is at {hinge_end}"
        far_end = (lo if sign > 0 else hi)[axis]      # the far rim's inside corner, half the stock behind the face
        assert abs(far_end - sign * (span / 2 - span * c - T / 2 * s)) < tol, f"{side}: the far edge is at {far_end}"
        # The pin's line lies on the lid's outer face: a point just inside it is wood.
        pin = [0.0, front, 0.0]
        pin[axis] = sign * span / 2
        inward = [0.0, 0.3 * T * math.sin(math.radians(15)) , 0.0]
        inward[axis] = -sign * 0.3 * T * math.cos(math.radians(15))
        assert lid.contains(*(pin[i] + inward[i] for i in range(3))), f"{side}: no wood beside the hinge pin"
        others = [p for p in model.parts if p is not lid]
        n, inside, clash = 22, 0, []
        for i in range(n):
            for j in range(n):
                for k in range(n):
                    pt = tuple(lo[a] + (hi[a] - lo[a]) * (t + 0.5) / n for a, t in ((0, i), (1, j), (2, k)))
                    if lid.contains(*pt):
                        inside += 1
                        clash += [p.name for p in others if p.contains(*pt)]
        assert inside > 300 and not clash, f"{side}: {len(clash)} of {inside} points in the lid are also in {sorted(set(clash))}"
    print("  PASS [Lid] in the model the lid stands open 30 degrees about each of the four edges and passes through no other part")



# ==============================================================================
# TABLE CREATOR
# ==============================================================================

import table_build as TB
import table_model as TM
import table_parts as TP


def table_form(**changes):
    """The four-leg table at its starting sizes (the form starts on the A-frame)."""
    return {**TB.TABLE_FORM_DEFAULTS, 'table_style': "four_leg", **TB.STYLE_STARTS["four_leg"], **changes}


def table_error(values):
    try:
        TB.table_config_from_form(values)
    except C.InputError as e:
        return str(e)
    raise AssertionError("no InputError was raised")


def test_table_builds_and_its_layout_passes():
    """The starting table builds 21 parts (top, 12 leg layers, 4 aprons, 4 braces), each
    with one outline on the master layout, the aprons' pockets and the braces'
    counterbores in the pocket toolpath, the braces' holes in the hole toolpath, and the
    layout check passes. The aprons and leg layers are as long as the sizes say."""
    cfg, warnings = TB.table_config_from_form(table_form())
    assert not warnings, warnings
    b = TB.build_table(cfg, "TEST")
    assert b.passed, b.report
    svg = b.files[b.master_key]
    outlines = part_boxes(svg)
    assert len(outlines) == 21, sorted(outlines)
    assert_no_overlap(svg, "table")
    rabbets = part_boxes(svg, "_RABBET")
    assert sum(k.startswith("LONG_APRON") or k.startswith("SHORT_APRON") for k in rabbets) == 4, sorted(rabbets)
    assert sum(k.startswith("CORNER_BRACE") for k in rabbets) == 4, sorted(rabbets)
    assert sum(k.startswith("CORNER_BRACE") for k in part_boxes(svg, "_HOLE")) == 4
    d = TP.table_dims(cfg)
    T = cfg['STOCK_IN']
    assert abs(d['long_len'] - (42 - 3 - 6 * T + 2 * (2 * T - 1 / 32))) < 1e-9
    assert abs(d['short_len'] - (24 - 3 - 6 * T + 2 * (T - 1 / 32))) < 1e-9
    assert abs(d['Hl'] - (30 - T)) < 1e-9
    for name, (w, h) in {"TABLE_TOP": (42, 24), "LONG_APRON_1": (d['long_len'], 4.0),
                         "LEG_MIDDLE_LAYER_1": (3 * T, 30 - T)}.items():
        x0, y0, x1, y1 = outlines[name + "_OUTSIDE_CUTS"]
        got = sorted((round(x1 - x0, 3), round(y1 - y0, 3)))
        assert got == sorted((round(w, 3), round(h, 3))), f"{name} is {got}, expected {w} x {h}"
    notes = b.files["TABLE_ASSEMBLY_NOTES.vTEST.txt"]
    assert "CUT LIST" in notes and "GLUE-UP" in notes and b.report in notes
    print(f"  PASS [Table] the starting table builds {len(outlines)} parts with one outline each; {b.report}")


def test_table_joints_have_no_dogbones():
    """No table style cuts a dogbone (Joel, 2026-12-21). Every inside corner where a
    part seats is an arc of the seat radius, 1/8 in unless the bit is larger; a corner of
    another outline that seats in one is rounded the same; and the tenons that pass
    through a slot or mortise are drawn with their seating edges rounded over."""
    import box_model
    R = TP.ROUNDOVER_RADIUS
    arc = re.compile(r'A (\S+) (\S+) 0 (\d) (\d) ')
    seats = {"four_leg": {"LEG_MIDDLE_LAYER_PERIMETER": 2, "LEG_INNER_LAYER_PERIMETER": 2,
                          "LONG_APRON_PERIMETER": 4, "SHORT_APRON_PERIMETER": 2},
             "a_frame": {"TRESTLE_PANEL_WINDOW": 8, "STRETCHER_PERIMETER": 4},
             "pedestal": {"PEDESTAL_PANEL_A_PERIMETER": 2, "PEDESTAL_PANEL_B_PERIMETER": 2, "TABLE_TOP_POCKETS": 0},
             "waterfall": {"BENCH_SIDE_LEFT_POCKETS": 0}}
    for bit in (0.125, 0.25, 0.5):
        seat = max(bit / 2, R)
        for style, expected in seats.items():
            cfg, warnings = TB.table_config_from_form(style_form(style, table_tool=str(bit)))
            assert any("1/8 in roundover" in w for w in warnings) == (bit > 0.25), (style, bit, warnings)
            files = TB.build_table(cfg, "T").files
            for name, text in files.items():
                if name.endswith(".svg"):
                    assert not any(large == "1" for _, _, large, _ in arc.findall(text)), (style, bit, name)
            if style == "waterfall" and bit > 0.25:
                continue
            for stem, count in expected.items():
                found = [float(a) for a, _, _, _ in arc.findall(files[f"{stem}.vT.svg"])]
                assert sum(abs(a - seat) < 1e-4 for a in found) == count, (style, bit, stem, found)
            assert "No dogbones" in files["TABLE_ASSEMBLY_NOTES.vT.txt"], (style, bit)
            assert "carry dogbones" not in files["TABLE_ASSEMBLY_NOTES.vT.txt"], (style, bit)
    # In the model the tenons Joel rounds by hand are solids of their own, with round edges.
    cfg, m = _style_model("a_frame")
    for name in ("STRETCHER_LOW", "STRETCHER_HIGH"):
        tenons = [s_ for s_ in m.part(name).solids if s_.axes is box_model.ACROSS]
        assert len(tenons) == 2 and all(len(s_.rings[0]) > 12 for s_ in tenons), name
    cfg = TB.table_config_from_form(table_form())[0]
    m = TM.build_table_model(cfg)
    assert sum(s_.axes is box_model.ACROSS for s_ in m.part("SHORT_APRON_LEFT").solids) == 2
    assert not any(s_.axes is box_model.ACROSS for s_ in m.part("LONG_APRON_FRONT").solids)
    print("  PASS [Table] no style cuts a dogbone: seating corners are 1/8 in arcs (the bit's radius with a 1/2 in bit, "
          "with a warning), and through tenons are drawn rounded over")


def test_table_parts_meet_without_overlap():
    """In the model the table is as long, wide and high as entered; no two parts share
    wood at a front-left corner sampled every 0.1 in; the long apron's tenon fills the
    middle layer's notch and the short apron's the inner layer's slot; each brace sits
    in its two pockets, and every leg reaches the floor."""
    cfg, _ = TB.table_config_from_form(table_form())
    d = TP.table_dims(cfg)
    model = TM.build_table_model(cfg)
    assert len(model.parts) == 21
    lo, hi = model.bounds()
    for got, want in zip((hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], lo[2]), (42, 24, 30, 0)):
        assert abs(got - want) < 1e-6, (lo, hi)
    T, S, Hl, A = d['T'], d['S'], d['Hl'], d['A']
    x0, y0 = -d['Lf'] / 2, -d['Wf'] / 2
    near = [p for p in model.parts if p.bounds()[0][0] < x0 + 6 and p.bounds()[0][1] < y0 + 6]
    step = 0.1
    clash, wood = [], 0
    nx, ny, nz = int(6 / step), int(6 / step), int((A + 1.5) / step)
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                pt = (x0 + (i + 0.37) * step, y0 + (j + 0.41) * step, Hl - A - 0.5 + (k + 0.43) * step)
                inside = [p.name for p in near if p.contains(*pt)]
                wood += bool(inside)
                if len(inside) > 1:
                    clash.append((pt, inside))
    assert wood > 1000 and not clash, f"{len(clash)} points in two parts, first {clash[:2]}"
    front, left = model.part("LONG_APRON_FRONT"), model.part("SHORT_APRON_LEFT")
    e = 1 / 32 + 0.01
    for t in range(200):
        a, b, c = ((t * 0.618) % 1, (t * 0.414) % 1, (t * 0.732) % 1)
        # Clear of the dogbones at the tenons' lower corners, which take a little of each tenon.
        bone = 1.5 * d['r']
        z = Hl - (A - d['s']) + bone + c * (A - d['s'] - bone - 0.01)
        p_long = (x0 + T + e + a * (2 * T - e - 0.01), y0 + T + 0.01 + b * (T - 0.02), z)
        assert front.contains(*p_long), f"the long apron's tenon does not fill its notch at {p_long}"
        p_short = (x0 + T + 0.01 + a * (T - 0.02), y0 + 2 * T + e + b * (T - e - 0.01), z)
        assert left.contains(*p_short), f"the short apron's tenon does not fill its slot at {p_short}"
    brace = model.part("CORNER_BRACE_FRONT_LEFT")
    u = (d['brace_clip'] + d['brace_hyp']) / 2 - 1.75 * T
    for pt in ((x0 + u, y0 + 1.75 * T, Hl - T / 2), (x0 + 1.75 * T, y0 + u, Hl - T / 2)):
        assert brace.contains(*pt), f"no brace in its pocket at {pt}"
    for p in model.parts:
        if p.name.startswith("LEG_"):
            assert abs(p.bounds()[0][2]) < 1e-6, p.name
    print(f"  PASS [Table] the model is 42 x 24 x 30 in; {wood} sampled points of wood at a corner, none in two parts; "
          "tenons fill both mortises (clear of the dogbones) and the brace sits in its pockets")


def test_table_form_mistakes_are_refused():
    """A table that cannot be built is refused with one sentence naming the field; a
    table too small for corner braces builds without them and says so."""
    assert "more than the Length" in table_error(table_form(table_width="50"))
    assert "Enter at least" in table_error(table_form(table_length="10", table_width="10"))
    assert "Apron Height (40.000 in)" in table_error(table_form(table_apron_h="40"))
    assert "tenons less than 1 in" in table_error(table_form(table_apron_h="1"))
    assert "too low for legs" in table_error(table_form(table_height="4"))
    assert "Corner Radius (6.000 in) cuts the top's corner back" in table_error(table_form(table_corner_r="6"))
    assert "Glue Gap" in table_error(table_form(table_glue_gap="0.5"))
    assert "Length is not a number" in table_error(table_form(table_length="4..2"))
    assert "Router Bit is blank" in table_error(table_form(table_tool=""))
    cfg, w = TB.table_config_from_form(table_form(table_length="14", table_width="10", table_height="16",
                                                  table_overhang="0.5", table_corner_r="0.25"))
    assert not cfg['BRACES'] and w and w[0].startswith("Corner braces left out"), w
    b = TB.build_table(cfg, "S")
    assert b.passed and len(part_boxes(b.files[b.master_key])) == 17, b.report
    cfg, w = TB.table_config_from_form(table_form(table_tool="1.0"))
    assert any("wider than the slot" in x for x in w), w
    print("  PASS [Table] form mistakes are one sentence naming the field; a small table builds without braces and says so")


def test_table_generate_writes_a_table_folder():
    """Generate writes "Table SVGs v1", then v2, beside any box folders, and numbers them
    apart from the box's."""
    import tempfile
    from pathlib import Path
    cfg, w = TB.table_config_from_form(table_form())
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        (out / "Box SVGs v7").mkdir()
        v1, d1, b1 = TB.generate_table(cfg, w, out)
        v2, d2, _ = TB.generate_table(cfg, w, out)
        assert (v1, v2) == (1, 2) and d2.name == "Table SVGs v2"
        names = sorted(p.name for p in d1.iterdir())
        assert "TABLE_MASTER_LAYOUT_v1.svg" in names and "config.json" in names and len(names) == len(b1.files) + 1
        assert C.next_version(out) == 8
    print("  PASS [Table] Generate writes numbered Table SVGs folders apart from the box's")


def test_table_draws_off_screen():
    """The Wood view draws the table: birch colored, on the background, changing when turned."""
    import wood_view
    cfg, _ = TB.table_config_from_form(table_form())
    renderer = wood_view.WoodRenderer(373, 320)
    try:
        renderer.set_model(TM.build_table_model(cfg))
        front = renderer.render()
        under = renderer.render(wood_view.facing(160, -20))
    finally:
        renderer.release()
    px = list(front.getdata())
    wood = [p for p in px if p[0] > p[1] + 15 > p[2] + 30 and p[0] > 120]
    assert len(wood) > 0.08 * len(px), f"only {len(wood) / len(px):.0%} of the picture is wood colored"
    assert front.getpixel((2, 2)) == wood_view.BACKGROUND
    differ = sum(1 for p, q in zip(px, under.getdata()) if abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) > 30)
    assert differ > 0.05 * len(px)
    print(f"  PASS [Table] drawn off screen: {len(wood) / len(px):.0%} wood, {differ / len(px):.0%} of pixels change when turned")



def style_form(style, **changes):
    return table_form(table_style=style, **dict(TB.STYLE_STARTS[style], **changes))


STYLE_PARTS = {"four_leg": 21, "a_frame": 9, "waterfall": 4, "pedestal": 3}


def test_table_styles_build_and_pass_the_layout_check():
    """Each style builds at its starting sizes with one outline per part, its inside cuts
    and pockets in their toolpaths, and the layout check passes."""
    seen = []
    for style, count in STYLE_PARTS.items():
        cfg, warnings = TB.table_config_from_form(style_form(style))
        assert not warnings, (style, warnings)
        b = TB.build_table(cfg, "S")
        assert b.passed, (style, b.report)
        svg = b.files[b.master_key]
        assert len(part_boxes(svg)) == count, (style, sorted(part_boxes(svg)))
        notes = b.files["TABLE_ASSEMBLY_NOTES.vS.txt"]
        assert "CUT LIST" in notes and "GLUE-UP" in notes, style
        seen.append(f"{style} {count}")
    svg = TB.build_table(TB.table_config_from_form(style_form("a_frame"))[0], "S").files["TABLE_MASTER_LAYOUT_vS.svg"]
    assert sum(k.startswith("TRESTLE_PANEL") for k in part_boxes(svg, "_INSIDE_WINDOW")) == 4
    assert sum(k.startswith("TOP_CLEAT") for k in part_boxes(svg, "_HOLE")) == 2
    svg = TB.build_table(TB.table_config_from_form(style_form("waterfall"))[0], "S").files["TABLE_MASTER_LAYOUT_vS.svg"]
    assert sorted(part_boxes(svg, "_RABBET")) == ["BENCH_SIDE_LEFT_RABBET", "BENCH_SIDE_RIGHT_RABBET"]
    svg = TB.build_table(TB.table_config_from_form(style_form("pedestal"))[0], "S").files["TABLE_MASTER_LAYOUT_vS.svg"]
    assert list(part_boxes(svg, "_RABBET")) == ["TABLE_TOP_RABBET"]
    print(f"  PASS [Table] every style builds and passes the layout check: {', '.join(seen)} parts")


def test_cnc204_a_frame_top_is_screwed_to_both_trestles():
    """The A-frame's top is held down: each cleat touches its trestle (glued there), its
    screws are clear of the stretcher under its middle, and the notes say to drive them."""
    for changes in ({}, {'table_width': "18", 'table_stock': "12"}, {'table_length': "70", 'table_width': "40"}):
        cfg, model = _style_model("a_frame", **changes)
        d = TP.a_frame_dims(cfg)
        for side, xs in (("LEFT", -1), ("RIGHT", 1)):
            (x0, y0, _), (x1, _, top) = model.part(f"TOP_CLEAT_{side}").bounds()
            inner = model.part(f"TRESTLE_{side}_2").bounds()[0 if xs > 0 else 1][0]      # the trestle's inner face
            assert abs((x1 if xs > 0 else x0) - inner) < 1e-6 and abs(top - d['Hp']) < 1e-6, (changes, side)
            # Room for a screwdriver's handle, 1.2 in across, beside the stretcher.
            at = [y0 + w for _, w in TP.cleat_holes(d)]
            assert len(at) == 4 and min(abs(y) for y in at) > d['T'] / 2 + 0.6, (changes, at)
        notes = TB.build_table(cfg, "S").files["TABLE_ASSEMBLY_NOTES.vS.txt"]
        assert "Fasten it to both trestles with #8 pan head screws" in notes and "loose" not in notes
    print("  PASS [CNC-204] the A-frame's top is screwed to cleats glued to both trestles")


def _style_model(style, **changes):
    cfg, _ = TB.table_config_from_form(style_form(style, **changes))
    return cfg, TM.build_table_model(cfg)


def test_table_styles_parts_meet_without_overlap():
    """In each style's model the outer sizes are as entered (the pedestal's feet spread
    wider than its top), everything stands on the floor, and no point sampled through
    the whole piece lies in two parts."""
    import random
    rnd = random.Random(7)
    for style in STYLE_PARTS:
        if style == "four_leg":
            continue
        cfg, model = _style_model(style)
        assert len(model.parts) == {"a_frame": 9, "waterfall": 4, "pedestal": 3}[style]
        lo, hi = model.bounds()
        L, W, H = cfg['LENGTH_IN'], cfg['WIDTH_IN'], cfg['HEIGHT_IN']
        if style == "pedestal":
            spread = TP.pedestal_dims(cfg)['spread']
            want = (max(L, spread), max(W, spread), H)
            assert spread > max(L, W), "the pedestal's feet do not spread past its top"
        else:
            want = (L, W, H)
        got = (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])
        assert all(abs(a - b) < 1e-5 for a, b in zip(got, want)) and abs(lo[2]) < 1e-6, (style, got, want, lo)
        boxes = [(p, p.bounds()) for p in model.parts]
        clash, wood = [], 0
        for _ in range(40000):
            pt = tuple(lo[i] + rnd.random() * (hi[i] - lo[i]) for i in range(3))
            inside = [p.name for p, (a, b) in boxes
                      if all(a[i] - 1e-9 <= pt[i] <= b[i] + 1e-9 for i in range(3)) and p.contains(*pt)]
            wood += bool(inside)
            if len(inside) > 1:
                clash.append((pt, inside))
        assert wood > 400 and not clash, (style, len(clash), clash[:2])
    print("  PASS [Table] A-frame, waterfall and pedestal models are the sizes entered and "
          "no sampled point lies in two parts")


def _fill(model, names, box, n=3000, seed=3):
    """The share of points sampled in `box` ((lo), (hi)) that lie in one of the parts."""
    import random
    rnd = random.Random(seed)
    parts = [model.part(nm) for nm in names]
    lo, hi = box
    hit = 0
    for _ in range(n):
        pt = tuple(lo[i] + rnd.random() * (hi[i] - lo[i]) for i in range(3))
        hit += any(p.contains(*pt) for p in parts)
    return hit / n


def test_table_styles_joints_are_filled():
    """Each joint's volume is wood, all but the glue gaps and dogbones: the stretchers'
    tenons in the trestles' mortises, the bench's finger joints, the
    X's half laps and the X's top edges in the top's pocket."""
    cfg, m = _style_model("a_frame")
    d = TP.a_frame_dims(cfg)
    T, Lf, bone = d['T'], d['Lf'], 1.5 * d['r']
    for name, bot in (("STRETCHER_LOW", d['low_mt_bot']), ("STRETCHER_HIGH", d['cap_mt_bot'])):
        z0, z1 = bot + d['gap'] / 2 + bone, bot + d['gap'] / 2 + d['tenon_h'] - bone
        f = _fill(m, [name], ((-Lf / 2 + 0.01, -T / 2 + 0.01, z0), (-Lf / 2 + 2 * T - bone, T / 2 - 0.01, z1)))
        assert f == 1.0, (name, f)
        f = _fill(m, ["TRESTLE_LEFT_1", "TRESTLE_LEFT_2", name],
                  ((-Lf / 2 + 0.01, -T, z0), (-Lf / 2 + 2 * T - 0.01, T, z1)))
        assert f > 0.97, (name, f)
    cfg, m = _style_model("waterfall")
    d = TP.waterfall_dims(cfg)
    T, L, D, H = d['T'], d['L'], d['D'], d['H']
    f = _fill(m, ["BENCH_TOP", "BENCH_SIDE_LEFT"], ((-L / 2, -D / 2, H - T), (-L / 2 + T, D / 2, H)))
    assert f > 0.96, f
    cfg, m = _style_model("pedestal")
    d = TP.pedestal_dims(cfg)
    T, Hp, H = d['T'], d['Hp'], d['H']
    f = _fill(m, ["PEDESTAL_PANEL_A", "PEDESTAL_PANEL_B"], ((-T / 2, -T / 2, d['arch_h'] + 0.2), (T / 2, T / 2, Hp - 0.2)))
    assert f > 0.98, f
    f = _fill(m, ["PEDESTAL_PANEL_A"], ((-d['waist_a'] / 2 + 0.5, -T / 2 + 0.01, H - T + 0.01), (-T, T / 2 - 0.01, Hp - 0.01)))
    assert f > 0.99, f
    print("  PASS [Table] tenons fill the trestles' mortises, the bench's finger joints are wood, "
          "the X's half laps meet and its top edges fill the top's pocket")


def test_bench_joints_are_rounded_with_no_dogbones():
    """The waterfall bench's corners are the box's joint, by Joel's rule: no dogbones,
    every joint corner cut at 1/8 in, ROUNDOVER loops round the top's sockets, and in the
    model every seam rounded over with the corner edge square and wood where a dogbone
    would have been."""
    R = TP.ROUNDOVER_RADIUS
    for label, changes in (("starting bench", {}), ("15 mm stock, no glue gap",
                                                    dict(table_stock="15", table_glue_gap="0", table_finger_width="0.75"))):
        cfg, warnings = TB.table_config_from_form(style_form("waterfall", **changes))
        assert not warnings, (label, warnings)
        d = TP.waterfall_dims(cfg)
        cells, T = d['cells'], d['T']
        b = TB.build_table(cfg, "S")
        assert b.passed, (label, b.report)
        arc = re.compile(r'A (\S+) (\S+) 0 (\d) (\d) ')
        for stem, ends in (("BENCH_TOP", 2), ("BENCH_SIDE_LEFT", 1), ("BENCH_SIDE_RIGHT", 1)):
            svg = b.files[f"{stem}_PERIMETER.vS.svg"]
            path = re.search(r'<path d="([^"]+)"', svg).group(1)
            arcs = arc.findall(path)
            assert path.count("M ") == 1 and path.rstrip().endswith("Z"), (label, stem)
            # Foot corners of each socket and both corners of each finger's end; none is a dogbone's long arc.
            assert len(arcs) == ends * 2 * (cells - 1), (label, stem, len(arcs))
            assert all(abs(float(a) - R) < 1e-9 and large == "0" for a, _, large, _ in arcs), (label, stem)
        loops = re.findall(r'<path d="([^"]+)"', b.files["BENCH_TOP_ROUNDOVER.vS.svg"])
        assert len(loops) == cells - 1 and all(loop.rstrip().endswith("Z") for loop in loops), (label, len(loops))
        assert not any("ROUNDOVER" in k for k in b.files if k.startswith("BENCH_SIDE")), label    # cut inner face up
        master = b.files[b.master_key]
        assert list(part_boxes(master, "_ROUNDOVER")) == ["BENCH_TOP_ROUNDOVER"], (label, part_boxes(master, "_ROUNDOVER"))
        for stem in ("BENCH_SIDE_LEFT", "BENCH_SIDE_RIGHT"):
            pocket = re.search(r'<path d="([^"]+)"', b.files[f"{stem}_POCKETS.vS.svg"]).group(1)
            assert "A " not in pocket, (label, stem)
        notes = b.files["TABLE_ASSEMBLY_NOTES.vS.txt"]
        assert "No dogbones" in notes and "ROUNDOVER BY HAND" in notes and "carry dogbones" not in notes, label

        m = TM.build_table_model(cfg)
        top, side = m.part("BENCH_TOP"), m.part("BENCH_SIDE_LEFT")
        assert len(top.lofts) == cells + 1 and len(side.lofts) == (cells - 1) // 2, (label, len(top.lofts), len(side.lofts))
        L, D, H, c, g = d['L'], d['D'], d['H'], d['cell'], d['gap']
        # Where a dogbone would have cut past each socket's foot corner there is wood: in
        # the top beside each of its sockets, in the side beside each of its own.
        bone = 0.7 * d['r']
        for i in range(1, cells):
            y = -D / 2 + i * c
            for part, x, z, even in ((top, -L / 2 + T + bone, H - T / 2, False), (side, -L / 2 + T / 4, H - T - bone, True)):     # clear of the rail pocket in the inner half
                # The wood beside the socket: the finger's side of this cell boundary.
                finger_side = y + (0.04 + g) * (1 if (i % 2 == 0) != even else -1)
                assert part.contains(x, finger_side, z), (label, part.name, i)
        # The corner edge is square along every finger: wood 0.004 in inside it, clear of the seams.
        for i in range(cells):
            y = -D / 2 + (i + 0.5) * c
            part = top if i % 2 == 0 else side
            assert part.contains(-L / 2 + 0.004, y, H - 0.004), (label, part.name, i)
        # The seam is a valley: nothing 0.02 in below the top face on a seam line away from the corner edge.
        for i in range(1, cells):
            y = -D / 2 + i * c
            assert not top.contains(-L / 2 + T / 2, y, H - 0.02) and not side.contains(-L / 2 + 0.02, y, H - T / 2), (label, i)
    cfg, warnings = TB.table_config_from_form(style_form("waterfall", table_stock="5"))
    assert any("joint roundover is left out" in w for w in warnings), warnings
    b = TB.build_table(cfg, "S")
    assert b.passed and not any("ROUNDOVER" in k for k in b.files), sorted(b.files)
    print("  PASS [Table] the bench's corners have no dogbones: joint corners at 1/8 in, a ROUNDOVER loop "
          "round each of the top's sockets, seams rounded and the corner edge square in the model")


def test_table_styles_refuse_what_cannot_be_built():
    """Each style refuses sizes it cannot build with one sentence saying why."""
    assert "trestles cannot be built" in table_error(style_form("a_frame", table_width="9"))
    assert "Apron Height" in table_error(style_form("a_frame", table_apron_h="1.5"))
    assert "corners would have no fingers" in table_error(style_form("waterfall", table_finger_width="10"))
    assert "too low for its back rail" in table_error(style_form("waterfall", table_height="5"))
    assert "too small for the X" in table_error(style_form("pedestal", table_length="3", table_width="3", table_corner_r="0"))
    assert "Style is 'round'" in table_error(table_form(table_style="round"))
    cfg, w = TB.table_config_from_form(style_form("waterfall", table_finger_width="0.3", table_tool="0.5"))
    assert any("wider than a socket" in x for x in w), w
    print("  PASS [Table] each style refuses sizes it cannot build with a sentence naming why")


def test_table_styles_draw_off_screen():
    import wood_view
    renderer = wood_view.WoodRenderer(373, 320)
    shares = []
    try:
        for style in ("a_frame", "waterfall", "pedestal"):
            renderer.set_model(_style_model(style)[1])
            px = list(renderer.render().getdata())
            wood = sum(1 for p in px if p[0] > p[1] + 15 > p[2] + 30 and p[0] > 120) / len(px)
            assert wood > 0.05, (style, wood)
            shares.append(f"{style} {wood:.0%}")
    finally:
        renderer.release()
    print(f"  PASS [Table] every style is drawn off screen ({', '.join(shares)} wood)")


# ==============================================================================
# TILT-OUT BINS
# ==============================================================================
import tilt_parts as TILT
import tilt_model as TILT_MODEL

# Joel's console: 40 in wide, 33 in high, 11.5 in front to back in 18 mm stock.
CONSOLE = dict(width="40", height="33", depth=str(11.5 - 9 / 25.4), stock_thk="18", finger_width="25",
               window_enabled=False, cleats_enabled=False, motor_enabled=False, hatch_enabled=False)


def console_form(**changes):
    return form(**dict(CONSOLE, tilt_bins_enabled=True, **changes))


def test_tilt_bins_off_change_nothing_and_on_build():
    """Switched off (the starting value), the bins' fields change no file. Switched on,
    the front panel and the Blender script are left out, the bins' parts and the case
    sides' pin holes and shelf mortises are in the files and the master layout under
    their toolpath names, and the layout check passes."""
    assert C.FORM_DEFAULTS['tilt_bins_enabled'] is False
    off_cfg, _ = C.config_from_form(form(**CONSOLE))
    assert off_cfg['TILT_BINS'] is False
    off = C.build_all(off_cfg, "TEST")
    idle_cfg, _ = C.config_from_form(form(tilt_bins_count="x", tilt_ramp_angle="5", tilt_ledge="", **CONSOLE))
    assert C.build_all(idle_cfg, "TEST").files == off.files, "a bin field changed a file with the bins switched off"

    cfg, warnings = C.config_from_form(console_form())
    assert cfg['TILT_BINS']
    on = C.build_all(cfg, "TEST", warnings)
    assert on.passed and list(on.warnings) == warnings == [], (on.report, on.warnings)
    assert not [n for n in on.files if n.startswith("FRONT_BEZEL") or n.startswith("OPEN_ME")], "front panel or Blender files"
    for stem in ("BIN_SHELF_PERIMETER", "BIN_FRONT_PERIMETER", "BIN_FRONT_HAND_SLOT_WINDOW", "BIN_RAMP_PERIMETER", "BIN_LEDGE_PERIMETER",
                 "BIN_SIDE_LEFT_PERIMETER", "BIN_SIDE_LEFT_POCKETS", "BIN_SIDE_LEFT_HOLES", "BIN_SIDE_LEFT_SLOT_WINDOW",
                 "BIN_SIDE_RIGHT_PERIMETER", "BIN_SIDE_RIGHT_POCKETS", "BIN_SIDE_RIGHT_HOLES", "BIN_SIDE_RIGHT_SLOT_WINDOW",
                 "LEFT_RAIL_PIN_HOLES_THROUGH", "LEFT_RAIL_SHELF_MORTISE_WINDOW",
                 "RIGHT_RAIL_PIN_HOLES_THROUGH", "RIGHT_RAIL_SHELF_MORTISE_WINDOW"):
        assert f"{stem}.vTEST.svg" in on.files, stem
    # Everything but the front panel, the side rails' additions and the layouts is as it was.
    for name, text in off.files.items():
        if name in on.files and name != off.master_key and not name.startswith("TOOLPATH_"):
            assert on.files[name] == text, f"{name} changed when the bins were switched on"
    ids = set(re.findall(r'id="([^"]+)"', on.files[on.master_key]))
    want = {"BACK", "TOP", "BOTTOM", "LEFT", "RIGHT", "BIN_SHELF"}
    for stem in ("BIN_FRONT", "BIN_RAMP", "BIN_LEDGE", "BIN_SIDE_LEFT", "BIN_SIDE_RIGHT"):
        want |= {f"{stem}_1", f"{stem}_2"}
    groups = {i for i in ids if not i.endswith(("_OUTSIDE_CUTS", "_HOLE", "_RABBET", "_INSIDE_WINDOW", "_ROUNDOVER"))}
    assert groups == want, sorted(groups ^ want)
    for path in ("LEFT_HOLE", "LEFT_INSIDE_WINDOW", "LEFT_ROUNDOVER", "RIGHT_HOLE", "RIGHT_INSIDE_WINDOW",
                 "BIN_SIDE_LEFT_1_RABBET", "BIN_SIDE_LEFT_1_HOLE", "BIN_SIDE_LEFT_1_INSIDE_WINDOW",
                 "BIN_FRONT_1_INSIDE_WINDOW"):
        assert path in ids, path
    notes = on.files["TILT_BINS_ASSEMBLY_NOTES.vTEST.txt"]
    assert "No dogbones" in notes and "inner face up" in notes and "outside face up" in notes
    # CNC-214: about 44 lb on an open front tips the empty console, so every set with bins says to fasten it.
    single = C.build_all(C.config_from_form(console_form(height="18", tilt_bins_count="1"))[0], "TEST", []).files["TILT_BINS_ASSEMBLY_NOTES.vTEST.txt"]
    for text in (notes, single):
        assert "Fasten the case to a wall stud through the back panel near its top before loading it." in " ".join(text.split())
    d = TILT.tilt_dims(cfg)
    assert abs(d['overall_depth'] - 11.5) < 1e-6 and abs(d['oh'] - (33 - 3 * d['T']) / 2) < 1e-9
    assert d['sole'] > 12.0, f"only {d['sole']:.2f} in of ramp for a shoe"
    # A side piece's pocket runs out past its outline: on the master no shape of one part
    # meets another's (v1.80 left two such pockets across each other in the waste).
    for values in (console_form(), console_form(depth="12")):
        nested = C.build_all(C.config_from_form(values)[0], "TEST", [])
        assert nested.passed, nested.report
        reach = {}
        for path, at, name in re.findall(r'<path d="([^"]*)" [^>]*transform="([^"]*)" id="(\w+)"', nested.files[nested.master_key]):
            part = re.sub(r"_(OUTSIDE_CUTS|HOLE|RABBET|INSIDE_WINDOW|ROUNDOVER)$", "", name)
            reach.setdefault(part, []).append(sheet_layout.outline_box(path, at))
        whole = {k: [min(b[0] for b in v), min(b[1] for b in v), max(b[2] for b in v), max(b[3] for b in v)] for k, v in reach.items()}
        assert len(whole) == len(want)
        for one, a in whole.items():
            for other, b in whole.items():
                assert one == other or max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3]) > 0.09, (one, other)
    # The front panel's own options are left out, each with its reason.
    _, w = C.config_from_form(console_form(window_enabled=True, window_w="10", window_h="6", hinged_lid_enabled=True))
    assert any(x.startswith("Window left out") for x in w) and any(x.startswith("Hinged lid left out") for x in w), w
    # One bin has no shelf, and so no mortises; three bins have two.
    one_cfg, w1 = C.config_from_form(console_form(tilt_bins_count="1", height="18"))
    one = C.build_all(one_cfg, "TEST", w1)
    assert one.passed and not [n for n in one.files if "SHELF" in n], [n for n in one.files if "SHELF" in n]
    three_cfg, w3 = C.config_from_form(console_form(tilt_bins_count="3", height="50"))
    three = C.build_all(three_cfg, "TEST", w3)
    assert three.passed and three.files["LEFT_RAIL_SHELF_MORTISE_WINDOW.vTEST.svg"].count("<path") == 4
    assert {'BIN_SHELF_1', 'BIN_SHELF_2', 'BIN_FRONT_3'} <= set(re.findall(r'id="([^"]+)"', three.files[three.master_key]))
    print(f"  PASS [Bins] off changes no file; on, the console builds with no front panel, {len(want)} parts in the master "
          f"layout, pin holes and shelf mortises in both case sides, and {d['sole']:.2f} in of ramp for a shoe")


def _pairs(path_d):
    """Where each step of a path ends: the x, y after every M and L, and an arc's end."""
    out = []
    for kind, rest in re.findall(r'([MLA])([^MLAZ]*)', path_d):
        nums = [float(x) for x in rest.split()]
        out.append((nums[-2], nums[-1]))
    return out


def test_tilt_bins_cut_files_mirror_and_have_no_dogbones():
    """The left side piece and case side are the right ones mirrored, so each is drawn
    with the face up that its notes name; the pin holes and the slot are the sizes of a
    3/8 in dowel; a shelf's seats are 1/8 in arcs; and no file cuts a dogbone."""
    from utils import MARGIN_INCHES as m
    cfg, w = C.config_from_form(console_form())
    files = C.build_all(cfg, "T", w).files
    d = TILT.tilt_dims(cfg)
    T, g, R = d['T'], d['g'], TP.ROUNDOVER_RADIUS
    arc = re.compile(r'A (\S+) (\S+) 0 (\d) (\d) ')
    path = lambda name: re.findall(r'<path d="([^"]*)"', files[f"{name}.vT.svg"])
    circles = lambda name: [tuple(float(v) for v in c) for c in
                            re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', files[f"{name}.vT.svg"])]
    bins = [n for n in files if n.endswith(".svg") and ("BIN_" in n or "PIN_HOLES" in n or "MORTISE" in n)]
    assert len(bins) == 17 and not any(large == "1" for n in bins for _, _, large, _ in arc.findall(files[n])), "a dogbone"

    # Side pieces: inner face up, the left one the right one mirrored.
    width = d['front'] - min(p[0] for p in d['side'])
    height = d['v_top'] - d['foot']
    for kind in ("PERIMETER", "POCKETS"):
        (left,), (right,) = path(f"BIN_SIDE_LEFT_{kind}"), path(f"BIN_SIDE_RIGHT_{kind}")
        assert len(_pairs(left)) == len(_pairs(right)) > 8
        for (lx, ly), (rx, ry) in zip(_pairs(left), _pairs(right)):
            assert abs(lx + rx - width - 2 * m) < 2e-4 and abs(ly - ry) < 2e-4, (kind, lx, rx, ly, ry)
            # The pocket runs out past the outline, and stays inside the 0.5 in the nest keeps between parts.
            assert -0.31 < rx - m < width + 0.31 and -0.31 < ry - m < height + 0.31, (kind, rx, ry)
        if kind == "POCKETS":
            assert "A" not in left
        else:
            # Three corners that show are rounded 1/4 in, and one arc about the pivot carries the top
            # down toward the back; the left piece's arcs turn the other way.
            radii = sorted(float(a) for a, _, _, _ in arc.findall(right))
            assert all(abs(a - b) < 1e-4 for a, b in zip(radii, [0.25, 0.25, 0.25, d['v_top'] - d['P'][1]])), radii
            assert [sw for _, _, _, sw in arc.findall(left)] == ["0" if sw == "1" else "1" for _, _, _, sw in arc.findall(right)]
    assert abs(d['v_top'] - (d['oh'] - d['gap'])) < 1e-9, "the side pieces are not as high as the front"
    # The right side piece's front edge is at the right of its drawing, and its pivot hole near it.
    (lx, ly, lr), = circles("BIN_SIDE_LEFT_HOLES")
    (rx, ry, rr), = circles("BIN_SIDE_RIGHT_HOLES")
    assert abs(rx - m - (width - d['reach'])) < 2e-4 and abs(lx - m - d['reach']) < 2e-4 and abs(ly - ry) < 2e-4
    assert abs(rr - (0.375 + 1 / 32) / 2) < 1e-4 and abs(lr - rr) < 1e-9
    assert d['reach'] - rr - T - g >= 0.125 - 1e-6, "less than 1/8 in of wood between the front's rabbet and the pivot hole"
    slot_radii = sorted(float(a) for a, _, _, _ in arc.findall(path("BIN_SIDE_RIGHT_SLOT_WINDOW")[0]))
    half = (0.375 + 1 / 32) / 2
    assert all(abs(a - b) < 1e-4 for a, b in zip(slot_radii, [half, half, d['slot_r'] - half, d['slot_r'] + half])), slot_radii

    # Case sides: outside face up. The right one's front edge is at the top of its drawing, the left one's at the bottom.
    left, right = circles("LEFT_RAIL_PIN_HOLES_THROUGH"), circles("RIGHT_RAIL_PIN_HOLES_THROUGH")
    assert len(left) == len(right) == 4 and all(abs(c[2] - 0.1875) < 1e-9 for c in left + right)
    for (lx, ly, _), (rx, ry, _) in zip(left, right):
        assert abs(lx - rx) < 1e-9 and abs(ly + ry - d['D'] - 2 * m) < 2e-4, (lx, rx, ly, ry)
    px, py, _ = right[0]
    assert abs(px - m - (T + d['P'][1])) < 2e-4 and abs(py - m - d['reach']) < 2e-4, (px, py)
    for rail in ("LEFT_RAIL", "RIGHT_RAIL"):
        mortises = path(f"{rail}_SHELF_MORTISE_WINDOW")
        assert len(mortises) == 2
        for one in mortises:
            radii = [float(a) for a, _, _, _ in arc.findall(one)]
            assert len(radii) == 4 and all(abs(a - R) < 1e-4 for a in radii), radii
    shelf_radii = [float(a) for a, _, _, _ in arc.findall(path("BIN_SHELF_PERIMETER")[0])]
    assert len(shelf_radii) == 8 and all(abs(a - R) < 1e-4 for a in shelf_radii), shelf_radii
    for stem in ("BIN_RAMP_PERIMETER", "BIN_LEDGE_PERIMETER"):
        assert "A" not in path(stem)[0]
    front_radii = [float(a) for a, _, _, _ in arc.findall(path("BIN_FRONT_PERIMETER")[0])]
    assert len(front_radii) == 4 and all(abs(a - 0.25) < 1e-4 for a in front_radii), front_radii
    # The hand slot: 4 x 1.5 in with half-circle ends, centered, its top edge 2 in below the front's.
    (hand,) = path("BIN_FRONT_HAND_SLOT_WINDOW")
    xs, ys = [x for x, _ in _pairs(hand)], [y for _, y in _pairs(hand)]
    assert all(abs(float(a) - 0.75) < 1e-4 for a, _, _, _ in arc.findall(hand)) and len(arc.findall(hand)) == 4
    assert abs(max(xs) - min(xs) - 4.0) < 1e-4 and abs(max(ys) - min(ys) - 1.5) < 1e-4, (xs, ys)
    assert abs(min(ys) - m - 2.0) < 1e-4 and abs((min(xs) + max(xs)) / 2 - m - d['board_w'] / 2) < 1e-4
    print("  PASS [Bins] left parts mirror right ones, pin holes are 3/8 in and the slot 1/32 in wider, "
          "shelf seats are 1/8 in arcs, the hand slot is 4 x 1.5 in, and no file cuts a dogbone")


def test_tilt_bins_swing_without_touching():
    """In the model the case is as entered with no front panel; through the whole swing
    each bin stays inside its opening and off the back panel, no sampled point lies in
    two parts, and the stop pin meets the end of its slot shut and open."""
    import random, box_model, wood_view
    cfg, _ = C.config_from_form(console_form())
    d = TILT.tilt_dims(cfg)
    T, W, H, D = d['T'], d['W'], d['H'], d['D']
    model = box_model.build_model(cfg)
    names = [p.name for p in model.parts]
    assert "FRONT_BEZEL" not in names and len(names) == 24, names
    turns = lambda p: p.name.startswith("BIN_") and "SHELF" not in p.name and "_PIN_" not in p.name
    # The hand slot's rim is rounded 1/8 in on both faces: at each face the slot is larger all round
    # than through the middle of the stock, by no more than 1/8 in, and the layers do not overlap.
    front = next(p for p in model.parts if p.name == "BIN_FRONT_1")
    span = lambda sol: max(x for x, _ in sol.rings[1]) - min(x for x, _ in sol.rings[1])
    layers = sorted(front.solids, key=lambda sol: sol.c0)
    assert abs(span(layers[len(layers) // 2]) - 4.0) < 1e-6, span(layers[len(layers) // 2])
    for face in (layers[0], layers[-1]):
        assert 4.0 + 2 * 0.07 < span(face) < 4.0 + 2 * 0.125 + 1e-6, span(face)
    assert all(a.c1 <= b.c0 + 1e-9 for a, b in zip(layers, layers[1:])) and abs(layers[-1].c1 - T) < 1e-9
    fixed = [p for p in model.parts if not turns(p)]
    lo, hi = box_model.Model(fixed, T, 13, W, H, D).bounds()
    assert all(abs(a - b) < 1e-3 for a, b in zip([hi[i] - lo[i] for i in range(3)], (W, D + T / 2, H))), (lo, hi)
    y_back = D / 2 - T / 2
    rnd = random.Random(5)
    wood = 0
    for angle in (0.0, 12.0, 24.0, d['open_deg']):
        moving = [p for p in TILT_MODEL.bin_parts(d, d['bit'] / 2, [angle] * d['n']) if turns(p)]
        # A side piece's bounds are those of the rectangle it is cut from, so its own corners are followed.
        turned = [TILT._turned(q, d['P'], angle) for q in d['side']]
        assert all(0.02 < v < d['oh'] - 0.125 + 1e-6 and u > 0.125 - 1e-6 for u, v in turned), angle
        # As large as the swing allows: at every angle its highest point is level with the front's top when shut.
        assert max(v for _, v in turned) > d['oh'] - 0.125 - 0.01, (angle, max(v for _, v in turned))
        for p in moving:
            if "_SIDE_" in p.name:
                continue
            floor = -H / 2 + d['bin_floors'][int(p.name[-1]) - 1]
            (_, y0, z0), (_, y1, z1) = p.bounds()
            assert z0 > floor + 0.02 and z1 < floor + d['oh'] - 0.1 and y1 < y_back - 0.1, (angle, p.name, z0, z1, y1)
            if angle == 0:
                assert y0 > -D / 2 - 1e-6, (p.name, y0)
        if angle == 0:
            assert abs(min(p.bounds()[0][1] for p in moving) + D / 2) < 1e-6, "the fronts are not flush with the case's front"
        boxes = [(p, p.bounds()) for p in fixed + moving]
        lo = tuple(min(b[0][i] for _, b in boxes) for i in range(3))
        hi = tuple(max(b[1][i] for _, b in boxes) for i in range(3))
        clash = []
        for i in range(16000):
            pt = [lo[j] + rnd.random() * (hi[j] - lo[j]) for j in range(3)]
            if i % 2:       # half the points in the two ends, where the pins, slots and pockets are
                pt[0] = (1 if i % 4 == 1 else -1) * (W / 2 - rnd.random() * (2 * T + 0.2))
            inside = [p.name for p, (a, b) in boxes
                      if all(a[j] - 1e-9 <= pt[j] <= b[j] + 1e-9 for j in range(3)) and p.contains(*pt)]
            wood += bool(inside)
            if len(inside) > 1:
                clash.append((pt, inside))
        assert not clash, (angle, len(clash), clash[:2])
        # The stop: the pin's center is in the slot, and the side piece's wood is just past it.
        if angle in (0.0, d['open_deg']):
            side = next(p for p in moving if p.name == "BIN_SIDE_RIGHT_1")
            past = math.degrees((d['slot_w'] / 2 + 0.05) / d['slot_r']) * (-1 if angle == 0 else 1)
            x = d['bin_w'] / 2 - T / 4
            at = lambda deg: (x, y_back - (d['P'][0] + d['slot_r'] * math.cos(math.radians(deg))),
                              -H / 2 + d['bin_floors'][0] + d['P'][1] + d['slot_r'] * math.sin(math.radians(deg)))
            assert not side.contains(*at(d['slot_start'])), f"the stop pin is in wood at {angle} degrees"
            assert side.contains(*at(d['slot_start'] + past)), f"nothing stops the bin at {angle} degrees"
    assert wood > 8000, wood
    renderer = wood_view.WoodRenderer(373, 320)
    try:
        renderer.set_model(model)
        px = list(renderer.render().getdata())
        share = sum(1 for p in px if p[0] > p[1] + 15 > p[2] + 30 and p[0] > 120) / len(px)
    finally:
        renderer.release()
    assert share > 0.05, share
    print(f"  PASS [Bins] the case is {W:g} x {H:g} x {D + T / 2:.1f} in; at 4 angles of the swing the bins stay in their "
          f"openings, none of {wood} sampled points of wood lies in two parts, and the stop pin meets its slot's ends")


def test_tilt_bins_dust_slots_in_the_ledge():
    """Dust slots off change nothing. On: four slots with 1 in between them along the edge
    of each ledge that stands on the ramp, through the ledge wherever the bin is in its
    swing, and no other part changes."""
    import box_model
    bins = dict(depth="12", stock_thk="0.5984", stock_unit="in", finger_width="15.2", tilt_ramp_angle="58", tilt_open_angle="52")
    plain = C.build_all(C.config_from_form(console_form(**bins))[0], "TEST", [])
    cfg, warnings = C.config_from_form(console_form(tilt_dust_slots=True, **bins))
    build = C.build_all(cfg, "TEST", warnings)
    assert build.passed and not warnings, (build.report, warnings)
    assert set(build.files) == set(plain.files)
    changed = {k.split(".v")[0] for k in build.files if build.files[k] != plain.files[k]}
    assert changed == {"BIN_LEDGE_PERIMETER", "MASTER_LAYOUT_COMBINED_vTEST.svg", "TOOLPATH_OUTSIDE_CUTS", "TILT_BINS_ASSEMBLY_NOTES"}, changed
    d = TILT.tilt_dims(cfg)
    slots, T = d['dust'], d['T']
    assert len(slots) == 4
    assert all(abs(b[0] - a[1] - 1.0) < 1e-9 for a, b in zip(slots, slots[1:]))
    assert abs(slots[-1][1] - slots[0][0] - (d['bin_w'] - 2 * T)) < 1e-9
    for angle in (0.0, 26.0, 52.0):
        parts = [p for p in TILT_MODEL.bin_parts(d, d['bit'] / 2, [angle, angle]) if p.name.startswith("BIN_LEDGE")]
        assert len(parts) == 2
        for k, ledge in enumerate(parts):
            def wood(x, up):
                u, v = TILT._turned(TILT._pt(d, -T / 2, up), d['P'], angle)
                return ledge.contains(x, d['D'] / 2 - T / 2 - u, -d['H'] / 2 + d['bin_floors'][k] + v)
            for x0, x1 in slots:
                assert not any(wood(x, up) for x in (x0 + 0.2, (x0 + x1) / 2, x1 - 0.2) for up in (0.02, 0.25, 0.48)), (angle, k)
                assert wood((x0 + x1) / 2, 0.52), (angle, k)
            assert all(wood((a[1] + b[0]) / 2, 0.25) for a, b in zip(slots, slots[1:])), (angle, k)
    box_model.build_model(cfg)
    # A box too narrow for four slots leaves them out and says so.
    c, w = C.config_from_form(console_form(tilt_dust_slots=True, width="8"))
    assert not c['TILT_DUST'] and any("Dust slots left out" in s for s in w), w
    print("  PASS [Bins] dust slots: 4 of 1/2 in in each ledge, open at 3 angles of the swing; no other part changes")


def test_play_opens_and_shuts_what_swings():
    """Joel, 2026-12-22: a Play button that opens and shuts a hinged lid and the tilt-out bins,
    as his Blender file does. A box with neither has nothing to play. It starts from the still
    picture and takes one after the other from shut to open and back with no jump. What the
    graphics card is told to do puts every bin where the engine puts it at that angle, and the
    whole swing stays in the picture. Not playing, the picture is the still one."""
    import box_model, wood_view
    import numpy as np
    from PIL import ImageChops
    assert C.build_model(C.config_from_form(form())[0]).swings == []
    cfg, _ = C.config_from_form(console_form())
    d, bins = TILT.tilt_dims(cfg), C.build_model(cfg)
    lids = {side: C.build_model(C.config_from_form(form(hinged_lid_enabled=True, hinge_side=side, width="14", height="10",
                                                        depth="5", motor_enabled=False))[0]) for side in C.HINGE_SIDES}
    for model in (bins, *lids.values()):
        swings = model.swings
        names = {p.name for p in model.parts}
        assert swings and all(s.names <= names for s in swings)
        start = wood_view.still_moment(swings)
        assert np.allclose(wood_view.opened_at(start, len(swings)), [s.shown for s in swings]), "Play starts with a jump"
        assert all(np.allclose(wood_view._swing_matrix(s, s.shown), np.eye(4)) for s in swings)
        shares = np.array([wood_view.opened_at(start + k * 0.02, len(swings)) for k in range(1000)])
        assert np.abs(np.diff(shares, axis=0)).max() < 0.03 and shares.min() == 0.0 and shares.max() == 1.0
        assert (shares.min(axis=1) == 1.0).any() and (shares.max(axis=1) == 0.0).any(), "never all open, or never all shut"
    assert [sorted(s.names)[0][-1] for s in bins.swings] == ["2", "1"], "the top bin goes first"

    # The matrices against the engine's own turned parts.
    for share in (0.0, 0.4, 1.0):
        turned = {p.name: p for p in TILT_MODEL.bin_parts(d, d['bit'] / 2, [share * d['open_deg']] * d['n'])}
        for swing in bins.swings:
            assert len(swing.names) == 5
            m = wood_view._swing_matrix(swing, share)
            for name in swing.names:
                for at in ((0.0, 0.0, 0.0), (3.0, 1.0, 0.5)):
                    moved = m[:3, :3] @ bins.part(name).to_box(*at) + m[:3, 3]
                    assert np.abs(moved - turned[name].to_box(*at)).max() < 1e-9, (name, share)
    # Shut, a lid's face is flush with the panel it replaces; open, it stands square to the box.
    for side, model in lids.items():
        lid, swing = model.part("FRONT_BEZEL"), model.swings[0]
        facing = [wood_view._swing_matrix(swing, share)[:3, :3] @ lid.ez for share in (0.0, 1.0)]
        assert np.allclose(facing[0], (0, 1, 0)) and abs(facing[1][1]) < 1e-9, (side, facing)

    renderer = wood_view.WoodRenderer(500, 440)
    try:
        for model in (bins, lids["top"], lids["left"]):
            view = _view_without_a_window(renderer, model)
            still = renderer.render(scale=1, zoom=view.size, shift=view.place)
            count = len(model.swings)
            renderer.pose([s.shown for s in model.swings])
            same = renderer.render(scale=1, zoom=view.size, shift=view.place)
            assert max(hi for _, hi in ImageChops.difference(still, same).getextrema()) <= 2, "Play starts with another picture"
            for turn in (wood_view.start_rotation(), wood_view.facing(-60, 10)):
                renderer.pose([1.0] * count)
                zoom, shift = renderer.framing(turn)
                pictures = []
                for share in (0.0, 0.5, 1.0):
                    renderer.pose([share] * count)
                    pictures.append(renderer.render(turn, scale=1, zoom=zoom, shift=shift))
                    ids = np.frombuffer(renderer.device.queue.read_texture(
                        {"texture": renderer._targets[1]["ids"], "mip_level": 0, "origin": (0, 0, 0)},
                        {"offset": 0, "bytes_per_row": 500 * 8, "rows_per_image": 440}, (500, 440, 1)), dtype=np.float32)
                    drawn = ids.reshape(440, 500, 2)[:, :, 0] > 0
                    assert drawn.any() and not (drawn[:20].any() or drawn[-20:].any() or drawn[:, :20].any() or drawn[:, -20:].any()), \
                        f"open by {share}, it reaches the picture's edge"
                assert all(ImageChops.difference(a, b).getbbox() for a, b in zip(pictures, pictures[1:])), "nothing moved"
            renderer.pose(None)
            again = renderer.render(scale=1, zoom=view.size, shift=view.place)
            assert ImageChops.difference(still, again).getbbox() is None
    finally:
        renderer.release()
    print("  PASS [Play] a lid at each of its four edges and the bins, top one first, open and shut from the still picture on, "
          "each where the engine puts it, and whole in the picture")


def test_tilt_bins_refuse_what_cannot_be_built():
    cases = [(dict(tilt_bins_count="0"), "Bins must be a whole number from 1 to 6."),
             (dict(tilt_bins_count="2.5"), "Bins must be a whole number from 1 to 6."),
             (dict(tilt_bins_count="two"), "Bins is not a number"),
             (dict(tilt_ramp_angle="85"), "Ramp Angle (85 degrees) must be from 30 to 80 degrees."),
             (dict(tilt_open_angle="5"), "Opens (5 degrees) must be from 10 to 60 degrees."),
             (dict(tilt_ledge=""), "Ledge is blank. Enter a number."),
             (dict(tilt_ledge="1"), "Ledge (1.000 in) must be at least 1.209 in, the Stock Thickness plus 0.5 in."),
             (dict(depth="4"), "Tilt-out bins do not fit: each opening would be"),
             (dict(tilt_bins_count="3"), "Tilt-out bins do not fit: at a Ramp Angle of 60 degrees the ramp rises"),
             (dict(tilt_open_angle="60", tilt_ramp_angle="35", tilt_ledge="7", depth="18", height="30"),
              "leaves no room for the bin to swing"),
             (dict(tilt_ramp_angle="75", depth="6", height="60"), "there is no room for the ramp"),
             (dict(height="30", depth="9", tilt_ramp_angle="35", tilt_open_angle="20"),      # CNC-205
              "at a Ramp Angle of 35 degrees the ramp runs into the pivot pin. Enter a steeper Ramp Angle or a larger Depth."),
             (dict(tilt_ramp_angle="80", tilt_ledge="1.3", depth="6", height="80"), "no room under the ramp for the stop pin's slot")]
    for changes, sentence in cases:
        said = input_error(console_form(**changes))
        assert sentence in said, (changes, said)
        assert "Traceback" not in said and said.endswith(".")
    _, w = C.config_from_form(console_form(tool_primary="0.375"))
    assert any("too wide to cut the 3/8 in pin holes" in x for x in w), w
    print(f"  PASS [Bins] {len(cases)} mistakes in the bins' fields are refused with a sentence naming why; "
          "a 3/8 in Router Bit is warned about")


if __name__ == "__main__":
    run_test()
