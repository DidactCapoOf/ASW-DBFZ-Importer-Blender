// ASW Character Importer - desktop app.
//
// A small local server (127.0.0.1 only) that shows the character browser in its own
// window, reads the exported character library, installs/updates the ASW Auto Rig
// add-on in Blender and forwards "Send to Blender" to the add-on running inside Blender.
package main

import (
	"bytes"
	"context"
	_ "embed"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

const (
	AppVersion = "1.0.0"
	AppPort    = 47820
	AppName    = "ASW Character Importer"
)

//go:embed web/index.html
var indexHTML []byte

//go:embed assets/asw_autorig.zip
var addonZip []byte

var (
	inFlight   atomic.Int32
	lastSeen   time.Time
	lastSeenMu sync.Mutex
	logger     *log.Logger
)

func touch() {
	lastSeenMu.Lock()
	lastSeen = time.Now()
	lastSeenMu.Unlock()
}

func main() {
	setupLog()
	ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", AppPort))
	if err != nil {
		// already running: just open another window on it
		if isOurApp() {
			openWindow(appURL())
			return
		}
		fatal("Port %d is used by another program. Close it and open %s again.", AppPort, AppName)
	}
	mux := http.NewServeMux()
	mux.HandleFunc("/", handle)
	srv := &http.Server{Handler: mux, ReadHeaderTimeout: 10 * time.Second}
	go func() { _ = srv.Serve(ln) }()

	rememberAppPath()
	touch()
	win := openWindow(appURL())

	// stay alive while the window is open (heartbeat every 3 s from the page)
	for {
		time.Sleep(2 * time.Second)
		if win != nil && win.Exited() {
			break
		}
		lastSeenMu.Lock()
		idle := time.Since(lastSeen)
		lastSeenMu.Unlock()
		if idle > 25*time.Second && inFlight.Load() == 0 {
			break
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
}

func appURL() string { return fmt.Sprintf("http://127.0.0.1:%d/", AppPort) }

func isOurApp() bool {
	c := http.Client{Timeout: 2 * time.Second}
	r, err := c.Get(appURL() + "api/app")
	if err != nil {
		return false
	}
	defer r.Body.Close()
	var j map[string]any
	_ = json.NewDecoder(r.Body).Decode(&j)
	return j["app"] == AppName
}

func setupLog() {
	dir := dataDir()
	_ = os.MkdirAll(dir, 0o755)
	f, err := os.OpenFile(filepath.Join(dir, "app.log"), os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
	if err != nil {
		logger = log.New(os.Stderr, "", log.LstdFlags)
		return
	}
	logger = log.New(f, "", log.LstdFlags)
}

func dataDir() string {
	if d := os.Getenv("LOCALAPPDATA"); d != "" {
		return filepath.Join(d, AppName)
	}
	h, _ := os.UserHomeDir()
	return filepath.Join(h, ".asw-character-importer")
}

// ------------------------------------------------------------------ HTTP
func hostOK(r *http.Request) bool {
	h := r.Host
	if i := strings.LastIndex(h, ":"); i >= 0 {
		h = h[:i]
	}
	return h == "127.0.0.1" || h == "localhost"
}

func writeJSON(w http.ResponseWriter, code int, v any) {
	b, _ := json.Marshal(v)
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.WriteHeader(code)
	_, _ = w.Write(b)
}

func handle(w http.ResponseWriter, r *http.Request) {
	if !hostOK(r) {
		writeJSON(w, 403, map[string]any{"error": "bad host"})
		return
	}
	touch()
	inFlight.Add(1)
	defer func() { inFlight.Add(-1); touch() }()
	if r.Method == http.MethodOptions { // never approve cross-origin pre-flights
		writeJSON(w, 403, map[string]any{"error": "forbidden"})
		return
	}
	if r.Method == http.MethodGet {
		switch r.URL.Path {
		case "/", "/index.html":
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.Header().Set("Cache-Control", "no-store")
			_, _ = w.Write(indexHTML)
		case "/api/app":
			writeJSON(w, 200, map[string]any{"app": AppName, "version": AppVersion})
		case "/api/ping":
			writeJSON(w, 200, map[string]any{"ok": true})
		case "/api/status":
			writeJSON(w, 200, status())
		case "/api/image":
			serveImage(w, r)
		default:
			writeJSON(w, 404, map[string]any{"error": "not found"})
		}
		return
	}
	if r.Method != http.MethodPost || r.Header.Get("X-ASW") != "1" ||
		!strings.Contains(r.Header.Get("Content-Type"), "application/json") {
		writeJSON(w, 403, map[string]any{"error": "forbidden"})
		return
	}
	body, err := io.ReadAll(io.LimitReader(r.Body, 20<<20))
	if err != nil {
		writeJSON(w, 400, map[string]any{"error": "bad request"})
		return
	}
	var req map[string]any
	if len(body) > 0 && json.Unmarshal(body, &req) != nil {
		writeJSON(w, 400, map[string]any{"error": "bad request"})
		return
	}
	switch r.URL.Path {
	case "/api/library":
		root, _ := req["root"].(string)
		writeJSON(w, 200, scanLibrary(root))
	case "/api/portrait":
		savePortrait(w, req)
	case "/api/import":
		forwardToBlender(w, "/api/import", body, 20*time.Minute)
	case "/api/install":
		res := installAddon()
		writeJSON(w, okCode(res), res)
	case "/api/uninstall":
		res := uninstallAddon()
		writeJSON(w, okCode(res), res)
	case "/api/launch":
		res := launchBlender()
		writeJSON(w, okCode(res), res)
	default:
		writeJSON(w, 404, map[string]any{"error": "not found"})
	}
}

func okCode(res map[string]any) int {
	if ok, _ := res["ok"].(bool); ok {
		return 200
	}
	return 500
}

// ------------------------------------------------------------------ status
func status() map[string]any {
	st := map[string]any{
		"ok": true, "mode": "app", "app": AppVersion, "bundled": bundledAddonVersion(),
		"connected": false,
	}
	inst := installedAddons()
	st["installed"] = inst
	exe, running := findBlender()
	st["blenderRunning"] = running
	st["blenderExe"] = exe
	st["blenderFound"] = exe != "" || len(blenderConfigVersions()) > 0
	if b := findBridge(); b != nil {
		st["connected"] = true
		st["addon"] = b.Addon
		st["blender"] = b.Blender
		st["file"] = b.File
		st["busy"] = b.Busy
		st["port"] = b.Port
		st["blenderRunning"] = true
	}
	return st
}

// ------------------------------------------------------------------ Blender bridge (inside Blender)
type bridgeInfo struct {
	Port     int      `json:"-"`
	OK       bool     `json:"ok"`
	Addon    string   `json:"addon"`
	Blender  string   `json:"blender"`
	File     string   `json:"file"`
	Busy     bool     `json:"busy"`
	Features []string `json:"features"`
}

func (b *bridgeInfo) has(f string) bool {
	for _, x := range b.Features {
		if x == f {
			return true
		}
	}
	return false
}

// findBridge returns the add-on bridge with the newest add-on version (several Blender
// windows can be open; an old add-on copy may hold the first port).
func findBridge() *bridgeInfo {
	var best *bridgeInfo
	c := http.Client{Timeout: 1500 * time.Millisecond}
	for p := 47811; p <= 47813; p++ {
		r, err := c.Get(fmt.Sprintf("http://127.0.0.1:%d/api/status", p))
		if err != nil {
			continue
		}
		var b bridgeInfo
		err = json.NewDecoder(r.Body).Decode(&b)
		r.Body.Close()
		if err != nil || !b.OK {
			continue
		}
		b.Port = p
		if best == nil || compareVersions(b.Addon, best.Addon) > 0 {
			bb := b
			best = &bb
		}
	}
	return best
}

func bridgePost(b *bridgeInfo, path string, body []byte, timeout time.Duration) (*http.Response, error) {
	req, _ := http.NewRequest(http.MethodPost, fmt.Sprintf("http://127.0.0.1:%d%s", b.Port, path), bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-ASW", "1")
	c := http.Client{Timeout: timeout}
	return c.Do(req)
}

func forwardToBlender(w http.ResponseWriter, path string, body []byte, timeout time.Duration) {
	b := findBridge()
	if b == nil {
		writeJSON(w, 503, map[string]any{"ok": false, "error": "Blender isn't connected. Open Blender with the ASW add-on"})
		return
	}
	r, err := bridgePost(b, path, body, timeout)
	if err != nil {
		writeJSON(w, 502, map[string]any{"ok": false, "error": "Blender didn't answer: " + err.Error()})
		return
	}
	defer r.Body.Close()
	data, _ := io.ReadAll(r.Body)
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(r.StatusCode)
	_, _ = w.Write(data)
}

// ------------------------------------------------------------------ images & portraits
var thumbCache sync.Map

func within(path, root string) bool {
	ap, err1 := filepath.Abs(path)
	ar, err2 := filepath.Abs(root)
	if err1 != nil || err2 != nil || root == "" {
		return false
	}
	rel, err := filepath.Rel(ar, ap)
	return err == nil && rel != ".." && !strings.HasPrefix(rel, ".."+string(filepath.Separator))
}

func serveImage(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	path := filepath.Clean(q.Get("path"))
	root := filepath.Clean(q.Get("root"))
	low := strings.ToLower(path)
	okExt := strings.HasSuffix(low, ".png") || strings.HasSuffix(low, ".jpg") ||
		strings.HasSuffix(low, ".jpeg") || strings.HasSuffix(low, ".dds")
	fi, err := os.Stat(path)
	if !okExt || !within(path, root) || err != nil || fi.IsDir() {
		writeJSON(w, 404, map[string]any{"error": "not found"})
		return
	}
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	if strings.HasSuffix(low, ".dds") {
		key := fmt.Sprintf("%s|%d", path, fi.ModTime().UnixNano())
		if v, ok := thumbCache.Load(key); ok {
			w.Header().Set("Content-Type", "image/png")
			_, _ = w.Write(v.([]byte))
			return
		}
		png, err := ddsThumbnail(path, 128)
		if err != nil {
			writeJSON(w, 404, map[string]any{"error": "unreadable texture"})
			return
		}
		thumbCache.Store(key, png)
		w.Header().Set("Content-Type", "image/png")
		_, _ = w.Write(png)
		return
	}
	data, err := os.ReadFile(path)
	if err != nil {
		writeJSON(w, 404, map[string]any{"error": "not found"})
		return
	}
	if strings.HasSuffix(low, ".png") {
		w.Header().Set("Content-Type", "image/png")
	} else {
		w.Header().Set("Content-Type", "image/jpeg")
	}
	_, _ = w.Write(data)
}

func savePortrait(w http.ResponseWriter, req map[string]any) {
	folder, _ := req["folder"].(string)
	data, _ := req["data"].(string)
	folder = filepath.Clean(folder)
	if fi, err := os.Stat(folder); err != nil || !fi.IsDir() || !strings.Contains(data, ",") {
		writeJSON(w, 400, map[string]any{"ok": false, "error": "bad request"})
		return
	}
	raw, err := base64.StdEncoding.DecodeString(data[strings.Index(data, ",")+1:])
	if err != nil {
		writeJSON(w, 400, map[string]any{"ok": false, "error": "bad picture"})
		return
	}
	if len(raw) > 12<<20 {
		writeJSON(w, 400, map[string]any{"ok": false, "error": "Picture is too big (max 12 MB)"})
		return
	}
	ext := ""
	switch {
	case bytes.HasPrefix(raw, []byte("\x89PNG\r\n\x1a\n")):
		ext = ".png"
	case bytes.HasPrefix(raw, []byte{0xff, 0xd8, 0xff}):
		ext = ".jpg"
	default:
		writeJSON(w, 400, map[string]any{"ok": false, "error": "Use a PNG or JPG picture"})
		return
	}
	for _, old := range []string{".png", ".jpg", ".jpeg"} {
		_ = os.Remove(filepath.Join(folder, Portrait+old))
	}
	if err := os.WriteFile(filepath.Join(folder, Portrait+ext), raw, 0o644); err != nil {
		writeJSON(w, 500, map[string]any{"ok": false, "error": err.Error()})
		return
	}
	writeJSON(w, 200, map[string]any{"ok": true})
}

func fatal(format string, a ...any) {
	msg := fmt.Sprintf(format, a...)
	if logger != nil {
		logger.Println(msg)
	}
	showError(msg)
	os.Exit(1)
}

var errNotFound = errors.New("not found")

// keep the url package referenced for builds without the windows helpers
var _ = url.QueryEscape
