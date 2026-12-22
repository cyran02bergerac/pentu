"""
Pentu — FULL 1:1 Puy-Saint-Vincent + Vallouise Valley Massif Builder for Blender (5.x)
Span: ~6.0 km x 6.7 km (Altitudes: 1098m Vallouise Valley -> 2749m La Pendine)
Uses REAL official data cached in blender/psv_real_data/:
  - dem_grid.json : IGN Geoplateforme RGE ALTI (224x224 Float32 DEM)
  - osm_ski.json  : 95 real pistes, 10 real lifts, 426 real mountain roads, 2377 real buildings!

Generates:
  - blender/mountain.blend
  - assets/mountain.glb
"""

import os
import math
import json
import bpy
import bmesh
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(SCRIPT_DIR, "psv_real_data")
BLEND_OUT = os.path.join(SCRIPT_DIR, "mountain.blend")
GLB_OUT = os.path.join(REPO_ROOT, "assets", "mountain.glb")

os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)

with open(os.path.join(DATA_DIR, "dem_grid.json"), "r", encoding="utf-8") as f:
    DEM = json.load(f)
with open(os.path.join(DATA_DIR, "osm_ski.json"), "r", encoding="utf-8") as f:
    OSM = json.load(f)

ALT_BASE = 1050.0  # World Y = real_IGN_altitude - 1050.0 (1:1 exact meters!)
X_MIN, X_MAX = DEM["xMin"], DEM["xMax"]
Z_MIN, Z_MAX = DEM["zMin"], DEM["zMax"]
DEM_W, DEM_H = DEM["width"], DEM["height"]
DEM_VALS = DEM["elevations"]


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def sample_ign_alt(x, z):
    u = clamp((x - X_MIN) / (X_MAX - X_MIN), 0.0, 1.0)
    v = clamp((Z_MAX - z) / (Z_MAX - Z_MIN), 0.0, 1.0)
    fx = u * (DEM_W - 1)
    fy = v * (DEM_H - 1)
    x0 = min(DEM_W - 2, int(fx))
    y0 = min(DEM_H - 2, int(fy))
    tx = fx - x0
    ty = fy - y0
    h00 = DEM_VALS[y0 * DEM_W + x0]
    h10 = DEM_VALS[y0 * DEM_W + x0 + 1]
    h01 = DEM_VALS[(y0 + 1) * DEM_W + x0]
    h11 = DEM_VALS[(y0 + 1) * DEM_W + x0 + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty


def get_world_y(x, z):
    return sample_ign_alt(x, z) - ALT_BASE


def get_world_normal(x, z):
    e = 5.0
    hL = get_world_y(x - e, z)
    hR = get_world_y(x + e, z)
    hD = get_world_y(x, z - e)
    hU = get_world_y(x, z + e)
    n = Vector((hL - hR, 2.0 * e, hD - hU))
    n.normalize()
    return n


def get_downhill_dir_xz(x, z):
    n = get_world_normal(x, z)
    d = Vector((n.x, n.z))
    return d.normalized() if d.length > 1e-4 else Vector((0.7, 0.7))


# ============================================================
# SPATIAL HASHES FOR PISTES & CLEAN DRIVABLE MOUNTAIN ROADS
# ============================================================
HASH_CELL = 45.0
piste_buckets = {}
road_buckets = {}

DRIVABLE_ROAD_KINDS = {"primary", "secondary", "tertiary", "unclassified", "residential"}
ROAD_WIDTH_BY_KIND = {
    "primary": 10.0,
    "secondary": 9.4,
    "tertiary": 8.4,
    "unclassified": 7.0,
    "residential": 6.2,
}
ROAD_PRIORITY_Y = {
    "primary": 0.04,
    "secondary": 0.03,
    "tertiary": 0.02,
    "unclassified": 0.01,
    "residential": 0.00,
}

for p in OSM["pistes"]:
    pts = p["pts"]
    diff = p.get("difficulty", "intermediate")
    ptype = p.get("type", "downhill")
    for i in range(len(pts) - 1):
        ax, az = pts[i]
        bx, bz = pts[i + 1]
        seg = (ax, az, bx, bz, diff, ptype)
        for cx in range(int(math.floor((min(ax, bx) - 26) / HASH_CELL)), int(math.floor((max(ax, bx) + 26) / HASH_CELL)) + 1):
            for cz in range(int(math.floor((min(az, bz) - 26) / HASH_CELL)), int(math.floor((max(az, bz) + 26) / HASH_CELL)) + 1):
                piste_buckets.setdefault((cx, cz), []).append(seg)


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def build_clean_road_polylines():
    """Filter drivable roads, split cleanly at map bounds (zero cross-map bridges!),
    resample every ~9m, and smooth interior elevations while pinning junctions."""
    margin = 42.0
    cleaned = []
    for r in OSM.get("roads", []):
        kind = r.get("kind", "unclassified")
        if kind not in DRIVABLE_ROAD_KINDS:
            continue
        pts = r["pts"]
        if len(pts) < 2:
            continue

        # 1) Split into strictly continuous in-bounds sub-polylines
        sub_chains = []
        cur = []
        for px, pz in pts:
            if X_MIN + margin < px < X_MAX - margin and Z_MIN + margin < pz < Z_MAX - margin:
                if not cur or math.hypot(px - cur[-1][0], pz - cur[-1][1]) > 0.8:
                    cur.append((px, pz))
            else:
                if len(cur) >= 2:
                    sub_chains.append(cur)
                cur = []
        if len(cur) >= 2:
            sub_chains.append(cur)

        hw = ROAD_WIDTH_BY_KIND.get(kind, 6.4) * 0.5
        y_prio = ROAD_PRIORITY_Y.get(kind, 0.0)

        for chain in sub_chains:
            # 2) Resample every <= 9.0m so roads hug the mountain smoothly
            dense = []
            for i in range(len(chain) - 1):
                ax, az = chain[i]
                bx, bz = chain[i + 1]
                seg_len = math.hypot(bx - ax, bz - az)
                steps = max(1, int(math.ceil(seg_len / 9.0)))
                for s in range(steps):
                    t = s / steps
                    dense.append((ax + (bx - ax) * t, az + (bz - az) * t))
            dense.append(chain[-1])
            if len(dense) < 2:
                continue

            # 3) Keep EXACT 1:1 real OpenStreetMap XY road geometry (zero curve distortion!)
            # Smooth only vertical deck elevation along road centerline (endpoints pinned to ground + 0.35m)
            ys = [get_world_y(px, pz) + 0.35 + y_prio for px, pz in dense]
            for _ in range(4):
                if len(ys) >= 3:
                    nys = [ys[0]]
                    for i in range(1, len(ys) - 1):
                        nys.append(ys[i - 1] * 0.25 + ys[i] * 0.50 + ys[i + 1] * 0.25)
                    nys.append(ys[-1])
                    ys = nys

            cleaned.append({
                "kind": kind,
                "hw": hw,
                "pts": [(dense[i][0], ys[i], dense[i][1]) for i in range(len(dense))]
            })
    return cleaned


CLEAN_ROADS = build_clean_road_polylines()

for r in CLEAN_ROADS:
    pts = r["pts"]
    hw = r["hw"]
    kind = r["kind"]
    pad = hw + 26.0
    for i in range(len(pts) - 1):
        ax, ay, az = pts[i]
        bx, by, bz = pts[i + 1]
        seg = (ax, ay, az, bx, by, bz, hw, kind)
        for cx in range(int(math.floor((min(ax, bx) - pad) / HASH_CELL)), int(math.floor((max(ax, bx) + pad) / HASH_CELL)) + 1):
            for cz in range(int(math.floor((min(az, bz) - pad) / HASH_CELL)), int(math.floor((max(az, bz) + pad) / HASH_CELL)) + 1):
                road_buckets.setdefault((cx, cz), []).append(seg)


def nearest_piste_info(x, z):
    segs = piste_buckets.get((int(math.floor(x / HASH_CELL)), int(math.floor(z / HASH_CELL))))
    if not segs:
        return 999.0, None, None
    best_d2, best_diff, best_type = 1e12, None, None
    for ax, az, bx, bz, diff, ptype in segs:
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz
        t = clamp(((x - ax) * dx + (z - az) * dz) / l2, 0.0, 1.0) if l2 > 1e-4 else 0.0
        d2 = (x - (ax + t * dx)) ** 2 + (z - (az + t * dz)) ** 2
        if d2 < best_d2:
            best_d2, best_diff, best_type = d2, diff, ptype
    return math.sqrt(best_d2), best_diff, best_type


def nearest_road_info(x, z):
    """Returns (distance_to_centerline, road_half_width, interpolated_deck_y)."""
    segs = road_buckets.get((int(math.floor(x / HASH_CELL)), int(math.floor(z / HASH_CELL))))
    if not segs:
        return 999.0, 0.0, 0.0
    best_d2, best_hw, best_y = 1e12, 0.0, 0.0
    for ax, ay, az, bx, by, bz, hw, _ in segs:
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz
        t = clamp(((x - ax) * dx + (z - az) * dz) / l2, 0.0, 1.0) if l2 > 1e-4 else 0.0
        d2 = (x - (ax + t * dx)) ** 2 + (z - (az + t * dz)) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best_hw = hw
            best_y = ay + (by - ay) * t
    return math.sqrt(best_d2), best_hw, best_y


def nearest_road_dist(x, z):
    return nearest_road_info(x, z)[0]


# ============================================================
# BLENDER HELPERS
# ============================================================
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    return scene


def make_collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def make_material(name, color, roughness=0.75, metallic=0.0, emission=None, use_vcol=False):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 1.4
        if use_vcol:
            vcol_node = nt.nodes.new("ShaderNodeVertexColor")
            vcol_node.layer_name = "Color"
            nt.links.new(vcol_node.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def create_box(name, col, center_g, size_g, mat, rot_z=0.0):
    sx, sy, sz = size_g
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sz, sy), verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = to_blender(*center_g)
    if rot_z:
        obj.rotation_euler = (0.0, 0.0, rot_z)
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_cylinder_between(name, col, p0_g, p1_g, radius, segments, mat):
    a, b = to_blender(*p0_g), to_blender(*p1_g)
    diff = b - a
    L = diff.length
    if L < 1e-4:
        return None
    mid = (a + b) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=L)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = mid
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(diff.normalized())
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_empty(name, col, pos_g, extra_props=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = 'PLAIN_AXES'
    obj.empty_display_size = 6.0
    obj.location = to_blender(*pos_g)
    if extra_props:
        for k, v in extra_props.items():
            obj[k] = v
    link_obj(obj, col)
    return obj


# ============================================================
# 1. FULL 7.9 x 9.3 KM REAL IGN TERRAIN MESH (PSV + VALLOUISE + PELVOUX!)
# ============================================================
def build_real_ign_terrain(col, mat_terrain):
    seg_x, seg_z = 250, 290
    bm = bmesh.new()
    grid = []
    for iz in range(seg_z + 1):
        row = []
        z = Z_MIN + (iz / seg_z) * (Z_MAX - Z_MIN)
        for ix in range(seg_x + 1):
            x = X_MIN + (ix / seg_x) * (X_MAX - X_MIN)
            y = get_world_y(x, z)
            # Smoothly carve & bench terrain slightly below road decks so snow NEVER pokes through asphalt!
            rdist, rhw, rdeck_y = nearest_road_info(x, z)
            if rdist < rhw + 20.0:
                w = 1.0 - smoothstep(rhw + 2.0, rhw + 20.0, rdist)
                target_y = rdeck_y - 0.42
                y = y * (1.0 - w) + target_y * w
            # Flatten ground smoothly under the enterable PSV Church (1352, 548) so floor is snow-free!
            cdist = math.hypot(x - 1352.0, z - 548.0)
            if cdist < 28.0:
                cw = 1.0 - smoothstep(12.0, 28.0, cdist)
                church_base_y = get_world_y(1352.0, 548.0) + 0.10
                y = y * (1.0 - cw) + church_base_y * cw
            row.append(bm.verts.new(to_blender(x, y, z)))
        grid.append(row)

    for iz in range(seg_z):
        for ix in range(seg_x):
            bm.faces.new((grid[iz][ix], grid[iz + 1][ix], grid[iz + 1][ix + 1], grid[iz][ix + 1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Mountain_Terrain")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    vcol = mesh.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')
    piste_tints = {
        "novice":       (0.84, 0.97, 0.88),
        "easy":         (0.83, 0.92, 1.00),
        "intermediate": (0.98, 0.90, 0.90),
        "advanced":     (0.85, 0.88, 0.94),
        "freeride":     (0.90, 0.93, 0.98),
    }

    def calc_color(x, z):
        alt = sample_ign_alt(x, z)
        nrm = get_world_normal(x, z)
        r, g, b = 0.95, 0.97, 1.00

        # Lower Vallouise valley (< 1360m) transitions gently to winter alpine meadows & frosted pines
        if alt < 1360.0:
            vt = clamp((1360.0 - alt) / 220.0, 0.0, 0.65)
            r = r * (1 - vt) + 0.72 * vt
            g = g * (1 - vt) + 0.79 * vt
            b = b * (1 - vt) + 0.74 * vt

        pdist, pdiff, ptype = nearest_piste_info(x, z)
        rdist = nearest_road_dist(x, z)

        if rdist < 14.0:
            # Subtle plowed snowy road shoulder tint under the 3D road ribbon
            rb = clamp(1.0 - rdist / 14.0, 0.0, 1.0) * 0.55
            r = r * (1 - rb) + 0.45 * rb
            g = g * (1 - rb) + 0.48 * rb
            b = b * (1 - rb) + 0.52 * rb
        elif pdist < 24.0:
            blend = clamp(1.0 - (pdist / 24.0), 0.0, 1.0) * 0.65
            tr, tg, tb = (0.76, 0.93, 1.00) if ptype == "snow_park" else piste_tints.get(pdiff, (0.86, 0.94, 1.00))
            r = r * (1 - blend) + tr * blend
            g = g * (1 - blend) + tg * blend
            b = b * (1 - blend) + tb * blend
        else:
            steep = 1.0 - nrm.y
            if steep > 0.22:
                st = clamp((steep - 0.22) * 3.8, 0.0, 0.90)
                r = r * (1 - st) + 0.42 * st
                g = g * (1 - st) + 0.46 * st
                b = b * (1 - st) + 0.53 * st

        grain = math.sin(x * 0.07) * math.cos(z * 0.07) * 0.014
        return (clamp(r + grain, 0.0, 1.0), clamp(g + grain, 0.0, 1.0), clamp(b + grain, 0.0, 1.0), 1.0)

    verts = mesh.vertices
    v_colors = [calc_color(v.co.x, -v.co.y) for v in verts]
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            vcol.data[loop_idx].color = v_colors[mesh.loops[loop_idx].vertex_index]

    obj = bpy.data.objects.new("Mountain_Terrain", mesh)
    obj.data.materials.append(mat_terrain)
    link_obj(obj, col)
    return obj


# ============================================================
# 2. REAL 3D MOUNTAIN ROADS (FLAT DECK + SOLID EMBANKMENTS + LANE LINES!)
# ============================================================
def build_real_mountain_roads(col_roads):
    mat_asphalt = make_material("Mat_Alpine_Road", (0.20, 0.22, 0.26, 1.0), roughness=0.86)
    mat_embank  = make_material("Mat_Road_Embankment", (0.38, 0.37, 0.36, 1.0), roughness=0.95)
    mat_lines   = make_material("Mat_Road_Lines", (0.95, 0.96, 0.98, 1.0), roughness=0.55)

    bm_deck = bmesh.new()
    bm_emb  = bmesh.new()
    bm_line = bmesh.new()

    for r in CLEAN_ROADS:
        pts = r["pts"]
        hw = r["hw"]
        kind = r["kind"]
        if len(pts) < 2:
            continue

        # Compute clean miter-clamped lateral normals at every cross-section
        seg_normals = []
        for i in range(len(pts) - 1):
            dx = pts[i + 1][0] - pts[i][0]
            dz = pts[i + 1][2] - pts[i][2]
            L = math.hypot(dx, dz)
            if L < 1e-4:
                seg_normals.append((0.0, 1.0))
            else:
                seg_normals.append((-dz / L, dx / L))

        prev_l = prev_r = None
        prev_el = prev_er = prev_ol = prev_or = None
        prev_cl = prev_cr = None
        dash_acc = 0.0

        for i, (px, py, pz) in enumerate(pts):
            if i == 0:
                nx, nz = seg_normals[0]
                miter = 1.0
            elif i == len(pts) - 1:
                nx, nz = seg_normals[-1]
                miter = 1.0
            else:
                n0x, n0z = seg_normals[i - 1]
                n1x, n1z = seg_normals[i]
                bx, bz = n0x + n1x, n0z + n1z
                bl = math.hypot(bx, bz)
                if bl < 1e-3:
                    nx, nz, miter = n1x, n1z, 1.0
                else:
                    nx, nz = bx / bl, bz / bl
                    dot = max(0.45, nx * n1x + nz * n1z)
                    miter = min(1.35, 1.0 / dot)

            eff_hw = hw * miter
            lx, lz = px + nx * eff_hw, pz + nz * eff_hw
            rx, rz = px - nx * eff_hw, pz - nz * eff_hw

            # 1) FLAT horizontal asphalt deck (left and right at EXACT same py -> zero sideways tilt!)
            vl = bm_deck.verts.new(to_blender(lx, py, lz))
            vr = bm_deck.verts.new(to_blender(rx, py, rz))
            if prev_l is not None:
                try:
                    bm_deck.faces.new((prev_l, prev_r, vr, vl))
                except ValueError:
                    pass
            prev_l, prev_r = vl, vr

            # 2) Solid 3D Retaining Embankment / Sloped Shoulder anchored deep into mountain!
            skirt_w = eff_hw + 4.4
            olx, olz = px + nx * skirt_w, pz + nz * skirt_w
            orx, orz = px - nx * skirt_w, pz - nz * skirt_w
            oly = min(get_world_y(olx, olz) - 2.2, py - 5.2)
            ory = min(get_world_y(orx, orz) - 2.2, py - 5.2)

            el = bm_emb.verts.new(to_blender(lx, py - 0.02, lz))
            er = bm_emb.verts.new(to_blender(rx, py - 0.02, rz))
            ol = bm_emb.verts.new(to_blender(olx, oly, olz))
            orv = bm_emb.verts.new(to_blender(orx, ory, orz))
            if prev_el is not None:
                try:
                    bm_emb.faces.new((prev_ol, prev_el, el, ol))
                    bm_emb.faces.new((prev_er, prev_or, orv, er))
                except ValueError:
                    pass
            prev_el, prev_er, prev_ol, prev_or = el, er, ol, orv

            # 3) Crisp dashed center line on major mountain roads (helps read hairpins at 250 km/h!)
            if kind in ("primary", "secondary", "tertiary"):
                if i > 0:
                    dash_acc += math.hypot(px - pts[i - 1][0], pz - pts[i - 1][2])
                clw = 0.14
                cl = bm_line.verts.new(to_blender(px + nx * clw, py + 0.045, pz + nz * clw))
                cr = bm_line.verts.new(to_blender(px - nx * clw, py + 0.045, pz - nz * clw))
                if prev_cl is not None and (int(dash_acc / 9.0) % 2 == 0):
                    try:
                        bm_line.faces.new((prev_cl, prev_cr, cr, cl))
                    except ValueError:
                        pass
                prev_cl, prev_cr = cl, cr

    for mname, bm_src, mat in [
        ("Mountain_Roads_Deck", bm_deck, mat_asphalt),
        ("Mountain_Roads_Embankment", bm_emb, mat_embank),
        ("Mountain_Roads_Lines", bm_line, mat_lines),
    ]:
        bm_src.normal_update()
        for f in bm_src.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        mesh = bpy.data.meshes.new(mname)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(mname, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_roads)
    print(f"      Built {len(CLEAN_ROADS)} clean flat-deck drivable mountain roads with solid embankments")


# ============================================================
# 3. REAL OSM SKI LIFTS (7 PLAYABLE GONDOLA EGG LIFTS)
# ============================================================
def build_real_osm_lifts(col_lifts):
    MAJOR_LIFTS = [
        # Puy-Saint-Vincent (7 real lifts)
        ("Les Prés",       (0.96, 0.36, 0.12, 1.0), [0xef4444, 0xf97316, 0xfacc15], 16),
        ("Crête des Bans", (0.06, 0.56, 0.90, 1.0), [0x38bdf8, 0x0ea5e9, 0x22c55e], 16),
        ("Pendine",        (0.86, 0.15, 0.15, 1.0), [0xef4444, 0xfacc15, 0xf97316], 14),
        ("Bergerie",       (0.14, 0.72, 0.38, 1.0), [0x22c55e, 0x38bdf8, 0xfacc15], 12),
        ("Escapade",       (0.95, 0.62, 0.08, 1.0), [0xf97316, 0xfacc15],           10),
        ("Rocher Noir",    (0.58, 0.25, 0.88, 1.0), [0xa855f7, 0x38bdf8],           10),
        ("TSF Lauzes",     (0.10, 0.68, 0.78, 1.0), [0x06b6d4, 0xfacc15],           10),
        # Pelvoux-Vallouise (3 real lifts: Front de neige -> 2300m + Puy Aillaud!)
        ("Préron",         (0.08, 0.48, 0.88, 1.0), [0x2563eb, 0x38bdf8, 0xf8fafc], 14),
        ("Crête",          (0.92, 0.24, 0.24, 1.0), [0xdc2626, 0xfacc15, 0xf8fafc], 12),
        ("Ajourdines",     (0.14, 0.72, 0.44, 1.0), [0x16a34a, 0x38bdf8],           10),
    ]

    mat_steel = make_material("Mat_Lift_Steel", (0.24, 0.29, 0.37, 1.0), roughness=0.4, metallic=0.7)
    mat_wood  = make_material("Mat_Lift_Wood",  (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_cable = make_material("Mat_Lift_Cable", (0.12, 0.14, 0.18, 1.0), roughness=0.5, metallic=0.8)
    mat_pad   = make_material("Mat_Lift_Pad",   (0.14, 0.80, 0.44, 1.0), roughness=0.5, emission=(0.14, 0.80, 0.44, 1.0))

    lifts_meta = []
    bm_steel, bm_wood, bm_cable, bm_pad = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()

    def add_box_bm(bm_t, center_g, size_g, yaw=0.0):
        sx, sy, sz = size_g
        mx = Matrix.Translation(to_blender(*center_g)) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Diagonal((sx, sz, sy, 1.0))
        bmesh.ops.create_cube(bm_t, size=1.0, matrix=mx)

    def add_cyl_bm(bm_t, p0_g, p1_g, r, segs=6):
        a, b = to_blender(*p0_g), to_blender(*p1_g)
        diff = b - a
        L = diff.length
        if L < 1e-4:
            return
        rot = Vector((0, 0, 1)).rotation_difference(diff.normalized()).to_matrix().to_4x4()
        bmesh.ops.create_cone(bm_t, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=L, matrix=Matrix.Translation((a + b) * 0.5) @ rot)

    osm_by_name = {lf["name"]: lf for lf in OSM["lifts"]}
    for name, roof_col, palette, cab_count in MAJOR_LIFTS:
        lf = osm_by_name.get(name)
        if not lf:
            continue
        pts = list(lf["pts"])
        if sample_ign_alt(*pts[0]) > sample_ign_alt(*pts[-1]):
            pts.reverse()

        bx, bz = pts[0]
        sx, sz = pts[-1]
        by, sy = get_world_y(bx, bz), get_world_y(sx, sz)
        alt_b, alt_s = round(sample_ign_alt(bx, bz)), round(sample_ign_alt(sx, sz))

        line_dir = Vector((sx - bx, sz - bz)).normalized()
        perp = Vector((-line_dir.y, line_dir.x))
        line_yaw = math.atan2(line_dir.x, -line_dir.y)

        mat_roof = make_material(f"Mat_Roof_{name}", roof_col, roughness=0.45)
        for tag, x, y, z in [("Base", bx, by, bz), ("Top", sx, sy, sz)]:
            add_box_bm(bm_wood, (x, y + 0.2, z), (13.0, 2.0, 16.0), line_yaw)
            px, pz = x + perp.x * 5.0, z + perp.y * 5.0
            add_box_bm(bm_pad, (px, get_world_y(px, pz) + 0.55, pz), (5.0, 0.3, 8.0), line_yaw)
            create_box(f"Station_{name}_{tag}_Roof", col_lifts, (x, y + 6.4, z), (14.5, 1.0, 17.5), mat_roof, line_yaw)
            for cx_off in (-5.5, 5.5):
                for cz_off in (-6.5, 6.5):
                    px_c = x + perp.x * cx_off + line_dir.x * cz_off
                    pz_c = z + perp.y * cx_off + line_dir.y * cz_off
                    add_box_bm(bm_steel, (px_c, y + 3.2, pz_c), (0.7, 6.6, 0.7), line_yaw)

        center_nodes = [[bx, by + 4.8, bz]]
        total_2d = math.hypot(sx - bx, sz - bz)
        n_pylons = max(3, int(total_2d / 160.0))
        for k in range(1, n_pylons):
            frac = k / n_pylons
            px = bx + (sx - bx) * frac
            pz = bz + (sz - bz) * frac
            py = get_world_y(px, pz)
            top_y = py + 14.5
            add_cyl_bm(bm_steel, (px, py - 2.5, pz), (px, top_y, pz), 0.55, 6)
            add_cyl_bm(bm_steel, (px - perp.x * 3.6, top_y, pz - perp.y * 3.6), (px + perp.x * 3.6, top_y, pz + perp.y * 3.6), 0.35, 5)
            center_nodes.append([px, top_y, pz])
        center_nodes.append([sx, sy + 4.8, sz])

        off = 3.0
        up_nodes = [[round(n[0] + perp.x * off, 1), round(n[1], 1), round(n[2] + perp.y * off, 1)] for n in center_nodes]
        dn_nodes = [[round(n[0] - perp.x * off, 1), round(n[1], 1), round(n[2] - perp.y * off, 1)] for n in reversed(center_nodes)]

        for i in range(len(up_nodes) - 1):
            add_cyl_bm(bm_cable, up_nodes[i], up_nodes[i + 1], 0.10, 4)
            add_cyl_bm(bm_cable, dn_nodes[i], dn_nodes[i + 1], 0.10, 4)

        ex_sx, ex_sz = sx + perp.x * 11.0, sz + perp.y * 11.0
        ex_bx, ex_bz = bx + perp.x * 11.0, bz + perp.y * 11.0
        lifts_meta.append({
            "id": f"Lift_{name}",
            "name": f"Œufs {name} ({alt_b}m → {alt_s}m)",
            "baseStation": [round(bx + perp.x * 5.0, 1), round(by + 0.5, 1), round(bz + perp.y * 5.0, 1)],
            "summitStation": [round(sx + perp.x * 5.0, 1), round(sy + 0.5, 1), round(sz + perp.y * 5.0, 1)],
            "exitSummitPos": [round(ex_sx, 1), round(get_world_y(ex_sx, ex_sz), 1), round(ex_sz, 1)],
            "exitBasePos": [round(ex_bx, 1), round(get_world_y(ex_bx, ex_bz), 1), round(ex_bz, 1)],
            "upNodes": up_nodes, "downNodes": dn_nodes,
            "palette": palette, "cabinCount": cab_count
        })

    for mname, bm_src, mat in [
        ("Lifts_Pylons_Steel", bm_steel, mat_steel),
        ("Lifts_Stations_Deck", bm_wood, mat_wood),
        ("Lifts_Cables", bm_cable, mat_cable),
        ("Lifts_Boarding_Pads", bm_pad, mat_pad),
    ]:
        mesh = bpy.data.meshes.new(mname)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(mname, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_lifts)

    return lifts_meta


# ============================================================
# 4. SNOWPARK KICKERS, RAILS & PISTE MARKER POLES
# ============================================================
def build_snowpark_and_markers(col_terrain, col_props):
    mat_kicker = make_material("Mat_Kicker_Snow", (0.95, 0.98, 1.0, 1.0), roughness=0.72)
    mat_orange = make_material("Mat_Park_Orange", (0.98, 0.45, 0.09, 1.0), roughness=0.45)
    mat_cyan   = make_material("Mat_Park_Cyan",   (0.22, 0.74, 0.97, 1.0), roughness=0.45)
    mat_red    = make_material("Mat_Park_Red",    (0.94, 0.27, 0.27, 1.0), roughness=0.45)
    mat_rail   = make_material("Mat_Park_Rail",   (0.98, 0.80, 0.08, 1.0), roughness=0.3, metallic=0.65)
    mat_leg    = make_material("Mat_Rail_Leg",    (0.20, 0.25, 0.33, 1.0), roughness=0.6, metallic=0.4)

    # Shifted exact coordinates matching real OSM Snowpark (-1311, -1644) & main lines
    kicker_spots = [
        ("Kicker_01_SnowparkS", -1265.0, -1615.0, 18.0, 22.0, 4.6, mat_cyan),
        ("Kicker_02_SnowparkM", -1165.0, -1555.0, 20.0, 26.0, 6.2, mat_orange),
        ("Kicker_03_SnowparkL", -1055.0, -1485.0, 24.0, 34.0, 9.8, mat_red),
        ("Kicker_04_Pendine",   -1575.0, -1915.0, 22.0, 30.0, 8.2, mat_red),
        ("Kicker_05_CreteBans",  -315.0, -1825.0, 22.0, 30.0, 8.5, mat_red),
        ("Kicker_06_Bergerie",    -18.0, -1005.0, 18.0, 24.0, 5.8, mat_orange),
        ("Kicker_07_Retour1400", 1060.0,   195.0, 20.0, 26.0, 6.4, mat_cyan),
        ("Kicker_08_PelvouxCrete", -1250.0, 4210.0, 22.0, 28.0, 7.6, mat_red),
        ("Kicker_09_PelvouxPreron", -260.0, 4590.0, 18.0, 24.0, 5.8, mat_cyan),
    ]

    for kname, kx, kz, kw, klen, kh, accent_mat in kicker_spots:
        d = get_downhill_dir_xz(kx, kz)
        p = Vector((-d.y, d.x))
        seg_u, seg_v = 10, 16
        bm = bmesh.new()
        grid = []
        for iv in range(seg_v + 1):
            row = []
            along = -klen + (iv / seg_v) * (klen + 4.5)
            for iu in range(seg_u + 1):
                across = ((iu / seg_u) - 0.5) * (kw + 5.0)
                wx = kx + d.x * along + p.x * across
                wz = kz + d.y * along + p.y * across
                s_mask = 1.0 - clamp((abs(across) - kw * 0.42) / 3.2, 0.0, 1.0)
                s_mask = s_mask * s_mask * (3.0 - 2.0 * s_mask)
                if along <= 0.0:
                    t = clamp((along + klen) / klen, 0.0, 1.0)
                    lift = kh * t * t * s_mask
                else:
                    t = clamp(along / 4.5, 0.0, 1.0)
                    lift = kh * ((1.0 - t) ** 2.8) * s_mask
                row.append(bm.verts.new(to_blender(wx, get_world_y(wx, wz) + lift + 0.06, wz)))
            grid.append(row)
        for iv in range(seg_v):
            for iu in range(seg_u):
                bm.faces.new((grid[iv][iu], grid[iv + 1][iu], grid[iv + 1][iu + 1], grid[iv][iu + 1]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(kname)
        bm.to_mesh(mesh)
        bm.free()
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        obj = bpy.data.objects.new(kname, mesh)
        obj.data.materials.append(mat_kicker)
        link_obj(obj, col_terrain)

        lx0, lz0 = kx - p.x * kw * 0.45, kz - p.y * kw * 0.45
        lx1, lz1 = kx + p.x * kw * 0.45, kz + p.y * kw * 0.45
        create_cylinder_between(
            f"{kname}_Lip", col_props,
            (lx0, get_world_y(lx0, lz0) + kh + 0.18, lz0),
            (lx1, get_world_y(lx1, lz1) + kh + 0.18, lz1),
            0.26, 6, accent_mat
        )

    rail_spots = [
        ("Rail_Snowpark_1", -1215.0, -1580.0, 42.0, True),
        ("Rail_Snowpark_2", -1110.0, -1520.0, 48.0, False),
        ("Rail_Crete_1",     -275.0, -1715.0, 45.0, False),
        ("Rail_1800_Box",     185.0,  -445.0, 38.0, True),
    ]
    rail_meta = []
    for rname, rx, rz, rlen, is_box in rail_spots:
        d = get_downhill_dir_xz(rx, rz)
        x0, z0 = rx, rz
        x1, z1 = rx + d.x * rlen, rz + d.y * rlen
        y0 = get_world_y(x0, z0) + (0.85 if is_box else 1.2)
        y1 = get_world_y(x1, z1) + (0.85 if is_box else 1.2)
        create_cylinder_between(rname, col_props, (x0, y0, z0), (x1, y1, z1), 0.55 if is_box else 0.18, 8, mat_rail)
        for t in (0.0, 0.5, 1.0):
            lx, lz = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
            create_cylinder_between(f"{rname}_L{t}", col_props, (lx, get_world_y(lx, lz) - 0.5, lz), (lx, y0 + (y1 - y0) * t, lz), 0.12, 5, mat_leg)
        rail_meta.append({
            "name": rname, "p0": [round(x0, 1), round(y0, 1), round(z0, 1)], "p1": [round(x1, 1), round(y1, 1), round(z1, 1)],
            "width": 1.6 if is_box else 0.35, "isBox": is_box
        })

    # Piste marker poles
    diff_colors = {
        "novice":       ("Poles_Green", (0.13, 0.77, 0.37, 1.0)),
        "easy":         ("Poles_Blue",  (0.14, 0.58, 0.96, 1.0)),
        "intermediate": ("Poles_Red",   (0.92, 0.22, 0.22, 1.0)),
        "advanced":     ("Poles_Black", (0.12, 0.14, 0.18, 1.0)),
    }
    pole_bms = {k: bmesh.new() for k in diff_colors}
    for p in OSM["pistes"]:
        diff = p.get("difficulty", "easy")
        if diff not in pole_bms:
            diff = "easy"
        bm_p = pole_bms[diff]
        pts = p["pts"]
        acc = 0.0
        for i in range(len(pts) - 1):
            ax, az = pts[i]
            bx, bz = pts[i + 1]
            acc += math.hypot(bx - ax, bz - az)
            if acc >= 150.0:
                acc = 0.0
                bmesh.ops.create_cone(bm_p, cap_ends=True, segments=5, radius1=0.14, radius2=0.14, depth=2.6, matrix=Matrix.Translation(to_blender(bx, get_world_y(bx, bz) + 1.2, bz)))
    for diff, (mname, col_rgba) in diff_colors.items():
        bm_p = pole_bms[diff]
        if len(bm_p.verts) > 0:
            mesh = bpy.data.meshes.new(mname)
            bm_p.to_mesh(mesh)
            obj = bpy.data.objects.new(mname, mesh)
            obj.data.materials.append(make_material(f"Mat_{mname}", col_rgba, roughness=0.45))
            link_obj(obj, col_props)
        bm_p.free()

    return rail_meta


# ============================================================
# 5. REAL OSM VILLAGE BUILDINGS (VALLOUISE, LE PUY, 1400, 1600, 1800) + FOREST
# ============================================================
def build_villages_and_forest(col_props):
    mat_walls = make_material("Mat_Village_Walls", (0.82, 0.77, 0.70, 1.0), roughness=0.86)
    mat_roof  = make_material("Mat_Village_Roof",  (0.45, 0.29, 0.22, 1.0), roughness=0.82)
    mat_spire = make_material("Mat_Church_Spire",  (0.68, 0.72, 0.78, 1.0), roughness=0.55)
    mat_pad   = make_material("Mat_Moto_Pad",      (0.98, 0.55, 0.12, 1.0), roughness=0.50, emission=(0.98, 0.45, 0.08, 1.0))

    obstacles = []
    bm_walls, bm_roofs = bmesh.new(), bmesh.new()

    # Keep Snowmobile/Bike pads, Helipad, Church & spawn plazas clear of random OSM buildings!
    clear_zones = [
        (132.0, -482.0, 28.0),  # Station 1800 Motos Pad
        (162.0, -485.0, 26.0),  # Station 1800 Helipad
        (638.0, 2710.0, 30.0),  # Vallouise Village Plaza + Motos Pad
        (664.0, 2708.0, 24.0),  # Vallouise Helipad
        (1387.0, 508.0, 28.0),  # PSV 1400 Les Pres Lift
        (1352.0, 548.0, 28.0),  # Eglise de Puy-Saint-Vincent (Enterable!)
        (1432.0, 559.0, 24.0),  # PSV 1400 Road Bike Pad
        (446.0, -320.0, 24.0),  # Station 1600
        (492.0, 4782.0, 32.0),  # Pelvoux-Vallouise Front de Neige (Preron)
        (544.0, 4802.0, 24.0),  # Pelvoux-Vallouise Road Bike/Moto Pad
    ]

    # Sample up to 640 real OSM buildings cleanly distributed across PSV, Vallouise & Pelvoux-Vallouise!
    raw_b = OSM.get("buildings", [])
    step = max(1, len(raw_b) // 760)
    placed = []
    for idx in range(0, len(raw_b), step):
        if len(placed) >= 640:
            break
        bx, bz, bw, bd = raw_b[idx]
        if not (X_MIN + 60 < bx < X_MAX - 60 and Z_MIN + 60 < bz < Z_MAX - 60):
            continue
        if any(math.hypot(bx - cx, bz - cz) < cr for cx, cz, cr in clear_zones):
            continue
        # Avoid overlapping buildings too tightly
        b_rad = math.hypot(bw, bd) * 0.5
        if any(math.hypot(bx - px, bz - pz) < (b_rad + pr + 2.5) for px, pz, pr in placed):
            continue
        # STRICT road clearance: account for full building radius + road half-width + embankment/sidewalk!
        rdist, rhw, _ = nearest_road_info(bx, bz)
        if rdist < (b_rad + rhw + 5.5):
            continue

        by = get_world_y(bx, bz)
        bh = clamp(6.0 + (bw + bd) * 0.18, 6.5, 13.5)
        mx_w = Matrix.Translation(to_blender(bx, by + bh * 0.5 - 2.0, bz)) @ Matrix.Diagonal((bw, bd, bh + 4.0, 1.0))
        bmesh.ops.create_cube(bm_walls, size=1.0, matrix=mx_w)
        mx_r = Matrix.Translation(to_blender(bx, by + bh + bh * 0.25, bz)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z')
        bmesh.ops.create_cone(bm_roofs, cap_ends=True, segments=4, radius1=max(bw, bd) * 0.76, radius2=0.0, depth=bh * 0.55, matrix=mx_r)
        placed.append((bx, bz, b_rad))
        obstacles.append({"x": round(bx, 1), "z": round(bz, 1), "r": round(max(bw, bd) * 0.52, 1), "type": "chalet"})

    for mname, bm_src, mat in [("Villages_OSM_Walls", bm_walls, mat_walls), ("Villages_OSM_Roofs", bm_roofs, mat_roof)]:
        mesh = bpy.data.meshes.new(mname)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(mname, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_props)

    # Iconic Clocher de l'Eglise Saint-Etienne de Vallouise!
    vx, vz = 612.0, 2732.0
    vy = get_world_y(vx, vz)
    create_box("Vallouise_Church_Tower", col_props, (vx, vy + 10.0, vz), (7.0, 22.0, 7.0), mat_walls)
    bm_sp = bmesh.new()
    bmesh.ops.create_cone(bm_sp, cap_ends=True, segments=4, radius1=5.2, radius2=0.0, depth=14.0, matrix=Matrix.Translation(to_blender(vx, vy + 28.0, vz)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z'))
    mesh_sp = bpy.data.meshes.new("Vallouise_Church_Spire")
    bm_sp.to_mesh(mesh_sp)
    bm_sp.free()
    obj_sp = bpy.data.objects.new("Vallouise_Church_Spire", mesh_sp)
    obj_sp.data.materials.append(mat_spire)
    link_obj(obj_sp, col_props)

    # Snowmobile Parking Pads: Station 1800 (4 motos) + Vallouise Village (2 motos)!
    create_box("Snowmobile_Pad_1800", col_props, (132.0, get_world_y(132.0, -482.0) + 0.25, -482.0), (26.0, 1.4, 12.0), mat_pad)
    create_box("Snowmobile_Pad_Vallouise", col_props, (640.0, get_world_y(640.0, 2710.0) + 0.25, 2710.0), (18.0, 1.4, 10.0), mat_pad)

    # ============================================================
    # 5B. ENTERABLE CHURCH IN PUY-SAINT-VINCENT (WEAPON STASH INSIDE!)
    # ============================================================
    cx, cz = 1352.0, 548.0
    fy = get_world_y(cx, cz) + 0.42
    mat_ch_stone = make_material("Mat_Church_Stone", (0.86, 0.82, 0.75, 1.0), roughness=0.88)
    mat_ch_floor = make_material("Mat_Church_Floor", (0.46, 0.44, 0.42, 1.0), roughness=0.82)
    mat_ch_wood  = make_material("Mat_Church_Wood",  (0.42, 0.24, 0.13, 1.0), roughness=0.80)
    mat_ch_roof  = make_material("Mat_Church_Roof",  (0.24, 0.27, 0.33, 1.0), roughness=0.72)
    mat_ch_glass = make_material("Mat_Church_Glass", (0.98, 0.78, 0.28, 1.0), roughness=0.25, emission=(0.98, 0.72, 0.22, 1.0))
    mat_ch_gold  = make_material("Mat_Church_Gold",  (0.98, 0.80, 0.18, 1.0), roughness=0.25, metallic=0.85, emission=(0.95, 0.75, 0.12, 1.0))

    # Flat walkable stone floor + entrance ramp (included in Three.js collider!)
    bm_fl = bmesh.new()
    bmesh.ops.create_cube(bm_fl, size=1.0, matrix=Matrix.Translation(to_blender(cx, fy - 1.2, cz)) @ Matrix.Diagonal((21.6, 14.0, 2.4, 1.0)))
    bmesh.ops.create_cube(bm_fl, size=1.0, matrix=Matrix.Translation(to_blender(cx + 12.0, fy - 1.35, cz)) @ Matrix.Diagonal((4.0, 6.2, 2.2, 1.0)))
    mesh_fl = bpy.data.meshes.new("PSV_Church_Floor")
    bm_fl.to_mesh(mesh_fl)
    bm_fl.free()
    obj_fl = bpy.data.objects.new("PSV_Church_Floor", mesh_fl)
    obj_fl.data.materials.append(mat_ch_floor)
    link_obj(obj_fl, col_props)

    # Hollow Nave Walls with wide open doorway on +X facing PSV 1400 plaza!
    bm_ch_w = bmesh.new()
    def add_ch_box(bm_t, px, py, pz, sx, sy, sz, rx=0.0):
        mx = Matrix.Translation(to_blender(px, py, pz)) @ Matrix.Rotation(rx, 4, 'X') @ Matrix.Diagonal((sx, sz, sy, 1.0))
        bmesh.ops.create_cube(bm_t, size=1.0, matrix=mx)

    add_ch_box(bm_ch_w, cx - 9.8, fy + 4.0, cz,       0.9, 8.0, 13.0)  # Back wall (West)
    add_ch_box(bm_ch_w, cx,       fy + 4.0, cz - 6.3, 20.4, 8.0, 0.9)  # North wall
    add_ch_box(bm_ch_w, cx,       fy + 4.0, cz + 6.3, 20.4, 8.0, 0.9)  # South wall
    # Front facade (+X) with 4.8m wide x 5.2m tall OPEN DOORWAY!
    add_ch_box(bm_ch_w, cx + 9.8, fy + 4.0, cz - 4.45, 0.9, 8.0, 4.1)
    add_ch_box(bm_ch_w, cx + 9.8, fy + 4.0, cz + 4.45, 0.9, 8.0, 4.1)
    add_ch_box(bm_ch_w, cx + 9.8, fy + 6.6, cz,        1.0, 2.8, 5.2)
    # Iconic Bell Tower (Clocher) at back-north corner
    add_ch_box(bm_ch_w, cx - 7.8, fy + 10.5, cz - 5.2, 5.0, 21.0, 5.0)
    # Stone Altar inside near back wall
    add_ch_box(bm_ch_w, cx - 6.4, fy + 0.65, cz, 2.2, 1.3, 4.6)

    mesh_cw = bpy.data.meshes.new("PSV_Church_Walls")
    bm_ch_w.to_mesh(mesh_cw)
    bm_ch_w.free()
    obj_cw = bpy.data.objects.new("PSV_Church_Walls", mesh_cw)
    obj_cw.data.materials.append(mat_ch_stone)
    link_obj(obj_cw, col_props)

    # Pitched Slate Roof + Tall Pointed Bell Tower Spire
    bm_ch_r = bmesh.new()
    add_ch_box(bm_ch_r, cx, fy + 9.6, cz - 3.6, 22.0, 0.7, 8.2, rx=0.48)
    add_ch_box(bm_ch_r, cx, fy + 9.6, cz + 3.6, 22.0, 0.7, 8.2, rx=-0.48)
    bmesh.ops.create_cone(
        bm_ch_r, cap_ends=True, segments=4, radius1=3.8, radius2=0.0, depth=12.0,
        matrix=Matrix.Translation(to_blender(cx - 7.8, fy + 27.0, cz - 5.2)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z')
    )
    mesh_cr = bpy.data.meshes.new("PSV_Church_Roof")
    bm_ch_r.to_mesh(mesh_cr)
    bm_ch_r.free()
    obj_cr = bpy.data.objects.new("PSV_Church_Roof", mesh_cr)
    obj_cr.data.materials.append(mat_ch_roof)
    link_obj(obj_cr, col_props)

    # Interior Wooden Pews, Door Frame & Stash Crates
    bm_ch_wd = bmesh.new()
    for px_off in (-1.2, 2.8):
        for pz_off in (-3.6, 3.6):
            add_ch_box(bm_ch_wd, cx + px_off, fy + 0.45, cz + pz_off, 1.1, 0.9, 3.8)
    # Secret wooden weapon crates tucked behind pews & altar
    add_ch_box(bm_ch_wd, cx + 1.8, fy + 0.35, cz - 5.0, 1.2, 0.7, 1.0)
    add_ch_box(bm_ch_wd, cx - 2.2, fy + 0.35, cz + 5.0, 1.2, 0.7, 1.0)
    add_ch_box(bm_ch_wd, cx - 8.4, fy + 0.40, cz - 2.4, 1.4, 0.8, 1.4)
    add_ch_box(bm_ch_wd, cx - 8.4, fy + 0.40, cz + 2.4, 1.4, 0.8, 1.4)
    mesh_cwd = bpy.data.meshes.new("PSV_Church_Interior_Wood")
    bm_ch_wd.to_mesh(mesh_cwd)
    bm_ch_wd.free()
    obj_cwd = bpy.data.objects.new("PSV_Church_Interior_Wood", mesh_cwd)
    obj_cwd.data.materials.append(mat_ch_wood)
    link_obj(obj_cwd, col_props)

    # Glowing Stained Glass Windows + Golden Cross on Bell Tower
    bm_gl = bmesh.new()
    for wx_off in (-4.5, 0.0, 4.5):
        add_ch_box(bm_gl, cx + wx_off, fy + 4.8, cz - 6.3, 1.8, 3.2, 1.1)
        add_ch_box(bm_gl, cx + wx_off, fy + 4.8, cz + 6.3, 1.8, 3.2, 1.1)
    add_ch_box(bm_gl, cx + 9.8, fy + 6.8, cz, 1.15, 1.7, 1.7)  # Front rose window
    mesh_gl = bpy.data.meshes.new("PSV_Church_Windows")
    bm_gl.to_mesh(mesh_gl)
    bm_gl.free()
    obj_gl = bpy.data.objects.new("PSV_Church_Windows", mesh_gl)
    obj_gl.data.materials.append(mat_ch_glass)
    link_obj(obj_gl, col_props)

    bm_gld = bmesh.new()
    add_ch_box(bm_gld, cx - 7.8, fy + 33.8, cz - 5.2, 0.35, 3.2, 0.35)
    add_ch_box(bm_gld, cx - 7.8, fy + 34.4, cz - 5.2, 0.35, 0.35, 2.0)
    mesh_gld = bpy.data.meshes.new("PSV_Church_Cross")
    bm_gld.to_mesh(mesh_gld)
    bm_gld.free()
    obj_gld = bpy.data.objects.new("PSV_Church_Cross", mesh_gld)
    obj_gld.data.materials.append(mat_ch_gold)
    link_obj(obj_gld, col_props)

    # ============================================================
    # 5C. STATION 1800 ALPINE HELIPAD (FOR 320 KM/H HELICOPTER!)
    # ============================================================
    hx, hz = 162.0, -485.0
    hy = get_world_y(hx, hz) + 1.4
    mat_heli_pad = make_material("Mat_Helipad_Concrete", (0.26, 0.29, 0.34, 1.0), roughness=0.82)
    mat_heli_yel = make_material("Mat_Helipad_Yellow",   (0.98, 0.80, 0.12, 1.0), roughness=0.45, emission=(0.95, 0.72, 0.08, 1.0))

    bm_hp = bmesh.new()
    bmesh.ops.create_cone(
        bm_hp, cap_ends=True, segments=16, radius1=11.0, radius2=10.2, depth=5.6,
        matrix=Matrix.Translation(to_blender(hx, hy - 2.8, hz))
    )
    mesh_hp = bpy.data.meshes.new("Helipad_1800_Deck")
    bm_hp.to_mesh(mesh_hp)
    bm_hp.free()
    obj_hp = bpy.data.objects.new("Helipad_1800_Deck", mesh_hp)
    obj_hp.data.materials.append(mat_heli_pad)
    link_obj(obj_hp, col_props)

    # Big painted Yellow 'H' on the Helipad!
    bm_hm = bmesh.new()
    add_ch_box(bm_hm, hx - 2.2, hy + 0.06, hz, 1.1, 0.12, 6.2)
    add_ch_box(bm_hm, hx + 2.2, hy + 0.06, hz, 1.1, 0.12, 6.2)
    add_ch_box(bm_hm, hx,       hy + 0.06, hz, 4.4, 0.12, 1.1)
    mesh_hm = bpy.data.meshes.new("Helipad_1800_Markings")
    bm_hm.to_mesh(mesh_hm)
    bm_hm.free()
    obj_hm = bpy.data.objects.new("Helipad_1800_Markings", mesh_hm)
    obj_hm.data.materials.append(mat_heli_yel)
    link_obj(obj_hm, col_props)

    # Merged Meleze / Pine Forest across the 6km mountainside (outside pistes, roads & villages!)
    mat_trunk = make_material("Mat_Meleze_Trunk", (0.36, 0.23, 0.13, 1.0), roughness=0.92)
    mat_fol   = make_material("Mat_Meleze_Fol",   (0.11, 0.34, 0.19, 1.0), roughness=0.85)
    mat_cap   = make_material("Mat_Meleze_Cap",   (0.94, 0.96, 0.99, 1.0), roughness=0.80)

    bm_trunks, bm_fol, bm_caps = bmesh.new(), bmesh.new(), bmesh.new()
    seed = 20260505
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    tree_count = 0
    for _ in range(3800):
        if tree_count >= 820:
            break
        x = X_MIN + 140.0 + rand() * (X_MAX - X_MIN - 280.0)
        z = Z_MIN + 140.0 + rand() * (Z_MAX - Z_MIN - 280.0)
        alt = sample_ign_alt(x, z)
        if alt > 2050.0 or alt < 1140.0:
            continue
        pdist, _, _ = nearest_piste_info(x, z)
        if pdist < 28.0:
            continue
        if nearest_road_dist(x, z) < 20.0:
            continue
        if math.hypot(x - 1352.0, z - 548.0) < 28.0 or math.hypot(x - 162.0, z + 485.0) < 26.0:
            continue
        if any(abs(x - px) < 22.0 and abs(z - pz) < 22.0 for px, pz, _ in placed):
            continue

        s = 1.05 + rand() * 1.25
        y = get_world_y(x, z)
        rot_z = rand() * math.pi * 2.0
        for bm_t, cy_off, r1, r2, h in [
            (bm_trunks, 1.2, 0.45, 0.30, 2.8),
            (bm_fol,    4.2, 2.7,  0.15, 5.4),
            (bm_fol,    7.0, 2.0,  0.10, 4.4),
            (bm_caps,   9.0, 1.3,  0.02, 2.8),
        ]:
            mx = Matrix.Translation(to_blender(x, y + cy_off * s, z)) @ Matrix.Rotation(rot_z, 4, 'Z')
            bmesh.ops.create_cone(bm_t, cap_ends=True, segments=5, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=mx)
        obstacles.append({"x": round(x, 1), "z": round(z, 1), "r": round(1.1 * s, 2), "type": "tree"})
        tree_count += 1

    for mname, bm_src, mat in [
        ("Forest_Melezes_Trunks", bm_trunks, mat_trunk),
        ("Forest_Melezes_Foliage", bm_fol, mat_fol),
        ("Forest_Melezes_Caps", bm_caps, mat_cap),
    ]:
        mesh = bpy.data.meshes.new(mname)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(mname, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_props)

    print(f"      Placed {len(placed)} real OSM village buildings + {tree_count} meleze trees")
    return obstacles


def main():
    reset_scene()
    col_terrain = make_collection("IGN_Terrain_PSV_Vallouise_1to1")
    col_roads   = make_collection("Routes_Montagne_OSM")
    col_lifts   = make_collection("Remontees_Reelles_OSM")
    col_props   = make_collection("Villages_Park_Foret")
    col_meta    = make_collection("Spawns_Meta")

    mat_terrain = make_material("Mat_PSV_IGN_Snow", (1.0, 1.0, 1.0, 1.0), roughness=0.78, use_vcol=True)

    build_real_ign_terrain(col_terrain, mat_terrain)
    build_real_mountain_roads(col_roads)
    lifts_meta = build_real_osm_lifts(col_lifts)
    rails_meta = build_snowpark_and_markers(col_terrain, col_props)
    obstacles  = build_villages_and_forest(col_props)

    # 7 Spawn Points covering BOTH Puy-Saint-Vincent, Vallouise AND Pelvoux-Vallouise!
    spawns = [
        {"name": "PSV 1400 · Les Prés",  "x": 1402.0,  "z": 522.0,   "yaw": -2.35, "mode": "foot"},
        {"name": "PSV 1600 · Front",     "x": 460.0,   "z": -305.0,  "yaw": -2.35, "mode": "foot"},
        {"name": "PSV 1800 · Motos",     "x": 135.0,   "z": -465.0,  "yaw": -2.35, "mode": "foot"},
        {"name": "Snowpark (2305m)",     "x": -1310.0, "z": -1644.0, "yaw": 0.95,  "mode": "ski"},
        {"name": "La Pendine (2660m)",   "x": -1880.0, "z": -2100.0, "yaw": 0.95,  "mode": "ski"},
        {"name": "Vallouise (1168m)",    "x": 635.0,   "z": 2698.0,  "yaw": 3.10,  "mode": "foot"},
        {"name": "Pelvoux-Vallouise",    "x": 492.0,   "z": 4782.0,  "yaw": -1.35, "mode": "foot"},
    ]

    # 4 Snowmobiles at Station 1800 + 2 at Vallouise + 2 at Pelvoux-Vallouise Front de Neige!
    snowmobiles = [
        {"x": 122.0, "y": round(get_world_y(122.0, -482.0), 1), "z": -482.0, "yaw": -2.35, "color": 0xef4444},
        {"x": 129.0, "y": round(get_world_y(129.0, -482.0), 1), "z": -482.0, "yaw": -2.35, "color": 0x38bdf8},
        {"x": 136.0, "y": round(get_world_y(136.0, -482.0), 1), "z": -482.0, "yaw": -2.35, "color": 0xfacc15},
        {"x": 143.0, "y": round(get_world_y(143.0, -482.0), 1), "z": -482.0, "yaw": -2.35, "color": 0x22c55e},
        {"x": 636.0, "y": round(get_world_y(636.0, 2710.0), 1), "z": 2710.0, "yaw": 3.10,  "color": 0xf97316},
        {"x": 644.0, "y": round(get_world_y(644.0, 2710.0), 1), "z": 2710.0, "yaw": 3.10,  "color": 0xe879f9},
        {"x": 506.0, "y": round(get_world_y(506.0, 4786.0), 1), "z": 4786.0, "yaw": -1.35, "color": 0x38bdf8},
        {"x": 512.0, "y": round(get_world_y(512.0, 4790.0), 1), "z": 4790.0, "yaw": -1.35, "color": 0xef4444},
    ]

    for sp in spawns:
        create_empty(f"Spawn_{sp['name']}", col_meta, (sp["x"], get_world_y(sp["x"], sp["z"]), sp["z"]))

    # Hidden weapons inside Eglise de Puy-Saint-Vincent (2 Pistols + 2 Snipers!)
    ch_x, ch_z = 1352.0, 548.0
    ch_fy = round(get_world_y(ch_x, ch_z) + 0.42, 2)
    church_weapons = [
        {"id": 0, "kind": "pistol", "x": round(ch_x + 1.8, 1), "y": round(ch_fy + 0.92, 2), "z": round(ch_z - 5.0, 1)},
        {"id": 1, "kind": "pistol", "x": round(ch_x - 2.2, 1), "y": round(ch_fy + 0.92, 2), "z": round(ch_z + 5.0, 1)},
        {"id": 2, "kind": "sniper", "x": round(ch_x - 8.4, 1), "y": round(ch_fy + 1.02, 2), "z": round(ch_z - 2.4, 1)},
        {"id": 3, "kind": "sniper", "x": round(ch_x - 8.4, 1), "y": round(ch_fy + 1.02, 2), "z": round(ch_z + 2.4, 1)},
    ]

    heli_x, heli_z = 162.0, -485.0
    heli_y = round(get_world_y(heli_x, heli_z) + 1.4, 2)

    meta_payload = {
        "resort": "Puy-Saint-Vincent + Vallouise + Pelvoux-Vallouise 1:1 (9.3 km · IGN + OSM)",
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1),
        "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "altBase": ALT_BASE,
        "altScale": 1.0,
        "spawns": spawns,
        "snowmobiles": snowmobiles,
        "helicopter": {"x": heli_x, "y": heli_y, "z": heli_z, "yaw": -2.35},
        "church": {"x": ch_x, "y": ch_fy, "z": ch_z},
        "weapons": church_weapons,
        "lifts": lifts_meta,
        "rails": rails_meta,
        "obstacles": obstacles
    }
    create_empty("Pentu_Map_Meta", col_meta, (0.0, 0.0, 0.0), {"pentu_json": json.dumps(meta_payload)})

    sun_data = bpy.data.lights.new(name="Ecrins_Sun", type='SUN')
    sun_data.energy = 3.0
    sun_obj = bpy.data.objects.new(name="Ecrins_Sun", object_data=sun_data)
    sun_obj.rotation_euler = (0.7, 0.2, 0.5)
    link_obj(sun_obj, col_meta)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_lights=False,
        export_cameras=False
    )
    size_kb = os.path.getsize(GLB_OUT) / 1024.0
    print(f"[Pentu FULL 6.7km] Exported GLB: {GLB_OUT} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
