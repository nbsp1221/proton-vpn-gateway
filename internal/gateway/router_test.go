package gateway

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestStaleVPNOffLeavesPolicyUnchanged(t *testing.T) {
	for _, expectedBlock := range []bool{true, false} {
		saved := Power{VPN: true, BlockWhenOff: !expectedBlock}
		c := controller{needsInitialBlock: true, status: Status{Power: saved}}
		body := fmt.Sprintf(`{"vpn":false,"expected_block_when_off":%t}`, expectedBlock)
		req := httptest.NewRequest(http.MethodPost, "http://localhost/api/power", strings.NewReader(body))
		req.Header.Set("Origin", "http://localhost")
		req.Header.Set("X-Gateway-Request", "1")
		req.Header.Set("Authorization", "Bearer test-password")
		w := httptest.NewRecorder()
		router(&c, "test-password").ServeHTTP(w, req)
		if w.Code != http.StatusConflict || c.status.Power != saved || !c.needsInitialBlock {
			t.Fatalf("expected block=%t: status=%d, policy=%+v, pending block=%t",
				expectedBlock, w.Code, c.status.Power, c.needsInitialBlock)
		}
	}
}

func TestNewGatewaySetup(t *testing.T) {
	h := router(nil, "test-password")
	cases := []struct {
		method, path, origin string
		authenticated        bool
		status               int
	}{
		{"GET", "/", "", false, 200},
		{"GET", "/", "", true, 200},
		{"GET", "/api/status", "", true, 409},
		{"POST", "/api/setup", "http://127.0.0.1:9180", false, 401},
		{"POST", "/api/setup", "http://elsewhere.invalid", true, 403},
		{"POST", "/api/setup", "http://127.0.0.1:9180", true, 400},
	}
	for _, testcase := range cases {
		req := httptest.NewRequest(testcase.method, "http://127.0.0.1:9180"+testcase.path, strings.NewReader("{}"))
		if testcase.authenticated {
			req.Header.Set("Authorization", "Bearer test-password")
		}
		req.Header.Set("Origin", testcase.origin)
		req.Header.Set("X-Gateway-Request", "1")
		res := httptest.NewRecorder()
		h.ServeHTTP(res, req)
		if res.Code != testcase.status {
			t.Errorf("%s %s expected %d, got %d", testcase.method, testcase.path, testcase.status, res.Code)
		}
		if testcase.path == "/" && res.Code == http.StatusOK && !strings.Contains(res.Body.String(), `<div id="root">`) {
			t.Error("missing React application shell")
		}
	}
}

func TestStatusShowsCurrentCatalogLoad(t *testing.T) {
	active := Node{Name: "KR#13", Endpoint: "192.0.2.1", Load: 80}
	for _, tc := range []struct {
		name  string
		row   Node
		known bool
	}{
		{"zero is a valid load", Node{Name: active.Name, Endpoint: active.Endpoint, Load: 0}, true},
		{"another logical server shares the endpoint", Node{Name: "KR#14", Endpoint: active.Endpoint, Load: 12}, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			c := controller{cat: Catalog{Nodes: []Node{tc.row}}, status: Status{Active: active}}
			r := httptest.NewRequest("GET", "/api/status", nil)
			r.Header.Set("Authorization", "Bearer test-password")
			w := httptest.NewRecorder()
			router(&c, "test-password").ServeHTTP(w, r)
			var result map[string]json.RawMessage
			if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &result) != nil {
				t.Fatal("invalid status response")
			}
			want := "null"
			if tc.known {
				want = "0"
			}
			if string(result["active_load"]) != want {
				t.Fatalf("active_load = %s, want %s", result["active_load"], want)
			}
		})
	}
}
