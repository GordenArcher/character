from math import sqrt

# The mascot's silhouette is mostly head: a wide flattened ellipsoid that rests
# directly on the torso with no neck. The camera-facing surface is the -Y pole,
# and the helper below lets face placement stay glued to this ellipsoid when
# head radii are retuned. Rings and segments are generous because the head
# outline is the largest smooth curve in the icon.
HEAD_NAME = "Head"
HEAD_CENTER = (0.0, 0.0, 1.57)
HEAD_RADII = (0.72, 0.56, 0.52)
HEAD_SEGMENTS = 48
HEAD_RINGS = 28


# Solve the front half of the head ellipsoid for Y at a given X and Z. Face
# parts sit on or slightly inside this surface instead of using guessed Y
# offsets, so changing HEAD_RADII keeps eyes and mouth attached. Clamping the
# radicand keeps points just outside the silhouette from producing a math
# domain error while tuning; those points return the center plane.
def head_surface_y(x, z):
    normalized_x = x / HEAD_RADII[0]
    normalized_z = (z - HEAD_CENTER[2]) / HEAD_RADII[2]
    radicand = max(0.0, 1.0 - normalized_x * normalized_x - normalized_z * normalized_z)
    return HEAD_CENTER[1] - HEAD_RADII[1] * sqrt(radicand)
