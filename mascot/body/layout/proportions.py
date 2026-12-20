# Proportions follow the current mascot reference: the head is roughly twice as
# wide as the torso, the torso is a soft egg that overlaps the head with no
# neck, arms are thin rounded tubes hanging beside the belly, and short feet
# peek out under the body. Dimensions are world units with the feet at z=0 so
# PetRoot stays on the ground plane.
TORSO_NAME = "Body"
TORSO_CENTER = (0.0, 0.0, 0.74)
TORSO_RADII = (0.40, 0.30, 0.50)
TORSO_SEGMENTS = 48
TORSO_RINGS = 28

# The arm starts inside the shoulder (x=0.30) so the tube root is hidden in the
# torso, swings outward to clear the belly, then bends slightly forward into a
# rounded hand. Radius multipliers thin the shoulder and hand while keeping the
# forearm full, which avoids a sausage of constant width.
ARM_NAMES = ("Arm_L", "Arm_R")
HAND_NAMES = ("Hand_L", "Hand_R")
ARM_BASE_RADIUS = 0.080
ARM_POINTS_RIGHT = (
    (0.30, 0.00, 1.00, 0.82),
    (0.44, -0.02, 0.92, 1.00),
    (0.50, -0.04, 0.72, 0.94),
    (0.50, -0.06, 0.52, 0.96),
    (0.45, -0.10, 0.40, 0.72),
)

# A separate ellipsoid hand caps each tube. A flat end cap on a tapered tube
# looked like an open pipe from below; a hand ball matching the arm material
# hides the cap and gives the soft mitten silhouette from the sketch. The tube
# ends inside this ball, so only the rounded half shows.
HAND_CENTER_RIGHT = (0.45, -0.10, 0.385)
HAND_RADII = (0.084, 0.084, 0.090)
HAND_SEGMENTS = 24
HAND_RINGS = 16

# Feet are single squashed ellipsoids: the top half disappears into the torso,
# while the exposed lower half reads as a short leg plus rounded foot. Radii Z
# equals center Z so the soles sit exactly on z=0 without needing a ground
# clamp. Toes point slightly forward (-Y) like the sketch.
LEG_NAMES = ("Leg_L", "Leg_R")
LEG_CENTER_X = 0.185
LEG_CENTER_Y = -0.04
LEG_CENTER_Z = 0.185
LEG_RADII = (0.155, 0.220, 0.185)
LEG_SEGMENTS = 32
LEG_RINGS = 20
