from mascot.shared.geometry.ellipsoid import make_ellipsoid_object
from mascot.shared.geometry.tube import bake_bezier_tube

# Antenna follows the current mascot reference: a dark stem from the crown that
# rises, leans toward viewer-left, and ends in a white ball. The root starts
# inside the head top so the tube emerges cleanly instead of balancing on the
# surface. Radius multipliers taper the stem slightly into the ball and round
# the root, while fill caps close both ends of the tube mesh.
ANTENNA_NAME = "Antenna"
ANTENNA_BALL_NAME = "Antenna_Ball"
ANTENNA_POINTS = (
    (0.03, 0.00, 2.00, 0.95),
    (0.06, -0.01, 2.20, 1.00),
    (-0.05, -0.02, 2.41, 1.00),
    (-0.26, -0.03, 2.50, 0.94),
)
ANTENNA_BEVEL_DEPTH = 0.036
ANTENNA_BALL_CENTER = (-0.36, -0.03, 2.49)
ANTENNA_BALL_RADII = (0.115, 0.115, 0.115)
ANTENNA_BALL_SEGMENTS = 32
ANTENNA_BALL_RINGS = 20


# Both pieces parent to Head so tilting the head keeps antenna attached. The
# curve bakes to a mesh at the origin, so the shared head_inverse keeps its
# world-space control points exact after parenting; the ball is a centered
# ellipsoid whose own origin is its pivot.
def build_antenna(collection, head, head_inverse, ink_material, white_material):
    stem = bake_bezier_tube(
        collection,
        ANTENNA_NAME,
        ANTENNA_POINTS,
        ANTENNA_BEVEL_DEPTH,
        ink_material,
    )
    stem.parent = head
    stem.matrix_parent_inverse = head_inverse

    ball = make_ellipsoid_object(
        collection,
        ANTENNA_BALL_NAME,
        ANTENNA_BALL_CENTER,
        ANTENNA_BALL_RADII,
        white_material,
        segments=ANTENNA_BALL_SEGMENTS,
        rings=ANTENNA_BALL_RINGS,
    )
    ball.parent = head
    ball.matrix_parent_inverse = head_inverse
    return stem, ball
