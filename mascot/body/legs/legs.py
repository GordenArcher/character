from mascot.body.layout.proportions import (
    LEG_CENTER_X,
    LEG_CENTER_Y,
    LEG_CENTER_Z,
    LEG_NAMES,
    LEG_RADII,
    LEG_RINGS,
    LEG_SEGMENTS,
)
from mascot.shared.geometry.ellipsoid import make_ellipsoid_object


# Legs are deliberately just two squashed ellipsoids under the torso. Anything
# more articulated would fight the simple sketch silhouette, where the feet
# read as short rounded stubs poking out from the body. Viewer-left is -X so
# Leg_L sits under the same side as Ear_L and Arm_L.
def build_legs(collection, root, white_material):
    legs = []
    for name, side in zip(LEG_NAMES, (-1.0, 1.0)):
        leg = make_ellipsoid_object(
            collection,
            name,
            (side * LEG_CENTER_X, LEG_CENTER_Y, LEG_CENTER_Z),
            LEG_RADII,
            white_material,
            segments=LEG_SEGMENTS,
            rings=LEG_RINGS,
        )
        leg.parent = root
        legs.append(leg)
    return legs
