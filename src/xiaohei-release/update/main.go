package main

import (
	"archive/zip"
	"bytes"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	_ "embed"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"image/png"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

//go:embed catalog.json
var catalog []byte
var publicKey, source string
var root string
var invalid = errors.New("invalid update")

// The bundled app may have no update receipt on a clean install.
const bundledBuild = 26
const maxSize = 200 << 20

type Manifest struct {
	Schema, Seq, Size            int
	Kind, Version, Notes, SHA256 string
	Rollback                     bool
}
type Result struct {
	Status            string
	Assets, Program   *Manifest
	Directory, Source string
	Pause             float64
}

func path(name string) string { return filepath.Join(root, name) }
func atomic(name string, b []byte) error {
	f, e := os.CreateTemp(filepath.Dir(name), ".write-")
	if e != nil {
		return e
	}
	defer os.Remove(f.Name())
	_, e = f.Write(b)
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	return os.Rename(f.Name(), name)
}
func decode(b []byte) (Manifest, []byte, error) {
	var m Manifest
	k, e := base64.StdEncoding.DecodeString(publicKey)
	if e != nil || len(k) != 32 || len(b) < 66 || len(b) > maxSize {
		return m, nil, invalid
	}
	at := bytes.IndexByte(b[64:], '\n')
	if at < 1 || at > 4096 {
		return m, nil, invalid
	}
	header, data := b[64:64+at], b[65+at:]
	if !ed25519.Verify(k, header, b[:64]) || json.Unmarshal(header, &m) != nil || m.Schema != 1 || m.Seq <= 0 || m.Size != len(data) || m.Size == 0 || m.SHA256 != fmt.Sprintf("%x", sha256.Sum256(data)) {
		return m, nil, invalid
	}
	if m.Kind != "assets" && m.Kind != "source" && m.Kind != runtime.GOOS {
		return m, nil, invalid
	}
	return m, data, nil
}
func read(name string) ([]byte, error) {
	f, e := os.Open(name)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	stat, e := f.Stat()
	if e != nil || !stat.Mode().IsRegular() || stat.Size() > maxSize {
		return nil, invalid
	}
	return io.ReadAll(io.LimitReader(f, maxSize+1))
}
func unpack(data []byte, dir string) (float64, error) {
	z, e := zip.NewReader(bytes.NewReader(data), int64(len(data)))
	if e != nil || len(z.File) == 0 || len(z.File) > 400 {
		return 0, invalid
	}
	var sizes map[string][2]int
	if json.Unmarshal(catalog, &sizes) != nil {
		return 0, invalid
	}
	seen := map[string]bool{}
	total := 0
	var pause float64
	for _, f := range z.File {
		dim, ok := sizes[f.Name]
		if (!ok && f.Name != "behavior.json") || seen[f.Name] || !f.Mode().IsRegular() || f.UncompressedSize64 > 12<<20 {
			return 0, invalid
		}
		seen[f.Name] = true
		total += int(f.UncompressedSize64)
		if total > 100<<20 {
			return 0, invalid
		}
		r, e := f.Open()
		if e != nil {
			return 0, e
		}
		b, e := io.ReadAll(io.LimitReader(r, 12<<20+1))
		r.Close()
		if e != nil || uint64(len(b)) != f.UncompressedSize64 {
			return 0, invalid
		}
		if !ok {
			var c struct{ Pause float64 }
			d := json.NewDecoder(bytes.NewReader(b))
			d.DisallowUnknownFields()
			if d.Decode(&c) != nil || d.Decode(new(any)) != io.EOF || c.Pause < 2 || c.Pause > 30 {
				return 0, invalid
			}
			pause = c.Pause
			continue
		}
		cfg, e := png.DecodeConfig(bytes.NewReader(b))
		if e != nil || dim != [2]int{cfg.Width, cfg.Height} {
			return 0, invalid
		}
		if _, e = png.Decode(bytes.NewReader(b)); e != nil {
			return 0, e
		}
		dst := filepath.Join(dir, f.Name)
		if e = os.MkdirAll(filepath.Dir(dst), 0700); e != nil {
			return 0, e
		}
		if e = os.WriteFile(dst, b, 0600); e != nil {
			return 0, e
		}
	}
	return pause, nil
}
func validSource(s string) bool {
	u, e := url.Parse(s)
	return e == nil && u.Scheme == "https" && u.Hostname() != "" && u.User == nil && u.RawQuery == "" && u.Fragment == ""
}
func local(name string) (Manifest, []byte) {
	b, _ := read(path(name + ".xh"))
	m, data, e := decode(b)
	if e != nil {
		return Manifest{}, nil
	}
	return m, data
}
func hydrate(m Manifest, data []byte, r *Result) error {
	dir, e := os.MkdirTemp(root, "art-")
	if e != nil {
		return e
	}
	pause, e := unpack(data, dir)
	if e != nil {
		os.RemoveAll(dir)
		return e
	}
	r.Directory = dir
	r.Pause = pause
	r.Assets = &m
	return nil
}
func accept(b []byte, kind string, r *Result) error {
	m, data, e := decode(b)
	if e != nil || kind != "" && m.Kind != kind {
		return invalid
	}
	old, _ := local(m.Kind)
	if m.Seq <= old.Seq {
		return nil
	}
	switch m.Kind {
	case "source":
		s := strings.TrimRight(strings.TrimSpace(string(data)), "/")
		if !validSource(s) {
			return invalid
		}
		if e = atomic(path("source.xh"), b); e != nil {
			return e
		}
		r.Source = s
		r.Status = "source"
	case "assets":
		if e = hydrate(m, data, r); e != nil {
			return e
		}
		if e = atomic(path("assets.xh"), b); e != nil {
			os.RemoveAll(r.Directory)
			return e
		}
		r.Status = "assets"
	default:
		if m.Seq <= bundledBuild {
			return nil
		}
		if e = atomic(path("pending.xh"), b); e != nil {
			return e
		}
		r.Program = &m
		r.Status = "program"
	}
	return nil
}

var client = &http.Client{Timeout: 150 * time.Second, CheckRedirect: func(_ *http.Request, _ []*http.Request) error { return invalid }}

func get(addr string, limit int64) ([]byte, error) {
	if !validSource(addr) {
		return nil, invalid
	}
	resp, e := client.Get(addr)
	if e != nil {
		return nil, e
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 || resp.ContentLength > limit {
		return nil, invalid
	}
	b, e := io.ReadAll(io.LimitReader(resp.Body, limit+1))
	if e != nil || int64(len(b)) > limit {
		return nil, invalid
	}
	return b, nil
}
func check(s string, r *Result) error {
	if s == "" {
		r.Status = "unconfigured"
		return nil
	}
	bucket, e := os.ReadFile(path("bucket"))
	if e != nil || len(bucket) != 1 {
		bucket = make([]byte, 1)
		if _, e = rand.Read(bucket); e != nil {
			return e
		}
		if e = atomic(path("bucket"), bucket); e != nil {
			return e
		}
	}
	b, e := get(fmt.Sprintf("%s/updates/%s/%d", s, runtime.GOOS, int(bucket[0])*100/256), 16384)
	if e != nil {
		return e
	}
	var feed map[string]int
	if json.Unmarshal(b, &feed) != nil || feed == nil {
		return invalid
	}
	for _, kind := range []string{"assets", runtime.GOOS} {
		old, _ := local(kind)
		seq := feed[kind]
		if seq <= old.Seq || kind != "assets" && seq <= bundledBuild {
			continue
		}
		b, e = get(fmt.Sprintf("%s/updates/%s/%d.xh", s, kind, seq), maxSize)
		if e != nil {
			return e
		}
		m, _, e := decode(b)
		if e != nil || m.Seq != seq || m.Kind != kind {
			return invalid
		}
		if e = accept(b, kind, r); e != nil {
			return e
		}
	}
	return nil
}
func run(args []string, r *Result) error {
	if len(args) == 0 {
		return invalid
	}
	s := strings.TrimRight(source, "/")
	if m, d := local("source"); m.Kind == "source" {
		s = strings.TrimRight(strings.TrimSpace(string(d)), "/")
	}
	switch args[0] {
	case "load":
		// Only clear ephemeral render folders on a fresh client launch.
		dirs, _ := filepath.Glob(path("art-*"))
		for _, d := range dirs {
			os.RemoveAll(d)
		}
		m, data := local("assets")
		if m.Kind == "assets" {
			return hydrate(m, data, r)
		}
		return nil
	case "check":
		return check(s, r)
	case "import":
		if len(args) == 2 {
			b, e := read(args[1])
			if e != nil {
				return e
			}
			return accept(b, "", r)
		}
	case "apply":
		if len(args) == 2 {
			return apply(args[1])
		}
	}
	return invalid
}
func main() {
	home, e := os.UserConfigDir()
	if e != nil {
		os.Exit(1)
	}
	root = filepath.Join(home, "Xiaohei", "Updates")
	if e = os.MkdirAll(root, 0700); e != nil {
		os.Exit(1)
	}
	r := Result{Status: "current"}
	e = run(os.Args[1:], &r)
	if e != nil {
		r.Status = "error"
		fmt.Fprintln(os.Stderr, e)
	}
	b, _ := json.Marshal(r)
	fmt.Println(string(b))
	if e != nil {
		os.Exit(1)
	}
}
