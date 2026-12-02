package gateway

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"

	"github.com/alexedwards/scs/v2"
)

// The installation token persists in the controller volume. Browser sessions
// are revocable, short-lived handles and never contain that token.
type consoleAuth struct {
	sessions *scs.SessionManager
	digest   [32]byte
}

func newConsoleAuth(token string) *consoleAuth {
	digest := sha256.Sum256([]byte(token))
	s := scs.New()
	s.Lifetime = 12 * time.Hour
	s.Cookie.Name = "__Host-pvg-" + hex.EncodeToString(digest[:6])
	s.Cookie.HttpOnly = true
	s.Cookie.Secure = true
	s.Cookie.SameSite = http.SameSiteStrictMode
	s.Cookie.Persist = false
	return &consoleAuth{s, digest}
}

func secureBrowserOrigin(q *http.Request) bool {
	o, err := url.Parse(q.Header.Get("Origin"))
	return err == nil && o.Host == q.Host && (o.Scheme == "https" || o.Scheme == "http" && (o.Hostname() == "localhost" || net.ParseIP(o.Hostname()).IsLoopback()))
}

func (a *consoleAuth) matches(token string) bool {
	got := sha256.Sum256([]byte(token))
	return subtle.ConstantTimeCompare(got[:], a.digest[:]) == 1
}

func (a *consoleAuth) protect(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, q *http.Request) {
		if strings.HasPrefix(q.URL.Path, "/api/") && q.URL.Path != "/api/session/login" && q.URL.Path != "/api/session" {
			bearer, ok := strings.CutPrefix(q.Header.Get("Authorization"), "Bearer ")
			if !a.sessions.GetBool(q.Context(), "unlocked") && !(ok && a.matches(bearer)) {
				http.Error(w, "Console access token required", 401)
				return
			}
		}
		next.ServeHTTP(w, q)
	})
}

func (a *consoleAuth) login(w http.ResponseWriter, q *http.Request) {
	if !secureBrowserOrigin(q) {
		http.Error(w, "Use HTTPS or a loopback SSH forward to unlock the console.", 403)
		return
	}
	var input struct {
		Token string `json:"token"`
	}
	if json.NewDecoder(http.MaxBytesReader(w, q.Body, 1024)).Decode(&input) != nil || !a.matches(strings.TrimSpace(input.Token)) {
		http.Error(w, "Invalid console access token.", 401)
		return
	}
	if err := a.sessions.RenewToken(q.Context()); err != nil {
		http.Error(w, "Could not create session", 500)
		return
	}
	a.sessions.Put(q.Context(), "unlocked", true)
	w.WriteHeader(204)
}

func (a *consoleAuth) logout(w http.ResponseWriter, q *http.Request) {
	if err := a.sessions.Destroy(q.Context()); err != nil {
		http.Error(w, "Could not end session", 500)
		return
	}
	w.WriteHeader(204)
}
