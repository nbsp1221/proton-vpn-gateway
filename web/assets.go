// Package web embeds the production console built by Vite.
package web

import (
	"embed"
	"io/fs"
)

//go:embed dist
var bundle embed.FS

// Assets serves files relative to the Vite output directory.
func Assets() fs.FS {
	files, err := fs.Sub(bundle, "dist")
	if err != nil {
		panic(err)
	}
	return files
}
