from math import exp

# Coordinates below match the normalized base head cage embedded in
# mascot/shared/assets/head_mesh_data.py: face front is -Y, crown is z=0.742,
# eyes sit near z=0.5146, lips near z=0.379 and the bust cuts off at z=0.
# The CC0 cage already has real eye sockets, nose structure and lip volume.
# MaeFemi's lower face needs more cheek and jaw width than the neutral cage
# provides; the symmetric falloff below rounds both sides without moving the
# centerline or pinching the chin.
LIP_X = 0.052
LIP_H = 0.029
LIP_CZ = 0.379
LIP_CORNER_LIFT = 0.004
LIP_FRONT_GATE_START = -0.10
LIP_FRONT_GATE_END = -0.17

JAW_START_Z = 0.46
JAW_END_Z = 0.27
JAW_WIDTH_GAIN = 0.12
CENTERLINE_TOLERANCE = 0.002
SYMMETRY_PAIR_TOLERANCE = 0.005
NOSE_X_SIGMA = 0.030
NOSE_Z_CENTER = 0.44
NOSE_Z_SIGMA = 0.036
NOSE_NARROW = 0.12
NOSE_RETRACT = 0.008
LIP_PLUMB_FORWARD = 0.0045
LIP_PLUMB_OUTWARD = 0.18


# Shared smoothstep for pure-Python vertex shaping and hair placement. Node
# materials use Blender's Map Range SMOOTHSTEP; this mirrors the same curve.
def smoothstep(edge0, edge1, value):
    t = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


# Analytic lip mask used before the shader exists. It keeps lip plumping and
# the painted lip color on the same soft superellipse, and the front gate stops
# it from touching the back of the head where X/Z projections overlap.
def lip_mask(x, y, z):
    if y > LIP_FRONT_GATE_START:
        return 0.0
    normalized_x = abs(x) / LIP_X
    if normalized_x >= 1.0:
        return 0.0
    center_z = LIP_CZ + LIP_CORNER_LIFT * normalized_x * normalized_x
    value = 1.0 - (
        normalized_x**2.4 + (abs(z - center_z) / LIP_H) ** 2.2
    ) ** (1.0 / 2.2)
    if value <= 0.0:
        return 0.0
    front = smoothstep(LIP_FRONT_GATE_END, LIP_FRONT_GATE_START, y)
    return smoothstep(0.0, 0.16, value) * (1.0 - front)


# The CC0 cage is mostly bilateral but keeps a few extra vertices along one
# side of the center seam. Averaging close mirrored pairs and snapping those
# seam points to X=0 removes the visible half-chin mismatch without rebuilding
# the source topology or shifting facial landmarks.
def _symmetrize_vertices(vertices):
    shaped = list(vertices)
    positive = [index for index, point in enumerate(shaped) if point[0] > CENTERLINE_TOLERANCE]
    negative = [index for index, point in enumerate(shaped) if point[0] < -CENTERLINE_TOLERANCE]
    centerline = [
        index for index, point in enumerate(shaped) if abs(point[0]) <= CENTERLINE_TOLERANCE
    ]

    nearest_negative = {}
    for positive_index in positive:
        x, y, z = shaped[positive_index]
        nearest_negative[positive_index] = min(
            negative,
            key=lambda index: (
                (-x - shaped[index][0]) ** 2
                + (y - shaped[index][1]) ** 2
                + (z - shaped[index][2]) ** 2
            ),
        )

    nearest_positive = {}
    for negative_index in negative:
        x, y, z = shaped[negative_index]
        nearest_positive[negative_index] = min(
            positive,
            key=lambda index: (
                (-x - shaped[index][0]) ** 2
                + (y - shaped[index][1]) ** 2
                + (z - shaped[index][2]) ** 2
            ),
        )

    paired_positive = set()
    paired_negative = set()
    for positive_index, negative_index in nearest_negative.items():
        if nearest_positive[negative_index] != positive_index:
            continue
        positive_point = shaped[positive_index]
        negative_point = shaped[negative_index]
        if (
            (positive_point[0] + negative_point[0]) ** 2
            + (positive_point[1] - negative_point[1]) ** 2
            + (positive_point[2] - negative_point[2]) ** 2
        ) > SYMMETRY_PAIR_TOLERANCE**2:
            continue

        half_width = (positive_point[0] - negative_point[0]) * 0.5
        center_y = (positive_point[1] + negative_point[1]) * 0.5
        center_z = (positive_point[2] + negative_point[2]) * 0.5
        shaped[positive_index] = (half_width, center_y, center_z)
        shaped[negative_index] = (-half_width, center_y, center_z)
        paired_positive.add(positive_index)
        paired_negative.add(negative_index)

    unmatched_positive = [index for index in positive if index not in paired_positive]
    unmatched_negative = [index for index in negative if index not in paired_negative]
    candidates = []
    for positive_index in unmatched_positive:
        x, y, z = shaped[positive_index]
        for negative_index in unmatched_negative:
            opposite_x, opposite_y, opposite_z = shaped[negative_index]
            distance_squared = (
                (x + opposite_x) ** 2
                + (y - opposite_y) ** 2
                + (z - opposite_z) ** 2
            )
            if distance_squared <= SYMMETRY_PAIR_TOLERANCE**2:
                candidates.append((distance_squared, positive_index, negative_index))

    for _distance_squared, positive_index, negative_index in sorted(candidates):
        if positive_index in paired_positive or negative_index in paired_negative:
            continue
        positive_point = shaped[positive_index]
        negative_point = shaped[negative_index]
        half_width = (positive_point[0] - negative_point[0]) * 0.5
        center_y = (positive_point[1] + negative_point[1]) * 0.5
        center_z = (positive_point[2] + negative_point[2]) * 0.5
        shaped[positive_index] = (half_width, center_y, center_z)
        shaped[negative_index] = (-half_width, center_y, center_z)
        paired_positive.add(positive_index)
        paired_negative.add(negative_index)

    for index in centerline:
        _, y, z = shaped[index]
        shaped[index] = (0.0, y, z)
    return shaped


# Deforms the neutral CC0 cage into MaeFemi's face. Every move is weighted by
# smooth Gaussian or smoothstep falloffs so neighboring regions blend without
# pinching. The final mirror pass removes source-cage asymmetry that otherwise
# makes the two sides of the chin read as different shapes.
def feminize_vertices(vertices):
    shaped = []
    for x, y, z in vertices:
        jaw_weight = smoothstep(JAW_START_Z, JAW_END_Z, z) if z < JAW_START_Z else 0.0
        x *= 1.0 + JAW_WIDTH_GAIN * jaw_weight

        front_weight = smoothstep(-0.14, -0.20, y)
        nose_weight = (
            exp(-((x / NOSE_X_SIGMA) ** 2))
            * exp(-(((z - NOSE_Z_CENTER) / NOSE_Z_SIGMA) ** 2))
            * front_weight
        )
        x *= 1.0 - NOSE_NARROW * nose_weight
        y += NOSE_RETRACT * nose_weight

        lip_weight = lip_mask(x, y, z)
        if lip_weight > 0.0:
            y -= LIP_PLUMB_FORWARD * lip_weight
            z += LIP_PLUMB_OUTWARD * (z - LIP_CZ) * lip_weight

        shaped.append((x, y, z))
    return _symmetrize_vertices(shaped)
