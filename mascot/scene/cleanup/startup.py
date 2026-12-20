import bpy


# A fresh Blender scene ships with a 2 m cube at the origin plus its own camera
# and point light. The cube would overlap the mascot and the stock camera would
# compete with the generated icon camera, so the untouched trio is removed
# before building. Any added, renamed or edited object disables this check, so
# a real project never loses work to the generator.
STOCK_SCENE_OBJECTS = {"Cube", "Camera", "Light"}
STOCK_SCENE_COLLECTION = "Collection"
STOCK_CUBE_VERTEX_COUNT = 8
STOCK_CUBE_SIZE = (2.0, 2.0, 2.0)
STOCK_ORIGIN_EPSILON = 1e-6


# Guard checks all have to pass before anything is removed. Loosening any one
# of them widens what counts as a stock scene, and this helper deletes objects,
# so change them together and only with a backup-friendly reason.
def clear_stock_startup_objects():
    scene = bpy.context.scene
    if {obj.name for obj in scene.objects} != STOCK_SCENE_OBJECTS:
        return
    if {col.name for col in bpy.data.collections} != {STOCK_SCENE_COLLECTION}:
        return

    cube = scene.objects["Cube"]
    camera = scene.objects["Camera"]
    light = scene.objects["Light"]
    if (cube.type, camera.type, light.type) != ("MESH", "CAMERA", "LIGHT"):
        return
    if len(cube.data.vertices) != STOCK_CUBE_VERTEX_COUNT:
        return
    if cube.parent is not None or len(cube.modifiers) > 0:
        return
    if cube.location.length > STOCK_ORIGIN_EPSILON:
        return
    if tuple(round(value, 3) for value in cube.dimensions) != STOCK_CUBE_SIZE:
        return

    # Remove objects before moving on. Blender keeps their data alive as
    # zero-user orphans, which is fine because nothing in the scene references
    # them and the Mascot collection owns everything visible.
    for obj in (cube, camera, light):
        bpy.data.objects.remove(obj, do_unlink=True)
