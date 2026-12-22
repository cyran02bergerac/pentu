"""
Pentu — Puy-Saint-Vincent (05, Hautes-Alpes / Ecrins) Primitive Massif Generator for Blender
Models the real tiered massif layout of Puy-Saint-Vincent with clean primitive shapes:
  - La Pendine (2700 m) summit ridge & steep freeride face
  - Crete des Bans (2278 m) panoramic ridge & wide bowl
  - Secteur 2000 m : Snowpark (kickers + rails), Boardercross / Halfpipe, Piste Les Rhodos
  - PSV 1800 m (Les Pres) intermediate residence terrace
  - PSV 1600 m (Front de Neige) heart of the resort + Lift 2 base + Snowmobile
  - PSV 1400 m (Station 1400 / Les Alberts) wooded base village + Main Gondola + 3 Snowmobiles

Generates:
  - blender/mountain.blend  (editable Blender file)
  - assets/mountain.glb     (runtime GLB loaded directly by mountain-park.html)

Run headless:
  blender --background --python blender/generate_mountain.py
"""

import os
import math
import json
import bpy
import bmesh
from mathutils import Vector, Matrix

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
BLEND_OUT = os.path.join(SCRIPT_DIR, "mountain.blend")
GLB_OUT = os.path.join(REPO_ROOT, "assets", "mountain.glb")

os.makedirs(os.path.dirname(GLB_OUT), exist_ok=True)


# ============================================================
# COORDINATE HELPER: Game (Three.js Y-up) -> Blender (Z-up)
# glTF export with export_yup=True maps:
#   glTF_X =  Blender_X
#   glTF_Y =  Blender_Z (height)
#   glTF_Z = -Blender_Y (downhill)
# ============================================================
def to_blender(x, y_up, z_downhill):
    return Vector((x, -z_downhill, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def gauss2d(x, z, cx, cz, sx, sz):
    dx = (x - cx) / sx
    dz = (z - cz) / sz
    return math.exp(-(dx * dx + dz * dz))


# ============================================================
# PUY-SAINT-VINCENT MASSIF DIMENSIONS & FEATURES
# Real altitudes 1400m -> 2700m (1300m real drop) scaled smoothly
# to 460m playable vertical drop across ~2050m downhill length:
#   Real Altitude (m) = 1380 + y * 2.75
#   y = 7m   -> ~1400m (PSV 1400 Village Bas)
#   y = 80m  -> ~1600m (PSV 1600 Front de Neige)
#   y = 152m -> ~1800m (PSV 1800 Les Pres)
#   y = 225m -> ~2000m (Secteur 2000 Snowpark & Rhodos)
#   y = 326m -> ~2278m (Crete des Bans)
#   y = 480m -> ~2700m (Sommet La Pendine)
# ============================================================
MOUNTAIN_HALF_W = 280.0
Z_MIN = -60.0
Z_MAX = 2060.0

KICKERS = [
    # High altitude Pendine / Crete des Bans natural senders
    {"name": "Kicker_01_PendineLip",  "x": -18.0, "z": 310.0,  "w": 20.0, "len": 26.0, "h": 6.4,  "color": (0.94, 0.27, 0.27, 1.0)},
    {"name": "Kicker_02_BansBigAir",  "x": 22.0,  "z": 540.0,  "w": 24.0, "len": 34.0, "h": 10.5, "color": (0.94, 0.27, 0.27, 1.0)},

    # Secteur 2000 Snowpark (between Rhodos & La Combe!)
    {"name": "Kicker_03_Park2000_S",  "x": -4.0,  "z": 740.0,  "w": 16.0, "len": 20.0, "h": 4.4,  "color": (0.22, 0.74, 0.97, 1.0)},
    {"name": "Kicker_04_Park2000_M",  "x": -18.0, "z": 865.0,  "w": 18.0, "len": 24.0, "h": 5.8,  "color": (0.98, 0.45, 0.09, 1.0)},
    {"name": "Kicker_05_Park2000_L",  "x": 6.0,   "z": 1005.0, "w": 20.0, "len": 28.0, "h": 7.6,  "color": (0.94, 0.27, 0.27, 1.0)},

    # Rhodos side booter & 1600 / 1400 return hits
    {"name": "Kicker_06_RhodosHip",   "x": 86.0,  "z": 910.0,  "w": 17.0, "len": 22.0, "h": 5.2,  "color": (0.22, 0.74, 0.97, 1.0)},
    {"name": "Kicker_07_PresJump",    "x": 14.0,  "z": 1335.0, "w": 18.0, "len": 24.0, "h": 5.8,  "color": (0.98, 0.45, 0.09, 1.0)},
    {"name": "Kicker_08_1600Finale",  "x": -8.0,  "z": 1695.0, "w": 20.0, "len": 26.0, "h": 6.4,  "color": (0.96, 0.62, 0.04, 1.0)},
]

RAILS = [
    {"name": "Box_01_Park2000",   "x0": 14.0,  "z0": 790.0,  "x1": 14.0,  "z1": 832.0,  "hOff": 0.75, "width": 1.7,  "color": (0.98, 0.80, 0.08, 1.0), "isBox": True},
    {"name": "Rail_01_Park2000",  "x0": -8.0,  "z0": 920.0,  "x1": -4.0,  "z1": 968.0,  "hOff": 1.15, "width": 0.35, "color": (0.94, 0.27, 0.27, 1.0), "isBox": False},
    {"name": "Rail_02_Combe",     "x0": 24.0,  "z0": 1065.0, "x1": 20.0,  "z1": 1118.0, "hOff": 1.25, "width": 0.35, "color": (0.22, 0.74, 0.97, 1.0), "isBox": False},
    {"name": "Box_02_1800",       "x0": -18.0, "z0": 1245.0, "x1": -18.0, "z1": 1288.0, "hOff": 0.85, "width": 1.8,  "color": (0.13, 0.77, 0.37, 1.0), "isBox": True},
    {"name": "Rail_03_1600Front", "x0": 22.0,  "z0": 1445.0, "x1": 18.0,  "z1": 1490.0, "hOff": 1.15, "width": 0.35, "color": (0.98, 0.45, 0.09, 1.0), "isBox": False},
    {"name": "Rail_04_1400Run",   "x0": 12.0,  "z0": 1745.0, "x1": 8.0,   "z1": 1795.0, "hOff": 1.15, "width": 0.35, "color": (0.94, 0.27, 0.27, 1.0), "isBox": False},
]


def get_base_height(x, z):
    """
    Authentic tiered Puy-Saint-Vincent massif profile:
      - La Pendine (2700m, z=0..240) steep iconic summit & rocky peak crest
      - Crete des Bans (2278m, z=380..620) prominent right-center alpine shoulder
      - Secteur 2000 Bowl & Snowpark (z=650..1120) + carved Boardercross/Halfpipe
      - PSV 1800 Les Pres terrace (x=+70..+155, z=1140..1300)
      - PSV 1600 Front de Neige central plateau (x=-45..+85, z=1460..1580)
      - PSV 1400 Station Basse / Les Alberts village plaza (z=1830..2040)
    """
    # 1. Overall Puy-Saint-Vincent alpine drop from Pendine (y ~ 480) to PSV 1400 (y ~ 7)
    if z < 0.0:
        # Steep back-wall crest of La Pendine rising behind summit
        y = 480.0 + (-z) * 0.55
    else:
        z_eff = min(z, 1860.0)
        # Base average slope (~24.5% average grade across the 1300m drop)
        y = 480.0 - z_eff * 0.242
        # Steep upper Pendine black face (z = 40..320)
        y -= 32.0 * smoothstep(40.0, 320.0, z_eff)
        # Mid-mountain pitch below Secteur 2000 down to 1600 (z = 1040..1460)
        y -= 18.0 * smoothstep(1040.0, 1460.0, z_eff)
        # Gentle flattening into PSV 1400 village plaza (z = 1790..1875)
        plaza_1400 = smoothstep(1790.0, 1875.0, z)
        y = y * (1.0 - plaza_1400) + 7.5 * plaza_1400

    # 2. Iconic Puy-Saint-Vincent Massif Topography
    #    - Pic de la Pendine peak mass rising on upper-left/center (x = -55, z = -10)
    y += 52.0 * gauss2d(x, z, -65.0, -15.0, 95.0, 120.0)
    #    - Crete des Bans shoulder ridge on right-upper flank (x = +95, z = 470)
    y += 42.0 * gauss2d(x, z, 115.0, 470.0, 95.0, 170.0)
    #    - Vallon de Narreyroux / outer Ecrins amphitheater walls framing left & right flanks
    village_open = 1.0 - smoothstep(1760.0, 1875.0, z)
    left_wall = (max(0.0, -x - 95.0) / 115.0) ** 2.0 * 68.0 * (0.25 + 0.75 * village_open)
    right_wall = (max(0.0, x - 115.0) / 115.0) ** 2.0 * 58.0 * (0.25 + 0.75 * village_open)
    y += left_wall + right_wall

    #    - Gentle natural alpine bowl & ridges (kept smooth on main pistes & villages)
    piste_mask = smoothstep(32.0, 95.0, abs(x))
    organic = (
        math.sin(x * 0.022 + z * 0.010) * 6.5
        + math.cos(x * 0.048 - z * 0.018) * 2.8
        + math.sin(z * 0.015) * 2.2 * (1.0 - piste_mask * 0.5)
    )
    y += organic * (0.18 + 0.82 * piste_mask) * village_open

    # 3. Sculpted Resort Terraces (authentic PSV 2700 / 1800 / 1600 plateaus!)
    #    - Summit Gondola Deck at Pendine (x = -10..+25, z = 25..75)
    pendine_deck = gauss2d(x, z, 5.0, 48.0, 36.0, 26.0)
    if pendine_deck > 0.01:
        y = y * (1.0 - pendine_deck * 0.78) + 468.0 * (pendine_deck * 0.78)

    #    - PSV 1800 Les Pres residence shelf (right flank: x = +98, z = 1210)
    shelf_1800 = gauss2d(x, z, 98.0, 1210.0, 44.0, 58.0)
    if shelf_1800 > 0.01:
        y = y * (1.0 - shelf_1800 * 0.75) + 153.0 * (shelf_1800 * 0.75)

    #    - PSV 1600 Front de Neige central plateau (x = +12, z = 1525)
    shelf_1600 = gauss2d(x, z, 12.0, 1525.0, 62.0, 52.0)
    if shelf_1600 > 0.01:
        y = y * (1.0 - shelf_1600 * 0.82) + 82.0 * (shelf_1600 * 0.82)

    # 4. Sculpted Boardercross / Halfpipe in Secteur 2000 (left-center canyon: x = -52, z = 760..1120)
    pipe_mask = smoothstep(750.0, 800.0, z) * (1.0 - smoothstep(1080.0, 1135.0, z))
    if pipe_mask > 0.001:
        px = x - (-56.0)
        d = abs(px)
        pipe_hw = 23.0
        flat_b = 6.5
        if d < pipe_hw:
            wt = clamp((d - flat_b) / (pipe_hw - flat_b), 0.0, 1.0)
            pipe_y = (wt ** 2.3) * 9.8 - 6.0
        else:
            dt_outer = smoothstep(pipe_hw, pipe_hw + 18.0, d)
            pipe_y = (1.0 - dt_outer) * 3.8
        y += pipe_y * pipe_mask

    return y


def eval_kicker_lift(k, x, z):
    dx = abs(x - k["x"])
    half_w = k["w"] * 0.5
    if dx > half_w + 3.0:
        return 0.0
    z_start = k["z"] - k["len"]
    z_lip = k["z"]
    z_back = k["z"] + 4.0
    if z < z_start or z > z_back:
        return 0.0
    side_mask = 1.0 - smoothstep(half_w - 1.0, half_w + 2.5, dx)
    if z <= z_lip:
        t = (z - z_start) / k["len"]
        return k["h"] * t * t * side_mask
    else:
        t = (z - z_lip) / (z_back - z_lip)
        return k["h"] * ((1.0 - t) ** 2.8) * side_mask


def get_surface_height(x, z):
    y = get_base_height(x, z)
    for k in KICKERS:
        lift = eval_kicker_lift(k, x, z)
        if lift > 0.0:
            y += lift
    return y


def get_surface_normal(x, z):
    e = 0.30
    hL = get_surface_height(x - e, z)
    hR = get_surface_height(x + e, z)
    hD = get_surface_height(x, z - e)
    hU = get_surface_height(x, z + e)
    v = Vector((hL - hR, 2.0 * e, hD - hU))
    v.normalize()
    return v


# ============================================================
# BLENDER HELPERS
# ============================================================
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    return scene


def make_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def make_material(name, color, roughness=0.75, metallic=0.0, emission=None, use_vcol=False):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 1.4
        if use_vcol:
            vcol_node = nt.nodes.new("ShaderNodeVertexColor")
            vcol_node.layer_name = "Color"
            nt.links.new(vcol_node.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def create_box(name, col, center_game, size_game, mat, rot_z_rad=0.0):
    sx, sy, sz = size_game
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sz, sy), verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = to_blender(*center_game)
    if rot_z_rad:
        obj.rotation_euler = (0.0, 0.0, rot_z_rad)
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_cylinder_between(name, col, p0_game, p1_game, radius, segments, mat):
    a = to_blender(*p0_game)
    b = to_blender(*p1_game)
    diff = b - a
    length = diff.length
    if length < 1e-4:
        return None
    mid = (a + b) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segments,
        radius1=radius, radius2=radius, depth=length
    )
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = mid
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(diff.normalized())
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_empty(name, col, pos_game, extra_props=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = 'PLAIN_AXES'
    obj.empty_display_size = 2.0
    obj.location = to_blender(*pos_game)
    if extra_props:
        for k, v in extra_props.items():
            obj[k] = v
    link_obj(obj, col)
    return obj


def create_chalet(name, col, cx, cz, w, h, d, mat_wood, mat_roof, mat_win):
    cy = get_surface_height(cx, cz)
    create_box(f"{name}_Walls", col, (cx, cy + h * 0.5 - 0.8, cz), (w, h + 1.6, d), mat_wood)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=max(w, d) * 0.82, radius2=0.0, depth=h * 0.72)
    mesh_roof = bpy.data.meshes.new(f"{name}_Roof")
    bm.to_mesh(mesh_roof)
    bm.free()
    obj_roof = bpy.data.objects.new(f"{name}_Roof", mesh_roof)
    obj_roof.location = to_blender(cx, cy + h + h * 0.34, cz)
    obj_roof.rotation_euler = (0.0, 0.0, math.pi / 4.0)
    obj_roof.data.materials.append(mat_roof)
    link_obj(obj_roof, col)

    for wx in (-w * 0.28, 0.0, w * 0.28):
        create_box(f"{name}_Win_{wx:.1f}", col, (cx + wx, cy + h * 0.52, cz - d * 0.51), (w * 0.14, h * 0.28, 0.3), mat_win)


# ============================================================
# BUILD PUY-SAINT-VINCENT MASSIF
# ============================================================
def build_terrain_mesh(col, mat_terrain):
    seg_x = 112
    seg_z = 290
    width = MOUNTAIN_HALF_W * 2.0
    length = Z_MAX - Z_MIN

    bm = bmesh.new()
    grid = []
    for iz in range(seg_z + 1):
        row = []
        z = Z_MIN + (iz / seg_z) * length
        for ix in range(seg_x + 1):
            x = -MOUNTAIN_HALF_W + (ix / seg_x) * width
            y = get_base_height(x, z)
            row.append(bm.verts.new(to_blender(x, y, z)))
        grid.append(row)

    for iz in range(seg_z):
        for ix in range(seg_x):
            bm.faces.new((grid[iz][ix], grid[iz + 1][ix], grid[iz + 1][ix + 1], grid[iz][ix + 1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Mountain_Terrain")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    vcol = mesh.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')

    def vert_color(x, z):
        nrm = get_surface_normal(x, z)
        r, g, b = 0.96, 0.98, 1.00

        # Groomed Snowpark 2000 & central Combe pistes
        if abs(x) < 34.0 and 180.0 < z < 1790.0:
            r = r * 0.68 + 0.87 * 0.32
            g = g * 0.68 + 0.94 * 0.32
            b = b * 0.68 + 1.00 * 0.32

        # Blue piste "Les Rhodos" winding down the right flank (x ~ +72..+95)
        rhodos_x = 76.0 + math.sin(z * 0.006) * 20.0
        if abs(x - rhodos_x) < 16.0 and 380.0 < z < 1520.0:
            r, g, b = 0.88, 0.94, 1.00

        # Boardercross / Halfpipe ice & coping lines (x = -56, z = 755..1125)
        if 755.0 < z < 1125.0 and abs(x - (-56.0)) < 25.0:
            r, g, b = 0.83, 0.93, 1.00
            if abs(abs(x - (-56.0)) - 21.5) < 1.8:
                r, g, b = 0.22, 0.72, 0.97

        # Village snow plateaus (1400, 1600, 1800)
        if z > 1825.0 and abs(x) < 95.0:
            r, g, b = 0.92, 0.95, 0.98

        # Exposed rocky Ecrins cliffs on steep slopes & upper Pendine peak
        steep = 1.0 - nrm.y
        if (steep > 0.21 and abs(x) > 55.0) or (steep > 0.25 and z < 260.0):
            t = clamp((steep - 0.20) * 4.5, 0.0, 0.88)
            r = r * (1.0 - t) + 0.44 * t
            g = g * (1.0 - t) + 0.49 * t
            b = b * (1.0 - t) + 0.57 * t

        grain = math.sin(x * 0.22) * math.cos(z * 0.22) * 0.015
        return (clamp(r + grain, 0.0, 1.0), clamp(g + grain, 0.0, 1.0), clamp(b + grain, 0.0, 1.0), 1.0)

    verts = mesh.vertices
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            v = verts[mesh.loops[loop_idx].vertex_index]
            vcol.data[loop_idx].color = vert_color(v.co.x, -v.co.y)

    obj = bpy.data.objects.new("Mountain_Terrain", mesh)
    obj.data.materials.append(mat_terrain)
    link_obj(obj, col)
    return obj


def build_kickers(col_terrain, col_props, mat_snow, mat_pole):
    for k in KICKERS:
        seg_x, seg_z = 12, 18
        kW, kL = k["w"] + 6.5, k["len"] + 6.5
        z0 = k["z"] - k["len"] - 1.5
        x0 = k["x"] - kW * 0.5

        bm = bmesh.new()
        grid = []
        for iz in range(seg_z + 1):
            row = []
            z = z0 + (iz / seg_z) * kL
            for ix in range(seg_x + 1):
                x = x0 + (ix / seg_x) * kW
                y = get_surface_height(x, z) + 0.05
                row.append(bm.verts.new(to_blender(x, y, z)))
            grid.append(row)

        for iz in range(seg_z):
            for ix in range(seg_x):
                bm.faces.new((grid[iz][ix], grid[iz + 1][ix], grid[iz + 1][ix + 1], grid[iz][ix + 1]))

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(k["name"])
        bm.to_mesh(mesh)
        bm.free()
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

        obj = bpy.data.objects.new(k["name"], mesh)
        obj.data.materials.append(mat_snow)
        link_obj(obj, col_terrain)

        accent = make_material(f"Mat_{k['name']}", k["color"], roughness=0.4)
        lip_yL = get_surface_height(k["x"] - k["w"] * 0.48, k["z"] - 0.3) + 0.16
        lip_yR = get_surface_height(k["x"] + k["w"] * 0.48, k["z"] - 0.3) + 0.16
        create_cylinder_between(
            f"{k['name']}_Lip", col_props,
            (k["x"] - k["w"] * 0.48, lip_yL, k["z"] - 0.3),
            (k["x"] + k["w"] * 0.48, lip_yR, k["z"] - 0.3),
            0.24, 6, accent
        )
        for side in (-1.0, 1.0):
            fx = k["x"] + side * (k["w"] * 0.5 + 1.3)
            fz = k["z"] - 0.6
            fy = get_surface_height(fx, fz)
            create_cylinder_between(f"{k['name']}_Pole_{'L' if side < 0 else 'R'}", col_props, (fx, fy - 0.3, fz), (fx, fy + 4.4, fz), 0.10, 6, mat_pole)
            create_box(f"{k['name']}_Flag_{'L' if side < 0 else 'R'}", col_props, (fx + side * 0.85, fy + 3.9, fz), (1.6, 0.85, 0.08), accent)


def build_rails(col_props, mat_leg):
    rail_meta = []
    for r in RAILS:
        y0 = get_surface_height(r["x0"], r["z0"]) + r["hOff"]
        y1 = get_surface_height(r["x1"], r["z1"]) + r["hOff"]
        mat_r = make_material(f"Mat_{r['name']}", r["color"], roughness=0.28, metallic=0.65)

        if r["isBox"]:
            p0 = Vector((r["x0"], y0, r["z0"]))
            p1 = Vector((r["x1"], y1, r["z1"]))
            mid = (p0 + p1) * 0.5
            length = (p1 - p0).length
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(r["width"], length, 0.36), verts=bm.verts)
            mesh = bpy.data.meshes.new(r["name"])
            bm.to_mesh(mesh)
            bm.free()
            obj = bpy.data.objects.new(r["name"], mesh)
            obj.location = to_blender(mid.x, mid.y, mid.z)
            bdir = (to_blender(p1.x, p1.y, p1.z) - to_blender(p0.x, p0.y, p0.z)).normalized()
            obj.rotation_mode = 'QUATERNION'
            obj.rotation_quaternion = Vector((0, 1, 0)).rotation_difference(bdir)
            obj.data.materials.append(mat_r)
            link_obj(obj, col_props)
        else:
            create_cylinder_between(r["name"], col_props, (r["x0"], y0, r["z0"]), (r["x1"], y1, r["z1"]), 0.15, 8, mat_r)

        dist = math.hypot(r["x1"] - r["x0"], r["z1"] - r["z0"])
        leg_n = max(2, int(dist / 14) + 1)
        for i in range(leg_n):
            t = i / (leg_n - 1)
            lx = r["x0"] + (r["x1"] - r["x0"]) * t
            lz = r["z0"] + (r["z1"] - r["z0"]) * t
            ly_top = y0 + (y1 - y0) * t
            ly_bot = get_surface_height(lx, lz) - 0.5
            create_cylinder_between(f"{r['name']}_Leg_{i}", col_props, (lx, ly_bot, lz), (lx, ly_top, lz), 0.11, 6, mat_leg)

        rail_meta.append({
            "name": r["name"],
            "p0": [r["x0"], y0, r["z0"]],
            "p1": [r["x1"], y1, r["z1"]],
            "width": r["width"],
            "isBox": r["isBox"]
        })
    return rail_meta


def build_gondola_line(col, prefix, name, base_xy, summit_xy, pylon_coords, roof_color, cabin_palette, cabin_count):
    mat_steel = make_material(f"Mat_{prefix}_Steel", (0.24, 0.29, 0.37, 1.0), roughness=0.4, metallic=0.7)
    mat_roof  = make_material(f"Mat_{prefix}_Roof", roof_color, roughness=0.45)
    mat_wood  = make_material(f"Mat_{prefix}_Wood", (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_glass = make_material(f"Mat_{prefix}_Glass", (0.55, 0.82, 0.98, 1.0), roughness=0.15, metallic=0.2)
    mat_cable = make_material(f"Mat_{prefix}_Cable", (0.12, 0.14, 0.18, 1.0), roughness=0.5, metallic=0.8)
    mat_pad   = make_material(f"Mat_{prefix}_Pad", (0.14, 0.80, 0.44, 1.0), roughness=0.5, emission=(0.14, 0.80, 0.44, 1.0))

    bx, bz = base_xy
    sx, sz = summit_xy
    by = get_surface_height(bx, bz)
    sy = get_surface_height(sx, sz)

    # Lower & Upper Stations
    for tag, x, y, z, pad_dx in [("Base", bx, by, bz, 4.5), ("Top", sx, sy, sz, -4.5 if sx > 0 else 4.5)]:
        create_box(f"{prefix}_{tag}_Deck", col, (x, y + 0.25, z), (14.0, 0.8, 18.0), mat_wood)
        create_box(f"{prefix}_{tag}_Pad",  col, (x + pad_dx, y + 0.65, z + 2.0), (4.8, 0.14, 7.5), mat_pad)
        create_box(f"{prefix}_{tag}_Roof", col, (x, y + 6.4, z), (15.5, 1.0, 20.0), mat_roof)
        for cx in (-6.2, 6.2):
            for cz in (-8.0, 8.0):
                create_box(f"{prefix}_{tag}_Col_{cx}_{cz}", col, (x + cx, y + 3.2, z + cz), (0.7, 6.2, 0.7), mat_steel)
        create_box(f"{prefix}_{tag}_Booth", col, (x - pad_dx, y + 2.4, z + 3.0), (3.5, 3.8, 5.5), mat_glass)

    center_nodes = [[bx, by + 4.3, bz]]
    for idx, (px, pz, ph) in enumerate(pylon_coords):
        py = get_surface_height(px, pz)
        top_y = py + ph
        create_cylinder_between(f"{prefix}_Pylon_{idx+1:02d}_Mast", col, (px, py - 2.0, pz), (px, top_y, pz), 0.55, 8, mat_steel)
        create_box(f"{prefix}_Pylon_{idx+1:02d}_Arm", col, (px, top_y, pz), (7.2, 0.65, 0.75), mat_steel)
        create_box(f"{prefix}_Pylon_{idx+1:02d}_Cap", col, (px, top_y + 0.55, pz), (1.4, 0.5, 1.0), mat_roof)
        center_nodes.append([px, top_y, pz])
    center_nodes.append([sx, sy + 4.3, sz])

    off = 2.8
    up_nodes = [[n[0] + off, n[1], n[2]] for n in center_nodes]
    down_nodes = [[n[0] - off, n[1], n[2]] for n in reversed(center_nodes)]

    for i in range(len(up_nodes) - 1):
        create_cylinder_between(f"{prefix}_CableUp_{i:02d}", col, up_nodes[i], up_nodes[i + 1], 0.09, 5, mat_cable)
        create_cylinder_between(f"{prefix}_CableDn_{i:02d}", col, down_nodes[i], down_nodes[i + 1], 0.09, 5, mat_cable)

    return {
        "id": prefix,
        "name": name,
        "baseStation": [bx + 4.5, by + 0.5, bz + 2.0],
        "summitStation": [sx + (-4.5 if sx > 0 else 4.5), sy + 0.5, sz + 2.0],
        "exitSummitPos": [sx + (-10.0 if sx > 0 else 12.0), get_surface_height(sx + (-10.0 if sx > 0 else 12.0), sz + 14.0), sz + 14.0],
        "exitBasePos": [bx + 12.0, get_surface_height(bx + 12.0, bz + 12.0), bz + 12.0],
        "upNodes": up_nodes,
        "downNodes": down_nodes,
        "palette": cabin_palette,
        "cabinCount": cabin_count
    }


def build_psv_villages_and_nature(col_props):
    mat_wood = make_material("Mat_Chalet_Wood", (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_stone = make_material("Mat_Res_Stone", (0.76, 0.72, 0.66, 1.0), roughness=0.85)
    mat_roof = make_material("Mat_Chalet_Roof", (0.95, 0.97, 1.0, 1.0), roughness=0.8)
    mat_win  = make_material("Mat_Chalet_Win", (1.0, 0.92, 0.45, 1.0), roughness=0.2, emission=(1.0, 0.72, 0.15, 1.0))
    mat_banner = make_material("Mat_Start_Banner", (1.0, 0.42, 0.20, 1.0), roughness=0.45)
    mat_pad = make_material("Mat_Moto_Pad", (0.98, 0.55, 0.12, 1.0), roughness=0.55)

    obstacles = []

    # ---- PENDINE 2700 SUMMIT START ARCH ----
    gz = 82.0
    gy = get_surface_height(0.0, gz)
    for gx in (-8.0, 8.0):
        create_box(f"Pendine_Gate_{'L' if gx < 0 else 'R'}", col_props, (gx, get_surface_height(gx, gz) + 3.1, gz), (0.7, 6.5, 0.7), mat_wood)
    create_box("Pendine_Gate_Banner", col_props, (0.0, gy + 5.9, gz), (17.2, 1.4, 0.55), mat_banner)

    # ---- PSV 1400 VILLAGE BAS (z ~ 1880..1950) ----
    create_chalet("PSV1400_Chalet_Main", col_props, 36.0, 1910.0, 22.0, 8.5, 14.0, mat_wood, mat_roof, mat_win)
    create_chalet("PSV1400_Chalet_East", col_props, 64.0, 1900.0, 16.0, 7.0, 12.0, mat_wood, mat_roof, mat_win)
    create_chalet("PSV1400_Chalet_West", col_props, -66.0, 1915.0, 16.0, 7.2, 12.0, mat_wood, mat_roof, mat_win)
    obstacles.extend([
        {"x": 36.0, "z": 1910.0, "r": 12.5, "type": "chalet"},
        {"x": 64.0, "z": 1900.0, "r": 9.5,  "type": "chalet"},
        {"x": -66.0,"z": 1915.0, "r": 9.5,  "type": "chalet"},
    ])
    # Snowmobile parking pad at PSV 1400
    create_box("Snowmobile_Pad_1400", col_props, (18.0, get_surface_height(18.0, 1878.0) + 0.08, 1878.0), (19.0, 0.16, 8.5), mat_pad)

    # ---- PSV 1600 FRONT DE NEIGE (z ~ 1515..1560) ----
    create_chalet("PSV1600_Residence_A", col_props, 54.0, 1540.0, 26.0, 12.0, 14.0, mat_stone, mat_roof, mat_win)
    create_chalet("PSV1600_Chalet_B",    col_props, 22.0, 1555.0, 16.0, 8.0,  11.0, mat_wood,  mat_roof, mat_win)
    obstacles.extend([
        {"x": 54.0, "z": 1540.0, "r": 14.0, "type": "chalet"},
        {"x": 22.0, "z": 1555.0, "r": 9.5,  "type": "chalet"},
    ])
    create_box("Snowmobile_Pad_1600", col_props, (10.0, get_surface_height(10.0, 1515.0) + 0.08, 1515.0), (10.0, 0.16, 7.0), mat_pad)

    # ---- PSV 1800 LES PRES TERRACE (x ~ +105, z ~ 1215) ----
    create_chalet("PSV1800_LesPres_A", col_props, 108.0, 1215.0, 24.0, 11.0, 13.0, mat_stone, mat_roof, mat_win)
    create_chalet("PSV1800_LesPres_B", col_props, 132.0, 1235.0, 16.0, 8.0,  11.0, mat_wood,  mat_roof, mat_win)
    obstacles.extend([
        {"x": 108.0, "z": 1215.0, "r": 13.0, "type": "chalet"},
        {"x": 132.0, "z": 1235.0, "r": 9.5,  "type": "chalet"},
    ])

    # ---- DENSE MELEZE / PINE FOREST (Below treeline ~2100m, i.e., z > 660 — authentic Puy-Saint-Vincent!) ----
    mat_trunk = make_material("Mat_Meleze_Trunk", (0.36, 0.23, 0.13, 1.0), roughness=0.92)
    mat_fol   = make_material("Mat_Meleze_Fol",   (0.11, 0.34, 0.19, 1.0), roughness=0.85)
    mat_cap   = make_material("Mat_Meleze_Cap",   (0.94, 0.96, 0.99, 1.0), roughness=0.80)
    mat_rock  = make_material("Mat_Ecrins_Rock",  (0.41, 0.47, 0.55, 1.0), roughness=0.92)

    bm_trunks, bm_fol, bm_caps, bm_rocks = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()

    seed = 5052700
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    for _ in range(440):
        # Authentic alpine treeline: trees thrive below ~2100m (z > 640), sparse above!
        z = 620.0 + rand() * 1340.0
        x = (rand() - 0.5) * 490.0

        # Keep central piste/snowpark corridor, Rhodos piste, Halfpipe, Gondola lines & village plazas clear!
        if abs(x) < 36.0:
            x = (-1.0 if x < 0 else 1.0) * (40.0 + rand() * 165.0)
        rhodos_x = 76.0 + math.sin(z * 0.006) * 20.0
        if abs(x - rhodos_x) < 18.0 and z < 1550.0:
            continue
        if abs(x - (-56.0)) < 28.0 and 740.0 < z < 1140.0:
            continue
        # Keep gondola corridors clear
        if abs(x - (-34.0)) < 14.0 or abs(x - 42.0) < 14.0:
            continue
        # Keep villages 1400, 1600, 1800 plazas clear
        if z > 1800.0 and abs(x) < 88.0:
            continue
        if 1450.0 < z < 1600.0 and -25.0 < x < 80.0:
            continue
        if 1150.0 < z < 1290.0 and 72.0 < x < 150.0:
            continue

        blocked = False
        for k in KICKERS:
            if abs(x - k["x"]) < k["w"] * 0.8 + 8.0 and abs(z - k["z"]) < k["len"] + 16.0:
                blocked = True
                break
        if blocked:
            continue

        s = 0.82 + rand() * 0.90
        y = get_surface_height(x, z)
        rot_z = rand() * math.pi * 2.0

        def add_cone(bm_t, cx_g, cy_g, cz_g, r1, r2, h, segs=5):
            mx = Matrix.Translation(to_blender(cx_g, cy_g, cz_g)) @ Matrix.Rotation(rot_z, 4, 'Z')
            bmesh.ops.create_cone(bm_t, cap_ends=True, segments=segs, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=mx)

        add_cone(bm_trunks, x, y + 1.1 * s, z, 0.45, 0.30, 2.6, 5)
        add_cone(bm_fol,    x, y + 3.9 * s, z, 2.6,  0.15, 5.2, 5)
        add_cone(bm_fol,    x, y + 6.6 * s, z, 1.95, 0.10, 4.3, 5)
        add_cone(bm_caps,   x, y + 8.5 * s, z, 1.28, 0.02, 2.7, 5)
        obstacles.append({"x": round(x, 1), "z": round(z, 1), "r": round(1.05 * s, 2), "type": "tree"})

    # High-altitude Ecrins alpine boulders (mostly above treeline + rocky edges)
    for _ in range(90):
        z = 40.0 + rand() * 1720.0
        x = (rand() - 0.5) * 470.0
        if abs(x) < 42.0 or abs(x - (-34.0)) < 12.0 or abs(x - 42.0) < 12.0:
            continue
        s = 1.0 + rand() * 2.2
        y = get_surface_height(x, z)
        mx = (
            Matrix.Translation(to_blender(x, y + s * 0.4, z))
            @ Matrix.Rotation(rand() * 3.14, 4, 'X')
            @ Matrix.Rotation(rand() * 3.14, 4, 'Z')
            @ Matrix.Diagonal((s * 1.25, s, s * 0.85, 1.0))
        )
        bmesh.ops.create_icosphere(bm_rocks, subdivisions=1, radius=1.4, matrix=mx)
        obstacles.append({"x": round(x, 1), "z": round(z, 1), "r": round(1.4 * s, 2), "type": "rock"})

    for name, bm_src, mat in [
        ("Forest_Melezes_Trunks", bm_trunks, mat_trunk),
        ("Forest_Melezes_Foliage", bm_fol, mat_fol),
        ("Forest_Melezes_Caps", bm_caps, mat_cap),
        ("Ecrins_Rocks", bm_rocks, mat_rock),
    ]:
        mesh = bpy.data.meshes.new(name)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_props)

    # Dramatic Parc National des Ecrins Horizon Peaks (Pelvoux / Barre des Ecrins!)
    mat_peak_rock = make_material("Mat_Ecrins_PeakRock", (0.40, 0.49, 0.61, 1.0), roughness=0.95)
    mat_peak_snow = make_material("Mat_Ecrins_PeakSnow", (0.88, 0.94, 0.99, 1.0), roughness=0.88)
    bm_pr, bm_ps = bmesh.new(), bmesh.new()
    peaks = [
        (-520, 220, 260, 260, 420),
        (560,  200, 400, 280, 430),
        (-560, 90,  1120, 290, 440),
        (590,  60,  1280, 300, 450),
        (-340, -90, 2620, 360, 520),
        (280,  -80, 2720, 380, 560),
        (0,    -100, 2840, 420, 540),
        (-280, 360, -520, 320, 520),  # Mont Pelvoux silhouette!
        (240,  380, -560, 340, 550),  # Barre des Ecrins silhouette!
    ]
    for px, py, pz, r, h in peaks:
        bmesh.ops.create_cone(bm_pr, cap_ends=True, segments=6, radius1=r, radius2=0.0, depth=h, matrix=Matrix.Translation(to_blender(px, py, pz)))
        bmesh.ops.create_cone(bm_ps, cap_ends=True, segments=6, radius1=r * 0.56, radius2=0.0, depth=h * 0.56, matrix=Matrix.Translation(to_blender(px, py + h * 0.225, pz)))

    for name, bm_src, mat in [("Ecrins_Peaks_Rock", bm_pr, mat_peak_rock), ("Ecrins_Peaks_Snow", bm_ps, mat_peak_snow)]:
        mesh = bpy.data.meshes.new(name)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_props)

    return obstacles


def main():
    reset_scene()

    col_terrain = make_collection("Terrain_PSV")
    col_gondola = make_collection("Remontees_Mecaniques")
    col_props   = make_collection("Villages_Et_Park")
    col_meta    = make_collection("Spawns_Meta")

    mat_terrain = make_material("Mat_PSV_Snow", (1.0, 1.0, 1.0, 1.0), roughness=0.78, use_vcol=True)
    mat_kicker  = make_material("Mat_Kicker_Snow", (0.95, 0.98, 1.0, 1.0), roughness=0.72)
    mat_pole    = make_material("Mat_Pole_Dark", (0.12, 0.16, 0.23, 1.0), roughness=0.6)
    mat_leg     = make_material("Mat_Rail_Leg", (0.20, 0.25, 0.33, 1.0), roughness=0.6, metallic=0.4)

    build_terrain_mesh(col_terrain, mat_terrain)
    build_kickers(col_terrain, col_props, mat_kicker, mat_pole)
    rail_meta = build_rails(col_props, mat_leg)

    # TWO Authentic Puy-Saint-Vincent Gondola Egg Lifts!
    # 1) Main Express: PSV 1400 -> Sommet La Pendine 2700m (Left-center line, orange/red eggs)
    lift_pendine = build_gondola_line(
        col_gondola, "Lift_Pendine", "Œufs Express 1400 → La Pendine 2700m",
        base_xy=(-24.0, 1872.0),
        summit_xy=(-16.0, 44.0),
        pylon_coords=[
            (-32.0, 1730.0, 13.0),
            (-36.0, 1560.0, 14.0),
            (-38.0, 1380.0, 15.0),
            (-38.0, 1200.0, 15.0),
            (-34.0, 1010.0, 15.0),
            (-34.0, 820.0,  15.0),
            (-36.0, 630.0,  16.0),
            (-36.0, 440.0,  15.0),
            (-32.0, 260.0,  14.0),
            (-24.0, 135.0,  12.0),
        ],
        roof_color=(0.96, 0.36, 0.12, 1.0),
        cabin_palette=[0xef4444, 0xf97316, 0xfacc15],
        cabin_count=16
    )

    # 2) Crete des Bans Express: PSV 1600 Front de Neige -> Crete des Bans 2278m / Snowpark 2000 (Blue/cyan eggs)
    lift_bans = build_gondola_line(
        col_gondola, "Lift_Bans", "Œufs Crête des Bans 1600 → 2278m",
        base_xy=(42.0, 1510.0),
        summit_xy=(52.0, 470.0),
        pylon_coords=[
            (46.0, 1370.0, 13.0),
            (48.0, 1210.0, 14.0),
            (48.0, 1040.0, 14.0),
            (48.0, 860.0,  15.0),
            (50.0, 680.0,  14.0),
            (52.0, 560.0,  12.0),
        ],
        roof_color=(0.06, 0.56, 0.90, 1.0),
        cabin_palette=[0x38bdf8, 0x0ea5e9, 0x22c55e],
        cabin_count=10
    )

    obstacles = build_psv_villages_and_nature(col_props)

    base_spawn   = [0.0, get_surface_height(0.0, 1898.0), 1898.0]
    summit_spawn = [0.0, get_surface_height(0.0, 58.0),   58.0]
    snowmobiles = [
        {"x": 12.0, "y": get_surface_height(12.0, 1878.0), "z": 1878.0, "yaw": math.pi, "color": 0xef4444},
        {"x": 18.0, "y": get_surface_height(18.0, 1878.0), "z": 1878.0, "yaw": math.pi, "color": 0x38bdf8},
        {"x": 24.0, "y": get_surface_height(24.0, 1878.0), "z": 1878.0, "yaw": math.pi, "color": 0xfacc15},
        {"x": 10.0, "y": get_surface_height(10.0, 1515.0), "z": 1515.0, "yaw": math.pi, "color": 0x22c55e},
    ]

    create_empty("Spawn_PSV1400", col_meta, tuple(base_spawn))
    create_empty("Spawn_Pendine2700", col_meta, tuple(summit_spawn))
    for i, sm in enumerate(snowmobiles):
        create_empty(f"Snowmobile_Spawn_{i+1}", col_meta, (sm["x"], sm["y"], sm["z"]))

    meta_payload = {
        "resort": "Puy-Saint-Vincent (1400 - 2700m)",
        "halfW": MOUNTAIN_HALF_W,
        "zMin": Z_MIN,
        "zMax": Z_MAX,
        "altBase": 1380.0,
        "altScale": 2.75,
        "baseSpawn": base_spawn,
        "summitSpawn": summit_spawn,
        "snowmobiles": snowmobiles,
        "lifts": [lift_pendine, lift_bans],
        "rails": rail_meta,
        "obstacles": obstacles
    }
    create_empty("Pentu_Map_Meta", col_meta, (0.0, 0.0, 0.0), {"pentu_json": json.dumps(meta_payload)})

    sun_data = bpy.data.lights.new(name="Ecrins_Sun", type='SUN')
    sun_data.energy = 3.0
    sun_obj = bpy.data.objects.new(name="Ecrins_Sun", object_data=sun_data)
    sun_obj.rotation_euler = (0.7, 0.2, 0.5)
    link_obj(sun_obj, col_meta)

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[Pentu PSV] Saved Blender file: {BLEND_OUT}")

    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format='GLB',
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_lights=False,
        export_cameras=False
    )
    size_kb = os.path.getsize(GLB_OUT) / 1024.0
    print(f"[Pentu PSV] Exported GLB: {GLB_OUT} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
