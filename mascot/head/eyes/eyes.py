from math import cos, pi, sin, sqrt

import bpy

from mascot.shared.naming.identity import DATA_PREFIX

# Eye landmarks are measured from the normalized base head cage; facial
# coordinates use final portrait units. Eyeballs sit inside the modeled lids,
# slightly smaller than the socket so the eyelids overlap the sclera edge.
EYE_X = 0.0645
EYE_Y = -0.15954
EYE_Z = 0.51459
EYE_RADIUS = 0.024
IRIS_RADIUS = 0.0132
IRIS_RINGS = 6
IRIS_SEGMENTS = 32
IRIS_STANDOFF = 0.0008
GLINT_OFFSET = (-0.0045, 0.0, 0.0050)
GLINT_CENTER_Y = -0.1862
GLINT_RADII = (0.0024, 0.0012, 0.0030)

SPHERE_SEGMENTS = 32
SPHERE_RINGS = 20
GLINT_SEGMENTS = 16
GLINT_RINGS = 10


# Builds a UV sphere with radii in X/Y/Z. Eyes use equal radii for round
# eyeballs; glints use a flattened ellipsoid. Generating topology directly keeps
# the script independent of bpy.ops and gives a clean, predictable vertex order.
def _sphere_mesh(name, radii, segments, rings):
    vertices = [(0.0, 0.0, radii[2])]
    for ring in range(1, rings):
        theta = pi * ring / rings
        for segment in range(segments):
            phi = 2.0 * pi * segment / segments
            vertices.append(
                (
                    radii[0] * sin(theta) * cos(phi),
                    radii[1] * sin(theta) * sin(phi),
                    radii[2] * cos(theta),
                )
            )
    vertices.append((0.0, 0.0, -radii[2]))
    bottom_pole = len(vertices) - 1

    def index(ring, segment):
        return 1 + (ring - 1) * segments + segment % segments

    faces = []
    for segment in range(segments):
        faces.append((0, index(1, segment), index(1, segment + 1)))
    for ring in range(1, rings - 1):
        for segment in range(segments):
            faces.append(
                (
                    index(ring, segment),
                    index(ring + 1, segment),
                    index(ring + 1, segment + 1),
                    index(ring, segment + 1),
                )
            )
    for segment in range(segments):
        faces.append(
            (index(rings - 1, segment), bottom_pole, index(rings - 1, segment + 1))
        )

    mesh = bpy.data.meshes.new(DATA_PREFIX + name + "Mesh")
    mesh.from_pydata(vertices, [], faces)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()
    return mesh


# The iris is a curved cap over the front of the sclera, not a flat disc. Each
# ring is placed on a sphere slightly larger than the eyeball, with
# IRIS_STANDOFF lifting it forward of the white so there is no z-fighting and
# the blue gradient follows the eye curvature. Local origin sits at the cap
# apex; Generated X/Z normalized over the mesh then drives the radial ramp.
def _iris_cap_mesh(name, material):
    def surface_y(radius):
        return EYE_Y - sqrt(max(1e-9, EYE_RADIUS * EYE_RADIUS - radius * radius)) - IRIS_STANDOFF

    apex_y = surface_y(0.0)
    vertices = [(0.0, 0.0, 0.0)]
    for ring in range(1, IRIS_RINGS + 1):
        radius = IRIS_RADIUS * ring / IRIS_RINGS
        for segment in range(IRIS_SEGMENTS):
            angle = 2.0 * pi * segment / IRIS_SEGMENTS
            vertices.append(
                (
                    radius * cos(angle),
                    surface_y(radius) - apex_y,
                    radius * sin(angle),
                )
            )

    def index(ring, segment):
        return 1 + (ring - 1) * IRIS_SEGMENTS + segment % IRIS_SEGMENTS

    faces = []
    for segment in range(IRIS_SEGMENTS):
        faces.append((0, index(1, segment), index(1, segment + 1)))
    for ring in range(1, IRIS_RINGS):
        for segment in range(IRIS_SEGMENTS):
            faces.append(
                (
                    index(ring, segment),
                    index(ring + 1, segment),
                    index(ring + 1, segment + 1),
                    index(ring, segment + 1),
                )
            )

    mesh = bpy.data.meshes.new(DATA_PREFIX + name + "Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()
    return mesh, apex_y


# Builds three layers per eye: warm white eyeball, curved blue iris cap and a
# small white glint. Side 'L' is viewer-right (+X) and 'R' is viewer-left (-X)
# in the rendered portrait. Everything parents directly to MaeFemi because the
# bust has no separate head pivot to carry them.
def build_eyes(collection, root, sclera_material, iris_material, glint_material):
    created = []
    for side_sign, side in ((1.0, "L"), (-1.0, "R")):
        eye_x = side_sign * EYE_X
        center = (eye_x, EYE_Y, EYE_Z)

        sclera_mesh = _sphere_mesh(
            "EyeWhite_" + side,
            (EYE_RADIUS, EYE_RADIUS, EYE_RADIUS),
            SPHERE_SEGMENTS,
            SPHERE_RINGS,
        )
        sclera_mesh.materials.append(sclera_material)
        sclera = bpy.data.objects.new("EyeWhite_" + side, sclera_mesh)
        collection.objects.link(sclera)
        sclera.location = center
        sclera.parent = root
        created.append(sclera)

        iris_mesh, apex_y = _iris_cap_mesh("Iris_" + side, iris_material)
        iris = bpy.data.objects.new("Iris_" + side, iris_mesh)
        collection.objects.link(iris)
        iris.location = (eye_x, apex_y, EYE_Z)
        iris.parent = root
        created.append(iris)

        glint_mesh = _sphere_mesh(
            "Glint_" + side, GLINT_RADII, GLINT_SEGMENTS, GLINT_RINGS
        )
        glint_mesh.materials.append(glint_material)
        glint = bpy.data.objects.new("Glint_" + side, glint_mesh)
        collection.objects.link(glint)
        glint.location = (
            eye_x + GLINT_OFFSET[0],
            GLINT_CENTER_Y,
            EYE_Z + GLINT_OFFSET[2],
        )
        glint.parent = root
        created.append(glint)
    return created
