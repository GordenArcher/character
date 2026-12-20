from math import cos, pi, sin

import bpy

from mascot.shared.naming.identity import DATA_PREFIX


# Hand-built ellipsoid topology instead of bpy.ops primitives. Face needs to
# append two eye ellipsoids into one mesh and address their vertex ranges by
# index for shape keys, so the same append function feeds both the combined
# Face mesh and standalone rounded parts such as the head, torso and feet.
def append_uv_ellipsoid(
    vertices, faces, material_slots, center, radii, segments, rings, material_slot=0
):
    cx, cy, cz = center
    rx, ry, rz = radii
    base_index = len(vertices)

    vertices.append((cx, cy, cz + rz))
    for ring in range(1, rings):
        theta = pi * ring / rings
        ring_scale = sin(theta)
        ring_z = rz * cos(theta)
        for segment in range(segments):
            phi = 2.0 * pi * segment / segments
            vertices.append(
                (
                    cx + rx * ring_scale * cos(phi),
                    cy + ry * ring_scale * sin(phi),
                    cz + ring_z,
                )
            )
    bottom_pole = len(vertices)
    vertices.append((cx, cy, cz - rz))

    def ring_index(ring, segment):
        return base_index + 1 + (ring - 1) * segments + segment % segments

    # Winding stays fixed around the +Z pole, the quad bands, and the -Z pole
    # so all normals point outward. Flipping any one band would make that ring
    # shade dark and catch highlights on the wrong side.
    for segment in range(segments):
        faces.append(
            (base_index, ring_index(1, segment), ring_index(1, segment + 1))
        )
        material_slots.append(material_slot)

    for ring in range(1, rings - 1):
        for segment in range(segments):
            faces.append(
                (
                    ring_index(ring, segment),
                    ring_index(ring + 1, segment),
                    ring_index(ring + 1, segment + 1),
                    ring_index(ring, segment + 1),
                )
            )
            material_slots.append(material_slot)

    for segment in range(segments):
        faces.append(
            (
                ring_index(rings - 1, segment),
                bottom_pole,
                ring_index(rings - 1, segment + 1),
            )
        )
        material_slots.append(material_slot)


# Standalone ellipsoid builder. Geometry is centered on the object origin and
# placed with obj.location instead of baked world coordinates, so the object
# origin sits at the natural pivot of each rounded part (ear, foot, ball) when
# someone poses it later. Callers set parenting after creation.
def make_ellipsoid_object(
    collection,
    name,
    center,
    radii,
    material,
    segments=32,
    rings=20,
):
    vertices = []
    faces = []
    material_slots = []
    append_uv_ellipsoid(
        vertices, faces, material_slots, (0.0, 0.0, 0.0), radii, segments, rings, 0
    )

    mesh = bpy.data.meshes.new(DATA_PREFIX + name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = center
    return obj
