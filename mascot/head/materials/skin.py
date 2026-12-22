import bpy

from mascot.head.base.shaping import LIP_CZ, LIP_H, LIP_X
from mascot.shared.color.linear import hex_to_linear_rgba
from mascot.shared.naming.identity import DATA_PREFIX
from mascot.shared.palette.finish import (
    CLOTH_ROUGHNESS,
    COLLAR_ROUGHNESS,
    LASH_ROUGHNESS,
    LIP_ROUGHNESS,
    SKIN_ROUGHNESS,
    SKIN_SPECULAR,
    SKIN_SUBSURFACE_WEIGHT,
)
from mascot.shared.palette.swatches import (
    COLOR_BROW_BLACK,
    COLOR_CLOTH_TEAL,
    COLOR_COLLAR_GOLD,
    COLOR_LASH_BLACK,
    COLOR_LIP_BERRY,
    COLOR_SKIN_BLUSH,
    COLOR_SKIN_LIGHT,
    COLOR_SKIN_SHADOW,
)

SKIN_MATERIAL_NAME = "Mat_Skin_Makeup"

# Analytic face-paint geometry. The masks use Object coordinates from the
# normalized head cage, so they stay sharp at any resolution and need no UV
# image. Values are in final portrait units: eye centers near (+/-0.0645,
# 0.5146), brows above, crew-neck collar hugging the shoulder slope.
SKIN_NOISE_SCALE = 14.0
SKIN_NOISE_DETAIL = 3.0
SKIN_RAMP_SHADOW = 0.30
SKIN_RAMP_LIGHT = 0.78
SKIN_BUMP_SCALE = 180.0
SKIN_BUMP_STRENGTH = 0.06
SKIN_BUMP_DISTANCE = 0.0016

# Soft cheek flush: an elliptical Gaussian-like falloff centered over each
# cheekbone, mixed in at low strength so the face reads warm and alive without
# looking like painted circles. The front gate keeps it off the back of the head.
BLUSH_CENTER_X = 0.135
BLUSH_CENTER_Z = 0.437
BLUSH_RADIUS_X = 0.072
BLUSH_RADIUS_Z = 0.055
BLUSH_STRENGTH = 0.30

BROW_CENTER_X = 0.060
BROW_CENTER_Z = 0.573
BROW_CURVE = 0.022
BROW_CURVE_SPAN = 0.045
BROW_INNER_HEIGHT = 0.0090
BROW_HEIGHT_LOSS = 0.0050

LASH_EYE_X = 0.0645
LASH_EYE_Z = 0.5146
LASH_ARCH = 0.0115
LASH_ARCH_SPAN = 0.033
LASH_HALF_HEIGHT = 0.0046
LASH_FADE_SPAN = 0.038
LASH_WING_START = 0.026
LASH_WING_RISE = 0.42
LASH_WING_LENGTH = 0.030
LASH_WING_THICKNESS = 0.0032

CLOTH_TOP_Z = 0.198
CLOTH_SLOPE_Z = 0.058
CLOTH_EDGE_SOFTNESS = 0.004
COLLAR_TRIM_OFFSET = 0.008
COLLAR_TRIM_HALF_WIDTH = 0.006


# Node helpers keep the procedural makeup readable. Each helper writes into
# one existing graph and picks sockets by name and type because Blender's Mix
# node exposes several same-named sockets for float, vector and color modes.
def _socket(node, name, value, socket_type=None):
    if isinstance(name, int):
        target = node.inputs[name]
        if isinstance(value, (int, float)):
            target.default_value = value
        else:
            _link_into(node.id_data, value, target)
        return target
    for candidate in node.inputs:
        if candidate.name == name and (
            socket_type is None or candidate.type == socket_type
        ):
            if isinstance(value, (int, float)):
                candidate.default_value = value
            elif isinstance(value, tuple):
                candidate.default_value = value
            else:
                _link_into(node.id_data, value, candidate)
            return candidate
    raise KeyError(name)


# Routes a link through the node's tree so socket helpers can accept either a
# constant or an upstream output without every call site branching on type.
def _link_into(node_tree, source, target):
    node_tree.links.new(source, target)


# Color-mode Mix node: factor blends A into B and the RGBA output feeds the
# next makeup layer in the chain.
def _mix_color(node_tree, factor, color_a, color_b):
    node = node_tree.nodes.new("ShaderNodeMix")
    node.data_type = "RGBA"
    node.blend_type = "MIX"
    node.clamp_factor = True
    _socket(node, "Factor", factor)
    _socket(node, "A", color_a, "RGBA")
    _socket(node, "B", color_b, "RGBA")
    return next(sock for sock in node.outputs if sock.type == "RGBA")


# Float-mode Mix node used to blend skin, lip, lash, cloth and trim roughness.
def _mix_float(node_tree, factor, value_a, value_b):
    node = node_tree.nodes.new("ShaderNodeMix")
    node.data_type = "FLOAT"
    node.clamp_factor = True
    _socket(node, "Factor", factor)
    _socket(node, "A", value_a, "VALUE")
    _socket(node, "B", value_b, "VALUE")
    return next(sock for sock in node.outputs if sock.type == "VALUE")


# Scalar Math node wrapper: every mask expression is built from these so the
# graph stays explicit and readable without hand-wiring socket names.
def _math(node_tree, operation, value_a, value_b=None):
    node = node_tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    _socket(node, 0, value_a)
    if value_b is not None:
        _socket(node, 1, value_b)
    return node.outputs[0]


# Map Range in SMOOTHSTEP mode gives clamped soft mask edges in one node.
def _smoothstep(node_tree, edge0, edge1, value):
    node = node_tree.nodes.new("ShaderNodeMapRange")
    node.interpolation_type = "SMOOTHSTEP"
    node.clamp = True
    _socket(node, "Value", value)
    _socket(node, "From Min", edge0)
    _socket(node, "From Max", edge1)
    _socket(node, "To Min", 0.0)
    _socket(node, "To Max", 1.0)
    return node.outputs["Result"]


# Combines the left and right eyeliner arc/wing masks for the shared lash mask.
def _max(node_tree, value_a, value_b):
    return _math(node_tree, "MAXIMUM", value_a, value_b)


# Builds one ShaderNodeTree that paints skin, lips, brows, eyeliner and the
# teal top directly from Object coordinates. Node masks beat vertex colors on
# this cage because the 3k base vertices are too sparse for crisp lash lines;
# evaluating analytic shapes per pixel keeps makeup smooth even at 4K.
def make_skin_material():
    material = bpy.data.materials.new(DATA_PREFIX + SKIN_MATERIAL_NAME)
    material.use_nodes = True
    tree = material.node_tree
    nodes = tree.nodes
    links = tree.links
    bsdf = nodes.get("Principled BSDF")

    coords = nodes.new("ShaderNodeTexCoord")
    separate = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Object"], separate.inputs[0])
    x_value = separate.outputs["X"]
    y_value = separate.outputs["Y"]
    z_value = separate.outputs["Z"]
    abs_x = _math(tree, "ABSOLUTE", x_value)

    # Front-of-face gate keeps painted features from wrapping onto the back of
    # the head where a flat X/Z projection would overlap them.
    front = _math(tree, "SUBTRACT", 1.0, _smoothstep(tree, -0.14, -0.08, y_value))

    # Lips: soft superellipse with slightly lifted corners.
    x_norm = _math(tree, "DIVIDE", abs_x, LIP_X)
    lip_center = _math(
        tree, "ADD", LIP_CZ, _math(tree, "MULTIPLY", _math(tree, "MULTIPLY", x_norm, x_norm), 0.004)
    )
    lip_z_norm = _math(
        tree, "DIVIDE", _math(tree, "ABSOLUTE", _math(tree, "SUBTRACT", z_value, lip_center)), LIP_H
    )
    lip_shape = _math(
        tree,
        "SUBTRACT",
        1.0,
        _math(
            tree,
            "POWER",
            _math(
                tree,
                "ADD",
                _math(tree, "POWER", x_norm, 2.4),
                _math(tree, "POWER", lip_z_norm, 2.2),
            ),
            1.0 / 2.2,
        ),
    )
    lip_mask = _math(tree, "MULTIPLY", _smoothstep(tree, 0.03, 0.20, lip_shape), front)

    # Brows: tapered arch above each eye, shaped by a quadratic center line.
    brow_dx = _math(tree, "DIVIDE", _math(tree, "SUBTRACT", abs_x, BROW_CENTER_X), BROW_CURVE_SPAN)
    brow_center = _math(
        tree, "SUBTRACT", BROW_CENTER_Z, _math(tree, "MULTIPLY", _math(tree, "MULTIPLY", brow_dx, brow_dx), BROW_CURVE)
    )
    brow_height = _math(
        tree,
        "SUBTRACT",
        BROW_INNER_HEIGHT,
        _math(tree, "MULTIPLY", _smoothstep(tree, 0.030, 0.110, abs_x), BROW_HEIGHT_LOSS),
    )
    brow_band = _math(
        tree,
        "SUBTRACT",
        1.0,
        _smoothstep(
            tree,
            0.45,
            1.0,
            _math(tree, "DIVIDE", _math(tree, "ABSOLUTE", _math(tree, "SUBTRACT", z_value, brow_center)), brow_height),
        ),
    )
    brow_fade = _math(
        tree,
        "MULTIPLY",
        _smoothstep(tree, 0.012, 0.026, abs_x),
        _math(tree, "SUBTRACT", 1.0, _smoothstep(tree, 0.100, 0.114, abs_x)),
    )
    brow_mask = _math(tree, "MULTIPLY", _math(tree, "MULTIPLY", brow_band, brow_fade), front)

    # Eyeliner/lashes: upper lid arcs plus short upward outer wings.
    lash_mask = None
    for eye_x, outer in ((-LASH_EYE_X, -1.0), (LASH_EYE_X, 1.0)):
        dx = _math(tree, "SUBTRACT", x_value, eye_x)
        adx = _math(tree, "ABSOLUTE", dx)
        dx_norm = _math(tree, "DIVIDE", dx, LASH_ARCH_SPAN)
        line_z = _math(
            tree, "ADD", LASH_EYE_Z, _math(tree, "MULTIPLY", _math(tree, "SUBTRACT", 1.0, _math(tree, "MULTIPLY", dx_norm, dx_norm)), LASH_ARCH)
        )
        half_height = _math(
            tree,
            "ADD",
            _math(
                tree,
                "MULTIPLY",
                _math(tree, "SUBTRACT", 1.0, _math(tree, "POWER", _math(tree, "DIVIDE", adx, LASH_FADE_SPAN), 1.5)),
                LASH_HALF_HEIGHT,
            ),
            0.0012,
        )
        line_weight = _math(
            tree,
            "SUBTRACT",
            1.0,
            _smoothstep(
                tree,
                0.55,
                1.0,
                _math(tree, "DIVIDE", _math(tree, "ABSOLUTE", _math(tree, "SUBTRACT", z_value, line_z)), half_height),
            ),
        )
        line_fade = _math(tree, "SUBTRACT", 1.0, _smoothstep(tree, 0.030, 0.038, adx))
        arc_mask = _math(tree, "MULTIPLY", _math(tree, "MULTIPLY", line_weight, line_fade), front)

        outward = _math(tree, "MULTIPLY", dx, outer)
        wing_z = _math(
            tree,
            "ADD",
            LASH_EYE_Z,
            _math(tree, "ADD", LASH_ARCH, _math(tree, "MULTIPLY", _math(tree, "SUBTRACT", outward, LASH_WING_START), LASH_WING_RISE)),
        )
        wing_height = _math(
            tree,
            "ADD",
            _math(
                tree,
                "MULTIPLY",
                _math(
                    tree,
                    "SUBTRACT",
                    1.0,
                    _math(tree, "DIVIDE", _math(tree, "SUBTRACT", outward, LASH_WING_START), LASH_WING_LENGTH),
                ),
                LASH_WING_THICKNESS,
            ),
            0.0007,
        )
        wing_band = _math(
            tree,
            "SUBTRACT",
            1.0,
            _smoothstep(
                tree,
                0.5,
                1.0,
                _math(tree, "DIVIDE", _math(tree, "ABSOLUTE", _math(tree, "SUBTRACT", z_value, wing_z)), wing_height),
            ),
        )
        wing_fade = _math(
            tree,
            "MULTIPLY",
            _smoothstep(tree, 0.022, 0.030, outward),
            _math(tree, "SUBTRACT", 1.0, _smoothstep(tree, 0.044, 0.056, outward)),
        )
        wing_mask = _math(tree, "MULTIPLY", _math(tree, "MULTIPLY", wing_band, wing_fade), front)
        eye_lash = _max(tree, arc_mask, wing_mask)
        lash_mask = eye_lash if lash_mask is None else _max(tree, lash_mask, eye_lash)

    # Teal top with a gold collar line: crew neckline drops toward the shoulders.
    collar_line = _math(
        tree,
        "SUBTRACT",
        CLOTH_TOP_Z,
        _math(tree, "MULTIPLY", _smoothstep(tree, 0.075, 0.270, abs_x), CLOTH_SLOPE_Z),
    )
    cloth_mask = _math(
        tree,
        "SUBTRACT",
        1.0,
        _smoothstep(
            tree,
            _math(tree, "SUBTRACT", collar_line, CLOTH_EDGE_SOFTNESS),
            _math(tree, "ADD", collar_line, CLOTH_EDGE_SOFTNESS),
            z_value,
        ),
    )
    trim_mask = _math(
        tree,
        "MULTIPLY",
        _math(
            tree,
            "SUBTRACT",
            1.0,
            _smoothstep(
                tree,
                0.002,
                COLLAR_TRIM_HALF_WIDTH,
                _math(
                    tree,
                    "ABSOLUTE",
                    _math(tree, "SUBTRACT", z_value, _math(tree, "SUBTRACT", collar_line, COLLAR_TRIM_OFFSET)),
                ),
            ),
        ),
        cloth_mask,
    )

    # Skin tone: a low-frequency noise blends fair warm-brown tones so the
    # complexion stays dimensional without washing out toward pale beige.
    skin_noise = nodes.new("ShaderNodeTexNoise")
    skin_noise.inputs["Scale"].default_value = SKIN_NOISE_SCALE
    skin_noise.inputs["Detail"].default_value = SKIN_NOISE_DETAIL
    links.new(coords.outputs["Object"], skin_noise.inputs["Vector"])
    skin_ramp = nodes.new("ShaderNodeValToRGB")
    skin_ramp.color_ramp.elements[0].position = SKIN_RAMP_SHADOW
    skin_ramp.color_ramp.elements[0].color = hex_to_linear_rgba(COLOR_SKIN_SHADOW)
    skin_ramp.color_ramp.elements[1].position = SKIN_RAMP_LIGHT
    skin_ramp.color_ramp.elements[1].color = hex_to_linear_rgba(COLOR_SKIN_LIGHT)
    links.new(skin_noise.outputs["Fac"], skin_ramp.inputs[0])

    blush_x = _math(
        tree,
        "DIVIDE",
        _math(tree, "SUBTRACT", abs_x, BLUSH_CENTER_X),
        BLUSH_RADIUS_X,
    )
    blush_z = _math(
        tree,
        "DIVIDE",
        _math(tree, "SUBTRACT", z_value, BLUSH_CENTER_Z),
        BLUSH_RADIUS_Z,
    )
    blush_radius = _math(
        tree,
        "POWER",
        _math(
            tree,
            "ADD",
            _math(tree, "POWER", blush_x, 2.0),
            _math(tree, "POWER", blush_z, 2.0),
        ),
        0.5,
    )
    blush_mask = _math(
        tree,
        "MULTIPLY",
        _math(
            tree,
            "MULTIPLY",
            _math(tree, "SUBTRACT", 1.0, _smoothstep(tree, 0.15, 1.0, blush_radius)),
            front,
        ),
        BLUSH_STRENGTH,
    )
    skin_tone = _mix_color(
        tree, blush_mask, skin_ramp.outputs["Color"], hex_to_linear_rgba(COLOR_SKIN_BLUSH)
    )

    base_color = _mix_color(tree, lip_mask, skin_tone, hex_to_linear_rgba(COLOR_LIP_BERRY))
    base_color = _mix_color(tree, lash_mask, base_color, hex_to_linear_rgba(COLOR_LASH_BLACK))
    base_color = _mix_color(tree, brow_mask, base_color, hex_to_linear_rgba(COLOR_BROW_BLACK))
    base_color = _mix_color(tree, cloth_mask, base_color, hex_to_linear_rgba(COLOR_CLOTH_TEAL))
    base_color = _mix_color(tree, trim_mask, base_color, hex_to_linear_rgba(COLOR_COLLAR_GOLD))
    links.new(base_color, bsdf.inputs["Base Color"])

    roughness = _mix_float(tree, lip_mask, SKIN_ROUGHNESS, LIP_ROUGHNESS)
    roughness = _mix_float(tree, _max(tree, lash_mask, brow_mask), roughness, LASH_ROUGHNESS)
    roughness = _mix_float(tree, cloth_mask, roughness, CLOTH_ROUGHNESS)
    roughness = _mix_float(tree, trim_mask, roughness, COLLAR_ROUGHNESS)
    links.new(roughness, bsdf.inputs["Roughness"])
    _socket(bsdf, "Specular IOR Level", SKIN_SPECULAR)

    # Fine procedural pores give the smooth mesh a hint of skin tooth without
    # needing a texture map; the same bump also breaks up the top fabric.
    bump_noise = nodes.new("ShaderNodeTexNoise")
    bump_noise.inputs["Scale"].default_value = SKIN_BUMP_SCALE
    bump_noise.inputs["Detail"].default_value = 2.0
    links.new(coords.outputs["Object"], bump_noise.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    _socket(bump, "Strength", SKIN_BUMP_STRENGTH)
    _socket(bump, "Distance", SKIN_BUMP_DISTANCE)
    links.new(bump_noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if bsdf.inputs.get("Subsurface Weight"):
        _socket(bsdf, "Subsurface Weight", SKIN_SUBSURFACE_WEIGHT)
        _socket(bsdf, "Subsurface Radius", (0.35, 0.14, 0.08))
    return material
