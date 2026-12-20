from mathutils import Vector

from mascot.head.face.layout.dimensions import EYE_CENTER_Z


# Blink and Squint are both per-eye vertical squashes, so the coordinate math
# lives here once. Each eye flattens around its own X center and the shared
# EYE_CENTER_Z, never the mesh origin: both eyes live in one Face mesh, and a
# single global X center would drag them toward each other while narrowing.
# Y stays untouched so the glossy domes keep projecting off the head.
def build_eye_flatten_coords(basis_coords, eye_ranges, x_gain, z_scale):
    coords = {}
    for start, end, eye_x in eye_ranges:
        for index in range(start, end):
            x, y, z = basis_coords[index]
            coords[index] = Vector(
                (
                    eye_x + (x - eye_x) * x_gain,
                    y,
                    EYE_CENTER_Z + (z - EYE_CENTER_Z) * z_scale,
                )
            )
    return coords
