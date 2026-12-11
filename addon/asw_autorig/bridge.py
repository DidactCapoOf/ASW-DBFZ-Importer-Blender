"""
Tiny local bridge between the ASW Character Importer app (a window that shows
app/index.html) and this Blender session.

- Listens ONLY on 127.0.0.1.
- Serves the app page itself, so the app and the API share one origin.
- Every state-changing request needs the custom header X-ASW: 1 and a JSON body;
  browsers can't send that cross-site without a CORS pre-flight, which this
  server never approves, so other web pages can't drive Blender.
- The Host header must be 127.0.0.1/localhost (blocks DNS-rebinding).
- Blender work runs on Blender's main thread through bpy.app.timers.
"""
import json
import os
import queue
import threading
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bpy

from . import ddsthumb

PORT = 47811
VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "app")
MODEL_EXT = ('.gltf', '.glb', '.fbx')
IMG_EXT = ('.png', '.jpg', '.jpeg')

# internal DBFZ codes -> display names (the app lets you rename any of them)
NAMES = {
    # from the user's ID sheet (in-game three-letter IDs) + earlier confirmed codes
    "AEN": "Android 18", "AEP": "Android 18 (Casual)", "ASN": "Android 16",
    "AVN": "Android 17 (Ranger)", "AVP": "Android 17",
    "BDN": "Bardock", "BLN": "Bulma", "BRS": "Broly (DBZ)", "BSN": "Beerus", "BTN": "Burter",
    "BUK": "Kid Buu", "BUN": "Majin Buu", "CEN": "Cell", "CLF": "Cooler", "CZN": "Chiaotzu",
    "DGF": "Goku (Daima)", "EST": "Broly (DBS)", "FRN": "Frieza",
    "GBR": "Goku Black", "GFF": "Gogeta (Super Saiyan 4)", "GHT": "Teen Gohan", "GHU": "Adult Gohan",
    "GKB": "Goku (SSGSS)", "GKD": "Goku (Base form, intro)", "GKL": "Goku (Super Saiyan 3)",
    "GKN": "Goku", "GKS": "Goku (Super Saiyan)", "GNN": "Ginyu", "GTL": "Gotenks",
    "HTN": "Hit", "JNN": "Janemba", "JRN": "Jiren", "KFS": "Kefla", "KAN": "Kefla", "KEN": "Caulifla", "KSO": "Elder Kai", "KSN": "Supreme Kai", "CHN": "Cheelai", "GON": "Goten", "ESF": "Broly (DBS)", "GDN": "Guldo", "GGL": "Gotenks ghost", "JCN": "Jeice", "JND": "Giant Janemba", "GSN": "Great Saiyaman (Gohan)", "KRN": "Krillin",
    "MGS": "Goku (Ultra Instinct)", "MGK": "Goku (Ultra Instinct)", "MTN": "Master Roshi", "MTF": "Master Roshi", "NHY": "Gogeta (SSGSS)", "NPN": "Nappa",
    "OSM": "Super Baby 2", "PCN": "Piccolo", "SGN": "Goku (GT)", "TNN": "Tien",
    "TOA": "Android 21 (Evil)", "TON": "Android 21", "TOP": "Android 21 (Lab coat)", "TOZ": "Android 21 (Good)",
    "TRS": "Future Trunks", "VDL": "Videl (Pigtails)", "VDN": "Videl",
    "VGB": "Vegeta (SSGSS)", "VGN": "Vegeta", "VGS": "Vegeta (Super Saiyan)",
    "VTB": "Vegito (SSGSS)", "YMN": "Yamcha", "ZMB": "Fused Zamasu",
}
# folders that hold shared game data, not a character
NOT_CHARACTERS = {"CMN"}
PORTRAIT = "portrait"

_server = None
_thread = None
_jobs = queue.Queue()
_thumbs = {}
_state = {"busy": False, "last": None, "port": None}
RUN_CORE = None          # set by __init__ (runs a core_*.py file)
SHADER_BLEND = os.path.join(HERE, "assets", "asw_shader.blend")


def shader_blend_path():
    """bundled copy first, then the path set in the add-on preferences"""
    if os.path.isfile(SHADER_BLEND):
        return SHADER_BLEND
    try:
        p = bpy.context.preferences.addons[__package__].preferences.shader_blend
        p = bpy.path.abspath(p)
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    return ""


def _reload_addon():
    """re-load the add-on from disk (after the ASW app copied a new version over it)"""
    import addon_utils
    import sys
    mod = __package__
    try:
        addon_utils.disable(mod, default_set=False)
    except Exception:
        traceback.print_exc()
    for k in [k for k in sys.modules if k == mod or k.startswith(mod + ".")]:
        del sys.modules[k]
    try:
        addon_utils.enable(mod, default_set=True, persistent=True)
        print("[ASW] Add-on reloaded")
    except Exception:
        traceback.print_exc()
    return None


# ------------------------------------------------------------------ main-thread jobs
class _Job:
    def __init__(self, fn):
        self.fn = fn
        self.done = threading.Event()
        self.result = None
        self.error = None


def _context_override():
    wm = bpy.context.window_manager
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                return dict(window=win, screen=win.screen, area=area, region=region)
    if wm.windows:
        return dict(window=wm.windows[0], screen=wm.windows[0].screen)
    return {}


def _pump():
    while not _jobs.empty():
        job = _jobs.get()
        try:
            ov = _context_override()
            if ov:
                with bpy.context.temp_override(**ov):
                    job.result = job.fn()
            else:
                job.result = job.fn()
        except Exception as e:
            job.error = "%s: %s" % (type(e).__name__, e)
            traceback.print_exc()
        finally:
            job.done.set()
    return 0.2


def run_on_main(fn, timeout=900):
    job = _Job(fn)
    _jobs.put(job)
    if not job.done.wait(timeout):
        raise TimeoutError("Blender did not answer in time")
    if job.error:
        raise RuntimeError(job.error)
    return job.result


# ------------------------------------------------------------------ library scan
def _find(paths, suffix, prefer=None):
    best = None
    for p in paths:
        stem = os.path.splitext(os.path.basename(p))[0].lower()
        if not stem.endswith(suffix):
            continue
        score = (0 if p.lower().endswith('.png') else 1)
        if prefer and prefer.lower() in [x.lower() for x in p.replace('\\', '/').split('/')]:
            score -= 10
        if best is None or score < best[0]:
            best = (score, p)
    return best[1] if best else ""


def scan_library(root):
    root = os.path.normpath(root)
    out = []
    if not os.path.isdir(root):
        return {"ok": False, "error": "Folder not found", "characters": []}
    for name in sorted(os.listdir(root)):
        cdir = os.path.join(root, name)
        if not os.path.isdir(cdir):
            continue
        models, imgs, colors = [], [], set()
        for r, dirs, files in os.walk(cdir):
            for d in dirs:
                if d.lower().startswith("color"):
                    colors.add(d)
            for f in files:
                low = f.lower()
                full = os.path.join(r, f)
                if low.endswith(MODEL_EXT) and not any(w in low for w in ('anim', 'pose', 'camera')):
                    models.append(os.path.relpath(full, cdir))
                elif low.endswith(IMG_EXT + ('.dds', '.tga')):
                    imgs.append(full)
        if name.upper() in NOT_CHARACTERS or not models:
            continue
        own = [m for m in models if os.path.basename(m).lower().startswith(name.lower() + "_")]
        models = own or models
        variants = []
        for c in sorted(colors) or [""]:
            base = _find(imgs, "_base", c)
            variants.append({"name": c or "Default",
                             "preview": base if base.lower().endswith(IMG_EXT + ('.dds',)) else ""})
        portrait = ""
        for ext in (".png", ".jpg", ".jpeg"):
            if os.path.isfile(os.path.join(cdir, PORTRAIT + ext)):
                portrait = os.path.join(cdir, PORTRAIT + ext)
        out.append({
            "code": name,
            "name": NAMES.get(name.upper(), ""),
            "portrait": portrait,
            "folder": cdir,
            "models": models,
            "variants": variants,
            "textures": {k: bool(_find(imgs, s)) for k, s in
                         (("base", "_base"), ("sss", "_sss"), ("ilm", "_ilm"), ("detail", "_detail"),
                          ("decal", "_decal"))},
        })
    # variants without their own textures (e.g. MTF) use a sibling's colours (MTN)
    by_code = {c["code"].upper(): c for c in out}
    for c in out:
        if c["textures"]["base"] or c["textures"]["ilm"]:
            continue
        sib = next((d for k, d in sorted(by_code.items())
                    if k != c["code"].upper() and k[:2] == c["code"].upper()[:2] and d["textures"]["ilm"]), None)
        if sib:
            c["variants"] = sib["variants"]
            c["textures"] = sib["textures"]
    return {"ok": True, "root": root, "characters": out}


# ------------------------------------------------------------------ HTTP
class _Handler(BaseHTTPRequestHandler):
    server_version = "ASWBridge/1.0"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        return host in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):          # never approve cross-origin pre-flights
        self._send(403, {"error": "forbidden"})

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(APP_DIR, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/ping":
            return self._send(200, {"ok": True})
        if u.path == "/api/status":
            return self._send(200, {"ok": True, "addon": VERSION, "blender": bpy.app.version_string,
                                    "file": os.path.basename(bpy.data.filepath) or "unsaved file",
                                    "busy": _state["busy"], "last": _state["last"],
                                    "shader": bool(shader_blend_path()), "features": ["reload"]})
        if u.path == "/api/image":
            path = os.path.normpath(q.get("path", [""])[0])
            root = os.path.normpath(q.get("root", [""])[0])
            if (not path.lower().endswith(IMG_EXT + ('.dds',)) or not root or
                    os.path.commonpath([os.path.abspath(path), os.path.abspath(root)]) != os.path.abspath(root)
                    or not os.path.isfile(path)):
                return self._send(404, {"error": "not found"})
            if path.lower().endswith(".dds"):
                key = (path, os.path.getmtime(path))
                png = _thumbs.get(key)
                if png is None:
                    try:
                        png = ddsthumb.thumbnail_png(path)
                    except Exception:
                        return self._send(404, {"error": "unreadable texture"})
                    _thumbs[key] = png
                return self._send(200, png, "image/png")
            with open(path, "rb") as f:
                ctype = "image/png" if path.lower().endswith(".png") else "image/jpeg"
                return self._send(200, f.read(), ctype)
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-ASW") != "1" \
                or "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, {"error": "bad request"})
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/library":
            return self._send(200, scan_library(body.get("root", "")))
        if u.path == "/api/portrait":
            import base64
            folder = os.path.normpath(body.get("folder", ""))
            data = body.get("data", "")
            if not os.path.isdir(folder) or "," not in data:
                return self._send(400, {"ok": False, "error": "bad request"})
            raw = base64.b64decode(data.split(",", 1)[1])
            if len(raw) > 12 * 1024 * 1024:
                return self._send(400, {"ok": False, "error": "Picture is too big (max 12 MB)"})
            if raw[:8] == b"\x89PNG\r\n\x1a\n":
                ext = ".png"
            elif raw[:3] == b"\xff\xd8\xff":
                ext = ".jpg"
            else:
                return self._send(400, {"ok": False, "error": "Use a PNG or JPG picture"})
            for old in (".png", ".jpg", ".jpeg"):
                pth = os.path.join(folder, PORTRAIT + old)
                if os.path.isfile(pth):
                    os.remove(pth)
            with open(os.path.join(folder, PORTRAIT + ext), "wb") as f:
                f.write(raw)
            return self._send(200, {"ok": True})
        if u.path == "/api/reload":
            if _state["busy"]:
                return self._send(409, {"ok": False, "error": "Blender is busy with an import"})
            bpy.app.timers.register(_reload_addon, first_interval=0.6)
            return self._send(200, {"ok": True, "reloading": True, "from": VERSION})
        if u.path == "/api/import":
            if _state["busy"]:
                return self._send(409, {"ok": False, "error": "Blender is busy with another import"})
            folder = body.get("folder", "")
            if not os.path.isdir(folder):
                return self._send(400, {"ok": False, "error": "Character folder not found"})
            opts = {
                "OPT_FOLDER": folder,
                "OPT_COLOR": body.get("color", "") if body.get("color") != "Default" else "",
                "OPT_SHADER": "ASW" if body.get("shader", True) else "NONE",
                "OPT_RIG": bool(body.get("rig", True)),
                "OPT_PREPARE": bool(body.get("prepare", True)),
                "OPT_OUTLINE": bool(body.get("outline", True)),
                "OPT_STANDARD": bool(body.get("standard", True)),
                "OPT_ARMS_IK": 1.0 if body.get("arms_ik", True) else 0.0,
                "OPT_LEGS_IK": 1.0 if body.get("legs_ik", True) else 0.0,
                "OPT_SHADER_BLEND": shader_blend_path(),
            }
            _state["busy"] = True
            try:
                ns = run_on_main(lambda: RUN_CORE("core_import.py", opts))
                res = {"ok": True, "report": ns.get("REPORT", []), "result": ns.get("RESULT", {})}
            except Exception as e:
                res = {"ok": False, "error": str(e)}
            finally:
                _state["busy"] = False
            _state["last"] = res
            return self._send(200 if res["ok"] else 500, res)
        return self._send(404, {"error": "not found"})


# ------------------------------------------------------------------ start / stop
def start():
    global _server, _thread
    if _server or (bpy.app.background and not os.environ.get("ASW_FORCE_BRIDGE")):
        return
    for port in (PORT, PORT + 1, PORT + 2):
        try:
            _server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
            _state["port"] = port
            break
        except OSError:
            _server = None
    if not _server:
        print("[ASW] Could not open the importer bridge (ports busy)")
        return
    _server.daemon_threads = True
    _thread = threading.Thread(target=_server.serve_forever, daemon=True)
    _thread.start()
    if not bpy.app.timers.is_registered(_pump):
        bpy.app.timers.register(_pump, persistent=True)
    print("[ASW] Importer bridge on http://127.0.0.1:%d" % _state["port"])


def stop():
    global _server, _thread
    if bpy.app.timers.is_registered(_pump):
        bpy.app.timers.unregister(_pump)
    if _server:
        _server.shutdown()
        _server.server_close()
    _server = None
    _thread = None
    _state["port"] = None


def url():
    return "http://127.0.0.1:%d/" % (_state["port"] or PORT)
