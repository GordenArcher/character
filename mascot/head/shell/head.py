from mascot.head.layout.proportions import (
    HEAD_CENTER,
    HEAD_NAME,
    HEAD_RADII,
    HEAD_RINGS,
    HEAD_SEGMENTS,
)
from mascot.shared.geometry.ellipsoid import make_ellipsoid_object


# The head is a plain ellipsoid mesh parented to PetRoot. Face, ears and
# antenna hang under this object, so moving or rotating Head carries every
# facial feature together. Object origin is the head center, which makes that
# pivot natural for tilting the head later.
def build_head(collection, root, white_material):
    head = make_ellipsoid_object(
        collection,
        HEAD_NAME,
        HEAD_CENTER,
        HEAD_RADII,
        white_material,
        segments=HEAD_SEGMENTS,
        rings=HEAD_RINGS,
    )
    head.parent = root
    return head
