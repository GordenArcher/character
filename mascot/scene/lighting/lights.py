import bpy
from mathutils import Vector

from mascot.shared.naming.identity import DATA_PREFIX

# Portrait lighting tuned for fair warm-brown skin, blue eyes and black hair. The
# warm key from upper front-left shapes the face and adds eye catchlights; the
# lower right fill opens the jaw shadow; the rear rim separates dark hair from
# the slate backdrop. Disk shapes keep highlights round and soft. Energies are
# much lower than a full-scene setup because this bust is only 0.74 units tall
# and the lights sit about two units away.
LIGHT_SPECS = (
    ("KeyLight", (-1.10, -1.80, 1.70), 120.0, 1.70, (1.00, 0.95, 0.90)),
    ("FillLight", (1.50, -1.30, 0.90), 55.0, 2.00, (0.86, 0.92, 1.00)),
    ("RimLight", (0.80, 1.40, 1.50), 130.0, 1.50, (0.90, 0.94, 1.00)),
)
LIGHT_TARGET = (0.0, 0.0, 0.455)


# Every light parents to MaeFemi along with the character and camera, giving
# the portrait one transform root. Moving the root carries the studio with the
# character and leaves light ratios unchanged. Prefixed light datablock names
# let rerun cleanup remove orphaned lights without touching unrelated lights.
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
