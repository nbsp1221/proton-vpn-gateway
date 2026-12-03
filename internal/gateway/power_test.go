package gateway

import (
	"os"
	"path/filepath"
	"testing"
)

func TestPowerUpdatesPreserveTheOtherSetting(t *testing.T) {
	on, off := true, false
	p := Power{VPN: true}
	p = (powerUpdate{BlockWhenOff: &on}).merge(p)
	p = (powerUpdate{VPN: &off}).merge(p)
	if p.VPN || !p.BlockWhenOff {
		t.Fatal("turning the VPN off lost the separately saved block preference")
	}
	p = (powerUpdate{VPN: &on, BlockWhenOff: &off}).merge(p)
	if !p.VPN || p.BlockWhenOff {
		t.Fatal("full policy updates must remain compatible")
	}
}

func TestPowerPolicyRequiresExplicitOff(t *testing.T) {
	path := filepath.Join(t.TempDir(), "power.json")
	p, err := readPower(path)
	if err != nil || !p.VPN {
		t.Fatal("existing installations must default to protected")
	}
	for _, content := range []string{"null", "{}", `{"block_when_off":false}`, `{"vpn":false}`, "broken"} {
		if err := os.WriteFile(path, []byte(content), 0600); err != nil {
			t.Fatal(err)
		}
		if p, err := readPower(path); err == nil || !p.VPN {
			t.Fatalf("invalid record enabled direct egress: %q", content)
		}
	}
	if err := os.WriteFile(path, []byte(`{"vpn":false,"block_when_off":false}`), 0600); err != nil {
		t.Fatal(err)
	}
	if p, err := readPower(path); err != nil || p.VPN || p.BlockWhenOff {
		t.Fatal("explicit direct mode was lost")
	}
}
