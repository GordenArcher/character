import bpy

from mascot.body.arms.arms import build_arms
from mascot.body.legs.legs import build_legs
from mascot.body.torso.torso import build_torso
from mascot.head.face.assembly.face import build_face
from mascot.head.shell.antenna import build_antenna
from mascot.head.shell.ears import build_ears
from mascot.head.shell.head import build_head
from mascot.scene.camera.portrait import create_icon_camera
from mascot.scene.cleanup.rebuild import clear_previous_build
from mascot.scene.cleanup.startup import clear_stock_startup_objects
from mascot.scene.lighting.lights import create_studio_lights
from mascot.scene.lighting.world import configure_studio_world
from mascot.scene.root.pet_root import create_pet_root
from mascot.scene.session.object_mode import ensure_object_mode
from mascot.scene.stage.shadow import build_shadow
from mascot.shared.materials.solid import make_solid_material
from mascot.shared.naming.identity import COLLECTION_NAME
from mascot.shared.palette.finish import (
    EYE_COAT_ROUGHNESS,
    EYE_COAT_WEIGHT,
    EYE_ROUGHNESS,
    EYE_SPECULAR,
    INK_ROUGHNESS,
    INK_SPECULAR,
    WHITE_COAT_ROUGHNESS,
    WHITE_COAT_WEIGHT,
    WHITE_ROUGHNESS,
    WHITE_SPECULAR,
)
from mascot.shared.palette.swatches import (
    COLOR_BODY_WHITE,
    COLOR_EYE_ORANGE,
    COLOR_INK_CHARCOAL,
)


# Build order matters: materials first, then Head and a view-layer update so
# its world matrix is valid before deriving the parent inverse shared by Face,
# ears and antenna. Body masses come next, then the stage. PetRoot is selected
# last so the first viewport transform moves the whole icon rig rather than a
# single facial feature.
def build_mascot():
    ensure_object_mode()
    clear_stock_startup_objects()
    clear_previous_build()

    scene = bpy.context.scene
    collection = bpy.data.collections.new(COLLECTION_NAME)
    scene.collection.children.link(collection)
    root = create_pet_root(collection)

    white_material = make_solid_material(
        "Mat_Body_White",
        COLOR_BODY_WHITE,
        WHITE_ROUGHNESS,
        {
            "Specular IOR Level": WHITE_SPECULAR,
            "Coat Weight": WHITE_COAT_WEIGHT,
            "Coat Roughness": WHITE_COAT_ROUGHNESS,
        },
    )
    # Low roughness plus a half coat weight gives the orange eyes a wet
    # catchlight that reads clearly against the satin white head.
    eye_material = make_solid_material(
        "Mat_Eye_Orange",
        COLOR_EYE_ORANGE,
        EYE_ROUGHNESS,
        {
            "Specular IOR Level": EYE_SPECULAR,
            "Coat Weight": EYE_COAT_WEIGHT,
            "Coat Roughness": EYE_COAT_ROUGHNESS,
        },
    )
    ink_material = make_solid_material(
        "Mat_Ink_Charcoal",
        COLOR_INK_CHARCOAL,
        INK_ROUGHNESS,
        {"Specular IOR Level": INK_SPECULAR},
    )

    head = build_head(collection, root, white_material)
    bpy.context.view_layer.update()
    head_inverse = head.matrix_world.inverted()

    build_torso(collection, root, white_material)
    build_legs(collection, root, white_material)
    build_arms(collection, root, white_material)

    # Everything attached to the head shares one inverse matrix computed after
    # the head is in its final location. That keeps world-space mesh data exact
    # now while still following any later Head move or tilt.
    build_ears(collection, head, head_inverse, white_material)
    build_antenna(collection, head, head_inverse, ink_material, white_material)
    build_face(collection, head, head_inverse, eye_material, ink_material)

    # The shadow blob is a shader-only stage disc, not a lit floor. It keeps
    # the reference's soft grey oval under the feet while the world supplies
    # a clean near-white backdrop.
    build_shadow(collection, root)
    configure_studio_world(scene)
    create_icon_camera(scene, collection, root)
    create_studio_lights(collection, root)

    # Leaving PetRoot active means the first drag or rotate in the viewport
    # moves the whole mascot instead of picking a random facial feature. The
    # loop also clears the camera and lights linked just above.
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    root.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.context.view_layer.update()

    return root
