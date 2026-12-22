import bpy

from mascot.shared.naming.identity import ROOT_DISPLAY_SIZE, ROOT_NAME


# MaeFemi is created at the world origin, which is the base of the normalized
# bust: the embedded head cage already has its bust cut at z=0. Camera, lights
# and world setup stay centered on this origin and parent to MaeFemi, so moving
# the root moves the entire portrait rig together. The display size stays
# small because the portrait lives in sub-meter units.
def create_character_root(collection):
    root = bpy.data.objects.new(ROOT_NAME, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = ROOT_DISPLAY_SIZE
    collection.objects.link(root)
    return root
