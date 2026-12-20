import bpy

from mascot.shared.naming.identity import COLLECTION_NAME, DATA_PREFIX


# The generator is meant to be run repeatedly while tuning proportions.
# Removing only its own collection keeps unrelated scene objects untouched,
# which now includes the generated floor, camera and lights as well as the
# character meshes. Zero-user data with our prefix is cleared too: Blender
# keeps orphan datablocks alive until purge, and without this a second run
# would inherit .001 suffix names even though visible objects were replaced.
def clear_previous_build():
    old_collection = bpy.data.collections.get(COLLECTION_NAME)
    if old_collection is not None:
        # Remove objects first so the view layer never holds a dangling link.
        for obj in list(old_collection.all_objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(old_collection)

    # Camera, light and world datablocks join the purge now that the generator
    # owns a render rig. Worlds still assigned to the scene have a user, so the
    # reused Mascot_World survives its own cleanup; orphan worlds go.
    for datablocks in (
        bpy.data.meshes,
        bpy.data.curves,
        bpy.data.materials,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.worlds,
    ):
        for block in list(datablocks):
            if block.users == 0 and block.name.startswith(DATA_PREFIX):
                datablocks.remove(block)
