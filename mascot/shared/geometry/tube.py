import bpy

from mascot.shared.naming.identity import DATA_PREFIX

TUBE_RESOLUTION = 20
TUBE_BEVEL_RESOLUTION = 4


# Bezier curves with circular bevels are the cleanest way to build soft limbs
# and the antenna stem without sculpting. Conversion uses new_from_object so it
# bakes the evaluated tube exactly like Object > Convert > Mesh without relying
# on active selection or the 3D View context. The temporary curve is removed,
# leaving a normal mesh object with its origin at the world origin so callers
# can parent it with a shared inverse matrix.
def bake_bezier_tube(
    collection,
    name,
    points,
    bevel_depth,
    material,
    resolution=TUBE_RESOLUTION,
    bevel_resolution=TUBE_BEVEL_RESOLUTION,
):
    curve = bpy.data.curves.new(DATA_PREFIX + "TubeCurveTmp", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = resolution
    curve.bevel_depth = bevel_depth
    curve.bevel_resolution = bevel_resolution
    curve.use_fill_caps = True

    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for bezier_point, (x, y, z, radius_factor) in zip(spline.bezier_points, points):
        bezier_point.co = (x, y, z)
        bezier_point.radius = radius_factor
        # AUTO handles give rounded bends through a handful of control points;
        # hand-maintained vectors would need retuning for every pose tweak.
        bezier_point.handle_left_type = "AUTO"
        bezier_point.handle_right_type = "AUTO"

    curve_obj = bpy.data.objects.new(DATA_PREFIX + "TubeCurveTmp", curve)
    collection.objects.link(curve_obj)

    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    evaluated = curve_obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=depsgraph)
    mesh.name = DATA_PREFIX + name

    bpy.data.objects.remove(curve_obj, do_unlink=True)
    bpy.data.curves.remove(curve)

    mesh.materials.clear()
    mesh.materials.append(material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj
