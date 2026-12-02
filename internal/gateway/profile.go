package gateway

import (
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"strings"
)

type Record struct {
	Node    Node
	Expiry  int64
	Private string `json:"-"`
}

func wgAddresses() string { return env("WG_ADDRESSES", "10.2.0.2/32,2a07:b944::2:2/128") }

func saveProfile(r Record) error {
	if net.ParseIP(r.Node.Endpoint) == nil {
		return errors.New("invalid endpoint")
	}
	for _, k := range []string{r.Private, r.Node.PublicKey} {
		key, e := base64.StdEncoding.DecodeString(k)
		if e != nil || len(key) != 32 {
			return errors.New("invalid WireGuard key")
		}
	}
	for _, a := range strings.Split(wgAddresses(), ",") {
		if _, _, e := net.ParseCIDR(strings.TrimSpace(a)); e != nil {
			return e
		}
	}
	meta, e := json.Marshal(r)
	if e != nil {
		return e
	}
	s := fmt.Sprintf("# gateway-record %s\n[Interface]\nPrivateKey = %s\nAddress = %s\n\n[Peer]\nPublicKey = %s\nAllowedIPs = 0.0.0.0/0, ::/0\nEndpoint = %s:51820\n", base64.StdEncoding.EncodeToString(meta), r.Private, wgAddresses(), r.Node.PublicKey, r.Node.Endpoint)
	return writeFileAtomic(shared+"/wg0.conf", []byte(s))
}

func readProfile() (Record, error) {
	var r Record
	b, e := os.ReadFile(shared + "/wg0.conf")
	if e != nil {
		return r, e
	}
	for _, l := range strings.Split(string(b), "\n") {
		if v, ok := strings.CutPrefix(l, "# gateway-record "); ok {
			j, e := base64.StdEncoding.DecodeString(v)
			if e != nil {
				return r, e
			}
			if e = json.Unmarshal(j, &r); e != nil {
				return r, e
			}
		}
		if v, ok := strings.CutPrefix(l, "PrivateKey = "); ok {
			r.Private = v
		}
	}
	if r.Private == "" || r.Node.Name == "" {
		return r, errors.New("invalid bootstrap profile")
	}
	return r, nil
}
