bl_info = {
    "name": "ASW Auto Rig",
    "author": "diegolit9 + Claude",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar (N) > ASW Rig  |  ASW Character Importer app",
    "description": "Character importer app + one-click rig for Arc System Works fighting-game "
                   "characters (Dragon Ball FighterZ) exported with umodel/FModel: "
                   "Arc System Works shader, outline, clean controls, IK/FK, face panel.",
    "category": "Rigging",
}

import os
import subprocess
import sys
import traceback
import webbrowser

import bpy

from . import bridge

HERE = os.path.dirname(os.path.abspath(__file__))
RIG_ID = "goku_dbfz_rig"


def run_core(filename, extra_globals):
    path = os.path.join(HERE, filename)
    with open(path, encoding="utf-8") as f:
        code = f.read()
    ns = {"__name__": "asw_autorig_" + filename[:-3], "__file__": path, "OPT_RUN": run_core}
    ns.update(extra_globals)
    exec(compile(code, path, "exec"), ns)
    return ns


bridge.RUN_CORE = run_core


def _active_armature(ctx):
    o = ctx.active_object
    if o and o.type == 'MESH' and o.parent and o.parent.type == 'ARMATURE':
        o = o.parent
    if o and o.type == 'ARMATURE':
        return o
    return None


def _is_supported(arm):
    b = arm.data.bones
    return all(n in b for n in ("G_root", "G_pelvis", "G_head", "G_uparm_L", "G_thigh_L"))


APP_PATH_FILE = os.path.join(HERE, "asw_app_path.txt")   # written by the ASW Character Importer app


def open_app():
    # the desktop app (ASW Character Importer.exe) when it installed this add-on
    try:
        exe = open(APP_PATH_FILE, encoding="utf-8").read().strip()
        if exe and os.path.isfile(exe):
            subprocess.Popen([exe], close_fds=True)
            return
    except OSError:
        pass
    url = bridge.url()
    if sys.platform == "win32":
        try:
            subprocess.Popen('start "" msedge --app=%s' % url, shell=True)
            return
        except Exception:
            pass
    webbrowser.open(url)


# ---------------------------------------------------------------------
class ASW_OT_open_app(bpy.types.Operator):
    bl_idname = "asw.open_app"
    bl_label = "Open Character Importer"
    bl_description = "Open the ASW Character Importer window"

    def execute(self, ctx):
        if not bridge._state["port"]:
            bridge.start()
        open_app()
        return {'FINISHED'}


class ASW_OT_autorig(bpy.types.Operator):
    bl_idname = "asw.autorig"
    bl_label = "Auto Rig"
    bl_description = "Build (or rebuild) the rig on the selected armature. Materials and meshes are kept"
    bl_options = {'REGISTER', 'UNDO'}

    arms_ik: bpy.props.BoolProperty(name="Arms start in IK", default=True)
    legs_ik: bpy.props.BoolProperty(name="Legs start in IK", default=True)

    @classmethod
    def poll(cls, ctx):
        a = _active_armature(ctx)
        return a is not None and _is_supported(a)

    def execute(self, ctx):
        arm = _active_armature(ctx)
        if ctx.object and ctx.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for o in ctx.view_layer.objects:
            o.select_set(False)
        arm.select_set(True)
        ctx.view_layer.objects.active = arm
        try:
            run_core("core_rig.py", {"OPT_ARMS_IK": 1.0 if self.arms_ik else 0.0,
                                     "OPT_LEGS_IK": 1.0 if self.legs_ik else 0.0})
        except Exception as e:
            traceback.print_exc()
            self.report({'ERROR'}, "Auto Rig failed: %s (Window > Toggle System Console)" % e)
            return {'CANCELLED'}
        self.report({'INFO'}, "Rig built on '%s'." % arm.name)
        return {'FINISHED'}


class ASW_OT_prepare_append(bpy.types.Operator):
    bl_idname = "asw.prepare_append"
    bl_label = "Ready to Append"
    bl_description = "Put the character in one collection with the control shapes hidden"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        a = _active_armature(ctx)
        return a is not None and a.data.get("rig_id") == RIG_ID

    def execute(self, ctx):
        arm = _active_armature(ctx)
        name = arm.name.replace("_Armature", "") + "_Character"
        try:
            run_core("core_prepare.py", {"OPT_ROOT_NAME": name})
        except Exception as e:
            traceback.print_exc()
            self.report({'ERROR'}, "Failed: %s" % e)
            return {'CANCELLED'}
        self.report({'INFO'}, "Save the file, then Append the collection '%s'." % name)
        return {'FINISHED'}


class ASW_OT_color_standard(bpy.types.Operator):
    bl_idname = "asw.color_standard"
    bl_label = "Use Standard colours"
    bl_description = "Set this scene's View Transform to Standard (AgX makes cel shading look washed out)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, ctx):
        vs = ctx.scene.view_settings
        vs.view_transform = 'Standard'
        try:
            vs.look = 'None'
        except Exception:
            pass
        return {'FINISHED'}


class ASW_PT_main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "ASW Rig"
    bl_label = "ASW Character Importer"
    bl_order = 0

    def draw(self, ctx):
        L = self.layout
        row = L.row()
        row.scale_y = 1.8
        row.operator("asw.open_app", text="Open Character Importer", icon='WINDOW')
        if bridge._state["port"]:
            L.label(text="App connected on port %d" % bridge._state["port"], icon='LINKED')
            if bridge._state["port"] != bridge.PORT:
                L.label(text="Another Blender or an old add-on copy uses port %d:" % bridge.PORT, icon='ERROR')
                L.label(text="open the app with the button above, or close it")
        else:
            L.label(text="App bridge is off", icon='UNLINKED')
        if ctx.scene.view_settings.view_transform != 'Standard':
            L.operator("asw.color_standard", icon='COLOR')


class ASW_PT_rig(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "ASW Rig"
    bl_label = "Rig Tools"
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, ctx):
        L = self.layout
        arm = _active_armature(ctx)
        if arm is None:
            L.label(text="Select a character's armature", icon='INFO')
            return
        if not _is_supported(arm):
            L.label(text="Skeleton not supported yet", icon='ERROR')
            return
        rigged = arm.data.get("rig_id") == RIG_ID
        L.label(text=arm.name, icon='OUTLINER_OB_ARMATURE')
        if rigged:
            L.label(text="Rig " + str(arm.data.get("rig_version", "?")), icon='CHECKMARK')
        col = L.column(align=True)
        col.operator("asw.autorig", text="Rebuild Rig" if rigged else "Auto Rig", icon='MOD_ARMATURE')
        col.operator("asw.prepare_append", icon='PACKAGE')


class ASW_Preferences(bpy.types.AddonPreferences):
    bl_idname = __name__

    shader_blend: bpy.props.StringProperty(
        name="Arc System Works shader (.blend)",
        description="Aerthas' Arc System Works Blender Shader file. Only needed when the "
                    "add-on was installed without its bundled copy",
        subtype='FILE_PATH', default="")

    def draw(self, ctx):
        L = self.layout
        L.prop(self, "shader_blend")
        if not bridge.shader_blend_path():
            L.label(text="Shader file not found: set it above to use the cel shader", icon='ERROR')


CLASSES = (ASW_Preferences, ASW_OT_open_app, ASW_OT_autorig, ASW_OT_prepare_append, ASW_OT_color_standard,
           ASW_PT_main, ASW_PT_rig)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bridge.start()


def unregister():
    bridge.stop()
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
