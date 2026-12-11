# =====================================================================
#  GOKU (DBFZ) - EASY AUTO RIG + FACE PANEL (+ optional CEL SHADING)
#  For Blender 4.0 or newer.
#
#  HOW TO USE
#   1. Open your Goku model (or File > Import > glTF 2.0 > GKN_body.gltf,
#      with the .bin in the same folder).
#      (Or fill GLTF_PATH below and the script imports it for you.)
#   2. Select Goku's armature.
#   3. "Scripting" tab > Open > this file > Run Script (▶).
#   4. Enter Pose Mode and press N: "Goku Rig" tab
#      (IK/FK, expressions, control layers).
#
#  By default it ONLY builds the rig (materials and scene are untouched).
#  If you also want this script's cel shading, set MATERIALS_MODE = 'CEL'
#  and, if your textures live elsewhere, change TEX_DIR.
# =====================================================================

import bpy
import bmesh
import math
from mathutils import Vector, Matrix

# ------------------------------- CONFIG -------------------------------
GLTF_PATH = r""   # optional: path to GKN_body.gltf to import it automatically
TEX_DIR = globals().get('OPT_TEX_DIR', r"E:\Blender Stuff\DBFZ Characters 2\Chara\GKN\Costume01\Material")
# (absolute paths also work: the importer passes them)
TEX_BASE = globals().get('OPT_TEX_BASE', r"Color01\GKN_base.png")
TEX_SSS = globals().get('OPT_TEX_SSS', r"Color01\GKN_Sss.png")
TEX_ILM = globals().get('OPT_TEX_ILM', r"Base\GKN_ilm.png")
TEX_DECAL = globals().get('OPT_TEX_DECAL', r"Base\GKN_decal.dds")

ARMS_IK_DEFAULT = float(globals().get('OPT_ARMS_IK', 1.0))   # 0 = arms in FK, 1 = arms in IK
LEGS_IK_DEFAULT = float(globals().get('OPT_LEGS_IK', 1.0))   # legs in IK by default
# MATERIALS:
#  'AUTO' = keeps your materials if the model already has them (e.g. Aerthas'
#           Arc System Works Shader); if it only has "dummy_material" slots it
#           applies this script's cel shading.
#  'CEL'  = always applies this script's cel shading.
#  'NONE' = never touches materials.
MATERIALS_MODE = globals().get('OPT_MATERIALS', 'NONE')
OUTLINE_THICKNESS = 0.0025  # outline thickness (meters, at 1.74 m height)
RIG_ID = "goku_dbfz_rig"
RIG_VERSION = "1.0"
USE_BULK_CONTROLS = False   # green "bulk" rings (not needed: every control can be stretched)
# ----------------------------------------------------------------------


def log(*a):
    print("[GokuRig]", *a)


if bpy.app.version < (4, 0, 0):
    raise RuntimeError("This script needs Blender 4.0 or newer.")


# =====================================================================
#  0. Find / import the model
# =====================================================================
def find_armature():
    o = bpy.context.view_layer.objects.active
    if o and o.type == 'ARMATURE' and 'G_root' in o.data.bones:
        return o
    if o and o.type == 'MESH' and o.parent and o.parent.type == 'ARMATURE':
        return o.parent
    for ob in bpy.context.selected_objects:
        if ob.type == 'ARMATURE' and 'G_root' in ob.data.bones:
            return ob
        if ob.type == 'MESH' and ob.parent and ob.parent.type == 'ARMATURE' and 'G_root' in ob.parent.data.bones:
            return ob.parent
    for ob in bpy.context.scene.objects:
        if ob.type == 'ARMATURE' and 'G_root' in ob.data.bones and 'CTL-root' not in ob.data.bones:
            return ob
    return None


if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')

arm = find_armature()
if arm is None and GLTF_PATH:
    bpy.ops.import_scene.gltf(filepath=GLTF_PATH)
    arm = find_armature()
if arm is None:
    raise RuntimeError("Can't find Goku's armature (bone G_root). "
                       "Import the model first and select its armature.")

meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH' and any(
    m.type == 'ARMATURE' and m.object == arm for m in o.modifiers)]
log("ASW rig", RIG_VERSION)
log("Armature:", arm.name, "Meshes:", [m.name for m in meshes])

scene = bpy.context.scene
vl = bpy.context.view_layer
arm.hide_set(False)
arm.hide_viewport = False
for o in vl.objects:
    o.select_set(False)
arm.select_set(True)
vl.objects.active = arm


def remove_previous_rig():
    """Removes a rig built by an earlier version of this script so it can be rebuilt."""
    log("Removing the previous Goku rig before rebuilding it...")
    ad = arm.animation_data
    if ad:
        for fc in list(ad.drivers):
            if 'constraints' in fc.data_path or 'collections' in fc.data_path:
                ad.drivers.remove(fc)
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        pb.custom_shape = None
        pb.lock_location = (False, False, False)
        pb.lock_rotation = (False, False, False)
        pb.lock_rotation_w = False
        pb.lock_scale = (False, False, False)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = arm.data.edit_bones
    if 'G_root' in ebs:
        ebs['G_root'].parent = None
    for e in list(ebs):
        if e.name.startswith(('CTL-', 'FK-', 'MCH-', 'F-', 'ORG-')):
            ebs.remove(e)
    bpy.ops.object.mode_set(mode='OBJECT')
    for o in list(bpy.data.objects):
        if o.parent == arm and o.name.startswith('lbl_'):
            bpy.data.objects.remove(o)
    for cname in ('GokuRig_Labels', 'GokuRig_Etiquetas'):
        c = bpy.data.collections.get(cname)
        if c:
            for o in list(c.objects):
                bpy.data.objects.remove(o)
    for o in list(bpy.data.objects):
        if o.name.startswith('WGT-'):
            bpy.data.objects.remove(o)


if 'CTL-root' in arm.data.bones:
    remove_previous_rig()

# =====================================================================
#  1. Cleanup: hide the junk cube (8 verts) and read the weights
# =====================================================================
for me_ob in meshes:
    me = me_ob.data
    if len(me.polygons) <= 12:
        # junk object (tiny 8-vertex cube): hidden, not deleted
        me_ob.hide_set(True)
        me_ob.hide_render = True
        log("Hid junk object", me_ob.name)
        continue
    counts = {}
    for p in me.polygons:
        counts[p.material_index] = counts.get(p.material_index, 0) + 1
    junk = [k for k, c in counts.items() if c <= 12]
    if junk:
        bm = bmesh.new()
        bm.from_mesh(me)
        vs = set()
        for f in bm.faces:
            if f.material_index in junk:
                vs.update(f.verts)
        bmesh.ops.delete(bm, geom=list(vs), context='VERTS')
        bm.to_mesh(me)
        bm.free()
        me.update()
        log("Removed junk cube in slots", junk)

weighted = set()
for me_ob in meshes:
    idx = {vg.index: vg.name for vg in me_ob.vertex_groups}
    for v in me_ob.data.vertices:
        for g in v.groups:
            if g.weight > 1e-4 and g.group in idx:
                weighted.add(idx[g.group])

bones = arm.data.bones
needed = set()
for n in weighted:
    b = bones.get(n)
    while b:
        needed.add(b.name)
        b = b.parent

# which facial bone set is actually used ('', '_l' or '_n')
FACE_KEYS = ('GD_lip', 'GD_eyelid', 'GD_mayu', 'GD_ago', 'GD_cheek', 'GD_mouth',
             'GD_nose', 'GD_teeth', 'GD_jaw', 'GD_pupil', 'GD_miken')
score = {'': 0, '_l': 0, '_n': 0}
for n in weighted:
    if n.startswith(FACE_KEYS):
        s = '_n' if n.endswith('_n') else '_l' if n.endswith('_l') else ''
        score[s] += 1
SUF = max(score, key=score.get)
log("Face bone set:", repr(SUF), score)


def F(name):
    return name + SUF


def H(n):
    return bones[n].head_local.copy()


def has(n):
    return n in bones


# character axes (armature space)
UP = (H('G_neck') - H('G_pelvis')).normalized()
nose = F('GD_nose') if has(F('GD_nose')) else 'G_head'
FWD = H(nose) - H('G_head')
FWD = (FWD - FWD.dot(UP) * UP).normalized()
LEFT = UP.cross(FWD).normalized()
if (H('G_thigh_L') - H('G_thigh_R')).dot(LEFT) < 0:
    LEFT = -LEFT
HS = (H('G_head') - H('G_root')).dot(UP) / 1.61   # scale (1.0 = original size)
log("UP", UP, "FWD", FWD, "LEFT", LEFT, "HS", HS)

SIDES = (('L', 1.0), ('R', -1.0))

# =====================================================================
#  2. Widgets (the control shapes)
# =====================================================================
wgt_coll = bpy.data.collections.get("WGT_GokuRig")
if wgt_coll is None:
    wgt_coll = bpy.data.collections.new("WGT_GokuRig")
    scene.collection.children.link(wgt_coll)


def circle_pts(r=1.0, n=32, cx=0.0, cz=0.0):
    return [(cx + r * math.cos(2 * math.pi * i / n), 0.0, cz + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def loop_edges(start, n):
    return [(start + i, start + (i + 1) % n) for i in range(n)]


def make_wgt(name, verts, edges):
    full = "WGT-" + name
    ob = bpy.data.objects.get(full)
    if ob:
        return ob
    me = bpy.data.meshes.new(full)
    me.from_pydata([Vector(v) for v in verts], edges, [])
    ob = bpy.data.objects.new(full, me)
    wgt_coll.objects.link(ob)
    return ob


def shape_circle():
    return make_wgt("circle", circle_pts(), loop_edges(0, 32))


def shape_square():
    v = [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, 1)]
    return make_wgt("square", v, loop_edges(0, 4))


def shape_diamond():
    v = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    e = [(0, 2), (0, 3), (0, 4), (0, 5), (1, 2), (1, 3), (1, 4), (1, 5), (2, 4), (4, 3), (3, 5), (5, 2)]
    return make_wgt("diamond", v, e)


def shape_sphere():
    v, e = [], []
    for ax in range(3):
        base = len(v)
        for i in range(24):
            a = 2 * math.pi * i / 24
            c, s = math.cos(a), math.sin(a)
            p = [(c, s, 0), (c, 0, s), (0, c, s)][ax]
            v.append(p)
        e += loop_edges(base, 24)
    return make_wgt("sphere", v, e)


def shape_cube():
    v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    e = []
    for i in range(8):
        for j in range(i + 1, 8):
            if sum(a != b for a, b in zip(v[i], v[j])) == 1:
                e.append((i, j))
    return make_wgt("cube", v, e)


def shape_root():
    v = circle_pts()
    e = loop_edges(0, 32)
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        d = Vector((math.cos(a), 0, math.sin(a)))
        p = Vector((-d.z, 0, d.x))
        base = len(v)
        tip = d * 1.45
        v += [tuple(d * 1.0 + p * 0.08), tuple(d * 1.25 + p * 0.08), tuple(d * 1.25 + p * 0.2),
              tuple(tip), tuple(d * 1.25 - p * 0.2), tuple(d * 1.25 - p * 0.08), tuple(d * 1.0 - p * 0.08)]
        e += [(base + i, base + i + 1) for i in range(6)]
    return make_wgt("root", v, e)


def shape_foot():
    v = [(-0.5, 0, -0.35), (0.5, 0, -0.35), (0.55, 0, 0.6), (0.3, 0, 1.0), (-0.3, 0, 1.0), (-0.55, 0, 0.6)]
    return make_wgt("foot", v, loop_edges(0, 6))


def shape_eyes():
    v = circle_pts(0.45, 24, -0.6, 0) + circle_pts(0.45, 24, 0.6, 0)
    e = loop_edges(0, 24) + loop_edges(24, 24)
    base = len(v)
    pts = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        x, z = math.cos(a), math.sin(a)
        pts.append((x * 1.25 + (0.0), 0, z * 0.65))
    v += pts
    e += loop_edges(base, 40)
    return make_wgt("eyes", v, e)


def shape_jaw():
    v = []
    for i in range(17):
        a = math.pi + math.pi * i / 16
        v.append((math.cos(a), 0, math.sin(a) * 0.8))
    e = [(i, i + 1) for i in range(16)]
    return make_wgt("jaw", v, e)


W_CIRCLE, W_SQUARE, W_DIAMOND = shape_circle(), shape_square(), shape_diamond()
W_SPHERE, W_CUBE, W_ROOT = shape_sphere(), shape_cube(), shape_root()
def shape_bulk():
    v = circle_pts(1.0) + circle_pts(0.7)
    e = loop_edges(0, 32) + loop_edges(32, 32)
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        d = Vector((math.cos(a), 0, math.sin(a)))
        base = len(v)
        v += [tuple(d * 0.7), tuple(d * 1.0)]
        e.append((base, base + 1))
    return make_wgt("bulk", v, e)


W_FOOT, W_EYES, W_JAW = shape_foot(), shape_eyes(), shape_jaw()
W_BULK = shape_bulk()

# =====================================================================
#  3. Edit mode: create control bones
# =====================================================================
vl.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones

def pick_roll_vec(direction, *cands):
    d = direction.normalized()
    for c in cands:
        if abs(d.dot(c.normalized())) < 0.95:
            return c
    return Vector((1, 0, 0))


def new_bone(name, head, tail, parent=None, roll_to=None, connect=False):
    b = eb.new(name)
    b.head = head
    b.tail = tail
    b.use_deform = False
    if roll_to is not None:
        b.align_roll(pick_roll_vec(tail - head, roll_to, UP, FWD, LEFT))
    if parent:
        b.parent = eb[parent]
        b.use_connect = connect
    return b


def dup_bone(src, name, parent=None):
    s = eb[src]
    b = eb.new(name)
    b.head, b.tail, b.roll = s.head.copy(), s.tail.copy(), s.roll
    b.use_deform = False
    if parent:
        b.parent = eb[parent]
    return b


u = 0.01 * HS   # face panel unit (1 cm at real scale)

ORG = {}   # game bone -> bone it copies (filled here, constraints added in pose mode)


def ctl_with_org(ctl, deform, head, tail, parent, roll_to, org=None):
    """clean control bone (nice rotation axes) + hidden exact copy of the game bone under it"""
    org = org or ('ORG-' + deform)
    new_bone(ctl, head, tail, parent, roll_to=roll_to)
    dup_bone(deform, org, ctl)
    return org


def safe_tail(head, tail, fallback_dir, length):
    return tail if (tail - head).length > 0.005 * HS else head + fallback_dir * length


# --- root, torso, hips, spine, neck, head ---
root_h = H('G_root')
new_bone('CTL-root', root_h, root_h + FWD * 0.4 * HS, roll_to=UP)
eb['G_root'].parent = eb['CTL-root']
eb['G_root'].use_connect = False
pel = H('G_pelvis')
hd = H('G_head')
new_bone('CTL-torso', pel, pel + UP * 0.15 * HS, 'CTL-root', roll_to=FWD)
ORG['G_pelvis'] = ctl_with_org('CTL-hips', 'G_pelvis', pel, pel - UP * 0.12 * HS, 'CTL-torso', FWD)
SPINE = [('CTL-spine_waist', 'G_waist', 'G_stomach'), ('CTL-spine_stomach', 'G_stomach', 'G_chest'),
         ('CTL-spine_chest', 'G_chest', 'G_neck'), ('CTL-neck', 'G_neck', 'G_head')]
_par = 'CTL-torso'
for ctl, d, nxt in SPINE:
    ORG[d] = ctl_with_org(ctl, d, H(d), safe_tail(H(d), H(nxt), UP, 0.08 * HS), _par, FWD)
    _par = ctl
ORG['G_head'] = ctl_with_org('CTL-head', 'G_head', hd, hd + UP * 0.22 * HS, 'CTL-neck', FWD)

# face space (X = character's left, Y = up, Z = forward)
new_bone('MCH-face_space', hd, hd + UP * 0.1 * HS, 'G_head', roll_to=FWD)

pole_angles = {}


def pole_angle(base, last, pole_loc):
    pole_normal = (last.tail - base.head).cross(pole_loc - base.head)
    proj = pole_normal.cross(base.tail - base.head)
    a = base.x_axis.angle(proj)
    if base.x_axis.cross(proj).dot(base.tail - base.head) < 0:
        a = -a
    return a


hdir_of = {}
BEND = 0.025 * HS   # knees/elbows are slightly pre-bent in the IK chains (stops IK popping)
FINGER_CTLS = []
HALF = []          # (game helper bone, bone it half-follows, amount)
for s, sg in SIDES:
    # ----- CLAVICLE -----
    clav = 'GD_clavicle_' + s
    up_h, el, wr = H('G_uparm_' + s), H('G_lowarm_' + s), H('GD_hand_' + s)
    ORG[clav] = ctl_with_org('CTL-clavicle_' + s, clav, H(clav), up_h, 'CTL-spine_chest', UP)
    fng = 'GD_fng_c1_' + s
    hdir = (H(fng) - wr).normalized() if has(fng) else (wr - el).normalized()
    hdir_of[s] = hdir

    # ----- ARMS: FK -----
    ctl_with_org('FK-uparm_' + s, 'G_uparm_' + s, up_h, el, 'CTL-clavicle_' + s, UP, org='F-FK-uparm_' + s)
    ctl_with_org('FK-lowarm_' + s, 'G_lowarm_' + s, el, wr, 'FK-uparm_' + s, UP, org='F-FK-lowarm_' + s)
    ctl_with_org('FK-hand_' + s, 'GD_hand_' + s, wr, wr + hdir * 0.08 * HS, 'FK-lowarm_' + s, UP, org='F-FK-hand_' + s)
    # ----- ARMS: IK -----
    el2 = el - FWD * BEND
    a1 = new_bone('MCH-IK-uparm_' + s, up_h, el2, 'CTL-clavicle_' + s, roll_to=UP)
    a2 = new_bone('MCH-IK-lowarm_' + s, el2, wr, 'MCH-IK-uparm_' + s, roll_to=UP, connect=True)
    dup_bone('G_uparm_' + s, 'F-IK-uparm_' + s, 'MCH-IK-uparm_' + s)
    dup_bone('G_lowarm_' + s, 'F-IK-lowarm_' + s, 'MCH-IK-lowarm_' + s)
    new_bone('CTL-hand_IK_' + s, wr, wr + hdir * 0.08 * HS, 'CTL-root', roll_to=UP)
    dup_bone('GD_hand_' + s, 'F-IK-hand_' + s, 'CTL-hand_IK_' + s)
    pole = el - FWD * 0.35 * HS
    new_bone('CTL-elbow_pole_' + s, pole, pole - FWD * 0.05 * HS, 'CTL-root', roll_to=UP)
    pole_angles['MCH-IK-lowarm_' + s] = pole_angle(a1, a2, pole)

    # ----- LEGS: FK -----
    th, kn, an = H('G_thigh_' + s), H('G_calf_' + s), H('GD_foot_' + s)
    toe = H('GD_toe_' + s) if has('GD_toe_' + s) else an + FWD * 0.1 * HS
    ctl_with_org('FK-thigh_' + s, 'G_thigh_' + s, th, kn, 'CTL-hips', FWD, org='F-FK-thigh_' + s)
    ctl_with_org('FK-calf_' + s, 'G_calf_' + s, kn, an, 'FK-thigh_' + s, FWD, org='F-FK-calf_' + s)
    ctl_with_org('FK-foot_' + s, 'GD_foot_' + s, an, toe, 'FK-calf_' + s, UP, org='F-FK-foot_' + s)
    # ----- LEGS: IK -----
    kn2 = kn + FWD * BEND
    l1 = new_bone('MCH-IK-thigh_' + s, th, kn2, 'CTL-hips', roll_to=FWD)
    l2 = new_bone('MCH-IK-calf_' + s, kn2, an, 'MCH-IK-thigh_' + s, roll_to=FWD, connect=True)
    dup_bone('G_thigh_' + s, 'F-IK-thigh_' + s, 'MCH-IK-thigh_' + s)
    dup_bone('G_calf_' + s, 'F-IK-calf_' + s, 'MCH-IK-calf_' + s)
    new_bone('CTL-foot_IK_' + s, an, an + FWD * 0.12 * HS, 'CTL-root', roll_to=UP)
    dup_bone('GD_foot_' + s, 'F-IK-foot_' + s, 'CTL-foot_IK_' + s)
    pole = kn + FWD * 0.45 * HS
    new_bone('CTL-knee_pole_' + s, pole, pole + FWD * 0.05 * HS, 'CTL-root', roll_to=UP)
    pole_angles['MCH-IK-calf_' + s] = pole_angle(l1, l2, pole)

    # ----- TOE -----
    if has('GD_toe_' + s):
        ORG['GD_toe_' + s] = ctl_with_org('CTL-toe_' + s, 'GD_toe_' + s, toe, toe + FWD * 0.06 * HS,
                                          'GD_foot_' + s, UP)

    # ----- FINGERS (clean axes: rotate on X to curl) -----
    for L in 'abcde':
        prev_ctl, prev_h = 'GD_hand_' + s, wr
        for i in (1, 2, 3):
            n = 'GD_fng_%s%d_%s' % (L, i, s)
            if not has(n):
                break
            nxt = 'GD_fng_%s%d_%s' % (L, i + 1, s)
            h0 = H(n)
            d = (h0 - prev_h) if i > 1 else hdir * 0.03 * HS
            t0 = H(nxt) if has(nxt) else h0 + d.normalized() * max(d.length * 0.8, 0.012 * HS)
            ctl = 'CTL-fng_%s%d_%s' % (L, i, s)
            ORG[n] = ctl_with_org(ctl, n, h0, safe_tail(h0, t0, hdir, 0.02 * HS), prev_ctl, UP)
            FINGER_CTLS.append((ctl, s))
            prev_ctl, prev_h = ctl, h0

    # ----- game helper bones that should half-follow a joint -----
    for helper, drv, w in (('GD_shldrHalf_', 'G_uparm_', 0.5), ('GD_elbow_', 'G_lowarm_', 0.5),
                           ('GD_hipHalf_', 'G_thigh_', 0.5), ('GD_knee_', 'G_calf_', 0.5)):
        if has(helper + s) and has(drv + s):
            dup_bone(helper + s, 'MCH-HALF-' + helper + s, drv + s)
            HALF.append((helper + s, 'MCH-HALF-' + helper + s, w))

# ----- BULK (scale-only) controls: make a body part bigger without growing its children -----
# (name, follows this game bone, placed between these two joints, game bones it scales)
BULK = []
for s, sg in ([] if not USE_BULK_CONTROLS else SIDES):
    for seg, follow, a, b, targets in (
            ('uparm', 'G_uparm_', 'G_uparm_', 'G_lowarm_', ('GD_uparm_up_', 'GD_uparm_mid_', 'GD_uparm_low_', 'GD_elbow_')),
            ('lowarm', 'G_lowarm_', 'G_lowarm_', 'GD_hand_', ('GD_lowarm_up_', 'GD_lowarm_mid_', 'GD_lowarm_low_')),
            ('thigh', 'G_thigh_', 'G_thigh_', 'G_calf_', ('GD_thigh_up_', 'GD_thigh_mid_', 'GD_thigh_low_', 'GD_knee_', 'GD_groin_')),
            ('calf', 'G_calf_', 'G_calf_', 'GD_foot_', ('GD_calf_up_', 'GD_calf_mid_', 'GD_calf_low_')),
            ):
        if not (has(follow + s) and has(a + s) and has(b + s)):
            continue
        mid = H(a + s) + (H(b + s) - H(a + s)) * 0.3
        name = 'CTL-bulk_%s_%s' % (seg, s)
        new_bone(name, mid, mid + UP * 0.03 * HS, follow + s, roll_to=FWD)
        BULK.append((name, s, [t + s for t in targets if has(t + s)], seg))

# ----- EYES / LOOK-AT -----
eye_ok = all(has(F('G_eye_' + s)) for s, _ in SIDES)
if eye_ok:
    pup = {s: H(F('GD_pupil_' + s)) if has(F('GD_pupil_' + s)) else H(F('G_eye_' + s)) for s, _ in SIDES}
    center = (pup['L'] + pup['R']) * 0.5 + FWD * 0.35 * HS
    new_bone('CTL-eyes', center, center + UP * 0.03 * HS, 'CTL-root', roll_to=FWD)
    for s, sg in SIDES:
        eye = F('G_eye_' + s)
        tgt = pup[s] + FWD * 0.35 * HS
        new_bone('CTL-eye_' + s, tgt, tgt + UP * 0.02 * HS, 'CTL-eyes', roll_to=FWD)
        eh = H(eye)
        par = eb[eye].parent.name if eb[eye].parent else 'G_head'
        new_bone('MCH-eye_track_' + s, eh, eh + (tgt - eh).normalized() * 0.03 * HS, par, roll_to=UP)
        dup_bone(eye, 'F-eye_' + s, 'MCH-eye_track_' + s)

# ----- FACE PANEL -----
T = 2 * u   # travel of each slider
PANEL_C = hd + LEFT * 0.36 * HS + UP * 0.12 * HS + FWD * 0.12 * HS
new_bone('CTL-face_panel', PANEL_C, PANEL_C + UP * 0.02 * HS, 'CTL-root', roll_to=FWD)

# (id, label, x, y, kind, ymin, ymax)  x/y in units of u; ymin/ymax as a fraction of T
SLIDERS = [
    ('brow_R', 'Brow R', -5, 6, '2D', -1, 1),
    ('brow_L', 'Brow L', 5, 6, '2D', -1, 1),
    ('eye_R', 'Eyelid R', -5, 0, '1D', -1, 1),
    ('eye_L', 'Eyelid L', 5, 0, '1D', -1, 1),
    ('jaw', 'Jaw', 0, -4.5, '1D', -1, 0),
    ('mouth_R', 'Mouth R', -5, -6.5, '2D', -1, 1),
    ('mouth_L', 'Mouth L', 5, -6.5, '2D', -1, 1),
    ('lip_upper', 'Upper lip', -5, -12.5, '1D', -1, 1),
    ('pucker', 'Pucker / Wide', 0, -12.5, '1D', -1, 1),
    ('lip_lower', 'Lower lip', 5, -12.5, '1D', -1, 1),
]
PANEL_X = (-9.5, 9.5)
PANEL_Y = (-16, 12)


def panel_point(x, y, z=0.0):
    return PANEL_C + LEFT * (x * u) + UP * (y * u) + FWD * z


for sid, lab, x, y, kind, y0, y1 in SLIDERS:
    p = panel_point(x, y, 0.002 * HS)
    new_bone('CTL-face_' + sid, p, p + UP * 0.01 * HS, 'CTL-face_panel', roll_to=FWD)

# Imported bones are often "connected" to their parent, which only lets you
# ROTATE them. Disconnect everything (rest pose doesn't change) so every
# control can also be MOVED. Only the internal IK chains stay connected.
for e in eb:
    if not e.name.startswith('MCH-IK-'):
        e.use_connect = False

# Independent stretching: scaling a control (on any axis) only stretches THAT
# body part. Its children follow the new length but don't inherit the stretch.
NO_INHERIT = ['CTL-spine_stomach', 'CTL-spine_chest', 'CTL-neck', 'CTL-head']
for s, _ in SIDES:
    NO_INHERIT += ['CTL-clavicle_' + s, 'FK-uparm_' + s, 'FK-lowarm_' + s, 'FK-hand_' + s,
                   'FK-thigh_' + s, 'FK-calf_' + s, 'FK-foot_' + s,
                   'MCH-IK-uparm_' + s, 'MCH-IK-thigh_' + s,
                   'GD_hand_' + s, 'GD_foot_' + s]        # hand/foot take their scale from their own controls
for n in NO_INHERIT:
    if n in eb:
        eb[n].inherit_scale = 'NONE'
# finger segments 2-3: a scaled hand still scales the whole finger,
# but stretching one segment barely affects the next
for n, s in FINGER_CTLS:
    if not n.startswith('CTL-fng_') or n[9] == '1':
        continue
    eb[n].inherit_scale = 'AVERAGE'

bpy.ops.object.mode_set(mode='POSE')
pbs = arm.pose.bones
bones = arm.data.bones

# =====================================================================
#  4. Pose mode: clear pose, shapes, colors, constraints
# =====================================================================
for pb in pbs:
    pb.location = (0, 0, 0)
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.rotation_euler = (0, 0, 0)
    pb.scale = (1, 1, 1)


def set_shape(name, wgt, size, normal=None, inplane=None, offset=None, color=None, wire=1.0):
    pb = pbs.get(name)
    if pb is None:
        return
    b = pb.bone
    R = b.matrix_local.to_3x3().normalized()
    Rinv = R.transposed()
    n = (normal if normal is not None else R.col[1]).normalized()
    f = inplane if inplane is not None else pick_roll_vec(n, FWD, UP, LEFT)
    f = (f - f.dot(n) * n).normalized()
    x = n.cross(f).normalized()
    M = Matrix((x, n, f)).transposed()
    L = Rinv @ M
    pb.custom_shape = wgt
    pb.use_custom_shape_bone_size = False
    pb.custom_shape_scale_xyz = (size, size, size)
    pb.custom_shape_rotation_euler = L.to_euler('XYZ')
    if offset is not None:
        pb.custom_shape_translation = Rinv @ offset
    if hasattr(pb, 'custom_shape_wire_width'):
        pb.custom_shape_wire_width = wire
    if color:
        pb.color.palette = color
    b.show_wire = True


def child_vec(name):
    b = bones[name]
    kids = [c for c in b.children]
    if kids:
        avg = sum((c.head_local for c in kids), Vector()) / len(kids)
        v = avg - b.head_local
        if v.length > 1e-5:
            return v
    return b.matrix_local.to_3x3().col[1].normalized() * max(b.length, 0.01 * HS)


COL = {'L': 'THEME04', 'R': 'THEME01', None: 'THEME09'}


def bvec(name):
    b = bones[name]
    return b.tail_local - b.head_local

# ---------- bone collections ----------
acoll = arm.data.collections
for c in list(getattr(arm.data, 'collections_all', acoll)):
    try:
        acoll.remove(c)
    except Exception:
        pass
C = {}
for key, label, vis in [
    ('main', 'Body', True), ('shape', 'Body Shape (scale)', True),
    ('armIK', 'Arms IK', ARMS_IK_DEFAULT > 0.5), ('armFK', 'Arms FK', ARMS_IK_DEFAULT <= 0.5),
    ('legIK', 'Legs IK', LEGS_IK_DEFAULT > 0.5), ('legFK', 'Legs FK', LEGS_IK_DEFAULT <= 0.5),
    ('fing', 'Fingers & Toes', True), ('hair', 'Hair', True), ('cloth', 'Clothes', True),
    ('eyes', 'Eye Target', True), ('panel', 'Face Panel', True), ('tweak', 'Face Details', True),
    ('extra', 'Extra Tweaks (twist/muscle)', False), ('mch', 'Mechanism (hidden)', False)]:
    c = acoll.new(label)
    c.is_visible = vis
    C[key] = c
assigned = set()


def put(name, key):
    if name in bones and name not in assigned:
        C[key].assign(bones[name])
        assigned.add(name)


# ---------- body ----------
set_shape('CTL-root', W_ROOT, 0.45 * HS, normal=UP, inplane=FWD, color='THEME09', wire=2.0)
set_shape('CTL-torso', W_SQUARE, 0.2 * HS, normal=UP, inplane=FWD, color='THEME09', wire=2.0)
# whole-body size is done by scaling the armature OBJECT (Object Mode > S),
# so root/torso scale are locked to keep every body part independent
for n in ('CTL-root', 'CTL-torso'):
    pbs[n].lock_scale = (True, True, True)
set_shape('CTL-hips', W_CIRCLE, 0.16 * HS, normal=UP, offset=-UP * 0.05 * HS, color='THEME09', wire=1.5)
for n, r, frac in (('CTL-spine_waist', 0.15, 0.5), ('CTL-spine_stomach', 0.15, 0.5),
                   ('CTL-spine_chest', 0.18, 0.4), ('CTL-neck', 0.07, 0.5)):
    set_shape(n, W_CIRCLE, r * HS, normal=UP, offset=bvec(n) * frac, color='THEME09', wire=1.5)
set_shape('CTL-head', W_CIRCLE, 0.17 * HS, normal=UP, offset=UP * 0.3 * HS, color='THEME09', wire=2.5)
for n in ('CTL-root', 'CTL-torso', 'CTL-hips', 'CTL-spine_waist', 'CTL-spine_stomach', 'CTL-spine_chest',
          'CTL-neck', 'CTL-head'):
    put(n, 'main')
for s, sg in SIDES:
    n = 'CTL-clavicle_' + s
    set_shape(n, W_CIRCLE, 0.05 * HS, normal=bvec(n), offset=bvec(n) * 0.7 + UP * 0.04 * HS,
              color=COL[s], wire=1.5)
    put(n, 'main')

# ---------- arms and legs ----------
props_pb = pbs['CTL-root']


def add_prop(name, val):
    props_pb[name] = val
    try:
        props_pb.id_properties_ui(name).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0,
                                               description="0 = FK, 1 = IK")
    except Exception:
        pass


def drive_influence(con, prop):
    fc = con.driver_add('influence')
    d = fc.driver
    d.type = 'AVERAGE'
    for v in list(d.variables):
        d.variables.remove(v)
    var = d.variables.new()
    var.name = 'ik'
    var.type = 'SINGLE_PROP'
    var.targets[0].id_type = 'OBJECT'
    var.targets[0].id = arm
    var.targets[0].data_path = 'pose.bones["CTL-root"]["%s"]' % prop


def copy_tr(owner, target, kind='COPY_TRANSFORMS', prop=None, name=None):
    c = pbs[owner].constraints.new(kind)
    c.target = arm
    c.subtarget = target
    if name:
        c.name = name
    if prop:
        drive_influence(c, prop)
    return c


def copy_scale_local(owner, target, prop=None, offset=False, name='Scale'):
    """owner takes the control's own (local) scale; prop = IK switch driver"""
    c = pbs[owner].constraints.new('COPY_SCALE')
    c.name = name
    c.target = arm
    c.subtarget = target
    c.target_space = 'LOCAL'
    c.owner_space = 'LOCAL'
    c.use_offset = offset
    if prop:
        drive_influence(c, prop)
    return c


def ik(owner, target, pole, angle):
    c = pbs[owner].constraints.new('IK')
    c.target = arm
    c.subtarget = target
    c.pole_target = arm
    c.pole_subtarget = pole
    c.pole_angle = angle
    c.chain_count = 2
    c.use_stretch = False
    return c


for s, sg in SIDES:
    col = COL[s]
    # arm
    pa, pl = 'IK_arm_' + s, 'IK_leg_' + s
    add_prop(pa, ARMS_IK_DEFAULT)
    add_prop(pl, LEGS_IK_DEFAULT)
    copy_tr('G_uparm_' + s, 'F-FK-uparm_' + s, name='FK')
    copy_tr('G_uparm_' + s, 'F-IK-uparm_' + s, prop=pa, name='IK')
    copy_tr('G_lowarm_' + s, 'F-FK-lowarm_' + s, name='FK')
    copy_tr('G_lowarm_' + s, 'F-IK-lowarm_' + s, prop=pa, name='IK')
    copy_tr('GD_hand_' + s, 'F-FK-hand_' + s, name='FK')
    copy_tr('GD_hand_' + s, 'F-IK-hand_' + s, prop=pa, name='IK')
    ik('MCH-IK-lowarm_' + s, 'CTL-hand_IK_' + s, 'CTL-elbow_pole_' + s, pole_angles['MCH-IK-lowarm_' + s])
    # leg
    copy_tr('G_thigh_' + s, 'F-FK-thigh_' + s, name='FK')
    copy_tr('G_thigh_' + s, 'F-IK-thigh_' + s, prop=pl, name='IK')
    copy_tr('G_calf_' + s, 'F-FK-calf_' + s, name='FK')
    copy_tr('G_calf_' + s, 'F-IK-calf_' + s, prop=pl, name='IK')
    copy_tr('GD_foot_' + s, 'F-FK-foot_' + s, name='FK')
    copy_tr('GD_foot_' + s, 'F-IK-foot_' + s, prop=pl, name='IK')
    ik('MCH-IK-calf_' + s, 'CTL-foot_IK_' + s, 'CTL-knee_pole_' + s, pole_angles['MCH-IK-calf_' + s])

    # FK shapes (rings around the limb)
    for fk, r, frac in (('FK-uparm_', 0.06, 0.65), ('FK-lowarm_', 0.05, 0.65), ('FK-hand_', 0.045, 0.4),
                        ('FK-thigh_', 0.09, 0.65), ('FK-calf_', 0.07, 0.65), ('FK-foot_', 0.06, 0.5)):
        v = bvec(fk + s)
        set_shape(fk + s, W_CIRCLE, r * HS, normal=v, offset=v * frac, color=col, wire=1.5)
    hv = bvec('FK-hand_' + s)
    for n in ('FK-uparm_', 'FK-lowarm_', 'FK-hand_'):
        put(n + s, 'armFK')
    for n in ('FK-thigh_', 'FK-calf_', 'FK-foot_'):
        put(n + s, 'legFK')

    # IK shapes
    set_shape('CTL-hand_IK_' + s, W_CUBE, 0.045 * HS, normal=hv, inplane=UP, offset=hv.normalized() * 0.045 * HS, color=col, wire=2.0)
    set_shape('CTL-elbow_pole_' + s, W_DIAMOND, 0.025 * HS, normal=UP, color=col)
    ground = -UP * (H('GD_foot_' + s) - root_h).dot(UP)
    set_shape('CTL-foot_IK_' + s, W_FOOT, 0.16 * HS, normal=UP, inplane=FWD, offset=ground + FWD * 0.0, color=col, wire=2.0)
    set_shape('CTL-knee_pole_' + s, W_DIAMOND, 0.03 * HS, normal=UP, color=col)
    put('CTL-hand_IK_' + s, 'armIK')
    put('CTL-elbow_pole_' + s, 'armIK')
    put('CTL-foot_IK_' + s, 'legIK')
    put('CTL-knee_pole_' + s, 'legIK')
    # toe
    n = 'CTL-toe_' + s
    if n in bones:
        set_shape(n, W_CIRCLE, 0.035 * HS, normal=bvec(n), offset=bvec(n) * 0.3, color=col)
        put(n, 'fing')

# ---------- fingers ----------
for n, s in FINGER_CTLS:
    v = bvec(n)
    set_shape(n, W_CIRCLE, 0.011 * HS, normal=v, offset=v * 0.5, color=COL[s])
    put(n, 'fing')

# ---------- every game bone that now follows a clean control ----------
for d, org in ORG.items():
    copy_tr(d, org, name='Follow control')

# ---------- automatic helpers (shoulder / elbow / hip / knee / forearm twist) ----------
AUTO = set()
for helper, mch, w in HALF:
    c = pbs[helper].constraints.new('COPY_ROTATION')
    c.name = 'Auto half-follow'
    c.target = arm
    c.subtarget = mch
    c.influence = w
    AUTO.add(helper)


def add_twist(owner, src, w):
    """forearm twist: the owner rolls a fraction (w) of the hand's roll"""
    if not (has(owner) and has(src)):
        return
    oy = bones[owner].matrix_local.to_3x3().col[1].normalized()
    sy = bones[src].matrix_local.to_3x3().col[1].normalized()
    d = oy.dot(sy)
    if abs(d) < 0.85:
        log("Twist skipped (axes not aligned):", owner)
        return
    sign = 1.0 if d > 0 else -1.0
    c = pbs[owner].constraints.new('TRANSFORM')
    c.name = 'Auto twist'
    c.target = arm
    c.subtarget = src
    c.target_space = 'LOCAL'
    c.owner_space = 'LOCAL'
    c.map_from = 'ROTATION'
    try:
        c.from_rotation_mode = 'SWING_TWIST_Y'
    except Exception:
        pass
    c.from_min_y_rot = -math.pi
    c.from_max_y_rot = math.pi
    c.map_to = 'ROTATION'
    c.map_to_x_from = 'X'
    c.map_to_y_from = 'Y'
    c.map_to_z_from = 'Z'
    c.to_min_y_rot = -math.pi * w * sign
    c.to_max_y_rot = math.pi * w * sign
    c.mix_mode_rot = 'AFTER'
    AUTO.add(owner)


for s, _ in SIDES:
    for helper, w in (('GD_lowarm_up_', 0.1), ('GD_lowarm_mid_', 0.5), ('GD_lowarm_low_', 0.85)):
        add_twist(helper + s, 'GD_hand_' + s, w)

# ---------- hair, clothes, tail ----------
for b in bones:
    n = b.name
    if n not in needed:
        continue
    if 'hair' in n:
        v = child_vec(n)
        set_shape(n, W_CIRCLE, 0.025 * HS, normal=v, offset=v * 0.5, color='THEME02')
        put(n, 'hair')
    elif n.startswith(('GDU_sash', 'GDU_obi', 'GDU_skirt', 'GD_tail')):
        v = child_vec(n)
        set_shape(n, W_CIRCLE, 0.03 * HS, normal=v, offset=v * 0.5, color='THEME05')
        put(n, 'cloth')

# ---------- eyes ----------
if eye_ok:
    set_shape('CTL-eyes', W_EYES, 0.07 * HS, normal=FWD, inplane=UP, color='THEME07', wire=2.0)
    put('CTL-eyes', 'eyes')
    for s, sg in SIDES:
        set_shape('CTL-eye_' + s, W_CIRCLE, 0.022 * HS, normal=FWD, inplane=UP, color=COL[s])
        put('CTL-eye_' + s, 'eyes')
        c = pbs['MCH-eye_track_' + s].constraints.new('DAMPED_TRACK')
        c.target = arm
        c.subtarget = 'CTL-eye_' + s
        c.track_axis = 'TRACK_Y'
        copy_tr(F('G_eye_' + s), 'F-eye_' + s, name='LookAt')
        copy_scale_local(F('G_eye_' + s), 'CTL-eye_' + s, offset=True, name='Eye size')

# ---------- face detail controls ----------
face_root = F('G_face_base')
face_bones = []
if has(face_root):
    for b in bones[face_root].children_recursive:
        n = b.name
        if n not in needed or 'hair' in n:
            continue
        if n.startswith('G_') and n.endswith(('base' + SUF, 'base')):
            continue
        if n.startswith('G_eye_'):
            continue
        face_bones.append(n)
for n in face_bones:
    s = 'L' if ('_L' + SUF) in n or n.endswith('_L') else 'R' if ('_R' + SUF) in n or n.endswith('_R') else None
    if n.startswith(F('GD_ago')) or n == F('GD_ago'):
        jaw_end = F('GD_jaw_end')
        off = (H(jaw_end) - H(n)) if has(jaw_end) else FWD * 0.08 * HS
        set_shape(n, W_JAW, 0.03 * HS, normal=FWD, inplane=UP, offset=off + FWD * 0.01 * HS, color='THEME09', wire=2.0)
    else:
        set_shape(n, W_SPHERE, 0.0028 * HS, normal=FWD, inplane=UP, offset=FWD * 0.003 * HS,
                  color={'L': 'THEME04', 'R': 'THEME01', None: 'THEME06'}[s])
    put(n, 'tweak')

# =====================================================================
#  5. Face panel: sliders -> face bones
# =====================================================================
for sid, lab, x, y, kind, y0, y1 in SLIDERS:
    n = 'CTL-face_' + sid
    pb = pbs[n]
    set_shape(n, W_CIRCLE if kind == '1D' else W_DIAMOND, 0.65 * u, normal=FWD, inplane=UP, color='THEME09', wire=2.0)
    c = pb.constraints.new('LIMIT_LOCATION')
    c.owner_space = 'LOCAL'
    c.use_transform_limit = True
    for ax in 'xyz':
        setattr(c, 'use_min_' + ax, True)
        setattr(c, 'use_max_' + ax, True)
    if kind == '2D':
        c.min_x, c.max_x = -T, T
    else:
        c.min_x = c.max_x = 0
    c.min_y, c.max_y = y0 * T, y1 * T
    c.min_z = c.max_z = 0
    pb.lock_location = (kind == '1D', False, True)
    pb.lock_rotation = (True, True, True)
    pb.lock_rotation_w = True
    pb.lock_scale = (True, True, True)
    put(n, 'panel')

# panel frame widget (bone local coords: X=left, Y=up, Z=forward)
pv, pe = [], []


def seg(a, b):
    pv.extend([(a[0] * u, a[1] * u, 0), (b[0] * u, b[1] * u, 0)])
    pe.append((len(pv) - 2, len(pv) - 1))


def rect(x0, y0, x1, y1):
    seg((x0, y0), (x1, y0)); seg((x1, y0), (x1, y1)); seg((x1, y1), (x0, y1)); seg((x0, y1), (x0, y0))


# the panel bone sits at (0,0)
rect(PANEL_X[0], PANEL_Y[0], PANEL_X[1], PANEL_Y[1])
rect(PANEL_X[0] + 0.3, PANEL_Y[0] + 0.3, PANEL_X[1] - 0.3, PANEL_Y[1] - 0.3)
Tu = T / u
for sid, lab, x, y, kind, y0, y1 in SLIDERS:
    if kind == '2D':
        rect(x - Tu, y - Tu, x + Tu, y + Tu)
        seg((x - Tu, y), (x + Tu, y))
        seg((x, y - Tu), (x, y + Tu))
    else:
        seg((x, y + y0 * Tu), (x, y + y1 * Tu))
        for yy in (y0, 0, y1):
            seg((x - 0.6, y + yy * Tu), (x + 0.6, y + yy * Tu))
for yy in (3.7, -3.0, -9.0):
    seg((PANEL_X[0] + 1, yy), (PANEL_X[1] - 1, yy))

panel_w = make_wgt("face_panel", pv, pe)
ppb = pbs['CTL-face_panel']
ppb.custom_shape = panel_w
ppb.use_custom_shape_bone_size = False
ppb.custom_shape_scale_xyz = (1, 1, 1)
ppb.custom_shape_rotation_euler = (0, 0, 0)
ppb.color.palette = 'THEME03'
ppb.bone.show_wire = True
put('CTL-face_panel', 'panel')


def face_map(owner, slider, axis, smin, smax, vmin, vmax, rot=False, tag=''):
    """slider local [smin,smax] -> offset (or rotation) [vmin,vmax] in face space"""
    pb = pbs.get(owner)
    if pb is None:
        return
    c = pb.constraints.new('TRANSFORM')
    c.name = 'Panel ' + slider.replace('CTL-face_', '') + tag
    c.target = arm
    c.subtarget = slider
    c.target_space = 'LOCAL'
    c.owner_space = 'CUSTOM'
    c.space_object = arm
    c.space_subtarget = 'MCH-face_space'
    c.map_from = 'LOCATION'
    a = axis.lower()
    setattr(c, 'from_min_' + a, smin)
    setattr(c, 'from_max_' + a, smax)
    c.map_to_x_from = axis
    c.map_to_y_from = axis
    c.map_to_z_from = axis
    if rot:
        c.map_to = 'ROTATION'
        c.mix_mode_rot = 'BEFORE'
        for i, ax in enumerate('xyz'):
            setattr(c, 'to_min_%s_rot' % ax, vmin[i])
            setattr(c, 'to_max_%s_rot' % ax, vmax[i])
    else:
        c.map_to = 'LOCATION'
        c.mix_mode = 'ADD'
        for i, ax in enumerate('xyz'):
            setattr(c, 'to_min_' + ax, vmin[i])
            setattr(c, 'to_max_' + ax, vmax[i])


def to_face(v):
    """armature-space vector -> face space"""
    return Vector((v.dot(LEFT), v.dot(UP), v.dot(FWD)))


def prune(names):
    """drop bones whose parent is already in the list (they would move twice)"""
    names = [n for n in names if has(n)]
    st = set(names)
    out = []
    for n in names:
        p = bones[n].parent
        dup = False
        while p:
            if p.name in st:
                dup = True
                break
            p = p.parent
        if not dup:
            out.append(n)
    return out


def sym(owner, slider, axis, vmax, w=1.0):
    v = Vector(vmax) * w
    face_map(owner, slider, axis, -T, T, -v, v)


def half(owner, slider, axis, v_neg, v_pos, w=1.0):
    """two ranges: [-T,0] -> v_neg..0  and  [0,T] -> 0..v_pos"""
    z = Vector((0, 0, 0))
    if v_neg is not None:
        face_map(owner, slider, axis, -T, 0, Vector(v_neg) * w, z, tag=' -')
    if v_pos is not None:
        face_map(owner, slider, axis, 0, T, z, Vector(v_pos) * w, tag=' +')


def fp(n):
    return to_face(H(n))


mm = 0.001 * HS
mw = abs(fp(F('GD_lip_up_end_L')).x) if has(F('GD_lip_up_end_L')) else 10 * mm   # half mouth width

for s, sg in SIDES:
    # ----- BROWS -----
    sl = 'CTL-face_brow_' + s
    brows = prune([F('GD_mayu_%d_%s' % (i, s)) for i in range(1, 6)] + [F('GD_frown_mayu_' + s)])
    upm, lowm = F('GD_eyelid_upmid_' + s), F('GD_eyelid_lowmid_' + s)
    gap = (fp(upm).y - fp(lowm).y) if has(upm) and has(lowm) else 20 * mm
    gap = max(gap, 8 * mm)
    order = sorted(brows, key=lambda n: abs(fp(n).x))
    for i, n in enumerate(order):
        w = 1.0 - 2.0 * i / max(len(order) - 1, 1)     # inner 1 ... outer -1
        sym(n, sl, 'Y', (0, 0.4 * gap, 0))                # raise / lower
        sym(n, sl, 'X', (0, sg * w * 0.3 * gap, 0))       # angry / sad
    # ----- EYELIDS -----
    sl = 'CTL-face_eye_' + s
    lid_up = [n for n in face_bones if ('eyelid_up' in n or 'eyelid_arch' in n) and n.endswith(s + SUF)]
    lid_low = [n for n in face_bones if 'eyelid_low' in n and n.endswith(s + SUF)]
    if has(upm) and has(lowm):
        y_meet = fp(lowm).y + 0.3 * gap
        for n in prune(lid_up):
            dy = y_meet - fp(n).y
            half(n, sl, 'Y', (0, min(dy, 0), 0), (0, 0.18 * gap, 0))
        for n in prune(lid_low):
            dy = y_meet - fp(n).y
            half(n, sl, 'Y', (0, max(dy, 0) * 0.9, 0), (0, -0.06 * gap, 0))
    # cheeks rise a little when closing (squint)
    for n in prune([F('GD_cheekBone_' + s)]):
        half(n, sl, 'Y', (0, 0.08 * gap, 0), None)

    # ----- MOUTH CORNERS (2D) -----
    sl = 'CTL-face_mouth_' + s
    ends = prune([F('GD_lip_up_end_' + s), F('GD_lip_low_end_' + s), F('GD_mouth_siwa_' + s)])
    outs = prune([F('GD_lip_up_out_' + s), F('GD_lip_low_out_' + s)])
    cheek = prune([F('GD_cheekLine_' + s), F('GD_cheekBone_' + s)])
    for grp, w in ((ends, 1.0), (outs, 0.5), (cheek, 0.35)):
        for n in grp:
            # up = smile, down = frown
            half(n, sl, 'Y', (sg * -0.05 * mw, -0.55 * mw, 0), (sg * 0.2 * mw, 0.6 * mw, -0.1 * mw), w)
            # outward = wide, inward = narrow
            v_out = (sg * 0.5 * mw, 0, -0.15 * mw)
            v_in = (-sg * 0.45 * mw, 0, 0.2 * mw)
            if sg > 0:
                half(n, sl, 'X', v_in, v_out, w)
            else:
                half(n, sl, 'X', v_out, v_in, w)

# ----- JAW -----
jaw = F('GD_ago')
if has(jaw):
    face_map(jaw, 'CTL-face_jaw', 'Y', -T, 0, (math.radians(14), 0, 0), (0, 0, 0), rot=True, tag=' rot')
    face_map(jaw, 'CTL-face_jaw', 'Y', -T, 0, (0, -1.5 * mm, -0.5 * mm), (0, 0, 0), tag=' loc')

# ----- LIPS -----
up_lips = [(F('GD_lip_up_center'), 1.0)] + [(F('GD_lip_up_in_' + s), 0.9) for s, _ in SIDES] + \
          [(F('GD_lip_up_out_' + s), 0.6) for s, _ in SIDES]
low_lips = [(F('GD_lip_low_center'), 1.0)] + [(F('GD_lip_low_in_' + s), 0.9) for s, _ in SIDES] + \
           [(F('GD_lip_low_out_' + s), 0.6) for s, _ in SIDES]
for n, w in up_lips:
    if has(n):
        half(n, 'CTL-face_lip_upper', 'Y', (0, -0.25 * mw, 0), (0, 0.4 * mw, 0), w)
for n, w in low_lips:
    if has(n):
        half(n, 'CTL-face_lip_lower', 'Y', (0, -0.4 * mw, 0), (0, 0.25 * mw, 0), w)

# ----- PUCKER (up) / WIDE (down) -----
for s, sg in SIDES:
    for n in (F('GD_lip_up_end_' + s), F('GD_lip_low_end_' + s)):
        if has(n):
            half(n, 'CTL-face_pucker', 'Y', (sg * 0.4 * mw, 0.03 * mw, 0), (-sg * 0.45 * mw, 0, 0.25 * mw))
    for n in (F('GD_lip_up_out_' + s), F('GD_lip_low_out_' + s)):
        if has(n):
            half(n, 'CTL-face_pucker', 'Y', (sg * 0.2 * mw, 0, 0), (-sg * 0.25 * mw, 0, 0.3 * mw))
    for n in (F('GD_lip_up_in_' + s), F('GD_lip_low_in_' + s)):
        if has(n):
            half(n, 'CTL-face_pucker', 'Y', None, (-sg * 0.08 * mw, 0, 0.35 * mw))
for n in (F('GD_lip_up_center'), F('GD_lip_low_center')):
    if has(n):
        half(n, 'CTL-face_pucker', 'Y', None, (0, 0, 0.35 * mw))

# ---------- bulk controls (scale only) ----------
BULK_SIZE = {'uparm': 0.075, 'lowarm': 0.065, 'hand': 0.06, 'thigh': 0.11, 'calf': 0.085, 'foot': 0.07}
for name, s, targets, seg in BULK:
    pb = pbs[name]
    axis = UP if seg == 'foot' else (bvec('FK-uparm_' + s) if seg in ('uparm', 'lowarm', 'hand') else UP)
    set_shape(name, W_BULK, BULK_SIZE[seg] * HS, normal=axis, color='THEME03', wire=1.5)
    pb.lock_location = (True, True, True)
    pb.lock_rotation = (True, True, True)
    pb.lock_rotation_w = True
    put(name, 'shape')
    for t in prune(targets):
        c = pbs[t].constraints.new('COPY_SCALE')
        c.name = 'Bulk'
        c.target = arm
        c.subtarget = name
        c.target_space = 'LOCAL'
        c.owner_space = 'LOCAL'
        c.use_offset = True
        try:
            c.use_make_uniform = True
        except Exception:
            pass

# ---------- body shape (scale bones) and extra tweaks ----------
# Driven bones (the deform chain that follows the controls) stay hidden.
DRIVEN = {'G_root'} | set(ORG) | AUTO
for s, _ in SIDES:
    DRIVEN |= {'G_uparm_' + s, 'G_lowarm_' + s, 'GD_hand_' + s, 'G_thigh_' + s, 'G_calf_' + s,
               'GD_foot_' + s, F('G_eye_' + s)}
SHAPE_BONES = {'GD_pelvis_scl': 0.13, 'GD_waist_scl': 0.12, 'GD_stomach_scl': 0.12,
               'GD_chest_scl': 0.14, 'GD_neck_scl': 0.05, 'GD_head_def': 0.1}
for n, r in SHAPE_BONES.items():
    if has(n) and n in weighted and n not in assigned:
        off = FWD * (r + 0.03) * HS if n != 'GD_head_def' else UP * 0.2 * HS
        set_shape(n, W_CUBE, 0.025 * HS, normal=UP, inplane=FWD, offset=off, color='THEME03', wire=1.5)
        put(n, 'shape')
for b in bones:
    n = b.name
    if n in assigned or n in DRIVEN or n not in weighted:
        continue
    if n.startswith(('GDU_BAKE', 'FX_')):
        continue
    side = 'L' if n.endswith('_L') else 'R' if n.endswith('_R') else None
    set_shape(n, W_DIAMOND, 0.012 * HS, normal=UP, inplane=FWD, color=COL[side])
    put(n, 'extra')

# ---------- everything else: hidden mechanism ----------
for b in bones:
    if b.name not in assigned:
        C['mch'].assign(b)

arm.data['rig_id'] = RIG_ID
arm.data['rig_version'] = RIG_VERSION
arm.data['face_T'] = T
arm.data.display_type = 'OCTAHEDRAL'
# make sure the control shapes are actually drawn
for attr in ('show_bone_custom_shapes', 'show_bone_colors'):
    if hasattr(arm.data, attr):
        setattr(arm.data, attr, True)
arm.show_in_front = True

# =====================================================================
#  6. Panel text labels
# =====================================================================
lab_coll = bpy.data.collections.get("GokuRig_Labels")
if lab_coll is None:
    lab_coll = bpy.data.collections.new("GokuRig_Labels")
    scene.collection.children.link(lab_coll)

bpy.context.view_layer.update()
arm_mw = arm.matrix_world
text_rot = Matrix((LEFT, UP, FWD)).transposed().to_4x4()


def add_label(text, x, y, size):
    cu = bpy.data.curves.new("lbl_" + text, 'FONT')
    cu.body = text
    cu.size = size
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    ob = bpy.data.objects.new("lbl_" + text, cu)
    lab_coll.objects.link(ob)
    ob.parent = arm
    ob.parent_type = 'BONE'
    ob.parent_bone = 'CTL-face_panel'
    bpy.context.view_layer.update()
    p = panel_point(x, y, 0.001 * HS)
    M = Matrix.Translation(p) @ text_rot
    ob.matrix_world = arm_mw @ M
    ob.hide_select = True
    ob.hide_render = True
    ob.show_in_front = True
    return ob


add_label("FACE", 0, 10.3, 1.6 * u)
for sid, lab, x, y, kind, y0, y1 in SLIDERS:
    ly = y + (y1 * Tu if kind == '1D' else Tu) + 0.9
    add_label(lab, x, ly, 0.85 * u)
add_label("open", 8.2, 1.5, 0.55 * u)
add_label("close", 8.2, -1.5, 0.55 * u)
add_label("open", 1.9, -6.5, 0.55 * u)

# =====================================================================
#  7. Cel shading material + outline
# =====================================================================
import os


def load_img(rel, noncolor):
    if not rel:
        return None
    path = os.path.join(TEX_DIR, rel)
    if not os.path.isfile(path):
        log("Texture not found:", path)
        return None
    name = os.path.basename(path)
    img = bpy.data.images.get(name)
    if img is None:
        try:
            img = bpy.data.images.load(path, check_existing=True)
        except Exception:
            log("Could not load texture:", path)
            return None
    if noncolor:
        img.colorspace_settings.name = 'Non-Color'
    # the alpha of these textures is data (masks), not transparency:
    # without this Blender darkens the color where alpha is low
    try:
        img.alpha_mode = 'CHANNEL_PACKED'
    except Exception:
        pass
    return img


IMG_BASE = load_img(TEX_BASE, False)
IMG_SSS = load_img(TEX_SSS, False)
IMG_ILM = load_img(TEX_ILM, True)
IMG_DECAL = load_img(TEX_DECAL, True)


def mix_sock(node, name, typ='RGBA'):
    for s in node.inputs:
        if s.name == name and s.type == typ:
            return s
    return node.inputs[name]


def mix_out(node, typ='RGBA'):
    for s in node.outputs:
        if s.type == typ:
            return s
    return node.outputs[0]


def build_cel(name, uv0, uv1, colattr, use_decal):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    nt = mat.node_tree
    N, Lk = nt.nodes, nt.links
    N.clear()
    X = [0]

    def node(t, x, y, **kw):
        n = N.new(t)
        n.location = (x, y)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def link(a, b):
        Lk.new(a, b)

    def tex(img, x, y, uvname, extend=False):
        t = node('ShaderNodeTexImage', x, y)
        t.image = img
        if extend:
            t.extension = 'EXTEND'
        uvn = node('ShaderNodeUVMap', x - 220, y)
        uvn.uv_map = uvname
        link(uvn.outputs['UV'], t.inputs['Vector'])
        return t

    def obj_attr(an, x, y):
        a = node('ShaderNodeAttribute', x, y)
        a.attribute_type = 'OBJECT'
        a.attribute_name = an
        return a.outputs['Fac']

    def math(op, a, b, x, y, clamp=False):
        m = node('ShaderNodeMath', x, y)
        m.operation = op
        m.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = v
            else:
                link(v, m.inputs[i])
        return m.outputs[0]

    def mixc(blend, fac, a, b, x, y):
        m = node('ShaderNodeMix', x, y)
        m.data_type = 'RGBA'
        m.blend_type = blend
        if isinstance(fac, (int, float)):
            m.inputs['Factor'].default_value = fac
        else:
            link(fac, m.inputs['Factor'])
        for nm, v in (('A', a), ('B', b)):
            s = mix_sock(m, nm)
            if isinstance(v, tuple):
                s.default_value = v
            else:
                link(v, s)
        return mix_out(m)

    tb = tex(IMG_BASE, -1400, 400, uv0)
    ts = tex(IMG_SSS, -1400, 100, uv0)
    ti = tex(IMG_ILM, -1400, -250, uv0)
    sep = node('ShaderNodeSeparateColor', -1100, -250)
    link(ti.outputs['Color'], sep.inputs['Color'])

    # light -> value
    dif = node('ShaderNodeBsdfDiffuse', -1400, -650)
    s2r = node('ShaderNodeShaderToRGB', -1200, -650)
    link(dif.outputs[0], s2r.inputs[0])
    bw = node('ShaderNodeRGBToBW', -1000, -650)
    link(s2r.outputs['Color'], bw.inputs[0])

    # ilm.G shifts the threshold (0.5 = neutral)
    g = math('SUBTRACT', sep.outputs[1], 0.5, -850, -300)
    g = math('MULTIPLY', g, 2.0, -700, -300)
    val = math('ADD', bw.outputs[0], g, -550, -500)

    # vertex color AO (R channel)
    if colattr:
        vc = node('ShaderNodeVertexColor', -1100, -900)
        vc.layer_name = colattr
        sepv = node('ShaderNodeSeparateColor', -900, -900)
        link(vc.outputs['Color'], sepv.inputs['Color'])
        ao_amt = obj_attr('Vertex_AO', -900, -1050)
        # factor = 1 + (R - 1) * AO
        r1 = math('SUBTRACT', sepv.outputs[0], 1.0, -700, -900)
        r2 = math('MULTIPLY', r1, ao_amt, -550, -900)
        r3 = math('ADD', r2, 1.0, -400, -900)
        val = math('MULTIPLY', val, r3, -400, -600)

    umbral = obj_attr('Shadow_Threshold', -550, -750)
    suav = obj_attr('Shadow_Softness', -550, -850)
    hi = math('ADD', umbral, suav, -400, -800)
    mr = node('ShaderNodeMapRange', -250, -600)
    mr.clamp = True
    link(val, mr.inputs['Value'])
    link(umbral, mr.inputs['From Min'])
    link(hi, mr.inputs['From Max'])
    mask = mr.outputs['Result']

    shadow = mixc('MULTIPLY', 1.0, tb.outputs['Color'], ts.outputs['Color'], -800, 250)
    col = mixc('MIX', mask, shadow, tb.outputs['Color'], -50, 250)

    # specular highlight (ilm.B) in lit areas
    spec_m = math('GREATER_THAN', sep.outputs[2], 0.5, -550, -150)
    spec_m = math('MULTIPLY', spec_m, mask, -400, -150)
    spec_amt = obj_attr('Specular_Amount', -400, -250)
    spec_m = math('MULTIPLY', spec_m, spec_amt, -250, -150)
    col = mixc('SCREEN', spec_m, col, (1.0, 1.0, 1.0, 1.0), 150, 250)

    # inner lines (ilm alpha)
    col = mixc('MULTIPLY', 1.0, col, ti.outputs['Alpha'], 350, 250)

    # decal (UV2): only the black lines darken, grays change nothing
    if use_decal and IMG_DECAL and uv1:
        td = tex(IMG_DECAL, -1400, 750, uv1, extend=True)
        dmr = node('ShaderNodeMapRange', -1100, 750)
        dmr.clamp = True
        dmr.inputs['From Min'].default_value = 0.05
        dmr.inputs['From Max'].default_value = 0.2
        sepd = node('ShaderNodeSeparateColor', -1150, 900)
        link(td.outputs['Color'], sepd.inputs['Color'])
        link(sepd.outputs[0], dmr.inputs['Value'])
        col = mixc('MULTIPLY', 1.0, col, dmr.outputs['Result'], 550, 250)

    em = node('ShaderNodeEmission', 750, 250)
    link(col, em.inputs['Color'])
    out = node('ShaderNodeOutputMaterial', 950, 250)
    link(em.outputs[0], out.inputs['Surface'])
    return mat


def build_outline(name, uv0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    mat.use_backface_culling = True
    try:
        mat.use_backface_culling_shadow = True
    except Exception:
        pass
    nt = mat.node_tree
    nt.nodes.clear()
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = IMG_BASE
    t.location = (-500, 0)
    uvn = nt.nodes.new('ShaderNodeUVMap')
    uvn.uv_map = uv0
    uvn.location = (-700, 0)
    nt.links.new(uvn.outputs['UV'], t.inputs['Vector'])
    m = nt.nodes.new('ShaderNodeMix')
    m.data_type = 'RGBA'
    m.blend_type = 'MULTIPLY'
    m.location = (-250, 0)
    m.inputs['Factor'].default_value = 1.0
    nt.links.new(t.outputs['Color'], mix_sock(m, 'A'))
    mix_sock(m, 'B').default_value = (0.18, 0.15, 0.15, 1)
    em = nt.nodes.new('ShaderNodeEmission')
    em.location = (0, 0)
    nt.links.new(mix_out(m), em.inputs['Color'])
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    out.location = (200, 0)
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    return mat


def has_user_materials(ob):
    return any(sl.material and not sl.material.name.startswith("dummy_material")
               for sl in ob.material_slots)


for me_ob in meshes:
    if MATERIALS_MODE == 'NONE' or (MATERIALS_MODE == 'AUTO' and has_user_materials(me_ob)):
        log("Keeping existing materials on", me_ob.name)
        continue
    me = me_ob.data
    uvs = [l.name for l in me.uv_layers]
    uv0 = uvs[0] if uvs else ""
    uv1 = uvs[1] if len(uvs) > 1 else ""
    colattr = me.color_attributes[0].name if len(me.color_attributes) else ""
    mat_main = build_cel("Goku_Cel", uv0, uv1, colattr, True)
    mat_nodecal = build_cel("Goku_Cel_NoDecal", uv0, uv1, colattr, False)
    mat_line = build_outline("Goku_Outline", uv0)
    for i, slot in enumerate(me_ob.material_slots):
        old = slot.material.name if slot.material else ""
        is_main = old.startswith("dummy_material_0") or (i == 0 and not old.startswith("dummy_material_"))
        slot.material = mat_main if is_main else mat_nodecal
    me.materials.append(mat_line)
    n_slots = len(me.materials)

    # control properties (read by the shader)
    me_ob["Shadow_Threshold"] = 0.5
    me_ob["Shadow_Softness"] = 0.02
    me_ob["Vertex_AO"] = 1.0
    me_ob["Specular_Amount"] = 0.35
    for k, lo, hi_ in (("Shadow_Threshold", -1.0, 2.0), ("Shadow_Softness", 0.0, 0.5),
                       ("Vertex_AO", 0.0, 1.0), ("Specular_Amount", 0.0, 1.0)):
        try:
            me_ob.id_properties_ui(k).update(min=lo, max=hi_)
        except Exception:
            pass

    # vertex group for outline thickness (vertex color alpha)
    vg = me_ob.vertex_groups.get("Outline") or me_ob.vertex_groups.new(name="Outline")
    if colattr:
        ca = me.color_attributes[colattr]
        wts = [0.0] * len(me.vertices)
        if ca.domain == 'POINT':
            for i, d in enumerate(ca.data):
                wts[i] = d.color[3]
        else:
            for li, d in enumerate(ca.data):
                vi = me.loops[li].vertex_index
                wts[vi] = max(wts[vi], d.color[3])
        for i, w in enumerate(wts):
            vg.add([i], min(1.0, w * 2.0), 'REPLACE')
    else:
        vg.add(list(range(len(me.vertices))), 1.0, 'REPLACE')

    sol = me_ob.modifiers.get("Outline") or me_ob.modifiers.new("Outline", 'SOLIDIFY')
    sol.thickness = OUTLINE_THICKNESS * HS
    sol.offset = 1.0
    sol.use_flip_normals = True
    sol.use_rim = False
    sol.material_offset = n_slots - 1
    sol.material_offset_rim = n_slots - 1
    sol.vertex_group = "Outline"
    sol.thickness_vertex_group = 0.0
    sol.use_quality_normals = True

# ---------- scene: EEVEE, standard color, sun (only if cel shading was applied) ----------
built_cel = bool(bpy.data.materials.get("Goku_Cel"))
for eng in ([] if not built_cel else ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE')):
    try:
        scene.render.engine = eng
        break
    except Exception:
        pass
try:
    if not built_cel:
        raise RuntimeError
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
except Exception:
    pass
if built_cel and not any(o.type == 'LIGHT' for o in scene.objects):
    ld = bpy.data.lights.new("Cel_Sun", 'SUN')
    ld.energy = 3.0
    lo = bpy.data.objects.new("Cel_Sun", ld)
    scene.collection.objects.link(lo)
    lo.rotation_euler = (math.radians(50), 0, math.radians(-30))
for area in ([a for scr in bpy.data.screens for a in scr.areas] if built_cel else []):
    if area.type == 'VIEW_3D':
        for sp in area.spaces:
            if sp.type == 'VIEW_3D':
                sp.shading.use_scene_lights = True
                sp.shading.use_scene_world = True
                sp.shading.use_scene_lights_render = True

# hide widgets (collection AND objects hidden, so Append keeps them hidden)
wgt_coll.hide_viewport = True
wgt_coll.hide_render = True
wgt_coll.hide_select = True
for o in wgt_coll.objects:
    o.hide_viewport = True
    o.hide_render = True
    o.hide_select = True

# =====================================================================
#  7b. Automatic pole fix (avoids twisted legs/arms)
#      and check that the rest pose did not change
# =====================================================================
bpy.ops.object.mode_set(mode='POSE')


def twist_of(base):
    vl.update()
    pb = pbs[base]
    M, Rm = pb.matrix, pb.bone.matrix_local
    y = M.col[1].xyz.normalized()
    a = Rm.col[0].xyz
    a = (a - a.dot(y) * y).normalized()
    b = M.col[0].xyz
    b = (b - b.dot(y) * y).normalized()
    ang = a.angle(b, 0.0)
    if a.cross(b).dot(y) < 0:
        ang = -ang
    return ang


report = []


def chain_err(names):
    """total rotation difference (radians) between pose and rest for these bones"""
    vl.update()
    e = 0.0
    for n in names:
        pb = pbs[n]
        _a = pb.matrix.to_quaternion().rotation_difference(pb.bone.matrix_local.to_quaternion()).angle
        e += min(_a, 2 * math.pi - _a)
    return e


# switch mesh deformation off while searching (much faster)
_arm_mods = [m for o in meshes for m in o.modifiers if m.type == 'ARMATURE' and m.show_viewport]
for m in _arm_mods:
    m.show_viewport = False

for s, _ in SIDES:
    for base, last in (('MCH-IK-uparm_' + s, 'MCH-IK-lowarm_' + s), ('MCH-IK-thigh_' + s, 'MCH-IK-calf_' + s)):
        con = [c for c in pbs[last].constraints if c.type == 'IK'][0]
        chain = (base, last)
        # 1) coarse search over the whole circle
        best_a, best_e = con.pole_angle, chain_err(chain)
        for k in range(120):
            a = -math.pi + k * (2 * math.pi / 120)
            con.pole_angle = a
            e = chain_err(chain)
            if e < best_e:
                best_a, best_e = a, e
        # 2) refine
        step = math.radians(3)
        for it in range(30):
            improved = False
            for a in (best_a - step, best_a + step):
                con.pole_angle = a
                e = chain_err(chain)
                if e < best_e:
                    best_a, best_e, improved = a, e, True
            if not improved:
                step *= 0.5
            if step < 1e-6:
                break
        con.pole_angle = best_a
        report.append("Pole %s: %.3f deg (remaining error %.4f deg)" % (last, math.degrees(best_a), math.degrees(best_e)))

for m in _arm_mods:
    m.show_viewport = True

vl.update()
bad = []
for b in bones:
    if b.name not in weighted:
        continue
    pb = pbs[b.name]
    d_loc = (pb.matrix.translation - b.matrix_local.translation).length
    d_rot = pb.matrix.to_quaternion().rotation_difference(b.matrix_local.to_quaternion()).angle
    d_rot = min(d_rot, 2 * math.pi - d_rot)
    sc = pb.matrix.to_scale()
    d_sc = max(abs(v - 1.0) for v in sc)
    if d_loc > 0.0005 * HS or d_rot > math.radians(0.5) or d_sc > 0.01:
        bad.append((d_loc, b.name, math.degrees(d_rot), d_sc))
bad.sort(reverse=True)
report.append("Weighted bones that move at rest: %d" % len(bad))
for d_loc, n, d_rot, d_sc in bad[:40]:
    report.append("  %s  %.1f mm  %.1f deg  scale %.3f" % (n, d_loc * 1000, d_rot, d_sc))
rep_txt = bpy.data.texts.get("GokuRig_report") or bpy.data.texts.new("GokuRig_report")
rep_txt.clear()
rep_txt.write("\n".join(report))
for line in report:
    log(line)

# =====================================================================
#  8. UI panel (N > Goku Rig)
# =====================================================================
UI_CODE = r'''
import bpy
RIG_ID = "goku_dbfz_rig"
SLIDERS = ["brow_L", "brow_R", "eye_L", "eye_R", "jaw", "mouth_L", "mouth_R",
           "lip_upper", "pucker", "lip_lower"]
# (x, y) values as a fraction of the travel. x+ = towards the character's left
PRESETS = {
    "neutral": ("Neutral", {}),
    "happy": ("Happy", {"mouth_L": (0.3, 0.8), "mouth_R": (-0.3, 0.8), "brow_L": (0, 0.3), "brow_R": (0, 0.3),
                        "eye_L": (0, -0.15), "eye_R": (0, -0.15), "jaw": (0, -0.2)}),
    "angry": ("Angry", {"brow_L": (-0.9, -0.3), "brow_R": (0.9, -0.3), "eye_L": (0, -0.25), "eye_R": (0, -0.25),
                            "mouth_L": (0.2, -0.5), "mouth_R": (-0.2, -0.5), "lip_upper": (0, 0.3)}),
    "shout": ("Shout (Kamehameha)", {"brow_L": (-1, -0.4), "brow_R": (1, -0.4), "eye_L": (0, 0.3), "eye_R": (0, 0.3),
                                     "jaw": (0, -1), "mouth_L": (0.6, -0.2), "mouth_R": (-0.6, -0.2),
                                     "lip_upper": (0, 0.8), "lip_lower": (0, -0.8)}),
    "surprised": ("Surprised", {"brow_L": (0, 1), "brow_R": (0, 1), "eye_L": (0, 1), "eye_R": (0, 1),
                              "jaw": (0, -0.6), "pucker": (0, 0.4)}),
    "sad": ("Sad", {"brow_L": (0.9, 0.2), "brow_R": (-0.9, 0.2), "eye_L": (0, -0.35), "eye_R": (0, -0.35),
                          "mouth_L": (0, -0.7), "mouth_R": (0, -0.7), "lip_lower": (0, 0.3)}),
    "focused": ("Focused", {"brow_L": (-0.6, -0.2), "brow_R": (0.6, -0.2), "eye_L": (0, -0.3), "eye_R": (0, -0.3),
                              "mouth_L": (0, -0.2), "mouth_R": (0, -0.2)}),
    "smirk": ("Smirk", {"mouth_L": (0.3, 0.9), "mouth_R": (0, 0.1), "brow_L": (0, 0.2),
                                          "brow_R": (-0.4, -0.1), "eye_L": (0, -0.2), "eye_R": (0, -0.3)}),
    "eyes_closed": ("Eyes closed", {"eye_L": (0, -1), "eye_R": (0, -1)}),
    "wink": ("Wink", {"eye_L": (0, -1), "mouth_L": (0.2, 0.6)}),
}


def get_rig(ctx):
    o = ctx.active_object
    if o and o.type == 'ARMATURE' and o.data.get("rig_id") == RIG_ID:
        return o
    return None


class GOKU_OT_face_preset(bpy.types.Operator):
    bl_idname = "goku.face_preset"
    bl_label = "Expression"
    bl_options = {'REGISTER', 'UNDO'}
    preset: bpy.props.StringProperty()

    def execute(self, ctx):
        arm = get_rig(ctx)
        if not arm:
            return {'CANCELLED'}
        T = arm.data["face_T"]
        vals = PRESETS[self.preset][1]
        auto = ctx.scene.tool_settings.use_keyframe_insert_auto
        for s in SLIDERS:
            pb = arm.pose.bones.get("CTL-face_" + s)
            if not pb:
                continue
            x, y = vals.get(s, (0, 0))
            pb.location = (x * T, y * T, 0)
            if auto:
                pb.keyframe_insert("location")
        return {'FINISHED'}


class GOKU_OT_key_face(bpy.types.Operator):
    bl_idname = "goku.key_face"
    bl_label = "Key all face sliders"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, ctx):
        arm = get_rig(ctx)
        if not arm:
            return {'CANCELLED'}
        for s in SLIDERS:
            pb = arm.pose.bones.get("CTL-face_" + s)
            if pb:
                pb.keyframe_insert("location")
        return {'FINISHED'}


class GOKU_OT_reset_pose(bpy.types.Operator):
    bl_idname = "goku.reset_pose"
    bl_label = "Reset to T-pose"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, ctx):
        arm = get_rig(ctx)
        if not arm:
            return {'CANCELLED'}
        for pb in arm.pose.bones:
            pb.location = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.rotation_euler = (0, 0, 0)
            pb.scale = (1, 1, 1)
        return {'FINISHED'}


class GOKU_PT_rig(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "ASW Rig"
    bl_label = "ASW Rig"

    @classmethod
    def poll(cls, ctx):
        return get_rig(ctx) is not None

    def draw(self, ctx):
        arm = get_rig(ctx)
        L = self.layout
        root = arm.pose.bones.get("CTL-root")
        L.label(text="Rig version: " + str(arm.data.get("rig_version", "old")), icon='INFO')
        box = L.box()
        box.label(text="IK / FK  (0 = FK, 1 = IK)", icon='CON_KINEMATIC')
        for p, t in (("IK_arm_L", "Arm L"), ("IK_arm_R", "Arm R"),
                     ("IK_leg_L", "Leg L"), ("IK_leg_R", "Leg R")):
            if root and p in root:
                box.prop(root, '["%s"]' % p, text=t, slider=True)
        box = L.box()
        box.label(text="Expressions", icon='MONKEY')
        grid = box.grid_flow(columns=2, align=True)
        for k, (lab, _) in PRESETS.items():
            grid.operator("goku.face_preset", text=lab).preset = k
        box.operator("goku.key_face", icon='KEY_HLT')
        box = L.box()
        box.label(text="Control layers", icon='GROUP_BONE')
        col = box.column(align=True)
        for c in arm.data.collections:
            col.prop(c, "is_visible", text=c.name, toggle=True)
        L.operator("goku.reset_pose", icon='ARMATURE_DATA')


CLASSES = (GOKU_OT_face_preset, GOKU_OT_key_face, GOKU_OT_reset_pose, GOKU_PT_rig)


def register():
    for c in CLASSES:
        try:
            bpy.utils.unregister_class(getattr(bpy.types, c.__name__))
        except Exception:
            pass
        bpy.utils.register_class(c)


register()
'''

txt = bpy.data.texts.get("goku_rig_ui.py") or bpy.data.texts.new("goku_rig_ui.py")
txt.clear()
txt.write(UI_CODE)
txt.use_module = True
exec(compile(UI_CODE, "goku_rig_ui.py", "exec"), {"__name__": "goku_rig_ui"})

bpy.ops.object.mode_set(mode='POSE')
bpy.ops.pose.select_all(action='DESELECT')
log("Done! Press N in the 3D viewport > 'ASW Rig' tab.")
