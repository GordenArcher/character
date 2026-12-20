from mascot.body.layout.proportions import (
    TORSO_CENTER,
    TORSO_NAME,
    TORSO_RADII,
    TORSO_RINGS,
    TORSO_SEGMENTS,
)
from mascot.shared.geometry.ellipsoid import make_ellipsoid_object


# A single ellipsoid makes the egg-shaped torso. Its top half is deliberately
# buried inside the head overlap, and its bottom overlaps the feet, so the
# three masses read as one continuous soft character instead of separate
# floating balls. Object origin stays at the torso center for easy posing.
def build_torso(collection, root, white_material):
    torso = make_ellipsoid_object(
        collection,
        TORSO_NAME,
        TORSO_CENTER,
        TORSO_RADII,
        white_material,
        segments=TORSO_SEGMENTS,
        rings=TORSO_RINGS,
    )
    torso.parent = root
    return torso
