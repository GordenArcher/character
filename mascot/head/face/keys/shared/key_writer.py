# from_mix=False builds every key from Basis rather than the current mix.
# Without it, adding Squint after Smile would bake Smile's delta into Squint and
# both keys would double-apply whenever an animator drove them together.
# Sliders are clamped to 0..1 because every expression was authored to peak at
# its Basis-to-target deformation; overshoot is not tested.
def add_shape_key(face_obj, name, source_coords, modifications):
    key = face_obj.shape_key_add(name=name, from_mix=False)
    key.value = 0.0
    key.slider_min = 0.0
    key.slider_max = 1.0
    for index, base_co in enumerate(source_coords):
        key.data[index].co = modifications.get(index, base_co)
    return key
