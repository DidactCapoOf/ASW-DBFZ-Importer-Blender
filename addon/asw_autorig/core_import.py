# =====================================================================
#  ASW AUTO RIG - ONE-CLICK CHARACTER IMPORT
#  Works on a character folder that was ALREADY exported from the game
#  (umodel / FModel output: .gltf/.glb/.fbx + textures):
#   1. imports every model file and joins them on ONE armature
#   2. applies the Arc System Works FighterZ shader (bundled .blend) with
#      the character's base / Sss / ilm / detail-decal textures + outline
#   3. builds the animation rig (core_rig.py)
#   4. puts everything in one collection, ready to Append (core_prepare.py)
#
#  Globals passed in:
#   OPT_FOLDER, OPT_COLOR, OPT_SHADER ('ASW' | 'NONE'), OPT_RIG, OPT_PREPARE,
#   OPT_OUTLINE, OPT_STANDARD, OPT_ARMS_IK, OPT_LEGS_IK,
#   OPT_RUN (runs another core file), OPT_SHADER_BLEND (path of the shader .blend)
# =====================================================================
import bpy
import os

OPT_OUTLINE = globals().get('OPT_OUTLINE', True)
OPT_STANDARD = globals().get('OPT_STANDARD', True)
OPT_COLOR = globals().get('OPT_COLOR', '')
REPORT = globals().setdefault('REPORT', [])


def log(*a):
    msg = " ".join(str(x) for x in a)
    REPORT.append(msg)
    print("[ASW Import]", msg)


log("ASW importer 1.0.0")
FOLDER = os.path.normpath(OPT_FOLDER)
if not os.path.isdir(FOLDER):
    raise RuntimeError("Folder not found: " + FOLDER)
CHAR = os.path.basename(FOLDER.rstrip("\\/")) or "Character"

MODEL_EXT = ('.gltf', '.glb', '.fbx')
IMG_EXT = ('.png', '.tga', '.dds', '.jpg', '.jpeg')
SKIP_WORDS = ('anim', 'pose', 'camera', 'effect', '_fx', 'shadow')

models, images = [], []
for root, dirs, files in os.walk(FOLDER):
    for f in files:
        low = f.lower()
        full = os.path.join(root, f)
        if low.endswith(MODEL_EXT) and not any(w in low for w in SKIP_WORDS):
            models.append(full)
        elif low.endswith(IMG_EXT):
            images.append(full)
if not models:
    raise RuntimeError("No .gltf / .glb / .fbx model found in " + FOLDER)
models.sort(key=lambda p: (0 if 'body' in os.path.basename(p).lower() else 1, p))
log("Models:", ", ".join(os.path.basename(m) for m in models))


# ---------------------------------------------------------------- textures
def pick(suffix, prefer_color=False):
    cands = []
    for p in images:
        stem = os.path.splitext(os.path.basename(p))[0].lower()
        if not stem.endswith(suffix):
            continue
        score = 0
        if p.lower().endswith('.png'):
            score -= 10
        parts = [x.lower() for x in p.replace('\\', '/').split('/')]
        if prefer_color and OPT_COLOR and OPT_COLOR.lower() in parts:
            score -= 100
        cands.append((score, p))
    cands.sort()
    return cands[0][1] if cands else ""


LIB = os.path.dirname(FOLDER)


def resolve_ue(ue_path):
    """'/RED/Content/Chara/GKS/.../GKS_detail.GKS_detail' -> real file in the exported library"""
    p = ue_path.split("'")[1] if "'" in ue_path else ue_path
    p = p.split(".")[0]
    parts = [x for x in p.replace("\\", "/").split("/") if x]
    if "Chara" in parts:
        parts = parts[parts.index("Chara") + 1:]
    base = os.path.join(LIB, *parts)
    for ext in ('.png', '.tga', '.dds', '.jpg'):
        if os.path.isfile(base + ext):
            return base + ext
    return ""


def read_props(folder=None):
    """texture parameters of the game's material instances: {material: {param: file}}.
    Each parameter is a { ParameterName / ParameterValue } block; exporters write the
    two lines in either order, so they are paired per block."""
    out = {}
    for r, ds, fs in os.walk(folder or FOLDER):
        in_color = os.path.basename(r)
        if in_color.lower().startswith('color') and OPT_COLOR and in_color.lower() != OPT_COLOR.lower():
            continue
        for f in fs:
            if not f.endswith('.props.txt'):
                continue
            mat = f[:-len('.props.txt')]
            txt = open(os.path.join(r, f), encoding='utf-8', errors='ignore').read()
            name = value = None
            for line in txt.splitlines():
                line = line.strip()
                if line.startswith('ParameterName ='):
                    name = line.split('=', 1)[1].strip()
                elif line.startswith('ParameterValue =') and "Texture" in line:
                    value = line.split('=', 1)[1].strip()
                elif line.startswith('}') or line.startswith('TextureParameterValues') \
                        or line.startswith('ScalarParameterValues') or line.startswith('VectorParameterValues'):
                    name = value = None          # a parameter block ended
                if name and value:
                    path = resolve_ue(value)
                    if path:
                        out.setdefault(mat, {})[name.lower()] = path
                    name = value = None
    return out


PROPS = read_props()


def prop_tex(*keys):
    """first match, but a texture named after this character (GBR_base) beats a
    secondary one in the same folder (GLR_base = Rose hair copy)."""
    found = []
    for mat, params in PROPS.items():
        for k in keys:
            if k in params:
                stem = os.path.basename(params[k]).lower()
                own = stem.startswith(CHAR.lower() + "_")
                found.append((0 if own else 1, 0 if mat.lower() == "mi_basebody" else 1, params[k]))
    found.sort()
    return found[0][2] if found else ""


def decal_from_props():
    for mat, params in PROPS.items():
        if 'decal' in mat.lower():
            for k, v in params.items():
                return v
    return ""


TEX = {'base': prop_tex('basemap', 'base') or pick('_base', True),
       'sss': prop_tex('sssmap', 'sss') or pick('_sss', True),
       'ilm': prop_tex('ilmmap', 'ilm') or pick('_ilm'),
       'detail': prop_tex('detailmap', 'detail') or pick('_detail'),
       'decal': decal_from_props() or pick('_decal')}


def _texture_donor():
    """Some variants (e.g. MTF, Roshi's second model) ship no textures and point at another
    character's files. Use the folder their props point to, else a sibling with the same
    two first letters that has textures."""
    for params in PROPS.values():
        for v in params.values():
            rel = os.path.relpath(v, LIB).replace("\\", "/").split("/")
            if rel and rel[0].upper() != CHAR.upper() and os.path.isdir(os.path.join(LIB, rel[0])):
                return rel[0]
    for d in sorted(os.listdir(LIB)):
        if d.upper() != CHAR.upper() and d[:2].upper() == CHAR[:2].upper() and os.path.isdir(os.path.join(LIB, d)):
            for r, ds, fs in os.walk(os.path.join(LIB, d)):
                if any(f.lower().endswith(('_ilm.dds', '_ilm.png', '_ilm.tga')) for f in fs):
                    return d
    return None


if not TEX['base'] or not TEX['ilm']:
    donor = _texture_donor()
    if donor:
        dfolder = os.path.join(LIB, donor)
        own_images = images
        images = []
        for r, ds, fs in os.walk(dfolder):
            for f in fs:
                if f.lower().endswith(IMG_EXT):
                    images.append(os.path.join(r, f))
        _own_char = CHAR
        PROPS = read_props(dfolder)
        CHAR = donor
        DTEX = {'base': prop_tex('basemap', 'base') or pick('_base', True),
                'sss': prop_tex('sssmap', 'sss') or pick('_sss', True),
                'ilm': prop_tex('ilmmap', 'ilm') or pick('_ilm'),
                'detail': prop_tex('detailmap', 'detail') or pick('_detail'),
                'decal': decal_from_props() or pick('_decal')}
        CHAR = _own_char
        for k, v in DTEX.items():
            if not TEX[k]:
                TEX[k] = v
        images = own_images
        log("No own textures: using the textures of", donor)
log("Textures:", ", ".join("%s=%s" % (k, os.path.basename(v) or "-") for k, v in TEX.items()))

# ---------------------------------------------------------------- import
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
before = set(bpy.data.objects)
before_colls = set(bpy.data.collections)
for m in models:
    low = m.lower()
    try:
        if low.endswith(('.gltf', '.glb')):
            bpy.ops.import_scene.gltf(filepath=m)
        else:
            bpy.ops.import_scene.fbx(filepath=m, ignore_leaf_bones=True)
    except Exception as e:
        log("Could not import", os.path.basename(m), e)
new = [o for o in bpy.data.objects if o not in before]
arms = [o for o in new if o.type == 'ARMATURE']
if not arms:
    raise RuntimeError("The imported model has no skeleton.")
supported = [a for a in arms if 'G_root' in a.data.bones]
main = max(supported or arms, key=lambda a: len(a.data.bones))
main.name = CHAR + "_Armature"
main.data.name = CHAR + "_Armature"

meshes = []
for o in new:
    if o.type != 'MESH':
        continue
    if not any(md.type == 'ARMATURE' for md in o.modifiers):
        # importer helpers (bone shape spheres etc.)
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
        continue
    for md in o.modifiers:
        if md.type == 'ARMATURE':
            md.object = main
    if o.parent in arms and o.parent != main:
        mw = o.matrix_world.copy()
        o.parent = main
        o.matrix_world = mw
    meshes.append(o)
for a in arms:
    if a != main:
        bpy.data.objects.remove(a)
for i, o in enumerate(meshes):
    o.name = CHAR + ("_Body" if i == 0 else "_Mesh%d" % i)
for c in list(bpy.data.collections):
    if c not in before_colls and c.name.startswith("glTF_not_exported") and not c.objects:
        bpy.data.collections.remove(c)
log("Skeleton:", main.name, "with", len(main.data.bones), "bones;", len(meshes), "mesh(es)")


# ---------------------------------------------------------------- what each material slot is
# Every DBFZ character has a different bone set and different extra pieces, so the parts are
# told apart by their shape relative to the main body, not by fixed slot numbers:
#   decal  - a skin lying exactly on the body surface (markings, lines)
#   alt    - a low-poly second copy of the whole body just off the surface (it hides the real one)
#   fx     - a shell much bigger than the body (auras, energy effects)
#   (everything else - hair, armour, props - stays as normal body)
from mathutils.bvhtree import BVHTree
import statistics
_GEO = {}


def slot_geometry(me):
    key = me.name
    if key in _GEO:
        return _GEO[key]
    counts = {}
    for p in me.polygons:
        counts[p.material_index] = counts.get(p.material_index, 0) + 1
    res = {"main": None, "slots": {}}
    if not counts or len(me.polygons) < 100:
        _GEO[key] = res
        return res
    main_i = max(counts, key=counts.get)
    res["main"] = main_i
    verts = [v.co.copy() for v in me.vertices]
    bvh = BVHTree.FromPolygons(verts, [tuple(p.vertices) for p in me.polygons if p.material_index == main_i])

    def bbox(ids):
        xs = [verts[i] for i in ids]
        lo = [min(v[k] for v in xs) for k in range(3)]
        hi = [max(v[k] for v in xs) for k in range(3)]
        return lo, hi
    main_ids = sorted({vi for p in me.polygons if p.material_index == main_i for vi in p.vertices})
    mlo, mhi = bbox(main_ids)
    height = max(mhi[2] - mlo[2], 1e-6)
    mvol = max((mhi[0] - mlo[0]) * (mhi[1] - mlo[1]) * (mhi[2] - mlo[2]), 1e-9)
    for m, c in counts.items():
        if m == main_i:
            continue
        ids = sorted({vi for p in me.polygons if p.material_index == m for vi in p.vertices})
        lo, hi = bbox(ids)
        sample = ids[::max(1, len(ids) // 400)]
        ds = [bvh.find_nearest(verts[i])[3] / height for i in sample]
        res["slots"][m] = {
            "faces": c,
            "span": (hi[2] - lo[2]) / height,
            "med": statistics.median(ds),
            "near": sum(d < 0.01 for d in ds) / len(ds),
            "vol": (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2]) / mvol,
        }
    res["main_faces"] = counts[main_i]
    _GEO[key] = res
    return res


def geo_kind(me, m):
    g = slot_geometry(me)
    st = g["slots"].get(m)
    if not st or st["faces"] <= 12:
        return ""
    if st["vol"] > 2.5 and st["near"] < 0.3:
        return "fx"
    if (st["med"] < 0.0001 and st["near"] > 0.9 and st["span"] > 0.7
            and st["faces"] < 0.3 * g["main_faces"]):
        return "alt"          # exact copy of part of the body (same vertices) -> would z-fight
    if st["med"] < 0.0009 and st["near"] > 0.7:
        return "decal"
    if (st["span"] > 0.7 and 0.0009 <= st["med"] < 0.008 and st["near"] >= 0.75
            and st["faces"] < 0.25 * g["main_faces"]):
        return "alt"
    return ""


# ---------------------------------------------------------------- shader
def load_img(path, colorspace):
    if not path:
        return None
    img = bpy.data.images.load(path, check_existing=True)
    # game textures pack masks in alpha: keep colour and alpha independent, otherwise
    # texels with alpha 0 lose their colour and render black (Caulifla/Kale detail maps)
    try:
        img.alpha_mode = 'CHANNEL_PACKED'
    except Exception:
        pass
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    return img


def append_from_shader_blend(names_mats, names_objs):
    path = OPT_SHADER_BLEND
    if not os.path.isfile(path):
        raise RuntimeError("Shader file missing: " + path)
    want_m = [n for n in names_mats if n not in bpy.data.materials]
    want_o = [n for n in names_objs if n not in bpy.data.objects]
    if want_m or want_o:
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.materials = [n for n in want_m if n in src.materials]
            dst.objects = [n for n in want_o if n in src.objects]


DECAL_TEMPLATE = "Decal/Damage"
TEMPLATE = "- FighterZ - Arc System Works"
OUTLINE = "Outline - FighterZ"
SUN = "Sun [[ DO NOT DELETE ]]"

if OPT_SHADER == 'ASW':
    append_from_shader_blend([TEMPLATE, OUTLINE, DECAL_TEMPLATE], [SUN])
    sun = bpy.data.objects.get(SUN)
    if sun and not sun.users_collection:
        bpy.context.scene.collection.objects.link(sun)
    tmpl = bpy.data.materials[TEMPLATE]
    mat = tmpl.copy()
    mat.name = "%s_ASW%s" % (CHAR, ("_" + OPT_COLOR) if OPT_COLOR else "")
    nt = mat.node_tree
    group = next(n for n in nt.nodes if n.type == 'GROUP' and n.node_tree and
                 n.node_tree.name.startswith("Arc System Works - FighterZ"))

    def tex_node_for(socket_name):
        for l in nt.links:
            if l.to_node == group and l.to_socket.name == socket_name and l.from_node.type == 'TEX_IMAGE':
                return l.from_node
        return None

    for sock, key, cs in (("Base", 'base', 'sRGB'), ("SSS", 'sss', 'sRGB'),
                          ("ILM Linear", 'ilm', 'Non-Color'), ("Detail", 'detail', 'sRGB')):
        node = tex_node_for(sock)
        if node is None:
            continue
        img = load_img(TEX[key], cs)
        if img is None:
            # no texture: unplug it so the shader's neutral default is used
            for l in list(nt.links):
                if l.from_node == node:
                    nt.links.remove(l)
            log("No %s texture - using the shader default" % key)
        node.image = img
    uv2 = None
    if meshes and len(meshes[0].data.uv_layers) > 1:
        uv2 = meshes[0].data.uv_layers[1].name
    for n in nt.nodes:
        if n.type == 'UVMAP' and uv2:
            n.uv_map = uv2

    # decal pieces (kanji, face strokes...): thin sheets lying on the body. In the game they are
    # see-through except for their black strokes -> the shader's transparent "Decal/Damage" material.
    # They are the slots whose 2nd UV map is fully unwrapped (the body only uses it on a few faces).
    decal_mat = None
    if TEX['decal'] and DECAL_TEMPLATE in bpy.data.materials:
        decal_mat = bpy.data.materials[DECAL_TEMPLATE].copy()
        decal_mat.name = CHAR + "_Decal"
        dn = decal_mat.node_tree
        tex = next((n for n in dn.nodes if n.type == 'TEX_IMAGE'), None)
        if tex:
            tex.image = load_img(TEX['decal'], 'Non-Color')   # decal pieces read their 1st UV map
            # DBFZ decal maps paint the damage marks in red; outside of a hit they must not
            # show, so red texels are turned back into the neutral grey before the overlay.
            link = next((l for l in dn.links if l.from_node == tex and l.from_socket.name == 'Color'), None)
            if link:
                dst = link.to_socket
                dn.links.remove(link)
                sep = dn.nodes.new('ShaderNodeSeparateColor')
                sep.location = (tex.location.x + 260, tex.location.y + 160)
                sub = dn.nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'
                sub.location = (sep.location.x + 180, sep.location.y)
                mul = dn.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.use_clamp = True
                mul.inputs[1].default_value = 6.0
                mul.location = (sub.location.x + 160, sub.location.y)
                mix = dn.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'
                mix.inputs['B'].default_value = (0.5, 0.5, 0.5, 1.0)
                mix.location = (mul.location.x + 180, mul.location.y - 60)
                dn.links.new(tex.outputs['Color'], sep.inputs['Color'])
                dn.links.new(sep.outputs[0], sub.inputs[0])
                dn.links.new(sep.outputs[1], sub.inputs[1])
                dn.links.new(sub.outputs[0], mul.inputs[0])
                dn.links.new(mul.outputs[0], mix.inputs['Factor'])
                dn.links.new(tex.outputs['Color'], mix.inputs['A'])
                dn.links.new(mix.outputs['Result'], dst)

    def decal_slots(me):
        if len(me.uv_layers) < 2:
            return {m for m in range(len(me.materials)) if geo_kind(me, m) == "decal"}
        uv1 = me.uv_layers[1].data
        good, cnt = {}, {}
        for p in me.polygons:
            pts = [uv1[li].uv for li in p.loop_indices]
            area = 0.0
            for k in range(1, len(pts) - 1):
                ax, ay = pts[k][0] - pts[0][0], pts[k][1] - pts[0][1]
                bx, by = pts[k + 1][0] - pts[0][0], pts[k + 1][1] - pts[0][1]
                area += abs(ax * by - ay * bx) / 2
            inside = all(-0.001 <= c <= 1.001 for pt in pts for c in pt)
            m = p.material_index
            cnt[m] = cnt.get(m, 0) + 1
            good[m] = good.get(m, 0) + (1 if area > 1e-8 and inside else 0)
        uv_rule = {m for m in cnt if cnt[m] > 12 and good[m] / cnt[m] > 0.9}
        return uv_rule | {m for m in cnt if geo_kind(me, m) == "decal"}

    outline = bpy.data.materials[OUTLINE]
    for o in meshes:
        me = o.data
        if len(me.materials) == 0:
            me.materials.append(mat)
        dslots = decal_slots(me) if decal_mat else set()
        for i in range(len(me.materials)):
            me.materials[i] = decal_mat if (i in dslots and decal_mat) else mat
        if dslots:
            log("Decal pieces: material slot(s)", sorted(dslots))
        if OPT_OUTLINE:
            me.materials.append(outline)
            vg = o.vertex_groups.get("Outline") or o.vertex_groups.new(name="Outline")
            ca = me.color_attributes[0] if len(me.color_attributes) else None
            if ca:
                w = [0.0] * len(me.vertices)
                if ca.domain == 'POINT':
                    for i, d in enumerate(ca.data):
                        w[i] = d.color[3]
                else:
                    for li, d in enumerate(ca.data):
                        vi = me.loops[li].vertex_index
                        w[vi] = max(w[vi], d.color[3])
                for p in me.polygons:
                    if p.material_index in dslots:
                        for vi in p.vertices:
                            w[vi] = 0.0
                for i, x in enumerate(w):
                    vg.add([i], min(1.0, x * 2.0), 'REPLACE')
            else:
                vg.add(list(range(len(me.vertices))), 1.0, 'REPLACE')
            sol = o.modifiers.new("Outline", 'SOLIDIFY')
            sol.thickness = 0.0022
            sol.offset = 1.0
            sol.use_flip_normals = True
            sol.use_rim = False
            sol.material_offset = len(me.materials) - 1
            sol.material_offset_rim = len(me.materials) - 1
            sol.vertex_group = "Outline"
            sol.thickness_vertex_group = 0.0
    log("Shader: Arc System Works FighterZ", "+ outline" if OPT_OUTLINE else "")

    if OPT_STANDARD:
        vs = bpy.context.scene.view_settings
        vs.view_transform = 'Standard'
        try:
            vs.look = 'None'
        except Exception:
            pass
    for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            bpy.context.scene.render.engine = eng
            break
        except Exception:
            pass

# ---------------------------------------------------------------- alternate body layer
# Some characters carry a second full body (e.g. a damaged / no-clothes version) in its own
# material slot. It lies over the normal body and hides it, so it is split into its own
# hidden object: "<CHAR>_AltBody" (show it from the outliner if you ever need it).
import bmesh


def _split_off(o, slots, suffix, what):
    dup = o.copy()
    dup.data = o.data.copy()
    dup.name = CHAR + suffix
    for c in o.users_collection:
        c.objects.link(dup)
    for ob, keep in ((o, False), (dup, True)):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        kill = [f for f in bm.faces if (f.material_index in slots) != keep]
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        bm.to_mesh(ob.data)
        bm.free()
    for md in dup.modifiers:
        if md.type == 'SOLIDIFY':
            md.show_viewport = md.show_render = False
    dup.hide_set(True)
    dup.hide_render = True
    log("%s (slot %s) moved to hidden object %s" % (what, sorted(slots), dup.name))


def split_alt_layers(o):
    me = o.data
    if len(me.polygons) < 100:
        return
    kinds = {m: geo_kind(me, m) for m in range(len(me.materials))}
    alt = [m for m, k in kinds.items() if k == "alt"]
    fx = [m for m, k in kinds.items() if k == "fx"]
    if alt:
        _split_off(o, set(alt), "_AltBody", "Alternate body layer")
    # a decal skin covering the whole body is the damage layer (torn clothes, bruises):
    # in the game it only shows after hits, so it goes to a hidden object
    dmg = []
    for m in range(len(o.data.materials)):
        st = slot_geometry(me)["slots"].get(m)
        mat_m = o.data.materials[m]
        if st and st["faces"] > 12 and st["span"] > 0.6 and mat_m and mat_m.name == CHAR + "_Decal":
            dmg.append(m)
    if dmg:
        _split_off(o, set(dmg), "_Damage", "Damage decal layer")
    if fx:
        _split_off(o, set(fx), "_Effects", "Effect shell (aura)")


for o in list(meshes):
    split_alt_layers(o)

# ---------------------------------------------------------------- hair under a helmet
# Costumes with a helmet (e.g. Great Saiyaman, GSN) still carry the normal hair; in the game it
# is hidden while the helmet is on. A Mask modifier hides the hair; switch it off to show it.
def hide_hair_under_helmet(o):
    bones = [b.name.lower() for b in main.data.bones]
    if not any(('helmet' in b or '_hat' in b) for b in bones):
        return
    hair_groups = {vg.index for vg in o.vertex_groups if 'hair' in vg.name.lower()}
    if not hair_groups:
        return
    vg = o.vertex_groups.get("HAIR_UNDER_HELMET") or o.vertex_groups.new(name="HAIR_UNDER_HELMET")
    ids = []
    for v in o.data.vertices:
        w = sum(g.weight for g in v.groups if g.group in hair_groups)
        if w > 0.5:
            ids.append(v.index)
    if not ids:
        return
    vg.add(ids, 1.0, 'REPLACE')
    md = o.modifiers.new("Hide hair (helmet on)", 'MASK')
    md.vertex_group = vg.name
    md.invert_vertex_group = True
    try:
        o.modifiers.move(o.modifiers.find(md.name), 0)
    except Exception:
        pass
    log("Hair under the helmet hidden (%d vertices); turn off the 'Hide hair' modifier to show it" % len(ids))


for o in list(meshes):
    if o.type == 'MESH' and not o.hide_get():
        hide_hair_under_helmet(o)

# ---------------------------------------------------------------- tiny junk objects
for o in meshes:
    if len(o.data.polygons) <= 12:
        o.hide_set(True)
        o.hide_render = True

# ---------------------------------------------------------------- rig
for o in bpy.context.view_layer.objects:
    o.select_set(False)
main.select_set(True)
bpy.context.view_layer.objects.active = main

if OPT_RIG:
    if 'G_root' not in main.data.bones:
        raise RuntimeError("Imported, but this skeleton is not supported by the auto rig yet.")
    OPT_RUN("core_rig.py", {'OPT_MATERIALS': 'NONE',
                            'OPT_ARMS_IK': OPT_ARMS_IK, 'OPT_LEGS_IK': OPT_LEGS_IK})
    log("Rig built")
    if OPT_PREPARE:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        main.select_set(True)
        bpy.context.view_layer.objects.active = main
        ns = OPT_RUN("core_prepare.py", {'OPT_ROOT_NAME': CHAR + "_Character"})
        sun = bpy.data.objects.get(SUN)
        root = bpy.data.collections.get(CHAR + "_Character")
        if sun and root and sun.name not in root.objects:
            root.objects.link(sun)      # the shader reads the sun: keep it with the character
        log("Collection:", CHAR + "_Character")

RESULT = {"character": CHAR, "armature": main.name}
log("Done:", CHAR)
