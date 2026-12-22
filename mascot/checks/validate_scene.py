"""Headless contract check for the generated MaeFemi portrait.

Run with:
    blender -b --factory-startup --python mascot/checks/validate_scene.py

Checks use literal values from the current portrait design rather than
importing generator constants, so a refactor that drops a hair family, breaks
the makeup graph, changes the palette, or moves the camera off its portrait
angle fails here first.
"""

from math import asin, atan2, degrees
from pathlib import Path

import bpy
from mathutils import Vector

BUNDLE_PATH = Path(__file__).resolve().parent.parent / "dist" / "build_mascot.py"
FACTORY_OBJECTS = {"Cube", "Camera", "Light"}
COLLECTION_NAME = "Mascot"
ROOT_NAME = "MaeFemi"
HEAD_NAME = "Head"
CAMERA_NAME = "Mascot_Camera"
LIGHT_NAMES = ("Mascot_KeyLight", "Mascot_FillLight", "Mascot_RimLight")
WORLD_NAME = "Mascot_World"

SKIN_MATERIAL = "Mascot_Mat_Skin_Makeup"
HAIR_MATERIAL = "Mascot_Mat_Hair_Black"
HAIR_CAP_MATERIAL = "Mascot_Mat_Hair_Underlayer"
SCLERA_MATERIAL = "Mascot_Mat_Eye_White"
IRIS_MATERIAL = "Mascot_Mat_Iris_Blue"
GLINT_MATERIAL = "Mascot_Mat_Eye_Glint"
EARRING_MATERIAL = "Mascot_Mat_Earring_Silver"
EARRING_CZ_MATERIAL = "Mascot_Mat_Earring_CZ"
EXPECTED_MATERIALS = {
    SKIN_MATERIAL,
    HAIR_MATERIAL,
    HAIR_CAP_MATERIAL,
    SCLERA_MATERIAL,
    IRIS_MATERIAL,
    GLINT_MATERIAL,
    EARRING_MATERIAL,
    EARRING_CZ_MATERIAL,
}

HAIR_CAP_NAME = "Hair_Cap"
HAIR_GROUP_NAMES = {
    "Hair_Crown",
    "Hair_Bangs",
    "Hair_Bangs_Sweep",
    "Hair_Front_R",
    "Hair_Front_L",
    "Hair_Back_R",
    "Hair_Back_L",
    "Hair_Back_Center",
    "Hair_Inner_R",
    "Hair_Inner_L",
    "Hair_Edges_R",
    "Hair_Edges_L",
    "Hair_Sidefill",
}
EARRING_NAMES = {"Earring_L", "Earring_R"}
EYE_NAMES = {
    "EyeWhite_L",
    "EyeWhite_R",
    "Iris_L",
    "Iris_R",
    "Glint_L",
    "Glint_R",
}
CHARACTER_MESH_NAMES = {
    HEAD_NAME,
    HAIR_CAP_NAME,
    *HAIR_GROUP_NAMES,
    *EYE_NAMES,
    *EARRING_NAMES,
}
EXPECTED_OBJECT_NAMES = {
    ROOT_NAME,
    *CHARACTER_MESH_NAMES,
    CAMERA_NAME,
    *LIGHT_NAMES,
}

HEAD_CAGE_VERTICES = 3242
HEAD_CAGE_FACES = 3234
EYE_X = 0.0645
EYE_Y = -0.15954
EYE_Z = 0.51459
CAMERA_ELEVATION_RANGE = (1.0, 5.0)
CAMERA_AZIMUTH_RANGE = (-1.0, 1.0)
CAMERA_ORTHO_RANGE = (0.80, 1.00)
GROUND_EPSILON = 1e-4
HEIGHT_EPSILON = 2e-3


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


def materials_of(obj):
    return [material.name for material in obj.data.materials if material is not None]


def principled_of(material_name):
    material = bpy.data.materials[material_name]
    return next(
        node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED"
    )


def node_types_of(material_name):
    return {
        node.type for node in bpy.data.materials[material_name].node_tree.nodes
    }


def validate_hierarchy(scene, root):
    require(root.name == ROOT_NAME and root.type == "EMPTY", "MaeFemi root missing")
    require(root.parent is None, "MaeFemi must be the single top-level parent")
    require(root.location.length == 0.0, "MaeFemi must sit at the world origin")
    require(root.rotation_euler.to_matrix().is_identity, "MaeFemi must stay unrotated")

    actual_names = {obj.name for obj in scene.objects}
    require(
        actual_names == EXPECTED_OBJECT_NAMES,
        f"Unexpected scene objects: {sorted(actual_names ^ EXPECTED_OBJECT_NAMES)}",
    )
    require(
        not any(obj.name in FACTORY_OBJECTS for obj in scene.objects),
        "Stock Cube, Camera or Light survived cleanup",
    )
    for name in EXPECTED_OBJECT_NAMES - {ROOT_NAME}:
        obj = bpy.data.objects[name]
        require(obj.parent == root, f"{name} must be parented directly to MaeFemi")
    require(
        {obj.name for obj in root.children} == EXPECTED_OBJECT_NAMES - {ROOT_NAME},
        "MaeFemi children do not match the portrait rig",
    )
    require(
        not any(obj.type == "CURVE" for obj in scene.objects),
        "No temporary curve objects may remain after baking strands",
    )


def validate_head_and_eyes():
    head = bpy.data.objects[HEAD_NAME]
    require(head.type == "MESH", "Head must be a mesh")
    require(materials_of(head) == [SKIN_MATERIAL], "Head must use the skin/makeup material")
    require(len(head.data.vertices) == HEAD_CAGE_VERTICES, "Embedded head cage vertex count drifted")
    require(len(head.data.polygons) == HEAD_CAGE_FACES, "Embedded head cage face count drifted")
    require(
        all(polygon.use_smooth for polygon in head.data.polygons),
        "Head cage polygons must be smooth shaded",
    )
    mirrored_vertices = {
        tuple(round(vertex.co[axis], 5) for axis in range(3))
        for vertex in head.data.vertices
    }
    require(
        all(
            (round(-x, 5), y, z) in mirrored_vertices
            for x, y, z in mirrored_vertices
        ),
        "Head and chin must remain mirrored across the face centerline",
    )
    subdivision = next((m for m in head.modifiers if m.type == "SUBSURF"), None)
    require(subdivision is not None, "Head lost its Subdivision Surface modifier")
    require(
        subdivision.levels == 2 and subdivision.render_levels == 2,
        "Head subdivision should stay at level 2",
    )

    head_min, head_max = evaluated_bounds(head)
    require(abs(head_min.z - 0.0) <= 0.01, "Bust cut should stay near z=0")
    require(0.72 < head_max.z < 0.76, "Head crown height is out of range")
    require(
        head_max.x - head_min.x < 0.62 and head_max.z - head_min.z > 0.70,
        "Head proportions",
    )

    # Eyeballs sit in the base head's eye sockets; irises are curved blue caps
    # in front of the whites and glints sit just in front of the irises.
    for side, sign in (("L", 1.0), ("R", -1.0)):
        sclera = bpy.data.objects["EyeWhite_" + side]
        iris = bpy.data.objects["Iris_" + side]
        glint = bpy.data.objects["Glint_" + side]
        require(materials_of(sclera) == [SCLERA_MATERIAL], f"EyeWhite_{side} material")
        require(materials_of(iris) == [IRIS_MATERIAL], f"Iris_{side} material")
        require(materials_of(glint) == [GLINT_MATERIAL], f"Glint_{side} material")
        require(
            abs(sclera.location.x - sign * EYE_X) <= HEIGHT_EPSILON
            and abs(sclera.location.y - EYE_Y) <= HEIGHT_EPSILON
            and abs(sclera.location.z - EYE_Z) <= HEIGHT_EPSILON,
            f"EyeWhite_{side} socket placement drifted",
        )
        require(
            iris.location.y < sclera.location.y,
            f"Iris_{side} must sit in front of the eyeball center",
        )
        require(
            glint.location.y < iris.location.y,
            f"Glint_{side} must sit in front of the iris",
        )
        sclera_min, sclera_max = evaluated_bounds(sclera)
        require(
            abs((sclera_max.x - sclera_min.x) - 0.048) <= HEIGHT_EPSILON,
            f"EyeWhite_{side} diameter drifted",
        )
    require(
        bpy.data.objects["Iris_L"].location.x > 0.0 > bpy.data.objects["Iris_R"].location.x,
        "Irises must sit on opposite sides of the face",
    )

    # Square CZ studs sit at the modeled lobes, using one mesh with distinct
    # silver and stone material slots rather than oversized decorative hoops.
    for side, sign in (("L", -1.0), ("R", 1.0)):
        earring = bpy.data.objects["Earring_" + side]
        require(earring.type == "MESH", f"Earring_{side} must be a mesh")
        require(
            materials_of(earring) == [EARRING_MATERIAL, EARRING_CZ_MATERIAL],
            f"Earring_{side} must have silver and CZ material slots",
        )
        require(
            earring.location.x * sign > 0.10,
            f"Earring_{side} must hang outside the face",
        )
        require(
            0.40 < earring.location.z < 0.43,
            f"Earring_{side} must sit at the earlobe",
        )
        earring_min, earring_max = evaluated_bounds(earring)
        stud_width = earring_max.x - earring_min.x
        require(0.010 < stud_width < 0.016, f"Earring_{side} square stud size drifted")


def validate_hair():
    cap = bpy.data.objects[HAIR_CAP_NAME]
    require(cap.type == "MESH", "Hair cap must be a mesh")
    require(materials_of(cap) == [HAIR_CAP_MATERIAL], "Hair cap must use matte hair underlayer")
    modifier_types = {m.type for m in cap.modifiers}
    require({"SOLIDIFY", "SUBSURF"} <= modifier_types, "Hair cap needs thickness and subdivision")
    cap_min, cap_max = evaluated_bounds(cap)
    require(cap_max.z > 0.75, "Hair cap must add volume above the head crown")
    require(0.15 < cap_min.z < 0.30, "Hair underlayer should wrap down to the nape")
    require(abs(cap_max.x + cap_min.x) < 0.01, "Hair cap must center left-right")

    group_vertex_counts = {}
    for name in sorted(HAIR_GROUP_NAMES):
        obj = bpy.data.objects[name]
        require(obj.type == "MESH", f"{name} must be a mesh")
        require(materials_of(obj) == [HAIR_MATERIAL], f"{name} must use black hair material")
        group_vertex_counts[name] = len(obj.data.vertices)
    require(min(group_vertex_counts.values()) > 1500, "Hair group mesh looks too sparse")
    require(sum(group_vertex_counts.values()) > 70000, "Fine hair strand total is too low")

    crown_min, crown_max = evaluated_bounds(bpy.data.objects["Hair_Crown"])
    require(crown_max.z > 0.745, "Crown strands must sweep over the top of the cap")
    bangs_min, bangs_max = evaluated_bounds(bpy.data.objects["Hair_Bangs"])
    require(0.48 < bangs_min.z < 0.58, "Bangs must tuck into side hair near eye level")
    require(bangs_max.z > 0.73, "Bangs must sweep from the top part")

    for side in ("L", "R"):
        front_min, front_max = evaluated_bounds(bpy.data.objects[f"Hair_Front_{side}"])
        require(front_min.z < 0.08, f"Front_{side} hair must fall to the bottom of the frame")
        require(front_max.z > 0.60, f"Front_{side} hair must start near the hairline")
    left_front = evaluated_bounds(bpy.data.objects["Hair_Front_L"])
    right_front = evaluated_bounds(bpy.data.objects["Hair_Front_R"])
    require(left_front[1].x < 0.0 < right_front[0].x, "Front curtains must split sides")
    for side in ("L", "R"):
        back_min, back_max = evaluated_bounds(bpy.data.objects[f"Hair_Back_{side}"])
        require(back_max.y > 0.25, f"Back_{side} hair must fall behind the head")
        require(back_min.z < 0.10, f"Back_{side} hair must reach the shoulders")
    require(
        evaluated_bounds(bpy.data.objects["Hair_Back_Center"])[0].z < 0.10,
        "Back center hair must reach the lower frame",
    )
    for side in ("L", "R"):
        edge_min, edge_max = evaluated_bounds(bpy.data.objects[f"Hair_Edges_{side}"])
        require(
            edge_max.z > 0.58 and 0.43 < edge_min.z < 0.52,
            f"Hair_Edges_{side} should be short temple wisps",
        )


def validate_materials():
    actual = {material.name for material in bpy.data.materials if material.name.startswith("Mascot_Mat_")}
    require(actual == EXPECTED_MATERIALS, f"Unexpected mascot materials: {sorted(actual ^ EXPECTED_MATERIALS)}")

    skin_types = node_types_of(SKIN_MATERIAL)
    require(
        {
            "TEX_COORD",
            "SEPXYZ",
            "MAP_RANGE",
            "MATH",
            "MIX",
            "VALTORGB",
            "TEX_NOISE",
            "BUMP",
            "BSDF_PRINCIPLED",
        }
        <= skin_types,
        "Skin material must contain analytic makeup masks, noise ramp and bump",
    )
    hair_types = node_types_of(HAIR_MATERIAL)
    require({"TEX_COORD", "TEX_NOISE", "BUMP", "BSDF_PRINCIPLED"} <= hair_types, "Hair graph incomplete")
    cap_hair = principled_of(HAIR_CAP_MATERIAL)
    require(
        cap_hair.inputs["Roughness"].default_value > 0.50,
        "Hair cap underlayer must be matte so it recedes behind strands",
    )
    require(
        {"TEX_NOISE", "VALTORGB", "BUMP", "BSDF_PRINCIPLED"}
        <= node_types_of(HAIR_CAP_MATERIAL),
        "Hair cap underlayer needs color grain so it does not read as a smooth cap",
    )
    iris_types = node_types_of(IRIS_MATERIAL)
    require({"TEX_COORD", "SEPXYZ", "MATH", "VALTORGB", "BSDF_PRINCIPLED"} <= iris_types, "Iris graph incomplete")

    skin = principled_of(SKIN_MATERIAL)
    hair = principled_of(HAIR_MATERIAL)
    sclera = principled_of(SCLERA_MATERIAL)
    glint = principled_of(GLINT_MATERIAL)
    skin_ramps = [
        node
        for node in bpy.data.materials[SKIN_MATERIAL].node_tree.nodes
        if node.type == "VALTORGB"
    ]
    require(len(skin_ramps) == 1, "Skin tone needs one two-color complexion ramp")
    skin_shadow, skin_light = skin_ramps[0].color_ramp.elements
    require(
        skin_light.color[0] > 0.42
        and skin_shadow.color[0] > 0.20
        and skin_light.color[0] > skin_light.color[1] > skin_light.color[2],
        "Skin ramp must stay fair and warm rather than deep or gray",
    )
    require(max(hair.inputs["Base Color"].default_value[:3]) < 0.05, "Hair must be black")
    require(hair.inputs["Roughness"].default_value >= 0.40, "Hair should read soft, not plastic")
    require(sclera.inputs["Base Color"].default_value[0] > 0.7, "Sclera must be warm off-white")
    sclera_roughness = sclera.inputs["Roughness"].default_value
    require(sclera_roughness <= 0.2, "Sclera must be glossy")
    require(glint.inputs["Roughness"].default_value <= 0.15, "Glint must be shiny white")

    earring = principled_of(EARRING_MATERIAL)
    earring_color = earring.inputs["Base Color"].default_value
    require(earring.inputs["Metallic"].default_value > 0.9, "Earring setting must be silver")
    require(earring.inputs["Roughness"].default_value <= 0.35, "Earring setting must be polished")
    require(
        max(earring_color[:3]) - min(earring_color[:3]) < 0.08,
        "Earring setting must read as neutral silver",
    )
    cz = principled_of(EARRING_CZ_MATERIAL)
    require(cz.inputs["Metallic"].default_value < 0.2, "CZ stone must not be metallic")
    require(cz.inputs["Roughness"].default_value <= 0.15, "CZ stone must stay polished")

    iris_ramps = [
        node for node in bpy.data.materials[IRIS_MATERIAL].node_tree.nodes if node.type == "VALTORGB"
    ]
    require(len(iris_ramps) == 1, "Iris needs one radial ramp")
    stops = iris_ramps[0].color_ramp.elements
    require(len(stops) == 7, "Iris ramp must keep seven radial stops")
    pupil = stops[0].color
    blue = stops[3].color
    require(max(pupil[:3]) < 0.02, "Iris center must be a dark pupil")
    require(blue[2] > blue[1] > blue[0] and blue[2] > 0.4, "Iris body must be blue")
    require(
        bpy.data.materials[IRIS_MATERIAL].node_tree.nodes.get("Principled BSDF")
        .inputs["Roughness"].default_value
        <= 0.15,
        "Iris must be glossy for catchlights",
    )
    # Skin base color is linked to the makeup mix chain, not a flat color.
    require(skin.inputs["Base Color"].is_linked, "Skin base color must come from makeup nodes")
    require(skin.inputs["Roughness"].is_linked, "Skin roughness must come from makeup masks")


def validate_stage(root):
    scene = bpy.context.scene
    camera = bpy.data.objects[CAMERA_NAME]
    require(camera.type == "CAMERA", "Mascot_Camera must be a camera object")
    require(scene.camera == camera, "Mascot_Camera must be the active scene camera")
    require(camera.data.type == "ORTHO", "Portrait camera must be orthographic")
    require(
        CAMERA_ORTHO_RANGE[0] <= camera.data.ortho_scale <= CAMERA_ORTHO_RANGE[1],
        "Ortho scale should frame crown through upper chest with a little margin",
    )
    forward = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    downward = degrees(asin(forward.z) * -1.0)
    azimuth = degrees(atan2(forward.x, forward.y))
    require(
        CAMERA_ELEVATION_RANGE[0] <= downward <= CAMERA_ELEVATION_RANGE[1],
        f"Camera downward tilt {downward:.2f} is outside the portrait range",
    )
    require(
        CAMERA_AZIMUTH_RANGE[0] <= azimuth <= CAMERA_AZIMUTH_RANGE[1],
        f"Camera azimuth {azimuth:.2f} should look from viewer-left",
    )
    require(
        abs(camera.location.x) < HEIGHT_EPSILON
        and camera.location.y < 0.0 < camera.location.z,
        "Camera must sit centered in front of the character",
    )
    require(
        scene.render.resolution_x == 1080
        and scene.render.resolution_y == 1080
        and scene.render.resolution_percentage == 100,
        "Portrait render must be 1080 x 1080 at 100 percent",
    )
    require(scene.view_settings.view_transform == "AgX", "Use AgX for Blender 4.x renders")

    for name in LIGHT_NAMES:
        light = bpy.data.objects[name]
        require(light.type == "LIGHT", f"{name} must be a light object")
        require(light.data.type == "AREA", f"{name} must be an area light")
        require(light.data.shape == "DISK", f"{name} must use the soft disk shape")
        require(light.data.energy > 0.0, f"{name} must emit light")
        require(light.data.use_shadow, f"{name} must cast shadows")

    world = scene.world
    require(world is not None and world.name == WORLD_NAME, "Studio world must be active")
    world_nodes = list(world.node_tree.nodes)
    world_types = {node.type for node in world_nodes}
    require(
        {"LIGHT_PATH", "TEX_COORD", "SEPXYZ", "VALTORGB", "MIX_SHADER", "BACKGROUND", "OUTPUT_WORLD"}
        <= world_types,
        "Studio world must contain the vertical camera gradient and ambient fill",
    )
    require(
        sum(1 for node in world_nodes if node.type == "BACKGROUND") == 2,
        "Studio world needs separate ambient and backdrop backgrounds",
    )
    gradient = next(node for node in world_nodes if node.type == "VALTORGB")
    require(len(gradient.color_ramp.elements) == 2, "Backdrop gradient should have two stops")
    return camera


def validate_parenting(root, camera, original_positions):
    camera_forward_before = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    shift = Vector((0.5, -0.3, 0.0))
    root.location = shift
    bpy.context.view_layer.update()
    for name, prior in original_positions.items():
        require(
            (bpy.data.objects[name].matrix_world.translation - prior - shift).length
            <= GROUND_EPSILON,
            f"Moving MaeFemi must carry {name}",
        )
    camera_forward_after = camera.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    require(
        (camera_forward_after - camera_forward_before).length <= GROUND_EPSILON,
        "Moving MaeFemi must not change camera aim",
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
    require(
        bpy.data.objects.get(ROOT_NAME) is not None,
        "MaeFemi root missing after rerun",
    )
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
    validate_head_and_eyes()
    validate_hair()
    validate_materials()
    camera = validate_stage(root)

    bpy.context.view_layer.update()
    original_positions = {
        name: bpy.data.objects[name].matrix_world.translation.copy()
        for name in ("Head", "Hair_Cap", "Hair_Front_R", "EyeWhite_L", CAMERA_NAME, "Mascot_KeyLight")
    }
    validate_parenting(root, camera, original_positions)
    validate_rerun_hygiene()

    bpy.context.view_layer.update()
    character_coords = [
        coord
        for name in CHARACTER_MESH_NAMES
        for coord in evaluated_coords(bpy.data.objects[name])
    ]
    x_min = min(coord.x for coord in character_coords)
    x_max = max(coord.x for coord in character_coords)
    z_min = min(coord.z for coord in character_coords)
    z_max = max(coord.z for coord in character_coords)
    require(-0.42 < x_min < -0.32 and 0.32 < x_max < 0.42, "Hair silhouette width out of range")
    require(-0.01 <= z_min < 0.03, "Portrait geometry dips below the bust base")
    require(0.74 < z_max < 0.80, "Hair crown height out of range")

    print(
        "MaeFemi portrait bundle validation passed:",
        f"{len(CHARACTER_MESH_NAMES)} meshes,",
        f"{len(EXPECTED_OBJECT_NAMES)} objects,",
        f"x {x_min:.3f}..{x_max:.3f},",
        f"z {z_min:.3f}..{z_max:.3f}",
    )


main()
