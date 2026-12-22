"""
Generates compact assets/psv-map.json from IGN DEM + OpenStreetMap ski data
for the in-game Smartphone GPS Piste Map in mountain-park.html.
"""
import os
import json
import math

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(SCRIPT_DIR, "psv_real_data")
OUT_PATH = os.path.join(REPO_ROOT, "assets", "psv-map.json")

with open(os.path.join(DATA_DIR, "dem_grid.json"), "r", encoding="utf-8") as f:
    dem = json.load(f)
with open(os.path.join(DATA_DIR, "osm_ski.json"), "r", encoding="utf-8") as f:
    osm = json.load(f)

# Downsample IGN DEM to 64x64 integer meters for super-fast smartphone relief shading (~16 KB)
DW, DH = dem["width"], dem["height"]
TW, TH = 64, 64
vals = dem["elevations"]
small_elev = []
for r in range(TH):
    sr = min(DH - 1, int(r * (DH - 1) / (TH - 1)))
    for c in range(TW):
        sc = min(DW - 1, int(c * (DW - 1) / (TW - 1)))
        small_elev.append(int(round(vals[sr * DW + sc])))

# Simplify piste polylines slightly (keep points >= 18m apart)
def simplify_pts(pts, min_dist=18.0):
    if len(pts) <= 2:
        return [[round(p[0]), round(p[1])] for p in pts]
    out = [[round(pts[0][0]), round(pts[0][1])]]
    for p in pts[1:-1]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= min_dist:
            out.append([round(p[0]), round(p[1])])
    out.append([round(pts[-1][0]), round(pts[-1][1])])
    return out

pistes = []
for p in osm["pistes"]:
    pistes.append({
        "n": p.get("name", "Piste"),
        "t": p.get("type", "downhill"),
        "d": p.get("difficulty", "easy"),
        "p": simplify_pts(p["pts"], 18.0)
    })

lifts = []
for lf in osm["lifts"]:
    lifts.append({
        "n": lf.get("name", "Remontée"),
        "p": simplify_pts(lf["pts"], 40.0)
    })

landmarks = [
    {"n": "PSV 1400",        "x": 1545,  "z": 1175,  "k": "village"},
    {"n": "PSV 1600",        "x": 604,   "z": 347,   "k": "village"},
    {"n": "1800 🛵",         "x": 290,   "z": 195,   "k": "moto"},
    {"n": "Bergerie",        "x": -357,  "z": -803,  "k": "sector"},
    {"n": "Snowpark",        "x": -1150, "z": -975,  "k": "park"},
    {"n": "Crête des Bans",  "x": -91,   "z": -1383, "k": "peak"},
    {"n": "Rocher Noir",     "x": -618,  "z": -1460, "k": "peak"},
    {"n": "La Pendine 2749m","x": -1753, "z": -1458, "k": "summit"},
]

payload = {
    "xMin": dem["xMin"], "xMax": dem["xMax"],
    "zMin": dem["zMin"], "zMax": dem["zMax"],
    "minAlt": dem["minAlt"], "maxAlt": dem["maxAlt"],
    "gw": TW, "gh": TH,
    "elev": small_elev,
    "pistes": pistes,
    "lifts": lifts,
    "landmarks": landmarks
}

os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

print(f"Exported {OUT_PATH}: {os.path.getsize(OUT_PATH)/1024:.1f} KB ({len(pistes)} pistes, {len(lifts)} lifts)")
