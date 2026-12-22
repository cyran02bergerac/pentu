"""
Fetch 1:1 IGN RGE ALTI + OpenStreetMap data for the Vallee de l'Oisans:
  LAT 44.910 -> 45.180 (30.0 km N-S)
  LON 5.950  -> 6.250  (23.7 km E-W, joins EXACTLY at LON 6.250 = West edge of La Grave / Grand Ecrins!)

Includes:
  - Les Deux Alpes (1650m -> Glacier 3600m!)
  - Alpe d'Huez Grand Domaine (1860m -> Pic Blanc 3330m, Sarenne 16km + 21 iconic hairpins from Bourg-d'Oisans!)
  - Le Bourg-d'Oisans, Vaujany, Oz-en-Oisans, Auris, Venosc & Altiport de l'Alpe d'Huez!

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

OIS_LAT_MIN, OIS_LAT_MAX = 44.910, 45.180
OIS_LON_MIN, OIS_LON_MAX = 5.950,  6.250

GRID_W = 360
GRID_H = 420

LAT_CENTER = 44.822
LON_CENTER = 6.480
M_PER_DEG_LAT = 111132.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT_CENTER))


def latlon_to_xz(lat, lon):
    return (lon - LON_CENTER) * M_PER_DEG_LON, (lat - LAT_CENTER) * M_PER_DEG_LAT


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
    fb = sum(valid) / len(valid) if valid else 1800.0
    clean = [round(v, 2) if (400.0 < v < 4500.0) else round(fb, 2) for v in vals]
    return width, height, clean


def fetch_oisans_dem():
    print("[1/2] Fetching IGN RGE ALTI GeoTIFF for Vallee de l'Oisans (Les Deux Alpes + Alpe d'Huez) ...")
    params = urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES", "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": f"{OIS_LAT_MIN},{OIS_LON_MIN},{OIS_LAT_MAX},{OIS_LON_MAX}",
        "WIDTH": str(GRID_W), "HEIGHT": str(GRID_H), "FORMAT": "image/geotiff"
    })
    req = urllib.request.Request(f"https://data.geopf.fr/wms-r/wms?{params}", headers={"User-Agent": "PentuSkiGame/3.0"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read()
    with open(os.path.join(OUT_DIR, "ign_oisans_dem.tif"), "wb") as f:
        f.write(raw)
    w, h, vals = parse_uncompressed_float32_tiff(raw)
    x_min, z_min = latlon_to_xz(OIS_LAT_MIN, OIS_LON_MIN)
    x_max, z_max = latlon_to_xz(OIS_LAT_MAX, OIS_LON_MAX)
    dem_obj = {
        "width": w, "height": h,
        "latMin": OIS_LAT_MIN, "latMax": OIS_LAT_MAX, "lonMin": OIS_LON_MIN, "lonMax": OIS_LON_MAX,
        "xMin": round(x_min, 2), "xMax": round(x_max, 2),
        "zMin": round(z_min, 2), "zMax": round(z_max, 2),
        "minAlt": round(min(vals), 2), "maxAlt": round(max(vals), 2),
        "elevations": vals
    }
    with open(os.path.join(OUT_DIR, "oisans_dem.json"), "w", encoding="utf-8") as f:
        json.dump(dem_obj, f)
    print(f"      Oisans DEM {w}x{h} | Alt: {dem_obj['minAlt']}m -> {dem_obj['maxAlt']}m | Span: {x_max-x_min:.0f}m x {z_max-z_min:.0f}m")
    return dem_obj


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
            with urllib.request.urlopen(req, timeout=130) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"      Overpass mirror failed ({url}): {e}")
            last_err = e
            time.sleep(2)
    raise last_err


def fetch_oisans_osm():
    print("[2/2] Fetching Oisans ski pistes, lifts, 21 hairpins & drivable roads via Overpass API ...")
    bbox = f"{OIS_LAT_MIN},{OIS_LON_MIN},{OIS_LAT_MAX},{OIS_LON_MAX}"
    ql = f"""
    [out:json][timeout:120];
    (
      way["piste:type"~"^(downhill|snow_park|sled)$"]({bbox});
      way["aerialway"~"^(chair_lift|gondola|cable_car|mixed_lift|platter|drag_lift)$"]({bbox});
      way["highway"~"^(trunk|primary|secondary|tertiary|unclassified|residential)$"]({bbox});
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
    road_types = {"trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}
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
    with open(os.path.join(OUT_DIR, "oisans_osm.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"      Saved oisans_osm.json: {len(pistes)} pistes, {len(lifts)} lifts, {len(roads)} roads, {len(places)} villages")
    return out


if __name__ == "__main__":
    fetch_oisans_dem()
    fetch_oisans_osm()
