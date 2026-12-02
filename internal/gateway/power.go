package gateway

import (
	"bytes"
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"time"
)

type Power struct {
	VPN          bool `json:"vpn"`
	BlockWhenOff bool `json:"block_when_off"`
}

type powerUpdate struct {
	VPN                  *bool `json:"vpn"`
	BlockWhenOff         *bool `json:"block_when_off"`
	ExpectedBlockWhenOff *bool `json:"expected_block_when_off"`
}

func (u powerUpdate) merge(p Power) Power {
	if u.VPN != nil {
		p.VPN = *u.VPN
	}
	if u.BlockWhenOff != nil {
		p.BlockWhenOff = *u.BlockWhenOff
	}
	return p
}

func readPower(path string) (Power, error) {
	var p struct {
		VPN          *bool `json:"vpn"`
		BlockWhenOff *bool `json:"block_when_off"`
	}
	err := readJSON(path, &p)
	if errors.Is(err, os.ErrNotExist) {
		return Power{VPN: true}, nil
	}
	if err != nil || p.VPN == nil || p.BlockWhenOff == nil {
		return Power{VPN: true, BlockWhenOff: true}, errors.New("Invalid saved VPN policy")
	}
	return Power{*p.VPN, *p.BlockWhenOff}, nil
}

func (c *controller) tunnel(want string) error {
	endpoint := env("GLUETUN_API", "http://gluetun:8000") + "/v1/vpn/status"
	client := http.Client{Timeout: 8 * time.Second}
	req, err := http.NewRequest("GET", endpoint, nil)
	if err != nil {
		return err
	}
	req.Header.Set("X-API-Key", c.apiKey)
	res, err := client.Do(req)
	if err != nil {
		return errors.New("Gluetun control unavailable")
	}
	var state struct{ Status string }
	err = json.NewDecoder(res.Body).Decode(&state)
	res.Body.Close()
	if err == nil && res.StatusCode == 200 && state.Status == want {
		return nil
	}
	b, _ := json.Marshal(map[string]string{"status": want})
	req, err = http.NewRequest("PUT", endpoint, bytes.NewReader(b))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-API-Key", c.apiKey)
	res, err = client.Do(req)
	if err != nil {
		return errors.New("Cannot change Proton tunnel state")
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return errors.New("Gluetun rejected the tunnel state")
	}
	return nil
}

func (c *controller) off(p Power) error {
	mode := "direct"
	if p.BlockWhenOff {
		mode = "blocked"
	}
	if err := setEgress(mode); err != nil {
		return err
	}
	var a, b string
	if mode == "direct" {
		a, b, _ = probeProxy(env("EGRESS_PROXY", "http://egress:8888"))
	}
	c.mu.Lock()
	c.status.Healthy = false
	c.status.IPv4, c.status.IPv6 = a, b
	if a != "" || b != "" {
		c.status.Verified = time.Now().UTC()
	} else {
		c.status.Verified = time.Time{}
	}
	c.mu.Unlock()
	if err := c.tunnel("stopped"); err != nil {
		c.setMessage("Egress policy applied; waiting for Gluetun to stop the tunnel")
	} else {
		c.setMessage("")
	}
	return nil
}

func (c *controller) changePower(p Power) error {
	if err := c.initializeSwitch(); err != nil {
		return err
	}
	if !c.invalidPower && c.status.Power.VPN && p.VPN {
		if err := writeJSON(state+"/power.json", p); err != nil {
			return err
		}
		c.mu.Lock()
		c.status.Power = p
		c.mu.Unlock()
		return nil
	}
	if err := setEgress("blocked"); err != nil {
		return err
	}
	if err := writeJSON(state+"/power.json", p); err != nil {
		return err
	}
	c.invalidPower = false
	c.mu.Lock()
	c.status.Power = p
	c.status.Healthy = false
	c.status.IPv4, c.status.IPv6 = "", ""
	c.status.Verified = time.Time{}
	c.mu.Unlock()
	c.failures = 0
	c.retryDelay = 0
	c.retryAfter = time.Time{}
	if !p.VPN {
		return c.off(p)
	}
	c.recoverCommitted = true
	return nil
}
