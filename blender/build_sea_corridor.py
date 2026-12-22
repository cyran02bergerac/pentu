"""
Pentu — 1:1 Shortest Corridor to the Mediterranean Sea (Blender 5.x)
  Barcelonnette -> Pra Loup -> Col de la Bonette (2802m) -> Auron -> Isola 2000 -> Nice (Promenade des Anglais & Airport) -> Mediterranean Sea (0m)!

Generates 24 lightweight seamless chunks: assets/chunks/sea_{cx}_{cz}.glb (4x6 grid)
and merges them seamlessly into assets/world-manifest.json & assets/psv-map.json
WITHOUT touching the 50 existing Grand Ecrins -> Lake Serre-Poncon chunks!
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

with open(os.path.join(DATA_DIR, "sea_dem.json"), "r", encoding="utf-8") as f:
    DEM = json.load(f)
with open(os.path.join(DATA_DIR, "sea_osm.json"), "r", encoding="utf-8") as f:
    OSM = json.load(f)

ALT_BASE = 1050.0  # EXACT same world Y offset! Sea level (0m) = Y = -1050.0m!
SEA_WATER_Y = -ALT_BASE  # -1050.0m
X_MIN, X_MAX = DEM["xMin"], DEM["xMax"]
Z_MIN, Z_MAX = DEM["zMin"], DEM["zMax"]
DEM_W, DEM_H = DEM["width"], DEM["height"]
DEM_VALS = DEM["elevations"]

COLS, ROWS = 4, 6
CW = (X_MAX - X_MIN) / COLS
CH = (Z_MAX - Z_MIN) / ROWS


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sample_alt(x, z):
    u = clamp((x - X_MIN) / (X_MAX - X_MIN), 0.0, 1.0)
    v = clamp((Z_MAX - z) / (Z_MAX - Z_MIN), 0.0, 1.0)
    fx = u * (DEM_W - 1)
    fy = v * (DEM_H - 1)
    x0 = min(DEM_W - 2, int(fx))
    y0 = min(DEM_H - 2, int(fy))
    tx, ty = fx - x0, fy - y0
    h00 = DEM_VALS[y0 * DEM_W + x0]
    h10 = DEM_VALS[y0 * DEM_W + x0 + 1]
    h01 = DEM_VALS[(y0 + 1) * DEM_W + x0]
    h11 = DEM_VALS[(y0 + 1) * DEM_W + x0 + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty


def get_world_y(x, z):
    return sample_alt(x, z) - ALT_BASE


def get_world_normal(x, z):
    e = 18.0
    n = Vector((get_world_y(x - e, z) - get_world_y(x + e, z), 2.0 * e, get_world_y(x, z - e) - get_world_y(x, z + e)))
    n.normalize()
    return n


def is_sea(alt):
    return alt <= 0.65


# Index major roads cleanly (lightweight step 26m so 24 chunks stay ~15-22 MB total!)
ROAD_WIDTH = {"motorway": 14.0, "trunk": 11.5, "primary": 10.2, "secondary": 8.6}
CLEAN_ROADS = []
for r in OSM.get("roads", []):
    kind = r.get("kind", "")
    if kind not in ROAD_WIDTH:
        continue
    pts = r["pts"]
    if len(pts) < 2:
        continue
    # Simplify raw OSM chain first to >= 26m spacing
    simp = [pts[0]]
    for p in pts[1:-1]:
        if math.hypot(p[0] - simp[-1][0], p[1] - simp[-1][1]) >= 26.0:
            simp.append(p)
    simp.append(pts[-1])
    # Clip strictly inside corridor bounds & above sea
    cur = []
    chains = []
    for px, pz in simp:
        if X_MIN + 60 < px < X_MAX - 60 and Z_MIN + 60 < pz < Z_MAX - 60 and sample_alt(px, pz) > 0.35:
            cur.append((px, pz))
        else:
            if len(cur) >= 2:
                chains.append(cur)
            cur = []
    if len(cur) >= 2:
        chains.append(cur)
    hw = ROAD_WIDTH[kind] * 0.5
    for ch in chains:
        ys = [get_world_y(px, pz) + 0.65 for px, pz in ch]
        for _ in range(3):
            if len(ys) >= 3:
                ys = [ys[0]] + [ys[i - 1] * 0.25 + ys[i] * 0.50 + ys[i + 1] * 0.25 for i in range(1, len(ys) - 1)] + [ys[-1]]
        xs = [p[0] for p in ch]
        zs = [p[1] for p in ch]
        CLEAN_ROADS.append({
            "kind": kind, "hw": hw,
            "xMin": min(xs), "xMax": max(xs), "zMin": min(zs), "zMax": max(zs),
            "pts": [(ch[i][0], ys[i], ch[i][1]) for i in range(len(ch))]
        })
print(f"[Sea Prep] Prepared {len(CLEAN_ROADS)} major Mercantour->Nice roads")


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
            vcol = nt.nodes.new("ShaderNodeVertexColor")
            vcol.layer_name = "Color"
            nt.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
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


def build_sea_chunk(cx, cz):
    reset_scene()
    bx0 = X_MIN + cx * CW
    bx1 = bx0 + CW
    bz0 = Z_MIN + cz * CH
    bz1 = bz0 + CH

    seg_x, seg_z = 52, 54
    bm_t = bmesh.new()
    bm_sea = bmesh.new()
    grid = []
    sea_mask = []

    for iz in range(seg_z + 1):
        row = []
        srow = []
        z = bz0 + (iz / seg_z) * CH
        for ix in range(seg_x + 1):
            x = bx0 + (ix / seg_x) * CW
            alt = sample_alt(x, z)
            in_s = is_sea(alt)
            srow.append(in_s)
            y = (SEA_WATER_Y - 0.5) if in_s else (alt - ALT_BASE)
            row.append(bm_t.verts.new(to_blender(x, y, z)))
        grid.append(row)
        sea_mask.append(srow)

    for iz in range(seg_z):
        for ix in range(seg_x):
            bm_t.faces.new((grid[iz][ix], grid[iz + 1][ix], grid[iz + 1][ix + 1], grid[iz][ix + 1]))
            if sea_mask[iz][ix] or sea_mask[iz + 1][ix] or sea_mask[iz + 1][ix + 1] or sea_mask[iz][ix + 1]:
                x0 = bx0 + (ix / seg_x) * CW
                x1 = bx0 + ((ix + 1) / seg_x) * CW
                z0 = bz0 + (iz / seg_z) * CH
                z1 = bz0 + ((iz + 1) / seg_z) * CH
                wy = SEA_WATER_Y + 0.15
                v0 = bm_sea.verts.new(to_blender(x0, wy, z0))
                v1 = bm_sea.verts.new(to_blender(x0, wy, z1))
                v2 = bm_sea.verts.new(to_blender(x1, wy, z1))
                v3 = bm_sea.verts.new(to_blender(x1, wy, z0))
                bm_sea.faces.new((v0, v1, v2, v3))

    bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    mesh_t = bpy.data.meshes.new("Chunk_Terrain")
    bm_t.to_mesh(mesh_t)
    bm_t.free()
    mesh_t.polygons.foreach_set("use_smooth", [True] * len(mesh_t.polygons))

    vcol = mesh_t.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')

    def calc_col(x, z):
        alt = sample_alt(x, z)
        if is_sea(alt):
            return (0.02, 0.36, 0.72, 1.0)
        if alt < 10.0:
            # Cote d'Azur warm golden beaches & Promenade!
            return (0.86, 0.79, 0.60, 1.0)
        nrm = get_world_normal(x, z)
        steep = 1.0 - nrm.y
        if alt < 1350.0:
            # Mediterranean hills, olive/pine greenery
            t = clamp((alt - 10.0) / 1340.0, 0.0, 1.0)
            r = 0.32 + t * 0.24
            g = 0.56 + t * 0.12
            b = 0.26 + t * 0.18
        else:
            # High Mercantour snow & alpine peaks!
            st = clamp((alt - 1350.0) / 550.0, 0.0, 1.0)
            r = 0.56 * (1 - st) + 0.94 * st
            g = 0.68 * (1 - st) + 0.96 * st
            b = 0.44 * (1 - st) + 1.00 * st
        if steep > 0.24:
            rk = clamp((steep - 0.24) * 3.5, 0.0, 0.85)
            r = r * (1 - rk) + 0.48 * rk
            g = g * (1 - rk) + 0.49 * rk
            b = b * (1 - rk) + 0.52 * rk
        return (clamp(r, 0.0, 1.0), clamp(g, 0.0, 1.0), clamp(b, 0.0, 1.0), 1.0)

    v_cols = [calc_col(v.co.x, -v.co.y) for v in mesh_t.vertices]
    for poly in mesh_t.polygons:
        for li in poly.loop_indices:
            vcol.data[li].color = v_cols[mesh_t.loops[li].vertex_index]

    obj_t = bpy.data.objects.new("Chunk_Terrain", mesh_t)
    obj_t.data.materials.append(make_material("Mat_Sea_Terrain", (1.0, 1.0, 1.0, 1.0), roughness=0.80, use_vcol=True))
    bpy.context.scene.collection.objects.link(obj_t)

    if len(bm_sea.faces) > 0:
        bmesh.ops.recalc_face_normals(bm_sea, faces=bm_sea.faces)
        mat_sea = make_material("Mat_Mediterranean_Sea", (0.02, 0.44, 0.78, 1.0), roughness=0.06, metallic=0.32)
        add_mesh_obj("Chunk_Sea_Water", bm_sea, mat_sea, smooth=True)
    else:
        bm_sea.free()

    # Major Roads (Col de la Bonette, A8, Promenade des Anglais, M6202, D900)
    bm_deck = bmesh.new()
    pad = 80.0
    for r in CLEAN_ROADS:
        if r["xMax"] < bx0 - pad or r["xMin"] > bx1 + pad or r["zMax"] < bz0 - pad or r["zMin"] > bz1 + pad:
            continue
        pts = r["pts"]
        hw = r["hw"]
        sub_list = []
        cur = []
        for p in pts:
            if bx0 - pad <= p[0] <= bx1 + pad and bz0 - pad <= p[2] <= bz1 + pad:
                cur.append(p)
            else:
                if len(cur) >= 2:
                    sub_list.append(cur)
                cur = []
        if len(cur) >= 2:
            sub_list.append(cur)
        for spts in sub_list:
            prev_l = prev_r = None
            for i, (px, py, pz) in enumerate(spts):
                if i < len(spts) - 1:
                    dx, dz = spts[i + 1][0] - px, spts[i + 1][2] - pz
                else:
                    dx, dz = px - spts[i - 1][0], pz - spts[i - 1][2]
                L = math.hypot(dx, dz)
                nx, nz = (-dz / L, dx / L) if L > 1e-4 else (0.0, 1.0)
                vl = bm_deck.verts.new(to_blender(px + nx * hw, py, pz + nz * hw))
                vr = bm_deck.verts.new(to_blender(px - nx * hw, py, pz - nz * hw))
                if prev_l is not None:
                    try:
                        bm_deck.faces.new((prev_l, prev_r, vr, vl))
                    except ValueError:
                        pass
                prev_l, prev_r = vl, vr
    bm_deck.normal_update()
    for f in bm_deck.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    add_mesh_obj("Chunk_Roads_Deck", bm_deck, make_material("Mat_Road", (0.20, 0.22, 0.26, 1.0), roughness=0.86))

    # Nice Cote d'Azur Airport Runway (on the seafront!)
    nx_r, nz_r, nyaw = 57956.0, -129247.0, 0.72
    if bx0 <= nx_r < bx1 and bz0 <= nz_r < bz1:
        ry = max(SEA_WATER_Y + 3.8, get_world_y(nx_r, nz_r) + 1.8)
        bm_rw = bmesh.new()
        add_box_bm(bm_rw, (nx_r, ry - 2.5, nz_r), (34.0, 5.0, 260.0), nyaw)
        add_mesh_obj("Altiport_Nice_Deck", bm_rw, make_material("Mat_Nice_Rwy", (0.20, 0.22, 0.26, 1.0), roughness=0.84))
        bm_rm = bmesh.new()
        for dz_off in range(-110, 111, 22):
            lx = nx_r + math.sin(-nyaw) * dz_off
            lz = nz_r + math.cos(-nyaw) * dz_off
            add_box_bm(bm_rm, (lx, ry + 0.06, lz), (1.3, 0.08, 11.0), nyaw)
        add_mesh_obj("Altiport_Nice_Lines", bm_rm, make_material("Mat_Nice_L", (0.96, 0.97, 0.99, 1.0), roughness=0.5, emission=(0.9, 0.92, 0.95, 1.0)))

    # Coastal & Village Landmarks (Mediterranean pastel buildings around towns, never in sea!)
    bm_bw, bm_br = bmesh.new(), bmesh.new()
    seed = (20260909 + cx * 4999 + cz * 31337) & 0xFFFFFFFF
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    for pl in OSM.get("places", []):
        px, pz = pl["x"], pl["z"]
        if not (bx0 <= px < bx1 and bz0 <= pz < bz1):
            continue
        cnt = 24 if pl["kind"] == "city" else 10 if pl["kind"] == "town" else 4
        spread = 900.0 if pl["kind"] == "city" else 320.0
        for _ in range(cnt):
            ox = px + (rand() - 0.5) * spread
            oz = pz + (rand() - 0.5) * spread
            if math.hypot(ox - nx_r, oz - nz_r) < 180.0:
                continue
            alt_b = sample_alt(ox, oz)
            if alt_b < 2.2:
                continue
            by = alt_b - ALT_BASE
            bw, bd, bh = 12.0 + rand() * 14.0, 10.0 + rand() * 12.0, 8.0 + rand() * (16.0 if pl["kind"] == "city" else 7.0)
            add_box_bm(bm_bw, (ox, by + bh * 0.5 - 2.0, oz), (bw, bh + 4.0, bd))
            add_box_bm(bm_br, (ox, by + bh + 0.8, oz), (bw + 0.8, 1.6, bd + 0.8))

    add_mesh_obj("Villages_OSM_Walls", bm_bw, make_material("Mat_Med_Walls", (0.94, 0.85, 0.72, 1.0), roughness=0.84))
    add_mesh_obj("Villages_OSM_Roofs", bm_br, make_material("Mat_Med_Roofs", (0.76, 0.36, 0.24, 1.0), roughness=0.80))

    fname = f"sea_{cx}_{cz}.glb"
    out_path = os.path.join(CHUNKS_DIR, fname)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_extras=False,
        export_lights=False,
        export_cameras=False
    )
    kb = os.path.getsize(out_path) / 1024.0
    print(f"  [Sea Chunk {cx},{cz}] {fname}: {kb:.0f} KB")
    return {
        "id": f"sea_{cx}_{cz}",
        "zone": "sea",
        "cx": cx, "cz": cz,
        "file": f"./assets/chunks/{fname}",
        "xMin": round(bx0, 1), "xMax": round(bx1, 1),
        "zMin": round(bz0, 1), "zMax": round(bz1, 1),
        "kb": round(kb, 1)
    }


def main():
    sea_chunks = []
    total_kb = 0.0
    for cz in range(ROWS):
        for cx in range(COLS):
            cm = build_sea_chunk(cx, cz)
            sea_chunks.append(cm)
            total_kb += cm["kb"]

    # Compact fallback DEM for the Sea Corridor (64 x 92)
    fw, fh = 64, 92
    fb_elev = []
    for r in range(fh):
        sr = min(DEM_H - 1, int(r * (DEM_H - 1) / (fh - 1)))
        for c in range(fw):
            sc = min(DEM_W - 1, int(c * (DEM_W - 1) / (fw - 1)))
            fb_elev.append(int(round(DEM_VALS[sr * DEM_W + sc])))

    # Merge into existing world-manifest.json cleanly (preserving all 50 northern chunks!)
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    north_chunks = [c for c in manifest["chunks"] if not str(c.get("id", "")).startswith("sea_")]
    manifest["resort"] = "Grand Écrins → Lac de Serre-Ponçon → Côte d'Azur / Mer Méditerranée (74 Chunks)"
    manifest["northBounds"] = {"xMin": -18160.6, "xMax": 15002.3, "zMin": -40229.8, "zMax": 28449.8}
    manifest["xMin"] = min(-18160.6, round(X_MIN, 1))
    manifest["xMax"] = max(15002.3, round(X_MAX, 1))
    manifest["zMin"] = min(-40229.8, round(Z_MIN, 1))
    manifest["zMax"] = max(28449.8, round(Z_MAX, 1))
    manifest["chunks"] = north_chunks + sea_chunks
    manifest["seaFallbackDem"] = {
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1),
        "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "w": fw, "h": fh, "elev": fb_elev
    }

    # Add 5 new Mercantour -> Mediterranean Sea Spawns (indices 18..22)!
    base_spawns = manifest["spawns"][:18]
    sea_spawns = [
        {"name": "Barcelonnette · Ubaye (1135 m)",      "x": 13581.0, "z": -48454.0,  "yaw": 2.40,  "mode": "foot"},
        {"name": "Col de la Bonette (2802 m)",          "x": 25820.0, "z": -55121.0,  "yaw": 2.65,  "mode": "foot"},
        {"name": "Isola 2000 · Mercantour (2000 m)",    "x": 53455.0, "z": -70680.0,  "yaw": 2.85,  "mode": "ski"},
        {"name": "🏖️ Nice · Mer & Aéroport ✈️ (0 m)",   "x": 58050.0, "z": -129180.0, "yaw": 2.35,  "mode": "foot"},
        {"name": "🌊 Baie des Anges · Promenade (0 m)", "x": 61950.0, "z": -125420.0, "yaw": 3.10,  "mode": "hoverboard"},
    ]
    manifest["spawns"] = base_spawns + sea_spawns

    # Add 4th Daher TBM 960 Turboprop Plane on Nice Cote d'Azur Airport runway!
    base_planes = [p for p in manifest.get("planes", []) if "Nice" not in p.get("name", "")]
    nice_y = round(max(SEA_WATER_Y + 3.85, get_world_y(57956.0, -129247.0) + 1.85), 2)
    base_planes.append({
        "name": "TBM 960 · Aéroport Nice Côte d'Azur",
        "x": 57956.0, "y": nice_y, "z": -129247.0, "yaw": 0.72, "color": 0x0284c7
    })
    manifest["planes"] = base_planes

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(",", ":"))

    # Also update Phone GPS Map (assets/psv-map.json) with Sea Corridor relief + major roads + Côte d'Azur landmarks!
    with open(MAP_JSON_PATH, "r", encoding="utf-8") as f:
        pmap = json.load(f)

    # Keep original north bounds on pmap["north"], and expand overall bounds + add pmap["sea"] relief!
    pmap["north"] = {
        "xMin": -18160.64, "xMax": 15002.27, "zMin": -40229.78, "zMax": 28449.79,
        "gw": pmap["gw"], "gh": pmap["gh"], "elev": pmap["elev"]
    }
    pmap["sea"] = {
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1),
        "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "gw": fw, "gh": fh, "elev": fb_elev
    }
    pmap["xMin"] = min(-18160.64, round(X_MIN, 1))
    pmap["xMax"] = max(15002.27, round(X_MAX, 1))
    pmap["zMin"] = min(-40229.78, round(Z_MIN, 1))
    pmap["zMax"] = max(28449.79, round(Z_MAX, 1))

    # Add simplified major Mercantour -> Nice roads (no duplicates on re-run)
    north_roads = [r for r in pmap["roads"] if not r.get("s")]
    sea_roads = []
    for r in OSM.get("roads", []):
        if r.get("kind") not in ("motorway", "trunk", "primary"):
            continue
        pts = r["pts"]
        if len(pts) < 2:
            continue
        sp = [[round(pts[0][0]), round(pts[0][1])]]
        for p in pts[1:-1]:
            if math.hypot(p[0] - sp[-1][0], p[1] - sp[-1][1]) >= 220.0:
                sp.append([round(p[0]), round(p[1])])
        sp.append([round(pts[-1][0]), round(pts[-1][1])])
        sea_roads.append({"k": 1, "s": 1, "p": sp})
    pmap["roads"] = north_roads + sea_roads

    north_lms = [l for l in pmap["landmarks"] if l["z"] >= -40229]
    sea_lms = [
        {"n": "Barcelonnette 1135m",   "x": 13581, "z": -48454,  "k": "town"},
        {"n": "Col Bonette 2802m",     "x": 25820, "z": -55121,  "k": "summit"},
        {"n": "Auron 1600m",           "x": 35690, "z": -66346,  "k": "moto"},
        {"n": "Isola 2000",            "x": 53455, "z": -70680,  "k": "moto"},
        {"n": "🏖️ Nice ✈️ 0m",         "x": 61950, "z": -125420, "k": "town"},
        {"n": "🌊 MER MÉDITERRANÉE",   "x": 61588, "z": -131200, "k": "park"},
    ]
    pmap["landmarks"] = north_lms + sea_lms

    with open(MAP_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(pmap, f, ensure_ascii=False, separators=(",", ":"))

    print(f"\n[DONE] Built {len(sea_chunks)} Sea Corridor chunks ({total_kb/1024:.2f} MB total) | Total chunks: {len(manifest['chunks'])}")
    print(f"       Updated world-manifest.json ({os.path.getsize(MANIFEST_PATH)/1024:.1f} KB) & psv-map.json ({os.path.getsize(MAP_JSON_PATH)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
