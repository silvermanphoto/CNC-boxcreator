#!/usr/bin/env python3
"""Run CNC Plans/test_gen.py so that one failure does not hide the rest.

    venv/bin/python3 .claude/skills/run-cnc-boxcreator/run_tests.py

test_gen.run_test() stops at the first failed assert. On a machine with no graphics
card (a cloud container: wgpu draws on llvmpipe) the Wood view's speed limits always
fail, and the first of them stops the run before the hinged-lid and roundover tests.
This wraps every test_* function so each runs, then sorts the failures:

  SPEED  an assert whose message is a time in ms (model < 50 ms, frame < 30/40 ms).
         Expected without a graphics card; only Joel's Mac can pass or fail them.
  FAIL   anything else. A real regression.

Exit status 0 when the only failures are SPEED ones. The real verdict is still
"ALL ACCEPTANCE TESTS PASSED" from `../venv/bin/python3 test_gen.py` on the Mac.
Nothing is written to the project: test_gen builds in memory.
"""

import functools
import os
import re
import sys
import traceback
from pathlib import Path

PLANS = Path(__file__).resolve().parents[3] / "CNC Plans"
os.chdir(PLANS)
sys.path.insert(0, str(PLANS))

import test_gen  # noqa: E402

results = []          # (name, kind, message)
SPEED = re.compile(r"\d+(\.\d+)? ms\b")


def wrap(name, fn):
    @functools.wraps(fn)
    def run(*a, **k):
        try:
            out = fn(*a, **k)
            results.append((name, "ok", ""))
            return out
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            kind = "SPEED" if isinstance(e, AssertionError) and SPEED.search(str(e)) else "FAIL"
            results.append((name, kind, msg))
            if kind == "FAIL":
                traceback.print_exc(limit=4)
            print(f"  {kind} [{name}] {msg}", flush=True)
    return run


for name in [n for n in dir(test_gen) if n.startswith("test_") and callable(getattr(test_gen, n))]:
    setattr(test_gen, name, wrap(name, getattr(test_gen, name)))

try:
    test_gen.run_test()           # the inline checks at its top still stop on failure
except Exception:
    traceback.print_exc()
    results.append(("run_test (inline checks)", "FAIL", "see traceback"))

ran = [r for r in results if r[1] == "ok"]
speed = [r for r in results if r[1] == "SPEED"]
fail = [r for r in results if r[1] == "FAIL"]
print(f"\n{len(ran)} test functions passed, {len(speed)} speed limits missed (no graphics card), "
      f"{len(fail)} failed")
for name, _, msg in speed:
    print(f"  SPEED {name}: {msg}")
for name, _, msg in fail:
    print(f"  FAIL  {name}: {msg}")
print("RESULT:", "FAILURES" if fail else "OK apart from speed limits" if speed else "ALL PASSED")
sys.exit(1 if fail else 0)
