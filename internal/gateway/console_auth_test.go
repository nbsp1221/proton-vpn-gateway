package gateway

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestConsoleSession(t *testing.T) {
	h := router(nil, "installation-token")
	call := func(method, path, body, origin string, header bool, cookie *http.Cookie) *httptest.ResponseRecorder {
		q := httptest.NewRequest(method, "https://gateway.test"+path, strings.NewReader(body))
		if origin != "" {
			q.Header.Set("Origin", origin)
		}
		if header {
			q.Header.Set("X-Gateway-Request", "1")
		}
		if cookie != nil {
			q.AddCookie(cookie)
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, q)
		return w
	}
	const origin = "https://gateway.test"
	const good = `{"token":"installation-token"}`
	for _, path := range []string{"/api/status", "/api/servers", "/api/proton", "/api/policy", "/api/setup", "/api/proton/reconnect"} {
		method := "GET"
		if path == "/api/policy" || path == "/api/setup" || path == "/api/proton/reconnect" {
			method = "POST"
		}
		w := call(method, path, "{}", origin, true, nil)
		if w.Code != 401 || w.Header().Get("WWW-Authenticate") != "" {
			t.Fatalf("protected endpoint %s: %d", path, w.Code)
		}
	}
	for _, tc := range []struct {
		body, origin string
		header       bool
		code         int
	}{
		{`{"token":"wrong"}`, origin, true, 401}, {good, "https://other.test", true, 403}, {good, origin, false, 403}, {good, "", true, 403},
	} {
		w := call("POST", "/api/session/login", tc.body, tc.origin, tc.header, nil)
		if w.Code != tc.code || len(w.Result().Cookies()) != 0 {
			t.Fatalf("unexpected sign-in result %d", w.Code)
		}
	}
	login := call("POST", "/api/session/login", good, origin, true, nil)
	cookies := login.Result().Cookies()
	if login.Code != 204 || len(cookies) != 1 {
		t.Fatalf("login: %d", login.Code)
	}
	c := cookies[0]
	if !c.HttpOnly || !c.Secure || c.SameSite != http.SameSiteStrictMode || strings.Contains(c.Value, "installation-token") {
		t.Fatal("invalid session cookie")
	}
	if call("GET", "/api/status", "", "", false, c).Code != 409 {
		t.Fatal("session not recognized")
	}
	if call("POST", "/api/session/logout", "{}", origin, true, c).Code != 204 {
		t.Fatal("logout failed")
	}
	if call("GET", "/api/status", "", "", false, c).Code != 401 {
		t.Fatal("logged-out session accepted")
	}
}
