from math import cos, radians, sin

import bpy
from mathutils import Vector

from mascot.shared.naming.identity import DATA_PREFIX

CAMERA_NAME = "Mascot_Camera"
CAMERA_DATA_NAME = DATA_PREFIX + "CameraData"

# The sketch is drawn in a gentle three-quarter view from the viewer's left,
# so the near left ear and eye read larger. Orthographic projection keeps the
# icon flat and sticker-like, while the -14 degree azimuth gives enough turn
# to show the ear and antenna depth without turning the face away. The small
# 8 degree downward tilt reveals the top of the head and lets the floor fill
# the frame behind the character with no visible horizon.
CAMERA_AZIMUTH_DEGREES = -14.0
CAMERA_ELEVATION_DEGREES = 8.0
CAMERA_DISTANCE = 10.0
CAMERA_TARGET = (-0.02, 0.0, 1.30)
CAMERA_ORTHO_SCALE = 3.0
CAMERA_CLIP_START = 0.1
CAMERA_CLIP_END = 60.0

# Square 1080 output matches an app-icon export. Framing is controlled by the
# orthographic scale, not the distance or resolution, so the character keeps
# the same proportions at any output size.
RENDER_RESOLUTION_X = 1080
RENDER_RESOLUTION_Y = 1080
RENDER_PERCENTAGE = 100

# AgX with medium-high contrast is available throughout Blender 4.x. A small
# positive exposure lifts the off-white materials and near-white backdrop to
# the bright, clean range of the reference while AgX rolls highlights off so
# the head does not clip. The orange eyes and charcoal ink stay saturated.
VIEW_TRANSFORM = "AgX"
VIEW_LOOK = "AgX - Medium High Contrast"
VIEW_EXPOSURE = 0.10


# Camera position is derived from azimuth, elevation and distance so the view
# can be retuned by changing one angle instead of hand-editing XYZ values.
# Parenting to PetRoot keeps the camera locked to the whole icon rig, and
# assigning scene.camera makes F12 render this view without extra setup.
def create_icon_camera(scene, collection, root):
    camera_data = bpy.data.cameras.new(CAMERA_DATA_NAME)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = CAMERA_ORTHO_SCALE
    camera_data.clip_start = CAMERA_CLIP_START
    camera_data.clip_end = CAMERA_CLIP_END

    camera = bpy.data.objects.new(CAMERA_NAME, camera_data)
    collection.objects.link(camera)

    target = Vector(CAMERA_TARGET)
    azimuth = radians(CAMERA_AZIMUTH_DEGREES)
    elevation = radians(CAMERA_ELEVATION_DEGREES)
    offset_direction = Vector(
        (
            sin(azimuth) * cos(elevation),
            -cos(azimuth) * cos(elevation),
            sin(elevation),
        )
    )
    camera.location = target + offset_direction * CAMERA_DISTANCE
    camera.rotation_euler = (-offset_direction).to_track_quat("-Z", "Y").to_euler()
    camera.parent = root

    scene.camera = camera
    scene.render.resolution_x = RENDER_RESOLUTION_X
    scene.render.resolution_y = RENDER_RESOLUTION_Y
    scene.render.resolution_percentage = RENDER_PERCENTAGE
    scene.view_settings.view_transform = VIEW_TRANSFORM
    scene.view_settings.look = VIEW_LOOK
    scene.view_settings.exposure = VIEW_EXPOSURE
    return camera
