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

// The controller prepares and tests the candidate proxy before admitting peers.
// Periodic verification leaves an already verified, healthy path undisturbed.
func switchMode(active, request string, apply func(string) error) (string, error) {
	switch request {
	case "prepare":
		if (active == "vpn" || active == "checking") && apply("ready") == nil {
			return active, nil
		}
		return "checking", apply("checking")
	case "vpn":
		if active != "checking" && active != "vpn" {
			return active, errors.New("VPN path has not been prepared")
		}
		if err := apply("ready"); err != nil {
			return active, err
		}
		if active == "checking" {
			return "vpn", apply("admit")
		}
	case "direct":
		if active == "direct" {
			return active, apply("repair")
		}
		return "direct", apply("direct")
	case "blocked":
		if active != "blocked" {
			return "blocked", apply("blocked")
		}
	default:
		return active, errors.New("Invalid mode")
	}
	return active, nil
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
		mode := active
		if mode == "checking" {
			mode = "blocked"
		} else if (mode == "direct" || mode == "vpn") && apply("ready") != nil {
			mode = "unknown"
		}
		io.WriteString(w, mode)
	})
	mux.HandleFunc("PUT /mode/{mode}", func(w http.ResponseWriter, r *http.Request) {
		mode := r.PathValue("mode")
		if mode != "prepare" && mode != "vpn" && mode != "direct" && mode != "blocked" {
			http.Error(w, "Invalid mode", 400)
			return
		}
		mu.Lock()
		defer mu.Unlock()
		next, err := switchMode(active, mode, apply)
		if err != nil {
			log.Printf("Cannot apply %s: %v", mode, err)
			active = "unknown"
			if apply("blocked") == nil {
				active = "blocked"
			}
			http.Error(w, "Egress switch failed", 503)
			return
		}
		active = next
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
