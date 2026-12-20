import bpy

from mascot.shared.naming.identity import ROOT_DISPLAY_SIZE, ROOT_NAME


# PetRoot is created at the world origin, which is the character's ground pivot:
# feet rest on z=0, so rotating the root tips the mascot about its feet instead
# of its belly. Camera, lights and floor parent to the same root so moving it
# moves the whole icon rig together. The display size is oversized on purpose
# so the empty stays easy to click when large white meshes surround it.
def create_pet_root(collection):
    root = bpy.data.objects.new(ROOT_NAME, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = ROOT_DISPLAY_SIZE
    collection.objects.link(root)
    return root
