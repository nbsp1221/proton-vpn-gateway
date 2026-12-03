package gateway

import (
	"encoding/json"
	"net/http"
	"net/url"
	"sort"
	"strings"
	"sync"
	"sync/atomic"

	"github.com/go-chi/chi/v5"
	"github.com/go-chi/chi/v5/middleware"
	"github.com/nbsp1221/proton-vpn-gateway/web"
)

func writeJSONResponse(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(v)
}

func router(initial *controller, pass string) http.Handler {
	var current atomic.Pointer[controller]
	current.Store(initial)
	var setupLock sync.Mutex
	r := chi.NewRouter()
	console := newConsoleAuth(pass)
	r.Use(middleware.Recoverer)
	r.Use(func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
			w.Header().Set("Cache-Control", "no-store")
			w.Header().Set("X-Content-Type-Options", "nosniff")
			w.Header().Set("Referrer-Policy", "no-referrer")
			w.Header().Set("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
			if q.Method == "GET" && q.URL.Path == "/healthz" {
				w.Write([]byte("OK"))
				return
			}
			if q.Method == "POST" {
				if q.Header.Get("X-Gateway-Request") != "1" {
					http.Error(w, "Missing request header", 403)
					return
				}
				if o := q.Header.Get("Origin"); o != "" {
					v, e := url.Parse(o)
					if e != nil || v.Host != q.Host {
						http.Error(w, "Cross-origin request", 403)
						return
					}
				}
			}
			next.ServeHTTP(w, q)
		})
	})
	r.Use(console.sessions.LoadAndSave)
	r.Use(console.protect)
	r.Get("/api/session", func(w http.ResponseWriter, q *http.Request) {
		writeJSONResponse(w, map[string]bool{"unlocked": console.sessions.GetBool(q.Context(), "unlocked")})
	})
	r.Post("/api/session/login", console.login)
	r.Post("/api/session/logout", console.logout)
	r.Get("/api/tailnet", tailnetStatus)
	r.Get("/api/proton", func(w http.ResponseWriter, q *http.Request) {
		var info struct {
			Account  string `json:"account"`
			SignedIn bool   `json:"signed_in"`
		}
		if e := runProton("account", nil, &info); e != nil {
			http.Error(w, "Could not read the saved Proton session", 503)
			return
		}
		writeJSONResponse(w, info)
	})
	protonSignIn := func(w http.ResponseWriter, q *http.Request) {
		if !setupLock.TryLock() {
			http.Error(w, "Setup is in progress", 409)
			return
		}
		defer setupLock.Unlock()
		c := current.Load()
		reconnect := q.URL.Path == "/api/proton/reconnect"
		if reconnect != (c != nil) {
			http.Error(w, "Gateway configuration has changed. Refresh Settings.", 409)
			return
		}
		if !secureBrowserOrigin(q) {
			http.Error(w, "Open setup over HTTPS or an SSH tunnel to localhost", 403)
			return
		}
		var form struct {
			Username string `json:"username"`
			Password string `json:"password"`
			Code     string `json:"code"`
			Country  string `json:"country"`
		}
		if e := json.NewDecoder(http.MaxBytesReader(w, q.Body, 8192)).Decode(&form); e != nil || strings.TrimSpace(form.Username) == "" || form.Password == "" || (form.Country != "" && len(form.Country) != 2) {
			http.Error(w, "Enter account, password and a two-letter country code", 400)
			return
		}
		op := "web-signin"
		if reconnect {
			if !c.op.TryLock() {
				http.Error(w, "Gateway busy; retry shortly", 409)
				return
			}
			defer c.op.Unlock()
			op = "web-reconnect"
		}
		var result string
		if e := runProton(op, form, &result); e != nil {
			http.Error(w, "Proton sign-in failed. Check the account details and try again.", 502)
			return
		}
		if result != "ready" {
			if result == "different_account" {
				http.Error(w, "Use the Proton account linked to this gateway.", 422)
			} else if result == "twofa" {
				http.Error(w, "Enter a current authenticator code and submit again.", 422)
			} else {
				http.Error(w, "Proton declined the sign-in.", 422)
			}
			return
		}
		if reconnect {
			w.WriteHeader(204)
			return
		}
		if e := initializeCountry(strings.ToUpper(form.Country)); e != nil {
			http.Error(w, e.Error(), 503)
			return
		}
		c, e := newController()
		if e != nil {
			http.Error(w, "Could not open initialized configuration", 500)
			return
		}
		current.Store(c)
		go c.loop()
		w.WriteHeader(204)
	}
	r.Post("/api/setup", protonSignIn)
	r.Post("/api/proton/reconnect", protonSignIn)
	r.With(func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
			if current.Load() == nil {
				http.Error(w, "Complete initial setup", 409)
				return
			}
			next.ServeHTTP(w, q)
		})
	}).Group(func(r chi.Router) {
		r.Get("/api/status", func(w http.ResponseWriter, q *http.Request) {
			c := current.Load()
			c.mu.RLock()
			s := c.status
			// A stored WireGuard profile can outlive its entry in the latest catalog.
			var load *int
			for _, candidate := range c.cat.Nodes {
				if sameServer(candidate, s.Active) {
					value := candidate.Load
					load = &value
					break
				}
			}
			c.mu.RUnlock()
			s.Egress = observedEgress()
			writeJSONResponse(w, struct {
				Status
				ActiveLoad *int `json:"active_load"`
			}{s, load})
		})
		r.Get("/api/servers", func(w http.ResponseWriter, q *http.Request) {
			cc := q.URL.Query().Get("country")
			c := current.Load()
			c.mu.RLock()
			nodes := c.cat.Nodes
			c.mu.RUnlock()
			counts := map[string]int{}
			rows := []Node{}
			seen := map[string]bool{}
			for _, n := range nodes {
				if seen[n.Name] {
					continue
				}
				seen[n.Name] = true
				counts[n.Country]++
				if cc == n.Country {
					rows = append(rows, n)
				}
			}
			countries := make([]string, 0, len(counts))
			for v := range counts {
				countries = append(countries, v)
			}
			sort.Strings(countries)
			writeJSONResponse(w, map[string]any{"countries": countries, "servers": rows})
		})
		r.Post("/api/power", func(w http.ResponseWriter, q *http.Request) {
			var in powerUpdate
			if json.NewDecoder(http.MaxBytesReader(w, q.Body, 1024)).Decode(&in) != nil || (in.VPN == nil && in.BlockWhenOff == nil) {
				http.Error(w, "Invalid power policy", 400)
				return
			}
			c := current.Load()
			if !c.op.TryLock() {
				http.Error(w, "Gateway busy; retry shortly", 409)
				return
			}
			defer c.op.Unlock()
			if in.ExpectedBlockWhenOff != nil && *in.ExpectedBlockWhenOff != c.status.Power.BlockWhenOff {
				http.Error(w, "The block-when-off setting changed. Review the current setting and try again.", http.StatusConflict)
				return
			}
			p := in.merge(c.status.Power)
			if err := c.changePower(p); err != nil {
				c.setMessage(err.Error())
				http.Error(w, err.Error(), 503)
				return
			}
			if p.VPN {
				c.setMessage("")
				go c.tick(false)
			}
			w.WriteHeader(204)
		})
		r.Post("/api/policy", func(w http.ResponseWriter, q *http.Request) {
			c := current.Load()
			var p Policy
			if e := json.NewDecoder(http.MaxBytesReader(w, q.Body, 2048)).Decode(&p); e != nil || len(p.Country) != 2 || len(p.Server) > 80 {
				http.Error(w, "Invalid policy", 400)
				return
			}
			if !c.op.TryLock() {
				http.Error(w, "Gateway busy; retry shortly", 409)
				return
			}
			defer c.op.Unlock()
			if c.invalidPower || !c.status.Power.VPN {
				http.Error(w, "Turn on the VPN before applying a route", 409)
				return
			}
			if _, e := c.choose(p, false); e != nil {
				http.Error(w, e.Error(), 422)
				return
			}
			if e := c.selectNode(p, true, false); e != nil {
				c.setMessage(e.Error())
				http.Error(w, e.Error(), 503)
				return
			}
			c.setMessage("")
			w.WriteHeader(204)
		})
	})
	r.Handle("/*", http.FileServer(http.FS(web.Assets())))
	return r
}
