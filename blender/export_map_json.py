"""
Generates compact assets/psv-map.json from the expanded 6.0 x 6.7 km IGN DEM + OSM data
(including ALL real mountain roads from 1800 -> 1600 -> 1400 -> Village -> Vallouise!).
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

DW, DH = dem["width"], dem["height"]
TW, TH = 96, 112
vals = dem["elevations"]
small_elev = []
for r in range(TH):
    sr = min(DH - 1, int(r * (DH - 1) / (TH - 1)))
    for c in range(TW):
        sc = min(DW - 1, int(c * (DW - 1) / (TW - 1)))
        small_elev.append(int(round(vals[sr * DW + sc])))


def simplify_pts(pts, min_dist=20.0):
    if len(pts) <= 2:
        return [[round(p[0]), round(p[1])] for p in pts]
    out = [[round(pts[0][0]), round(pts[0][1])]]
    for p in pts[1:-1]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= min_dist:
            out.append([round(p[0]), round(p[1])])
    out.append([round(pts[-1][0]), round(pts[-1][1])])
    return out


pistes = [
    {"n": p.get("name", "Piste"), "t": p.get("type", "downhill"), "d": p.get("difficulty", "easy"), "p": simplify_pts(p["pts"], 20.0)}
    for p in osm["pistes"]
]

lifts = [
    {"n": lf.get("name", "Remontée"), "p": simplify_pts(lf["pts"], 45.0)}
    for lf in osm["lifts"]
]

# Compact mountain & village roads (skip tiny service alleys for crisp readability!)
roads = []
for r in osm.get("roads", []):
    k = r.get("kind", "unclassified")
    if k == "service":
        continue
    major = k in ("primary", "secondary", "tertiary")
    roads.append({"k": 1 if major else 0, "p": simplify_pts(r["pts"], 22.0 if major else 30.0)})

landmarks = [
    {"n": "Pelvoux-Vallouise", "x": 469,   "z": 4773,  "k": "moto"},
    {"n": "Sommet Crête 2300m","x": -1632, "z": 3962,  "k": "summit"},
    {"n": "La Blanche 2954m",  "x": -3657, "z": 3963,  "k": "peak"},
    {"n": "Saint-Antoine",     "x": 572,   "z": 5210,  "k": "town"},
    {"n": "Puy Aillaud",       "x": 93,    "z": 3648,  "k": "village"},
    {"n": "Vallouise 1168m",   "x": 627,   "z": 2702,  "k": "town"},
    {"n": "Le Puy",            "x": 423,   "z": 994,   "k": "village"},
    {"n": "PSV Village",       "x": 997,   "z": 662,   "k": "village"},
    {"n": "PSV 1400",          "x": 1387,  "z": 508,   "k": "village"},
    {"n": "⛪ Église PSV",     "x": 1352,  "z": 548,   "k": "park"},
    {"n": "PSV 1600",          "x": 446,   "z": -320,  "k": "village"},
    {"n": "1800 🚁🛵",         "x": 138,   "z": -478,  "k": "moto"},
    {"n": "Bergerie",          "x": -515,  "z": -1470, "k": "sector"},
    {"n": "Snowpark",          "x": -1311, "z": -1644, "k": "park"},
    {"n": "Crête des Bans",    "x": -249,  "z": -2050, "k": "peak"},
    {"n": "Rocher Noir",       "x": -776,  "z": -2126, "k": "peak"},
    {"n": "La Pendine 2749m",  "x": -1911, "z": -2125, "k": "summit"},
]

payload = {
    "xMin": dem["xMin"], "xMax": dem["xMax"],
    "zMin": dem["zMin"], "zMax": dem["zMax"],
    "minAlt": dem["minAlt"], "maxAlt": dem["maxAlt"],
    "gw": TW, "gh": TH,
    "elev": small_elev,
    "roads": roads,
    "pistes": pistes,
    "lifts": lifts,
    "landmarks": landmarks
}

os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

print(f"Exported {OUT_PATH}: {os.path.getsize(OUT_PATH)/1024:.1f} KB ({len(roads)} roads, {len(pistes)} pistes, {len(lifts)} lifts)")
