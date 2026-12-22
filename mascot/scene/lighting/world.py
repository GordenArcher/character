import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX
from mascot.shared.palette.swatches import (
    COLOR_AMBIENT_TINT,
    COLOR_BACKDROP_BOTTOM,
    COLOR_BACKDROP_TOP,
)

WORLD_NAME = DATA_PREFIX + "World"

# World does two jobs, split by Light Path > Is Camera Ray. Lighting rays get
# a dim slate ambient fill so the shadow side of the face and hair keeps
# detail without flattening the key. Camera rays see a vertical slate-blue
# gradient built from Window coordinates, bottom darker and top lighter, which
# gives the portrait a studio backdrop without adding any geometry.
WORLD_AMBIENT_STRENGTH = 0.34
BACKDROP_STRENGTH = 0.85


# Reuse the prefixed world instead of creating a new one each run; Blender
# keeps assigned world datablocks alive, so replacing it would leave
# Mascot_World.001 behind. Nodes rebuild from a clean slate so older graph
# versions cannot keep stale links.
def configure_studio_world(scene):
    world = bpy.data.worlds.get(WORLD_NAME)
    if world is None:
        world = bpy.data.worlds.new(WORLD_NAME)

    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()

    light_path = nodes.new("ShaderNodeLightPath")
    light_path.location = (-760, 180)

    ambient = nodes.new("ShaderNodeBackground")
    ambient.label = "Ambient Fill"
    ambient.location = (-480, 80)
    ambient.inputs["Color"].default_value = hex_to_linear_rgba(COLOR_AMBIENT_TINT)
    ambient.inputs["Strength"].default_value = WORLD_AMBIENT_STRENGTH

    coordinates = nodes.new("ShaderNodeTexCoord")
    coordinates.location = (-760, -140)
    separate = nodes.new("ShaderNodeSeparateXYZ")
    separate.location = (-580, -140)
    links.new(coordinates.outputs["Window"], separate.inputs["Vector"])

    gradient = nodes.new("ShaderNodeValToRGB")
    gradient.label = "Vertical Backdrop Gradient"
    gradient.location = (-380, -140)
    gradient.color_ramp.interpolation = "EASE"
    gradient.color_ramp.elements[0].position = 0.0
    gradient.color_ramp.elements[0].color = hex_to_linear_rgba(COLOR_BACKDROP_BOTTOM)
    gradient.color_ramp.elements[1].position = 1.0
    gradient.color_ramp.elements[1].color = hex_to_linear_rgba(COLOR_BACKDROP_TOP)
    links.new(separate.outputs["Y"], gradient.inputs[0])

    backdrop = nodes.new("ShaderNodeBackground")
    backdrop.label = "Camera Backdrop"
    backdrop.location = (-120, -140)
    backdrop.inputs["Strength"].default_value = BACKDROP_STRENGTH
    links.new(gradient.outputs["Color"], backdrop.inputs["Color"])

    # Factor 1 selects input 2. Is Camera Ray is 1 only for camera rays, so the
    # gradient lands in the second slot while lights see the ambient fill.
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (120, 40)
    links.new(light_path.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(ambient.outputs["Background"], mix.inputs[1])
    links.new(backdrop.outputs["Background"], mix.inputs[2])

    output = nodes.new("ShaderNodeOutputWorld")
    output.location = (320, 40)
    links.new(mix.outputs["Shader"], output.inputs["Surface"])
    return world
