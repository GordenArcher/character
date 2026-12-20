# Palette swatches are written as sRGB hex like CSS colors, but Blender shader
# sockets expect scene-linear values. Converting in one place keeps the hex
# constants predictable in both viewport and render.
def srgb_channel_to_linear(value):
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


# Kept separate from the channel conversion so palette code only deals with
# hex strings while tests can still exercise the transfer curve directly.
def hex_to_linear_rgba(hex_color):
    digits = hex_color.lstrip("#")
    channels = [int(digits[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(srgb_channel_to_linear(c) for c in channels) + (1.0,)
