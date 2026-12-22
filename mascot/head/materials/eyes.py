import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX
from mascot.shared.palette.finish import (
    GLINT_ROUGHNESS,
    IRIS_COAT_ROUGHNESS,
    IRIS_COAT_WEIGHT,
    IRIS_ROUGHNESS,
    SCLERA_COAT_ROUGHNESS,
    SCLERA_COAT_WEIGHT,
    SCLERA_ROUGHNESS,
)
from mascot.shared.palette.swatches import COLOR_SCLERA

SCLERA_MATERIAL_NAME = "Mat_Eye_White"
IRIS_MATERIAL_NAME = "Mat_Iris_Blue"
GLINT_MATERIAL_NAME = "Mat_Eye_Glint"

# Iris stops are linear RGB tuples ordered by normalized radius, because the
# ramp is evaluated directly on shader color sockets after the sRGB-to-linear
# palette conversion is no longer in the path. Center to edge: black pupil,
# deep navy limbal ring around the pupil, rich blue body, bright mid iris,
# darker navy edge, near-black limbal rim. The abrupt pupil step at 0.34 gives
# a crisp round pupil without a separate pupil mesh.
IRIS_RAMP_STOPS = (
    (0.00, (0.002, 0.002, 0.003, 1.0)),
    (0.33, (0.003, 0.003, 0.005, 1.0)),
    (0.36, (0.015, 0.060, 0.240, 1.0)),
    (0.52, (0.030, 0.190, 0.650, 1.0)),
    (0.72, (0.080, 0.360, 0.920, 1.0)),
    (0.88, (0.020, 0.110, 0.420, 1.0)),
    (1.00, (0.003, 0.020, 0.060, 1.0)),
)


# Warm off-white sclera with a mid-strength coat. The eyeball is mostly hidden
# inside the base head's lids, so the visible sliver needs a gentle gloss and
# just enough coat to pick up the key light without competing with the iris.
def make_sclera_material():
    material = bpy.data.materials.new(DATA_PREFIX + SCLERA_MATERIAL_NAME)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_to_linear_rgba(COLOR_SCLERA)
    bsdf.inputs["Roughness"].default_value = SCLERA_ROUGHNESS
    bsdf.inputs["Coat Weight"].default_value = SCLERA_COAT_WEIGHT
    bsdf.inputs["Coat Roughness"].default_value = SCLERA_COAT_ROUGHNESS
    return material


# Iris material evaluates a radial ColorRamp from Generated coordinates on the
# curved iris cap disc. Generated X and Z span 0..1 across the disc, so
# centering at 0.5 and doubling gives normalized radius 0 at center and 1 at
# the rim. This keeps the pupil, blue gradient and limbal ring resolution
# independent without a painted texture.
def make_iris_material():
    material = bpy.data.materials.new(DATA_PREFIX + IRIS_MATERIAL_NAME)
    material.use_nodes = True
    tree = material.node_tree
    nodes = tree.nodes
    links = tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = IRIS_ROUGHNESS
    bsdf.inputs["Coat Weight"].default_value = IRIS_COAT_WEIGHT
    bsdf.inputs["Coat Roughness"].default_value = IRIS_COAT_ROUGHNESS

    coords = nodes.new("ShaderNodeTexCoord")
    separate = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Generated"], separate.inputs[0])

    def math(operation, value_a, value_b):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        for index, value in enumerate((value_a, value_b)):
            if isinstance(value, (int, float)):
                node.inputs[index].default_value = value
            else:
                links.new(value, node.inputs[index])
        return node.outputs[0]

    dx = math("MULTIPLY", math("SUBTRACT", separate.outputs["X"], 0.5), 2.0)
    dz = math("MULTIPLY", math("SUBTRACT", separate.outputs["Z"], 0.5), 2.0)
    combine = nodes.new("ShaderNodeCombineXYZ")
    links.new(dx, combine.inputs["X"])
    links.new(dz, combine.inputs["Z"])
    length = nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    links.new(combine.outputs[0], length.inputs[0])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    elements = ramp.color_ramp.elements
    elements[0].position = IRIS_RAMP_STOPS[0][0]
    elements[0].color = IRIS_RAMP_STOPS[0][1]
    elements[1].position = IRIS_RAMP_STOPS[-1][0]
    elements[1].color = IRIS_RAMP_STOPS[-1][1]
    for position, color in IRIS_RAMP_STOPS[1:-1]:
        element = elements.new(position)
        element.color = color
    links.new(length.outputs["Value"], ramp.inputs[0])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return material


# Small white glint sphere plus the iris/eye coats give the eye its lively
# cartoon catchlight even when the light angle shifts.
def make_glint_material():
    material = bpy.data.materials.new(DATA_PREFIX + GLINT_MATERIAL_NAME)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = GLINT_ROUGHNESS
    return material
