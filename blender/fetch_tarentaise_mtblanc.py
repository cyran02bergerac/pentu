"""
Fetch 1:1 IGN RGE ALTI + OpenStreetMap data for:
  1) Haute-Tarentaise (Tignes, Val d'Isere, Col de l'Iseran, La Plagne, Les Arcs, Bourg-Saint-Maurice)
     LAT 45.410 -> 45.670 (28.9 km N-S, stitches cleanly onto 3 Vallees!)
     LON 6.600  -> 7.080  (37.9 km E-W)
  2) Pays du Mont-Blanc (Chamonix, Mont-Blanc 4808m, Aiguille du Midi 3842m, Grands Montets, Megeve, Saint-Gervais)
     LAT 45.670 -> 46.020 (38.9 km N-S, joins EXACTLY at north edge of Haute-Tarentaise!)
     LON 6.560  -> 7.040  (37.9 km E-W)

Keeps EXACT SAME WORLD ORIGIN (44.822, 6.480) & ALT_BASE (1050m)!
"""

import os
import json
import math
import struct
import time
import urllib.request
import urllib.parse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(SCRIPT_DIR, "psv_real_data")
os.makedirs(OUT_DIR, exist_ok=True)

LAT_CENTER = 44.822
LON_CENTER = 6.480
M_PER_DEG_LAT = 111132.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT_CENTER))

REGIONS = [
    ("tarentaise", 45.410, 45.670, 6.600, 7.080, 380, 340, "Haute-Tarentaise (Tignes, Val d'Isere, Les Arcs, La Plagne)"),
    ("mtblanc",    45.670, 46.020, 6.560, 7.040, 400, 420, "Pays du Mont-Blanc (Chamonix, Mont-Blanc 4808m, Aiguille du Midi, Megeve)"),
]


def latlon_to_xz(lat, lon):
    return (lon - LON_CENTER) * M_PER_DEG_LON, (lat - LAT_CENTER) * M_PER_DEG_LAT


def parse_uncompressed_float32_tiff_high_alps(data):
    endian = '<' if data[:2] == b'II' else '>'
    ifd_off = struct.unpack(endian + 'I', data[4:8])[0]
    num_entries = struct.unpack(endian + 'H', data[ifd_off:ifd_off + 2])[0]
    tags = {}
    type_sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8}
    type_fmts  = {1: 'B', 3: 'H', 4: 'I', 11: 'f', 12: 'd'}
    for i in range(num_entries):
        entry = data[ifd_off + 2 + i * 12 : ifd_off + 2 + (i + 1) * 12]
        tag, ftype, count, val_raw = struct.unpack(endian + 'HHII', entry)
        sz = type_sizes.get(ftype, 1) * count
        raw_bytes = entry[8:8 + sz] if sz <= 4 else data[val_raw:val_raw + sz]
        if count > 0 and ftype in type_fmts:
            vals = struct.unpack(endian + (type_fmts[ftype] * count), raw_bytes)
            tags[tag] = vals if count > 1 else vals[0]
    w, h = tags[256], tags[257]
    strip_offsets = tags[273]
    strip_counts = tags[279]
    if isinstance(strip_offsets, int):
        strip_offsets = (strip_offsets,)
    if isinstance(strip_counts, int):
        strip_counts = (strip_counts,)
    raw = b''.join(data[o:o + c] for o, c in zip(strip_offsets, strip_counts))
    vals = list(struct.unpack(endian + ('f' * (w * h)), raw[:w * h * 4]))
    # Allow up to 5000m so Mont-Blanc (4808m!) is preserved at 100% real IGN altitude!
    # Smoothly fill any Italian/Swiss border NoData pixels from nearest valid neighbor along rows.
    grid = [vals[r * w : (r + 1) * w] for r in range(h)]
    for r in range(h):
        row = grid[r]
        last_ok = None
        for c in range(w):
            v = row[c]
            if (not math.isnan(v)) and 350.0 < v < 5000.0:
                last_ok = v
            elif last_ok is not None:
                row[c] = last_ok
        last_ok = None
        for c in range(w - 1, -1, -1):
            v = row[c]
            if (not math.isnan(v)) and 350.0 < v < 5000.0:
                last_ok = v
            elif last_ok is not None:
                row[c] = last_ok
    flat = []
    for r in range(h):
        for c in range(w):
            v = grid[r][c]
            flat.append(round(v, 2) if ((not math.isnan(v)) and 350.0 < v < 5000.0) else 2200.0)
    return w, h, flat


def overpass_query(ql):
    endpoints = [
        "https://lz4.overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass-api.de/api/interpreter",
    ]
    body = urllib.parse.urlencode({"data": ql}).encode("utf-8")
    last_err = None
    for url in endpoints:
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "PentuSkiGame/3.0"})
            with urllib.request.urlopen(req, timeout=140) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"      Overpass mirror failed ({url}): {e}")
            last_err = e
            time.sleep(2)
    raise last_err


def fetch_region(tag, lat_min, lat_max, lon_min, lon_max, gw, gh, label):
    print(f"\n=== [{tag.upper()}] {label} ===")
    print("  [1/2] Fetching IGN RGE ALTI GeoTIFF ...")
    params = urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES", "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": f"{lat_min},{lon_min},{lat_max},{lon_max}",
        "WIDTH": str(gw), "HEIGHT": str(gh), "FORMAT": "image/geotiff"
    })
    req = urllib.request.Request(f"https://data.geopf.fr/wms-r/wms?{params}", headers={"User-Agent": "PentuSkiGame/3.0"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read()
    with open(os.path.join(OUT_DIR, f"ign_{tag}_dem.tif"), "wb") as f:
        f.write(raw)
    w, h, vals = parse_uncompressed_float32_tiff_high_alps(raw)
    x_min, z_min = latlon_to_xz(lat_min, lon_min)
    x_max, z_max = latlon_to_xz(lat_max, lon_max)
    dem_obj = {
        "width": w, "height": h,
        "latMin": lat_min, "latMax": lat_max, "lonMin": lon_min, "lonMax": lon_max,
        "xMin": round(x_min, 2), "xMax": round(x_max, 2),
        "zMin": round(z_min, 2), "zMax": round(z_max, 2),
        "minAlt": round(min(vals), 2), "maxAlt": round(max(vals), 2),
        "elevations": vals
    }
    with open(os.path.join(OUT_DIR, f"{tag}_dem.json"), "w", encoding="utf-8") as f:
        json.dump(dem_obj, f)
    print(f"        DEM {w}x{h} | Alt: {dem_obj['minAlt']}m -> {dem_obj['maxAlt']}m | Span: {x_max-x_min:.0f}m x {z_max-z_min:.0f}m")

    print("  [2/2] Fetching OSM pistes, lifts, major roads & villages ...")
    bbox = f"{lat_min},{lon_min},{lat_max},{lon_max}"
    ql = f"""
    [out:json][timeout:130];
    (
      way["piste:type"~"^(downhill|snow_park|sled)$"]({bbox});
      way["aerialway"~"^(chair_lift|gondola|cable_car|mixed_lift|platter|drag_lift)$"]({bbox});
      way["highway"~"^(trunk|primary|secondary|tertiary)$"]({bbox});
      node["place"~"^(town|village|hamlet)$"]({bbox});
    );
    out body;
    >;
    out skel qt;
    """
    res = overpass_query(ql)
    nodes = {}
    for el in res.get("elements", []):
        if el.get("type") == "node":
            nodes[el["id"]] = (el["lat"], el["lon"], el.get("tags", {}))

    pistes, lifts, roads, places = [], [], [], []
    road_types = {"trunk", "primary", "secondary", "tertiary"}
    for el in res.get("elements", []):
        t = el.get("tags", {})
        if el.get("type") == "way":
            pts = []
            for nid in el.get("nodes", []):
                if nid in nodes:
                    lat, lon, _ = nodes[nid]
                    x, z = latlon_to_xz(lat, lon)
                    pts.append([round(x, 1), round(z, 1)])
            if len(pts) < 2:
                continue
            if t.get("piste:type") in ("downhill", "snow_park", "sled"):
                pistes.append({"name": t.get("name") or t.get("piste:name") or "Piste", "type": t.get("piste:type"), "difficulty": t.get("piste:difficulty", "intermediate"), "pts": pts})
            elif t.get("aerialway") in ("chair_lift", "gondola", "cable_car", "mixed_lift", "platter", "drag_lift"):
                lifts.append({"name": t.get("name") or "Remontee", "kind": t.get("aerialway"), "pts": pts})
            elif t.get("highway") in road_types:
                roads.append({"name": t.get("name") or t.get("ref") or "", "kind": t.get("highway"), "pts": pts})
        elif el.get("type") == "node" and "place" in t:
            x, z = latlon_to_xz(el["lat"], el["lon"])
            places.append({"name": t.get("name", ""), "kind": t.get("place"), "x": round(x, 1), "z": round(z, 1)})

    out = {"pistes": pistes, "lifts": lifts, "roads": roads, "places": places}
    with open(os.path.join(OUT_DIR, f"{tag}_osm.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"        Saved {tag}_osm.json: {len(pistes)} pistes, {len(lifts)} lifts, {len(roads)} roads, {len(places)} villages")


if __name__ == "__main__":
    for r in REGIONS:
        fetch_region(*r)
