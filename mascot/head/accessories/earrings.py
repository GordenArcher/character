import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX
from mascot.shared.palette.finish import EARRING_ROUGHNESS
from mascot.shared.palette.swatches import COLOR_EARRING_CZ, COLOR_EARRING_SILVER

EARRING_NAMES = ("Earring_L", "Earring_R")
EARRING_MATERIAL_NAME = "Mat_Earring_Silver"
EARRING_CZ_MATERIAL_NAME = "Mat_Earring_CZ"

# The source head cage is uniformly scaled to twice its original size, so a
# 12 mm mesh stud represents the 6 mm square CZ in the reference product.
# Its front faces -Y, matching the portrait camera and the modeled ear lobes.
EARRING_CENTER_X = 0.158
EARRING_CENTER_Y = -0.024
EARRING_CENTER_Z = 0.417
EARRING_STUD_HALF_WIDTH = 0.006
EARRING_TABLE_HALF_WIDTH = 0.0028
EARRING_CULET_HALF_WIDTH = 0.0015
EARRING_TABLE_Y = -0.006
EARRING_GIRDLE_Y = -0.0035
EARRING_BACK_Y = 0.0015
EARRING_PRONG_OFFSET = 0.0054
EARRING_PRONG_HALF_SIZE = 0.0007
EARRING_PRONG_HALF_DEPTH = 0.0014


# Silver prongs and a clear, lightly coated stone keep the stud close to the
# reference instead of turning it into another large decorative hoop.
def make_earring_material():
    material = bpy.data.materials.new(DATA_PREFIX + EARRING_MATERIAL_NAME)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_to_linear_rgba(COLOR_EARRING_SILVER)
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = EARRING_ROUGHNESS
    bsdf.inputs["Specular IOR Level"].default_value = 0.5
    return material


# The bright neutral stone stays readable at portrait scale without relying on
# transparency, which can disappear in Eevee and solid-mode previews.
def make_earring_cz_material():
    material = bpy.data.materials.new(DATA_PREFIX + EARRING_CZ_MATERIAL_NAME)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_to_linear_rgba(COLOR_EARRING_CZ)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.10
    bsdf.inputs["Coat Weight"].default_value = 0.35
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    return material


# Square-cut CZ faces are built as three nested square rings. The flat table,
# crown and pavilion facets give the small stone real shape without a texture
# map or a high-polygon gem primitive.
def _append_cz(vertices, faces, material_indices):
    rings = (
        (EARRING_TABLE_Y, EARRING_TABLE_HALF_WIDTH),
        (EARRING_GIRDLE_Y, EARRING_STUD_HALF_WIDTH),
        (EARRING_BACK_Y, EARRING_CULET_HALF_WIDTH),
    )
    for y, half_width in rings:
        vertices.extend(
            (
                (-half_width, y, -half_width),
                (half_width, y, -half_width),
                (half_width, y, half_width),
                (-half_width, y, half_width),
            )
        )

    faces.append((0, 1, 2, 3))
    material_indices.append(1)
    for ring_index in range(2):
        front_start = ring_index * 4
        back_start = front_start + 4
        for corner in range(4):
            next_corner = (corner + 1) % 4
            faces.append(
                (
                    front_start + corner,
                    back_start + corner,
                    back_start + next_corner,
                    front_start + next_corner,
                )
            )
            material_indices.append(1)
    faces.append((10, 9, 8, 11))
    material_indices.append(1)


# A compact square block acts as each corner claw. Appending these to the same
# mesh keeps every stud as one inspectable object with silver and CZ material
# slots, rather than a collection of tiny scene objects.
def _append_prong(vertices, faces, material_indices, center_x, center_z):
    half_size = EARRING_PRONG_HALF_SIZE
    half_depth = EARRING_PRONG_HALF_DEPTH
    center_y = EARRING_TABLE_Y - half_depth
    base = len(vertices)
    for x_sign, y_sign, z_sign in (
        (-1, -1, -1),
        (1, -1, -1),
        (1, -1, 1),
        (-1, -1, 1),
        (-1, 1, -1),
        (1, 1, -1),
        (1, 1, 1),
        (-1, 1, 1),
    ):
        vertices.append(
            (
                center_x + x_sign * half_size,
                center_y + y_sign * half_depth,
                center_z + z_sign * half_size,
            )
        )
    faces.extend(
        (
            (base + 0, base + 3, base + 2, base + 1),
            (base + 4, base + 5, base + 6, base + 7),
            (base + 0, base + 1, base + 5, base + 4),
            (base + 1, base + 2, base + 6, base + 5),
            (base + 2, base + 3, base + 7, base + 6),
            (base + 3, base + 0, base + 4, base + 7),
        )
    )
    material_indices.extend((0, 0, 0, 0, 0, 0))


# One square CZ mesh is mirrored to both lobes. Silver corner claws catch light
# around the stone, while the small overall footprint leaves the ears visible
# beside the fuller hair silhouette.
def build_earrings(collection, root):
    silver = make_earring_material()
    cz = make_earring_cz_material()
    earrings = []
    for name, side in zip(EARRING_NAMES, (-1.0, 1.0)):
        vertices = []
        faces = []
        material_indices = []
        _append_cz(vertices, faces, material_indices)
        for x_sign in (-1.0, 1.0):
            for z_sign in (-1.0, 1.0):
                _append_prong(
                    vertices,
                    faces,
                    material_indices,
                    x_sign * EARRING_PRONG_OFFSET,
                    z_sign * EARRING_PRONG_OFFSET,
                )

        mesh = bpy.data.meshes.new(DATA_PREFIX + name + "Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.materials.append(silver)
        mesh.materials.append(cz)
        for polygon, material_index in zip(mesh.polygons, material_indices):
            polygon.material_index = material_index
        mesh.update()

        earring = bpy.data.objects.new(name, mesh)
        collection.objects.link(earring)
        earring.location = (
            side * EARRING_CENTER_X,
            EARRING_CENTER_Y,
            EARRING_CENTER_Z,
        )
        earring.parent = root
        earrings.append(earring)
    return earrings
