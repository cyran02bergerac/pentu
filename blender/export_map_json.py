"""
Generates compact assets/psv-map.json for the FULL 19.9 x 22.7 km Dual-Valley World:
  - Puy-Saint-Vincent + Vallouise + Pelvoux-Vallouise
  - L'Argentiere + Briancon + Serre Chevalier Vallee (Chantemerle, Villeneuve, Le Monetier)
"""
import os
import json
import math

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(SCRIPT_DIR, "psv_real_data")
OUT_PATH = os.path.join(REPO_ROOT, "assets", "psv-map.json")

with open(os.path.join(DATA_DIR, "world_dem.json"), "r", encoding="utf-8") as f:
    dem = json.load(f)
with open(os.path.join(DATA_DIR, "world_osm.json"), "r", encoding="utf-8") as f:
    osm = json.load(f)

DW, DH = dem["width"], dem["height"]
TW, TH = 100, 195
vals = dem["elevations"]
small_elev = []
for r in range(TH):
    sr = min(DH - 1, int(r * (DH - 1) / (TH - 1)))
    for c in range(TW):
        sc = min(DW - 1, int(c * (DW - 1) / (TW - 1)))
        small_elev.append(int(round(vals[sr * DW + sc])))


def simplify_pts(pts, min_dist=55.0):
    if len(pts) <= 2:
        return [[round(p[0]), round(p[1])] for p in pts]
    out = [[round(pts[0][0]), round(pts[0][1])]]
    for p in pts[1:-1]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= min_dist:
            out.append([round(p[0]), round(p[1])])
    out.append([round(pts[-1][0]), round(pts[-1][1])])
    return out


pistes = [
    {"n": p.get("name", "Piste"), "t": p.get("type", "downhill"), "d": p.get("difficulty", "easy"), "p": simplify_pts(p["pts"], 50.0)}
    for p in osm["pistes"]
]

lifts = [
    {"n": lf.get("name", "Remontée"), "p": simplify_pts(lf["pts"], 85.0)}
    for lf in osm["lifts"]
]

# Keep all major highways & village connecting roads cleanly simplified for the Phone GPS!
roads = []
for r in osm.get("roads", []):
    k = r.get("kind", "unclassified")
    if k not in ("trunk", "primary", "secondary", "tertiary"):
        continue
    major = k in ("trunk", "primary", "secondary")
    roads.append({"k": 1 if major else 0, "p": simplify_pts(r["pts"], 65.0 if major else 95.0)})

landmarks = [
    # La Grave - Col du Galibier - Col du Lautaret
    {"n": "Col du Galibier 2642m", "x": -5672,  "z": 26917, "k": "moto"},
    {"n": "Col du Lautaret 2058m", "x": -5913,  "z": 23697, "k": "moto"},
    {"n": "La Grave 1480m",        "x": -13940, "z": 24725, "k": "town"},
    {"n": "La Meije 3982m",        "x": -13561, "z": 20341, "k": "summit"},
    {"n": "Barre Écrins 4102m",    "x": -9511,  "z": 11131, "k": "summit"},
    # Serre Chevalier Vallee & Briancon
    {"n": "Le Monêtier 1500m", "x": 2318,  "z": 16580, "k": "moto"},
    {"n": "Yret 2830m",        "x": 906,   "z": 12544, "k": "summit"},
    {"n": "Villeneuve 1400m",  "x": 6670,  "z": 13460, "k": "moto"},
    {"n": "Chantemerle 1350m", "x": 8500,  "z": 12340, "k": "moto"},
    {"n": "Serre Che 2491m",   "x": 5551,  "z": 9882,  "k": "summit"},
    {"n": "Briançon ✈️ 1200m", "x": 11860, "z": 8320,  "k": "town"},
    # Pelvoux-Vallouise
    {"n": "Pelvoux-Vallouise", "x": 469,   "z": 4773,  "k": "moto"},
    {"n": "Crête 2300m",       "x": -1632, "z": 3962,  "k": "summit"},
    {"n": "La Blanche 2954m",  "x": -3657, "z": 3963,  "k": "peak"},
    {"n": "Vallouise ✈️ 1168m","x": 698,   "z": 2700,  "k": "town"},
    # Puy-Saint-Vincent
    {"n": "PSV 1400",          "x": 1387,  "z": 508,   "k": "village"},
    {"n": "⛪ Église PSV",     "x": 1352,  "z": 548,   "k": "park"},
    {"n": "1800 🚁×2 🛵",      "x": 138,   "z": -478,  "k": "moto"},
    {"n": "Snowpark PSV",      "x": -1311, "z": -1644, "k": "park"},
    {"n": "La Pendine 2749m",  "x": -1911, "z": -2125, "k": "summit"},
    # Guillestre - Risoul - Les Orres - Embrun - Lac de Serre-Poncon!
    {"n": "Guillestre 1009m",  "x": 13423, "z": -18003, "k": "town"},
    {"n": "Risoul 1850",       "x": 12081, "z": -22115, "k": "moto"},
    {"n": "Réallon 1430m",     "x": -9080, "z": -25116, "k": "village"},
    {"n": "Embrun ✈️ 862m",    "x": 520,   "z": -29820, "k": "town"},
    {"n": "🌊 Serre-Ponçon 780m", "x": -6001, "z": -32673, "k": "park"},
    {"n": "Les Orres 1650",    "x": 5922,  "z": -36229, "k": "moto"},
    {"n": "Barrage 780m",      "x": -16660,"z": -39007, "k": "town"},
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
