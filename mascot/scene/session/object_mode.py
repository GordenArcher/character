import bpy


# Direct data writes ignore edit-mode selection state, so an open edit session
# has to be closed first. This is a no-op when run from Object Mode. The mode
# operator still needs an active object, hence the None check.
def ensure_object_mode():
    active = bpy.context.view_layer.objects.active
    if active is not None and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
