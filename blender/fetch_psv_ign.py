"""
Fetch EXPANDED 1:1 Puy-Saint-Vincent + Vallouise Valley geographic data (~6.0 km x 6.7 km):
  1. Official IGN Geoplateforme RGE ALTI (224x224 Float32 GeoTIFF, exact real heights 1100m -> 2750m!)
  2. Real OpenStreetMap ski pistes, lifts, MOUNTAIN ROADS (1800 -> 1600 -> 1400 -> Village -> Vallouise),
     village buildings, and landmarks!
"""

import os
import json
import math
import struct
import urllib.request
import urllib.parse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(SCRIPT_DIR, "psv_real_data")
os.makedirs(OUT_DIR, exist_ok=True)

# Expanded 7.9 km x 9.3 km bounding box covering BOTH Puy-Saint-Vincent + Vallouise + Pelvoux-Vallouise!
LAT_MIN, LAT_MAX = 44.792, 44.876
LON_MIN, LON_MAX = 6.418,  6.518

GRID_W = 260
GRID_H = 300

# Keep exact same world origin (44.822, 6.480) so all existing PSV & Vallouise coordinates stay 100% identical!
LAT_CENTER = 44.822
LON_CENTER = 6.480
M_PER_DEG_LAT = 111132.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT_CENTER))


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
    valid = [v for v in vals if 500.0 < v < 4500.0]
    fallback = sum(valid) / len(valid) if valid else 1600.0
    vals = [round(v, 2) if (500.0 < v < 4500.0) else round(fallback, 2) for v in vals]
    return width, height, vals


def fetch_ign_dem():
    print("[1/2] Fetching expanded 7.9x9.3 km IGN RGE ALTI GeoTIFF (PSV + Vallouise + Pelvoux-Vallouise) ...")
    params = urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES", "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": f"{LAT_MIN},{LON_MIN},{LAT_MAX},{LON_MAX}",
        "WIDTH": str(GRID_W), "HEIGHT": str(GRID_H), "FORMAT": "image/geotiff"
    })
    req = urllib.request.Request(f"https://data.geopf.fr/wms-r/wms?{params}", headers={"User-Agent": "PentuSkiGame/1.0"})
    with urllib.request.urlopen(req, timeout=50) as resp:
        raw = resp.read()
    with open(os.path.join(OUT_DIR, "ign_dem.tif"), "wb") as f:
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
    with open(os.path.join(OUT_DIR, "dem_grid.json"), "w", encoding="utf-8") as f:
        json.dump(dem_obj, f)
    print(f"      IGN DEM {w}x{h} | Alt: {dem_obj['minAlt']}m -> {dem_obj['maxAlt']}m | Span: {x_max-x_min:.0f}m x {z_max-z_min:.0f}m")
    return dem_obj


def fetch_osm_data():
    print("[2/2] Fetching real pistes, lifts, ROADS, and village buildings (3x3 OSM tiles) ...")
    # Split into 3x3 sub-boxes to stay well under OSM's 50,000-node per-request limit!
    nx, ny = 3, 3
    tiles = []
    for iy in range(ny):
        y0 = LAT_MIN + (LAT_MAX - LAT_MIN) * (iy / ny)
        y1 = LAT_MIN + (LAT_MAX - LAT_MIN) * ((iy + 1) / ny)
        for ix in range(nx):
            x0 = LON_MIN + (LON_MAX - LON_MIN) * (ix / nx)
            x1 = LON_MIN + (LON_MAX - LON_MIN) * ((ix + 1) / nx)
            tiles.append((x0, y0, x1, y1))
    elem_map = {}
    for ti, (x0, y0, x1, y1) in enumerate(tiles):
        osm_url = f"https://api.openstreetmap.org/api/0.6/map.json?bbox={x0:.5f},{y0:.5f},{x1:.5f},{y1:.5f}"
        req = urllib.request.Request(osm_url, headers={"User-Agent": "PentuSkiGame/1.0"})
        with urllib.request.urlopen(req, timeout=50) as resp:
            chunk = json.loads(resp.read().decode("utf-8"))
            elems = chunk.get("elements", [])
            for el in elems:
                elem_map[(el.get("type"), el.get("id"))] = el
            print(f"      Tile {ti+1}/{len(tiles)}: {len(elems)} elements")
    osm = {"elements": list(elem_map.values())}
    print(f"      Merged unique OSM elements: {len(osm['elements'])}")

    nodes = {}
    for el in osm.get("elements", []):
        if el.get("type") == "node":
            nodes[el["id"]] = (el["lat"], el["lon"], el.get("tags", {}))

    pistes, lifts, roads, buildings, places = [], [], [], [], []
    road_types = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service"}

    for el in osm.get("elements", []):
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
                # Skip tiny private driveways (< 18m)
                length = sum(math.hypot(pts[i+1][0]-pts[i][0], pts[i+1][1]-pts[i][1]) for i in range(len(pts)-1))
                if t.get("highway") == "service" and length < 35.0:
                    continue
                roads.append({
                    "name": t.get("name") or t.get("ref") or "",
                    "kind": t.get("highway"),
                    "pts": pts
                })
            elif "building" in t and len(pts) >= 4:
                # Compute compact centroid + approximate footprint size for primitive village houses!
                xs = [p[0] for p in pts]
                zs = [p[1] for p in pts]
                cx, cz = sum(xs) / len(xs), sum(zs) / len(zs)
                w = clamp(max(xs) - min(xs), 6.0, 32.0)
                d = clamp(max(zs) - min(zs), 6.0, 26.0)
                buildings.append([round(cx, 1), round(cz, 1), round(w, 1), round(d, 1)])
        elif el.get("type") == "node" and ("place" in t or t.get("natural") == "peak"):
            x, z = latlon_to_xz(el["lat"], el["lon"])
            places.append({
                "name": t.get("name", ""),
                "kind": t.get("natural") or t.get("place"),
                "ele": t.get("ele", ""),
                "x": round(x, 1), "z": round(z, 1)
            })

    out = {"pistes": pistes, "lifts": lifts, "roads": roads, "buildings": buildings, "places": places}
    with open(os.path.join(OUT_DIR, "osm_ski.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"      Saved: {len(pistes)} pistes, {len(lifts)} lifts, {len(roads)} roads, {len(buildings)} village buildings, {len(places)} landmarks")
    for pl in places:
        if pl["name"]:
            print(f"        Place: {pl['name']} ({pl['kind']} {pl['ele']}m) at ({pl['x']}, {pl['z']})")
    return out


def clamp(v, a, b):
    return max(a, min(b, v))


if __name__ == "__main__":
    dem_path = os.path.join(OUT_DIR, "dem_grid.json")
    if os.path.exists(dem_path):
        d_chk = json.load(open(dem_path, encoding="utf-8"))
        if d_chk.get("width") == GRID_W and d_chk.get("latMax") == LAT_MAX and d_chk.get("lonMin") == LON_MIN:
            print("[1/2] Using cached 7.9x9.3 km IGN DEM")
        else:
            fetch_ign_dem()
    else:
        fetch_ign_dem()
    fetch_osm_data()
