"""
Pentu — Primitive Mountain Generator for Blender (5.x compatible)
Generates:
  - blender/mountain.blend  (editable Blender scene with clean Collections & primitives)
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
# glTF exporter with export_yup=True maps:
#   glTF_X =  Blender_X
#   glTF_Y =  Blender_Z
#   glTF_Z = -Blender_Y
# ============================================================
def to_blender(x, y_up, z_downhill):
    return Vector((x, -z_downhill, y_up))


def clamp(v, a, b):
    return max(a, min(b, v))


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ============================================================
# MOUNTAIN DEFINITION (Primitives, Kickers, Rails, Gondola, Village)
# ============================================================
MOUNTAIN_HALF_W = 190.0
Z_MIN = -45.0
Z_MAX = 1690.0

KICKERS = [
    {"name": "Kicker_01_Warmup",   "x": 0.0,   "z": 215.0,  "w": 16.0, "len": 20.0, "h": 4.2,  "color": (0.22, 0.74, 0.97, 1.0)},
    {"name": "Kicker_02_ParkHip",  "x": -16.0, "z": 355.0,  "w": 17.0, "len": 24.0, "h": 5.4,  "color": (0.98, 0.45, 0.09, 1.0)},
    {"name": "Kicker_03_Tabletop", "x": 12.0,  "z": 495.0,  "w": 18.0, "len": 26.0, "h": 6.2,  "color": (0.22, 0.74, 0.97, 1.0)},
    {"name": "Kicker_04_BigAir",   "x": 0.0,   "z": 735.0,  "w": 24.0, "len": 34.0, "h": 10.4, "color": (0.94, 0.27, 0.27, 1.0)},
    {"name": "Kicker_05_SideBoot", "x": 38.0,  "z": 780.0,  "w": 16.0, "len": 24.0, "h": 6.6,  "color": (0.22, 0.74, 0.97, 1.0)},
    {"name": "Kicker_06_Sender",   "x": -10.0, "z": 910.0,  "w": 22.0, "len": 30.0, "h": 8.6,  "color": (0.94, 0.27, 0.27, 1.0)},
    {"name": "Kicker_07_Finale",   "x": 0.0,   "z": 1415.0, "w": 20.0, "len": 26.0, "h": 6.8,  "color": (0.96, 0.62, 0.04, 1.0)},
    {"name": "Kicker_08_OffPisteL","x": -78.0, "z": 440.0,  "w": 16.0, "len": 22.0, "h": 5.4,  "color": (0.58, 0.64, 0.72, 1.0)},
    {"name": "Kicker_09_OffPisteR","x": 74.0,  "z": 630.0,  "w": 18.0, "len": 26.0, "h": 6.5,  "color": (0.58, 0.64, 0.72, 1.0)},
]

RAILS = [
    {"name": "Box_01_Debutant", "x0": 18.0,  "z0": 265.0,  "x1": 18.0,  "z1": 305.0,  "hOff": 0.75, "width": 1.6,  "color": (0.98, 0.80, 0.08, 1.0), "isBox": True},
    {"name": "Rail_01_Down",    "x0": -12.0, "z0": 415.0,  "x1": -8.0,  "z1": 458.0,  "hOff": 1.15, "width": 0.35, "color": (0.94, 0.27, 0.27, 1.0), "isBox": False},
    {"name": "Rail_02_Long",    "x0": 22.0,  "z0": 560.0,  "x1": 18.0,  "z1": 612.0,  "hOff": 1.25, "width": 0.35, "color": (0.22, 0.74, 0.97, 1.0), "isBox": False},
    {"name": "Box_02_Park",     "x0": -22.0, "z0": 620.0,  "x1": -22.0, "z1": 664.0,  "hOff": 0.85, "width": 1.8,  "color": (0.13, 0.77, 0.37, 1.0), "isBox": True},
    {"name": "Rail_03_BigAir",  "x0": -28.0, "z0": 825.0,  "x1": -22.0, "z1": 875.0,  "hOff": 1.25, "width": 0.35, "color": (0.98, 0.45, 0.09, 1.0), "isBox": False},
    {"name": "Rail_04_Finale",  "x0": 16.0,  "z0": 1455.0, "x1": 12.0,  "z1": 1500.0, "hOff": 1.15, "width": 0.35, "color": (0.94, 0.27, 0.27, 1.0), "isBox": False},
]


def get_base_height(x, z):
    # Summit around y = 390 -> Base village plaza flat around y = 20
    # Flat summit deck around z = 0..45
    # Main downhill slope z = 45..1510
    # Flat village plateau z = 1525..1690
    if z < 0.0:
        y = 392.0 + (-z) * 0.42
    else:
        # Smooth slope integral
        z_eff = min(z, 1525.0)
        y = 392.0 - z_eff * 0.232
        # Steep drop leaving summit (40..190)
        y -= 18.0 * smoothstep(40.0, 190.0, z_eff)
        # Speed boost drop before Big Air (600..820)
        y -= 26.0 * smoothstep(600.0, 820.0, z_eff)
        # Smoothly flatten out into village plaza (1470..1545)
        plaza_t = smoothstep(1470.0, 1545.0, z)
        # Base plateau height at z = 1525: 392 - 1525*0.232 - 18 - 26 = -5.8 -> shift up +30
        y += 30.0
        plaza_h = 24.2
        y = y * (1.0 - plaza_t) + plaza_h * plaza_t

    # Flatten summit station area gently
    summit_flat = (1.0 - smoothstep(12.0, 52.0, max(0.0, z))) * (1.0 - smoothstep(28.0, 62.0, abs(x)))
    if summit_flat > 0.001:
        y = y * (1.0 - summit_flat * 0.65) + 422.0 * (summit_flat * 0.65)

    # Canyon side walls (damped at village plateau so village feels open & welcoming)
    village_open = 1.0 - smoothstep(1470.0, 1545.0, z)
    abs_x = abs(x)
    bowl = (max(0.0, abs_x - 58.0) / 100.0) ** 2.1 * 38.0 * (0.28 + 0.72 * village_open)
    y += bowl

    # Organic alpine undulations (damped in park corridor, gondola line, and village)
    park_clear = smoothstep(28.0, 74.0, abs_x)
    organic = (
        math.sin(x * 0.030 + z * 0.012) * 4.8
        + math.cos(x * 0.064 - z * 0.022) * 2.1
        + math.sin(z * 0.019) * 1.5 * (1.0 - park_clear * 0.5)
    )
    y += organic * (0.18 + 0.82 * park_clear) * village_open

    # Sculpted Halfpipe section (z: 985 .. 1355)
    pipe_mask = smoothstep(975.0, 1025.0, z) * (1.0 - smoothstep(1315.0, 1365.0, z))
    if pipe_mask > 0.001:
        pipe_half_w = 24.0
        flat_bot = 7.0
        d = abs_x
        if d < pipe_half_w:
            wall_t = clamp((d - flat_bot) / (pipe_half_w - flat_bot), 0.0, 1.0)
            pipe_y = (wall_t ** 2.3) * 10.2 - 6.2
        else:
            deck_t = smoothstep(pipe_half_w, pipe_half_w + 18.0, d)
            pipe_y = (1.0 - deck_t) * 4.0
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
    e = 0.25
    hL = get_surface_height(x - e, z)
    hR = get_surface_height(x + e, z)
    hD = get_surface_height(x, z - e)
    hU = get_surface_height(x, z + e)
    v = Vector((hL - hR, 2.0 * e, hD - hU))
    v.normalize()
    return v


# ============================================================
# BLENDER SCENE HELPERS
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
    mat.use_nodes = True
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


def create_box(name, col, center_game, size_game, mat, rot_euler_game=None):
    """Create a primitive box using game (x, y_up, z_downhill) coordinates."""
    sx, sy, sz = size_game
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    # In Blender: X=sx, Y=sz (depth), Z=sy (height)
    bmesh.ops.scale(bm, vec=(sx, sz, sy), verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = to_blender(*center_game)
    if rot_euler_game:
        # Map simple yaw around up axis
        obj.rotation_euler = rot_euler_game
    obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def create_cylinder_between(name, col, p0_game, p1_game, radius, segments, mat):
    """Create a primitive cylinder connecting two 3D game points."""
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


# ============================================================
# BUILD SCENE COMPONENTS
# ============================================================
def build_terrain_mesh(col, mat_terrain):
    seg_x = 96
    seg_z = 260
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
            v = bm.verts.new(to_blender(x, y, z))
            row.append((v, x, y, z))
        grid.append(row)

    for iz in range(seg_z):
        for ix in range(seg_x):
            v00 = grid[iz][ix][0]
            v10 = grid[iz][ix + 1][0]
            v11 = grid[iz + 1][ix + 1][0]
            v01 = grid[iz + 1][ix][0]
            # Winding so normals point UP (+Z in Blender)
            bm.faces.new((v00, v01, v11, v10))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Mountain_Terrain")
    bm.to_mesh(mesh)
    bm.free()

    # Smooth shading on terrain
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    # Vertex colors (Alpine snow, groomed snowpark lane, halfpipe ice, rocky cliffs, village plaza)
    vcol = mesh.color_attributes.new(name="Color", type='BYTE_COLOR', domain='CORNER')

    def vert_color(x, z):
        nrm = get_surface_normal(x, z)
        r, g, b = 0.96, 0.98, 1.00  # crisp alpine snow

        # Groomed snowpark lane
        if abs(x) < 30.0 and 120.0 < z < 1480.0:
            r = r * 0.65 + 0.87 * 0.35
            g = g * 0.65 + 0.94 * 0.35
            b = b * 0.65 + 1.00 * 0.35

        # Halfpipe ice tint & coping lines
        if 980.0 < z < 1360.0 and abs(x) < 26.0:
            r, g, b = 0.84, 0.93, 1.00
            if abs(abs(x) - 22.5) < 1.8:
                r, g, b = 0.25, 0.72, 0.96

        # Village snow plaza slightly packed warm-white
        if z > 1500.0 and abs(x) < 62.0:
            r, g, b = 0.92, 0.95, 0.98

        # Steep outer rocky faces
        steep = 1.0 - nrm.y
        if steep > 0.23 and abs(x) > 46.0:
            t = clamp((steep - 0.23) * 4.2, 0.0, 0.85)
            r = r * (1.0 - t) + 0.48 * t
            g = g * (1.0 - t) + 0.55 * t
            b = b * (1.0 - t) + 0.63 * t

        grain = math.sin(x * 0.25) * math.cos(z * 0.25) * 0.015
        return (clamp(r + grain, 0.0, 1.0), clamp(g + grain, 0.0, 1.0), clamp(b + grain, 0.0, 1.0), 1.0)

    verts = mesh.vertices
    for poly in mesh.polygons:
        for loop_idx in poly.loop_indices:
            v = verts[mesh.loops[loop_idx].vertex_index]
            gx = v.co.x
            gz = -v.co.y
            vcol.data[loop_idx].color = vert_color(gx, gz)

    obj = bpy.data.objects.new("Mountain_Terrain", mesh)
    obj.data.materials.append(mat_terrain)
    link_obj(obj, col)
    return obj


def build_kickers(col_terrain, col_props, mat_snow, mat_pole):
    for k in KICKERS:
        # High-res crisp snow kicker mesh (named Kicker_* so Pentu automatically builds exact physics from it!)
        seg_x = 12
        seg_z = 18
        kW = k["w"] + 6.5
        kL = k["len"] + 6.5
        z0 = k["z"] - k["len"] - 1.5
        x0 = k["x"] - kW * 0.5

        bm = bmesh.new()
        grid = []
        for iz in range(seg_z + 1):
            row = []
            z = z0 + (iz / seg_z) * kL
            for ix in range(seg_x + 1):
                x = x0 + (ix / seg_x) * kW
                y = get_surface_height(x, z) + 0.04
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

        # Colored lip bar & side flags
        accent = make_material(f"Mat_{k['name']}", k["color"], roughness=0.4)
        lip_yL = get_surface_height(k["x"] - k["w"] * 0.48, k["z"] - 0.3) + 0.14
        lip_yR = get_surface_height(k["x"] + k["w"] * 0.48, k["z"] - 0.3) + 0.14
        create_cylinder_between(
            f"{k['name']}_Lip", col_props,
            (k["x"] - k["w"] * 0.48, lip_yL, k["z"] - 0.3),
            (k["x"] + k["w"] * 0.48, lip_yR, k["z"] - 0.3),
            0.22, 6, accent
        )
        for side in (-1.0, 1.0):
            fx = k["x"] + side * (k["w"] * 0.5 + 1.2)
            fz = k["z"] - 0.6
            fy = get_surface_height(fx, fz)
            create_cylinder_between(
                f"{k['name']}_Pole_{'L' if side < 0 else 'R'}", col_props,
                (fx, fy - 0.3, fz), (fx, fy + 4.3, fz), 0.10, 6, mat_pole
            )
            create_box(
                f"{k['name']}_Flag_{'L' if side < 0 else 'R'}", col_props,
                (fx + side * 0.85, fy + 3.8, fz), (1.6, 0.85, 0.08), accent
            )


def build_rails(col_props, mat_leg, mat_top):
    rail_meta = []
    for r in RAILS:
        y0 = get_surface_height(r["x0"], r["z0"]) + r["hOff"]
        y1 = get_surface_height(r["x1"], r["z1"]) + r["hOff"]
        mat_r = make_material(f"Mat_{r['name']}", r["color"], roughness=0.28, metallic=0.65)

        if r["isBox"]:
            p0 = Vector((r["x0"], y0, r["z0"]))
            p1 = Vector((r["x1"], y1, r["z1"]))
            mid = (p0 + p1) * 0.5
            diff = p1 - p0
            length = diff.length
            # Create aligned box along rail slope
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

        # Support legs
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


def build_gondola_system(col_gondola):
    mat_steel = make_material("Mat_Lift_Steel", (0.25, 0.30, 0.38, 1.0), roughness=0.4, metallic=0.7)
    mat_orange = make_material("Mat_Lift_Orange", (0.98, 0.42, 0.12, 1.0), roughness=0.45)
    mat_wood = make_material("Mat_Lift_Wood", (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_glass = make_material("Mat_Lift_Glass", (0.55, 0.82, 0.98, 1.0), roughness=0.15, metallic=0.2)
    mat_cable = make_material("Mat_Lift_Cable", (0.12, 0.14, 0.18, 1.0), roughness=0.5, metallic=0.8)
    mat_pad = make_material("Mat_Lift_Pad", (0.14, 0.78, 0.42, 1.0), roughness=0.6, emission=(0.14, 0.78, 0.42, 1.0))

    # Gondola path from Base Station (bottom village) up left flank to Summit Station!
    base_x, base_z = -24.0, 1542.0
    summit_x, summit_z = -22.0, 26.0
    base_y = get_surface_height(base_x, base_z)
    summit_y = get_surface_height(summit_x, summit_z)

    # ---- BASE STATION (Open primitive gondola terminal) ----
    create_box("Station_Base_Deck", col_gondola, (base_x, base_y + 0.25, base_z), (14.0, 0.6, 18.0), mat_wood)
    create_box("Station_Base_Pad", col_gondola, (base_x + 4.5, base_y + 0.58, base_z + 2.0), (4.5, 0.12, 7.0), mat_pad)
    create_box("Station_Base_Roof", col_gondola, (base_x, base_y + 6.4, base_z), (15.5, 1.0, 20.0), mat_orange)
    for sx in (-6.2, 6.2):
        for sz in (-8.0, 8.0):
            create_box(f"Station_Base_Col_{sx}_{sz}", col_gondola, (base_x + sx, base_y + 3.2, base_z + sz), (0.7, 6.0, 0.7), mat_steel)
    create_box("Station_Base_Cabin", col_gondola, (base_x - 4.8, base_y + 2.4, base_z + 4.0), (3.6, 3.8, 6.0), mat_glass)

    # ---- SUMMIT STATION ----
    create_box("Station_Summit_Deck", col_gondola, (summit_x, summit_y + 0.25, summit_z), (14.0, 0.6, 18.0), mat_wood)
    create_box("Station_Summit_Pad", col_gondola, (summit_x + 4.5, summit_y + 0.58, summit_z + 4.0), (4.5, 0.12, 7.0), mat_pad)
    create_box("Station_Summit_Roof", col_gondola, (summit_x, summit_y + 6.4, summit_z), (15.5, 1.0, 20.0), mat_orange)
    for sx in (-6.2, 6.2):
        for sz in (-8.0, 8.0):
            create_box(f"Station_Summit_Col_{sx}_{sz}", col_gondola, (summit_x + sx, summit_y + 3.2, summit_z + sz), (0.7, 6.0, 0.7), mat_steel)
    create_box("Station_Summit_Cabin", col_gondola, (summit_x - 4.8, summit_y + 2.4, summit_z - 3.0), (3.6, 3.8, 6.0), mat_glass)

    # ---- PYLONS & CABLE WAYPOINTS (Bottom -> Summit) ----
    pylon_coords = [
        (-36.0, 1435.0, 12.0),
        (-46.0, 1295.0, 14.0),
        (-46.0, 1145.0, 14.0),
        (-46.0, 995.0,  15.0),
        (-46.0, 845.0,  16.0),
        (-46.0, 695.0,  15.0),
        (-46.0, 545.0,  14.0),
        (-46.0, 395.0,  14.0),
        (-44.0, 245.0,  14.0),
        (-36.0, 115.0,  12.0),
    ]

    # Centerline cable nodes (Base -> Pylons -> Summit)
    center_nodes = [[base_x, base_y + 4.2, base_z]]
    for idx, (px, pz, ph) in enumerate(pylon_coords):
        py = get_surface_height(px, pz)
        top_y = py + ph
        # Steel tower
        create_cylinder_between(f"Pylon_{idx+1:02d}_Mast", col_gondola, (px, py - 1.5, pz), (px, top_y, pz), 0.55, 8, mat_steel)
        # Crossbar (T-arm holding up & down cables)
        create_box(f"Pylon_{idx+1:02d}_Arm", col_gondola, (px, top_y, pz), (7.2, 0.65, 0.75), mat_steel)
        # Red/orange visibility cap
        create_box(f"Pylon_{idx+1:02d}_Cap", col_gondola, (px, top_y + 0.55, pz), (1.4, 0.5, 1.0), mat_orange)
        center_nodes.append([px, top_y, pz])
    center_nodes.append([summit_x, summit_y + 4.2, summit_z])

    # Build twin steel cables (Up line offset +2.8 on X, Down line offset -2.8 on X)
    cable_offset = 2.8
    up_nodes = [[n[0] + cable_offset, n[1], n[2]] for n in center_nodes]
    down_nodes = [[n[0] - cable_offset, n[1], n[2]] for n in reversed(center_nodes)]

    for i in range(len(up_nodes) - 1):
        create_cylinder_between(f"Gondola_Cable_Up_{i:02d}", col_gondola, up_nodes[i], up_nodes[i + 1], 0.09, 5, mat_cable)
        create_cylinder_between(f"Gondola_Cable_Down_{i:02d}", col_gondola, down_nodes[i], down_nodes[i + 1], 0.09, 5, mat_cable)

    # Empties for Blender inspection
    for i, n in enumerate(center_nodes):
        create_empty(f"Gondola_Node_{i:02d}", col_gondola, tuple(n))

    return {
        "baseStation": [base_x + 4.5, base_y + 0.5, base_z + 2.0],
        "summitStation": [summit_x + 4.5, summit_y + 0.5, summit_z + 4.0],
        "upNodes": up_nodes,
        "downNodes": down_nodes
    }


def build_village_and_nature(col_props):
    mat_wood = make_material("Mat_Chalet_Wood", (0.48, 0.29, 0.17, 1.0), roughness=0.85)
    mat_roof = make_material("Mat_Chalet_Roof", (0.95, 0.97, 1.0, 1.0), roughness=0.8)
    mat_win = make_material("Mat_Chalet_Win", (1.0, 0.92, 0.45, 1.0), roughness=0.2, emission=(1.0, 0.72, 0.15, 1.0))
    mat_banner = make_material("Mat_Start_Banner", (1.0, 0.42, 0.20, 1.0), roughness=0.45)

    # Summit Start Gate (z = 58)
    gz = 58.0
    gy = get_surface_height(0.0, gz)
    for gx in (-7.0, 7.0):
        create_box(f"StartGate_Post_{'L' if gx < 0 else 'R'}", col_props, (gx, get_surface_height(gx, gz) + 3.0, gz), (0.65, 6.2, 0.65), mat_wood)
    create_box("StartGate_Banner", col_props, (0.0, gy + 5.7, gz), (15.4, 1.3, 0.55), mat_banner)

    # Base Village Chalet (x = +34, z = 1588)
    cx, cz = 34.0, 1588.0
    cy = get_surface_height(cx, cz)
    create_box("Chalet_Walls", col_props, (cx, cy + 4.0, cz), (22.0, 8.0, 14.0), mat_wood)
    # Pitched pyramid roof primitive
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=17.5, radius2=0.0, depth=6.5)
    mesh_roof = bpy.data.meshes.new("Chalet_Roof")
    bm.to_mesh(mesh_roof)
    bm.free()
    obj_roof = bpy.data.objects.new("Chalet_Roof", mesh_roof)
    obj_roof.location = to_blender(cx, cy + 11.2, cz)
    obj_roof.rotation_euler = (0.0, 0.0, math.pi / 4.0)
    obj_roof.data.materials.append(mat_roof)
    link_obj(obj_roof, col_props)

    for wx in (-5.5, 0.0, 5.5):
        create_box(f"Chalet_Win_{wx}", col_props, (cx + wx, cy + 4.2, cz - 7.1), (2.6, 2.2, 0.35), mat_win)

    # Snowmobile parking sign & zone pad at Base Village
    mat_pad_snow = make_material("Mat_Moto_Pad", (0.98, 0.55, 0.12, 1.0), roughness=0.55)
    create_box("Snowmobile_Pad", col_props, (20.0, get_surface_height(20.0, 1554.0) + 0.08, 1554.0), (18.0, 0.16, 8.0), mat_pad_snow)

    obstacles = [{"x": cx, "z": cz, "r": 12.0, "type": "chalet"}]

    # Merged Low-Poly Primitive Pine Forest (fast rendering, small GLB!)
    mat_trunk = make_material("Mat_Pine_Trunk", (0.36, 0.23, 0.13, 1.0), roughness=0.92)
    mat_fol = make_material("Mat_Pine_Foliage", (0.12, 0.34, 0.19, 1.0), roughness=0.85)
    mat_cap = make_material("Mat_Pine_Cap", (0.94, 0.96, 0.99, 1.0), roughness=0.80)
    mat_rock = make_material("Mat_Rock", (0.42, 0.48, 0.56, 1.0), roughness=0.92)

    bm_trunks = bmesh.new()
    bm_fol = bmesh.new()
    bm_caps = bmesh.new()
    bm_rocks = bmesh.new()

    seed = 421337
    def rand():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return seed / 4294967296.0

    for _ in range(360):
        z = 40.0 + rand() * 1490.0
        x = (rand() - 0.5) * 330.0
        # Keep main park corridor, halfpipe, gondola line (-46), and village clear!
        if abs(x) < 34.0:
            x = (-1.0 if x < 0 else 1.0) * (38.0 + rand() * 105.0)
        if abs(x - (-46.0)) < 12.0:
            continue
        if z > 1475.0 and abs(x) < 68.0:
            continue
        blocked = False
        for k in KICKERS:
            if abs(x - k["x"]) < k["w"] * 0.8 + 8.0 and abs(z - k["z"]) < k["len"] + 16.0:
                blocked = True
                break
        if blocked:
            continue

        s = 0.80 + rand() * 0.85
        y = get_surface_height(x, z)
        rot_z = rand() * math.pi * 2.0

        def add_cone(bm_target, cx_g, cy_g, cz_g, r1, r2, h, segs=5):
            mat_xform = Matrix.Translation(to_blender(cx_g, cy_g, cz_g)) @ Matrix.Rotation(rot_z, 4, 'Z')
            bmesh.ops.create_cone(bm_target, cap_ends=True, segments=segs, radius1=r1 * s, radius2=r2 * s, depth=h * s, matrix=mat_xform)

        add_cone(bm_trunks, x, y + 1.1 * s, z, 0.45, 0.30, 2.6, 5)
        add_cone(bm_fol,    x, y + 3.9 * s, z, 2.5,  0.15, 5.0, 5)
        add_cone(bm_fol,    x, y + 6.5 * s, z, 1.9,  0.10, 4.2, 5)
        add_cone(bm_caps,   x, y + 8.3 * s, z, 1.25, 0.02, 2.6, 5)
        obstacles.append({"x": round(x, 1), "z": round(z, 1), "r": round(1.05 * s, 2), "type": "tree"})

    for _ in range(75):
        z = 70.0 + rand() * 1410.0
        x = (rand() - 0.5) * 320.0
        if abs(x) < 42.0 or abs(x - (-46.0)) < 11.0:
            continue
        s = 0.9 + rand() * 1.8
        y = get_surface_height(x, z)
        mat_xform = (
            Matrix.Translation(to_blender(x, y + s * 0.4, z))
            @ Matrix.Rotation(rand() * 3.14, 4, 'X')
            @ Matrix.Rotation(rand() * 3.14, 4, 'Z')
            @ Matrix.Diagonal((s * 1.2, s, s * 0.85, 1.0))
        )
        bmesh.ops.create_icosphere(bm_rocks, subdivisions=1, radius=1.4, matrix=mat_xform)
        obstacles.append({"x": round(x, 1), "z": round(z, 1), "r": round(1.4 * s, 2), "type": "rock"})

    for name, bm_src, mat in [
        ("Forest_Trunks", bm_trunks, mat_trunk),
        ("Forest_Foliage", bm_fol, mat_fol),
        ("Forest_SnowCaps", bm_caps, mat_cap),
        ("Alpine_Rocks", bm_rocks, mat_rock),
    ]:
        mesh = bpy.data.meshes.new(name)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_props)

    # Distant background alpine peaks (primitive cones)
    mat_peak_rock = make_material("Mat_Peak_Rock", (0.43, 0.52, 0.63, 1.0), roughness=0.95)
    mat_peak_snow = make_material("Mat_Peak_Snow", (0.86, 0.92, 0.98, 1.0), roughness=0.88)
    bm_pr = bmesh.new()
    bm_ps = bmesh.new()
    peaks = [
        (-420, 120, 350, 210, 300),
        (450,  110, 480, 240, 340),
        (-460, 20,  1050, 250, 360),
        (480,  0,   1180, 260, 370),
        (-280, -140, 2150, 310, 420),
        (240,  -130, 2240, 330, 460),
        (0,    -150, 2320, 360, 440),
        (-240, 240, -450, 260, 380),
        (260,  250, -480, 280, 410),
    ]
    for px, py, pz, r, h in peaks:
        bmesh.ops.create_cone(bm_pr, cap_ends=True, segments=6, radius1=r, radius2=0.0, depth=h, matrix=Matrix.Translation(to_blender(px, py, pz)))
        bmesh.ops.create_cone(bm_ps, cap_ends=True, segments=6, radius1=r * 0.56, radius2=0.0, depth=h * 0.56, matrix=Matrix.Translation(to_blender(px, py + h * 0.225, pz)))

    for name, bm_src, mat in [("Distant_Peaks_Rock", bm_pr, mat_peak_rock), ("Distant_Peaks_Snow", bm_ps, mat_peak_snow)]:
        mesh = bpy.data.meshes.new(name)
        bm_src.to_mesh(mesh)
        bm_src.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(mat)
        link_obj(obj, col_props)

    return obstacles


def main():
    scene = reset_scene()

    col_terrain = make_collection("Terrain")
    col_gondola = make_collection("Gondola")
    col_props = make_collection("Park_Props")
    col_meta = make_collection("Spawns_Meta")

    mat_terrain = make_material("Mat_Mountain_Snow", (1.0, 1.0, 1.0, 1.0), roughness=0.78, use_vcol=True)
    mat_kicker_snow = make_material("Mat_Kicker_Snow", (0.95, 0.98, 1.0, 1.0), roughness=0.72)
    mat_pole = make_material("Mat_Pole_Dark", (0.12, 0.16, 0.23, 1.0), roughness=0.6)
    mat_leg = make_material("Mat_Rail_Leg", (0.20, 0.25, 0.33, 1.0), roughness=0.6, metallic=0.4)
    mat_box_top = make_material("Mat_Box_Top", (0.89, 0.91, 0.94, 1.0), roughness=0.25, metallic=0.2)

    build_terrain_mesh(col_terrain, mat_terrain)
    build_kickers(col_terrain, col_props, mat_kicker_snow, mat_pole)
    rail_meta = build_rails(col_props, mat_leg, mat_box_top)
    gondola_meta = build_gondola_system(col_gondola)
    obstacles = build_village_and_nature(col_props)

    # Spawn & Snowmobile markers
    base_spawn = [0.0, get_surface_height(0.0, 1565.0), 1565.0]
    summit_spawn = [0.0, get_surface_height(0.0, 35.0), 35.0]
    snowmobiles = [
        {"x": 14.0, "y": get_surface_height(14.0, 1554.0), "z": 1554.0, "yaw": math.pi, "color": 0xef4444},
        {"x": 20.0, "y": get_surface_height(20.0, 1554.0), "z": 1554.0, "yaw": math.pi, "color": 0x38bdf8},
        {"x": 26.0, "y": get_surface_height(26.0, 1554.0), "z": 1554.0, "yaw": math.pi, "color": 0xfacc15},
    ]

    create_empty("Spawn_Base", col_meta, tuple(base_spawn))
    create_empty("Spawn_Summit", col_meta, tuple(summit_spawn))
    for i, sm in enumerate(snowmobiles):
        create_empty(f"Snowmobile_Spawn_{i+1}", col_meta, (sm["x"], sm["y"], sm["z"]))

    # Embed compact JSON metadata in an Empty's custom property (exported into glTF extras!)
    meta_payload = {
        "baseSpawn": base_spawn,
        "summitSpawn": summit_spawn,
        "snowmobiles": snowmobiles,
        "gondola": gondola_meta,
        "rails": rail_meta,
        "obstacles": obstacles
    }
    create_empty("Pentu_Map_Meta", col_meta, (0.0, 0.0, 0.0), {"pentu_json": json.dumps(meta_payload)})

    # Add a sun light in Blender so opening mountain.blend looks nice immediately
    sun_data = bpy.data.lights.new(name="Alpine_Sun", type='SUN')
    sun_data.energy = 3.0
    sun_obj = bpy.data.objects.new(name="Alpine_Sun", object_data=sun_data)
    sun_obj.rotation_euler = (0.7, 0.2, 0.5)
    link_obj(sun_obj, col_meta)

    # Save .blend file for manual editing in Blender!
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    print(f"[Pentu] Saved Blender file: {BLEND_OUT}")

    # Export .glb for Three.js (Y-up, apply modifiers, include custom properties/extras)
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
    print(f"[Pentu] Exported GLB: {GLB_OUT} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
