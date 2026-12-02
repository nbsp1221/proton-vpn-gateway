package gateway

import (
	"net"
	"net/http"
	"path/filepath"
	"testing"
	"time"
)

func TestInvalidPowerMessageAfterSwitchRecovery(t *testing.T) {
	original := switchSocket
	switchSocket = filepath.Join(t.TempDir(), "switch.sock")
	t.Cleanup(func() { switchSocket = original })
	c := controller{invalidPower: true, needsInitialBlock: true}
	c.tick(false)
	if c.status.Message != "Egress switch unavailable" {
		t.Fatalf("switch outage: %q", c.status.Message)
	}

	listener, err := net.Listen("unix", switchSocket)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { listener.Close() })
	go http.Serve(listener, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPut || r.URL.Path != "/mode/blocked" {
			t.Errorf("unexpected switch request: %s %s", r.Method, r.URL.Path)
		}
		w.WriteHeader(http.StatusNoContent)
	}))

	c.tick(false)
	if c.needsInitialBlock || !c.invalidPower || c.status.Message != invalidPowerMessage {
		t.Fatalf("after switch recovery: pending block=%t, invalid policy=%t, message=%q",
			c.needsInitialBlock, c.invalidPower, c.status.Message)
	}
}

func TestFailureRequiresDifferentEndpointInSelectedCountry(t *testing.T) {
	old := Node{Name: "A", Country: "KR", Endpoint: "192.0.2.1"}
	rows := []Node{{Name: "other country", Country: "JP", Endpoint: "192.0.2.3"}, old, {Name: "same machine", Country: "KR", Endpoint: old.Endpoint}, {Name: "alternate", Country: "KR", Endpoint: "192.0.2.2"}}
	c := controller{cat: Catalog{Nodes: rows}, active: Record{Node: old}, bad: map[string]time.Time{}}
	got, err := c.choose(Policy{Country: "KR"}, true)
	if err != nil || got.Name != "alternate" {
		t.Fatalf("unexpected candidate %v, %v", got, err)
	}
	c.bad[got.Endpoint] = time.Now().Add(time.Minute)
	if _, err = c.choose(Policy{Country: "KR"}, true); err == nil {
		t.Fatal("same endpoint or country fallback")
	}
}

func TestExplicitPinIsNotReplaced(t *testing.T) {
	c := controller{cat: Catalog{Nodes: []Node{{Name: "lower", Country: "JP", Load: 5}, {Name: "pinned", Country: "JP", Load: 30}}}}
	n, e := c.choose(Policy{Country: "JP", Server: "pinned"}, false)
	if e != nil || n.Name != "pinned" {
		t.Fatal(n, e)
	}
}
