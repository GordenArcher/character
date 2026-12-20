from mascot.shared.geometry.ellipsoid import make_ellipsoid_object

# Round side ears sit mostly behind the head silhouette, overlapping the head
# by roughly half their width so no seam opens at the join. Slightly flattened
# in X, they read as soft discs rather than spheres. Names use viewer-left and
# viewer-right so Ear_L matches the larger near ear in the 3/4 reference view.
EAR_NAMES = ("Ear_L", "Ear_R")
EAR_CENTER_X = 0.735
EAR_CENTER_Y = -0.01
EAR_CENTER_Z = 1.58
EAR_RADII = (0.145, 0.175, 0.190)
EAR_SEGMENTS = 32
EAR_RINGS = 20


# Ears are separate meshes under Head rather than welded geometry. They use the
# same white material as the head, so the overlap disappears visually while
# keeping the ear pivot independent for posing. The shared inverse cancels
# Head's transform at creation time and lets the ears follow it afterwards.
def build_ears(collection, head, head_inverse, white_material):
    ears = []
    for name, side in zip(EAR_NAMES, (-1.0, 1.0)):
        ear = make_ellipsoid_object(
            collection,
            name,
            (side * EAR_CENTER_X, EAR_CENTER_Y, EAR_CENTER_Z),
            EAR_RADII,
            white_material,
            segments=EAR_SEGMENTS,
            rings=EAR_RINGS,
        )
        ear.parent = head
        ear.matrix_parent_inverse = head_inverse
        ears.append(ear)
    return ears
