"""
Fetch the SHORTEST 1:1 Alpine -> Mediterranean Sea Corridor:
  LAT 43.620 -> 44.460 (93.3 km N-S, joins EXACTLY at south edge of Lake Serre-Poncon!)
  LON 6.500  -> 7.320  (64.7 km E-W: Les Orres / Barcelonnette -> Col de la Bonette 2802m
                        -> Isola 2000 / Auron -> Nice Promenade des Anglais / Cap d'Antibes -> SEA 0m!)

Keeps EXACT SAME WORLD ORIGIN (44.822, 6.480) & ALT_BASE (1050m) so 100% of existing 50 chunks stay untouched!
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

SEA_LAT_MIN, SEA_LAT_MAX = 43.620, 44.460
SEA_LON_MIN, SEA_LON_MAX = 6.500,  7.320

GRID_W = 420
GRID_H = 560

# EXACT SAME WORLD ORIGIN AS GRAND ECRINS!
LAT_CENTER = 44.822
LON_CENTER = 6.480
M_PER_DEG_LAT = 111132.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT_CENTER))


def latlon_to_xz(lat, lon):
    return (lon - LON_CENTER) * M_PER_DEG_LON, (lat - LAT_CENTER) * M_PER_DEG_LAT


def parse_uncompressed_float32_tiff_sea(data):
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
    # Open Mediterranean sea pixels in IGN RGE ALTI are NoData (-99999) or <= 0 -> exact 0.0m sea level!
    clean = []
    for v in vals:
        if math.isnan(v) or v < -50.0 or v > 4500.0:
            clean.append(0.0)
        elif v < 0.0:
            clean.append(0.0)
        else:
            clean.append(round(v, 2))
    return width, height, clean


def fetch_sea_dem():
    print("[1/2] Fetching IGN RGE ALTI GeoTIFF for Mercantour -> Nice Mediterranean Sea corridor ...")
    params = urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES", "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": f"{SEA_LAT_MIN},{SEA_LON_MIN},{SEA_LAT_MAX},{SEA_LON_MAX}",
        "WIDTH": str(GRID_W), "HEIGHT": str(GRID_H), "FORMAT": "image/geotiff"
    })
    req = urllib.request.Request(f"https://data.geopf.fr/wms-r/wms?{params}", headers={"User-Agent": "PentuSkiGame/3.0"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read()
    with open(os.path.join(OUT_DIR, "ign_sea_dem.tif"), "wb") as f:
        f.write(raw)
    w, h, vals = parse_uncompressed_float32_tiff_sea(raw)
    x_min, z_min = latlon_to_xz(SEA_LAT_MIN, SEA_LON_MIN)
    x_max, z_max = latlon_to_xz(SEA_LAT_MAX, SEA_LON_MAX)
    sea_px = sum(1 for v in vals if v <= 0.4)
    dem_obj = {
        "width": w, "height": h,
        "latMin": SEA_LAT_MIN, "latMax": SEA_LAT_MAX, "lonMin": SEA_LON_MIN, "lonMax": SEA_LON_MAX,
        "xMin": round(x_min, 2), "xMax": round(x_max, 2),
        "zMin": round(z_min, 2), "zMax": round(z_max, 2),
        "minAlt": round(min(vals), 2), "maxAlt": round(max(vals), 2),
        "elevations": vals
    }
    with open(os.path.join(OUT_DIR, "sea_dem.json"), "w", encoding="utf-8") as f:
        json.dump(dem_obj, f)
    print(f"      Sea DEM {w}x{h} | Alt: {dem_obj['minAlt']}m -> {dem_obj['maxAlt']}m | Sea pixels: {sea_px}/{len(vals)} ({100*sea_px/len(vals):.1f}%)")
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


def fetch_sea_osm():
    print("[2/2] Fetching Mercantour -> Nice major roads, ski pistes (Isola 2000/Auron/Pra Loup) & lifts ...")
    bbox = f"{SEA_LAT_MIN},{SEA_LON_MIN},{SEA_LAT_MAX},{SEA_LON_MAX}"
    # Keep major highways/mountain passes (Bonette, A8, Promenade des Anglais, M6202, D900) + ski pistes & lifts!
    ql = f"""
    [out:json][timeout:120];
    (
      way["piste:type"~"^(downhill|snow_park)$"]({bbox});
      way["aerialway"~"^(chair_lift|gondola|cable_car)$"]({bbox});
      way["highway"~"^(motorway|trunk|primary|secondary)$"]({bbox});
      node["place"~"^(city|town|village)$"]({bbox});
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
    road_types = {"motorway", "trunk", "primary", "secondary"}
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
            if t.get("piste:type") in ("downhill", "snow_park"):
                pistes.append({"name": t.get("name") or "Piste", "type": t.get("piste:type"), "difficulty": t.get("piste:difficulty", "intermediate"), "pts": pts})
            elif t.get("aerialway") in ("chair_lift", "gondola", "cable_car"):
                lifts.append({"name": t.get("name") or "Remontee", "kind": t.get("aerialway"), "pts": pts})
            elif t.get("highway") in road_types:
                roads.append({"name": t.get("name") or t.get("ref") or "", "kind": t.get("highway"), "pts": pts})
        elif el.get("type") == "node" and "place" in t:
            x, z = latlon_to_xz(el["lat"], el["lon"])
            places.append({"name": t.get("name", ""), "kind": t.get("place"), "x": round(x, 1), "z": round(z, 1)})

    out = {"pistes": pistes, "lifts": lifts, "roads": roads, "places": places}
    with open(os.path.join(OUT_DIR, "sea_osm.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"      Saved sea_osm.json: {len(pistes)} pistes, {len(lifts)} lifts, {len(roads)} major roads, {len(places)} towns/villages")
    return out


if __name__ == "__main__":
    fetch_sea_dem()
    fetch_sea_osm()
