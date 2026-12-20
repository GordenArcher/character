"""Headless contract check for the generated mascot icon.

Run with:
    blender -b --factory-startup --python mascot/checks/validate_scene.py

Checks use literal values from the reference and brief rather than importing
generator constants, so a refactor that drops the antenna, breaks a shape key,
changes the eye palette, or moves the camera off its three-quarter angle fails
here first.
"""

from math import asin, atan2, degrees
from pathlib import Path

import bpy
from mathutils import Vector

BUNDLE_PATH = Path(__file__).resolve().parent.parent / "dist" / "build_mascot.py"
FACTORY_OBJECTS = {"Cube", "Camera", "Light"}
COLLECTION_NAME = "Mascot"
ROOT_NAME = "PetRoot"
HEAD_NAME = "Head"
FACE_NAME = "Face"
SHADOW_NAME = "Mascot_Shadow"
CAMERA_NAME = "Mascot_Camera"
LIGHT_NAMES = ("Mascot_KeyLight", "Mascot_FillLight", "Mascot_RimLight")
WORLD_NAME = "Mascot_World"

WHITE_MATERIAL = "Mascot_Mat_Body_White"
EYE_MATERIAL = "Mascot_Mat_Eye_Orange"
INK_MATERIAL = "Mascot_Mat_Ink_Charcoal"
SHADOW_MATERIAL = "Mascot_Mat_Shadow"

BODY_PART_NAMES = {"Body", "Arm_L", "Arm_R", "Hand_L", "Hand_R", "Leg_L", "Leg_R"}
HEAD_PART_NAMES = {"Face", "Ear_L", "Ear_R", "Antenna", "Antenna_Ball"}
CHARACTER_MESH_NAMES = BODY_PART_NAMES | HEAD_PART_NAMES | {HEAD_NAME}
WHITE_PART_NAMES = (
    CHARACTER_MESH_NAMES - {"Face", "Antenna"}
)
SHAPE_KEYS = ["Basis", "Blink", "MouthOpen", "Smile", "Squint"]
EXPECTED_OBJECT_NAMES = {
    ROOT_NAME,
    *CHARACTER_MESH_NAMES,
    SHADOW_NAME,
    CAMERA_NAME,
    *LIGHT_NAMES,
}

HEAD_CENTER = Vector((0.0, 0.0, 1.57))
HEAD_RADII = Vector((0.72, 0.56, 0.52))
FEET_BOTTOM_Z = 0.0
ANTENNA_MIN_TOP_Z = HEAD_CENTER.z + HEAD_RADII.z + 0.35
CAMERA_ELEVATION_RANGE = (5.0, 12.0)
CAMERA_AZIMUTH_RANGE = (10.0, 18.0)
CAMERA_ORTHO_RANGE = (2.7, 3.3)
GROUND_EPSILON = 1e-4
HEIGHT_EPSILON = 1e-3


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def execute_bundle():
    source = BUNDLE_PATH.read_text(encoding="utf-8")
    exec(compile(source, str(BUNDLE_PATH), "exec"), {})


def evaluated_coords(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    coords = [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    evaluated.to_mesh_clear()
    return coords


def evaluated_bounds(obj):
    coords = evaluated_coords(obj)
    minimum = Vector((min(c[i] for c in coords) for i in range(3)))
    maximum = Vector((max(c[i] for c in coords) for i in range(3)))
    return minimum, maximum


def has_ancestor(obj, ancestor):
    parent = obj.parent
    while parent is not None:
        if parent == ancestor:
            return True
        parent = parent.parent
    return False


def materials_of(obj):
    return [material.name for material in obj.data.materials if material is not None]


def principled_of(material_name):
    material = bpy.data.materials[material_name]
    return next(
        node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"
    )


def set_shape_keys(face, active_names=()):
    for key in face.data.shape_keys.key_blocks:
        key.value = 1.0 if key.name in active_names else 0.0
    bpy.context.view_layer.update()


def validate_hierarchy(scene, root):
    require(root.type == "EMPTY", "PetRoot must be an empty")
    require(root.parent is None, "PetRoot must be the top-level parent")
    require(root.location.length == 0.0, "PetRoot must sit at the world origin")
    require(root.rotation_euler.to_matrix().is_identity, "PetRoot must stay unrotated")

    actual_names = {obj.name for obj in scene.objects}
    require(
        actual_names == EXPECTED_OBJECT_NAMES,
        f"Unexpected scene objects: {sorted(actual_names ^ EXPECTED_OBJECT_NAMES)}",
    )
    require(
        not any(obj.name in FACTORY_OBJECTS for obj in scene.objects),
        "Stock Cube, Camera or Light survived cleanup",
    )
    require(
        all(has_ancestor(obj, root) for obj in scene.objects if obj != root),
        "Every object must descend from PetRoot",
    )

    head = bpy.data.objects[HEAD_NAME]
    require(head.type == "MESH", "Head must be a mesh")
    require(head.parent == root, "Head must be parented to PetRoot")
    for name in BODY_PART_NAMES | {SHADOW_NAME, CAMERA_NAME, *LIGHT_NAMES}:
        require(bpy.data.objects[name].parent == root, f"{name} must parent to PetRoot")
    for name in HEAD_PART_NAMES:
        require(
            bpy.data.objects[name].parent == head,
            f"{name} must be parented to Head",
        )


def validate_character_meshes():
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    require(
        {obj.name for obj in meshes} == CHARACTER_MESH_NAMES | {SHADOW_NAME},
        "Unexpected mesh set in scene",
    )
    require(
        not any(obj.type == "CURVE" for obj in bpy.context.scene.objects),
        "No temporary curves may remain; arms and antenna must be baked meshes",
    )

    for name in sorted(CHARACTER_MESH_NAMES):
        require(
            name in bpy.data.objects and bpy.data.objects[name].type == "MESH",
            f"{name} must exist as a mesh",
        )
    for name in sorted(WHITE_PART_NAMES):
        require(
            materials_of(bpy.data.objects[name]) == [WHITE_MATERIAL],
            f"{name} must use the warm white material",
        )

    head = bpy.data.objects[HEAD_NAME]
    head_min, head_max = evaluated_bounds(head)
    require(
        abs((head_max.x - head_min.x) - HEAD_RADII.x * 2.0) <= HEIGHT_EPSILON
        and abs((head_max.y - head_min.y) - HEAD_RADII.y * 2.0) <= HEIGHT_EPSILON
        and abs((head_max.z - head_min.z) - HEAD_RADII.z * 2.0) <= HEIGHT_EPSILON,
        "Head ellipsoid radii drifted from the mascot proportions",
    )
    require((head.matrix_world.translation - HEAD_CENTER).length <= HEIGHT_EPSILON, "Head center")

    # Ears straddle the head sides and overlap it enough to hide their joins.
    left_ear = evaluated_bounds(bpy.data.objects["Ear_L"])
    right_ear = evaluated_bounds(bpy.data.objects["Ear_R"])
    require(left_ear[1].x < 0.0 < right_ear[0].x, "Ears must sit on opposite sides")
    require(left_ear[0].x < head_min.x and right_ear[1].x > head_max.x, "Ears must protrude")
    require(
        abs(left_ear[0].z - right_ear[0].z) <= HEIGHT_EPSILON,
        "Ears should be level",
    )

    # Antenna stem is ink, ball is white, and the ball clearly clears the crown.
    stem = bpy.data.objects["Antenna"]
    ball = bpy.data.objects["Antenna_Ball"]
    require(materials_of(stem) == [INK_MATERIAL], "Antenna stem must be charcoal")
    require(materials_of(ball) == [WHITE_MATERIAL], "Antenna ball must be white")
    ball_min, ball_max = evaluated_bounds(ball)
    require(
        ball_max.z > ANTENNA_MIN_TOP_Z,
        "Antenna ball must sit well above the head crown like the sketch",
    )
    require(
        ball_min.x < head_min.x * 0.2,
        "Antenna ball must lean toward viewer-left",
    )

    # Feet rest on z=0 and split left/right; hands hang at the same height.
    feet = [bpy.data.objects[name] for name in ("Leg_L", "Leg_R")]
    feet_bounds = [evaluated_bounds(obj) for obj in feet]
    require(
        abs(min(bound[0].z for bound in feet_bounds) - FEET_BOTTOM_Z) <= GROUND_EPSILON,
        "Feet must rest on z=0",
    )
    require(feet_bounds[0][1].x < 0.0 < feet_bounds[1][0].x, "Feet must split left and right")
    hands = [bpy.data.objects[name] for name in ("Hand_L", "Hand_R")]
    hand_bounds = [evaluated_bounds(obj) for obj in hands]
    require(hand_bounds[0][1].x < 0.0 < hand_bounds[1][0].x, "Hands must split left and right")
    require(
        abs(hand_bounds[0][0].z - hand_bounds[1][0].z) <= 0.02,
        "Hands should hang at about the same height",
    )
    arm_bounds = [evaluated_bounds(bpy.data.objects[name]) for name in ("Arm_L", "Arm_R")]
    require(
        arm_bounds[0][1].z > hand_bounds[0][0].z
        and arm_bounds[1][1].z > hand_bounds[1][0].z,
        "Hands must cap the lower ends of the arm tubes",
    )

    # Torso overlaps both head and feet so the silhouette reads continuous.
    torso_min, torso_max = evaluated_bounds(bpy.data.objects["Body"])
    require(torso_max.z > head_min.z + 0.10, "Torso must overlap head (no neck gap)")
    require(torso_min.z < max(bound[1].z for bound in feet_bounds), "Torso must overlap feet")
    require(torso_max.x - torso_min.x < head_max.x - head_min.x, "Head must be wider than torso")


def validate_materials():
    white = principled_of(WHITE_MATERIAL)
    eye = principled_of(EYE_MATERIAL)
    ink = principled_of(INK_MATERIAL)

    white_color = white.inputs["Base Color"].default_value
    eye_color = eye.inputs["Base Color"].default_value
    ink_color = ink.inputs["Base Color"].default_value

    require(
        "Mascot_Mat_Floor" not in bpy.data.materials,
        "Old floor material should not exist on the shadow-blob stage",
    )
    require(white.inputs["Roughness"].default_value >= 0.35, "White parts must be satin")
    require(white_color[0] > 0.7 and white_color[1] > 0.7 and white_color[2] > 0.6, "White warm")
    require(eye.inputs["Roughness"].default_value <= 0.25, "Eyes must be glossy")
    require(
        eye.inputs["Roughness"].default_value < white.inputs["Roughness"].default_value,
        "Eyes must be glossier than the white body",
    )
    require(
        eye_color[0] > 0.8 and 0.02 < eye_color[1] < 0.25 and eye_color[2] < 0.05,
        "Eyes must be warm orange-red",
    )
    require(max(ink_color[:3]) < 0.08, "Antenna and mouth must be dark charcoal")


def validate_face():
    face = bpy.data.objects[FACE_NAME]
    require(face.type == "MESH", "Face must be a mesh")
    require(
        materials_of(face) == [EYE_MATERIAL, INK_MATERIAL],
        "Face slots must be orange eyes then charcoal mouth",
    )
    keys = [key.name for key in face.data.shape_keys.key_blocks]
    require(keys == SHAPE_KEYS, f"Unexpected shape key order: {keys}")

    set_shape_keys(face)
    coords = evaluated_coords(face)
    base_mesh = face.data
    mouth_vertices = {
        index
        for polygon in base_mesh.polygons
        if polygon.material_index == 1
        for index in polygon.vertices
    }
    eye_vertices = [i for i in range(len(coords)) if i not in mouth_vertices]
    require(len(mouth_vertices) > 20 and len(eye_vertices) > 200, "Face topology missing")

    mouth_min_z = min(coords[i].z for i in mouth_vertices)
    mouth_max_z = max(coords[i].z for i in mouth_vertices)
    eye_min_z = min(coords[i].z for i in eye_vertices)
    eye_max_z = max(coords[i].z for i in eye_vertices)
    require(
        eye_min_z > mouth_max_z + 0.04,
        "Eyes must sit clearly above the smile on the head front",
    )
    require(
        all(coords[i].y < -0.40 for i in range(len(coords))),
        "Face parts must lie on the -Y front of the head",
    )
    require(
        all(
            polygon.normal.y < -0.85
            for polygon in base_mesh.polygons
            if polygon.material_index == 1
        ),
        "Mouth faces must point toward the -Y camera",
    )
    eye_x = [coords[i].x for i in eye_vertices]
    require(abs((max(eye_x) + min(eye_x)) * 0.5) < 0.01, "Eyes must center left-right")

    basis_eye_z_span = eye_max_z - eye_min_z
    basis_mouth_y = sorted(coords[i].y for i in mouth_vertices)
    basis_mouth_y_span = (basis_mouth_y[0], basis_mouth_y[-1])
    basis_mouth_min_z = mouth_min_z
    basis_mouth_max_z = mouth_max_z

    set_shape_keys(face, {"Blink"})
    blink = evaluated_coords(face)
    blink_eye_z_span = max(blink[i].z for i in eye_vertices) - min(
        blink[i].z for i in eye_vertices
    )
    set_shape_keys(face, {"Squint"})
    squint = evaluated_coords(face)
    squint_eye_z_span = max(squint[i].z for i in eye_vertices) - min(
        squint[i].z for i in eye_vertices
    )
    set_shape_keys(face, {"MouthOpen"})
    mouth_open = evaluated_coords(face)
    set_shape_keys(face, {"Smile"})
    smile = evaluated_coords(face)

    require(
        blink_eye_z_span < squint_eye_z_span < basis_eye_z_span,
        "Blink must squash eyes vertically further than Squint",
    )
    require(blink_eye_z_span < basis_eye_z_span * 0.25, "Blink must nearly close eyes")
    require(
        min(mouth_open[i].z for i in mouth_vertices) < basis_mouth_min_z - 0.05,
        "MouthOpen must pull the lower lip downward",
    )
    require(
        max(smile[i].z for i in mouth_vertices) > basis_mouth_max_z + 0.02,
        "Smile must lift both mouth corners",
    )

    # Vertical lip keys must not detach the mouth from the curved face plane.
    for sample in (mouth_open, smile):
        ys = sorted(sample[i].y for i in mouth_vertices)
        require(
            abs(ys[0] - basis_mouth_y_span[0]) <= HEIGHT_EPSILON
            and abs(ys[-1] - basis_mouth_y_span[1]) <= HEIGHT_EPSILON,
            "Lip keys must keep mouth Y fixed on the face plane",
        )

    set_shape_keys(face, {"MouthOpen", "Smile", "Squint"})
    happy = evaluated_coords(face)
    require(
        min(happy[i].z for i in mouth_vertices) < basis_mouth_min_z - 0.05
        and max(happy[i].z for i in mouth_vertices) > basis_mouth_max_z + 0.02,
        "Combined happy keys must preserve both open and smile deformation",
    )
    set_shape_keys(face)


def validate_stage(root):
    scene = bpy.context.scene

    # Blob shadow: transparent radial disc visible under the feet.
    shadow = bpy.data.objects[SHADOW_NAME]
    require(shadow.type == "MESH", "Shadow must be a mesh disc")
    require(materials_of(shadow) == [SHADOW_MATERIAL], "Shadow material mismatch")
    shadow_min, shadow_max = evaluated_bounds(shadow)
    feet_min, feet_max = evaluated_bounds(bpy.data.objects["Leg_L"])
    feet_min_r, feet_max_r = evaluated_bounds(bpy.data.objects["Leg_R"])
    feet_width = max(feet_max.x, feet_max_r.x) - min(feet_min.x, feet_min_r.x)
    require(
        shadow_max.x - shadow_min.x > feet_width * 1.5,
        "Shadow oval must spill wider than the feet like the sketch",
    )
    require(
        shadow_max.z < 0.01 and shadow_min.z > 0.0,
        "Shadow must sit flat just above ground without z-fighting",
    )
    shadow_material = bpy.data.materials[SHADOW_MATERIAL]
    shadow_types = {node.type for node in shadow_material.node_tree.nodes}
    require(
        {"TEX_COORD", "SEPXYZ", "VALTORGB", "BSDF_TRANSPARENT", "EMISSION", "MIX_SHADER"}
        <= shadow_types,
        "Shadow must be a radial transparent/emission blob material",
    )
    uses_blended = getattr(shadow_material, "surface_render_method", None) == "BLENDED" or (
        getattr(shadow_material, "blend_method", None) == "BLEND"
    )
    require(uses_blended, "Shadow material must render alpha blended")

    # Camera: orthographic three-quarter portrait.
    camera = bpy.data.objects[CAMERA_NAME]
    require(camera.type == "CAMERA", "Mascot_Camera must be a camera object")
    require(scene.camera == camera, "Mascot_Camera must be the active scene camera")
    require(camera.data.type == "ORTHO", "Icon camera must be orthographic")
    require(
        CAMERA_ORTHO_RANGE[0] <= camera.data.ortho_scale <= CAMERA_ORTHO_RANGE[1],
        "Ortho scale should frame antenna through feet with a little margin",
    )
    forward = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    downward = degrees(asin(-forward.z))
    azimuth = degrees(atan2(forward.x, forward.y))
    require(
        CAMERA_ELEVATION_RANGE[0] <= downward <= CAMERA_ELEVATION_RANGE[1],
        f"Camera downward tilt {downward:.2f} is outside the three-quarter range",
    )
    require(
        CAMERA_AZIMUTH_RANGE[0] <= azimuth <= CAMERA_AZIMUTH_RANGE[1],
        f"Camera azimuth {azimuth:.2f} should look from viewer-left",
    )
    require(camera.location.x < 0.0 < camera.location.z, "Camera must sit front-left above")
    require(
        scene.render.resolution_x == 1080
        and scene.render.resolution_y == 1080
        and scene.render.resolution_percentage == 100,
        "Icon render must be 1080 x 1080 at 100 percent",
    )
    require(scene.view_settings.view_transform == "AgX", "Use AgX for Blender 4.x renders")

    # Lights parent to root, use soft disks and cast shadows.
    for name in LIGHT_NAMES:
        light = bpy.data.objects[name]
        require(light.type == "LIGHT", f"{name} must be a light object")
        require(light.data.type == "AREA", f"{name} must be an area light")
        require(light.data.shape == "DISK", f"{name} must use the soft disk shape")
        require(light.data.energy > 0.0, f"{name} must emit light")
        require(light.data.use_shadow, f"{name} must cast shadows")

    world = scene.world
    require(world is not None and world.name == WORLD_NAME, "Studio world must be active")
    world_types = {node.type for node in world.node_tree.nodes}
    require(
        {"LIGHT_PATH", "MIX_SHADER", "BACKGROUND", "OUTPUT_WORLD"} <= world_types,
        "Studio world must separate ambient fill from near-white camera backdrop",
    )
    return camera


def validate_parenting(root, camera):
    head = bpy.data.objects[HEAD_NAME]
    face = bpy.data.objects[FACE_NAME]
    ear = bpy.data.objects["Ear_L"]
    antenna = bpy.data.objects["Antenna"]
    ball = bpy.data.objects["Antenna_Ball"]
    body = bpy.data.objects["Body"]
    camera_before = camera.matrix_world.translation.copy()
    body_before = body.matrix_world.translation.copy()

    tracked = (face, ear, antenna, ball)
    before = [obj.matrix_world.translation.copy() for obj in tracked]
    head.location.x += 0.15
    head.location.z += 0.05
    head.rotation_euler.y += 0.10
    bpy.context.view_layer.update()
    for obj, prior in zip(tracked, before):
        require(
            (obj.matrix_world.translation - prior).length > 0.05,
            f"{obj.name} did not follow Head",
        )
    require(
        (body.matrix_world.translation - body_before).length <= GROUND_EPSILON,
        "Head must not drag the torso",
    )
    require(
        (camera.matrix_world.translation - camera_before).length <= GROUND_EPSILON,
        "Head must not drag the camera",
    )
    head.location.x -= 0.15
    head.location.z -= 0.05
    head.rotation_euler.y -= 0.10
    bpy.context.view_layer.update()

    # PetRoot carries the whole icon rig: move it and every top-level part,
    # camera, light and shadow should shift together without changing camera aim.
    camera_forward_before = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    camera_pos_before = camera.matrix_world.translation.copy()
    body_pos_before = body.matrix_world.translation.copy()
    shadow_pos_before = bpy.data.objects[SHADOW_NAME].matrix_world.translation.copy()
    shift = Vector((0.6, -0.4, 0.0))
    root.location = shift
    bpy.context.view_layer.update()
    require(
        (body.matrix_world.translation - body_pos_before - shift).length <= GROUND_EPSILON,
        "Moving PetRoot must move the torso",
    )
    require(
        (camera.matrix_world.translation - camera_pos_before - shift).length
        <= GROUND_EPSILON,
        "Moving PetRoot must carry the camera",
    )
    require(
        (
            bpy.data.objects[SHADOW_NAME].matrix_world.translation
            - shadow_pos_before
            - shift
        ).length
        <= GROUND_EPSILON,
        "Moving PetRoot must carry the shadow blob",
    )
    camera_forward_after = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    require(
        (camera_forward_after - camera_forward_before).length <= GROUND_EPSILON,
        "Moving PetRoot must not change camera aim",
    )
    root.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()


def validate_rerun_hygiene():
    suffix_hits = []
    datablock_groups = (
        bpy.data.objects,
        bpy.data.meshes,
        bpy.data.curves,
        bpy.data.materials,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.worlds,
    )
    for datablocks in datablock_groups:
        for block in datablocks:
            if block.name.startswith("Mascot") and ".0" in block.name:
                suffix_hits.append(block.name)
    require(not suffix_hits, f"Re-run left duplicated datablocks behind: {suffix_hits}")
    collection = bpy.data.collections.get(COLLECTION_NAME)
    require(collection is not None, "Mascot collection missing")
    require(
        len(collection.all_objects) == len(EXPECTED_OBJECT_NAMES),
        "Mascot collection contains unexpected objects",
    )


def main():
    before = {obj.name for obj in bpy.context.scene.objects}
    require(
        before == FACTORY_OBJECTS,
        "Run with --factory-startup so the stock-object cleanup path is exercised",
    )
    require(BUNDLE_PATH.is_file(), f"Bundle missing: {BUNDLE_PATH}")

    execute_bundle()
    first_names = sorted(obj.name for obj in bpy.data.objects)
    execute_bundle()
    second_names = sorted(obj.name for obj in bpy.data.objects)
    require(first_names == second_names, "Re-running changed object names")
    require(first_names == sorted(EXPECTED_OBJECT_NAMES), "Object set is not the contract")
    require(
        {obj.name for obj in bpy.context.scene.objects} == EXPECTED_OBJECT_NAMES,
        "Stock Cube, Camera or Light survived cleanup",
    )

    scene = bpy.context.scene
    root = bpy.data.objects[ROOT_NAME]
    validate_hierarchy(scene, root)
    validate_character_meshes()
    validate_materials()
    validate_face()
    camera = validate_stage(root)
    validate_parenting(root, camera)
    validate_rerun_hygiene()

    character_coords = [
        coord
        for name in CHARACTER_MESH_NAMES
        for coord in evaluated_coords(bpy.data.objects[name])
    ]
    z_min = min(coord.z for coord in character_coords)
    z_max = max(coord.z for coord in character_coords)
    x_min = min(coord.x for coord in character_coords)
    x_max = max(coord.x for coord in character_coords)
    require(abs(z_min - FEET_BOTTOM_Z) <= GROUND_EPSILON, "Feet leave the ground plane")
    require(2.45 <= z_max <= 2.75, "Antenna top height is out of range")
    require(x_min < -0.8 and x_max > 0.8, "Character width is too narrow")

    print(
        "Mascot bundle validation passed:",
        f"{len(CHARACTER_MESH_NAMES)} character meshes,",
        f"{len(EXPECTED_OBJECT_NAMES)} objects,",
        f"x {x_min:.3f}..{x_max:.3f},",
        f"z {z_min:.3f}..{z_max:.3f}",
    )


main()
