from mascot.head.layout.proportions import HEAD_CENTER, head_surface_y

# Eyes sit on the front (-Y) of the head as slightly flattened orange-red
# ellipsoids. X and Z radii are equal so they project as circles from the front,
# while Y is thinner so they hug the curved head as glossy domes instead of
# looking like marbles stuck on. EYE_EMBED moves the center a little inside the
# solved head surface, leaving the front pole proud and hiding the back half.
EYE_OFFSET_X = 0.255
EYE_OFFSET_Z = 0.065
EYE_CENTER_Z = HEAD_CENTER[2] + EYE_OFFSET_Z
EYE_RADIUS = 0.105
EYE_DEPTH_RADIUS = 0.075
EYE_EMBED = 0.008
EYE_SEGMENTS = 32
EYE_RINGS = 18
EYE_CENTER_Y = head_surface_y(EYE_OFFSET_X, EYE_CENTER_Z) + EYE_EMBED

# Mouth is a curved strip on the same front face plane. Its center Y comes from
# the solved head surface minus a small gap; corners recede toward the head by
# MOUTH_EDGE_RECESSION because a sphere's front face curves away at larger X.
# Without that recession the corners would float visibly in front of the head
# in a 3/4 camera view, especially when smile widens them.
MOUTH_CENTER_Z = HEAD_CENTER[2] - 0.120
MOUTH_SURFACE_GAP = 0.010
MOUTH_Y = head_surface_y(0.0, MOUTH_CENTER_Z) - MOUTH_SURFACE_GAP
MOUTH_EDGE_RECESSION = 0.020
MOUTH_HALF_WIDTH = 0.180
MOUTH_HALF_HEIGHT = 0.024
MOUTH_BASE_LIFT = 0.030
MOUTH_TAPER_POWER = 0.60
MOUTH_SEGMENTS = 18

# Slot order is part of the Face mesh contract: build_face appends materials in
# this same order and every appended face records its slot alongside indices.
EYE_MATERIAL_SLOT = 0
MOUTH_MATERIAL_SLOT = 1
