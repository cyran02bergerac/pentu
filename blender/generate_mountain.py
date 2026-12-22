"""
Pentu — REAL 1:1 Puy-Saint-Vincent Massif Builder for Blender (5.x)
Uses REAL official data cached in blender/psv_real_data/:
  - dem_grid.json : Official IGN Geoplateforme RGE ALTI (192x192, 4422m x 4445m, 1120m -> 2742m)
  - osm_ski.json  : 95 real ski pistes, 10 real lifts, and real village coordinates from OpenStreetMap

Generates:
  - blender/mountain.blend  (editable 1:1 Puy-Saint-Vincent scene)
  - assets/mountain.glb     (lightweight runtime GLB loaded by mountain-park.html)

Run headless:
  blender --background --python blender/generate_mountain.py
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

# Load real IGN DEM & OSM ski data
with open(os.path.join(DATA_DIR, "dem_grid.json"), "r", encoding="utf-8") as f:
    DEM = json.load(f)
with open(os.path.join(DATA_DIR, "osm_ski.json"), "r", encoding="utf-8") as f:
    OSM = json.load(f)

ALT_BASE = 1100.0  # World Y = real_IGN_altitude - 1100.0 (1:1 exact meters!)
X_MIN, X_MAX = DEM["xMin"], DEM["xMax"]
Z_MIN, Z_MAX = DEM["zMin"], DEM["zMax"]
DEM_W, DEM_H = DEM["width"], DEM["height"]
DEM_VALS = DEM["elevations"]


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def sample_ign_alt(x, z):
    """Bilinearly interpolated REAL IGN RGE ALTI elevation in meters."""
    u = clamp((x - X_MIN) / (X_MAX - X_MIN), 0.0, 1.0)
    # Row 0 of GeoTIFF is North (Z_MAX), Row H-1 is South (Z_MIN)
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
    e = 4.0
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
    if d.length < 1e-4:
        return Vector((0.7, 0.7))
    return d.normalized()


# ============================================================
# FAST SPATIAL HASH FOR 95 REAL OSM SKI PISTES
# ============================================================
PISTE_CELL = 40.0
piste_buckets = {}
for p in OSM["pistes"]:
    pts = p["pts"]
    diff = p.get("difficulty", "intermediate")
    ptype = p.get("type", "downhill")
    for i in range(len(pts) - 1):
        ax, az = pts[i]
        bx, bz = pts[i + 1]
        min_cx = int(math.floor((min(ax, bx) - 26.0) / PISTE_CELL))
        max_cx = int(math.floor((max(ax, bx) + 26.0) / PISTE_CELL))
        min_cz = int(math.floor((min(az, bz) - 26.0) / PISTE_CELL))
        max_cz = int(math.floor((max(az, bz) + 26.0) / PISTE_CELL))
        seg = (ax, az, bx, bz, diff, ptype)
        for cx in range(min_cx, max_cx + 1):
            for cz in range(min_cz, max_cz + 1):
                piste_buckets.setdefault((cx, cz), []).append(seg)


def nearest_piste_info(x, z):
    cx = int(math.floor(x / PISTE_CELL))
    cz = int(math.floor(z / PISTE_CELL))
    segs = piste_buckets.get((cx, cz))
    if not segs:
        return 999.0, None, None
    best_d2 = 1e12
    best_diff = None
    best_type = None
    for ax, az, bx, bz, diff, ptype in segs:
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz
        t = clamp(((x - ax) * dx + (z - az) * dz) / l2, 0.0, 1.0) if l2 > 1e-4 else 0.0
        px, pz = ax + t * dx, az + t * dz
        d2 = (x - px) ** 2 + (z - pz) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best_diff = diff
            best_type = ptype
    return math.sqrt(best_d2), best_diff, best_type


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
    a = to_blender(*p0_g)
    b = to_blender(*p1_g)
    diff = b - a
    length = diff.length
    if length < 1e-4:
        return None
    mid = (a + b) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=length)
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
    obj.empty_display_size = 5.0
    obj.location = to_blender(*pos_g)
    if extra_props:
        for k, v in extra_props.items():
            obj[k] = v
    link_obj(obj, col)
    return obj


# ============================================================
# 1. REAL 1:1 IGN TERRAIN MESH WITH PAINTED OSM PISTES
# ============================================================
def build_real_ign_terrain(col, mat_terrain):
    seg_x = 160
    seg_z = 160
    bm = bmesh.new()
    grid = []
    for iz in range(seg_z + 1):
        row = []
        z = Z_MIN + (iz / seg_z) * (Z_MAX - Z_MIN)
        for ix in range(seg_x + 1):
            x = X_MIN + (ix / seg_x) * (X_MAX - X_MIN)
            y = get_world_y(x, z)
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

        # Lower valley (< 1380m) gets hints of alpine pine/valley floor
        if alt < 1380.0:
            vt = clamp((1380.0 - alt) / 220.0, 0.0, 0.55)
            r = r * (1 - vt) + 0.68 * vt
            g = g * (1 - vt) + 0.74 * vt
            b = b * (1 - vt) + 0.72 * vt

        # Real OSM groomed pistes painted onto the snow!
        pdist, pdiff, ptype = nearest_piste_info(x, z)
        if pdist < 24.0:
            blend = clamp(1.0 - (pdist / 24.0), 0.0, 1.0)
            if ptype == "snow_park":
                tr, tg, tb = (0.76, 0.93, 1.00)
            else:
                tr, tg, tb = piste_tints.get(pdiff, (0.86, 0.94, 1.00))
            r = r * (1 - blend * 0.65) + tr * (blend * 0.65)
            g = g * (1 - blend * 0.65) + tg * (blend * 0.65)
            b = b * (1 - blend * 0.65) + tb * (blend * 0.65)
        else:
            # Steep granite Ecrins cliffs outside pistes!
            steep = 1.0 - nrm.y
            if steep > 0.22:
                st = clamp((steep - 0.22) * 3.8, 0.0, 0.90)
                r = r * (1 - st) + 0.42 * st
                g = g * (1 - st) + 0.46 * st
                b = b * (1 - st) + 0.53 * st

        grain = math.sin(x * 0.08) * math.cos(z * 0.08) * 0.014
        return (clamp(r + grain, 0.0, 1.0), clamp(g + grain, 0.0, 1.0), clamp(b + grain, 0.0, 1.0), 1.0)

    verts = mesh.vertices
    # Cache per-vertex color (much faster than per-corner!)
    v_colors = [calc_color(v.co.x, -v.co.y) for v in verts]
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            vcol.data[loop_idx].color = v_colors[mesh.loops[loop_idx].vertex_index]

    obj = bpy.data.objects.new("Mountain_Terrain", mesh)
    obj.data.materials.append(mat_terrain)
    link_obj(obj, col)
    return obj


# ============================================================
# 2. REAL OSM SKI LIFTS AS PLAYABLE GONDOLA EGG LIFTS
# ============================================================
def build_real_osm_lifts(col_lifts):
    # Select the 7 iconic Puy-Saint-Vincent lifts (skip short beginner platters for clean performance)
    MAJOR_LIFTS = [
        ("Les Prés",       (0.96, 0.36, 0.12, 1.0), [0xef4444, 0xf97316, 0xfacc15], 16),
        ("Crête des Bans", (0.06, 0.56, 0.90, 1.0), [0x38bdf8, 0x0ea5e9, 0x22c55e], 16),
        ("Pendine",        (0.86, 0.15, 0.15, 1.0), [0xef4444, 0xfacc15, 0xf97316], 14),
        ("Bergerie",       (0.14, 0.72, 0.38, 1.0), [0x22c55e, 0x38bdf8, 0xfacc15], 12),
        ("Escapade",       (0.95, 0.62, 0.08, 1.0), [0xf97316, 0xfacc15],           10),
        ("Rocher Noir",    (0.58, 0.25, 0.88, 1.0), [0xa855f7, 0x38bdf8],           10),
        ("TSF Lauzes",     (0.10, 0.68, 0.78, 1.0), [0x06b6d4, 0xfacc15],           10),
    ]

    mat_steel = make_material("Mat_Lift_Steel", (0.24, 0.29, 0.37, 1.0), roughness=0.4, metallic=0.7)
    mat_wood  = make_material("Mat_Lift_Wood",  (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_cable = make_material("Mat_Lift_Cable", (0.12, 0.14, 0.18, 1.0), roughness=0.5, metallic=0.8)
    mat_pad   = make_material("Mat_Lift_Pad",   (0.14, 0.80, 0.44, 1.0), roughness=0.5, emission=(0.14, 0.80, 0.44, 1.0))

    lifts_meta = []
    bm_steel = bmesh.new()
    bm_wood  = bmesh.new()
    bm_cable = bmesh.new()
    bm_pad   = bmesh.new()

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
        mid = (a + b) * 0.5
        rot = Vector((0, 0, 1)).rotation_difference(diff.normalized()).to_matrix().to_4x4()
        mx = Matrix.Translation(mid) @ rot
        bmesh.ops.create_cone(bm_t, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=L, matrix=mx)

    osm_by_name = {lf["name"]: lf for lf in OSM["lifts"]}

    for name, roof_col, palette, cab_count in MAJOR_LIFTS:
        lf = osm_by_name.get(name)
        if not lf:
            continue
        pts = list(lf["pts"])
        # Ensure pts[0] is lowest altitude (base) and pts[-1] is highest (summit)
        if sample_ign_alt(*pts[0]) > sample_ign_alt(*pts[-1]):
            pts.reverse()

        bx, bz = pts[0]
        sx, sz = pts[-1]
        by, sy = get_world_y(bx, bz), get_world_y(sx, sz)
        alt_b, alt_s = round(sample_ign_alt(bx, bz)), round(sample_ign_alt(sx, sz))

        line_dir = Vector((sx - bx, sz - bz)).normalized()
        perp = Vector((-line_dir.y, line_dir.x))
        line_yaw = math.atan2(line_dir.x, -line_dir.y)  # Blender Z rot

        # Build Base & Top boarding stations (merged into shared meshes for low draw calls!)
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

        # Sample pylons along the real OSM polyline (~every 150m)
        center_nodes = [[bx, by + 4.8, bz]]
        # Subdivide straight/polyline path evenly for crisp cable clearance
        total_2d = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
        n_pylons = max(3, int(total_2d / 160.0))
        for k in range(1, n_pylons):
            frac = k / n_pylons
            px = bx + (sx - bx) * frac
            pz = bz + (sz - bz) * frac
            py = get_world_y(px, pz)
            top_y = py + 14.5
            add_cyl_bm(bm_steel, (px, py - 2.5, pz), (px, top_y, pz), 0.55, 6)
            arm_p0 = (px - perp.x * 3.6, top_y, pz - perp.y * 3.6)
            arm_p1 = (px + perp.x * 3.6, top_y, pz + perp.y * 3.6)
            add_cyl_bm(bm_steel, arm_p0, arm_p1, 0.35, 5)
            center_nodes.append([px, top_y, pz])
        center_nodes.append([sx, sy + 4.8, sz])

        off = 3.0
        up_nodes = [[round(n[0] + perp.x * off, 1), round(n[1], 1), round(n[2] + perp.y * off, 1)] for n in center_nodes]
        dn_nodes = [[round(n[0] - perp.x * off, 1), round(n[1], 1), round(n[2] - perp.y * off, 1)] for n in reversed(center_nodes)]

        for i in range(len(up_nodes) - 1):
            add_cyl_bm(bm_cable, up_nodes[i], up_nodes[i + 1], 0.10, 4)
            add_cyl_bm(bm_cable, dn_nodes[i], dn_nodes[i + 1], 0.10, 4)

        exit_sum_x = sx + perp.x * 11.0
        exit_sum_z = sz + perp.y * 11.0
        exit_bas_x = bx + perp.x * 11.0
        exit_bas_z = bz + perp.y * 11.0

        lifts_meta.append({
            "id": f"Lift_{name}",
            "name": f"Œufs {name} ({alt_b}m → {alt_s}m)",
            "baseStation": [round(bx + perp.x * 5.0, 1), round(by + 0.5, 1), round(bz + perp.y * 5.0, 1)],
            "summitStation": [round(sx + perp.x * 5.0, 1), round(sy + 0.5, 1), round(sz + perp.y * 5.0, 1)],
            "exitSummitPos": [round(exit_sum_x, 1), round(get_world_y(exit_sum_x, exit_sum_z), 1), round(exit_sum_z, 1)],
            "exitBasePos": [round(exit_bas_x, 1), round(get_world_y(exit_bas_x, exit_bas_z), 1), round(exit_bas_z, 1)],
            "upNodes": up_nodes,
            "downNodes": dn_nodes,
            "palette": palette,
            "cabinCount": cab_count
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
# 3. REAL SNOWPARK 2000 KICKERS + RAILS + PISTE MARKERS
# ============================================================
def build_snowpark_and_markers(col_terrain, col_props):
    mat_kicker = make_material("Mat_Kicker_Snow", (0.95, 0.98, 1.0, 1.0), roughness=0.72)
    mat_orange = make_material("Mat_Park_Orange", (0.98, 0.45, 0.09, 1.0), roughness=0.45)
    mat_cyan   = make_material("Mat_Park_Cyan",   (0.22, 0.74, 0.97, 1.0), roughness=0.45)
    mat_red    = make_material("Mat_Park_Red",    (0.94, 0.27, 0.27, 1.0), roughness=0.45)
    mat_rail   = make_material("Mat_Park_Rail",   (0.98, 0.80, 0.08, 1.0), roughness=0.3, metallic=0.65)
    mat_leg    = make_material("Mat_Rail_Leg",    (0.20, 0.25, 0.33, 1.0), roughness=0.6, metallic=0.4)

    # Real Snowpark OSM location (~[-1153, -977] heading downhill NE along the real slope!)
    # Plus a few fun kickers along the main Bergerie -> 1800 -> 1600 -> 1400 lines!
    kicker_spots = [
        ("Kicker_01_SnowparkS", -1110.0, -950.0, 18.0, 22.0, 4.6, mat_cyan),
        ("Kicker_02_SnowparkM", -1010.0, -890.0, 20.0, 26.0, 6.2, mat_orange),
        ("Kicker_03_SnowparkL",  -900.0, -820.0, 24.0, 34.0, 9.8, mat_red),
        ("Kicker_04_Pendine",   -1420.0,-1250.0, 22.0, 30.0, 8.2, mat_red),
        ("Kicker_05_CreteBans",  -160.0,-1160.0, 22.0, 30.0, 8.5, mat_red),
        ("Kicker_06_Bergerie",    140.0, -340.0, 18.0, 24.0, 5.8, mat_orange),
        ("Kicker_07_Retour1400", 1220.0,  860.0, 20.0, 26.0, 6.4, mat_cyan),
    ]

    for kname, kx, kz, kw, klen, kh, accent_mat in kicker_spots:
        d = get_downhill_dir_xz(kx, kz)
        p = Vector((-d.y, d.x))  # perpendicular right

        seg_u, seg_v = 10, 16
        bm = bmesh.new()
        grid = []
        for iv in range(seg_v + 1):
            row = []
            # v from -klen (start) to +4 (back drop)
            along = -klen + (iv / seg_v) * (klen + 4.5)
            for iu in range(seg_u + 1):
                across = ((iu / seg_u) - 0.5) * (kw + 5.0)
                wx = kx + d.x * along + p.x * across
                wz = kz + d.y * along + p.y * across
                # Smooth side taper + parabolic ramp
                s_mask = 1.0 - clamp((abs(across) - kw * 0.42) / 3.2, 0.0, 1.0)
                s_mask = s_mask * s_mask * (3.0 - 2.0 * s_mask)
                if along <= 0.0:
                    t = clamp((along + klen) / klen, 0.0, 1.0)
                    lift = kh * t * t * s_mask
                else:
                    t = clamp(along / 4.5, 0.0, 1.0)
                    lift = kh * ((1.0 - t) ** 2.8) * s_mask
                wy = get_world_y(wx, wz) + lift + 0.06
                row.append(bm.verts.new(to_blender(wx, wy, wz)))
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

        # Colored takeoff lip bar
        lx0, lz0 = kx - p.x * kw * 0.45, kz - p.y * kw * 0.45
        lx1, lz1 = kx + p.x * kw * 0.45, kz + p.y * kw * 0.45
        create_cylinder_between(
            f"{kname}_Lip", col_props,
            (lx0, get_world_y(lx0, lz0) + kh + 0.16, lz0),
            (lx1, get_world_y(lx1, lz1) + kh + 0.16, lz1),
            0.26, 6, accent_mat
        )

    # Grindable Rails along Snowpark 2000 & Station 1800/1600!
    rail_spots = [
        ("Rail_Snowpark_1", -1060.0, -915.0, 42.0, True),
        ("Rail_Snowpark_2",  -955.0, -855.0, 48.0, False),
        ("Rail_Crete_1",     -120.0,-1050.0, 45.0, False),
        ("Rail_1800_Box",     340.0,  220.0, 38.0, True),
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
            ly = y0 + (y1 - y0) * t
            create_cylinder_between(f"{rname}_L{t}", col_props, (lx, get_world_y(lx, lz) - 0.5, lz), (lx, ly, lz), 0.12, 5, mat_leg)
        rail_meta.append({
            "name": rname,
            "p0": [round(x0, 1), round(y0, 1), round(z0, 1)],
            "p1": [round(x1, 1), round(y1, 1), round(z1, 1)],
            "width": 1.6 if is_box else 0.35,
            "isBox": is_box
        })

    # Piste difficulty marker poles along real OSM pistes (merged by color!)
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
            seg_l = math.hypot(bx - ax, bz - az)
            acc += seg_l
            if acc >= 140.0:
                acc = 0.0
                py = get_world_y(bx, bz)
                mx = Matrix.Translation(to_blender(bx, py + 1.2, bz))
                bmesh.ops.create_cone(bm_p, cap_ends=True, segments=5, radius1=0.14, radius2=0.14, depth=2.6, matrix=mx)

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
# 4. REAL VILLAGES (1400 / 1600 / 1800) + MELEZE FOREST
# ============================================================
def build_villages_and_forest(col_props):
    mat_wood  = make_material("Mat_Chalet_Wood", (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_stone = make_material("Mat_Res_Stone",   (0.76, 0.72, 0.66, 1.0), roughness=0.85)
    mat_roof  = make_material("Mat_Chalet_Roof", (0.95, 0.97, 1.00, 1.0), roughness=0.80)
    mat_win   = make_material("Mat_Chalet_Win",  (1.00, 0.92, 0.45, 1.0), roughness=0.2, emission=(1.0, 0.72, 0.15, 1.0))
    mat_pad   = make_material("Mat_Moto_Pad",    (0.98, 0.55, 0.12, 1.0), roughness=0.50, emission=(0.98, 0.45, 0.08, 1.0))

    obstacles = []

    def add_chalet(name, cx, cz, w, h, d, is_stone=False):
        cy = get_world_y(cx, cz)
        create_box(f"{name}_Walls", col_props, (cx, cy + h * 0.5 - 2.0, cz), (w, h + 4.0, d), mat_stone if is_stone else mat_wood)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=max(w, d) * 0.80, radius2=0.0, depth=h * 0.65)
        mesh = bpy.data.meshes.new(f"{name}_Roof")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(f"{name}_Roof", mesh)
        obj.location = to_blender(cx, cy + h + h * 0.30, cz)
        obj.rotation_euler = (0.0, 0.0, math.pi / 4.0)
        obj.data.materials.append(mat_roof)
        link_obj(obj, col_props)
        create_box(f"{name}_Win", col_props, (cx, cy + h * 0.55, cz + d * 0.51), (w * 0.55, h * 0.25, 0.3), mat_win)
        obstacles.append({"x": round(cx, 1), "z": round(cz, 1), "r": round(max(w, d) * 0.55, 1), "type": "chalet"})

    # Real Village 1400 (Les Prés / Les Alberts ~[1545, 1175])
    add_chalet("PSV1400_Lodge_1", 1590.0, 1205.0, 24.0, 9.0, 15.0, False)
    add_chalet("PSV1400_Lodge_2", 1510.0, 1225.0, 18.0, 8.0, 13.0, False)
    add_chalet("PSV1400_Lodge_3", 1625.0, 1150.0, 20.0, 8.5, 14.0, True)

    # Real Station 1600 (~[604, 347])
    add_chalet("PSV1600_Res_1", 650.0, 365.0, 32.0, 14.0, 16.0, True)
    add_chalet("PSV1600_Res_2", 585.0, 395.0, 24.0, 11.0, 14.0, True)
    add_chalet("PSV1600_Chalet", 680.0, 315.0, 18.0, 8.5, 12.0, False)

    # Real Station 1800 (~[287, 195]) + SNOWMOBILE PARKING PAD (170 km/h 2-seaters!)
    add_chalet("PSV1800_Res_1", 325.0, 230.0, 28.0, 13.0, 15.0, True)
    add_chalet("PSV1800_Res_2", 255.0, 245.0, 22.0, 10.0, 14.0, False)
    pad_x, pad_z = 290.0, 185.0
    create_box("Snowmobile_Pad_1800", col_props, (pad_x, get_world_y(pad_x, pad_z) + 0.15, pad_z), (26.0, 1.2, 12.0), mat_pad)

    # Merged Meleze / Pine Forest below real treeline (~2060m), strictly outside all 95 real pistes & lifts!
    mat_trunk = make_material("Mat_Meleze_Trunk", (0.36, 0.23, 0.13, 1.0), roughness=0.92)
    mat_fol   = make_material("Mat_Meleze_Fol",   (0.11, 0.34, 0.19, 1.0), roughness=0.85)
    mat_cap   = make_material("Mat_Meleze_Cap",   (0.94, 0.96, 0.99, 1.0), roughness=0.80)

    bm_trunks, bm_fol, bm_caps = bmesh.new(), bmesh.new(), bmesh.new()
    seed = 202605
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    tree_count = 0
    for _ in range(1800):
        if tree_count >= 520:
            break
        x = X_MIN + 120.0 + rand() * (X_MAX - X_MIN - 240.0)
        z = Z_MIN + 120.0 + rand() * (Z_MAX - Z_MIN - 240.0)
        alt = sample_ign_alt(x, z)
        if alt > 2050.0 or alt < 1300.0:
            continue
        # Keep clear of all 95 real pistes & villages!
        pdist, _, _ = nearest_piste_info(x, z)
        if pdist < 28.0:
            continue
        if math.hypot(x - 1545.0, z - 1175.0) < 85.0:
            continue
        if math.hypot(x - 604.0, z - 347.0) < 95.0:
            continue
        if math.hypot(x - 290.0, z - 195.0) < 85.0:
            continue

        s = 1.0 + rand() * 1.15
        y = get_world_y(x, z)
        rot_z = rand() * math.pi * 2.0

        def add_cone(bm_t, cy_off, r1, r2, h):
            mx = Matrix.Translation(to_blender(x, y + cy_off * s, z)) @ Matrix.Rotation(rot_z, 4, 'Z')
            bmesh.ops.create_cone(bm_t, cap_ends=True, segments=5, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=mx)

        add_cone(bm_trunks, 1.2, 0.45, 0.30, 2.8)
        add_cone(bm_fol,    4.2, 2.7,  0.15, 5.4)
        add_cone(bm_fol,    7.0, 2.0,  0.10, 4.4)
        add_cone(bm_caps,   9.0, 1.3,  0.02, 2.8)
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

    return obstacles


def main():
    reset_scene()
    col_terrain = make_collection("IGN_Terrain_PSV_1to1")
    col_lifts   = make_collection("Remontees_Reelles_OSM")
    col_props   = make_collection("Villages_Park_Foret")
    col_meta    = make_collection("Spawns_Meta")

    mat_terrain = make_material("Mat_PSV_IGN_Snow", (1.0, 1.0, 1.0, 1.0), roughness=0.78, use_vcol=True)

    build_real_ign_terrain(col_terrain, mat_terrain)
    lifts_meta = build_real_osm_lifts(col_lifts)
    rails_meta = build_snowpark_and_markers(col_terrain, col_props)
    obstacles  = build_villages_and_forest(col_props)

    # Real 1:1 Spawn points at exact Puy-Saint-Vincent GPS locations!
    # 0: PSV 1400 (base village near Les Prés lift)
    # 1: PSV 1600 (Front de Neige near Bergerie & Crête des Bans)
    # 2: PSV 1800 (Les Prés — SNOWMOBILE PARKING!)
    # 3: Snowpark 2000/2300 (real OSM snowpark)
    # 4: La Pendine 2700 (summit!)
    spawns = [
        {"name": "PSV 1400 · Village",  "x": 1560.0,  "z": 1190.0,  "yaw": -2.35, "mode": "foot"},
        {"name": "PSV 1600 · Front",    "x": 625.0,   "z": 355.0,   "yaw": -2.35, "mode": "foot"},
        {"name": "PSV 1800 · Motos",    "x": 295.0,   "z": 202.0,   "yaw": -2.35, "mode": "foot"},
        {"name": "Snowpark (2290m)",    "x": -1150.0, "z": -975.0,  "yaw": 0.95,  "mode": "ski"},
        {"name": "La Pendine (2665m)",  "x": -1720.0, "z": -1435.0, "yaw": 0.95,  "mode": "ski"},
    ]

    # 4 two-seater 170 km/h Snowmobiles parked at STATION 1800!
    snowmobiles = [
        {"x": 280.0, "y": round(get_world_y(280.0, 185.0), 1), "z": 185.0, "yaw": -2.35, "color": 0xef4444},
        {"x": 287.0, "y": round(get_world_y(287.0, 185.0), 1), "z": 185.0, "yaw": -2.35, "color": 0x38bdf8},
        {"x": 294.0, "y": round(get_world_y(294.0, 185.0), 1), "z": 185.0, "yaw": -2.35, "color": 0xfacc15},
        {"x": 301.0, "y": round(get_world_y(301.0, 185.0), 1), "z": 185.0, "yaw": -2.35, "color": 0x22c55e},
    ]

    for sp in spawns:
        create_empty(f"Spawn_{sp['name']}", col_meta, (sp["x"], get_world_y(sp["x"], sp["z"]), sp["z"]))
    for i, sm in enumerate(snowmobiles):
        create_empty(f"Snowmobile_1800_{i+1}", col_meta, (sm["x"], sm["y"], sm["z"]))

    meta_payload = {
        "resort": "Puy-Saint-Vincent 1:1 (IGN RGE ALTI + OSM)",
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1),
        "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "altBase": ALT_BASE,
        "altScale": 1.0,
        "spawns": spawns,
        "snowmobiles": snowmobiles,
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
    print(f"[Pentu 1:1 IGN] Saved Blender file: {BLEND_OUT}")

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
    print(f"[Pentu 1:1 IGN] Exported GLB: {GLB_OUT} ({size_kb:.1f} KB) | {len(lifts_meta)} real lifts | {len(rails_meta)} rails")


if __name__ == "__main__":
    main()
