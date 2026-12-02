package gateway

import (
	"context"
	"errors"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"strings"
	"sync"
	"time"
)

const switchSocket = "/run/gateway/switch.sock"

func socketClient(path string) *http.Client {
	return &http.Client{Timeout: 12 * time.Second, Transport: &http.Transport{
		DisableKeepAlives: true,
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "unix", path)
		},
	}}
}

// Only the controller UID can change routes. No network listener or host
// Docker socket is needed for this privileged operation.
func serveEgress() error {
	apply := func(mode string) error {
		cmd := exec.Command("/bin/sh", "/opt/gateway/egress/policy.sh", mode)
		cmd.Stderr = os.Stderr
		return cmd.Run()
	}
	if err := apply("blocked"); err != nil {
		return err
	}
	_ = os.Remove(switchSocket)
	ln, err := net.Listen("unix", switchSocket)
	if err != nil {
		return err
	}
	defer ln.Close()
	if err = os.Chown(switchSocket, 1000, 1000); err != nil {
		return err
	}
	if err = os.Chmod(switchSocket, 0600); err != nil {
		return err
	}
	var mu sync.Mutex
	active := "blocked"
	mux := http.NewServeMux()
	mux.HandleFunc("GET /mode", func(w http.ResponseWriter, _ *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		io.WriteString(w, active)
	})
	mux.HandleFunc("PUT /mode/{mode}", func(w http.ResponseWriter, r *http.Request) {
		mode := r.PathValue("mode")
		if mode != "vpn" && mode != "direct" && mode != "blocked" {
			http.Error(w, "Invalid mode", 400)
			return
		}
		mu.Lock()
		defer mu.Unlock()
		if mode != active {
			if err := apply(mode); err != nil {
				log.Printf("Cannot apply %s: %v", mode, err)
				active = "unknown"
				if err = apply("blocked"); err == nil {
					active = "blocked"
				}
				http.Error(w, "Egress switch failed", 503)
				return
			}
			active = mode
		}
		w.WriteHeader(204)
	})
	return (&http.Server{Handler: mux, ReadHeaderTimeout: 5 * time.Second}).Serve(ln)
}

func setEgress(mode string) error {
	req, err := http.NewRequest("PUT", "http://local/mode/"+mode, nil)
	if err != nil {
		return err
	}
	res, err := socketClient(switchSocket).Do(req)
	if err != nil {
		return errors.New("Egress switch unavailable")
	}
	defer res.Body.Close()
	if res.StatusCode != 204 {
		return errors.New("Could not apply egress policy")
	}
	return nil
}

func observedEgress() string {
	res, err := socketClient(switchSocket).Get("http://local/mode")
	if err != nil {
		return "unknown"
	}
	defer res.Body.Close()
	b, err := io.ReadAll(io.LimitReader(res.Body, 32))
	if err != nil || res.StatusCode != 200 {
		return "unknown"
	}
	return strings.TrimSpace(string(b))
}
