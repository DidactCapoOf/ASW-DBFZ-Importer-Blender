//go:build windows

package main

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

const createNoWindow = 0x08000000

type window struct{ exited atomic.Bool }

func (w *window) Exited() bool { return w.exited.Load() }

func edgePath() string {
	for _, env := range []string{"ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"} {
		base := os.Getenv(env)
		if base == "" {
			continue
		}
		p := filepath.Join(base, "Microsoft", "Edge", "Application", "msedge.exe")
		if _, err := os.Stat(p); err == nil {
			return p
		}
	}
	return ""
}

// openWindow shows the app in its own Edge "app" window (no tabs or address bar) using a
// private profile, so the window is a separate process we can wait for.
func openWindow(url string) *window {
	w := &window{}
	if edge := edgePath(); edge != "" {
		profile := filepath.Join(dataDir(), "window")
		cmd := exec.Command(edge, "--app="+url, "--user-data-dir="+profile,
			"--window-size=1360,860", "--no-first-run", "--no-default-browser-check")
		if err := cmd.Start(); err == nil {
			started := time.Now()
			go func() {
				_ = cmd.Wait()
				// Edge sometimes hands over to an already running process; then fall
				// back to the page heartbeat to know when the window is closed.
				if time.Since(started) > 5*time.Second {
					w.exited.Store(true)
				}
			}()
			return w
		}
	}
	_ = exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
	return nil
}

func runHidden(exe string, timeout time.Duration, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	cmd := exec.CommandContext(ctx, exe, args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: createNoWindow}
	out, err := cmd.Output()
	return string(out), err
}

func runningBlenderExe() string {
	out, err := runHidden("powershell", 8*time.Second, "-NoProfile", "-NonInteractive", "-Command",
		"Get-Process blender -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Path")
	if err != nil {
		return ""
	}
	for _, line := range strings.Split(out, "\n") {
		line = strings.TrimSpace(line)
		if strings.HasSuffix(strings.ToLower(line), "blender.exe") {
			return line
		}
	}
	return ""
}

// newest blender.exe in the usual install places (installer, Steam)
func installedBlenderExe() string {
	var found []string
	for _, env := range []string{"ProgramFiles", "ProgramFiles(x86)"} {
		base := os.Getenv(env)
		if base == "" {
			continue
		}
		m, _ := filepath.Glob(filepath.Join(base, "Blender Foundation", "*", "blender.exe"))
		found = append(found, m...)
		m, _ = filepath.Glob(filepath.Join(base, "Steam", "steamapps", "common", "Blender", "blender.exe"))
		found = append(found, m...)
	}
	if len(found) == 0 {
		return ""
	}
	sort.Slice(found, func(i, j int) bool {
		return compareVersions(blenderExeVersion(found[i]), blenderExeVersion(found[j])) > 0
	})
	return found[0]
}

func startDetached(exe string) error {
	cmd := exec.Command(exe)
	cmd.Dir = filepath.Dir(exe)
	return cmd.Start()
}

func showError(msg string) {
	user32 := syscall.NewLazyDLL("user32.dll")
	box := user32.NewProc("MessageBoxW")
	t, _ := syscall.UTF16PtrFromString(AppName)
	m, _ := syscall.UTF16PtrFromString(msg)
	_, _, _ = box.Call(0, uintptr(unsafe.Pointer(m)), uintptr(unsafe.Pointer(t)), 0x10)
}
