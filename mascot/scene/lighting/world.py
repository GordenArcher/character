import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX

WORLD_NAME = DATA_PREFIX + "World"

# The world is split by Light Path > Is Camera Ray. Lighting rays get a dim,
# slightly cool ambient fill so shadow sides keep detail on the white body;
# camera rays see the pale near-white backdrop from the sketch. Sharing one
# bright value would wash out the head shading, and using one dim value would
# leave the icon on dark grey.
WORLD_AMBIENT_HEX = "#B7C3D5"
WORLD_AMBIENT_STRENGTH = 0.45
WORLD_BACKDROP_HEX = "#E9EEF6"
WORLD_BACKDROP_STRENGTH = 1.55


# Reuse the prefixed world instead of creating a new one on every run. Blender
# keeps assigned world datablocks alive, so replacing it would leave the
# previous one as Mascot_World.001 after the second run. Nodes are rebuilt from
# scratch so an older world from a different icon revision cannot keep stale
# links.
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
    light_path.location = (-620, 160)

    ambient = nodes.new("ShaderNodeBackground")
    ambient.location = (-420, 40)
    ambient.label = "Ambient Fill"
    ambient.inputs["Color"].default_value = hex_to_linear_rgba(WORLD_AMBIENT_HEX)
    ambient.inputs["Strength"].default_value = WORLD_AMBIENT_STRENGTH

    backdrop = nodes.new("ShaderNodeBackground")
    backdrop.location = (-420, -120)
    backdrop.label = "Miss Backdrop"
    backdrop.inputs["Color"].default_value = hex_to_linear_rgba(WORLD_BACKDROP_HEX)
    backdrop.inputs["Strength"].default_value = WORLD_BACKDROP_STRENGTH

    # Mix Shader picks input 1 at factor 0 and input 2 at factor 1. Is Camera
    # Ray is 1 only for camera rays, so the backdrop lands in the second slot
    # and the ambient fill in the first.
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (-160, 40)

    output = nodes.new("ShaderNodeOutputWorld")
    output.location = (60, 40)

    links.new(light_path.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(ambient.outputs["Background"], mix.inputs[1])
    links.new(backdrop.outputs["Background"], mix.inputs[2])
    links.new(mix.outputs["Shader"], output.inputs["Surface"])
    return world
