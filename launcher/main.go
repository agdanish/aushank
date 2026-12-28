// The native start program of Aushank. It finds a Python 3.10 to 3.14 and runs launch.py, which stands beside it, with the same words: live, results, check, install.
// If this computer has no such Python, it says so, fetches the program uv from its GitHub release, compares the SHA-256 written below, and lets uv put Python 3.12 into
// the folder of Aushank. No administrator, nothing outside that folder, nothing is sent. Only the standard library of Go is used.
package main

import (
	"archive/tar"
	"archive/zip"
	"bufio"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

const (
	uvVersion = "0.14.0"
	uvPython  = "3.12"
)

// From the .sha256 files of https://github.com/astral-sh/uv/releases/tag/0.14.0
var uvFiles = map[string][2]string{
	"windows/amd64": {"uv-x86_64-pc-windows-msvc.zip", "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"},
	"windows/arm64": {"uv-aarch64-pc-windows-msvc.zip", "8499027486706f43a068b484e8ff22cc2eafe84d9207da46de848832544ff404"},
	"darwin/amd64":  {"uv-x86_64-apple-darwin.tar.gz", "07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45"},
	"darwin/arm64":  {"uv-aarch64-apple-darwin.tar.gz", "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1"},
	"linux/amd64":   {"uv-x86_64-unknown-linux-musl.tar.gz", "faea6f7a44be208b108a0356a889cad02491e558920276c8622cf8c9d2caca08"},
	"linux/arm64":   {"uv-aarch64-unknown-linux-musl.tar.gz", "b2e6fd5c9810c7a510850c23d53b673c46c38cbdf88c20c20a4e2f2fcc6c699c"},
}

// The version, 64 bit, and the parts that make an environment, which Debian and Ubuntu keep in a package of its own.
const fits = `import sys, venv, ensurepip; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 14) and sys.maxsize > 2 ** 32))`

func exe(name string) string {
	if runtime.GOOS == "windows" {
		return name + ".exe"
	}
	return name
}

// works: this command is a Python that Aushank can use. The stub of the Microsoft Store has the name python but runs nothing, so it fails here.
func works(cmd []string) bool {
	c := exec.Command(cmd[0], append(append([]string{}, cmd[1:]...), "-c", fits)...)
	if err := c.Start(); err != nil {
		return false
	}
	done := make(chan error, 1)
	go func() { done <- c.Wait() }()
	select {
	case err := <-done:
		return err == nil
	case <-time.After(20 * time.Second):
		_ = c.Process.Kill()
		return false
	}
}

// find takes the Python that an earlier start put into the folder of Aushank, or else one of this computer.
func find(base string) []string {
	if own := ownPython(base); own != "" && works([]string{own}) {
		return []string{own}
	}
	var tries [][]string
	if runtime.GOOS == "windows" {
		for _, v := range []string{"3.13", "3.12", "3.14", "3.11", "3.10"} {
			tries = append(tries, []string{"py", "-" + v})
		}
	} else {
		for _, v := range []string{"3.13", "3.12", "3.14", "3.11", "3.10"} {
			tries = append(tries, []string{"python" + v})
		}
	}
	tries = append(tries, []string{"python3"}, []string{"python"})
	for _, t := range tries {
		p, err := exec.LookPath(t[0])
		if err != nil {
			continue
		}
		if runtime.GOOS == "darwin" && p == "/usr/bin/python3" && exec.Command("xcode-select", "-p").Run() != nil {
			continue // without the developer tools this name only opens a window that offers them
		}
		if cmd := append([]string{p}, t[1:]...); works(cmd) {
			return cmd
		}
	}
	return nil
}

func ownPython(base string) string {
	pattern := filepath.Join(base, "python", "cpython-"+uvPython+"*", "bin", "python"+uvPython)
	if runtime.GOOS == "windows" {
		pattern = filepath.Join(base, "python", "cpython-"+uvPython+"*", "python.exe")
	}
	found, _ := filepath.Glob(pattern)
	if len(found) == 0 {
		return ""
	}
	return found[len(found)-1]
}

// unpack takes the one program uv out of the archive. No path of the archive is ever used.
func unpack(name string, data []byte) ([]byte, error) {
	if strings.HasSuffix(name, ".zip") {
		z, err := zip.NewReader(bytes.NewReader(data), int64(len(data)))
		if err != nil {
			return nil, err
		}
		for _, f := range z.File {
			if filepath.Base(f.Name) == "uv.exe" {
				r, err := f.Open()
				if err != nil {
					return nil, err
				}
				defer r.Close()
				return io.ReadAll(r)
			}
		}
		return nil, errors.New("uv is not in the archive")
	}
	g, err := gzip.NewReader(bytes.NewReader(data))
	if err != nil {
		return nil, err
	}
	for t := tar.NewReader(g); ; {
		h, err := t.Next()
		if err != nil {
			return nil, errors.New("uv is not in the archive")
		}
		if h.Typeflag == tar.TypeReg && strings.HasSuffix(h.Name, "/uv") {
			return io.ReadAll(t)
		}
	}
}

// bring installs Python into the folder of Aushank and gives its path.
func bring(base string) (string, error) {
	file, ok := uvFiles[runtime.GOOS+"/"+runtime.GOARCH]
	if !ok {
		return "", errors.New("there is no ready Python for this kind of computer")
	}
	if m, _ := filepath.Glob("/lib/ld-musl-*"); len(m) > 0 && runtime.GOOS == "linux" {
		return "", errors.New("this Linux uses musl (Alpine and others), and one of the libraries has no ready-made package for it. Use a Linux with glibc")
	}
	url := "https://github.com/astral-sh/uv/releases/download/" + uvVersion + "/" + file[0]
	fmt.Println("This computer has no Python 3.10 to 3.14. Aushank gets one for itself, once:")
	fmt.Println("  1. the program uv " + uvVersion + " from " + url)
	fmt.Println("  2. with it Python " + uvPython + ", also from github.com")
	fmt.Println("  Both go to " + base + " and nowhere else. No administrator is needed.")
	var err error
	if err = os.MkdirAll(base, 0o755); err != nil {
		return "", fmt.Errorf("the folder %s cannot be written. Copy Aushank to a folder of your own, or set AUSHANK_HOME", base)
	}
	uv := filepath.Join(base, exe("uv-"+uvVersion))
	if exec.Command(uv, "--version").Run() != nil {
		fmt.Println("Fetching uv ...")
		data, err := fetch(url)
		if err != nil {
			return "", fmt.Errorf("uv could not be fetched. Is this computer online? (%v)", err)
		}
		sum := sha256.Sum256(data)
		if got := hex.EncodeToString(sum[:]); got != file[1] {
			return "", fmt.Errorf("the file of uv is not the one we expect (SHA-256 %s). Nothing was run. Try again on another network", got)
		}
		program, err := unpack(file[0], data)
		if err != nil {
			return "", err
		}
		if err := os.WriteFile(uv+".part", program, 0o755); err != nil {
			return "", err
		}
		if err := os.Rename(uv+".part", uv); err != nil {
			return "", err
		}
	}
	fmt.Println("Installing Python " + uvPython + " ...")
	settings := append(os.Environ(), "UV_NO_CONFIG=1", "UV_CACHE_DIR="+filepath.Join(base, "uv-cache"), "UV_PYTHON_INSTALL_DIR="+filepath.Join(base, "python"), "UV_PYTHON_INSTALL_REGISTRY=0",
		"UV_PYTHON_INSTALL_MIRROR=https://github.com/astral-sh/python-build-standalone/releases/download")
	for _, more := range [][]string{nil, {"UV_SYSTEM_CERTS=true"}} { // the second try takes the certificates of this computer, for networks of companies
		c := exec.Command(uv, "--quiet", "python", "install", "--no-bin", uvPython)
		c.Env, c.Stdout, c.Stderr = append(settings, more...), os.Stdout, os.Stderr
		if err = c.Run(); err == nil {
			break
		}
	}
	if err != nil {
		return "", fmt.Errorf("Python could not be installed. Is this computer online? (%v)", err)
	}
	_ = os.RemoveAll(filepath.Join(base, "uv-cache"))
	own := ownPython(base)
	if own == "" || !works([]string{own}) {
		return "", errors.New("the new Python does not run on this computer")
	}
	return own, nil
}

func folder() (string, error) {
	me, err := os.Executable()
	if err != nil {
		return "", err
	}
	if real, err := filepath.EvalSymlinks(me); err == nil {
		me = real
	}
	at := filepath.Dir(me)
	for _, d := range []string{at, filepath.Dir(at)} {
		if _, err := os.Stat(filepath.Join(d, "launch.py")); err == nil {
			return d, nil
		}
	}
	return "", errors.New("the files of Aushank are not beside this program. Extract the whole ZIP first, then start it from the new folder")
}

func start(args []string) (int, error) {
	root, err := folder()
	if err != nil {
		return 1, err
	}
	base := os.Getenv("AUSHANK_HOME")
	if base == "" {
		base = filepath.Join(root, ".aushank")
	}
	if base, err = filepath.Abs(base); err != nil {
		return 1, err
	}
	python := find(base)
	if python == nil {
		own, err := bring(base)
		if err != nil {
			return 1, fmt.Errorf("%w.\nOr install Python 3.13 from https://www.python.org/downloads/ yourself, and start again", err)
		}
		python = []string{own}
	}
	return hand(append(append(python, filepath.Join(root, "launch.py")), args...), root)
}

func main() {
	code, err := start(os.Args[1:])
	if err != nil {
		fmt.Fprintf(os.Stderr, "\nAushank did not start: %v.\n", err)
	}
	if code != 0 && runtime.GOOS == "windows" && os.Getenv("AUSHANK_NO_PAUSE") == "" {
		fmt.Print("\nPress Enter to close this window. ") // a double click would close it at once, and nobody could read why
		_, _ = bufio.NewReader(os.Stdin).ReadString('\n')
	}
	os.Exit(code)
}
