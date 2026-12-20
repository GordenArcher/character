from mascot.head.face.layout.dimensions import (
    MOUTH_BASE_LIFT,
    MOUTH_CENTER_Z,
    MOUTH_EDGE_RECESSION,
    MOUTH_HALF_HEIGHT,
    MOUTH_HALF_WIDTH,
    MOUTH_MATERIAL_SLOT,
    MOUTH_SEGMENTS,
    MOUTH_TAPER_POWER,
    MOUTH_Y,
)


# u runs -1 to 1 left to right; v runs 0 at the upper lip to 1 at the lower lip.
# Thickness tapers to zero at both corners so each corner is one shared tip
# vertex rather than a split seam. MouthOpen and Smile both pull those corners,
# so a shared vertex keeps the outline closed under deformation. Corners also
# recede in Y toward the curved head using MOUTH_EDGE_RECESSION, which keeps a
# widened smile hugging the face instead of floating in front of it.
def mouth_point(u, v):
    taper = max(0.0, 1.0 - u * u) ** MOUTH_TAPER_POWER
    half_thickness = MOUTH_HALF_HEIGHT * taper
    x = u * MOUTH_HALF_WIDTH
    y = MOUTH_Y + MOUTH_EDGE_RECESSION * u * u
    z = MOUTH_CENTER_Z + MOUTH_BASE_LIFT * u * u + (0.5 - v) * 2.0 * half_thickness
    return (x, y, z)


# Mouth faces are wound counter-clockwise when seen from the front (-Y), so
# normals point at the camera and smooth shading does not flip inside out. The
# helper records each vertex's (u, v) alongside its index, letting every shape
# key deform the mouth without re-deriving coordinates from world positions.
def append_mouth(vertices, faces, materials, mouth_entries):
    def add_vertex(u, v):
        index = len(vertices)
        vertices.append(mouth_point(u, v))
        mouth_entries.append((index, u, v))
        return index

    left_corner = add_vertex(-1.0, 0.5)
    columns = []
    for column in range(1, MOUTH_SEGMENTS):
        u = -1.0 + 2.0 * column / MOUTH_SEGMENTS
        # Rows are stored top, middle, bottom so each pair forms one quad strip.
        # Three rows give the open mouth a mid curve instead of two flat spans.
        columns.append([add_vertex(u, 0.0), add_vertex(u, 0.5), add_vertex(u, 1.0)])
    right_corner = add_vertex(1.0, 0.5)

    faces.append((left_corner, columns[0][2], columns[0][1]))
    materials.append(MOUTH_MATERIAL_SLOT)
    faces.append((left_corner, columns[0][1], columns[0][0]))
    materials.append(MOUTH_MATERIAL_SLOT)

    for column in range(len(columns) - 1):
        left = columns[column]
        right = columns[column + 1]
        faces.append((left[0], left[1], right[1], right[0]))
        materials.append(MOUTH_MATERIAL_SLOT)
        faces.append((left[1], left[2], right[2], right[1]))
        materials.append(MOUTH_MATERIAL_SLOT)

    last = columns[-1]
    faces.append((last[0], last[1], right_corner))
    materials.append(MOUTH_MATERIAL_SLOT)
    faces.append((last[1], last[2], right_corner))
    materials.append(MOUTH_MATERIAL_SLOT)
