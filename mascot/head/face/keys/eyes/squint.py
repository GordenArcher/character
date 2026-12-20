from mascot.head.face.keys.eyes.flatten import build_eye_flatten_coords
from mascot.head.face.layout.key_amounts import SQUINT_X_GAIN, SQUINT_Z_SCALE


# Squint uses the same per-eye squash with much less compression than Blink so
# the eyes read as narrowed rather than closed. Keeping it independent means
# the two keys can blend, which is why it calls the shared flatten helper
# instead of reusing Blink's coordinates.
def build_squint_coords(basis_coords, eye_ranges):
    return build_eye_flatten_coords(
        basis_coords, eye_ranges, SQUINT_X_GAIN, SQUINT_Z_SCALE
    )
