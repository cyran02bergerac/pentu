"""
Pentu — 1:1 Vallee de l'Oisans (Les Deux Alpes + Alpe d'Huez) + Bonus Orcieres Merlette (Blender 5.x)

Generates 12 seamless chunks: assets/chunks/oisans_{cx}_{cz}.glb (3x4 grid, 23.7 x 30.0 km)
  - Les Deux Alpes (1650m -> Glacier 3600m) + real playable lifts (Jandri I, Diable, Venosc, Super Venosc, Belle Etoile)
  - Alpe d'Huez Grand Domaine (1860m -> Pic Blanc 3330m) + real lifts (Pic Blanc 1/2/3, Marmottes 1/2, Vaujany-Alpette)
  - Iconic 21 hairpins D211 from Le Bourg-d'Oisans -> Alpe d'Huez + D1091 link to La Grave!
  - Altiport de l'Alpe d'Huez runway + 5th Daher TBM 960 Turboprop Plane!
  - BONUS: Adds Orcieres Merlette 1850 real playable lifts (Telemix de Rocherousse, Drouvet 1 & 2, Croze des Hommes) + spawn!

Merges cleanly into assets/world-manifest.json & assets/psv-map.json WITHOUT touching the 74 existing chunks!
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
CHUNKS_DIR = os.path.join(REPO_ROOT, "assets", "chunks")
MANIFEST_PATH = os.path.join(REPO_ROOT, "assets", "world-manifest.json")
MAP_JSON_PATH = os.path.join(REPO_ROOT, "assets", "psv-map.json")

with open(os.path.join(DATA_DIR, "oisans_dem.json"), "r", encoding="utf-8") as f:
    DEM = json.load(f)
with open(os.path.join(DATA_DIR, "oisans_osm.json"), "r", encoding="utf-8") as f:
    OSM = json.load(f)
with open(os.path.join(DATA_DIR, "world_dem.json"), "r", encoding="utf-8") as f:
    WDEM = json.load(f)
with open(os.path.join(DATA_DIR, "world_osm.json"), "r", encoding="utf-8") as f:
    WOSM = json.load(f)

ALT_BASE = 1050.0
X_MIN, X_MAX = DEM["xMin"], DEM["xMax"]
Z_MIN, Z_MAX = DEM["zMin"], DEM["zMax"]
DEM_W, DEM_H = DEM["width"], DEM["height"]
DEM_VALS = DEM["elevations"]

COLS, ROWS = 3, 4
CW = (X_MAX - X_MIN) / COLS
CH = (Z_MAX - Z_MIN) / ROWS


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sample_dem_generic(dem_d, x, z):
    w, h, vals = dem_d["width"], dem_d["height"], dem_d["elevations"]
    u = clamp((x - dem_d["xMin"]) / (dem_d["xMax"] - dem_d["xMin"]), 0.0, 1.0)
    v = clamp((dem_d["zMax"] - z) / (dem_d["zMax"] - dem_d["zMin"]), 0.0, 1.0)
    fx, fy = u * (w - 1), v * (h - 1)
    x0, y0 = min(w - 2, int(fx)), min(h - 2, int(fy))
    tx, ty = fx - x0, fy - y0
    h00 = vals[y0 * w + x0]
    h10 = vals[y0 * w + x0 + 1]
    h01 = vals[(y0 + 1) * w + x0]
    h11 = vals[(y0 + 1) * w + x0 + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty


def sample_alt(x, z):
    return sample_dem_generic(DEM, x, z)


def get_world_y(x, z):
    return sample_alt(x, z) - ALT_BASE


def get_world_normal(x, z):
    e = 10.0
    n = Vector((get_world_y(x - e, z) - get_world_y(x + e, z), 2.0 * e, get_world_y(x, z - e) - get_world_y(x, z + e)))
    n.normalize()
    return n


# Spatial hashes for pistes & roads
HASH_CELL = 65.0
piste_buckets = {}
road_buckets = {}

for p in OSM.get("pistes", []):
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

ROAD_WIDTH = {"trunk": 11.2, "primary": 10.4, "secondary": 9.4, "tertiary": 8.4, "unclassified": 7.0, "residential": 6.0}
CLEAN_ROADS = []
for r in OSM.get("roads", []):
    kind = r.get("kind", "")
    if kind not in ROAD_WIDTH:
        continue
    pts = r["pts"]
    if len(pts) < 2:
        continue
    # Keep exact 21 hairpins D211 crisp (14m step on primary/secondary, 22m on minor)
    step_m = 14.0 if kind in ("trunk", "primary", "secondary", "tertiary") else 22.0
    chains, cur = [], []
    for px, pz in pts:
        if X_MIN + 40 < px < X_MAX - 40 and Z_MIN + 40 < pz < Z_MAX - 40:
            if not cur or math.hypot(px - cur[-1][0], pz - cur[-1][1]) >= 2.0:
                cur.append((px, pz))
        else:
            if len(cur) >= 2:
                chains.append(cur)
            cur = []
    if len(cur) >= 2:
        chains.append(cur)
    hw = ROAD_WIDTH[kind] * 0.5
    for ch in chains:
        dense = []
        for i in range(len(ch) - 1):
            ax, az = ch[i]
            bx, bz = ch[i + 1]
            L = math.hypot(bx - ax, bz - az)
            st = max(1, int(math.ceil(L / step_m)))
            for s in range(st):
                t = s / st
                dense.append((ax + (bx - ax) * t, az + (bz - az) * t))
        dense.append(ch[-1])
        ys = [get_world_y(px, pz) + 0.42 for px, pz in dense]
        for _ in range(3):
            if len(ys) >= 3:
                ys = [ys[0]] + [ys[i - 1] * 0.25 + ys[i] * 0.50 + ys[i + 1] * 0.25 for i in range(1, len(ys) - 1)] + [ys[-1]]
        xs = [p[0] for p in dense]
        zs = [p[1] for p in dense]
        CLEAN_ROADS.append({
            "kind": kind, "hw": hw, "xMin": min(xs), "xMax": max(xs), "zMin": min(zs), "zMax": max(zs),
            "pts": [(dense[i][0], ys[i], dense[i][1]) for i in range(len(dense))]
        })

for r in CLEAN_ROADS:
    pts, hw = r["pts"], r["hw"]
    pad = hw + 22.0
    for i in range(len(pts) - 1):
        ax, ay, az = pts[i]
        bx, by, bz = pts[i + 1]
        seg = (ax, ay, az, bx, by, bz, hw)
        for cx in range(int(math.floor((min(ax, bx) - pad) / HASH_CELL)), int(math.floor((max(ax, bx) + pad) / HASH_CELL)) + 1):
            for cz in range(int(math.floor((min(az, bz) - pad) / HASH_CELL)), int(math.floor((max(az, bz) + pad) / HASH_CELL)) + 1):
                road_buckets.setdefault((cx, cz), []).append(seg)
print(f"[Oisans Prep] {len(CLEAN_ROADS)} drivable roads (incl. 21 hairpins D211!)")


def nearest_piste(x, z):
    segs = piste_buckets.get((int(math.floor(x / HASH_CELL)), int(math.floor(z / HASH_CELL))))
    if not segs:
        return 999.0, None, None
    bd2, bdiff, btype = 1e12, None, None
    for ax, az, bx, bz, diff, ptype in segs:
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz
        t = clamp(((x - ax) * dx + (z - az) * dz) / l2, 0.0, 1.0) if l2 > 1e-4 else 0.0
        d2 = (x - (ax + t * dx)) ** 2 + (z - (az + t * dz)) ** 2
        if d2 < bd2:
            bd2, bdiff, btype = d2, diff, ptype
    return math.sqrt(bd2), bdiff, btype


def nearest_road(x, z):
    segs = road_buckets.get((int(math.floor(x / HASH_CELL)), int(math.floor(z / HASH_CELL))))
    if not segs:
        return 999.0, 0.0, 0.0
    bd2, bhw, by = 1e12, 0.0, 0.0
    for ax, ay, az, bx, by2, bz, hw in segs:
        dx, dz = bx - ax, bz - az
        l2 = dx * dx + dz * dz
        t = clamp(((x - ax) * dx + (z - az) * dz) / l2, 0.0, 1.0) if l2 > 1e-4 else 0.0
        d2 = (x - (ax + t * dx)) ** 2 + (z - (az + t * dz)) ** 2
        if d2 < bd2:
            bd2, bhw, by = d2, hw, ay + (by2 - ay) * t
    return math.sqrt(bd2), bhw, by


def build_lift_entry(lf_raw, dem_d, palette, cab_count):
    pts = list(lf_raw["pts"])
    if sample_dem_generic(dem_d, *pts[0]) > sample_dem_generic(dem_d, *pts[-1]):
        pts.reverse()
    bx, bz = pts[0]
    sx, sz = pts[-1]
    by = sample_dem_generic(dem_d, bx, bz) - ALT_BASE
    sy = sample_dem_generic(dem_d, sx, sz) - ALT_BASE
    alt_b = round(sample_dem_generic(dem_d, bx, bz))
    alt_s = round(sample_dem_generic(dem_d, sx, sz))
    ld = Vector((sx - bx, sz - bz))
    if ld.length < 10.0:
        return None
    ld.normalize()
    perp = Vector((-ld.y, ld.x))
    yaw = math.atan2(ld.x, -ld.y)
    cnodes = [[bx, by + 4.8, bz]]
    n_py = max(3, int(math.hypot(sx - bx, sz - bz) / 210.0))
    pylons = []
    for k in range(1, n_py):
        fr = k / n_py
        px, pz = bx + (sx - bx) * fr, bz + (sz - bz) * fr
        py = sample_dem_generic(dem_d, px, pz) - ALT_BASE
        pylons.append((px, py, pz, py + 14.5))
        cnodes.append([px, py + 14.5, pz])
    cnodes.append([sx, sy + 4.8, sz])
    off = 3.0
    up_n = [[round(n[0] + perp.x * off, 1), round(n[1], 1), round(n[2] + perp.y * off, 1)] for n in cnodes]
    dn_n = [[round(n[0] - perp.x * off, 1), round(n[1], 1), round(n[2] - perp.y * off, 1)] for n in reversed(cnodes)]
    ex_sx, ex_sz = sx + perp.x * 11.0, sz + perp.y * 11.0
    ex_bx, ex_bz = bx + perp.x * 11.0, bz + perp.y * 11.0
    name = lf_raw["name"]
    return {
        "name": name, "line_dir": ld, "perp": perp, "line_yaw": yaw,
        "base": (bx, by, bz), "top": (sx, sy, sz), "pylons": pylons,
        "meta": {
            "id": f"Lift_{name}",
            "name": f"Œufs {name} ({alt_b}m → {alt_s}m)",
            "baseStation": [round(bx + perp.x * 5.0, 1), round(by + 0.5, 1), round(bz + perp.y * 5.0, 1)],
            "summitStation": [round(sx + perp.x * 5.0, 1), round(sy + 0.5, 1), round(sz + perp.y * 5.0, 1)],
            "exitSummitPos": [round(ex_sx, 1), round(sample_dem_generic(dem_d, ex_sx, ex_sz) - ALT_BASE, 1), round(ex_sz, 1)],
            "exitBasePos": [round(ex_bx, 1), round(sample_dem_generic(dem_d, ex_bx, ex_bz) - ALT_BASE, 1), round(ex_bz, 1)],
            "upNodes": up_n, "downNodes": dn_n, "palette": palette, "cabinCount": cab_count
        }
    }


OISANS_LIFTS_SPEC = [
    ("Jandri I",        [0xef4444, 0xfacc15, 0xf8fafc], 16),
    ("Diable",          [0xef4444, 0x0f172a],           14),
    ("Venosc",          [0x22c55e, 0xf8fafc],           14),
    ("Super Venosc",    [0x0ea5e9, 0xfacc15],           14),
    ("Belle Étoile",    [0xa855f7, 0xf8fafc],           12),
    ("Pic Blanc 1",     [0xef4444, 0xf97316, 0xf8fafc], 16),
    ("Pic Blanc 2",     [0xef4444, 0xfacc15],           16),
    ("Pic Blanc 3",     [0xdc2626, 0xf8fafc],           14),
    ("Marmottes 1",     [0x2563eb, 0xf8fafc],           14),
    ("Marmottes 2",     [0x0ea5e9, 0xfacc15],           14),
    ("Vaujany-Alpette", [0x22c55e, 0x38bdf8],           14),
]
ois_by_name = {lf["name"]: lf for lf in OSM.get("lifts", [])}
OISANS_LIFTS = []
for lname, pal, cnt in OISANS_LIFTS_SPEC:
    if lname in ois_by_name:
        ent = build_lift_entry(ois_by_name[lname], DEM, pal, cnt)
        if ent:
            OISANS_LIFTS.append(ent)

# BONUS: Orcieres Merlette 1850 real playable lifts (from existing world_osm.json / world_dem.json!)
ORCIERES_LIFTS_SPEC = [
    ("Telemix de Rocherousse", [0xef4444, 0xfacc15, 0xf8fafc], 16),
    ("Drouvet 1",              [0x0ea5e9, 0xf8fafc],           14),
    ("Drouvet 2",              [0xf97316, 0xfacc15],           14),
    ("Croze des Hommes",       [0x22c55e, 0x38bdf8],           12),
]
w_by_name = {lf["name"]: lf for lf in WOSM.get("lifts", [])}
ORCIERES_LIFTS = []
for lname, pal, cnt in ORCIERES_LIFTS_SPEC:
    if lname in w_by_name:
        ent = build_lift_entry(w_by_name[lname], WDEM, pal, cnt)
        if ent:
            ORCIERES_LIFTS.append(ent)

print(f"[Oisans Prep] Prepared {len(OISANS_LIFTS)} Oisans lifts + {len(ORCIERES_LIFTS)} Orcieres Merlette lifts!")


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'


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
            vc = nt.nodes.new("ShaderNodeVertexColor")
            vc.layer_name = "Color"
            nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def add_mesh_obj(name, bm, mat, smooth=False):
    if len(bm.verts) == 0 or len(bm.faces) == 0:
        bm.free()
        return None
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_box_bm(bm_t, center_g, size_g, yaw=0.0):
    sx, sy, sz = size_g
    mx = Matrix.Translation(to_blender(*center_g))
    if yaw:
        mx = mx @ Matrix.Rotation(yaw, 4, 'Z')
    mx = mx @ Matrix.Diagonal((sx, sz, sy, 1.0))
    bmesh.ops.create_cube(bm_t, size=1.0, matrix=mx)


def add_cyl_bm(bm_t, p0_g, p1_g, r, segs=6):
    a, b = to_blender(*p0_g), to_blender(*p1_g)
    diff = b - a
    L = diff.length
    if L < 1e-4:
        return
    rot = Vector((0, 0, 1)).rotation_difference(diff.normalized()).to_matrix().to_4x4()
    bmesh.ops.create_cone(bm_t, cap_ends=True, segments=segs, radius1=r, radius2=r, depth=L, matrix=Matrix.Translation((a + b) * 0.5) @ rot)


def build_oisans_chunk(cx, cz):
    reset_scene()
    bx0, bx1 = X_MIN + cx * CW, X_MIN + (cx + 1) * CW
    bz0, bz1 = Z_MIN + cz * CH, Z_MIN + (cz + 1) * CH

    def in_c(x, z):
        return bx0 <= x < bx1 and bz0 <= z < bz1

    # 1) Terrain (56x58 quads)
    sx, sz = 56, 58
    bm_t = bmesh.new()
    grid = []
    for iz in range(sz + 1):
        row = []
        z = bz0 + (iz / sz) * CH
        for ix in range(sx + 1):
            x = bx0 + (ix / sx) * CW
            y = get_world_y(x, z)
            rdist, rhw, rdeck_y = nearest_road(x, z)
            if rdist < rhw + 20.0:
                w = 1.0 - smoothstep(rhw + 2.0, rhw + 20.0, rdist)
                y = y * (1.0 - w) + (rdeck_y - 0.42) * w
            row.append(bm_t.verts.new(to_blender(x, y, z)))
        grid.append(row)
    for iz in range(sz):
        for ix in range(sx):
            bm_t.faces.new((grid[iz][ix], grid[iz + 1][ix], grid[iz + 1][ix + 1], grid[iz][ix + 1]))
    bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    mesh_t = bpy.data.meshes.new("Chunk_Terrain")
    bm_t.to_mesh(mesh_t)
    bm_t.free()
    mesh_t.polygons.foreach_set("use_smooth", [True] * len(mesh_t.polygons))

    vcol = mesh_t.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')
    piste_tints = {"novice": (0.84, 0.97, 0.88), "easy": (0.83, 0.92, 1.00), "intermediate": (0.98, 0.90, 0.90), "advanced": (0.85, 0.88, 0.94)}

    def calc_col(x, z):
        alt = sample_alt(x, z)
        nrm = get_world_normal(x, z)
        r, g, b = 0.95, 0.97, 1.00
        if alt < 1380.0:
            vt = clamp((1380.0 - alt) / 420.0, 0.0, 0.85)
            r = r * (1 - vt) + 0.42 * vt
            g = g * (1 - vt) + 0.62 * vt
            b = b * (1 - vt) + 0.36 * vt
        pdist, pdiff, ptype = nearest_piste(x, z)
        if pdist < 26.0:
            bl = clamp(1.0 - pdist / 26.0, 0.0, 1.0) * 0.65
            tr, tg, tb = (0.76, 0.93, 1.00) if ptype == "snow_park" else piste_tints.get(pdiff, (0.86, 0.94, 1.00))
            r, g, b = r * (1 - bl) + tr * bl, g * (1 - bl) + tg * bl, b * (1 - bl) + tb * bl
        else:
            steep = 1.0 - nrm.y
            if steep > 0.22:
                st = clamp((steep - 0.22) * 3.8, 0.0, 0.90)
                r, g, b = r * (1 - st) + 0.42 * st, g * (1 - st) + 0.46 * st, b * (1 - st) + 0.53 * st
        return (clamp(r, 0.0, 1.0), clamp(g, 0.0, 1.0), clamp(b, 0.0, 1.0), 1.0)

    v_cols = [calc_col(v.co.x, -v.co.y) for v in mesh_t.vertices]
    for poly in mesh_t.polygons:
        for li in poly.loop_indices:
            vcol.data[li].color = v_cols[mesh_t.loops[li].vertex_index]
    obj_t = bpy.data.objects.new("Chunk_Terrain", mesh_t)
    obj_t.data.materials.append(make_material("Mat_Oisans_Terrain", (1.0, 1.0, 1.0, 1.0), roughness=0.78, use_vcol=True))
    bpy.context.scene.collection.objects.link(obj_t)

    # 2) Exact 1:1 Roads (21 Hairpins D211 + D1091 + 2 Alpes!)
    bm_deck, bm_emb = bmesh.new(), bmesh.new()
    pad = 50.0
    for r in CLEAN_ROADS:
        if r["xMax"] < bx0 - pad or r["xMin"] > bx1 + pad or r["zMax"] < bz0 - pad or r["zMin"] > bz1 + pad:
            continue
        pts, hw = r["pts"], r["hw"]
        subs, cur = [], []
        for p in pts:
            if bx0 - pad <= p[0] <= bx1 + pad and bz0 - pad <= p[2] <= bz1 + pad:
                cur.append(p)
            else:
                if len(cur) >= 2:
                    subs.append(cur)
                cur = []
        if len(cur) >= 2:
            subs.append(cur)
        for spts in subs:
            pl = pr = pel = per = pol = por = None
            for i, (px, py, pz) in enumerate(spts):
                dx, dz = (spts[i + 1][0] - px, spts[i + 1][2] - pz) if i < len(spts) - 1 else (px - spts[i - 1][0], pz - spts[i - 1][2])
                L = math.hypot(dx, dz)
                nx, nz = (-dz / L, dx / L) if L > 1e-4 else (0.0, 1.0)
                lx, lz, rx, rz = px + nx * hw, pz + nz * hw, px - nx * hw, pz - nz * hw
                vl = bm_deck.verts.new(to_blender(lx, py, lz))
                vr = bm_deck.verts.new(to_blender(rx, py, rz))
                if pl is not None:
                    try:
                        bm_deck.faces.new((pl, pr, vr, vl))
                    except ValueError:
                        pass
                pl, pr = vl, vr
                sw = hw + 4.2
                olx, olz, orx, orz = px + nx * sw, pz + nz * sw, px - nx * sw, pz - nz * sw
                oly, ory = min(get_world_y(olx, olz) - 2.0, py - 4.8), min(get_world_y(orx, orz) - 2.0, py - 4.8)
                el, er = bm_emb.verts.new(to_blender(lx, py - 0.02, lz)), bm_emb.verts.new(to_blender(rx, py - 0.02, rz))
                ol, orv = bm_emb.verts.new(to_blender(olx, oly, olz)), bm_emb.verts.new(to_blender(orx, ory, orz))
                if pel is not None:
                    try:
                        bm_emb.faces.new((pol, pel, el, ol))
                        bm_emb.faces.new((per, por, orv, er))
                    except ValueError:
                        pass
                pel, per, pol, por = el, er, ol, orv
    for nm, bm_s, mat in [("Chunk_Roads_Deck", bm_deck, make_material("Mat_Road", (0.20, 0.22, 0.26, 1.0), 0.86)), ("Chunk_Roads_Embankment", bm_emb, make_material("Mat_Emb", (0.38, 0.37, 0.36, 1.0), 0.95))]:
        bm_s.normal_update()
        for f in bm_s.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        add_mesh_obj(nm, bm_s, mat)

    # 3) Lifts (Stations, Pylons, Cables)
    bm_st, bm_wd, bm_cb, bm_pd, bm_rf = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    for lf in OISANS_LIFTS:
        perp, ld, lyaw = lf["perp"], lf["line_dir"], lf["line_yaw"]
        for lx, ly, lz in (lf["base"], lf["top"]):
            if in_c(lx, lz):
                add_box_bm(bm_wd, (lx, ly + 0.2, lz), (13.0, 2.0, 16.0), lyaw)
                px, pz = lx + perp.x * 5.0, lz + perp.y * 5.0
                add_box_bm(bm_pd, (px, get_world_y(px, pz) + 0.55, pz), (5.0, 0.3, 8.0), lyaw)
                add_box_bm(bm_rf, (lx, ly + 6.4, lz), (14.5, 1.0, 17.5), lyaw)
        for px, py, pz, top_y in lf["pylons"]:
            if in_c(px, pz):
                add_cyl_bm(bm_st, (px, py - 2.5, pz), (px, top_y, pz), 0.55, 6)
                add_cyl_bm(bm_st, (px - perp.x * 3.6, top_y, pz - perp.y * 3.6), (px + perp.x * 3.6, top_y, pz + perp.y * 3.6), 0.35, 5)
        for arr in (lf["meta"]["upNodes"], lf["meta"]["downNodes"]):
            for i in range(len(arr) - 1):
                if in_c(0.5 * (arr[i][0] + arr[i + 1][0]), 0.5 * (arr[i][2] + arr[i + 1][2])):
                    add_cyl_bm(bm_cb, arr[i], arr[i + 1], 0.10, 4)
    add_mesh_obj("Lifts_Pylons_Steel", bm_st, make_material("Mat_LS", (0.24, 0.29, 0.37, 1.0), 0.4, 0.7))
    add_mesh_obj("Lifts_Stations_Deck", bm_wd, make_material("Mat_LW", (0.48, 0.29, 0.17, 1.0), 0.85))
    add_mesh_obj("Lifts_Cables", bm_cb, make_material("Mat_LC", (0.12, 0.14, 0.18, 1.0), 0.5, 0.8))
    add_mesh_obj("Lifts_Boarding_Pads", bm_pd, make_material("Mat_LP", (0.14, 0.80, 0.44, 1.0), 0.5, emission=(0.14, 0.80, 0.44, 1.0)))
    add_mesh_obj("Lifts_Stations_Roofs", bm_rf, make_material("Mat_LR", (0.88, 0.24, 0.16, 1.0), 0.45))

    # 4) Iconic Altiport de l'Alpe d'Huez Runway!
    ax, az, ayaw = -31110.0, 29450.0, 0.42
    if in_c(ax, az):
        ry = get_world_y(ax, az) + 1.8
        bm_rw = bmesh.new()
        add_box_bm(bm_rw, (ax, ry - 2.5, az), (24.0, 5.0, 195.0), ayaw)
        add_mesh_obj("Altiport_AlpeHuez_Deck", bm_rw, make_material("Mat_AH_Rwy", (0.20, 0.22, 0.26, 1.0), 0.84))
        bm_rm = bmesh.new()
        for dz_off in range(-80, 81, 20):
            lx = ax + math.sin(-ayaw) * dz_off
            lz = az + math.cos(-ayaw) * dz_off
            add_box_bm(bm_rm, (lx, ry + 0.06, lz), (1.1, 0.08, 9.5), ayaw)
        add_mesh_obj("Altiport_AlpeHuez_Lines", bm_rm, make_material("Mat_AH_L", (0.96, 0.97, 0.99, 1.0), 0.5, emission=(0.9, 0.92, 0.95, 1.0)))

    # 5) Chalets around resorts + Alpine Forest
    bm_bw, bm_br, bm_tr, bm_fl, bm_cp = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    seed = (20261212 + cx * 8191 + cz * 65521) & 0xFFFFFFFF
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    for pl in OSM.get("places", []):
        px, pz = pl["x"], pl["z"]
        if not in_c(px, pz):
            continue
        cnt = 18 if pl["kind"] in ("town", "village") else 6
        for _ in range(cnt):
            ox, oz = px + (rand() - 0.5) * 340.0, pz + (rand() - 0.5) * 340.0
            if math.hypot(ox - ax, oz - az) < 160.0:
                continue
            rdist, rhw, _ = nearest_road(ox, oz)
            if rdist < rhw + 14.0:
                continue
            by = get_world_y(ox, oz)
            bw, bd, bh = 11.0 + rand() * 10.0, 9.0 + rand() * 9.0, 7.5 + rand() * 8.0
            add_box_bm(bm_bw, (ox, by + bh * 0.5 - 2.0, oz), (bw, bh + 4.0, bd))
            bmesh.ops.create_cone(bm_br, cap_ends=True, segments=4, radius1=max(bw, bd) * 0.76, radius2=0.0, depth=bh * 0.5, matrix=Matrix.Translation(to_blender(ox, by + bh + bh * 0.22, oz)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z'))

    tc = 0
    for _ in range(520):
        if tc >= 95:
            break
        x, z = bx0 + 80.0 + rand() * (CW - 160.0), bz0 + 80.0 + rand() * (CH - 160.0)
        alt = sample_alt(x, z)
        if alt > 2100.0 or alt < 760.0:
            continue
        if nearest_piste(x, z)[0] < 28.0 or nearest_road(x, z)[0] < 22.0 or math.hypot(x - ax, z - az) < 160.0:
            continue
        s, y, rz = 1.1 + rand() * 1.1, get_world_y(x, z), rand() * math.pi * 2.0
        for bms, cy_o, r1, r2, h in [(bm_tr, 1.2, 0.45, 0.30, 2.8), (bm_fl, 4.2, 2.7, 0.15, 5.4), (bm_cp, 8.2, 1.4, 0.02, 3.0)]:
            bmesh.ops.create_cone(bms, cap_ends=True, segments=5, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=Matrix.Translation(to_blender(x, y + cy_o * s, z)) @ Matrix.Rotation(rz, 4, 'Z'))
        tc += 1

    add_mesh_obj("Villages_OSM_Walls", bm_bw, make_material("Mat_OW", (0.84, 0.78, 0.71, 1.0), 0.86))
    add_mesh_obj("Villages_OSM_Roofs", bm_br, make_material("Mat_OR", (0.45, 0.29, 0.22, 1.0), 0.82))
    add_mesh_obj("Forest_Melezes_Trunks", bm_tr, make_material("Mat_OT", (0.36, 0.23, 0.13, 1.0), 0.92))
    add_mesh_obj("Forest_Melezes_Foliage", bm_fl, make_material("Mat_OF", (0.11, 0.34, 0.19, 1.0), 0.85))
    add_mesh_obj("Forest_Melezes_Caps", bm_cp, make_material("Mat_OC", (0.94, 0.96, 0.99, 1.0), 0.80))

    fname = f"oisans_{cx}_{cz}.glb"
    out_path = os.path.join(CHUNKS_DIR, fname)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format='GLB', export_yup=True, export_apply=True, export_extras=False, export_lights=False, export_cameras=False)
    kb = os.path.getsize(out_path) / 1024.0
    print(f"  [Oisans Chunk {cx},{cz}] {fname}: {kb:.0f} KB")
    return {
        "id": f"oisans_{cx}_{cz}", "zone": "oisans", "cx": cx, "cz": cz,
        "file": f"./assets/chunks/{fname}",
        "xMin": round(bx0, 1), "xMax": round(bx1, 1), "zMin": round(bz0, 1), "zMax": round(bz1, 1), "kb": round(kb, 1)
    }


def main():
    ois_chunks = []
    total_kb = 0.0
    for cz in range(ROWS):
        for cx in range(COLS):
            cm = build_oisans_chunk(cx, cz)
            ois_chunks.append(cm)
            total_kb += cm["kb"]

    fw, fh = 64, 76
    fb_elev = []
    for r in range(fh):
        sr = min(DEM_H - 1, int(r * (DEM_H - 1) / (fh - 1)))
        for c in range(fw):
            sc = min(DEM_W - 1, int(c * (DEM_W - 1) / (fw - 1)))
            fb_elev.append(int(round(DEM_VALS[sr * DEM_W + sc])))

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    existing_chunks = [c for c in manifest["chunks"] if not str(c.get("id", "")).startswith("oisans_")]
    manifest["resort"] = "Oisans (2 Alpes · Alpe d'Huez) · Grand Écrins · Orcières · Serre-Ponçon · Nice / Mer (86 Chunks)"
    manifest["xMin"] = min(manifest["xMin"], round(X_MIN, 1))
    manifest["xMax"] = max(manifest["xMax"], round(X_MAX, 1))
    manifest["zMin"] = min(manifest["zMin"], round(Z_MIN, 1))
    manifest["zMax"] = max(manifest["zMax"], round(Z_MAX, 1))
    manifest["chunks"] = existing_chunks + ois_chunks
    manifest["oisansFallbackDem"] = {
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1), "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "w": fw, "h": fh, "elev": fb_elev
    }

    # Merge playable lifts (avoid duplicates)
    existing_ids = {lf["id"] for lf in manifest.get("lifts", [])}
    for lf in OISANS_LIFTS + ORCIERES_LIFTS:
        if lf["meta"]["id"] not in existing_ids:
            manifest["lifts"].append(lf["meta"])
            existing_ids.add(lf["meta"]["id"])

    # Add 6 new Spawns (indices 23..28): Orcieres Merlette + 5 Oisans hubs!
    base_spawns = manifest["spawns"][:23]
    new_spawns = [
        {"name": "Orcières Merlette 1850",            "x": -12205.0, "z": -13875.0, "yaw": 0.15,  "mode": "foot"},
        {"name": "Les Deux Alpes 1650 · Jandri",      "x": -28110.0, "z": 21004.0,  "yaw": 2.25,  "mode": "foot"},
        {"name": "Glacier Les Deux Alpes (2510 m)",   "x": -23846.0, "z": 17225.0,  "yaw": -0.75, "mode": "ski"},
        {"name": "Le Bourg-d'Oisans · 21 Virages",    "x": -35532.0, "z": 25894.0,  "yaw": 0.65,  "mode": "foot"},
        {"name": "Alpe d'Huez 1860 & ✈️ Altiport",    "x": -31165.0, "z": 29485.0,  "yaw": 0.42,  "mode": "foot"},
        {"name": "Pic Blanc · Sarenne (3112 m)",      "x": -27952.0, "z": 33895.0,  "yaw": -2.35, "mode": "ski"},
    ]
    manifest["spawns"] = base_spawns + new_spawns

    # Add 5th Daher TBM 960 Plane on Altiport de l'Alpe d'Huez!
    base_planes = [p for p in manifest.get("planes", []) if "Alpe d'Huez" not in p.get("name", "")]
    ah_y = round(get_world_y(-31110.0, 29450.0) + 1.85, 2)
    base_planes.append({
        "name": "TBM 960 · Altiport Alpe d'Huez",
        "x": -31110.0, "y": ah_y, "z": 29450.0, "yaw": 0.42, "color": 0xf59e0b
    })
    manifest["planes"] = base_planes

    # Add snowmobiles at Orcieres Merlette, Les Deux Alpes & Alpe d'Huez
    base_motos = manifest.get("snowmobiles", [])[:13]
    base_motos.extend([
        {"x": -12190.0, "y": round(sample_dem_generic(WDEM, -12190.0, -13870.0) - ALT_BASE, 1), "z": -13870.0, "yaw": 0.15,  "color": 0x38bdf8},
        {"x": -28095.0, "y": round(get_world_y(-28095.0, 21010.0), 1),                          "z": 21010.0,  "yaw": 2.25,  "color": 0xef4444},
        {"x": -32360.0, "y": round(get_world_y(-32360.0, 29900.0), 1),                          "z": 29900.0,  "yaw": -2.20, "color": 0xfacc15},
    ])
    manifest["snowmobiles"] = base_motos

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(",", ":"))

    # Merge into Phone GPS Map (assets/psv-map.json)
    with open(MAP_JSON_PATH, "r", encoding="utf-8") as f:
        pmap = json.load(f)

    pmap["oisans"] = {
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1), "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "gw": fw, "gh": fh, "elev": fb_elev
    }
    pmap["xMin"] = min(pmap["xMin"], round(X_MIN, 1))
    pmap["zMax"] = max(pmap["zMax"], round(Z_MAX, 1))

    # Add Oisans major roads, pistes & lifts cleanly (tagged o:1 to prevent duplicates)
    pmap["roads"] = [r for r in pmap["roads"] if not r.get("o")]
    for r in OSM.get("roads", []):
        if r.get("kind") not in ("trunk", "primary", "secondary", "tertiary"):
            continue
        pts = r["pts"]
        if len(pts) < 2:
            continue
        sp = [[round(pts[0][0]), round(pts[0][1])]]
        for p in pts[1:-1]:
            if math.hypot(p[0] - sp[-1][0], p[1] - sp[-1][1]) >= 85.0:
                sp.append([round(p[0]), round(p[1])])
        sp.append([round(pts[-1][0]), round(pts[-1][1])])
        pmap["roads"].append({"k": 1, "o": 1, "p": sp})

    pmap["pistes"] = [p for p in pmap["pistes"] if not p.get("o")]
    for p in OSM.get("pistes", []):
        pts = p["pts"]
        if len(pts) < 2:
            continue
        sp = [[round(pts[0][0]), round(pts[0][1])]]
        for pt in pts[1:-1]:
            if math.hypot(pt[0] - sp[-1][0], pt[1] - sp[-1][1]) >= 65.0:
                sp.append([round(pt[0]), round(pt[1])])
        sp.append([round(pts[-1][0]), round(pts[-1][1])])
        pmap["pistes"].append({"n": p.get("name", "Piste"), "t": p.get("type", "downhill"), "d": p.get("difficulty", "easy"), "o": 1, "p": sp})

    pmap["landmarks"] = [l for l in pmap["landmarks"] if not l.get("o")]
    pmap["landmarks"].extend([
        {"n": "Orcières 1850",       "x": -12205, "z": -13875, "k": "moto",   "o": 1},
        {"n": "Les Deux Alpes 1650", "x": -28110, "z": 21004,  "k": "moto",   "o": 1},
        {"n": "Glacier 2 Alpes",     "x": -23846, "z": 17225,  "k": "summit", "o": 1},
        {"n": "Bourg-d'Oisans · 21V","x": -35532, "z": 25894,  "k": "town",   "o": 1},
        {"n": "Alpe d'Huez ✈️ 1860", "x": -32373, "z": 29895,  "k": "moto",   "o": 1},
        {"n": "Pic Blanc 3330m",     "x": -27952, "z": 33895,  "k": "summit", "o": 1},
    ])

    with open(MAP_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(pmap, f, ensure_ascii=False, separators=(",", ":"))

    print(f"\n[DONE] Built {len(ois_chunks)} Oisans chunks ({total_kb/1024:.2f} MB total) | Total chunks: {len(manifest['chunks'])} | Lifts: {len(manifest['lifts'])}")
    print(f"       Updated world-manifest.json ({os.path.getsize(MANIFEST_PATH)/1024:.1f} KB) & psv-map.json ({os.path.getsize(MAP_JSON_PATH)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
