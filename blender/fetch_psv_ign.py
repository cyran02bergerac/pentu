"""
Fetch REAL Puy-Saint-Vincent (05, Hautes-Alpes) geographic data:
  1. Official IGN Geoplateforme RGE ALTI (ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES)
     as 32-bit float GeoTIFF via WMS-Raster (data.geopf.fr) — exact real altitudes in meters!
  2. Real ski pistes, aerialways (lifts), and station villages from OpenStreetMap API.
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

LAT_MIN, LAT_MAX = 44.796, 44.836
LON_MIN, LON_MAX = 6.450,  6.506

GRID_W = 192
GRID_H = 192

LAT_CENTER = 0.5 * (LAT_MIN + LAT_MAX)
LON_CENTER = 0.5 * (LON_MIN + LON_MAX)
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
    fallback = sum(valid) / len(valid) if valid else 1900.0
    vals = [round(v, 2) if (500.0 < v < 4500.0) else round(fallback, 2) for v in vals]
    return width, height, vals


def fetch_ign_dem():
    print("[1/2] Fetching IGN RGE ALTI GeoTIFF from data.geopf.fr ...")
    params = urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES", "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": f"{LAT_MIN},{LON_MIN},{LAT_MAX},{LON_MAX}",
        "WIDTH": str(GRID_W), "HEIGHT": str(GRID_H), "FORMAT": "image/geotiff"
    })
    req = urllib.request.Request(f"https://data.geopf.fr/wms-r/wms?{params}", headers={"User-Agent": "PentuSkiGame/1.0"})
    with urllib.request.urlopen(req, timeout=45) as resp:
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
    print(f"      IGN DEM {w}x{h} | Altitudes: {dem_obj['minAlt']}m -> {dem_obj['maxAlt']}m")
    return dem_obj


def fetch_osm_ski_data():
    print("[2/2] Fetching real Puy-Saint-Vincent pistes & lifts from OpenStreetMap API ...")
    osm = None
    osm_url = f"https://api.openstreetmap.org/api/0.6/map.json?bbox={LON_MIN},{LAT_MIN},{LON_MAX},{LAT_MAX}"
    try:
        req = urllib.request.Request(osm_url, headers={"User-Agent": "PentuSkiGame/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            osm = json.loads(resp.read().decode("utf-8"))
            print(f"      OSM API fetched: {len(osm.get('elements', []))} elements")
    except Exception as e:
        print(f"      OSM map.json failed: {e}")

    if not osm:
        bbox = f"{LAT_MIN},{LON_MIN},{LAT_MAX},{LON_MAX}"
        query = f'[out:json][timeout:25];(way["piste:type"]({bbox});way["aerialway"]({bbox});node["place"]({bbox});node["natural"="peak"]({bbox}););out body;>;out skel qt;'
        data = urllib.parse.urlencode({"data": query}).encode("utf-8")
        for ep in ["https://overpass.private.coffee/api/interpreter", "https://overpass-api.de/api/interpreter"]:
            try:
                req = urllib.request.Request(ep, data=data, headers={"User-Agent": "PentuSkiGame/1.0"})
                with urllib.request.urlopen(req, timeout=35) as resp:
                    osm = json.loads(resp.read().decode("utf-8"))
                    print(f"      Overpass fetched from {ep}: {len(osm.get('elements', []))} elements")
                    break
            except Exception as e:
                print(f"      Overpass {ep} failed: {e}")

    if not osm:
        raise RuntimeError("Could not fetch OSM data")

    nodes = {}
    for el in osm.get("elements", []):
        if el.get("type") == "node":
            nodes[el["id"]] = (el["lat"], el["lon"], el.get("tags", {}))

    pistes, lifts, places = [], [], []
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
        elif el.get("type") == "node" and ("place" in t or t.get("natural") == "peak"):
            x, z = latlon_to_xz(el["lat"], el["lon"])
            places.append({
                "name": t.get("name", ""),
                "kind": t.get("natural") or t.get("place"),
                "ele": t.get("ele", ""),
                "x": round(x, 1), "z": round(z, 1)
            })

    out = {"pistes": pistes, "lifts": lifts, "places": places}
    with open(os.path.join(OUT_DIR, "osm_ski.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"      Saved OSM ski data: {len(pistes)} pistes, {len(lifts)} lifts, {len(places)} landmarks")
    for lf in lifts:
        print(f"        Lift: {lf['name']} ({lf['kind']}) [{len(lf['pts'])} pts] {lf['pts'][0]} -> {lf['pts'][-1]}")
    for pl in places:
        if pl["name"]:
            print(f"        Place: {pl['name']} ({pl['kind']} {pl['ele']}m) at ({pl['x']}, {pl['z']})")
    return out


if __name__ == "__main__":
    if not os.path.exists(os.path.join(OUT_DIR, "dem_grid.json")):
        fetch_ign_dem()
    else:
        print("[1/2] Using cached IGN DEM (dem_grid.json)")
    fetch_osm_ski_data()
