"""Kaizen Clips set dressing: the detail that makes a set look lived in and deep instead of a clean 3D background
(lesson from comparing the pipeline test with Hidebehind and Ahuizotl, user 2026-11-28):

  meadow        thousands of curved grass blades with per-blade colour, dense near the camera, plus wild flowers
  pebbles       stones and gravel scattered on paths and ground
  litter        fallen leaves, straw, twigs on the ground
  puddles       glossy water patches on roads (mirror the sky with screen-space reflections)
  ruts          wheel ruts and hoof-worn dirt along a road
  oak           a detailed broadleaf: forked limbs and 20-40 leaf clumps with colour variation
  tree_line     rows of small trees along far hills (distance and scale)
  range_layers  three ranges of hills/mountains at different distances (aerial perspective)
  dress_front   lived-in clutter along house fronts: flower boxes, barrels, firewood, buckets, benches, crates, ivy
  laundry       a washing line with cloth (tagged "veg": it moves with the wind layer in 2D)

Objects that should move in the wind are tagged kind = "tree" / "bush" / "grass" / "veg"; tools/kz-set.py can render
them as their own layer (--layers veg) so Remotion sways them.
All seeded: the same arguments always give the same set (plates stay cacheable).
"""
import math
import random

import bmesh
import bpy  # noqa: I001
from mathutils import Matrix, Vector, noise

from . import core
from . import materials as M
from . import nature as N


def _vcol_mat(name, rough=0.8, translucent=0.25, bump_k=0.0):
    """a material coloured by the mesh's 'Col' attribute (per blade / per stone / per clump variation)"""
    m, nd, ln, bs = M.new_mat(name)
    at = nd.new("ShaderNodeAttribute")
    at.attribute_name = "Col"
    ln.new(at.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    for k in ("Subsurface Weight", "Transmission Weight"):
        if k in bs.inputs and translucent and k == "Subsurface Weight":
            bs.inputs[k].default_value = translucent * 0.3
    if bump_k:
        tc = nd.new("ShaderNodeTexCoord")
        no = M.noise(nd, ln, tc.outputs["Object"], 30.0, 4.0)
        M.bump(nd, ln, bs, no.outputs["Fac"], bump_k)
    return m


def _finish(name, bm, mat, cols, kind, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    a = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    data = []
    for p in me.polygons:
        c = cols[p.index]
        data += [c] * p.loop_total
    flat = [v for c in data for v in (*c, 1.0)]
    a.data.foreach_set("color", flat)
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = smooth
    o = core.link(bpy.data.objects.new(name, me))
    return core.tag(o, kind)


def _jit(c, r, k=0.18):
    return tuple(max(0.0, min(1.0, v * (1 + r.uniform(-k, k)))) for v in c)


GRASS_COLS = {
    "summer": [(0.06, 0.13, 0.03), (0.1, 0.2, 0.04), (0.16, 0.26, 0.06), (0.2, 0.28, 0.08), (0.12, 0.17, 0.05)],
    "dry": [(0.3, 0.25, 0.1), (0.4, 0.33, 0.14), (0.22, 0.2, 0.08), (0.18, 0.22, 0.07)],
    "autumn": [(0.2, 0.2, 0.06), (0.3, 0.24, 0.08), (0.12, 0.16, 0.05), (0.35, 0.22, 0.07)],
    "lush": [(0.05, 0.16, 0.04), (0.08, 0.22, 0.05), (0.13, 0.3, 0.07), (0.18, 0.34, 0.09)],
}
FLOWER_COLS = [(0.85, 0.82, 0.7), (0.9, 0.7, 0.12), (0.45, 0.3, 0.6), (0.75, 0.22, 0.15), (0.95, 0.92, 0.88), (0.95, 0.85, 0.3)]


def meadow(name, terrain, area, n, seed=1, avoid=lambda x, y: False, hs=(0.12, 0.42), palette="summer", flowers=0.03,
           near=None, near_boost=3.0):
    """n grass blades over area (x0, x1, y0, y1), each a curved 2-segment blade with its own colour. `near` = (x, y, r):
    extra density around the camera's view of the stage (where blades are big on screen)."""
    r = random.Random(seed)
    bm = bmesh.new()
    cols = []
    pal = GRASS_COLS[palette]
    pts = []
    for _ in range(n):
        pts.append((r.uniform(area[0], area[1]), r.uniform(area[2], area[3])))
    if near:
        nx, ny, nr = near
        for _ in range(int(n * near_boost * 0.25)):
            a, d = r.uniform(0, 6.283), nr * math.sqrt(r.random())
            pts.append((nx + math.cos(a) * d, ny + math.sin(a) * d))
    for x, y in pts:
        if avoid(x, y):
            continue
        z = terrain.height(x, y) if terrain else 0.0
        # clumping: blades grow in tufts, taller in lush patches
        patch = 0.6 + 0.8 * max(0.0, noise.noise(Vector((x * 0.35, y * 0.35, seed))) + 0.4)
        h = r.uniform(*hs) * patch
        a = r.uniform(0, 6.283)
        lean = r.uniform(0.15, 0.55) * h
        w = r.uniform(0.008, 0.016)
        dx, dy = math.cos(a), math.sin(a)
        px, py = -dy * w, dx * w
        v0 = bm.verts.new((x + px, y + py, z))
        v1 = bm.verts.new((x - px, y - py, z))
        mx, my = x + dx * lean * 0.35, y + dy * lean * 0.35
        v2 = bm.verts.new((mx + px * 0.6, my + py * 0.6, z + h * 0.55))
        v3 = bm.verts.new((mx - px * 0.6, my - py * 0.6, z + h * 0.55))
        v4 = bm.verts.new((x + dx * lean, y + dy * lean, z + h))
        base = _jit(r.choice(pal), r)
        bm.faces.new((v0, v1, v3, v2))
        bm.faces.new((v2, v3, v4))
        tip = tuple(min(1, c * 1.35 + 0.02) for c in base)
        cols += [base, tip]
        if r.random() < flowers:
            fc = r.choice(FLOWER_COLS)
            res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r.uniform(0.012, 0.025),
                                             matrix=Matrix.Translation((x + dx * lean, y + dy * lean, z + h + 0.01)))
            for f in {f for v in res["verts"] for f in v.link_faces}:
                cols.append(fc)
    return _finish(name, bm, _vcol_mat(name + "_m", 0.75), cols, "grass")


def pebbles(name, terrain, area, n, seed=2, avoid=lambda x, y: False, size=(0.012, 0.05), tint=(0.16, 0.15, 0.13)):
    r = random.Random(seed)
    bm = bmesh.new()
    cols = []
    for _ in range(n):
        x, y = r.uniform(area[0], area[1]), r.uniform(area[2], area[3])
        if avoid(x, y):
            continue
        s = r.uniform(*size) * (1 if r.random() > 0.06 else 1.8)
        z = terrain.height(x, y) if terrain else 0.0
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0,
                                         matrix=Matrix.Translation((x, y, z - s * 0.05)) @ Matrix.Rotation(r.uniform(0, 6.3), 4, "Z")
                                         @ Matrix.Diagonal((s, s * r.uniform(0.6, 1.0), s * r.uniform(0.35, 0.6), 1)))
        k = r.uniform(0.55, 1.25)
        c = _jit(tuple(v * k for v in tint), r, 0.06)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            cols.append(c)
    return _finish(name, bm, _vcol_mat(name + "_m", 0.85, 0, 0.4), cols, "decal", smooth=True)


def litter(name, terrain, area, n, seed=3, avoid=lambda x, y: False, kind="leaves"):
    """small flat bits on the ground: leaves (autumn/forest), straw (farms, stables), twigs"""
    r = random.Random(seed)
    bm = bmesh.new()
    cols = []
    pal = {"leaves": [(0.35, 0.16, 0.04), (0.5, 0.3, 0.06), (0.22, 0.1, 0.03), (0.4, 0.36, 0.1)],
           "straw": [(0.3, 0.24, 0.1), (0.24, 0.19, 0.08), (0.36, 0.29, 0.13)],
           "twigs": [(0.12, 0.08, 0.05), (0.18, 0.12, 0.07)]}[kind]
    for _ in range(n):
        x, y = r.uniform(area[0], area[1]), r.uniform(area[2], area[3])
        if avoid(x, y):
            continue
        z = (terrain.height(x, y) if terrain else 0.0) + 0.006
        a = r.uniform(0, 6.283)
        L, W = (r.uniform(0.04, 0.08), r.uniform(0.02, 0.04)) if kind == "leaves" else (r.uniform(0.04, 0.11), r.uniform(0.003, 0.007))
        dx, dy = math.cos(a), math.sin(a)
        q = [bm.verts.new((x + dx * L * sx - dy * W * sy, y + dy * L * sx + dx * W * sy, z + r.uniform(0, 0.01))) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        bm.faces.new(q)
        cols.append(_jit(r.choice(pal), r))
    return _finish(name, bm, _vcol_mat(name + "_m", 0.9, 0), cols, "decal")


def puddles(name, terrain, spots, seed=4):
    """glossy dark water patches (spots = [(x, y, r)]): they mirror the sky and the houses (screen-space reflections)"""
    r = random.Random(seed)
    m, nd, ln, bs = M.new_mat(name + "_m")
    bs.inputs["Base Color"].default_value = (0.02, 0.022, 0.025, 1)
    bs.inputs["Roughness"].default_value = 0.04
    bs.inputs["Specular IOR Level"].default_value = 0.8 if "Specular IOR Level" in bs.inputs else 0.5
    objs = []
    for i, (x, y, rad) in enumerate(spots):
        bm = bmesh.new()
        res = bmesh.ops.create_circle(bm, cap_ends=True, segments=24, radius=rad)
        for v in res["verts"]:
            k = 1 + 0.35 * noise.noise(Vector((v.co.x * 3 + i, v.co.y * 3, seed)))
            v.co.x *= k * r.uniform(1.0, 1.6)
            v.co.y *= k
        o = N.mesh_obj(f"{name}{i}", bm, [m])
        o.location = (x, y, (terrain.height(x, y) if terrain else 0) + 0.008)
        o.rotation_euler[2] = r.uniform(0, 3.14)
        objs.append(core.tag(o, "decal"))
    return objs


def ruts(name, path, terrain, width=1.6, seed=5):
    """two darker wheel ruts along a road path (thin strips just above the ground)"""
    m = M.varied(name + "_m", (0.1, 0.07, 0.045), (0.2, 0.15, 0.1), 6.0, 0.85, 0.5)
    bm = bmesh.new()
    for side in (-1, 1):
        prev = None
        for (ax, ay), (bx, by) in zip(path[:-1], path[1:]):
            L = math.hypot(bx - ax, by - ay)
            nseg = max(2, int(L / 0.6))
            nx, ny = -(by - ay) / L, (bx - ax) / L
            for k in range(nseg + 1):
                t = k / nseg
                x, y = ax + (bx - ax) * t + nx * side * width / 2, ay + (by - ay) * t + ny * side * width / 2
                wob = 0.06 * noise.noise(Vector((x * 0.3, y * 0.3, seed + side)))
                z = (terrain.height(x, y) if terrain else 0) + 0.006
                a = bm.verts.new((x + nx * (wob - 0.09), y + ny * (wob - 0.09), z))
                b = bm.verts.new((x + nx * (wob + 0.09), y + ny * (wob + 0.09), z))
                if prev:
                    bm.faces.new((prev[0], prev[1], b, a))
                prev = (a, b)
        prev = None
    return core.tag(N.mesh_obj(name, bm, [m]), "decal")


def oak(name, loc, h, bark, seed, z=0.0, spread=1.0, palette=((0.05, 0.11, 0.03), (0.1, 0.19, 0.05), (0.16, 0.25, 0.07), (0.08, 0.15, 0.04))):
    """a detailed broadleaf tree: a flared trunk, forked limbs with sub-branches, and 20-40 rough leaf clumps with their own
    shades (lighter on top), so the crown has a real broken silhouette with sky holes"""
    r = random.Random(seed)
    bm = bmesh.new()
    cols = []
    trunk_h = h * r.uniform(0.32, 0.42)
    tr = 0.05 * h + 0.1

    def limb(p0, p1, r0, r1, segs=7):
        d = Vector(p1) - Vector(p0)
        M_ = Matrix.Translation((Vector(p0) + Vector(p1)) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        res = bmesh.ops.create_cone(bm, cap_ends=False, segments=segs, radius1=r0, radius2=r1, depth=d.length, matrix=M_)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = 0
            cols.append((0.0, 0.0, 0.0))
    limb((0, 0, 0), (0, 0, trunk_h), tr * 1.3, tr * 0.85, 10)
    # root flare
    for i in range(5):
        a = i * 1.256 + r.uniform(-0.3, 0.3)
        limb((math.cos(a) * tr * 1.6, math.sin(a) * tr * 1.6, 0.0), (0, 0, trunk_h * 0.25), tr * 0.35, tr * 0.5, 5)
    tips = []
    for i in range(r.randint(3, 5)):
        a = r.uniform(0, 6.283)
        tilt = math.radians(r.uniform(20, 48))
        L = h * r.uniform(0.32, 0.45)
        p0 = Vector((0, 0, trunk_h * 0.95))
        p1 = p0 + Vector((math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt))) * L
        limb(p0, p1, tr * 0.6, tr * 0.28, 7)
        for j in range(r.randint(2, 3)):     # sub-branches
            b = a + r.uniform(-0.9, 0.9)
            t2 = math.radians(r.uniform(25, 70))
            q0 = p0 + (p1 - p0) * r.uniform(0.5, 0.9)
            q1 = q0 + Vector((math.cos(b) * math.sin(t2), math.sin(b) * math.sin(t2), math.cos(t2))) * L * r.uniform(0.35, 0.6)
            limb(q0, q1, tr * 0.22, tr * 0.08, 5)
            tips.append(q1)
        tips.append(p1)
    top = Vector((0, 0, trunk_h + h * 0.42))
    crown_c = Vector((0, 0, trunk_h + h * 0.3))
    clumps = list(tips) + [top]
    for k in range(r.randint(26, 40)):
        a, e = r.uniform(0, 6.283), r.uniform(-0.2, 1.2)
        rad = h * 0.3 * spread
        clumps.append(crown_c + Vector((math.cos(a) * math.cos(e) * rad, math.sin(a) * math.cos(e) * rad, math.sin(e) * rad * 0.7)))
    for k, c in enumerate(clumps):
        s = h * r.uniform(0.07, 0.12) * spread
        res = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((s, s, s * 0.8, 1)))
        for v in res["verts"]:
            d = (v.co - c).normalized()
            v.co += d * s * (0.35 * noise.noise(v.co * 1.6 + Vector((seed, k, 0))) + 0.12 * noise.noise(v.co * 6.0 + Vector((k, seed, 1))))
        # lighter on top (sun), darker underneath
        up = (c.z - trunk_h) / (h - trunk_h + 1e-6)
        base = palette[k % len(palette)]
        col = tuple(min(1, v * (0.8 + 0.5 * up) * r.uniform(0.85, 1.15)) for v in base)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = 1
            cols.append(col)
    me_name = name
    me = bpy.data.meshes.new(me_name)
    bm.to_mesh(me)
    bm.free()
    a = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
    data = []
    for p in me.polygons:
        data += [cols[p.index]] * p.loop_total
    a.data.foreach_set("color", [v for c in data for v in (*c, 1.0)])
    me.materials.append(bark)
    me.materials.append(_leaf_mat())
    for p in me.polygons:
        p.use_smooth = True
    o = core.link(bpy.data.objects.new(name, me))
    o.location = (loc[0], loc[1], z - 0.05)
    o.rotation_euler[2] = r.uniform(0, 6.3)
    return core.tag(o, "tree")


_LEAF = {}


def _leaf_mat():
    """leaf clumps: per-clump colour x a fine leafy noise and bump (reads as many leaves, not a smooth blob)"""
    if "m" in _LEAF:
        return _LEAF["m"]
    m, nd, ln, bs = M.new_mat("oak_leaves")
    at = nd.new("ShaderNodeAttribute")
    at.attribute_name = "Col"
    tc = nd.new("ShaderNodeTexCoord")
    vo = nd.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 18.0
    ln.new(tc.outputs["Object"], vo.inputs["Vector"])
    k = M.maprange(nd, ln, vo.outputs["Distance"], 0.0, 0.6, 1.25, 0.55)
    c = M.math_(nd, ln, "MULTIPLY", k.outputs[0], 1.0)
    mx = M.mix(nd, ln, 1.0, at.outputs["Color"], (1, 1, 1), "MULTIPLY")
    ln.new(k.outputs[0], mx.inputs[7])
    ln.new(mx.outputs[2], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.65
    if "Subsurface Weight" in bs.inputs:
        bs.inputs["Subsurface Weight"].default_value = 0.08
    M.bump(nd, ln, bs, vo.outputs["Distance"], 0.8, 0.05)
    _LEAF["m"] = m
    return m


def tree_line(name, dist, width, seed=7, heading=0.0, y_dir=1, n=160, size=(2.5, 5.0), base_z=None, col=((0.05, 0.08, 0.04), (0.09, 0.13, 0.06))):
    """a band of small low-poly trees on far ground (forest edges and hedgerows in the distance)"""
    r = random.Random(seed)
    bm = bmesh.new()
    cols = []
    for i in range(n):
        x = -width / 2 + width * (i + r.random()) / n
        y = y_dir * (dist + r.uniform(-4, 4))
        s = r.uniform(*size)
        zb = base_z(x, y) if base_z else 0.0
        if r.random() < 0.35:   # conifer
            res = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=s * 0.35, radius2=0.0, depth=s * 1.6, matrix=Matrix.Translation((x, y, zb + s * 0.8)))
        else:
            res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=s * 0.5, matrix=Matrix.Translation((x, y, zb + s * 0.6)) @ Matrix.Diagonal((1, 1, 1.15, 1)))
        c = _jit(r.choice(col), r, 0.25)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            cols.append(c)
    o = _finish(name, bm, _vcol_mat(name + "_m", 0.9, 0), cols, "backdrop")
    o.rotation_euler[2] = -math.radians(heading)
    return o


def range_layers(name, heading=0.0, seed=11, palette="green", widths=(260, 420, 700)):
    """three ranges: near rolling hills (with a tree line), middle hills, far mountains; each paler and bluer"""
    cols = {"green": [((0.06, 0.1, 0.04), (0.14, 0.2, 0.08)), ((0.1, 0.14, 0.1), (0.18, 0.22, 0.16)), ((0.2, 0.24, 0.3), (0.32, 0.36, 0.42))],
            "dry": [((0.22, 0.17, 0.09), (0.38, 0.3, 0.17)), ((0.28, 0.24, 0.18), (0.4, 0.34, 0.26)), ((0.36, 0.34, 0.38), (0.5, 0.48, 0.52))],
            "snow": [((0.4, 0.42, 0.46), (0.7, 0.72, 0.76)), ((0.45, 0.48, 0.55), (0.66, 0.7, 0.76)), ((0.55, 0.6, 0.7), (0.8, 0.84, 0.9))]}[palette]
    out = []
    for i, (dist, height) in enumerate(((95, 12), (170, 26), (300, 60))):
        mat = M.varied(f"{name}_m{i}", cols[i][0], cols[i][1], 0.02 + 0.01 * i, 0.95, 0.0)
        out.append(N.far_hills(f"{name}{i}", mat, dist=dist, height=height, width=widths[i], seed=seed + i * 7, heading=heading))
    out.append(tree_line(f"{name}_trees", 92, widths[0] * 0.9, seed + 3, heading, n=240, size=(3, 6)))
    return out


def _box(name, loc, size, mat, rot=0.0):
    o = core.box(name, loc, size, mat, rot)
    return core.tag(o, "prop")


def flower_box(name, loc, w, mats, seed):
    r = random.Random(seed)
    objs = [_box(name, loc, (w, 0.22, 0.18), mats["wood"])]
    bm = bmesh.new()
    cols = []
    for i in range(int(w * 14)):
        x = loc[0] - w / 2 + w * r.random()
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r.uniform(0.04, 0.07), matrix=Matrix.Translation((x, loc[1] + r.uniform(-0.06, 0.06), loc[2] + 0.12 + r.uniform(0, 0.08))))
        c = r.choice(FLOWER_COLS + [(0.08, 0.2, 0.05)] * 3)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            cols.append(c)
    objs.append(_finish(name + "_fl", bm, _vcol_mat(name + "_flm", 0.7), cols, "veg"))
    return objs


def woodpile(name, loc, rot, w=1.6, h=0.9, seed=8):
    r = random.Random(seed)
    m = M.bark(name + "_m", (0.08, 0.05, 0.03), (0.3, 0.22, 0.14))
    end = M.flat(name + "_end", (0.5, 0.38, 0.22), 0.9)
    objs = []
    rows = int(h / 0.16)
    for j in range(rows):
        for i in range(int(w / 0.17)):
            x = -w / 2 + 0.085 + i * 0.17 + (0.085 if j % 2 else 0)
            if x > w / 2:
                continue
            o = core.cyl(f"{name}_log", (x, -0.3, 0.08 + j * 0.15), (x + r.uniform(-0.02, 0.02), 0.3, 0.08 + j * 0.15), r.uniform(0.065, 0.085), m, segs=7)
            o.data.materials.append(end)
            objs.append(o)
    e = core.parent_all(objs, name, loc, rot)
    for o in objs:
        core.tag(o, "prop")
    return e


def bucket(name, loc, mat):
    o = core.cyl(name, loc, (loc[0], loc[1], loc[2] + 0.32), 0.15, mat, segs=12)
    return core.tag(o, "prop")


def ivy(name, base, w, h, seed=9, face_y=-1):
    """climbing ivy on a wall: many small leaf blobs in a patch that thins out upward"""
    r = random.Random(seed)
    bm = bmesh.new()
    cols = []
    for i in range(int(w * h * 60)):
        u, v = r.random(), r.random() ** 1.7
        if r.random() > 1 - v * 0.6 + 0.2:
            continue
        x, z = base[0] - w / 2 + w * u, base[2] + h * v
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r.uniform(0.04, 0.08), matrix=Matrix.Translation((x, base[1] + face_y * r.uniform(0.02, 0.08), z)))
        c = _jit(r.choice(((0.04, 0.1, 0.03), (0.07, 0.15, 0.04), (0.1, 0.2, 0.05))), r)
        for f in {f for v_ in res["verts"] for f in v_.link_faces}:
            cols.append(c)
    return _finish(name, bm, _vcol_mat(name + "_m", 0.7), cols, "veg")


def laundry(name, p0, p1, seed=10, h=1.9):
    """two posts, a line and cloth hanging from it (tagged veg so it moves in the wind layer)"""
    r = random.Random(seed)
    wood = M.wood(name + "_w", planks=False)
    objs = [core.cyl(name + "_p0", (*p0, 0), (*p0, h + 0.1), 0.05, wood, 6), core.cyl(name + "_p1", (*p1, 0), (*p1, h + 0.1), 0.05, wood, 6),
            core.cyl(name + "_line", (*p0, h), (*p1, h), 0.008, M.flat(name + "_rope", (0.4, 0.35, 0.28)), 4)]
    bm = bmesh.new()
    cols = []
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    dx, dy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    t = 0.3
    while t < L - 0.4:
        cw, ch = r.uniform(0.35, 0.8), r.uniform(0.4, 0.9)
        x, y = p0[0] + dx * t, p0[1] + dy * t
        q = [bm.verts.new((x + dx * a, y + dy * a + 0.01 * b, h - ch * b - 0.03 * math.sin(a * 6))) for a, b in ((0, 0), (cw, 0), (cw, 1), (0, 1))]
        bm.faces.new(q)
        cols.append(r.choice([(0.85, 0.82, 0.75), (0.6, 0.12, 0.1), (0.2, 0.3, 0.5), (0.75, 0.7, 0.55), (0.35, 0.45, 0.3)]))
        t += cw + r.uniform(0.08, 0.25)
    cl = _finish(name + "_cloth", bm, _vcol_mat(name + "_cm", 0.95, 0.3), cols, "veg")
    for o in objs:
        core.tag(o, "prop")
    return objs + [cl]


def dress_front(name, x0, x1, y, side=-1, seed=12, terrain=None, density=1.0, period="1800s"):
    """clutter along a row of house fronts at y (side -1: fronts face -y): flower boxes, barrels, crates, firewood,
    benches, buckets, sacks, brooms, ivy. Keeps doors mostly clear (random gaps)."""
    from . import props as PR
    r = random.Random(seed)
    wood = M.wood(name + "_wood", planks=True)
    metal = M.metal(name + "_metal", (0.25, 0.24, 0.22), 0.6)
    mats = {"wood": wood}
    yy = y + side * 0.55
    x = x0
    i = 0
    while x < x1:
        k = r.random()
        loc = (x, yy, 0)
        if k < 0.16 * density:
            PR.barrel(loc, r.uniform(0, 6))
            if r.random() < 0.5:
                PR.barrel((x + 0.6, yy + side * 0.1, 0), r.uniform(0, 6))
        elif k < 0.28 * density:
            PR.crate(loc, r.uniform(-0.3, 0.3), r.uniform(0.45, 0.7))
            if r.random() < 0.5:
                PR.crate((x + 0.1, yy, 0.55), r.uniform(-0.4, 0.4), 0.4)
        elif k < 0.38 * density:
            woodpile(f"{name}_wp{i}", (x + 0.6, yy + side * 0.15, 0), 0.0, w=r.uniform(1.0, 1.8), h=r.uniform(0.6, 1.1), seed=seed + i)
            x += 1.2
        elif k < 0.46 * density:
            PR.bench(loc, 0.0 if side < 0 else math.pi)
        elif k < 0.56 * density:
            bucket(f"{name}_bk{i}", loc, metal)
            PR.sack((x + 0.4, yy, 0), r.uniform(0, 3))
        x += r.uniform(1.2, 3.0)
        i += 1
