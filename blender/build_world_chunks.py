"""
Pentu — 1:1 Open-World CHUNKED Builder for Blender (5.x)
Full 19.9 km x 22.7 km Dual-Valley Alpine World:
  - Puy-Saint-Vincent (1400/1600/1800/Snowpark/La Pendine 2749m/Eglise PSV)
  - Vallouise + Pelvoux-Vallouise (1250 -> 2300m)
  - L'Argentiere + N94 + Briancon + Serre Chevalier Vallee (Chantemerle, Villeneuve, Le Monetier-les-Bains)

Exports:
  - 16 seamless 3D chunks: assets/chunks/chunk_{cx}_{cz}.glb  (4x4 grid, ~5.0 x 5.7 km each)
  - assets/world-manifest.json  (spawns, 23 playable lifts, chunks index, fallback DEM, church, weapons, heli)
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
MANIFEST_OUT = os.path.join(REPO_ROOT, "assets", "world-manifest.json")

os.makedirs(CHUNKS_DIR, exist_ok=True)

with open(os.path.join(DATA_DIR, "world_dem.json"), "r", encoding="utf-8") as f:
    DEM = json.load(f)
with open(os.path.join(DATA_DIR, "world_osm.json"), "r", encoding="utf-8") as f:
    OSM = json.load(f)

ALT_BASE = 1050.0  # Keep identical world Y offset so all PSV/Church/Helipad coordinates stay 100% exact!
X_MIN, X_MAX = DEM["xMin"], DEM["xMax"]
Z_MIN, Z_MAX = DEM["zMin"], DEM["zMax"]
DEM_W, DEM_H = DEM["width"], DEM["height"]
DEM_VALS = DEM["elevations"]

CHUNK_COLS = 5
CHUNK_ROWS = 10
CHUNK_W = (X_MAX - X_MIN) / CHUNK_COLS
CHUNK_H = (Z_MAX - Z_MIN) / CHUNK_ROWS

LAKE_Z_MAX = -27400.0
LAKE_ALT_MIN = 772.0
LAKE_ALT_MAX = 783.5
LAKE_WATER_Y = 780.0 - ALT_BASE  # -270.0 m world Y (exact 780m IGN level!)


def is_lake_serre_poncon(x, z, alt=None):
    if z > LAKE_Z_MAX:
        return False
    if alt is None:
        alt = sample_ign_alt(x, z)
    return LAKE_ALT_MIN <= alt <= LAKE_ALT_MAX


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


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
    e = 6.0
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
# GLOBAL SPATIAL HASHES (EXACT 1:1 PISTES & ROADS)
# ============================================================
HASH_CELL = 55.0
piste_buckets = {}
road_buckets = {}

DRIVABLE_ROAD_KINDS = {"trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}
ROAD_WIDTH_BY_KIND = {
    "trunk": 11.2,
    "primary": 10.4,
    "secondary": 9.4,
    "tertiary": 8.4,
    "unclassified": 7.0,
    "residential": 6.2,
}
ROAD_PRIORITY_Y = {
    "trunk": 0.05,
    "primary": 0.04,
    "secondary": 0.03,
    "tertiary": 0.02,
    "unclassified": 0.01,
    "residential": 0.00,
}

print("[Prep] Indexing 529 pistes & 2258 real OSM roads ...")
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


def build_clean_road_polylines():
    margin = 40.0
    cleaned = []
    for r in OSM.get("roads", []):
        kind = r.get("kind", "unclassified")
        if kind not in DRIVABLE_ROAD_KINDS:
            continue
        pts = r["pts"]
        if len(pts) < 2:
            continue

        # Split strictly inside bounds (zero cross-map bridges!)
        sub_chains = []
        cur = []
        for px, pz in pts:
            if X_MIN + margin < px < X_MAX - margin and Z_MIN + margin < pz < Z_MAX - margin:
                if not cur or math.hypot(px - cur[-1][0], pz - cur[-1][1]) > 1.0:
                    cur.append((px, pz))
            else:
                if len(cur) >= 2:
                    sub_chains.append(cur)
                cur = []
        if len(cur) >= 2:
            sub_chains.append(cur)

        hw = ROAD_WIDTH_BY_KIND.get(kind, 6.4) * 0.5
        y_prio = ROAD_PRIORITY_Y.get(kind, 0.0)
        step_m = 11.0 if kind in ("trunk", "primary", "secondary", "tertiary") else 14.0

        for chain in sub_chains:
            dense = []
            for i in range(len(chain) - 1):
                ax, az = chain[i]
                bx, bz = chain[i + 1]
                seg_len = math.hypot(bx - ax, bz - az)
                steps = max(1, int(math.ceil(seg_len / step_m)))
                for s in range(steps):
                    t = s / steps
                    dense.append((ax + (bx - ax) * t, az + (bz - az) * t))
            dense.append(chain[-1])
            if len(dense) < 2:
                continue

            # Keep EXACT 1:1 OSM XY road geometry; smooth only vertical deck elevation!
            # Elevate bridges crossing Lac de Serre-Poncon (e.g. Pont de Savines N94!) cleanly above water!
            ys = []
            for px, pz in dense:
                alt_p = sample_ign_alt(px, pz)
                wy = get_world_y(px, pz) + 0.36 + y_prio
                if is_lake_serre_poncon(px, pz, alt_p):
                    wy = max(wy, LAKE_WATER_Y + 4.2)
                ys.append(wy)
            for _ in range(4):
                if len(ys) >= 3:
                    nys = [ys[0]]
                    for i in range(1, len(ys) - 1):
                        nys.append(ys[i - 1] * 0.25 + ys[i] * 0.50 + ys[i + 1] * 0.25)
                    nys.append(ys[-1])
                    ys = nys

            xs = [p[0] for p in dense]
            zs = [p[1] for p in dense]
            cleaned.append({
                "kind": kind,
                "hw": hw,
                "xMin": min(xs), "xMax": max(xs),
                "zMin": min(zs), "zMax": max(zs),
                "pts": [(dense[i][0], ys[i], dense[i][1]) for i in range(len(dense))]
            })
    return cleaned


CLEAN_ROADS = build_clean_road_polylines()
for r in CLEAN_ROADS:
    pts = r["pts"]
    hw = r["hw"]
    kind = r["kind"]
    pad = hw + 24.0
    for i in range(len(pts) - 1):
        ax, ay, az = pts[i]
        bx, by, bz = pts[i + 1]
        seg = (ax, ay, az, bx, by, bz, hw, kind)
        for cx in range(int(math.floor((min(ax, bx) - pad) / HASH_CELL)), int(math.floor((max(ax, bx) + pad) / HASH_CELL)) + 1):
            for cz in range(int(math.floor((min(az, bz) - pad) / HASH_CELL)), int(math.floor((max(az, bz) + pad) / HASH_CELL)) + 1):
                road_buckets.setdefault((cx, cz), []).append(seg)
print(f"      Prepared {len(CLEAN_ROADS)} exact 1:1 drivable road chains")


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
            best_d2, best_hw, best_y = d2, hw, ay + (by - ay) * t
    return math.sqrt(best_d2), best_hw, best_y


# ============================================================
# GLOBAL LIFTS, KICKERS, RAILS & CLEAR ZONES METADATA
# ============================================================
MAJOR_LIFTS_SPEC = [
    # Puy-Saint-Vincent (7)
    ("Les Prés",        (0.96, 0.36, 0.12, 1.0), [0xef4444, 0xf97316, 0xfacc15], 16),
    ("Crête des Bans",  (0.06, 0.56, 0.90, 1.0), [0x38bdf8, 0x0ea5e9, 0x22c55e], 16),
    ("Pendine",         (0.86, 0.15, 0.15, 1.0), [0xef4444, 0xfacc15, 0xf97316], 14),
    ("Bergerie",        (0.14, 0.72, 0.38, 1.0), [0x22c55e, 0x38bdf8, 0xfacc15], 12),
    ("Escapade",        (0.95, 0.62, 0.08, 1.0), [0xf97316, 0xfacc15],           10),
    ("Rocher Noir",     (0.58, 0.25, 0.88, 1.0), [0xa855f7, 0x38bdf8],           10),
    ("TSF Lauzes",      (0.10, 0.68, 0.78, 1.0), [0x06b6d4, 0xfacc15],           10),
    # Pelvoux-Vallouise (3)
    ("Préron",          (0.08, 0.48, 0.88, 1.0), [0x2563eb, 0x38bdf8, 0xf8fafc], 14),
    ("Crête",           (0.92, 0.24, 0.24, 1.0), [0xdc2626, 0xfacc15, 0xf8fafc], 12),
    ("Ajourdines",      (0.14, 0.72, 0.44, 1.0), [0x16a34a, 0x38bdf8],           10),
    # Serre Chevalier Vallee — Briancon, Chantemerle, Villeneuve, Le Monetier (13!)
    ("Prorel 1",        (0.88, 0.16, 0.16, 1.0), [0xef4444, 0xf8fafc],           14),
    ("Prorel 2",        (0.88, 0.16, 0.16, 1.0), [0xef4444, 0xfacc15],           16),
    ("Rocher Blanc",    (0.18, 0.52, 0.90, 1.0), [0x38bdf8, 0xf8fafc],           10),
    ("TCD10 Ratier",    (0.95, 0.45, 0.10, 1.0), [0xf97316, 0xf8fafc],           16),
    ("Serre Chevalier", (0.85, 0.12, 0.22, 1.0), [0xdc2626, 0xf8fafc],           14),
    ("Combes",          (0.14, 0.68, 0.36, 1.0), [0x22c55e, 0x38bdf8],           12),
    ("TCD4 Aravet",     (0.08, 0.56, 0.88, 1.0), [0x0ea5e9, 0xfacc15],           16),
    ("TCD10 Pontillas", (0.58, 0.26, 0.86, 1.0), [0xa855f7, 0xf8fafc],           18),
    ("Casse du Bœuf",   (0.92, 0.55, 0.10, 1.0), [0xf59e0b, 0xef4444],           14),
    ("Vallons",         (0.10, 0.66, 0.76, 1.0), [0x06b6d4, 0xf8fafc],           14),
    ("Bachas",          (0.16, 0.48, 0.88, 1.0), [0x2563eb, 0xfacc15],           16),
    ("Yret",            (0.88, 0.14, 0.14, 1.0), [0xef4444, 0xfacc15, 0xf8fafc], 14),
    ("Eychauda",        (0.14, 0.72, 0.42, 1.0), [0x22c55e, 0xf8fafc],           12),
    # La Grave - La Meije (Iconic colorful freeride cable car + Le Chazelet!)
    ("Glaciers de La Meije I", (0.95, 0.22, 0.18, 1.0), [0xef4444, 0x38bdf8, 0xfacc15, 0x22c55e], 16),
    ("Signal",                 (0.12, 0.54, 0.88, 1.0), [0x0ea5e9, 0xf8fafc],                     12),
    # Risoul / La Foret Blanche, Les Orres & Reallon (overlooking Lac de Serre-Poncon!)
    ("Mélézet R4",             (0.92, 0.42, 0.10, 1.0), [0xf97316, 0xfacc15, 0xf8fafc],           14),
    ("Platte de la Nonne R5",  (0.10, 0.56, 0.88, 1.0), [0x38bdf8, 0x2563eb],                     14),
    ("Prélongis",              (0.88, 0.18, 0.22, 1.0), [0xef4444, 0xf8fafc],                     14),
    ("Pousterle",              (0.14, 0.70, 0.40, 1.0), [0x22c55e, 0xfacc15],                     12),
    ("Chabrières",             (0.55, 0.24, 0.86, 1.0), [0xa855f7, 0x38bdf8],                     12),
]

osm_lifts_by_name = {lf["name"]: lf for lf in OSM["lifts"]}
GLOBAL_LIFTS = []
for name, roof_col, palette, cab_count in MAJOR_LIFTS_SPEC:
    lf = osm_lifts_by_name.get(name)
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

    center_nodes = [[bx, by + 4.8, bz]]
    total_2d = math.hypot(sx - bx, sz - bz)
    n_pylons = max(3, int(total_2d / 185.0))
    pylons = []
    for k in range(1, n_pylons):
        frac = k / n_pylons
        px = bx + (sx - bx) * frac
        pz = bz + (sz - bz) * frac
        py = get_world_y(px, pz)
        top_y = py + 14.5
        pylons.append((px, py, pz, top_y))
        center_nodes.append([px, top_y, pz])
    center_nodes.append([sx, sy + 4.8, sz])

    off = 3.0
    up_nodes = [[round(n[0] + perp.x * off, 1), round(n[1], 1), round(n[2] + perp.y * off, 1)] for n in center_nodes]
    dn_nodes = [[round(n[0] - perp.x * off, 1), round(n[1], 1), round(n[2] - perp.y * off, 1)] for n in reversed(center_nodes)]
    ex_sx, ex_sz = sx + perp.x * 11.0, sz + perp.y * 11.0
    ex_bx, ex_bz = bx + perp.x * 11.0, bz + perp.y * 11.0

    GLOBAL_LIFTS.append({
        "name": name, "roof_col": roof_col, "line_dir": line_dir, "perp": perp, "line_yaw": line_yaw,
        "base": (bx, by, bz), "top": (sx, sy, sz), "pylons": pylons,
        "meta": {
            "id": f"Lift_{name}",
            "name": f"Œufs {name} ({alt_b}m → {alt_s}m)",
            "baseStation": [round(bx + perp.x * 5.0, 1), round(by + 0.5, 1), round(bz + perp.y * 5.0, 1)],
            "summitStation": [round(sx + perp.x * 5.0, 1), round(sy + 0.5, 1), round(sz + perp.y * 5.0, 1)],
            "exitSummitPos": [round(ex_sx, 1), round(get_world_y(ex_sx, ex_sz), 1), round(ex_sz, 1)],
            "exitBasePos": [round(ex_bx, 1), round(get_world_y(ex_bx, ex_bz), 1), round(ex_bz, 1)],
            "upNodes": up_nodes, "downNodes": dn_nodes,
            "palette": palette, "cabinCount": cab_count
        }
    })
print(f"      Prepared {len(GLOBAL_LIFTS)} real playable lifts across PSV, Pelvoux & Serre Chevalier!")

KICKER_SPOTS = [
    ("Kicker_01_SnowparkS",     -1265.0, -1615.0, 18.0, 22.0, 4.6, (0.22, 0.74, 0.97, 1.0)),
    ("Kicker_02_SnowparkM",     -1165.0, -1555.0, 20.0, 26.0, 6.2, (0.98, 0.45, 0.09, 1.0)),
    ("Kicker_03_SnowparkL",     -1055.0, -1485.0, 24.0, 34.0, 9.8, (0.94, 0.27, 0.27, 1.0)),
    ("Kicker_04_Pendine",       -1575.0, -1915.0, 22.0, 30.0, 8.2, (0.94, 0.27, 0.27, 1.0)),
    ("Kicker_05_CreteBans",      -315.0, -1825.0, 22.0, 30.0, 8.5, (0.94, 0.27, 0.27, 1.0)),
    ("Kicker_06_Bergerie",        -18.0, -1005.0, 18.0, 24.0, 5.8, (0.98, 0.45, 0.09, 1.0)),
    ("Kicker_07_Retour1400",     1060.0,   195.0, 20.0, 26.0, 6.4, (0.22, 0.74, 0.97, 1.0)),
    ("Kicker_08_PelvouxCrete",  -1250.0,  4210.0, 22.0, 28.0, 7.6, (0.94, 0.27, 0.27, 1.0)),
    ("Kicker_09_PelvouxPreron",  -260.0,  4590.0, 18.0, 24.0, 5.8, (0.22, 0.74, 0.97, 1.0)),
    ("Kicker_10_SerreChePark",   6420.0, 11750.0, 24.0, 32.0, 9.0, (0.98, 0.45, 0.09, 1.0)),
    ("Kicker_11_MonetierYret",   1320.0, 13480.0, 22.0, 28.0, 8.0, (0.94, 0.27, 0.27, 1.0)),
]

RAIL_SPOTS = [
    ("Rail_Snowpark_1", -1215.0, -1580.0, 42.0, True),
    ("Rail_Snowpark_2", -1110.0, -1520.0, 48.0, False),
    ("Rail_Crete_1",     -275.0, -1715.0, 45.0, False),
    ("Rail_1800_Box",     185.0,  -445.0, 38.0, True),
    ("Rail_SerreChe_1",  6460.0, 11840.0, 44.0, True),
]
RAILS_META = []
for rname, rx, rz, rlen, is_box in RAIL_SPOTS:
    d = get_downhill_dir_xz(rx, rz)
    x0, z0 = rx, rz
    x1, z1 = rx + d.x * rlen, rz + d.y * rlen
    y0 = get_world_y(x0, z0) + (0.85 if is_box else 1.2)
    y1 = get_world_y(x1, z1) + (0.85 if is_box else 1.2)
    RAILS_META.append({
        "name": rname, "p0": [round(x0, 1), round(y0, 1), round(z0, 1)], "p1": [round(x1, 1), round(y1, 1), round(z1, 1)],
        "width": 1.6 if is_box else 0.35, "isBox": is_box
    })

CLEAR_ZONES = [
    (132.0, -482.0, 28.0),    # Station 1800 Motos Pad
    (162.0, -485.0, 36.0),    # Station 1800 Helipads (x2!)
    (638.0, 2710.0, 32.0),    # Vallouise Village Plaza
    (1387.0, 508.0, 28.0),    # PSV 1400 Les Pres Lift
    (1352.0, 548.0, 28.0),    # Eglise PSV (Enterable!)
    (1432.0, 559.0, 24.0),    # PSV 1400 Road Bike Pad
    (446.0, -320.0, 24.0),    # Station 1600
    (492.0, 4782.0, 34.0),    # Pelvoux-Vallouise Front de Neige
    (544.0, 4802.0, 26.0),    # Pelvoux-Vallouise Road Bikes
    (11844.0, 8310.0, 34.0),  # Briancon Prorel 1
    (8480.0, 12328.0, 34.0),  # Chantemerle Ratier
    (6651.0, 13448.0, 34.0),  # Villeneuve Aravet
    (2298.0, 16565.0, 34.0),  # Le Monetier Bachas
    (-5913.0, 23697.0, 38.0), # Col du Lautaret (2058m)
    (-5672.0, 26917.0, 36.0), # Col du Galibier (2642m)
    (-13950.0, 24720.0, 38.0),# La Grave - Telepherique La Meije
    (715.0, 2760.0, 85.0),    # Vallouise Altiport Runway
    (12120.0, 8150.0, 85.0),  # Briancon Altiport Runway
    (520.0, -29820.0, 95.0),  # Embrun - Lac de Serre-Poncon Altiport Runway
    (-5890.0, -32780.0, 42.0),# Savines-le-Lac Waterfront Spawn
    (12081.0, -22115.0, 38.0),# Risoul 1850
    (5922.0, -36229.0, 38.0), # Les Orres 1650
]


# ============================================================
# BLENDER HELPERS
# ============================================================
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    return scene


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


def add_box_bm(bm_t, center_g, size_g, yaw=0.0, rx=0.0):
    sx, sy, sz = size_g
    mx = Matrix.Translation(to_blender(*center_g))
    if yaw:
        mx = mx @ Matrix.Rotation(yaw, 4, 'Z')
    if rx:
        mx = mx @ Matrix.Rotation(rx, 4, 'X')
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


# ============================================================
# PER-CHUNK BUILDER (SEAMLESS TERRAIN + EXACT ROADS + PROPS)
# ============================================================
def build_chunk(cx, cz, global_obstacles):
    reset_scene()
    bx0 = X_MIN + cx * CHUNK_W
    bx1 = bx0 + CHUNK_W
    bz0 = Z_MIN + cz * CHUNK_H
    bz1 = bz0 + CHUNK_H

    # 1) SEAMLESS TERRAIN MESH (62 x 64 quads per chunk — exact shared vertices along chunk borders!)
    seg_x, seg_z = 62, 64
    bm_t = bmesh.new()
    bm_water = bmesh.new()
    grid = []
    lake_mask = []
    for iz in range(seg_z + 1):
        row = []
        lrow = []
        z = bz0 + (iz / seg_z) * CHUNK_H
        for ix in range(seg_x + 1):
            x = bx0 + (ix / seg_x) * CHUNK_W
            alt_v = sample_ign_alt(x, z)
            in_lake = is_lake_serre_poncon(x, z, alt_v)
            lrow.append(in_lake)
            y = (LAKE_WATER_Y - 0.35) if in_lake else (alt_v - ALT_BASE)
            rdist, rhw, rdeck_y = nearest_road_info(x, z)
            if (not in_lake) and rdist < rhw + 20.0:
                w = 1.0 - smoothstep(rhw + 2.0, rhw + 20.0, rdist)
                y = y * (1.0 - w) + (rdeck_y - 0.42) * w
            cdist = math.hypot(x - 1352.0, z - 548.0)
            if cdist < 28.0:
                cw = 1.0 - smoothstep(12.0, 28.0, cdist)
                y = y * (1.0 - cw) + (get_world_y(1352.0, 548.0) + 0.10) * cw
            row.append(bm_t.verts.new(to_blender(x, y, z)))
        grid.append(row)
        lake_mask.append(lrow)

    for iz in range(seg_z):
        for ix in range(seg_x):
            bm_t.faces.new((grid[iz][ix], grid[iz + 1][ix], grid[iz + 1][ix + 1], grid[iz][ix + 1]))
            if lake_mask[iz][ix] or lake_mask[iz + 1][ix] or lake_mask[iz + 1][ix + 1] or lake_mask[iz][ix + 1]:
                x0 = bx0 + (ix / seg_x) * CHUNK_W
                x1 = bx0 + ((ix + 1) / seg_x) * CHUNK_W
                z0 = bz0 + (iz / seg_z) * CHUNK_H
                z1 = bz0 + ((iz + 1) / seg_z) * CHUNK_H
                wy = LAKE_WATER_Y + 0.15
                v0 = bm_water.verts.new(to_blender(x0, wy, z0))
                v1 = bm_water.verts.new(to_blender(x0, wy, z1))
                v2 = bm_water.verts.new(to_blender(x1, wy, z1))
                v3 = bm_water.verts.new(to_blender(x1, wy, z0))
                bm_water.faces.new((v0, v1, v2, v3))

    bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
    mesh_t = bpy.data.meshes.new("Chunk_Terrain")
    bm_t.to_mesh(mesh_t)
    bm_t.free()
    mesh_t.polygons.foreach_set("use_smooth", [True] * len(mesh_t.polygons))

    vcol = mesh_t.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')
    piste_tints = {
        "novice":       (0.84, 0.97, 0.88),
        "easy":         (0.83, 0.92, 1.00),
        "intermediate": (0.98, 0.90, 0.90),
        "advanced":     (0.85, 0.88, 0.94),
        "freeride":     (0.90, 0.93, 0.98),
    }

    def calc_color(x, z):
        alt = sample_ign_alt(x, z)
        if is_lake_serre_poncon(x, z, alt):
            return (0.04, 0.44, 0.68, 1.0)
        if z < LAKE_Z_MAX and alt < 794.0:
            # Golden lakeside beaches & pebbles around Lac de Serre-Poncon!
            return (0.78, 0.73, 0.58, 1.0)
        nrm = get_world_normal(x, z)
        r, g, b = 0.95, 0.97, 1.00
        if alt < 1380.0:
            vt = clamp((1380.0 - alt) / 360.0, 0.0, 0.85)
            r = r * (1 - vt) + 0.42 * vt
            g = g * (1 - vt) + 0.62 * vt
            b = b * (1 - vt) + 0.36 * vt
        pdist, pdiff, ptype = nearest_piste_info(x, z)
        rdist, _, _ = nearest_road_info(x, z)
        if rdist < 14.0:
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

    v_colors = [calc_color(v.co.x, -v.co.y) for v in mesh_t.vertices]
    for poly in mesh_t.polygons:
        for loop_idx in poly.loop_indices:
            vcol.data[loop_idx].color = v_colors[mesh_t.loops[loop_idx].vertex_index]

    mat_terrain = make_material("Mat_Terrain", (1.0, 1.0, 1.0, 1.0), roughness=0.78, use_vcol=True)
    obj_t = bpy.data.objects.new("Chunk_Terrain", mesh_t)
    obj_t.data.materials.append(mat_terrain)
    bpy.context.scene.collection.objects.link(obj_t)

    if len(bm_water.faces) > 0:
        bmesh.ops.recalc_face_normals(bm_water, faces=bm_water.faces)
        mat_water = make_material("Mat_SerrePoncon_Water", (0.04, 0.54, 0.80, 1.0), roughness=0.07, metallic=0.28)
        add_mesh_obj("Chunk_Lake_Water", bm_water, mat_water, smooth=True)
    else:
        bm_water.free()

    # 2) EXACT 1:1 FLAT-DECK ROADS + EMBANKMENTS + LANE LINES IN THIS CHUNK
    mat_asphalt = make_material("Mat_Alpine_Road", (0.20, 0.22, 0.26, 1.0), roughness=0.86)
    mat_embank  = make_material("Mat_Road_Embankment", (0.38, 0.37, 0.36, 1.0), roughness=0.95)
    mat_lines   = make_material("Mat_Road_Lines", (0.95, 0.96, 0.98, 1.0), roughness=0.55)
    bm_deck, bm_emb, bm_line = bmesh.new(), bmesh.new(), bmesh.new()

    pad_r = 45.0
    for r in CLEAN_ROADS:
        if r["xMax"] < bx0 - pad_r or r["xMin"] > bx1 + pad_r or r["zMax"] < bz0 - pad_r or r["zMin"] > bz1 + pad_r:
            continue
        pts = r["pts"]
        hw = r["hw"]
        kind = r["kind"]

        # Extract contiguous sub-chains touching this chunk (+pad_r overlap for zero-gap seams!)
        sub_list = []
        cur = []
        for p in pts:
            if bx0 - pad_r <= p[0] <= bx1 + pad_r and bz0 - pad_r <= p[2] <= bz1 + pad_r:
                cur.append(p)
            else:
                if len(cur) >= 2:
                    sub_list.append(cur)
                cur = []
        if len(cur) >= 2:
            sub_list.append(cur)

        for spts in sub_list:
            seg_normals = []
            for i in range(len(spts) - 1):
                dx = spts[i + 1][0] - spts[i][0]
                dz = spts[i + 1][2] - spts[i][2]
                L = math.hypot(dx, dz)
                seg_normals.append((-dz / L, dx / L) if L > 1e-4 else (0.0, 1.0))

            prev_l = prev_r = prev_el = prev_er = prev_ol = prev_or = prev_cl = prev_cr = None
            dash_acc = 0.0
            for i, (px, py, pz) in enumerate(spts):
                if i == 0:
                    nx, nz, miter = seg_normals[0][0], seg_normals[0][1], 1.0
                elif i == len(spts) - 1:
                    nx, nz, miter = seg_normals[-1][0], seg_normals[-1][1], 1.0
                else:
                    n0x, n0z = seg_normals[i - 1]
                    n1x, n1z = seg_normals[i]
                    bx, bz = n0x + n1x, n0z + n1z
                    bl = math.hypot(bx, bz)
                    if bl < 1e-3:
                        nx, nz, miter = n1x, n1z, 1.0
                    else:
                        nx, nz = bx / bl, bz / bl
                        miter = min(1.35, 1.0 / max(0.45, nx * n1x + nz * n1z))

                eff_hw = hw * miter
                lx, lz = px + nx * eff_hw, pz + nz * eff_hw
                rx, rz = px - nx * eff_hw, pz - nz * eff_hw

                vl = bm_deck.verts.new(to_blender(lx, py, lz))
                vr = bm_deck.verts.new(to_blender(rx, py, rz))
                if prev_l is not None:
                    try:
                        bm_deck.faces.new((prev_l, prev_r, vr, vl))
                    except ValueError:
                        pass
                prev_l, prev_r = vl, vr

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

                if kind in ("trunk", "primary", "secondary", "tertiary"):
                    if i > 0:
                        dash_acc += math.hypot(px - spts[i - 1][0], pz - spts[i - 1][2])
                    clw = 0.15
                    cl = bm_line.verts.new(to_blender(px + nx * clw, py + 0.045, pz + nz * clw))
                    cr = bm_line.verts.new(to_blender(px - nx * clw, py + 0.045, pz - nz * clw))
                    if prev_cl is not None and (int(dash_acc / 10.0) % 2 == 0):
                        try:
                            bm_line.faces.new((prev_cl, prev_cr, cr, cl))
                        except ValueError:
                            pass
                    prev_cl, prev_cr = cl, cr

    for mname, bm_src, mat in [
        ("Chunk_Roads_Deck", bm_deck, mat_asphalt),
        ("Chunk_Roads_Embankment", bm_emb, mat_embank),
        ("Chunk_Roads_Lines", bm_line, mat_lines),
    ]:
        bm_src.normal_update()
        for f in bm_src.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        add_mesh_obj(mname, bm_src, mat)

    # 3) LIFTS (STATIONS, PYLONS, CABLES FOR LIFTS INTERSECTING THIS CHUNK)
    mat_steel = make_material("Mat_Lift_Steel", (0.24, 0.29, 0.37, 1.0), roughness=0.4, metallic=0.7)
    mat_wood  = make_material("Mat_Lift_Wood",  (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_cable = make_material("Mat_Lift_Cable", (0.12, 0.14, 0.18, 1.0), roughness=0.5, metallic=0.8)
    mat_pad   = make_material("Mat_Lift_Pad",   (0.14, 0.80, 0.44, 1.0), roughness=0.5, emission=(0.14, 0.80, 0.44, 1.0))
    mat_roof  = make_material("Mat_Lift_Roof",  (0.88, 0.24, 0.16, 1.0), roughness=0.45)
    bm_steel, bm_wood, bm_cable, bm_pad, bm_lroof = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()

    def in_chunk(x, z):
        return bx0 <= x < bx1 and bz0 <= z < bz1

    for lf in GLOBAL_LIFTS:
        perp = lf["perp"]
        line_dir = lf["line_dir"]
        line_yaw = lf["line_yaw"]
        for sx, sy, sz in (lf["base"], lf["top"]):
            if in_chunk(sx, sz):
                add_box_bm(bm_wood, (sx, sy + 0.2, sz), (13.0, 2.0, 16.0), line_yaw)
                px, pz = sx + perp.x * 5.0, sz + perp.y * 5.0
                add_box_bm(bm_pad, (px, get_world_y(px, pz) + 0.55, pz), (5.0, 0.3, 8.0), line_yaw)
                add_box_bm(bm_lroof, (sx, sy + 6.4, sz), (14.5, 1.0, 17.5), line_yaw)
                for cx_off in (-5.5, 5.5):
                    for cz_off in (-6.5, 6.5):
                        px_c = sx + perp.x * cx_off + line_dir.x * cz_off
                        pz_c = sz + perp.y * cx_off + line_dir.y * cz_off
                        add_box_bm(bm_steel, (px_c, sy + 3.2, pz_c), (0.7, 6.6, 0.7), line_yaw)
        for px, py, pz, top_y in lf["pylons"]:
            if in_chunk(px, pz):
                add_cyl_bm(bm_steel, (px, py - 2.5, pz), (px, top_y, pz), 0.55, 6)
                add_cyl_bm(bm_steel, (px - perp.x * 3.6, top_y, pz - perp.y * 3.6), (px + perp.x * 3.6, top_y, pz + perp.y * 3.6), 0.35, 5)
        up_n = lf["meta"]["upNodes"]
        dn_n = lf["meta"]["downNodes"]
        for i in range(len(up_n) - 1):
            mx = 0.5 * (up_n[i][0] + up_n[i + 1][0])
            mz = 0.5 * (up_n[i][2] + up_n[i + 1][2])
            if in_chunk(mx, mz):
                add_cyl_bm(bm_cable, up_n[i], up_n[i + 1], 0.10, 4)
        for i in range(len(dn_n) - 1):
            mx = 0.5 * (dn_n[i][0] + dn_n[i + 1][0])
            mz = 0.5 * (dn_n[i][2] + dn_n[i + 1][2])
            if in_chunk(mx, mz):
                add_cyl_bm(bm_cable, dn_n[i], dn_n[i + 1], 0.10, 4)

    add_mesh_obj("Lifts_Pylons_Steel", bm_steel, mat_steel)
    add_mesh_obj("Lifts_Stations_Deck", bm_wood, mat_wood)
    add_mesh_obj("Lifts_Cables", bm_cable, mat_cable)
    add_mesh_obj("Lifts_Boarding_Pads", bm_pad, mat_pad)
    add_mesh_obj("Lifts_Stations_Roofs", bm_lroof, mat_roof)

    # 4) KICKERS & RAILS IN THIS CHUNK
    mat_kicker = make_material("Mat_Kicker_Snow", (0.95, 0.98, 1.0, 1.0), roughness=0.72)
    mat_rail = make_material("Mat_Park_Rail", (0.98, 0.80, 0.08, 1.0), roughness=0.3, metallic=0.65)
    for kname, kx, kz, kw, klen, kh, accent_rgba in KICKER_SPOTS:
        if not in_chunk(kx, kz):
            continue
        d = get_downhill_dir_xz(kx, kz)
        p = Vector((-d.y, d.x))
        bm_k = bmesh.new()
        kgrid = []
        for iv in range(17):
            row = []
            along = -klen + (iv / 16.0) * (klen + 4.5)
            for iu in range(11):
                across = ((iu / 10.0) - 0.5) * (kw + 5.0)
                wx = kx + d.x * along + p.x * across
                wz = kz + d.y * along + p.y * across
                sm = 1.0 - clamp((abs(across) - kw * 0.42) / 3.2, 0.0, 1.0)
                sm = sm * sm * (3.0 - 2.0 * sm)
                if along <= 0.0:
                    t = clamp((along + klen) / klen, 0.0, 1.0)
                    lift = kh * t * t * sm
                else:
                    t = clamp(along / 4.5, 0.0, 1.0)
                    lift = kh * ((1.0 - t) ** 2.8) * sm
                row.append(bm_k.verts.new(to_blender(wx, get_world_y(wx, wz) + lift + 0.06, wz)))
            kgrid.append(row)
        for iv in range(16):
            for iu in range(10):
                bm_k.faces.new((kgrid[iv][iu], kgrid[iv + 1][iu], kgrid[iv + 1][iu + 1], kgrid[iv][iu + 1]))
        bmesh.ops.recalc_face_normals(bm_k, faces=bm_k.faces)
        add_mesh_obj(kname, bm_k, mat_kicker, smooth=True)
        bm_lip = bmesh.new()
        lx0, lz0 = kx - p.x * kw * 0.45, kz - p.y * kw * 0.45
        lx1, lz1 = kx + p.x * kw * 0.45, kz + p.y * kw * 0.45
        add_cyl_bm(bm_lip, (lx0, get_world_y(lx0, lz0) + kh + 0.18, lz0), (lx1, get_world_y(lx1, lz1) + kh + 0.18, lz1), 0.26, 6)
        add_mesh_obj(f"{kname}_Lip", bm_lip, make_material(f"Mat_{kname}", accent_rgba, roughness=0.45))

    bm_rails = bmesh.new()
    for r in RAILS_META:
        if in_chunk(r["p0"][0], r["p0"][2]):
            add_cyl_bm(bm_rails, r["p0"], r["p1"], 0.55 if r["isBox"] else 0.18, 8)
    add_mesh_obj("Park_Rails", bm_rails, mat_rail)

    # 5) ENTERABLE PSV CHURCH + STATION 1800 HELIPAD + VALLOUISE CHURCH (IN THEIR EXACT CHUNK!)
    if in_chunk(1352.0, 548.0):
        cx_c, cz_c = 1352.0, 548.0
        fy = get_world_y(cx_c, cz_c) + 0.42
        bm_fl = bmesh.new()
        add_box_bm(bm_fl, (cx_c, fy - 1.2, cz_c), (21.6, 2.4, 14.0))
        add_box_bm(bm_fl, (cx_c + 12.0, fy - 1.35, cz_c), (4.0, 2.2, 6.2))
        add_mesh_obj("PSV_Church_Floor", bm_fl, make_material("Mat_Ch_Fl", (0.46, 0.44, 0.42, 1.0), roughness=0.82))

        bm_cw = bmesh.new()
        add_box_bm(bm_cw, (cx_c - 9.8, fy + 4.0, cz_c),       (0.9, 8.0, 13.0))
        add_box_bm(bm_cw, (cx_c,       fy + 4.0, cz_c - 6.3), (20.4, 8.0, 0.9))
        add_box_bm(bm_cw, (cx_c,       fy + 4.0, cz_c + 6.3), (20.4, 8.0, 0.9))
        add_box_bm(bm_cw, (cx_c + 9.8, fy + 4.0, cz_c - 4.45),(0.9, 8.0, 4.1))
        add_box_bm(bm_cw, (cx_c + 9.8, fy + 4.0, cz_c + 4.45),(0.9, 8.0, 4.1))
        add_box_bm(bm_cw, (cx_c + 9.8, fy + 6.6, cz_c),       (1.0, 2.8, 5.2))
        add_box_bm(bm_cw, (cx_c - 7.8, fy + 10.5, cz_c - 5.2),(5.0, 21.0, 5.0))
        add_box_bm(bm_cw, (cx_c - 6.4, fy + 0.65, cz_c),      (2.2, 1.3, 4.6))
        add_mesh_obj("PSV_Church_Walls", bm_cw, make_material("Mat_Ch_W", (0.86, 0.82, 0.75, 1.0), roughness=0.88))

        bm_cr = bmesh.new()
        add_box_bm(bm_cr, (cx_c, fy + 9.6, cz_c - 3.6), (22.0, 0.7, 8.2), rx=0.48)
        add_box_bm(bm_cr, (cx_c, fy + 9.6, cz_c + 3.6), (22.0, 0.7, 8.2), rx=-0.48)
        bmesh.ops.create_cone(bm_cr, cap_ends=True, segments=4, radius1=3.8, radius2=0.0, depth=12.0,
                              matrix=Matrix.Translation(to_blender(cx_c - 7.8, fy + 27.0, cz_c - 5.2)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z'))
        add_mesh_obj("PSV_Church_Roof", bm_cr, make_material("Mat_Ch_R", (0.24, 0.27, 0.33, 1.0), roughness=0.72))

        bm_wd = bmesh.new()
        for px_off in (-1.2, 2.8):
            for pz_off in (-3.6, 3.6):
                add_box_bm(bm_wd, (cx_c + px_off, fy + 0.45, cz_c + pz_off), (1.1, 0.9, 3.8))
        add_box_bm(bm_wd, (cx_c + 1.8, fy + 0.35, cz_c - 5.0), (1.2, 0.7, 1.0))
        add_box_bm(bm_wd, (cx_c - 2.2, fy + 0.35, cz_c + 5.0), (1.2, 0.7, 1.0))
        add_box_bm(bm_wd, (cx_c - 8.4, fy + 0.40, cz_c - 2.4), (1.4, 0.8, 1.4))
        add_box_bm(bm_wd, (cx_c - 8.4, fy + 0.40, cz_c + 2.4), (1.4, 0.8, 1.4))
        add_mesh_obj("PSV_Church_Interior_Wood", bm_wd, make_material("Mat_Ch_Wd", (0.42, 0.24, 0.13, 1.0), roughness=0.80))

        bm_gl = bmesh.new()
        for wx_off in (-4.5, 0.0, 4.5):
            add_box_bm(bm_gl, (cx_c + wx_off, fy + 4.8, cz_c - 6.3), (1.8, 3.2, 1.1))
            add_box_bm(bm_gl, (cx_c + wx_off, fy + 4.8, cz_c + 6.3), (1.8, 3.2, 1.1))
        add_box_bm(bm_gl, (cx_c + 9.8, fy + 6.8, cz_c), (1.15, 1.7, 1.7))
        add_mesh_obj("PSV_Church_Windows", bm_gl, make_material("Mat_Ch_Gl", (0.98, 0.78, 0.28, 1.0), roughness=0.25, emission=(0.98, 0.72, 0.22, 1.0)))

        bm_gld = bmesh.new()
        add_box_bm(bm_gld, (cx_c - 7.8, fy + 33.8, cz_c - 5.2), (0.35, 3.2, 0.35))
        add_box_bm(bm_gld, (cx_c - 7.8, fy + 34.4, cz_c - 5.2), (0.35, 0.35, 2.0))
        add_mesh_obj("PSV_Church_Cross", bm_gld, make_material("Mat_Ch_Gld", (0.98, 0.80, 0.18, 1.0), roughness=0.25, metallic=0.85, emission=(0.95, 0.75, 0.12, 1.0)))

    if in_chunk(162.0, -485.0):
        hx, hz = 162.0, -485.0
        hy = get_world_y(hx, hz) + 1.4
        bm_hp = bmesh.new()
        bmesh.ops.create_cone(bm_hp, cap_ends=True, segments=16, radius1=11.0, radius2=10.2, depth=5.6,
                              matrix=Matrix.Translation(to_blender(hx, hy - 2.8, hz)))
        add_mesh_obj("Helipad_1800_Deck", bm_hp, make_material("Mat_HP", (0.26, 0.29, 0.34, 1.0), roughness=0.82))
        bm_hm = bmesh.new()
        add_box_bm(bm_hm, (hx - 2.2, hy + 0.06, hz), (1.1, 0.12, 6.2))
        add_box_bm(bm_hm, (hx + 2.2, hy + 0.06, hz), (1.1, 0.12, 6.2))
        add_box_bm(bm_hm, (hx,       hy + 0.06, hz), (4.4, 0.12, 1.1))
        add_mesh_obj("Helipad_1800_Markings", bm_hm, make_material("Mat_HPY", (0.98, 0.80, 0.12, 1.0), roughness=0.45, emission=(0.95, 0.72, 0.08, 1.0)))

        bm_mp = bmesh.new()
        add_box_bm(bm_mp, (132.0, get_world_y(132.0, -482.0) + 0.25, -482.0), (26.0, 1.4, 12.0))
        add_mesh_obj("Snowmobile_Pad_1800", bm_mp, make_material("Mat_MPad", (0.98, 0.55, 0.12, 1.0), roughness=0.5, emission=(0.98, 0.45, 0.08, 1.0)))

    # 5B) ALPINE ALTIPORT RUNWAYS (FOR 600 KM/H TURBOPROP PLANES!)
    for rwy_name, rx, rz, ryaw in [
        ("Altiport_Vallouise",    715.0,   2760.0,  0.05),
        ("Altiport_Briancon",     12120.0, 8150.0,  0.18),
        ("Altiport_SerrePoncon",  520.0,  -29820.0, 0.35),
    ]:
        if in_chunk(rx, rz):
            ry = get_world_y(rx, rz) + 1.6
            bm_rw = bmesh.new()
            add_box_bm(bm_rw, (rx, ry - 2.5, rz), (22.0, 5.0, 175.0), ryaw)
            add_mesh_obj(f"{rwy_name}_Deck", bm_rw, make_material(f"Mat_{rwy_name}", (0.20, 0.22, 0.26, 1.0), roughness=0.84))
            bm_rm = bmesh.new()
            for dz_off in range(-72, 73, 18):
                lx = rx + math.sin(-ryaw) * dz_off
                lz = rz + math.cos(-ryaw) * dz_off
                add_box_bm(bm_rm, (lx, ry + 0.05, lz), (1.0, 0.08, 9.0), ryaw)
            add_mesh_obj(f"{rwy_name}_Lines", bm_rm, make_material(f"Mat_{rwy_name}_L", (0.96, 0.97, 0.99, 1.0), roughness=0.5, emission=(0.9, 0.92, 0.95, 1.0)))

    # 6) VILLAGE BUILDINGS (STRICTLY CLEARED OFF ROADS!) + MELEZE FOREST
    mat_walls = make_material("Mat_Village_Walls", (0.82, 0.77, 0.70, 1.0), roughness=0.86)
    mat_roof  = make_material("Mat_Village_Roof",  (0.45, 0.29, 0.22, 1.0), roughness=0.82)
    bm_walls, bm_roofs = bmesh.new(), bmesh.new()

    chunk_b = [b for b in OSM.get("buildings", []) if in_chunk(b[0], b[1])]
    step_b = max(1, len(chunk_b) // 180)
    placed = []
    for idx in range(0, len(chunk_b), step_b):
        if len(placed) >= 120:
            break
        bx, bz, bw, bd = chunk_b[idx]
        if is_lake_serre_poncon(bx, bz):
            continue
        if any(math.hypot(bx - cxz, bz - czz) < cr for cxz, czz, cr in CLEAR_ZONES):
            continue
        b_rad = math.hypot(bw, bd) * 0.5
        if any(math.hypot(bx - px, bz - pz) < (b_rad + pr + 3.0) for px, pz, pr in placed):
            continue
        rdist, rhw, _ = nearest_road_info(bx, bz)
        if rdist < (b_rad + rhw + 5.5):
            continue
        by = get_world_y(bx, bz)
        bh = clamp(6.0 + (bw + bd) * 0.18, 6.5, 13.5)
        add_box_bm(bm_walls, (bx, by + bh * 0.5 - 2.0, bz), (bw, bh + 4.0, bd))
        mx_r = Matrix.Translation(to_blender(bx, by + bh + bh * 0.25, bz)) @ Matrix.Rotation(math.pi / 4.0, 4, 'Z')
        bmesh.ops.create_cone(bm_roofs, cap_ends=True, segments=4, radius1=max(bw, bd) * 0.76, radius2=0.0, depth=bh * 0.55, matrix=mx_r)
        placed.append((bx, bz, b_rad))
        global_obstacles.append({"x": round(bx, 1), "z": round(bz, 1), "r": round(max(bw, bd) * 0.52, 1), "type": "chalet"})

    add_mesh_obj("Villages_OSM_Walls", bm_walls, mat_walls)
    add_mesh_obj("Villages_OSM_Roofs", bm_roofs, mat_roof)

    # Meleze pine forest inside this chunk (outside pistes, roads & villages!)
    bm_tr, bm_fol, bm_cap = bmesh.new(), bmesh.new(), bmesh.new()
    seed = (20260505 + cx * 7919 + cz * 104729) & 0xFFFFFFFF
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    tree_cnt = 0
    for _ in range(720):
        if tree_cnt >= 115:
            break
        x = bx0 + 60.0 + rand() * (CHUNK_W - 120.0)
        z = bz0 + 60.0 + rand() * (CHUNK_H - 120.0)
        alt = sample_ign_alt(x, z)
        if alt > 2120.0 or alt < 800.0 or is_lake_serre_poncon(x, z, alt):
            continue
        pdist, _, _ = nearest_piste_info(x, z)
        if pdist < 28.0:
            continue
        rdist, _, _ = nearest_road_info(x, z)
        if rdist < 22.0:
            continue
        if any(math.hypot(x - cxz, z - czz) < cr for cxz, czz, cr in CLEAR_ZONES):
            continue
        if any(abs(x - px) < 22.0 and abs(z - pz) < 22.0 for px, pz, _ in placed):
            continue
        s = 1.05 + rand() * 1.2
        y = get_world_y(x, z)
        rot_z = rand() * math.pi * 2.0
        for bm_src, cy_off, r1, r2, h in [
            (bm_tr,  1.2, 0.45, 0.30, 2.8),
            (bm_fol, 4.2, 2.7,  0.15, 5.4),
            (bm_fol, 7.0, 2.0,  0.10, 4.4),
            (bm_cap, 9.0, 1.3,  0.02, 2.8),
        ]:
            mx = Matrix.Translation(to_blender(x, y + cy_off * s, z)) @ Matrix.Rotation(rot_z, 4, 'Z')
            bmesh.ops.create_cone(bm_src, cap_ends=True, segments=5, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=mx)
        tree_cnt += 1

    add_mesh_obj("Forest_Melezes_Trunks", bm_tr, make_material("Mat_MT", (0.36, 0.23, 0.13, 1.0), roughness=0.92))
    add_mesh_obj("Forest_Melezes_Foliage", bm_fol, make_material("Mat_MF", (0.11, 0.34, 0.19, 1.0), roughness=0.85))
    add_mesh_obj("Forest_Melezes_Caps", bm_cap, make_material("Mat_MC", (0.94, 0.96, 0.99, 1.0), roughness=0.80))

    # Export this chunk GLB
    fname = f"chunk_{cx}_{cz}.glb"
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
    print(f"  [Chunk {cx},{cz}] {fname}: {kb:.0f} KB | {len(placed)} bldgs, {tree_cnt} trees")
    return {
        "id": f"{cx}_{cz}",
        "cx": cx, "cz": cz,
        "file": f"./assets/chunks/{fname}",
        "xMin": round(bx0, 1), "xMax": round(bx1, 1),
        "zMin": round(bz0, 1), "zMax": round(bz1, 1),
        "kb": round(kb, 1)
    }


def main():
    chunks_meta = []
    global_obstacles = []
    total_kb = 0.0

    for cz in range(CHUNK_ROWS):
        for cx in range(CHUNK_COLS):
            cm = build_chunk(cx, cz, global_obstacles)
            chunks_meta.append(cm)
            total_kb += cm["kb"]

    # Compact fallback elevation grid (110 x 210) so 2000 km/h Hoverboard & teleports never fall through the ground!
    fw, fh = 110, 210
    fb_elev = []
    for r in range(fh):
        sr = min(DEM_H - 1, int(r * (DEM_H - 1) / (fh - 1)))
        for c in range(fw):
            sc = min(DEM_W - 1, int(c * (DEM_W - 1) / (fw - 1)))
            fb_elev.append(int(round(DEM_VALS[sr * DEM_W + sc])))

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

    # 14 Spawn Hubs across 3 Valleys (PSV, Pelvoux, Serre Chevalier, Lautaret, Galibier & La Grave!)
    spawns = [
        {"name": "PSV 1400 · Les Prés & ⛪ Église",  "x": 1402.0,   "z": 522.0,   "yaw": -2.35, "mode": "foot"},
        {"name": "PSV 1600 · Front de Neige",       "x": 460.0,    "z": -305.0,  "yaw": -2.35, "mode": "foot"},
        {"name": "PSV 1800 · Motos, 4×4 & 🚁×2",    "x": 135.0,    "z": -465.0,  "yaw": -2.35, "mode": "foot"},
        {"name": "Snowpark PSV (2305 m)",           "x": -1310.0,  "z": -1644.0, "yaw": 0.95,  "mode": "ski"},
        {"name": "La Pendine · Sommet (2660 m)",    "x": -1880.0,  "z": -2100.0, "yaw": 0.95,  "mode": "ski"},
        {"name": "Vallouise · Altiport ✈️ (1168 m)", "x": 698.0,    "z": 2700.0,  "yaw": 0.05,  "mode": "foot"},
        {"name": "Pelvoux-Vallouise (1250 m)",      "x": 492.0,    "z": 4782.0,  "yaw": -1.35, "mode": "foot"},
        {"name": "Briançon · Prorel & ✈️ (1200 m)", "x": 11860.0,  "z": 8320.0,  "yaw": -1.60, "mode": "foot"},
        {"name": "Chantemerle · Ratier (1350 m)",   "x": 8500.0,   "z": 12340.0, "yaw": -2.15, "mode": "foot"},
        {"name": "Villeneuve · Aravet (1400 m)",    "x": 6670.0,   "z": 13460.0, "yaw": -2.95, "mode": "foot"},
        {"name": "Le Monêtier · Bachas (1500 m)",   "x": 2318.0,   "z": 16580.0, "yaw": -2.85, "mode": "foot"},
        {"name": "Col du Lautaret (2058 m)",        "x": -5913.0,  "z": 23697.0,  "yaw": 0.12,  "mode": "foot"},
        {"name": "Col du Galibier (2642 m)",        "x": -5672.0,  "z": 26917.0,  "yaw": 3.05,  "mode": "foot"},
        {"name": "La Grave · La Meije (1480 m)",    "x": -13940.0, "z": 24725.0,  "yaw": -2.45, "mode": "foot"},
        {"name": "Risoul 1850 · Forêt Blanche",     "x": 12081.0,  "z": -22115.0, "yaw": -1.45, "mode": "foot"},
        {"name": "Les Orres 1650 · Front",          "x": 5922.0,   "z": -36229.0, "yaw": -0.85, "mode": "foot"},
        {"name": "Embrun · Lac & Altiport ✈️",      "x": 495.0,    "z": -29860.0, "yaw": 0.35,  "mode": "foot"},
        {"name": "🌊 Lac de Serre-Ponçon · Savines","x": -5890.0,  "z": -32780.0, "yaw": -2.15, "mode": "foot"},
    ]

    planes_meta = [
        {"name": "TBM 960 · Altiport Vallouise",    "x": 715.0,   "y": round(get_world_y(715.0, 2760.0) + 1.65, 2),      "z": 2705.0,   "yaw": 0.05, "color": 0x1d4ed8},
        {"name": "TBM 960 · Altiport Briançon",     "x": 12120.0, "y": round(get_world_y(12120.0, 8150.0) + 1.65, 2),    "z": 8095.0,   "yaw": 0.18, "color": 0xdc2626},
        {"name": "TBM 960 · Altiport Serre-Ponçon", "x": 520.0,   "y": round(get_world_y(520.0, -29820.0) + 1.65, 2),    "z": -29875.0, "yaw": 0.35, "color": 0x06b6d4},
    ]

    snowmobiles = [
        {"x": 122.0,    "y": round(get_world_y(122.0, -482.0), 1),    "z": -482.0,   "yaw": -2.35, "color": 0xef4444},
        {"x": 129.0,    "y": round(get_world_y(129.0, -482.0), 1),    "z": -482.0,   "yaw": -2.35, "color": 0x38bdf8},
        {"x": 136.0,    "y": round(get_world_y(136.0, -482.0), 1),    "z": -482.0,   "yaw": -2.35, "color": 0xfacc15},
        {"x": 143.0,    "y": round(get_world_y(143.0, -482.0), 1),    "z": -482.0,   "yaw": -2.35, "color": 0x22c55e},
        {"x": 636.0,    "y": round(get_world_y(636.0, 2710.0), 1),    "z": 2710.0,   "yaw": 3.10,  "color": 0xf97316},
        {"x": 644.0,    "y": round(get_world_y(644.0, 2710.0), 1),    "z": 2710.0,   "yaw": 3.10,  "color": 0xe879f9},
        {"x": 506.0,    "y": round(get_world_y(506.0, 4786.0), 1),    "z": 4786.0,   "yaw": -1.35, "color": 0x38bdf8},
        {"x": 8516.0,   "y": round(get_world_y(8516.0, 12352.0), 1),  "z": 12352.0,  "yaw": -2.15, "color": 0xef4444},
        {"x": 2332.0,   "y": round(get_world_y(2332.0, 16592.0), 1),  "z": 16592.0,  "yaw": -2.85, "color": 0x22c55e},
        {"x": -5900.0,  "y": round(get_world_y(-5900.0, 23710.0), 1), "z": 23710.0,  "yaw": 0.12,  "color": 0xfacc15},
        {"x": -13925.0, "y": round(get_world_y(-13925.0, 24735.0), 1),"z": 24735.0,  "yaw": -2.45, "color": 0x38bdf8},
        {"x": 12095.0,  "y": round(get_world_y(12095.0, -22110.0), 1),"z": -22110.0, "yaw": -1.45, "color": 0xf97316},
        {"x": 5938.0,   "y": round(get_world_y(5938.0, -36220.0), 1), "z": -36220.0, "yaw": -0.85, "color": 0xef4444},
    ]

    manifest = {
        "resort": "Grand Écrins → Lac de Serre-Ponçon 1:1 (33×69 km · 50 Chunks)",
        "xMin": round(X_MIN, 1), "xMax": round(X_MAX, 1),
        "zMin": round(Z_MIN, 1), "zMax": round(Z_MAX, 1),
        "altBase": ALT_BASE, "altScale": 1.0,
        "chunkCols": CHUNK_COLS, "chunkRows": CHUNK_ROWS,
        "chunkW": round(CHUNK_W, 2), "chunkH": round(CHUNK_H, 2),
        "chunks": chunks_meta,
        "fallbackDem": {"w": fw, "h": fh, "elev": fb_elev},
        "spawns": spawns,
        "snowmobiles": snowmobiles,
        "helicopter": {"x": heli_x, "y": heli_y, "z": heli_z, "yaw": -2.35},
        "planes": planes_meta,
        "church": {"x": ch_x, "y": ch_fy, "z": ch_z},
        "weapons": church_weapons,
        "lifts": [lf["meta"] for lf in GLOBAL_LIFTS],
        "rails": RAILS_META,
        "obstacles": global_obstacles
    }
    with open(MANIFEST_OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(",", ":"))

    m_kb = os.path.getsize(MANIFEST_OUT) / 1024.0
    print(f"\n[DONE] Built {len(chunks_meta)} chunks ({total_kb/1024:.2f} MB total) + {MANIFEST_OUT} ({m_kb:.1f} KB)")


if __name__ == "__main__":
    main()
