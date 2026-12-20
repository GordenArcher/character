from mathutils import Vector

from mascot.head.face.layout.key_amounts import SMILE_CORNER_LIFT, SMILE_CORNER_WIDEN


# Smile lifts and widens only the corners with a u^2 weight, leaving the center
# planted. That keeps it additive with MouthOpen: pushing both keys together
# produces a grin without the middle of the mouth sliding around. Both lips at
# a column share the same u, so the strip keeps its thickness while curving.
def build_smile_coords(basis_coords, mouth_entries):
    coords = {}
    for index, u, _v in mouth_entries:
        base = basis_coords[index]
        corner_weight = u * u
        side = 1.0 if u >= 0.0 else -1.0
        coords[index] = Vector(
            (
                base.x + side * SMILE_CORNER_WIDEN * corner_weight,
                base.y,
                base.z + SMILE_CORNER_LIFT * corner_weight,
            )
        )
    return coords
