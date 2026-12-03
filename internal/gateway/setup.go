package gateway

import (
	"errors"
	"fmt"
	"os"
)

func setup(country string) error {
	if _, e := os.Stat(shared + "/wg0.conf"); e == nil {
		return errors.New("already configured; use signin to renew login")
	}
	if e := signin(); e != nil {
		return e
	}
	return initializeCountry(country)
}

func initializeCountry(country string) error {
	cat, e := fetchCatalog()
	if e != nil {
		return e
	}
	for _, n := range cat.Nodes {
		if country != "" && n.Country != country {
			continue
		}
		r, e := issueProfile(n)
		if e != nil {
			return e
		}
		t, e := token(state + "/control-key")
		if e != nil {
			return e
		}
		auth := fmt.Sprintf(`[[roles]]
name = "gateway"
routes = ["PUT /v1/vpn/settings", "GET /v1/vpn/status", "PUT /v1/vpn/status"]
auth = "apikey"
apikey = "%s"
`, t)
		if e = writeFileAtomic(shared+"/control.toml", []byte(auth)); e != nil {
			return e
		}
		if _, e = token(state + "/admin"); e != nil {
			return e
		}
		if e = writeJSON(state+"/policy.json", Policy{Country: n.Country}); e != nil {
			return e
		}
		return saveProfile(r)
	}
	return errors.New("no eligible dual-stack servers in country")
}
