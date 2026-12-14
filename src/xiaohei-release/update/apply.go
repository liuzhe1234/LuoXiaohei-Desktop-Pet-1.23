package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"time"
)

// The parent only exits after the candidate is ready on the same filesystem.
func apply(seq string) error {
	b, e := read(path("pending.xh"))
	if e != nil {
		return e
	}
	m, data, e := decode(b)
	if e != nil || m.Kind != runtime.GOOS || m.Seq <= bundledBuild || strconv.Itoa(m.Seq) != seq {
		return invalid
	}
	old, _ := local(m.Kind)
	if old.Seq >= m.Seq {
		return invalid
	}
	self, e := os.Executable()
	if e != nil {
		return e
	}
	dir := filepath.Dir(self)
	target := filepath.Join(dir, "Xiaohei.exe")
	if runtime.GOOS == "darwin" {
		target = filepath.Dir(filepath.Dir(dir))
		if !strings.HasSuffix(target, ".app") {
			return invalid
		}
	}
	if _, e = os.Stat(target); e != nil {
		return e
	}
	stage, e := os.MkdirTemp(filepath.Dir(target), ".xh-stage-")
	if e != nil {
		return e
	}
	keep := false
	defer func() {
		if !keep {
			os.RemoveAll(stage)
		}
	}()
	next := filepath.Join(stage, "Xiaohei.exe")
	if runtime.GOOS == "darwin" {
		archive := filepath.Join(stage, "app.zip")
		if e = os.WriteFile(archive, data, 0600); e != nil {
			return e
		}
		if e = exec.Command("/usr/bin/ditto", "-x", "-k", archive, stage).Run(); e != nil {
			return e
		}
		next = filepath.Join(stage, "罗小黑桌宠.app")
		if e = exec.Command("/usr/bin/codesign", "--verify", "--deep", "--strict", next).Run(); e != nil {
			return e
		}
		info := filepath.Join(next, "Contents", "Info.plist")
		for k, v := range map[string]string{"CFBundleIdentifier": "studio.xiaohei.windowfriend", "CFBundleVersion": seq, "CFBundleShortVersionString": m.Version} {
			o, e := exec.Command("/usr/bin/plutil", "-extract", k, "raw", "-o", "-", info).Output()
			if e != nil || strings.TrimSpace(string(o)) != v {
				return invalid
			}
		}
	} else if runtime.GOOS == "windows" {
		if len(data) < 1024 || string(data[:2]) != "MZ" {
			return invalid
		}
		if e = os.WriteFile(next, data, 0700); e != nil {
			return e
		}
	} else {
		return invalid
	}
	fmt.Println("READY")
	os.Stdout.Close()
	time.Sleep(1500 * time.Millisecond)
	return swap(target, next, stage, func() error {
		return atomic(path(m.Kind+".xh"), b)
	}, &keep)
}
func start(target string, args ...string) (*exec.Cmd, error) {
	if runtime.GOOS == "darwin" {
		target = filepath.Join(target, "Contents", "MacOS", "Xiaohei")
	}
	cmd := exec.Command(target, args...)
	cmd.Dir = filepath.Dir(target)
	return cmd, cmd.Start()
}
func swap(target, next, stage string, commit func() error, keep *bool) error {
	backup := filepath.Join(stage, "previous")
	var e error
	for i := 0; i < 60; i++ {
		e = os.Rename(target, backup)
		if e == nil {
			break
		}
		time.Sleep(150 * time.Millisecond)
	}
	if e != nil {
		start(target)
		return e
	}
	*keep = true
	restore := func() error {
		if e := os.Rename(backup, target); e != nil {
			return e
		}
		*keep = false
		_, e := start(target)
		return e
	}
	if e = os.Rename(next, target); e != nil {
		restore()
		return e
	}
	ack := filepath.Join(stage, "ready")
	child, e := start(target, "--updated", ack)
	if e == nil {
		done := make(chan struct{})
		go func() { child.Wait(); close(done) }()
	wait:
		for i := 0; i < 200; i++ {
			select {
			case <-done:
				break wait
			case <-time.After(100 * time.Millisecond):
			}
			if b, e := os.ReadFile(ack); e == nil && string(b) == "ok" {
				*keep = false
				return commit()
			}
		}
		child.Process.Kill()
		<-done
	}
	if os.Rename(target, next) == nil {
		restore()
	}
	return invalid
}
