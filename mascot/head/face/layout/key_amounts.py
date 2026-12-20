# Keeping key strengths here lets expressions be retuned without touching mesh
# topology. On this vertical -Y face, Blink and Squint squash eye Z around each
# eye's own center; a little X gain widens the squash into a closed-lid line.
BLINK_Z_SCALE = 0.10
BLINK_X_GAIN = 1.02
SQUINT_Z_SCALE = 0.50
SQUINT_X_GAIN = 1.02

# MouthOpen drops the lower lip in Z and lifts the upper lip slightly. The
# larger lower bias makes the jaw travel farther, which reads as an opening
# mouth rather than a vertically scaled copy of the closed smile; corners stay
# pinned through their shared tip vertices.
MOUTH_OPEN_DROP = 0.105
MOUTH_OPEN_LIFT = 0.020
MOUTH_OPEN_FALLOFF = 0.55
MOUTH_OPEN_LOWER_BIAS = 1.15
MOUTH_OPEN_UPPER_BIAS = 1.4

# Smile lifts and widens only the corners with a u^2 weight, leaving the center
# planted. The neutral mouth already curves up softly, so a modest lift turns
# it into a clear grin that stays additive with MouthOpen.
SMILE_CORNER_LIFT = 0.042
SMILE_CORNER_WIDEN = 0.018
