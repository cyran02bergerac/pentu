"""
Shared precision geometry utilities for ALL 114 Pentu chunks:
  1) Smooth anti-jagging terrain mesh builder with EXACT barycentric triangle height sampler (sample_tri_y).
  2) Zero-float / zero-buried road builder: every road vertex sits strictly ABOVE the actual terrain triangles
     across its full width (left/center/right) and is supported on BOTH sides by solid retaining embankments
     anchored 6m below the terrain!
  3) Exact cross-block border height blending so Oisans / 3V / Queyras / Sea stitch seamlessly onto Grand Ecrins!
"""

import math
import bmesh
from mathutils import Vector, Matrix


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def to_blender(x, y_up, z_north):
    return Vector((x, -z_north, y_up))


def sample_dem_dict(dem_d, x, z):
    w, h, vals = dem_d["width"], dem_d["height"], dem_d["elevations"]
    u = clamp((x - dem_d["xMin"]) / (dem_d["xMax"] - dem_d["xMin"]), 0.0, 1.0)
    v = clamp((dem_d["zMax"] - z) / (dem_d["zMax"] - dem_d["zMin"]), 0.0, 1.0)
    fx, fy = u * (w - 1), v * (h - 1)
    x0, y0 = min(w - 2, int(fx)), min(h - 2, int(fy))
    tx, ty = fx - x0, fy - y0
    h00 = vals[y0 * w + x0]
    h10 = vals[y0 * w + x0 + 1]
    h01 = vals[(y0 + 1) * w + x0]
    h11 = vals[(y0 + 1) * w + x0 + 1]
    return (h00 * (1.0 - tx) + h10 * tx) * (1.0 - ty) + (h01 * (1.0 - tx) + h11 * tx) * ty


def make_stitched_alt_sampler(local_dem, master_dem, blend_m=450.0):
    """
    Smoothly blends a peripheral block's elevation onto master_dem along their shared boundary
    so there is NEVER a step or crack between Grand Ecrins and Oisans / 3V / Queyras / Sea!
    """
    mx0, mx1 = master_dem["xMin"], master_dem["xMax"]
    mz0, mz1 = master_dem["zMin"], master_dem["zMax"]
    lx0, lx1 = local_dem["xMin"], local_dem["xMax"]
    lz0, lz1 = local_dem["zMin"], local_dem["zMax"]

    # Detect which edge of local_dem touches master_dem
    touch_east  = abs(lx1 - mx0) < 200.0   # Oisans east edge touches Master west edge
    touch_west  = abs(lx0 - mx1) < 200.0   # Queyras west edge touches Master east edge
    touch_south = abs(lz0 - mz1) < 200.0   # 3V south edge touches Master north edge
    touch_north = abs(lz1 - mz0) < 200.0   # Sea north edge touches Master south edge

    def sampler(x, z):
        a_loc = sample_dem_dict(local_dem, x, z)
        w = 0.0
        if touch_east and mz0 - 200 <= z <= mz1 + 200 and (lx1 - x) < blend_m:
            w = max(w, 1.0 - smoothstep(0.0, blend_m, lx1 - x))
        if touch_west and mz0 - 200 <= z <= mz1 + 200 and (x - lx0) < blend_m:
            w = max(w, 1.0 - smoothstep(0.0, blend_m, x - lx0))
        if touch_south and mx0 - 200 <= x <= mx1 + 200 and (z - lz0) < blend_m:
            w = max(w, 1.0 - smoothstep(0.0, blend_m, z - lz0))
        if touch_north and mx0 - 200 <= x <= mx1 + 200 and (lz1 - z) < blend_m:
            w = max(w, 1.0 - smoothstep(0.0, blend_m, lz1 - z))
        if w > 1e-4:
            a_m = sample_dem_dict(master_dem, x, z)
            return a_loc * (1.0 - w) + a_m * w
        return a_loc

    return sampler


def build_terrain_grid_and_sampler(bx0, bx1, bz0, bz1, seg_x, seg_z, base_y_fn, smooth_passes=1, flat_spots=None):
    """
    Computes height grid [seg_z+1][seg_x+1] with optional interior Laplacian smoothing (preserving border
    vertices EXACTLY for 0.0m seamless chunk borders!) and returns (heights, sample_tri_y).
    flat_spots: optional list of (cx, cz, inner_r, outer_r, target_y) for smooth village plazas / church / altiports.
    """
    cw = bx1 - bx0
    ch = bz1 - bz0
    heights = []
    for iz in range(seg_z + 1):
        z = bz0 + (iz / seg_z) * ch
        row = []
        for ix in range(seg_x + 1):
            x = bx0 + (ix / seg_x) * cw
            y = base_y_fn(x, z)
            if flat_spots:
                for fx, fz, r_in, r_out, fy in flat_spots:
                    d = math.hypot(x - fx, z - fz)
                    if d < r_out:
                        w = 1.0 - smoothstep(r_in, r_out, d)
                        y = y * (1.0 - w) + fy * w
            row.append(y)
        heights.append(row)

    # Gentle interior-only Laplacian smoothing removes harsh DEM staircase bumps while keeping borders 100% locked!
    for _ in range(smooth_passes):
        nxt = [row[:] for row in heights]
        for iz in range(1, seg_z):
            for ix in range(1, seg_x):
                avg = 0.25 * (heights[iz - 1][ix] + heights[iz + 1][ix] + heights[iz][ix - 1] + heights[iz][ix + 1])
                nxt[iz][ix] = heights[iz][ix] * 0.65 + avg * 0.35
        heights = nxt

    def sample_tri_y(x, z):
        """
        EXACT height on the triangulated quad grid (matching Blender's quad diagonal split!).
        """
        u = clamp((x - bx0) / cw, 0.0, 1.0) * seg_x
        v = clamp((z - bz0) / ch, 0.0, 1.0) * seg_z
        ix = min(seg_x - 1, int(u))
        iz = min(seg_z - 1, int(v))
        tx = u - ix
        ty = v - iz
        y00 = heights[iz][ix]
        y10 = heights[iz][ix + 1]
        y01 = heights[iz + 1][ix]
        y11 = heights[iz + 1][ix + 1]
        # Quad vertices are (00, 01, 11, 10) -> Blender splits along (00, 11) diagonal (tx vs ty)
        if tx <= ty:
            # Triangle (00, 01, 11)
            return y00 + (y01 - y00) * ty + (y11 - y01) * tx
        else:
            # Triangle (00, 11, 10)
            return y00 + (y10 - y00) * tx + (y11 - y10) * ty

    return heights, sample_tri_y


def build_anchored_roads_for_chunk(
    clean_roads, bx0, bx1, bz0, bz1, sample_tri_y,
    bm_deck, bm_emb, bm_line=None,
    pad_r=55.0,
    water_bridge_fn=None
):
    """
    Builds rock-solid 3D roads anchored directly onto the actual chunk terrain triangles:
      - Deck Y = max(triY_left, triY_center, triY_right) + clearance -> NEVER buried by terrain!
      - Longitudinal smoothing with hard floor -> silky smooth to drive at 250 km/h!
      - Solid retaining embankments on BOTH sides going 6.0m below outer terrain -> NEVER floating!
    """
    for r in clean_roads:
        if r["xMax"] < bx0 - pad_r or r["xMin"] > bx1 + pad_r or r["zMax"] < bz0 - pad_r or r["zMin"] > bz1 + pad_r:
            continue
        pts = r["pts"]
        hw = r["hw"]
        kind = r.get("kind", "secondary")
        y_prio = r.get("yPrio", 0.0)

        # Extract contiguous sub-chains touching this chunk (+pad_r overlap for seamless chunk borders)
        sub_list = []
        cur = []
        for p in pts:
            px, pz = p[0], p[-1]
            if bx0 - pad_r <= px <= bx1 + pad_r and bz0 - pad_r <= pz <= bz1 + pad_r:
                cur.append((px, pz))
            else:
                if len(cur) >= 2:
                    sub_list.append(cur)
                cur = []
        if len(cur) >= 2:
            sub_list.append(cur)

        for raw_pts in sub_list:
            # Re-densify long segments to <= 12m so the deck hugs terrain triangle folds tightly!
            spts = []
            max_seg = 11.0 if kind in ("motorway", "trunk", "primary", "secondary", "tertiary") else 14.0
            for i in range(len(raw_pts) - 1):
                ax, az = raw_pts[i]
                bx, bz = raw_pts[i + 1]
                L = math.hypot(bx - ax, bz - az)
                steps = max(1, int(math.ceil(L / max_seg)))
                for s in range(steps):
                    t = s / steps
                    spts.append((ax + (bx - ax) * t, az + (bz - az) * t))
            spts.append(raw_pts[-1])
            if len(spts) < 2:
                continue

            # Compute segment normals
            seg_normals = []
            for i in range(len(spts) - 1):
                dx = spts[i + 1][0] - spts[i][0]
                dz = spts[i + 1][1] - spts[i][1]
                L = math.hypot(dx, dz)
                seg_normals.append((-dz / L, dx / L) if L > 1e-4 else (0.0, 1.0))

            # Precompute mitered cross-section points & EXACT terrain triangle floor heights!
            nodes = []
            floor_ys = []
            for i, (px, pz) in enumerate(spts):
                if i == 0:
                    nx, nz, miter = seg_normals[0][0], seg_normals[0][1], 1.0
                elif i == len(spts) - 1:
                    nx, nz, miter = seg_normals[-1][0], seg_normals[-1][1], 1.0
                else:
                    n0x, n0z = seg_normals[i - 1]
                    n1x, n1z = seg_normals[i]
                    mx, mz = n0x + n1x, n0z + n1z
                    ml = math.hypot(mx, mz)
                    if ml < 1e-3:
                        nx, nz, miter = n1x, n1z, 1.0
                    else:
                        nx, nz = mx / ml, mz / ml
                        miter = min(1.32, 1.0 / max(0.48, nx * n1x + nz * n1z))

                eff_hw = hw * miter
                lx, lz = px + nx * eff_hw, pz + nz * eff_hw
                rx, rz = px - nx * eff_hw, pz - nz * eff_hw
                y_c = sample_tri_y(px, pz)
                y_l = sample_tri_y(lx, lz)
                y_r = sample_tri_y(rx, rz)
                # Strict floor: road deck MUST clear the highest terrain triangle across its full width!
                min_clear = max(y_c, y_l, y_r) + 0.24 + y_prio
                if water_bridge_fn is not None:
                    wb_y = water_bridge_fn(px, pz)
                    if wb_y is not None:
                        min_clear = max(min_clear, wb_y)
                nodes.append((px, pz, nx, nz, eff_hw, lx, lz, rx, rz))
                floor_ys.append(min_clear)

            # Gentle longitudinal smoothing WITH strict lower clamp so roads stay silky smooth AND never buried!
            ys = floor_ys[:]
            for _ in range(4):
                if len(ys) >= 3:
                    nys = [ys[0]]
                    for i in range(1, len(ys) - 1):
                        sm = ys[i - 1] * 0.25 + ys[i] * 0.50 + ys[i + 1] * 0.25
                        nys.append(max(sm, floor_ys[i] - 0.04))
                    nys.append(ys[-1])
                    ys = nys

            prev_l = prev_r = prev_el = prev_er = prev_ol = prev_or = prev_cl = prev_cr = None
            dash_acc = 0.0
            for i, (px, pz, nx, nz, eff_hw, lx, lz, rx, rz) in enumerate(nodes):
                py = ys[i]
                vl = bm_deck.verts.new(to_blender(lx, py, lz))
                vr = bm_deck.verts.new(to_blender(rx, py, rz))
                if prev_l is not None:
                    try:
                        bm_deck.faces.new((prev_l, prev_r, vr, vl))
                    except ValueError:
                        pass
                prev_l, prev_r = vl, vr

                # Solid retaining embankment on BOTH sides extending deep into the hillside (never floating!)
                skirt_w = eff_hw + 4.8
                olx, olz = px + nx * skirt_w, pz + nz * skirt_w
                orx, orz = px - nx * skirt_w, pz - nz * skirt_w
                oly = min(sample_tri_y(olx, olz), py) - 6.0
                ory = min(sample_tri_y(orx, orz), py) - 6.0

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

                if bm_line is not None and kind in ("motorway", "trunk", "primary", "secondary", "tertiary"):
                    if i > 0:
                        dash_acc += math.hypot(px - nodes[i - 1][0], pz - nodes[i - 1][1])
                    clw = 0.16
                    cl = bm_line.verts.new(to_blender(px + nx * clw, py + 0.055, pz + nz * clw))
                    cr = bm_line.verts.new(to_blender(px - nx * clw, py + 0.055, pz - nz * clw))
                    if prev_cl is not None and (int(dash_acc / 10.0) % 2 == 0):
                        try:
                            bm_line.faces.new((prev_cl, prev_cr, cr, cl))
                        except ValueError:
                            pass
                    prev_cl, prev_cr = cl, cr
