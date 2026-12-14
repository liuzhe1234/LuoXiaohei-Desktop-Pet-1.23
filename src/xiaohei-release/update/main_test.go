package main

import (
	"archive/zip"
	"bytes"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"image"
	"image/png"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func fixture(t *testing.T) func(string, int, []byte) []byte {
	root = t.TempDir()
	pub, priv, e := ed25519.GenerateKey(rand.Reader)
	if e != nil {
		t.Fatal(e)
	}
	publicKey = base64.StdEncoding.EncodeToString(pub)
	return func(kind string, n int, b []byte) []byte {
		raw, _ := json.Marshal(Manifest{Schema: 1, Seq: n, Kind: kind, Version: "1.19.1", Notes: "test", Size: len(b), SHA256: fmt.Sprintf("%x", sha256.Sum256(b))})
		return append(append(append(ed25519.Sign(priv, raw), raw...), '\n'), b...)
	}
}
func bundle(name string, b []byte) []byte {
	var buf bytes.Buffer
	z := zip.NewWriter(&buf)
	f, _ := z.Create(name)
	f.Write(b)
	z.Close()
	return buf.Bytes()
}
func TestAssets(t *testing.T) {
	sign := fixture(t)
	b := sign("assets", 1, bundle("behavior.json", []byte(`{"pause":5}`)))
	r := Result{}
	if accept(b, "", &r) != nil || r.Pause != 5 {
		t.Fatal(r)
	}
	for _, bad := range [][]byte{
		sign("assets", 2, bundle("../other", []byte("invalid"))),
		sign("assets", 2, bundle("behavior.json", []byte(`{"pause":90}`))),
		sign("assets", 2, bundle("behavior.json", []byte(`{"pause":3,"script":"test"}`))),
		sign("assets", 2, bundle("lick-0.png", []byte("invalid"))),
		sign("source", 1, []byte("http://example.invalid")),
		sign("wrong", 21, []byte("fake")),
		append([]byte{b[0] ^ 1}, b[1:]...), b[:len(b)-1],
	} {
		if accept(bad, "", &Result{}) == nil {
			t.Fatal("bad content accepted")
		}
	}
	if run([]string{"load"}, &r) != nil || r.Pause != 5 {
		t.Fatal("failed offline restore")
	}
	var img bytes.Buffer
	png.Encode(&img, image.NewRGBA(image.Rect(0, 0, 240, 240)))
	if accept(sign("assets", 2, bundle("lick-0.png", img.Bytes())), "assets", &r) != nil {
		t.Fatal("valid image rejected")
	}
	if _, e := os.Stat(filepath.Join(r.Directory, "lick-0.png")); e != nil {
		t.Fatal(e)
	}
	if accept(b, "assets", &Result{}) != nil {
		t.Fatal("replay should be ignored")
	}
	if m, _ := local("assets"); m.Seq != 2 {
		t.Fatal("downgrade")
	}
}

type transport func(*http.Request) (*http.Response, error)

func (f transport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }
func TestFeed(t *testing.T) {
	sign := fixture(t)
	old := client.Transport
	defer func() { client.Transport = old }()
	rootURL := "https://test.invalid"
	sourceFile := sign("source", 1, []byte(rootURL))
	if accept(sourceFile, "source", &Result{}) != nil {
		t.Fatal("source")
	}
	feed := fmt.Sprintf(`{"assets":1,"%s":%d}`, runtime.GOOS, bundledBuild+1)
	data := sign("assets", 1, bundle("behavior.json", []byte(`{"pause":4}`)))
	prog := sign(runtime.GOOS, bundledBuild+1, []byte("demo"))
	requests := 0
	client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		requests++
		var b []byte
		switch {
		case strings.Contains(r.URL.Path, "/assets/"):
			b = data
		case strings.HasSuffix(r.URL.Path, fmt.Sprintf("/%s/%d.xh", runtime.GOOS, bundledBuild+1)):
			b = prog
		case strings.HasPrefix(r.URL.Path, "/updates/"+runtime.GOOS+"/"):
			b = []byte(feed)
		default:
			t.Fatal(r.URL)
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(b))}, nil
	})
	r := Result{}
	if e := run([]string{"check"}, &r); e != nil || r.Pause != 4 || r.Program == nil || r.Program.Seq != bundledBuild+1 || requests != 3 {
		t.Fatal(r, e)
	}
	if _, e := os.Stat(path("pending.xh")); e != nil {
		t.Fatal(e)
	}
	if _, e := os.Stat(path(runtime.GOOS + ".xh")); !os.IsNotExist(e) {
		t.Fatal("program installed without consent")
	}
	feed = "{}"
	if check(rootURL, &Result{}) != nil || requests != 4 {
		t.Fatal("pause")
	}
	feed = fmt.Sprintf(`{"%s":%d}`, runtime.GOOS, bundledBuild)
	if check(rootURL, &Result{}) != nil || requests != 5 {
		t.Fatal("fresh install fetched its own release")
	}
	same := sign(runtime.GOOS, bundledBuild, []byte("current"))
	current := Result{}
	if accept(same, "", &current) != nil || current.Program != nil {
		t.Fatal("offered a same-version import")
	}
	feed = `{"assets":2}`
	if check(rootURL, &Result{}) == nil {
		t.Fatal("wrong release")
	}
}
func TestSwap(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("POSIX test fixtures")
	}
	for _, ok := range []bool{true, false} {
		root = t.TempDir()
		stage := t.TempDir()
		target := path("app")
		next := filepath.Join(stage, "new")
		old := []byte("#!/bin/sh\nexit 0\n")
		newCode := "#!/bin/sh\nexit 1\n"
		if ok {
			newCode = "#!/bin/sh\nprintf ok > \"$2\"\nsleep 0.4\n"
		}
		os.WriteFile(target, old, 0700)
		os.WriteFile(next, []byte(newCode), 0700)
		committed, keep := false, false
		e := swap(target, next, stage, func() error { committed = true; return nil }, &keep)
		b, _ := os.ReadFile(target)
		time.Sleep(500 * time.Millisecond) // Let the short-lived test process release its directory before cleanup.
		if ok != (e == nil) || committed != ok || keep || bytes.Equal(b, old) == ok {
			t.Fatal("swap/restore", ok, e)
		}
	}
}
