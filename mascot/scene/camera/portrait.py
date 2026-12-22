from math import cos, radians, sin

import bpy
from mathutils import Vector

from mascot.shared.naming.identity import DATA_PREFIX

CAMERA_NAME = "Mascot_Camera"
CAMERA_DATA_NAME = DATA_PREFIX + "CameraData"

# Front-on portrait framing keeps both halves of the face equally visible while
# the slight downward tilt still shows the crown and nose bridge. Ortho
# projection preserves the character-sheet look without adding perspective
# distortion to the jaw.
CAMERA_AZIMUTH_DEGREES = 0.0
CAMERA_ELEVATION_DEGREES = 3.0
CAMERA_DISTANCE = 5.0
CAMERA_TARGET = (0.0, 0.0, 0.46)
CAMERA_ORTHO_SCALE = 0.90
CAMERA_CLIP_START = 0.05
CAMERA_CLIP_END = 20.0

# Square 1080 output matches an app-icon and character-portrait export.
RENDER_RESOLUTION_X = 1080
RENDER_RESOLUTION_Y = 1080
RENDER_PERCENTAGE = 100

# AgX with medium-high contrast is available throughout Blender 4.x. Neutral
# exposure preserves the calibrated skin ramp and lip depth while keeping the
# brighter blue-gray backdrop from overpowering the black hair.
VIEW_TRANSFORM = "AgX"
VIEW_LOOK = "AgX - Medium High Contrast"
VIEW_EXPOSURE = 0.0


# Camera position derives from azimuth, elevation and distance so composition
# can be retuned from angles instead of hand-edited coordinates. Parenting to
# MaeFemi keeps framing locked when the portrait rig is moved, and assigning
# scene.camera makes F12 render this view immediately.
def create_portrait_camera(scene, collection, root):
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
