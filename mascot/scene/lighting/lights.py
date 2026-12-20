import bpy
from mathutils import Vector

from mascot.shared.naming.identity import DATA_PREFIX

# Studio setup for a white character: a warm key from upper front-left models
# the head and torso and casts the soft floor shadow, a cool fill from the
# right opens the shadow side, and a rear rim separates the white silhouette
# from the pale backdrop. Disk shapes give round highlights on the glossy
# orange eyes. Short labels are paired with the Mascot_ prefix below so object
# and light-data names stay distinct.
LIGHT_SPECS = (
    ("KeyLight", (-3.2, -4.4, 5.2), 600.0, 4.0, (1.00, 0.96, 0.90)),
    ("FillLight", (4.0, -2.8, 2.8), 240.0, 5.0, (0.84, 0.91, 1.00)),
    ("RimLight", (2.2, 3.4, 4.4), 360.0, 3.5, (0.88, 0.92, 1.00)),
)
LIGHT_TARGET = (0.0, 0.0, 1.25)


# Every light is parented to PetRoot along with the character, floor and
# camera, keeping one transform root for the whole icon rig. Moving PetRoot
# therefore moves the stage with the mascot instead of changing the lighting
# or framing. Prefixed light datablock names let rerun cleanup remove orphaned
# lights without touching unrelated lights in the file.
def create_studio_lights(collection, root):
    target = Vector(LIGHT_TARGET)
    created = []
    for short_name, location, energy, size, color in LIGHT_SPECS:
        light_data = bpy.data.lights.new(
            DATA_PREFIX + short_name + "Data", "AREA"
        )
        light_data.energy = energy
        light_data.shape = "DISK"
        light_data.size = size
        light_data.color = color
        light_data.use_shadow = True

        light = bpy.data.objects.new(DATA_PREFIX + short_name, light_data)
        collection.objects.link(light)
        light.location = location
        light.rotation_euler = (target - Vector(location)).to_track_quat(
            "-Z", "Y"
        ).to_euler()
        light.parent = root
        created.append(light)
    return created
