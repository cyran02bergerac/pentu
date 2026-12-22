"""
Pentu — 1:1 Maurienne + Les 3 Vallees (16 chunks) & Queyras + Col d'Izoard + Montgenevre + Vars (12 chunks)
Merges 28 new seamless chunks cleanly into assets/world-manifest.json & assets/psv-map.json (114 chunks total!)
WITHOUT touching the 86 existing chunks!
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

ALT_BASE = 1050.0


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sample_dem(dem_d, x, z):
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


def build_lift_entry(lf_raw, dem_d, palette, cab_count):
    pts = list(lf_raw["pts"])
    if sample_dem(dem_d, *pts[0]) > sample_dem(dem_d, *pts[-1]):
        pts.reverse()
    bx, bz = pts[0]
    sx, sz = pts[-1]
    by = sample_dem(dem_d, bx, bz) - ALT_BASE
    sy = sample_dem(dem_d, sx, sz) - ALT_BASE
    alt_b = round(sample_dem(dem_d, bx, bz))
    alt_s = round(sample_dem(dem_d, sx, sz))
    ld = Vector((sx - bx, sz - bz))
    if ld.length < 15.0:
        return None
    ld.normalize()
    perp = Vector((-ld.y, ld.x))
    yaw = math.atan2(ld.x, -ld.y)
    cnodes = [[bx, by + 4.8, bz]]
    n_py = max(3, int(math.hypot(sx - bx, sz - bz) / 220.0))
    pylons = []
    for k in range(1, n_py):
        fr = k / n_py
        px, pz = bx + (sx - bx) * fr, bz + (sz - bz) * fr
        py = sample_dem(dem_d, px, pz) - ALT_BASE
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
            "exitSummitPos": [round(ex_sx, 1), round(sample_dem(dem_d, ex_sx, ex_sz) - ALT_BASE, 1), round(ex_sz, 1)],
            "exitBasePos": [round(ex_bx, 1), round(sample_dem(dem_d, ex_bx, ex_bz) - ALT_BASE, 1), round(ex_bz, 1)],
            "upNodes": up_n, "downNodes": dn_n, "palette": palette, "cabinCount": cab_count
        }
    }


def build_region(tag, cols, rows, lifts_spec, altiport=None):
    with open(os.path.join(DATA_DIR, f"{tag}_dem.json"), "r", encoding="utf-8") as f:
        DEM = json.load(f)
    with open(os.path.join(DATA_DIR, f"{tag}_osm.json"), "r", encoding="utf-8") as f:
        OSM = json.load(f)

    x_min, x_max = DEM["xMin"], DEM["xMax"]
    z_min, z_max = DEM["zMin"], DEM["zMax"]
    cw = (x_max - x_min) / cols
    ch = (z_max - z_min) / rows

    def get_y(x, z):
        return sample_dem(DEM, x, z) - ALT_BASE

    def get_nrm(x, z):
        e = 12.0
        n = Vector((get_y(x - e, z) - get_y(x + e, z), 2.0 * e, get_y(x, z - e) - get_y(x, z + e)))
        n.normalize()
        return n

    # Spatial hashes
    HASH = 75.0
    piste_b, road_b = {}, {}
    for p in OSM.get("pistes", []):
        pts = p["pts"]
        diff, ptype = p.get("difficulty", "intermediate"), p.get("type", "downhill")
        for i in range(len(pts) - 1):
            ax, az = pts[i]
            bx, bz = pts[i + 1]
            seg = (ax, az, bx, bz, diff, ptype)
            for gcx in range(int(math.floor((min(ax, bx) - 26) / HASH)), int(math.floor((max(ax, bx) + 26) / HASH)) + 1):
                for gcz in range(int(math.floor((min(az, bz) - 26) / HASH)), int(math.floor((max(az, bz) + 26) / HASH)) + 1):
                    piste_b.setdefault((gcx, gcz), []).append(seg)

    ROAD_W = {"trunk": 11.2, "primary": 10.4, "secondary": 9.2, "tertiary": 8.0, "unclassified": 6.6}
    clean_roads = []
    for r in OSM.get("roads", []):
        kind = r.get("kind", "")
        if kind not in ROAD_W:
            continue
        pts = r["pts"]
        if len(pts) < 2:
            continue
        min_step = 18.0 if kind in ("trunk", "primary", "secondary") else 28.0
        simp = [pts[0]]
        for p in pts[1:-1]:
            if math.hypot(p[0] - simp[-1][0], p[1] - simp[-1][1]) >= min_step:
                simp.append(p)
        simp.append(pts[-1])
        chains, cur = [], []
        for px, pz in simp:
            if x_min + 45 < px < x_max - 45 and z_min + 45 < pz < z_max - 45:
                cur.append((px, pz))
            else:
                if len(cur) >= 2:
                    chains.append(cur)
                cur = []
        if len(cur) >= 2:
            chains.append(cur)
        hw = ROAD_W[kind] * 0.5
        for ch_pts in chains:
            ys = [get_y(px, pz) + 0.50 for px, pz in ch_pts]
            for _ in range(3):
                if len(ys) >= 3:
                    ys = [ys[0]] + [ys[i - 1] * 0.25 + ys[i] * 0.50 + ys[i + 1] * 0.25 for i in range(1, len(ys) - 1)] + [ys[-1]]
            xs = [p[0] for p in ch_pts]
            zs = [p[1] for p in ch_pts]
            clean_roads.append({"kind": kind, "hw": hw, "xMin": min(xs), "xMax": max(xs), "zMin": min(zs), "zMax": max(zs), "pts": [(ch_pts[i][0], ys[i], ch_pts[i][1]) for i in range(len(ch_pts))]})

    for r in clean_roads:
        pts, hw = r["pts"], r["hw"]
        pad = hw + 22.0
        for i in range(len(pts) - 1):
            ax, ay, az = pts[i]
            bx, by, bz = pts[i + 1]
            seg = (ax, ay, az, bx, by, bz, hw)
            for gcx in range(int(math.floor((min(ax, bx) - pad) / HASH)), int(math.floor((max(ax, bx) + pad) / HASH)) + 1):
                for gcz in range(int(math.floor((min(az, bz) - pad) / HASH)), int(math.floor((max(az, bz) + pad) / HASH)) + 1):
                    road_b.setdefault((gcx, gcz), []).append(seg)

    def near_piste(x, z):
        segs = piste_b.get((int(math.floor(x / HASH)), int(math.floor(z / HASH))))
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

    def near_road(x, z):
        segs = road_b.get((int(math.floor(x / HASH)), int(math.floor(z / HASH))))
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

    osm_by_name = {lf["name"]: lf for lf in OSM.get("lifts", [])}
    region_lifts = []
    for lname, pal, cnt in lifts_spec:
        if lname in osm_by_name:
            ent = build_lift_entry(osm_by_name[lname], DEM, pal, cnt)
            if ent:
                region_lifts.append(ent)
    print(f"[{tag.upper()}] {len(clean_roads)} roads, {len(region_lifts)} playable lifts")

    piste_tints = {"novice": (0.84, 0.97, 0.88), "easy": (0.83, 0.92, 1.00), "intermediate": (0.98, 0.90, 0.90), "advanced": (0.85, 0.88, 0.94)}
    chunks_meta = []
    total_kb = 0.0

    for cz in range(rows):
        for cx in range(cols):
            reset_scene()
            bx0, bx1 = x_min + cx * cw, x_min + (cx + 1) * cw
            bz0, bz1 = z_min + cz * ch, z_min + (cz + 1) * ch
            def in_c(x, z):
                return bx0 <= x < bx1 and bz0 <= z < bz1

            sx, sz = 52, 54
            bm_t = bmesh.new()
            grid = []
            for iz in range(sz + 1):
                row = []
                z = bz0 + (iz / sz) * ch
                for ix in range(sx + 1):
                    x = bx0 + (ix / sx) * cw
                    y = get_y(x, z)
                    rd, rhw, rdy = near_road(x, z)
                    if rd < rhw + 20.0:
                        w = 1.0 - smoothstep(rhw + 2.0, rhw + 20.0, rd)
                        y = y * (1.0 - w) + (rdy - 0.42) * w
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
            def calc_col(x, z):
                alt = sample_dem(DEM, x, z)
                nrm = get_nrm(x, z)
                r, g, b = 0.95, 0.97, 1.00
                if alt < 1380.0:
                    vt = clamp((1380.0 - alt) / 420.0, 0.0, 0.85)
                    r, g, b = r * (1 - vt) + 0.42 * vt, g * (1 - vt) + 0.62 * vt, b * (1 - vt) + 0.36 * vt
                pd, pdiff, ptype = near_piste(x, z)
                if pd < 26.0:
                    bl = clamp(1.0 - pd / 26.0, 0.0, 1.0) * 0.65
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
            obj_t.data.materials.append(make_material(f"Mat_{tag}_T", (1.0, 1.0, 1.0, 1.0), 0.78, use_vcol=True))
            bpy.context.scene.collection.objects.link(obj_t)

            # Roads deck
            bm_dk = bmesh.new()
            pad = 60.0
            for r in clean_roads:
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
                    pl = pr = None
                    for i, (px, py, pz) in enumerate(spts):
                        dx, dz = (spts[i + 1][0] - px, spts[i + 1][2] - pz) if i < len(spts) - 1 else (px - spts[i - 1][0], pz - spts[i - 1][2])
                        L = math.hypot(dx, dz)
                        nx, nz = (-dz / L, dx / L) if L > 1e-4 else (0.0, 1.0)
                        vl = bm_dk.verts.new(to_blender(px + nx * hw, py, pz + nz * hw))
                        vr = bm_dk.verts.new(to_blender(px - nx * hw, py, pz - nz * hw))
                        if pl is not None:
                            try:
                                bm_dk.faces.new((pl, pr, vr, vl))
                            except ValueError:
                                pass
                        pl, pr = vl, vr
            bm_dk.normal_update()
            for f in bm_dk.faces:
                if f.normal.z < 0.0:
                    f.normal_flip()
            add_mesh_obj("Chunk_Roads_Deck", bm_dk, make_material("Mat_Road", (0.20, 0.22, 0.26, 1.0), 0.86))

            # Lifts
            bm_st, bm_wd, bm_cb, bm_pd, bm_rf = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
            for lf in region_lifts:
                perp, lyaw = lf["perp"], lf["line_yaw"]
                for lx, ly, lz in (lf["base"], lf["top"]):
                    if in_c(lx, lz):
                        add_box_bm(bm_wd, (lx, ly + 0.2, lz), (13.0, 2.0, 16.0), lyaw)
                        px, pz = lx + perp.x * 5.0, lz + perp.y * 5.0
                        add_box_bm(bm_pd, (px, get_y(px, pz) + 0.55, pz), (5.0, 0.3, 8.0), lyaw)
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

            # Optional Altiport runway (Courchevel!)
            if altiport and in_c(altiport[1], altiport[2]):
                rname, ax, az, ayaw = altiport
                ry = get_y(ax, az) + 1.8
                bm_rw = bmesh.new()
                add_box_bm(bm_rw, (ax, ry - 2.5, az), (24.0, 5.0, 200.0), ayaw)
                add_mesh_obj(f"{rname}_Deck", bm_rw, make_material(f"Mat_{rname}", (0.20, 0.22, 0.26, 1.0), 0.84))
                bm_rm = bmesh.new()
                for dz_off in range(-80, 81, 20):
                    add_box_bm(bm_rm, (ax + math.sin(-ayaw) * dz_off, ry + 0.06, az + math.cos(-ayaw) * dz_off), (1.1, 0.08, 9.5), ayaw)
                add_mesh_obj(f"{rname}_Lines", bm_rm, make_material(f"Mat_{rname}_L", (0.96, 0.97, 0.99, 1.0), 0.5, emission=(0.9, 0.92, 0.95, 1.0)))

            # Chalets & alpine forest
            bm_bw, bm_br, bm_tr, bm_fl, bm_cp = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
            seed = (20261515 + cx * 7919 + cz * 3571 + len(tag) * 997) & 0xFFFFFFFF
            def rand():
                nonlocal seed
                seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
                return seed / 4294967296.0

            for pl in OSM.get("places", []):
                px, pz = pl["x"], pl["z"]
                if not in_c(px, pz):
                    continue
                cnt = 14 if pl["kind"] in ("town", "village") else 4
                for _ in range(cnt):
                    ox, oz = px + (rand() - 0.5) * 320.0, pz + (rand() - 0.5) * 320.0
                    if altiport and math.hypot(ox - altiport[1], oz - altiport[2]) < 180.0:
                        continue
                    if near_road(ox, oz)[0] < 18.0:
                        continue
                    by = get_y(ox, oz)
                    bw, bd, bh = 11.0 + rand() * 10.0, 9.0 + rand() * 9.0, 7.5 + rand() * 8.0
                    add_box_bm(bm_bw, (ox, by + bh * 0.5 - 2.0, oz), (bw, bh + 4.0, bd))
                    bmesh.ops.create_cone(bm_br, cap_ends=True, segments=4, radius1=max(bw, bd) * 0.76, radius2=0.0, depth=bh * 0.5, matrix=Matrix.Translation(to_blender(ox, by + bh + bh * 0.22, oz)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z'))

            tc = 0
            for _ in range(420):
                if tc >= 80:
                    break
                x, z = bx0 + 80.0 + rand() * (cw - 160.0), bz0 + 80.0 + rand() * (ch - 160.0)
                alt = sample_dem(DEM, x, z)
                if alt > 2100.0 or alt < 750.0:
                    continue
                if near_piste(x, z)[0] < 28.0 or near_road(x, z)[0] < 22.0:
                    continue
                if altiport and math.hypot(x - altiport[1], z - altiport[2]) < 180.0:
                    continue
                s, y, rz = 1.1 + rand() * 1.1, get_y(x, z), rand() * math.pi * 2.0
                for bms, cy_o, r1, r2, h in [(bm_tr, 1.2, 0.45, 0.30, 2.8), (bm_fl, 4.2, 2.7, 0.15, 5.4), (bm_cp, 8.2, 1.4, 0.02, 3.0)]:
                    bmesh.ops.create_cone(bms, cap_ends=True, segments=5, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=Matrix.Translation(to_blender(x, y + cy_o * s, z)) @ Matrix.Rotation(rz, 4, 'Z'))
                tc += 1

            add_mesh_obj("Villages_OSM_Walls", bm_bw, make_material("Mat_W", (0.84, 0.78, 0.71, 1.0), 0.86))
            add_mesh_obj("Villages_OSM_Roofs", bm_br, make_material("Mat_R", (0.45, 0.29, 0.22, 1.0), 0.82))
            add_mesh_obj("Forest_Melezes_Trunks", bm_tr, make_material("Mat_T", (0.36, 0.23, 0.13, 1.0), 0.92))
            add_mesh_obj("Forest_Melezes_Foliage", bm_fl, make_material("Mat_F", (0.11, 0.34, 0.19, 1.0), 0.85))
            add_mesh_obj("Forest_Melezes_Caps", bm_cp, make_material("Mat_C", (0.94, 0.96, 0.99, 1.0), 0.80))

            fname = f"{tag}_{cx}_{cz}.glb"
            out_path = os.path.join(CHUNKS_DIR, fname)
            bpy.ops.export_scene.gltf(filepath=out_path, export_format='GLB', export_yup=True, export_apply=True, export_extras=False, export_lights=False, export_cameras=False)
            kb = os.path.getsize(out_path) / 1024.0
            total_kb += kb
            print(f"  [{tag} {cx},{cz}] {fname}: {kb:.0f} KB")
            chunks_meta.append({
                "id": f"{tag}_{cx}_{cz}", "zone": tag, "cx": cx, "cz": cz,
                "file": f"./assets/chunks/{fname}",
                "xMin": round(bx0, 1), "xMax": round(bx1, 1), "zMin": round(bz0, 1), "zMax": round(bz1, 1), "kb": round(kb, 1)
            })

    fw, fh = 64, 68
    fb_elev = []
    dw, dh, dvals = DEM["width"], DEM["height"], DEM["elevations"]
    for r in range(fh):
        sr = min(dh - 1, int(r * (dh - 1) / (fh - 1)))
        for c in range(fw):
            sc = min(dw - 1, int(c * (dw - 1) / (fw - 1)))
            fb_elev.append(int(round(dvals[sr * dw + sc])))

    fb_dem = {"xMin": round(x_min, 1), "xMax": round(x_max, 1), "zMin": round(z_min, 1), "zMax": round(z_max, 1), "w": fw, "h": fh, "elev": fb_elev}
    return chunks_meta, region_lifts, fb_dem, OSM, DEM, total_kb


def main():
    v3_lifts_spec = [
        ("TCD Sétaz",               [0xef4444, 0xf8fafc],           14),
        ("TCD8 Crêt de la Brive",   [0x0ea5e9, 0xfacc15],           14),
        ("Cime Caron",              [0xef4444, 0xfacc15, 0xf8fafc], 14),
        ("Funitel Péclet",          [0x2563eb, 0xf8fafc],           16),
        ("Funitel 3 Vallées",       [0xf97316, 0xfacc15],           16),
        ("Télécabine d'Orelle-Caron",[0x22c55e, 0xf8fafc],          14),
        ("Pointe de la Masse",      [0xa855f7, 0x38bdf8],           16),
        ("Saulire 1",               [0xef4444, 0xf8fafc],           16),
        ("Saulire 2",               [0xdc2626, 0xfacc15],           14),
        ("Tougnète 1",              [0x16a34a, 0xf8fafc],           14),
        ("Verdons",                 [0x0ea5e9, 0xf8fafc],           16),
        ("Vizelle",                 [0xf59e0b, 0xef4444],           16),
    ]
    q_lifts_spec = [
        ("Chalmettes",        [0xef4444, 0xfacc15, 0xf8fafc], 16),
        ("Gondrans",          [0x0ea5e9, 0xf8fafc],           14),
        ("TMX Serre Thibaud", [0x22c55e, 0xfacc15],           14),
        ("Rocher de l'Aigle", [0xdc2626, 0xf8fafc],           12),
        ("Chabrières V4",     [0xf97316, 0xfacc15],           16),
        ("Sainte-Marie V18",  [0x2563eb, 0xf8fafc],           14),
        ("Peyrol V16",        [0xa855f7, 0x38bdf8],           14),
    ]

    v3_chunks, v3_lifts, v3_fb, v3_osm, v3_dem, v3_kb = build_region("3v", 4, 4, v3_lifts_spec, altiport=("Altiport_Courchevel", 12239.0, 63901.0, 0.55))
    q_chunks,  q_lifts,  q_fb,  q_osm,  q_dem,  q_kb  = build_region("queyras", 3, 4, q_lifts_spec, altiport=None)

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    keep_chunks = [c for c in manifest["chunks"] if not str(c.get("id", "")).startswith(("3v_", "queyras_"))]
    manifest["resort"] = "Grand Domaine Alpin 1:1 · 3 Vallées · Oisans · Écrins · Queyras · Serre-Ponçon · Nice/Mer (114 Chunks)"
    manifest["chunks"] = keep_chunks + v3_chunks + q_chunks
    manifest["xMin"] = min(manifest["xMin"], v3_fb["xMin"], q_fb["xMin"])
    manifest["xMax"] = max(manifest["xMax"], v3_fb["xMax"], q_fb["xMax"])
    manifest["zMin"] = min(manifest["zMin"], v3_fb["zMin"], q_fb["zMin"])
    manifest["zMax"] = max(manifest["zMax"], v3_fb["zMax"], q_fb["zMax"])
    manifest["v3FallbackDem"] = v3_fb
    manifest["queyrasFallbackDem"] = q_fb

    existing_ids = {lf["id"] for lf in manifest.get("lifts", [])}
    for lf in v3_lifts + q_lifts:
        if lf["meta"]["id"] not in existing_ids:
            manifest["lifts"].append(lf["meta"])
            existing_ids.add(lf["meta"]["id"])

    # Add 9 new Spawns (indices 29..37): 5 in 3 Vallees + 4 in Queyras/Montgenevre/Vars!
    base_spawns = manifest["spawns"][:29]
    new_spawns = [
        {"name": "Valloire · Galibier-Thabor (1405 m)", "x": -4106.0, "z": 38118.0,  "yaw": 0.45,  "mode": "foot"},
        {"name": "Val Thorens · 2300 m (Cime Caron)",   "x": 7896.0,  "z": 52899.0,  "yaw": -0.60, "mode": "ski"},
        {"name": "Les Menuires · La Masse (1735 m)",    "x": 4343.0,  "z": 55788.0,  "yaw": 0.85,  "mode": "foot"},
        {"name": "Méribel · Chaudanne (1453 m)",        "x": 6712.0,  "z": 63790.0,  "yaw": 1.35,  "mode": "foot"},
        {"name": "Courchevel 1850 & ✈️ Altiport",       "x": 12215.0, "z": 63960.0,  "yaw": 0.55,  "mode": "foot"},
        {"name": "Montgenèvre · Frontière (1860 m)",    "x": 19345.0, "z": 12113.0,  "yaw": -1.45, "mode": "foot"},
        {"name": "Col d'Izoard · Casse Déserte (2360m)","x": 20135.0, "z": -222.0,   "yaw": 3.05,  "mode": "foot"},
        {"name": "Saint-Véran · Queyras (2042 m)",      "x": 30636.0, "z": -13558.0, "yaw": -1.80, "mode": "foot"},
        {"name": "Vars · Les Claux & KL (1930 m)",      "x": 16581.0, "z": -28228.0, "yaw": -0.75, "mode": "ski"},
    ]
    manifest["spawns"] = base_spawns + new_spawns

    # Add 6th Daher TBM 960 Plane on iconic Altiport de Courchevel!
    base_planes = [p for p in manifest.get("planes", []) if "Courchevel" not in p.get("name", "")]
    cv_y = round(sample_dem(v3_dem, 12239.0, 63901.0) - ALT_BASE + 1.85, 2)
    base_planes.append({"name": "TBM 960 · Altiport Courchevel", "x": 12239.0, "y": cv_y, "z": 63901.0, "yaw": 0.55, "color": 0xec4899})
    manifest["planes"] = base_planes

    # Add snowmobiles in Val Thorens, Courchevel, Montgenevre & Vars
    base_motos = manifest.get("snowmobiles", [])[:16]
    base_motos.extend([
        {"x": 7910.0,  "y": round(sample_dem(v3_dem, 7910.0, 52905.0) - ALT_BASE, 1),   "z": 52905.0,  "yaw": -0.60, "color": 0xef4444},
        {"x": 12175.0, "y": round(sample_dem(v3_dem, 12175.0, 65905.0) - ALT_BASE, 1),  "z": 65905.0,  "yaw": 0.55,  "color": 0xfacc15},
        {"x": 19360.0, "y": round(sample_dem(q_dem, 19360.0, 12118.0) - ALT_BASE, 1),   "z": 12118.0,  "yaw": -1.45, "color": 0x22c55e},
        {"x": 16595.0, "y": round(sample_dem(q_dem, 16595.0, -28220.0) - ALT_BASE, 1),  "z": -28220.0, "yaw": -0.75, "color": 0x38bdf8},
    ])
    manifest["snowmobiles"] = base_motos

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(",", ":"))

    # Merge into Phone GPS Map (assets/psv-map.json)
    with open(MAP_JSON_PATH, "r", encoding="utf-8") as f:
        pmap = json.load(f)

    pmap["v3"] = {"xMin": v3_fb["xMin"], "xMax": v3_fb["xMax"], "zMin": v3_fb["zMin"], "zMax": v3_fb["zMax"], "gw": v3_fb["w"], "gh": v3_fb["h"], "elev": v3_fb["elev"]}
    pmap["queyras"] = {"xMin": q_fb["xMin"], "xMax": q_fb["xMax"], "zMin": q_fb["zMin"], "zMax": q_fb["zMax"], "gw": q_fb["w"], "gh": q_fb["h"], "elev": q_fb["elev"]}
    pmap["xMax"] = max(pmap["xMax"], v3_fb["xMax"], q_fb["xMax"])
    pmap["zMax"] = max(pmap["zMax"], v3_fb["zMax"], q_fb["zMax"])

    pmap["roads"] = [r for r in pmap["roads"] if not r.get("v")]
    for osm_src in (v3_osm, q_osm):
        for r in osm_src.get("roads", []):
            if r.get("kind") not in ("trunk", "primary", "secondary"):
                continue
            pts = r["pts"]
            if len(pts) < 2:
                continue
            sp = [[round(pts[0][0]), round(pts[0][1])]]
            for p in pts[1:-1]:
                if math.hypot(p[0] - sp[-1][0], p[1] - sp[-1][1]) >= 140.0:
                    sp.append([round(p[0]), round(p[1])])
            sp.append([round(pts[-1][0]), round(pts[-1][1])])
            pmap["roads"].append({"k": 1, "v": 1, "p": sp})

    pmap["pistes"] = [p for p in pmap["pistes"] if not p.get("v")]
    for osm_src in (v3_osm, q_osm):
        for idx, p in enumerate(osm_src.get("pistes", [])):
            if len(osm_src.get("pistes", [])) > 1500 and (idx % 2 == 1):
                continue  # Keep compact GPS file size while showing full 3V piste network!
            pts = p["pts"]
            if len(pts) < 2:
                continue
            sp = [[round(pts[0][0]), round(pts[0][1])]]
            for pt in pts[1:-1]:
                if math.hypot(pt[0] - sp[-1][0], pt[1] - sp[-1][1]) >= 95.0:
                    sp.append([round(pt[0]), round(pt[1])])
            sp.append([round(pts[-1][0]), round(pts[-1][1])])
            pmap["pistes"].append({"n": p.get("name", "Piste"), "t": p.get("type", "downhill"), "d": p.get("difficulty", "easy"), "v": 1, "p": sp})

    pmap["landmarks"] = [l for l in pmap["landmarks"] if not l.get("v")]
    pmap["landmarks"].extend([
        {"n": "Valloire 1405m",       "x": -4106, "z": 38118,  "k": "town",   "v": 1},
        {"n": "Val Thorens 2300m",    "x": 7896,  "z": 52899,  "k": "moto",   "v": 1},
        {"n": "Les Menuires 1850",    "x": 4343,  "z": 55788,  "k": "moto",   "v": 1},
        {"n": "Méribel 1450m",        "x": 6712,  "z": 63790,  "k": "moto",   "v": 1},
        {"n": "Courchevel ✈️ 1850",   "x": 12215, "z": 63960,  "k": "moto",   "v": 1},
        {"n": "Montgenèvre 1860m",    "x": 19345, "z": 12113,  "k": "moto",   "v": 1},
        {"n": "Col d'Izoard 2360m",   "x": 20135, "z": -222,   "k": "summit", "v": 1},
        {"n": "Saint-Véran 2042m",    "x": 30636, "z": -13558, "k": "town",   "v": 1},
        {"n": "Vars · KL 1930m",      "x": 16581, "z": -28228, "k": "moto",   "v": 1},
    ])

    with open(MAP_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(pmap, f, ensure_ascii=False, separators=(",", ":"))

    print(f"\n[DONE] Built 16 3V chunks ({v3_kb/1024:.2f} MB) + 12 Queyras chunks ({q_kb/1024:.2f} MB)")
    print(f"       Total chunks: {len(manifest['chunks'])} | Lifts: {len(manifest['lifts'])} | Spawns: {len(manifest['spawns'])} | Planes: {len(manifest['planes'])}")
    print(f"       manifest: {os.path.getsize(MANIFEST_PATH)/1024:.1f} KB | psv-map.json: {os.path.getsize(MAP_JSON_PATH)/1024:.1f} KB")


if __name__ == "__main__":
    main()
