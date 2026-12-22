import bpy

from mascot.head.accessories.earrings import build_earrings
from mascot.head.base.load import build_head
from mascot.head.eyes.eyes import build_eyes
from mascot.head.hair.shell.hair import build_hair
from mascot.head.materials.eyes import (
    make_glint_material,
    make_iris_material,
    make_sclera_material,
)
from mascot.head.materials.hair import make_hair_cap_material, make_hair_material
from mascot.head.materials.skin import make_skin_material
from mascot.scene.camera.portrait import create_portrait_camera
from mascot.scene.cleanup.rebuild import clear_previous_build
from mascot.scene.cleanup.startup import clear_stock_startup_objects
from mascot.scene.lighting.lights import create_studio_lights
from mascot.scene.lighting.world import configure_studio_world
from mascot.scene.root.character_root import create_character_root
from mascot.scene.session.object_mode import ensure_object_mode
from mascot.shared.naming.identity import COLLECTION_NAME


# Build order: clean the scene, create MaeFemi and the collection, then decode
# the embedded base head and apply the skin/makeup shader. Eyes and hair are
# separate meshes parented to the root, and the portrait stage is configured
# last. Root is selected at the end so the first viewport transform moves the
# whole rig rather than a single hair group.
def build_mascot():
    ensure_object_mode()
    clear_stock_startup_objects()
    clear_previous_build()

    scene = bpy.context.scene
    collection = bpy.data.collections.new(COLLECTION_NAME)
    scene.collection.children.link(collection)
    root = create_character_root(collection)

    skin_material = make_skin_material()
    hair_material = make_hair_material()
    hair_cap_material = make_hair_cap_material()
    sclera_material = make_sclera_material()
    iris_material = make_iris_material()
    glint_material = make_glint_material()

    build_head(collection, root, skin_material)
    build_eyes(collection, root, sclera_material, iris_material, glint_material)
    build_earrings(collection, root)
    build_hair(collection, root, hair_material, hair_cap_material)

    configure_studio_world(scene)
    create_portrait_camera(scene, collection, root)
    create_studio_lights(collection, root)

    # Sync the view layer after creating the stage so every newly linked object
    # resolves before selection state is touched.
    bpy.context.view_layer.update()
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.context.view_layer.update()
    return root
