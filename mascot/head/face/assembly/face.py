import bpy
from mathutils import Vector

from mascot.head.face.keys.eyes.blink import build_blink_coords
from mascot.head.face.keys.eyes.squint import build_squint_coords
from mascot.head.face.keys.mouth.open import build_mouth_open_coords
from mascot.head.face.keys.mouth.smile import build_smile_coords
from mascot.head.face.keys.shared.key_writer import add_shape_key
from mascot.head.face.layout.dimensions import (
    EYE_CENTER_Y,
    EYE_CENTER_Z,
    EYE_DEPTH_RADIUS,
    EYE_MATERIAL_SLOT,
    EYE_OFFSET_X,
    EYE_RADIUS,
    EYE_RINGS,
    EYE_SEGMENTS,
)
from mascot.head.face.mouth.strip import append_mouth
from mascot.shared.geometry.ellipsoid import append_uv_ellipsoid
from mascot.shared.naming.identity import DATA_PREFIX


# Blender shape keys live on mesh data, so one Face object with separate eye and
# mouth material slots is the only layout where a single key set drives both
# regions. Eye vertex ranges are recorded before the mouth is appended because
# key builders address vertices by index. The mesh is authored in world space
# on the front (-Y) of the head ellipsoid, then parented to Head with the
# shared inverse so it stays glued during later head posing.
def build_face(collection, head, head_inverse, eye_material, mouth_material):
    vertices = []
    faces = []
    materials = []
    eye_ranges = []
    eye_radii = (EYE_RADIUS, EYE_DEPTH_RADIUS, EYE_RADIUS)

    for eye_x in (-EYE_OFFSET_X, EYE_OFFSET_X):
        start = len(vertices)
        append_uv_ellipsoid(
            vertices,
            faces,
            materials,
            (eye_x, EYE_CENTER_Y, EYE_CENTER_Z),
            eye_radii,
            EYE_SEGMENTS,
            EYE_RINGS,
            EYE_MATERIAL_SLOT,
        )
        eye_ranges.append((start, len(vertices), eye_x))

    mouth_entries = []
    append_mouth(vertices, faces, materials, mouth_entries)

    mesh = bpy.data.meshes.new(DATA_PREFIX + "FaceMesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(eye_material)
    mesh.materials.append(mouth_material)
    for polygon, material_slot in zip(mesh.polygons, materials):
        polygon.material_index = material_slot
        polygon.use_smooth = True
    mesh.update()

    face_obj = bpy.data.objects.new("Face", mesh)
    collection.objects.link(face_obj)
    face_obj.parent = head
    face_obj.matrix_parent_inverse = head_inverse

    basis_coords = [Vector(co) for co in vertices]
    face_obj.shape_key_add(name="Basis", from_mix=False)

    # Key order preserves the existing contract: Blink, MouthOpen, Smile,
    # Squint. Each builder returns only the vertices it changes, and
    # add_shape_key fills the rest from Basis.
    add_shape_key(
        face_obj,
        "Blink",
        basis_coords,
        build_blink_coords(basis_coords, eye_ranges),
    )
    add_shape_key(
        face_obj,
        "MouthOpen",
        basis_coords,
        build_mouth_open_coords(basis_coords, mouth_entries),
    )
    add_shape_key(
        face_obj,
        "Smile",
        basis_coords,
        build_smile_coords(basis_coords, mouth_entries),
    )
    add_shape_key(
        face_obj,
        "Squint",
        basis_coords,
        build_squint_coords(basis_coords, eye_ranges),
    )

    # Leave Basis active after generation so the first Render Preview or
    # expression edit starts from the neutral face, not from the last key.
    face_obj.active_shape_key_index = 0
    return face_obj
