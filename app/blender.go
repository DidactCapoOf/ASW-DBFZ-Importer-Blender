package main

import (
	"archive/zip"
	"bytes"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

const addonModule = "asw_autorig"
const startupScript = "asw_autorig_autoenable.py"

// Blender runs every module in scripts/startup when it starts. This one switches the
// add-on on, so it works right after a restart even if Blender's saved preferences
// don't list it (and survives Blender writing its preferences back on exit).
const startupSource = `# Written by ASW Character Importer: keeps the ASW Auto Rig add-on enabled.
# Delete this file (or use "Uninstall add-on" in the app) to stop it.
import addon_utils


def register():
    try:
        addon_utils.enable("asw_autorig", default_set=True, persistent=True)
    except Exception as e:
        print("[ASW] could not enable the add-on:", e)


def unregister():
    pass
`

var versionRe = regexp.MustCompile(`"version"\s*:\s*\((\d+)\s*,\s*(\d+)\s*,\s*(\d+)\)`)

func bundledAddonVersion() string {
	zr, err := zip.NewReader(bytes.NewReader(addonZip), int64(len(addonZip)))
	if err != nil {
		return "?"
	}
	for _, f := range zr.File {
		if f.Name == addonModule+"/__init__.py" {
			rc, err := f.Open()
			if err != nil {
				return "?"
			}
			b, _ := io.ReadAll(rc)
			rc.Close()
			return versionFromInit(b)
		}
	}
	return "?"
}

func versionFromInit(b []byte) string {
	m := versionRe.FindSubmatch(b)
	if m == nil {
		return "?"
	}
	return fmt.Sprintf("%s.%s.%s", m[1], m[2], m[3])
}

func compareVersions(a, b string) int {
	pa, pb := strings.Split(a, "."), strings.Split(b, ".")
	for i := 0; i < 3; i++ {
		var x, y int
		if i < len(pa) {
			x, _ = strconv.Atoi(pa[i])
		}
		if i < len(pb) {
			y, _ = strconv.Atoi(pb[i])
		}
		if x != y {
			if x > y {
				return 1
			}
			return -1
		}
	}
	return 0
}

// %APPDATA%\Blender Foundation\Blender
func blenderConfigRoot() string {
	if d := os.Getenv("ASW_BLENDER_CONFIG"); d != "" { // for testing
		return d
	}
	if d := os.Getenv("APPDATA"); d != "" {
		return filepath.Join(d, "Blender Foundation", "Blender")
	}
	h, _ := os.UserHomeDir()
	return filepath.Join(h, ".config", "blender")
}

var verDirRe = regexp.MustCompile(`^\d+\.\d+$`)

// Blender versions (4.2 and newer) that have a user config folder, oldest first
func blenderConfigVersions() []string {
	entries, err := os.ReadDir(blenderConfigRoot())
	if err != nil {
		return nil
	}
	var out []string
	for _, e := range entries {
		if e.IsDir() && verDirRe.MatchString(e.Name()) && compareVersions(e.Name(), "4.2") >= 0 {
			out = append(out, e.Name())
		}
	}
	sort.Slice(out, func(i, j int) bool { return compareVersions(out[i], out[j]) < 0 })
	return out
}

type installedInfo struct {
	Blender string `json:"blender"`
	Addon   string `json:"addon"`
	Path    string `json:"path"`
}

func installedAddons() []installedInfo {
	var out []installedInfo
	for _, v := range blenderConfigVersions() {
		dir := filepath.Join(blenderConfigRoot(), v, "scripts", "addons", addonModule)
		b, err := os.ReadFile(filepath.Join(dir, "__init__.py"))
		if err != nil {
			continue
		}
		out = append(out, installedInfo{Blender: v, Addon: versionFromInit(b), Path: dir})
	}
	return out
}

// ------------------------------------------------------------------ finding Blender
var (
	exeVersionCache   = map[string]string{}
	exeVersionCacheMu sync.Mutex
	lastFind          time.Time
	lastFindExe       string
	lastFindRunning   bool
	findMu            sync.Mutex
)

// findBlender returns a blender.exe path and whether Blender is running right now.
func findBlender() (string, bool) {
	findMu.Lock()
	defer findMu.Unlock()
	if time.Since(lastFind) < 4*time.Second {
		return lastFindExe, lastFindRunning
	}
	exe, running := "", false
	if p := runningBlenderExe(); p != "" {
		exe, running = p, true
	} else {
		exe = installedBlenderExe()
	}
	lastFind, lastFindExe, lastFindRunning = time.Now(), exe, running
	return exe, running
}

// "Blender 5.1.2" -> "5.1"
var exeVerRe = regexp.MustCompile(`Blender (\d+)\.(\d+)`)

func blenderExeVersion(exe string) string {
	exeVersionCacheMu.Lock()
	defer exeVersionCacheMu.Unlock()
	if v, ok := exeVersionCache[exe]; ok {
		return v
	}
	v := ""
	// the folder name of a normal install: "Blender 5.1"
	if m := exeVerRe.FindStringSubmatch(filepath.Base(filepath.Dir(exe))); m != nil {
		v = m[1] + "." + m[2]
	} else if out, err := runHidden(exe, 30*time.Second, "--factory-startup", "--version"); err == nil {
		if m := exeVerRe.FindStringSubmatch(out); m != nil {
			v = m[1] + "." + m[2]
		}
	}
	exeVersionCache[exe] = v
	return v
}

// ------------------------------------------------------------------ install / uninstall
func extractAddon(dest string) error {
	zr, err := zip.NewReader(bytes.NewReader(addonZip), int64(len(addonZip)))
	if err != nil {
		return err
	}
	target := filepath.Join(dest, addonModule)
	if err := os.RemoveAll(target); err != nil {
		return fmt.Errorf("couldn't replace the old add-on files (%v)", err)
	}
	for _, f := range zr.File {
		if !strings.HasPrefix(f.Name, addonModule+"/") {
			continue
		}
		p := filepath.Join(dest, filepath.FromSlash(f.Name))
		if !within(p, dest) {
			continue
		}
		if f.FileInfo().IsDir() {
			_ = os.MkdirAll(p, 0o755)
			continue
		}
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			return err
		}
		rc, err := f.Open()
		if err != nil {
			return err
		}
		out, err := os.Create(p)
		if err != nil {
			rc.Close()
			return err
		}
		_, err = io.Copy(out, rc)
		rc.Close()
		out.Close()
		if err != nil {
			return err
		}
	}
	// lets Blender's "Open Character Importer" button start this app
	if exe, err := os.Executable(); err == nil {
		_ = os.WriteFile(filepath.Join(target, "asw_app_path.txt"), []byte(exe), 0o644)
	}
	return nil
}

func installAddon() map[string]any {
	exe, running := findBlender()
	versions := blenderConfigVersions()
	targets := map[string]bool{}
	for _, v := range versions {
		targets[v] = true
	}
	if exe != "" {
		if v := blenderExeVersion(exe); v != "" && compareVersions(v, "4.2") >= 0 {
			targets[v] = true // Blender installed but never opened: create its folder
		}
	}
	if len(targets) == 0 {
		return map[string]any{"ok": false, "error": "Blender 4.2 or newer wasn't found",
			"detail": "Install Blender, open it once, then press Install again."}
	}
	var done []string
	for v := range targets {
		scripts := filepath.Join(blenderConfigRoot(), v, "scripts")
		if err := extractAddon(filepath.Join(scripts, "addons")); err != nil {
			return map[string]any{"ok": false, "error": "Couldn't install for Blender " + v, "detail": err.Error()}
		}
		_ = os.MkdirAll(filepath.Join(scripts, "startup"), 0o755)
		if err := os.WriteFile(filepath.Join(scripts, "startup", startupScript), []byte(startupSource), 0o644); err != nil {
			return map[string]any{"ok": false, "error": "Couldn't install for Blender " + v, "detail": err.Error()}
		}
		done = append(done, v)
	}
	sort.Strings(done)
	ver := bundledAddonVersion()
	logger.Printf("add-on %s installed for Blender %v", ver, done)

	// A Blender with a recent add-on can reload it on the spot
	if b := findBridge(); b != nil {
		if b.has("reload") {
			if r, err := bridgePost(b, "/api/reload", []byte("{}"), 10*time.Second); err == nil {
				r.Body.Close()
				for i := 0; i < 20; i++ {
					time.Sleep(500 * time.Millisecond)
					if nb := findBridge(); nb != nil && nb.Addon == ver {
						return map[string]any{"ok": true, "message": "Add-on " + ver + " installed and loaded in Blender.",
							"detail": "Installed for Blender " + strings.Join(done, ", ") + "."}
					}
				}
			}
		}
		return map[string]any{"ok": true, "message": "Add-on " + ver + " installed. Restart Blender to load it.",
			"detail": "Blender is running an older copy of the add-on. Save your work, close Blender and open it again."}
	}
	if running {
		return map[string]any{"ok": true, "message": "Add-on " + ver + " installed. Restart Blender to load it.",
			"detail": "Blender was already open. Save your work, close Blender and open it again."}
	}
	return map[string]any{"ok": true, "message": "Add-on " + ver + " installed.",
		"detail": "It starts with Blender (installed for Blender " + strings.Join(done, ", ") + ")."}
}

func uninstallAddon() map[string]any {
	n := 0
	for _, v := range blenderConfigVersions() {
		scripts := filepath.Join(blenderConfigRoot(), v, "scripts")
		dir := filepath.Join(scripts, "addons", addonModule)
		if _, err := os.Stat(dir); err == nil {
			if err := os.RemoveAll(dir); err != nil {
				return map[string]any{"ok": false, "error": "Couldn't remove the add-on", "detail": err.Error()}
			}
			n++
		}
		_ = os.Remove(filepath.Join(scripts, "startup", startupScript))
	}
	if n == 0 {
		return map[string]any{"ok": true, "message": "The add-on wasn't installed."}
	}
	detail := ""
	if _, running := findBlender(); running {
		detail = "Blender keeps the add-on loaded until you restart it."
	}
	return map[string]any{"ok": true, "message": "Add-on removed.", "detail": detail}
}

func launchBlender() map[string]any {
	exe, running := findBlender()
	if running {
		return map[string]any{"ok": true, "message": "Blender is already open."}
	}
	if exe == "" {
		return map[string]any{"ok": false, "error": "Blender wasn't found", "detail": "Open Blender yourself."}
	}
	if err := startDetached(exe); err != nil {
		return map[string]any{"ok": false, "error": "Couldn't open Blender", "detail": err.Error()}
	}
	findMu.Lock()
	lastFind = time.Time{}
	findMu.Unlock()
	return map[string]any{"ok": true, "message": "Opening Blender…", "detail": "This window connects to it by itself."}
}

// remember where this exe lives, for the add-on's "Open Character Importer" button
func rememberAppPath() {
	exe, err := os.Executable()
	if err != nil {
		return
	}
	for _, i := range installedAddons() {
		_ = os.WriteFile(filepath.Join(i.Path, "asw_app_path.txt"), []byte(exe), 0o644)
	}
}
