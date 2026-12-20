from mathutils import Vector

from mascot.head.face.layout.key_amounts import (
    MOUTH_OPEN_DROP,
    MOUTH_OPEN_FALLOFF,
    MOUTH_OPEN_LIFT,
    MOUTH_OPEN_LOWER_BIAS,
    MOUTH_OPEN_UPPER_BIAS,
)


# The corner falloff reaches zero at |u| = 1, pinning both mouth corners so the
# lips stretch into an opening instead of floating off the head. Upper-row lift
# and lower-row drop use different powers of v so the middle row follows the
# jaw more than the lip, giving a rounded opening instead of a vertically
# scaled copy of the closed smile. X and Y stay put, so the mouth remains in
# its curved face plane while opening.
def build_mouth_open_coords(basis_coords, mouth_entries):
    coords = {}
    for index, u, v in mouth_entries:
        base = basis_coords[index]
        profile = max(0.0, 1.0 - u * u) ** MOUTH_OPEN_FALLOFF
        lower_drop = MOUTH_OPEN_DROP * (v ** MOUTH_OPEN_LOWER_BIAS) * profile
        upper_lift = MOUTH_OPEN_LIFT * ((1.0 - v) ** MOUTH_OPEN_UPPER_BIAS) * profile
        coords[index] = Vector((base.x, base.y, base.z + upper_lift - lower_drop))
    return coords
