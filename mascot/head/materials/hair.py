import bpy

from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX
from mascot.shared.palette.finish import HAIR_ROUGHNESS, HAIR_SPECULAR
from mascot.shared.palette.swatches import COLOR_HAIR_BLACK

HAIR_MATERIAL_NAME = "Mat_Hair_Black"
HAIR_CAP_MATERIAL_NAME = "Mat_Hair_Underlayer"

# Underlayer finish differs from the visible strands on purpose: near-black,
# high roughness and low specular absorb highlights so exposed cap areas read
# as dense shadow between strand families instead of a smooth shiny shell.
HAIR_CAP_COLOR = "#100E14"
HAIR_CAP_HIGHLIGHT = "#211D26"
HAIR_CAP_ROUGHNESS = 0.76
HAIR_CAP_SPECULAR = 0.20
HAIR_CAP_GRAIN_SCALE = 110.0
HAIR_CAP_RAMP_SHADOW = 0.28
HAIR_CAP_RAMP_LIGHT = 0.72
HAIR_CAP_GRAIN_STRENGTH = 0.035
HAIR_CAP_GRAIN_DISTANCE = 0.001

# Hair uses a near-black base with moderate roughness and no clear coat. Earlier
# glossy tests turned every tube into a hard white stripe; soft sheen with a
# fine noise bump reads as many overlapping strands instead. The bump runs at
# high scale on Object coordinates so each lock gets subtle strand grain
# without UVs.
HAIR_BUMP_SCALE = 140.0
HAIR_BUMP_DETAIL = 2.0
HAIR_BUMP_STRENGTH = 0.04
HAIR_BUMP_DISTANCE = 0.0012


# Builds the shared black hair material for the cap and every strand group.
# Keeping one material means overlaps between cap, crown and curtains merge
# into a single hairstyle rather than showing separate shading seams.
def make_hair_material():
    material = bpy.data.materials.new(DATA_PREFIX + HAIR_MATERIAL_NAME)
    material.use_nodes = True
    tree = material.node_tree
    nodes = tree.nodes
    links = tree.links
    bsdf = nodes.get("Principled BSDF")

    bsdf.inputs["Base Color"].default_value = hex_to_linear_rgba(COLOR_HAIR_BLACK)
    bsdf.inputs["Roughness"].default_value = HAIR_ROUGHNESS
    bsdf.inputs["Specular IOR Level"].default_value = HAIR_SPECULAR
    bsdf.inputs["Coat Weight"].default_value = 0.0

    coords = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = HAIR_BUMP_SCALE
    noise.inputs["Detail"].default_value = HAIR_BUMP_DETAIL
    links.new(coords.outputs["Object"], noise.inputs["Vector"])

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = HAIR_BUMP_STRENGTH
    bump.inputs["Distance"].default_value = HAIR_BUMP_DISTANCE
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return material


# Separate matte underlayer material for Hair_Cap. Restrained noise variation
# breaks up exposed shell patches without the artificial parallel ridges of a
# wave texture, while the lower sheen keeps it behind the broad locks.
def make_hair_cap_material():
    material = bpy.data.materials.new(DATA_PREFIX + HAIR_CAP_MATERIAL_NAME)
    material.use_nodes = True
    tree = material.node_tree
    nodes = tree.nodes
    links = tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = HAIR_CAP_ROUGHNESS
    bsdf.inputs["Specular IOR Level"].default_value = HAIR_CAP_SPECULAR
    bsdf.inputs["Coat Weight"].default_value = 0.0

    coordinates = nodes.new("ShaderNodeTexCoord")
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = HAIR_CAP_GRAIN_SCALE
    grain.inputs["Detail"].default_value = 2.0
    links.new(coordinates.outputs["Object"], grain.inputs["Vector"])
    color_ramp = nodes.new("ShaderNodeValToRGB")
    color_ramp.color_ramp.elements[0].position = HAIR_CAP_RAMP_SHADOW
    color_ramp.color_ramp.elements[0].color = hex_to_linear_rgba(HAIR_CAP_COLOR)
    color_ramp.color_ramp.elements[1].position = HAIR_CAP_RAMP_LIGHT
    color_ramp.color_ramp.elements[1].color = hex_to_linear_rgba(HAIR_CAP_HIGHLIGHT)
    links.new(grain.outputs["Fac"], color_ramp.inputs["Fac"])
    links.new(color_ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = HAIR_CAP_GRAIN_STRENGTH
    bump.inputs["Distance"].default_value = HAIR_CAP_GRAIN_DISTANCE
    links.new(grain.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return material
