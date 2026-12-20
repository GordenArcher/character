from mascot.head.face.keys.eyes.flatten import build_eye_flatten_coords
from mascot.head.face.layout.key_amounts import BLINK_X_GAIN, BLINK_Z_SCALE


# Blink compresses each orange dome almost flat vertically, leaving a thin
# horizontal line at full value. Blink and Squint share the flatten helper but
# keep separate amounts; the constants live in face layout so this module has
# no reason to know about Squint.
def build_blink_coords(basis_coords, eye_ranges):
    return build_eye_flatten_coords(
        basis_coords, eye_ranges, BLINK_X_GAIN, BLINK_Z_SCALE
    )
