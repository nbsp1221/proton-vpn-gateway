package gateway

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
)

const shared = "/profiles"
const state = "/state"

func writeFileAtomic(path string, data []byte) error {
	f, e := os.CreateTemp(filepath.Dir(path), ".tmp-")
	if e != nil {
		return e
	}
	defer os.Remove(f.Name())
	if _, e = f.Write(data); e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	if err := os.Rename(f.Name(), path); err != nil {
		return err
	}
	d, err := os.Open(filepath.Dir(path))
	if err != nil {
		return err
	}
	defer d.Close()
	return d.Sync()
}

func writeJSON(path string, v any) error {
	b, e := json.Marshal(v)
	if e != nil {
		return e
	}
	return writeFileAtomic(path, b)
}

func readJSON(path string, v any) error {
	b, e := os.ReadFile(path)
	if e != nil {
		return e
	}
	return json.Unmarshal(b, v)
}

func token(path string) (string, error) {
	b, e := os.ReadFile(path)
	if e == nil {
		return strings.TrimSpace(string(b)), nil
	}
	if !errors.Is(e, os.ErrNotExist) {
		return "", e
	}
	buf := make([]byte, 32)
	if _, e = rand.Read(buf); e != nil {
		return "", e
	}
	v := hex.EncodeToString(buf)
	return v, writeFileAtomic(path, []byte(v))
}
