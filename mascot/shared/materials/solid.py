import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.materials.principled import find_principled, set_principled
from mascot.shared.naming.identity import DATA_PREFIX


# Shared setup for flat-color materials such as sclera, glints and future
# accessories. The painted skin and hair materials build richer custom node
# graphs under head/materials; flat parts differ only in finish values passed
# through extra_inputs. Base color uses the same linear conversion as the
# viewport color so rendered and solid-view versions agree.
def make_solid_material(name, hex_color, roughness, extra_inputs=None):
    color = hex_to_linear_rgba(hex_color)
    material = bpy.data.materials.new(DATA_PREFIX + name)
    material.use_nodes = True
    material.diffuse_color = color

    bsdf = find_principled(material.node_tree.nodes)
    values = {
        "Base Color": color,
        "Metallic": 0.0,
        "Roughness": roughness,
    }
    if extra_inputs:
        values.update(extra_inputs)
    set_principled(bsdf, values)
    return material
