package gateway

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"time"
)

func (c *controller) apply(r Record) error {
	payload := map[string]any{
		"wireguard": map[string]string{"private_key": r.Private},
		"provider": map[string]any{
			"server_selection": map[string]any{
				"wireguard": map[string]any{
					"endpoint_ip":   r.Node.Endpoint,
					"endpoint_port": 51820,
					"public_key":    r.Node.PublicKey,
				},
			},
		},
	}
	b, e := json.Marshal(payload)
	if e != nil {
		return e
	}
	req, e := http.NewRequest("PUT", env("GLUETUN_API", "http://gluetun:8000")+"/v1/vpn/settings", bytes.NewReader(b))
	if e != nil {
		return e
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-API-Key", c.apiKey)
	cli := http.Client{Timeout: 20 * time.Second}
	res, e := cli.Do(req)
	if e != nil {
		return errors.New("Gluetun control unreachable")
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return fmt.Errorf("Gluetun rejected settings (%d)", res.StatusCode)
	}
	return nil
}
