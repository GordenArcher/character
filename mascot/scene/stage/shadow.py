from math import cos, pi, sin

import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX

SHADOW_NAME = "Mascot_Shadow"
SHADOW_MATERIAL_NAME = "Mat_Shadow"

# The reference grounds the mascot with a soft grey oval, not a physical floor.
# A blob shadow keeps that look without a giant lit plane whose far side falls
# off into a dark gradient under area lights. The disc is wider than the feet and
# shifted toward the camera so the oval visibly spills around both soles
# instead of hiding behind them and showing only as a thin strip between feet.
SHADOW_CENTER = (-0.02, -0.10, 0.002)
SHADOW_RADIUS_X = 0.72
SHADOW_RADIUS_Y = 0.45
SHADOW_SEGMENTS = 64
SHADOW_INK_HEX = "#1A202B"
SHADOW_CENTER_MASK = 0.46
SHADOW_SOLID_RADIUS = 0.52


# Radial alpha is computed in normalized ellipse space: Generated XY maps the
# disc bounds to 0..1, so centering at 0.5 and doubling gives radius 0 at the
# center and 1 at the ellipse edge. A three-stop ColorRamp holds the mask at
# SHADOW_CENTER_MASK out to SHADOW_SOLID_RADIUS, then fades to zero at the rim.
# A simple center-to-edge fade was invisible because the feet cover the opaque
# middle, leaving only a faint strip between them; the solid plateau lets the
# oval spill out around both soles like the sketch. The mask mixes a dark
# emission shader over a Transparent BSDF, which keeps the shadow independent
# of studio lights and avoids warm tinting from the key.
def make_shadow_material():
    material = bpy.data.materials.new(DATA_PREFIX + SHADOW_MATERIAL_NAME)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()

    texture = nodes.new("ShaderNodeTexCoord")
    texture.location = (-980, 60)
    separate = nodes.new("ShaderNodeSeparateXYZ")
    separate.location = (-800, 60)
    links.new(texture.outputs["Generated"], separate.inputs["Vector"])

    def centered_axis(axis_socket, y_location, x_location):
        subtract = nodes.new("ShaderNodeMath")
        subtract.operation = "SUBTRACT"
        subtract.location = (x_location, y_location)
        subtract.inputs[1].default_value = 0.5
        links.new(axis_socket, subtract.inputs[0])

        double = nodes.new("ShaderNodeMath")
        double.operation = "MULTIPLY"
        double.location = (x_location + 150, y_location)
        double.inputs[1].default_value = 2.0
        links.new(subtract.outputs[0], double.inputs[0])
        return double.outputs[0]

    x_radius = centered_axis(separate.outputs["X"], 140, -620)
    y_radius = centered_axis(separate.outputs["Y"], -20, -620)

    combine = nodes.new("ShaderNodeCombineXYZ")
    combine.location = (-300, 60)
    links.new(x_radius, combine.inputs["X"])
    links.new(y_radius, combine.inputs["Y"])
    combine.inputs["Z"].default_value = 0.0

    length = nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    length.location = (-120, 60)
    links.new(combine.outputs["Vector"], length.inputs[0])

    mask = nodes.new("ShaderNodeValToRGB")
    mask.location = (40, 110)
    mask.label = "Soft Oval Falloff"
    mask.color_ramp.interpolation = "EASE"
    mask.color_ramp.elements[0].position = 0.0
    mask.color_ramp.elements[0].color = (
        SHADOW_CENTER_MASK,
        SHADOW_CENTER_MASK,
        SHADOW_CENTER_MASK,
        1.0,
    )
    mask.color_ramp.elements[1].position = 1.0
    mask.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    plateau = mask.color_ramp.elements.new(SHADOW_SOLID_RADIUS)
    plateau.color = (
        SHADOW_CENTER_MASK,
        SHADOW_CENTER_MASK,
        SHADOW_CENTER_MASK,
        1.0,
    )
    links.new(length.outputs["Value"], mask.inputs[0])

    transparent = nodes.new("ShaderNodeBsdfTransparent")
    transparent.location = (40, -220)

    emission = nodes.new("ShaderNodeEmission")
    emission.location = (40, -340)
    emission.inputs["Color"].default_value = hex_to_linear_rgba(SHADOW_INK_HEX)
    emission.inputs["Strength"].default_value = 1.0

    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (300, 40)
    links.new(mask.outputs["Color"], mix.inputs[0])
    links.new(transparent.outputs["BSDF"], mix.inputs[1])
    links.new(emission.outputs["Emission"], mix.inputs[2])

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (500, 40)
    links.new(mix.outputs["Shader"], output.inputs["Surface"])

    # EEVEE Next (4.2+) and 5.x use surface_render_method; 4.0 and 4.1 still
    # use blend_method. Setting whichever exists keeps alpha blending working
    # across Blender 4.x without a version-number branch.
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    else:
        material.blend_method = "BLEND"
    if hasattr(material, "shadow_method"):
        material.shadow_method = "NONE"
    material.diffuse_color = hex_to_linear_rgba(SHADOW_INK_HEX)[:3] + (0.35,)
    return material


# A triangle-fan ellipse is enough because the material carries all the visual
# softness. The disc stays parented to PetRoot so moving the icon rig keeps the
# shadow under the feet, and its z offset of 0.002 clears the soles at z=0.
def build_shadow(collection, root):
    vertices = [(0.0, 0.0, 0.0)]
    for segment in range(SHADOW_SEGMENTS):
        angle = 2.0 * pi * segment / SHADOW_SEGMENTS
        vertices.append(
            (
                SHADOW_RADIUS_X * cos(angle),
                SHADOW_RADIUS_Y * sin(angle),
                0.0,
            )
        )
    faces = [
        (0, 1 + segment, 1 + (segment + 1) % SHADOW_SEGMENTS)
        for segment in range(SHADOW_SEGMENTS)
    ]

    mesh = bpy.data.meshes.new(DATA_PREFIX + "ShadowMesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(make_shadow_material())
    mesh.update()

    shadow = bpy.data.objects.new(SHADOW_NAME, mesh)
    collection.objects.link(shadow)
    shadow.location = SHADOW_CENTER
    shadow.parent = root
    return shadow
