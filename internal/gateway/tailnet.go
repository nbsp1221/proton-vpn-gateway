package gateway

import (
	"encoding/json"
	"net"
	"net/http"
	"net/url"
	"strings"
)

func tailnetStatus(w http.ResponseWriter, _ *http.Request) {
	var s struct {
		BackendState, AuthURL string
		Self                  *struct {
			DNSName        string
			TailscaleIPs   []string
			ExitNodeOption bool
		}
	}
	res, err := socketClient("/run/tailscale/tailscaled.sock").Get("http://local-tailscaled.sock/localapi/v0/status?peers=false")
	if err != nil {
		http.Error(w, "Tailscale is starting", 503)
		return
	}
	defer res.Body.Close()
	if res.StatusCode != 200 || json.NewDecoder(res.Body).Decode(&s) != nil {
		http.Error(w, "Tailscale status unavailable", 503)
		return
	}
	link := ""
	if u, e := url.Parse(s.AuthURL); e == nil && u.Scheme == "https" && u.Host == "login.tailscale.com" && u.User == nil {
		link = u.String()
	}
	proxy := ""
	advertised := false
	if s.Self != nil {
		advertised = s.Self.ExitNodeOption
		name := strings.TrimSuffix(s.Self.DNSName, ".")
		if len(s.Self.TailscaleIPs) > 0 {
			name = s.Self.TailscaleIPs[0]
		}
		if name != "" {
			proxy = "http://" + net.JoinHostPort(name, "8888")
		}
	}
	writeJSONResponse(w, map[string]any{"state": s.BackendState, "login_url": link, "proxy": proxy, "exit_available": advertised})
}
