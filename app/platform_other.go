//go:build !windows

package main

// Non-Windows builds exist for development and tests: the window is any browser.

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"time"
)

type window struct{}

func (w *window) Exited() bool { return false }

func openWindow(url string) *window {
	if os.Getenv("ASW_NO_WINDOW") == "" {
		_ = exec.Command("xdg-open", url).Start()
	}
	fmt.Println(AppName, "running on", url)
	return nil
}

func runHidden(exe string, timeout time.Duration, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	out, err := exec.CommandContext(ctx, exe, args...).Output()
	return string(out), err
}

func runningBlenderExe() string { return os.Getenv("ASW_TEST_BLENDER_RUNNING") }

func installedBlenderExe() string { return os.Getenv("ASW_TEST_BLENDER_EXE") }

func startDetached(exe string) error { return exec.Command(exe).Start() }

func showError(msg string) { fmt.Fprintln(os.Stderr, msg) }
