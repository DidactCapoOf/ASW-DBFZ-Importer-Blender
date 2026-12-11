# =====================================================================
#  GOKU RIG - PREPARE FOR SAVE / APPEND
#  Puts the whole character in ONE collection ("Goku_DBFZ") with the
#  control shapes hidden inside a sub-collection, so that appending it
#  into another .blend brings a clean character.
#
#  Select Goku's armature and press Run Script (▶). Then save the file.
#  In the other file: File > Append > this .blend > Collection > Goku_DBFZ
# =====================================================================
import bpy

ROOT_NAME = globals().get("OPT_ROOT_NAME") or "Goku_DBFZ"
WGT_NAME = ROOT_NAME + "_Widgets"
RIG_ID = "goku_dbfz_rig"

scene = bpy.context.scene


def find_rig():
    o = bpy.context.active_object
    if o and o.type == 'MESH' and o.parent and o.parent.type == 'ARMATURE':
        o = o.parent
    if o and o.type == 'ARMATURE':
        return o
    for ob in scene.objects:
        if ob.type == 'ARMATURE' and ob.data.get("rig_id") == RIG_ID:
            return ob
    return None


arm = find_rig()
if arm is None:
    raise RuntimeError("Select Goku's armature first.")

if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')

# ---------- what belongs to the character ----------
meshes = [o for o in bpy.data.objects if o.type == 'MESH' and any(
    m.type == 'ARMATURE' and m.object == arm for m in o.modifiers)]
children = [o for o in bpy.data.objects if o.parent == arm and o not in meshes]   # labels, etc.

# bones hidden in the mechanism layer don't need a shape (avoids dragging the
# importer's Icosphere shapes along)
mch = arm.data.collections.get("Mechanism (hidden)")
if mch:
    for b in mch.bones:
        pb = arm.pose.bones.get(b.name)
        if pb:
            pb.custom_shape = None
widgets = {pb.custom_shape for pb in arm.pose.bones if pb.custom_shape}

# ---------- collections ----------
root = bpy.data.collections.get(ROOT_NAME) or bpy.data.collections.new(ROOT_NAME)
if root.name not in scene.collection.children:
    scene.collection.children.link(root)
wcol = bpy.data.collections.get(WGT_NAME) or bpy.data.collections.new(WGT_NAME)
if wcol.name not in root.children:
    root.children.link(wcol)
for parent in [scene.collection] + list(bpy.data.collections):
    if parent != root and wcol.name in parent.children:
        parent.children.unlink(wcol)


def move(ob, coll):
    for c in list(ob.users_collection):
        if c != coll:
            c.objects.unlink(ob)
    if ob.name not in coll.objects:
        coll.objects.link(ob)


for ob in [arm] + meshes + children:
    move(ob, root)

for w in widgets:
    move(w, wcol)
    w.hide_viewport = True      # hidden even if someone appends single objects
    w.hide_render = True
    w.hide_select = True
    w.display_type = 'WIRE'

# the widget collection is hidden at collection level (this is what Append keeps)
wcol.hide_viewport = True
wcol.hide_render = True
wcol.hide_select = True

# labels are only for the viewport
for o in children:
    o.hide_render = True
    o.hide_select = True

# ---------- remove leftovers ----------
for o in list(bpy.data.objects):
    if o.type == 'MESH' and (o.name.startswith("WGT-") or o.name.startswith("Icosphere")) and o not in widgets:
        bpy.data.objects.remove(o)
for name in ("WGT_GokuRig", "GokuRig_Labels", "GokuRig_Etiquetas", "glTF_not_exported"):
    c = bpy.data.collections.get(name)
    if c and not c.objects and not c.children:
        bpy.data.collections.remove(c)

# keep the rig UI panel registered when the file opens
t = bpy.data.texts.get("goku_rig_ui.py")
if t:
    t.use_module = True

for o in bpy.context.view_layer.objects:
    o.select_set(False)
arm.select_set(True)
bpy.context.view_layer.objects.active = arm
print("[GokuRig] Ready: everything is in collection '%s'. Save the file, then Append that collection." % ROOT_NAME)
