"""
Constants and helpers shared by the JLS CNC Box Creator's engine and its Blender script.
"""

MARGIN_INCHES = 2.0    # 2" margin on all sides

# Longest hanging cleat: a 48" sheet less the 0.5" packing margin on each side (CNC-05).
CLEAT_MAX_LEN_IN = 47.0

# Box-cleat screw holes, as fractions of the cleat's length (Joel's v1.09 spec: 5%, 33%,
# 66%, 95%, read as thirds). CNC-14: mirror-symmetric, so the cleat's holes meet the back
# panel's whichever face each part is cut from; 0.33/0.66 missed by 1% of the cleat.
CLEAT_HOLE_FRACTIONS = (0.05, 1 / 3, 2 / 3, 0.95)

# Access-panel lip widths (January v1.26 rear, v1.28 bottom), shared by the cut files and
# the Blender preview (CNC-19: the preview had its own stock/2 - 0.5 mm lip).
REAR_HATCH_FLANGE_IN = 0.64
BOTTOM_HATCH_FLANGE_IN = 0.6

# A pocket that runs out through an edge goes this far past it: under half the 0.5 in
# between parts, so two such pockets never meet (v1.81).
POCKET_OVERRUN_IN = 0.2

def convert_to_inches(value_mm):
    """Convert mm to inches"""
    return value_mm / 25.4
