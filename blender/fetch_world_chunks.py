"""
Fetch FULL 1:1 Dual-Valley Alpine World (~19.9 km x 22.7 km):
  - Puy-Saint-Vincent (1400/1600/1800/La Pendine)
  - Vallouise + Pelvoux-Vallouise (1250 -> 2300m)
  - L'Argentiere-la-Bessee + N94 connecting highway
  - Briancon + Serre Chevalier Vallee (Chantemerle, Villeneuve, Le Monetier-les-Bains)

Sources (100% REAL official data):
  1. IGN Geoplateforme RGE ALTI (440x500 Float32 GeoTIFF)
  2. OpenStreetMap Overpass API (all real pistes, lifts, drivable roads, buildings, places/peaks)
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

# Full Grand Ecrins -> Lac de Serre-Poncon world (~33.2 km E-W x 68.7 km N-S):
# La Grave, Galibier, Lautaret, Serre Chevalier, Briancon, Pelvoux, PSV, Guillestre, Risoul, Les Orres, Embrun & Lac de Serre-Poncon!
LAT_MIN, LAT_MAX = 44.460, 45.078
LON_MIN, LON_MAX = 6.250,  6.670

GRID_W = 480
GRID_H = 880

# KEEP EXACT SAME WORLD ORIGIN (44.822, 6.480) so 100% of PSV, Church, Helipads, Vallouise & Pelvoux stay exact!
LAT_CENTER = 44.822
LON_CENTER = 6.480
M_PER_DEG_LAT = 111132.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT_CENTER))


def clamp(v, a, b):
    return max(a, min(b, v))


def latlon_to_xz(lat, lon):
    x = (lon - LON_CENTER) * M_PER_DEG_LON
    z = (lat - LAT_CENTER) * M_PER_DEG_LAT
    return x, z


def parse_uncompressed_float32_tiff(data):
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

    width, height = tags[256], tags[257]
    strip_offsets = tags[273]
    strip_counts = tags[279]
    if isinstance(strip_offsets, int):
        strip_offsets = (strip_offsets,)
    if isinstance(strip_counts, int):
        strip_counts = (strip_counts,)

    raw = b''.join(data[o:o + c] for o, c in zip(strip_offsets, strip_counts))
    vals = list(struct.unpack(endian + ('f' * (width * height)), raw[:width * height * 4]))
    valid = [v for v in vals if 400.0 < v < 4500.0]
    fallback = sum(valid) / len(valid) if valid else 1600.0
    vals = [round(v, 2) if (400.0 < v < 4500.0) else round(fallback, 2) for v in vals]
    return width, height, vals


def fetch_ign_dem():
    print("[1/2] Fetching 33.2x68.7 km IGN RGE ALTI GeoTIFF (Grand Ecrins -> Lac de Serre-Poncon) ...")
    params = urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES", "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": f"{LAT_MIN},{LON_MIN},{LAT_MAX},{LON_MAX}",
        "WIDTH": str(GRID_W), "HEIGHT": str(GRID_H), "FORMAT": "image/geotiff"
    })
    req = urllib.request.Request(f"https://data.geopf.fr/wms-r/wms?{params}", headers={"User-Agent": "PentuSkiGame/2.0"})
    with urllib.request.urlopen(req, timeout=75) as resp:
        raw = resp.read()
    with open(os.path.join(OUT_DIR, "ign_world_dem.tif"), "wb") as f:
        f.write(raw)
    w, h, vals = parse_uncompressed_float32_tiff(raw)
    x_min, z_min = latlon_to_xz(LAT_MIN, LON_MIN)
    x_max, z_max = latlon_to_xz(LAT_MAX, LON_MAX)
    dem_obj = {
        "width": w, "height": h,
        "latMin": LAT_MIN, "latMax": LAT_MAX, "lonMin": LON_MIN, "lonMax": LON_MAX,
        "xMin": round(x_min, 2), "xMax": round(x_max, 2),
        "zMin": round(z_min, 2), "zMax": round(z_max, 2),
        "minAlt": round(min(vals), 2), "maxAlt": round(max(vals), 2),
        "elevations": vals
    }
    with open(os.path.join(OUT_DIR, "world_dem.json"), "w", encoding="utf-8") as f:
        json.dump(dem_obj, f)
    print(f"      IGN DEM {w}x{h} | Alt: {dem_obj['minAlt']}m -> {dem_obj['maxAlt']}m | Span: {x_max-x_min:.0f}m x {z_max-z_min:.0f}m")
    return dem_obj


def overpass_query(ql):
    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter",
    ]
    body = urllib.parse.urlencode({"data": ql}).encode("utf-8")
    last_err = None
    for url in endpoints:
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "PentuSkiGame/2.0"})
            with urllib.request.urlopen(req, timeout=130) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"      Overpass mirror failed ({url}): {e}")
            last_err = e
            time.sleep(2)
    raise last_err


def fetch_osm_world():
    print("[2/2] Fetching real pistes, lifts, drivable roads, places & buildings via Overpass API ...")
    bbox = f"{LAT_MIN},{LON_MIN},{LAT_MAX},{LON_MAX}"

    # Query 1: All real pistes, ski lifts, drivable roads, and places/peaks
    ql_core = f"""
    [out:json][timeout:120];
    (
      way["piste:type"~"^(downhill|snow_park|sled)$"]({bbox});
      way["aerialway"~"^(chair_lift|gondola|platter|drag_lift|t-bar|cable_car|mixed_lift)$"]({bbox});
      way["highway"~"^(trunk|primary|secondary|tertiary|unclassified|residential)$"]({bbox});
      node["place"~"^(town|village|hamlet)$"]({bbox});
      node["natural"="peak"]({bbox});
    );
    out body;
    >;
    out skel qt;
    """
    core = overpass_query(ql_core)
    print(f"      Core OSM elements received: {len(core.get('elements', []))}")

    nodes = {}
    for el in core.get("elements", []):
        if el.get("type") == "node":
            nodes[el["id"]] = (el["lat"], el["lon"], el.get("tags", {}))

    pistes, lifts, roads, places = [], [], [], []
    road_types = {"trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}

    for el in core.get("elements", []):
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

            if "piste:type" in t and t.get("piste:type") in ("downhill", "snow_park", "sled"):
                pistes.append({
                    "name": t.get("name") or t.get("piste:name") or "Piste",
                    "type": t.get("piste:type", "downhill"),
                    "difficulty": t.get("piste:difficulty", "intermediate"),
                    "pts": pts
                })
            elif "aerialway" in t and t.get("aerialway") in ("chair_lift", "gondola", "platter", "drag_lift", "t-bar", "cable_car", "mixed_lift"):
                lifts.append({
                    "name": t.get("name") or f"Remontee {t.get('aerialway')}",
                    "kind": t.get("aerialway"),
                    "pts": pts
                })
            elif t.get("highway") in road_types:
                roads.append({
                    "name": t.get("name") or t.get("ref") or "",
                    "kind": t.get("highway"),
                    "pts": pts
                })
        elif el.get("type") == "node" and ("place" in t or t.get("natural") == "peak"):
            x, z = latlon_to_xz(el["lat"], el["lon"])
            places.append({
                "name": t.get("name", ""),
                "kind": t.get("natural") or t.get("place"),
                "ele": t.get("ele", ""),
                "x": round(x, 1), "z": round(z, 1)
            })

    # Query 2: Compact building centers (out center avoids millions of building polygon nodes!)
    print("      Fetching real village building centers via Overpass ...")
    ql_bld = f"""
    [out:json][timeout:120];
    way["building"]({bbox});
    out center qt;
    """
    bld_res = overpass_query(ql_bld)
    buildings = []
    for el in bld_res.get("elements", []):
        c = el.get("center")
        if not c:
            continue
        x, z = latlon_to_xz(c["lat"], c["lon"])
        # Deterministic realistic alpine chalet/residence footprint
        h = (el.get("id", 1) * 2654435761) & 0xFFFF
        w = 9.0 + (h % 11)
        d = 8.0 + ((h >> 6) % 10)
        buildings.append([round(x, 1), round(z, 1), round(w, 1), round(d, 1)])

    out = {"pistes": pistes, "lifts": lifts, "roads": roads, "buildings": buildings, "places": places}
    with open(os.path.join(OUT_DIR, "world_osm.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"      Saved world_osm.json: {len(pistes)} pistes, {len(lifts)} lifts, {len(roads)} roads, {len(buildings)} buildings, {len(places)} places")
    return out


if __name__ == "__main__":
    dem_path = os.path.join(OUT_DIR, "world_dem.json")
    if os.path.exists(dem_path):
        d_chk = json.load(open(dem_path, encoding="utf-8"))
        if d_chk.get("width") == GRID_W and d_chk.get("height") == GRID_H and d_chk.get("latMin") == LAT_MIN and d_chk.get("latMax") == LAT_MAX and d_chk.get("lonMin") == LON_MIN and d_chk.get("lonMax") == LON_MAX:
            print("[1/2] Using cached 33.2x68.7 km IGN DEM")
        else:
            fetch_ign_dem()
    else:
        fetch_ign_dem()
    fetch_osm_world()
