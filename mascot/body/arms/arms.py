from mascot.body.layout.proportions import (
    ARM_BASE_RADIUS,
    ARM_NAMES,
    ARM_POINTS_RIGHT,
    HAND_CENTER_RIGHT,
    HAND_NAMES,
    HAND_RADII,
    HAND_RINGS,
    HAND_SEGMENTS,
)
from mascot.shared.geometry.ellipsoid import make_ellipsoid_object
from mascot.shared.geometry.tube import bake_bezier_tube


# Arms are baked Bezier tubes rather than skinned cylinders because the sketch
# shows one soft bend from shoulder to hand with no elbow crease. Each tube ends
# inside a round hand ellipsoid, which hides the flat fill cap and keeps the
# mitten-like silhouette. The right side is authored in +X; the left mirrors X
# while keeping Y and Z so both hands fall forward equally. All four objects
# parent to PetRoot, whose identity origin matches the tube mesh space.
def build_arms(collection, root, white_material):
    arms = []
    for name, hand_name, side in zip(
        ARM_NAMES, HAND_NAMES, (-1.0, 1.0)
    ):
        points = tuple(
            (side * x, y, z, radius_factor)
            for x, y, z, radius_factor in ARM_POINTS_RIGHT
        )
        arm = bake_bezier_tube(
            collection,
            name,
            points,
            ARM_BASE_RADIUS,
            white_material,
        )
        arm.parent = root
        arms.append(arm)

        hand = make_ellipsoid_object(
            collection,
            hand_name,
            (side * HAND_CENTER_RIGHT[0], HAND_CENTER_RIGHT[1], HAND_CENTER_RIGHT[2]),
            HAND_RADII,
            white_material,
            segments=HAND_SEGMENTS,
            rings=HAND_RINGS,
        )
        hand.parent = root
        arms.append(hand)
    return arms
