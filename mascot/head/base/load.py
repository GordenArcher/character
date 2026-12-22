import base64
import json
import zlib

import bpy

from mascot.head.base.shaping import feminize_vertices
from mascot.shared.assets.head_mesh_data import HEAD_MESH_B85
from mascot.shared.naming.identity import DATA_PREFIX

HEAD_NAME = "Head"
SUBDIVISION_LEVELS = 2


# The CC0 source cage is stored as zlib-compressed JSON inside a base85 string
# so the generated bundle stays a single pasteable Blender script. Decoding here
# rebuilds the same 3,242-vertex quad cage without needing an external asset
# library or file path. Shaping runs before mesh creation so Subdivision
# Surface smooths the edited cage directly.
def decode_head_cage():
    encoded = "".join(HEAD_MESH_B85.split()).encode("ascii")
    payload = zlib.decompress(base64.b85decode(encoded)).decode("utf-8")
    data = json.loads(payload)
    return data["v"], data["f"]


# Head object origin sits at the world origin, matching the normalized bounds
# of the embedded cage (bust bottom z=0, crown z=0.742). A render-level and
# viewport-level Subdivision Surface modifier smooths the base loops; the cage
# itself stays compact and editable. Material assignment happens here so all
# callers get a render-ready Head.
def build_head(collection, root, skin_material):
    vertices, faces = decode_head_cage()
    shaped = feminize_vertices(vertices)

    mesh = bpy.data.meshes.new(DATA_PREFIX + "HeadMesh")
    mesh.from_pydata(shaped, [], faces)
    mesh.materials.append(skin_material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()

    head = bpy.data.objects.new(HEAD_NAME, mesh)
    collection.objects.link(head)
    head.parent = root
    subdivision = head.modifiers.new("Subdivision", "SUBSURF")
    subdivision.levels = SUBDIVISION_LEVELS
    subdivision.render_levels = SUBDIVISION_LEVELS
    return head
