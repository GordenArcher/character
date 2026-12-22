from math import acos, cos, degrees, pi, sin, sqrt
from random import Random

import bpy
from mathutils import Vector

from mascot.head.base.shaping import smoothstep
from mascot.head.hair.layout.paths import (
    HAIR_CAP_CENTER,
    HAIR_CAP_CROWN_OFFSET,
    HAIR_CAP_EDGE_OFFSET,
    HAIR_CAP_NAME,
    HAIR_CAP_RADII,
    HAIR_CAP_RINGS,
    HAIR_CAP_SEGMENTS,
    HAIR_CAP_SUBDIVISION,
    HAIR_CAP_THICKNESS,
    HAIR_STRANDS,
    HAIR_Z_TABLE,
)
from mascot.shared.naming.identity import DATA_PREFIX

# Guide paths now make the broad, continuous locks that carry the silhouette.
# A smaller family of child filaments adds texture on top; reducing their count
# and highlight strength avoids the separated-string look from the earlier pass.
CHILDREN_PER_GUIDE = 9
CHILD_RADIUS_RATIO_MIN = 0.16
CHILD_RADIUS_RATIO_MAX = 0.24
CHILD_FLATTEN_RATIO = 0.58
GUIDE_LOCK_RADIUS_SCALE = 1.35
GUIDE_LOCK_FLATTEN = 0.18
SPREAD_X = 0.020
SPREAD_Y = 0.016
ROOT_SPREAD_SCALE = 0.25
LENGTH_MIN = 0.78
LENGTH_MAX = 1.0
RING_SEGMENTS = 6
RING_SAMPLES = 17
TIP_SAMPLE = 1.0


# Maps an azimuth angle to the theta limit where the cap meets the hairline.
# Azimuth wraps to 0..180 because left and right sides mirror. The table is
# interpolated with smoothstep, then converted to polar angle on the fitted
# cranium ellipsoid so the hairline lands at the requested Z height.
def _theta_max(phi_degrees):
    phi = abs(((phi_degrees + 180.0) % 360.0) - 180.0)
    target_z = HAIR_Z_TABLE[-1][1]
    for (start_phi, start_z), (end_phi, end_z) in zip(
        HAIR_Z_TABLE, HAIR_Z_TABLE[1:]
    ):
        if phi <= end_phi:
            t = smoothstep(start_phi, end_phi, phi)
            target_z = start_z + (end_z - start_z) * t
            break
    cosine = max(
        -0.999, min(0.999, (target_z - HAIR_CAP_CENTER[2]) / HAIR_CAP_RADII[2])
    )
    return acos(cosine)


# Generates the cap surface from the pole down to the hairline. Each point
# starts on the fitted cranium ellipsoid and steps outward along the radial
# direction by an offset that is largest at the crown and shrinks to
# HAIR_CAP_EDGE_OFFSET at the boundary. Tucking the boundary toward the scalp
# keeps the hairline attached instead of reading as a floating visor.
def _cap_point(phi, theta, ring_fraction):
    sin_theta = sin(theta)
    bx = HAIR_CAP_CENTER[0] + HAIR_CAP_RADII[0] * sin_theta * sin(phi)
    by = HAIR_CAP_CENTER[1] - HAIR_CAP_RADII[1] * sin_theta * cos(phi)
    bz = HAIR_CAP_CENTER[2] + HAIR_CAP_RADII[2] * cos(theta)
    dx = bx - HAIR_CAP_CENTER[0]
    dy = by - HAIR_CAP_CENTER[1]
    dz = bz - HAIR_CAP_CENTER[2]
    length = max(1e-6, sqrt(dx * dx + dy * dy + dz * dz))
    extra = HAIR_CAP_EDGE_OFFSET + (
        HAIR_CAP_CROWN_OFFSET - HAIR_CAP_EDGE_OFFSET
    ) * ((1.0 - ring_fraction) ** 0.85)
    return (
        bx + dx / length * extra,
        by + dy / length * extra,
        bz + dz / length * extra,
    )


# Cap is an open dome with a smooth boundary. Solidify gives the back of the
# shell thickness so it never looks paper-thin from below, and one Subdivision
# level removes the low-poly ring facets without hiding the clean hairline.
def _build_cap(collection, root, cap_material):
    vertices = [_cap_point(0.0, 0.0, 0.0)]
    for ring in range(1, HAIR_CAP_RINGS + 1):
        ring_fraction = ring / HAIR_CAP_RINGS
        for segment in range(HAIR_CAP_SEGMENTS):
            phi = 2.0 * pi * segment / HAIR_CAP_SEGMENTS
            theta = _theta_max(degrees(phi)) * ring_fraction
            vertices.append(_cap_point(phi, theta, ring_fraction))

    def index(ring, segment):
        return 1 + (ring - 1) * HAIR_CAP_SEGMENTS + segment % HAIR_CAP_SEGMENTS

    faces = []
    for segment in range(HAIR_CAP_SEGMENTS):
        faces.append((0, index(1, segment), index(1, segment + 1)))
    for ring in range(1, HAIR_CAP_RINGS):
        for segment in range(HAIR_CAP_SEGMENTS):
            faces.append(
                (
                    index(ring, segment),
                    index(ring + 1, segment),
                    index(ring + 1, segment + 1),
                    index(ring, segment + 1),
                )
            )

    mesh = bpy.data.meshes.new(DATA_PREFIX + "HairCapMesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(cap_material)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.update()

    cap = bpy.data.objects.new(HAIR_CAP_NAME, mesh)
    collection.objects.link(cap)
    cap.parent = root
    solidify = cap.modifiers.new("Thickness", "SOLIDIFY")
    solidify.thickness = HAIR_CAP_THICKNESS
    solidify.offset = -1.0
    subdivision = cap.modifiers.new("Subdivision", "SUBSURF")
    subdivision.levels = HAIR_CAP_SUBDIVISION
    subdivision.render_levels = HAIR_CAP_SUBDIVISION
    return cap


# Catmull-Rom interpolation through guide points. Compared with Blender's AUTO
# Bezier handles this gives an analytic position and radius at any parameter
# without instantiating curve datablocks, so hundreds of child strands can be
# generated in a single Python pass.
def _sample_guide(points, parameter):
    count = len(points)
    scaled = max(0.0, min(1.0, parameter)) * (count - 1)
    segment = min(count - 2, int(scaled))
    local_t = scaled - segment
    p0 = Vector(points[max(0, segment - 1)][:3])
    p1 = Vector(points[segment][:3])
    p2 = Vector(points[segment + 1][:3])
    p3 = Vector(points[min(count - 1, segment + 2)][:3])
    t = local_t
    t2 = t * t
    t3 = t2 * t
    position = 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )
    r0 = points[max(0, segment - 1)][3]
    r1 = points[segment][3]
    r2 = points[segment + 1][3]
    r3 = points[min(count - 1, segment + 2)][3]
    radius_factor = 0.5 * (
        (2.0 * r1)
        + (-r0 + r2) * t
        + (2.0 * r0 - 5.0 * r1 + 4.0 * r2 - r3) * t2
        + (-r0 + 3.0 * r1 - 3.0 * r2 + r3) * t3
    )
    return position, max(0.0, radius_factor)


# A single broad lock follows its guide without random offsets. These low-profile
# swept ribbons overlap into a readable hair mass; the child filaments below
# only add finer flow marks instead of defining the outer silhouette.
def _append_guide_lock(vertices, faces, points, guide_radius):
    base_index = len(vertices)
    centers = []
    radii = []
    for sample_index in range(RING_SAMPLES):
        local_s = sample_index / RING_SAMPLES * (TIP_SAMPLE - 0.01)
        center, radius_factor = _sample_guide(points, local_s)
        centers.append(center)
        radii.append(guide_radius * radius_factor)

    tip_center, _tip_factor = _sample_guide(points, TIP_SAMPLE)
    for sample_index, center in enumerate(centers):
        before = centers[max(0, sample_index - 1)]
        after = tip_center if sample_index == RING_SAMPLES - 1 else centers[sample_index + 1]
        tangent = after - before
        if tangent.length < 1e-8:
            tangent = Vector((0.0, 0.0, -1.0))
        tangent.normalize()
        width_axis = Vector((tangent.z, 0.0, -tangent.x))
        if width_axis.length < 1e-5:
            width_axis = Vector((1.0, 0.0, 0.0))
        width_axis.normalize()
        normal_axis = width_axis.cross(tangent).normalized()
        radius = radii[sample_index]
        for ring_index in range(RING_SEGMENTS):
            angle = 2.0 * pi * ring_index / RING_SEGMENTS
            offset = (
                width_axis * (cos(angle) * radius)
                + normal_axis * (sin(angle) * radius * GUIDE_LOCK_FLATTEN)
            )
            vertices.append(tuple(center + offset))

    tip_index = len(vertices)
    vertices.append(tuple(tip_center))
    for sample_index in range(RING_SAMPLES - 1):
        for ring_index in range(RING_SEGMENTS):
            a = base_index + sample_index * RING_SEGMENTS + ring_index
            b = base_index + sample_index * RING_SEGMENTS + (ring_index + 1) % RING_SEGMENTS
            faces.append(
                (
                    a,
                    b,
                    b + RING_SEGMENTS,
                    a + RING_SEGMENTS,
                )
            )
    last_ring = base_index + (RING_SAMPLES - 1) * RING_SEGMENTS
    for ring_index in range(RING_SEGMENTS):
        faces.append(
            (
                last_ring + ring_index,
                last_ring + (ring_index + 1) % RING_SEGMENTS,
                tip_index,
            )
        )


# One child strand is a swept ribbon along a guide. The centreline is the guide
# position plus smooth lateral offsets that grow toward the tip, so roots stay
# together near the scalp while ends splay naturally. Rings use a six-point
# elliptical section whose width vector lies in XZ (perpendicular to the
# tangent) and whose thickness runs along the surface normal; the last ring
# closes to a single tip vertex. Vertex and face data append directly into the
# family's buffers, avoiding hundreds of temporary Blender objects.
def _append_child_strand(vertices, faces, points, guide_radius, flatten, rng):
    length_scale = rng.uniform(LENGTH_MIN, LENGTH_MAX)
    offset_x = rng.uniform(-SPREAD_X, SPREAD_X)
    offset_y = rng.uniform(-SPREAD_Y, SPREAD_Y)
    wave_amp_x = rng.uniform(0.15, 0.5) * SPREAD_X
    wave_amp_y = rng.uniform(0.15, 0.5) * SPREAD_Y
    wave_freq_x = rng.uniform(0.6, 1.6)
    wave_freq_y = rng.uniform(0.6, 1.6)
    phase_x = rng.uniform(0.0, 2.0 * pi)
    phase_y = rng.uniform(0.0, 2.0 * pi)
    child_radius = guide_radius * rng.uniform(CHILD_RADIUS_RATIO_MIN, CHILD_RADIUS_RATIO_MAX)

    def centreline(local_s):
        guide_t = local_s * length_scale
        position, radius_factor = _sample_guide(points, guide_t)
        spread = ROOT_SPREAD_SCALE + (1.0 - ROOT_SPREAD_SCALE) * smoothstep(0.0, 1.0, local_s)
        wave_x = wave_amp_x * sin(2.0 * pi * wave_freq_x * local_s + phase_x)
        wave_y = wave_amp_y * sin(2.0 * pi * wave_freq_y * local_s + phase_y)
        position.x += (offset_x + wave_x) * spread
        position.y += (offset_y + wave_y) * spread
        return position, radius_factor

    base_index = len(vertices)
    centres = []
    radii = []
    for sample_index in range(RING_SAMPLES):
        local_s = sample_index / RING_SAMPLES * (TIP_SAMPLE - 0.01)
        centre, radius_factor = centreline(local_s)
        # Child radius follows the guide's root/tip taper plus its own soft
        # root-to-tip profile, closing sharply at the tip.
        own_profile = (0.58 + 0.42 * sin(pi * min(1.0, local_s * 1.3)) ** 0.8) * (
            (1.0 - local_s**3) ** 0.55
        )
        radii.append(max(0.0005, child_radius * radius_factor * own_profile))
        centres.append(centre)

    tip_centre, tip_factor = centreline(1.0)
    tip_index = base_index + RING_SAMPLES * RING_SEGMENTS

    for sample_index in range(RING_SAMPLES):
        before = centres[max(0, sample_index - 1)]
        after = centres[min(RING_SAMPLES - 1, sample_index + 1)]
        if sample_index == RING_SAMPLES - 1:
            after = tip_centre
        tangent = (after - before)
        if tangent.length < 1e-8:
            tangent = Vector((0.0, 0.0, -1.0))
        tangent.normalize()
        width_axis = Vector((tangent.z, 0.0, -tangent.x))
        if width_axis.length < 1e-5:
            width_axis = Vector((1.0, 0.0, 0.0))
        width_axis.normalize()
        normal_axis = width_axis.cross(tangent)
        normal_axis.normalize()
        radius = radii[sample_index]
        for ring_index in range(RING_SEGMENTS):
            angle = 2.0 * pi * ring_index / RING_SEGMENTS
            offset = (
                width_axis * (cos(angle) * radius)
                + normal_axis * (sin(angle) * radius * flatten)
            )
            vertices.append(tuple(centres[sample_index] + offset))

    vertices.append(tuple(tip_centre))
    for sample_index in range(RING_SAMPLES - 1):
        for ring_index in range(RING_SEGMENTS):
            a = base_index + sample_index * RING_SEGMENTS + ring_index
            b = base_index + sample_index * RING_SEGMENTS + (ring_index + 1) % RING_SEGMENTS
            c = b + RING_SEGMENTS
            d = a + RING_SEGMENTS
            faces.append((a, b, c, d))
    last_ring = base_index + (RING_SAMPLES - 1) * RING_SEGMENTS
    for ring_index in range(RING_SEGMENTS):
        a = last_ring + ring_index
        b = last_ring + (ring_index + 1) % RING_SEGMENTS
        faces.append((a, b, tip_index))


# The cap is built first as a matte dark underlayer so any exposed scalp reads
# as dense hair shadow rather than a shiny helmet. Every guide then spawns a
# family of fine child strands sharing one sheen material so overlaps merge
# visually. Random seeds derive from group and guide indices instead of global
# randomness, so the hairstyle is identical on every run.
def build_hair(collection, root, hair_material, cap_material):
    cap = _build_cap(collection, root, cap_material)
    grouped = {}
    group_order = []
    guide_seen = {}
    for group_name, guide_radius, guide_flatten, points in HAIR_STRANDS:
        if group_name not in grouped:
            grouped[group_name] = ([], [])
            group_order.append(group_name)
        group_index = group_order.index(group_name)
        guide_index = guide_seen.get(group_name, 0)
        guide_seen[group_name] = guide_index + 1
        vertices, faces = grouped[group_name]
        _append_guide_lock(
            vertices,
            faces,
            points,
            guide_radius * GUIDE_LOCK_RADIUS_SCALE,
        )
        for child_index in range(CHILDREN_PER_GUIDE):
            seed = (group_index + 1) * 100003 + guide_index * 1009 + child_index * 37 + 17
            _append_child_strand(
                vertices,
                faces,
                points,
                guide_radius,
                guide_flatten * CHILD_FLATTEN_RATIO,
                Random(seed),
            )

    groups = []
    for group_name in group_order:
        vertices, faces = grouped[group_name]
        mesh = bpy.data.meshes.new(DATA_PREFIX + group_name + "Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.materials.append(hair_material)
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        mesh.update()
        obj = bpy.data.objects.new(group_name, mesh)
        collection.objects.link(obj)
        obj.parent = root
        groups.append(obj)
    return cap, groups
