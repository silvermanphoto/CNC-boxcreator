#!/usr/bin/env python3
"""Generate one output set without the window.

    ../venv/bin/python3 generate_headless.py <settings.json> <output folder>

<settings.json> is a saved form in the format the window writes
(cnc_generator_settings.example.json shows it); a field left out takes the window's
starting value. The output folder must already exist. A new "Box SVGs vN" folder is
written inside it, exactly as the Generate button does; with "creator": "table" in the
settings, a table is built and a "Table SVGs vN" folder is written instead.
"""

import json
import sys

import box_build
import form_state
import table_build


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    values = dict(box_build.FORM_DEFAULTS, **table_build.TABLE_FORM_DEFAULTS)
    with open(argv[1], encoding='utf-8') as fh:
        values.update(json.load(fh))
    table = values.get('creator') == "table"
    values = form_state.values_in_play(values)      # read as the window reads them
    try:
        if table:
            config, warnings = table_build.table_config_from_form(values)
        else:
            config, warnings = box_build.config_from_form(values)
        out_path = box_build.require_output_folder(argv[2])
    except ValueError as e:
        print(e)
        return 2
    if table:
        version, out_dir, build = table_build.generate_table(config, warnings, out_path)
    else:
        version, out_dir, build = box_build.generate(config, warnings, out_path)
    print(f"Wrote v{version} to {out_dir}")
    print(build.report)
    for w in build.warnings:
        print("WARNING:", w)
    return 0 if build.passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
