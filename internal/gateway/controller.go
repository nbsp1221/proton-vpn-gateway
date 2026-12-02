package gateway

import (
	"errors"
	"fmt"
	"os"
	"sync"
	"time"
)

const invalidPowerMessage = "Saved VPN policy is invalid. Choose an internet connection to recover."

type Policy struct {
	Country string `json:"country"`
	Server  string `json:"server"`
}

type Status struct {
	Power    Power     `json:"power"`
	Egress   string    `json:"egress"`
	Policy   Policy    `json:"policy"`
	Active   Node      `json:"active"`
	IPv4     string    `json:"ipv4"`
	IPv6     string    `json:"ipv6"`
	Verified time.Time `json:"verified"`
	Updated  time.Time `json:"updated"`
	Message  string    `json:"message"`
	Healthy  bool      `json:"healthy"`
}

type controller struct {
	op                sync.Mutex
	mu                sync.RWMutex
	cat               Catalog
	active            Record
	status            Status
	invalidPower      bool
	needsInitialBlock bool
	recoverCommitted  bool
	cleanupNote       string
	retryAfter        time.Time
	retryDelay        time.Duration
	refreshError      string
	bad               map[string]time.Time
	failures          int
	lastChange        time.Time
	refresh           time.Duration
	apiKey            string
}

func newController() (*controller, error) {
	r, e := readProfile()
	if e != nil {
		return nil, e
	}
	c := &controller{needsInitialBlock: true, active: r, bad: map[string]time.Time{}, refresh: 5 * time.Minute}
	if s := os.Getenv("REFRESH_INTERVAL"); s != "" {
		v, e := time.ParseDuration(s)
		if e != nil || v < time.Minute {
			return nil, errors.New("REFRESH_INTERVAL must be at least 1m")
		}
		c.refresh = v
	}
	if e = readJSON(state+"/policy.json", &c.status.Policy); e != nil {
		return nil, e
	}
	if e = readJSON(state+"/catalog.json", &c.cat); e != nil {
		return nil, e
	}
	key, e := os.ReadFile(state + "/control-key")
	if e != nil {
		return nil, e
	}
	c.apiKey = string(key)
	c.status.Power, e = readPower(state + "/power.json")
	if e != nil {
		c.invalidPower = true
		c.status.Message = invalidPowerMessage
	}
	c.recoverCommitted = c.status.Power.VPN
	c.status.Active = r.Node
	c.status.Updated = c.cat.At
	return c, nil
}

func (c *controller) setMessage(m string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if m == "" {
		m = c.cleanupNote
	}
	c.status.Message = m
}

func (c *controller) loadCatalog() error {
	cat, e := fetchCatalog()
	if e != nil {
		return e
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	c.cat = cat
	c.status.Updated = cat.At
	return nil
}

func sameServer(a, b Node) bool {
	return a.Name == b.Name && a.Endpoint == b.Endpoint && a.Label == b.Label && a.PublicKey == b.PublicKey
}

func (c *controller) choose(p Policy, fault bool) (Node, error) {
	for _, n := range c.cat.Nodes {
		if n.Country != p.Country || p.Server != "" && n.Name != p.Server {
			continue
		}
		if p.Server == "" && (time.Now().Before(c.bad[n.Endpoint]) || fault && n.Endpoint == c.active.Node.Endpoint) {
			continue
		}
		return n, nil
	}
	return Node{}, errors.New("no eligible server for this policy")
}

func (c *controller) commitPolicy(p Policy) error {
	if e := writeJSON(state+"/policy.json", p); e != nil {
		return e
	}
	c.mu.Lock()
	defer c.mu.Unlock()
	c.status.Policy = p
	return nil
}

// Callers serialize selection, verification and rollback using op.
func (c *controller) selectNode(p Policy, manual, fault bool) error {
	if err := c.initializeSwitch(); err != nil {
		return err
	}
	n, e := c.choose(p, fault)
	if e != nil {
		return e
	}
	old := c.active
	if !manual && !fault && old.Node.Country == p.Country && p.Server == "" && time.Until(time.Unix(old.Expiry, 0)) > 24*time.Hour {
		for _, cur := range c.cat.Nodes {
			if sameServer(cur, old.Node) && (cur.Load-n.Load < 15 || time.Since(c.lastChange) < 10*time.Minute) {
				n = cur
				break
			}
		}
	}
	if sameServer(n, old.Node) && time.Until(time.Unix(old.Expiry, 0)) > 24*time.Hour {
		if manual {
			if e = c.check(2); e != nil {
				return e
			}
		}
		c.mu.Lock()
		c.status.Active = n
		c.mu.Unlock()
		if manual {
			return c.commitPolicy(p)
		}
		return nil
	}
	r, e := issueProfile(n)
	if e != nil {
		return e
	}
	if e := setEgress("blocked"); e != nil {
		return e
	}
	// On a timeout the settings may already have reached Gluetun.
	c.mu.Lock()
	c.status.Message = "Verifying new route"
	c.status.Healthy = false
	c.status.IPv4 = ""
	c.status.IPv6 = ""
	c.mu.Unlock()
	var ip4, ip6 string
	e = c.apply(r)
	if e == nil {
		ip4, ip6, e = verify(5)
	}
	if e == nil {
		e = saveProfile(r)
	}
	if e == nil {
		e = c.commitPolicy(p)
	}
	if e != nil {
		if closeErr := setEgress("blocked"); closeErr != nil {
			c.recoverCommitted = true
			return closeErr
		}
		c.bad[n.Endpoint] = time.Now().Add(3 * time.Minute)
		rollback := c.apply(old)
		if rollback == nil {
			rollback = c.check(8)
		}
		if rollback == nil {
			rollback = saveProfile(old)
		}
		if rollback != nil {
			c.recoverCommitted = true
			return fmt.Errorf("%w; previous route could not be verified", e)
		}
		return fmt.Errorf("%w; restored previous route", e)
	}
	c.active = r
	c.lastChange = time.Now()
	c.failures = 0
	c.retryDelay = 0
	c.retryAfter = time.Time{}
	c.mu.Lock()
	c.status.Active = n
	c.status.Healthy = true
	c.status.Verified = time.Now().UTC()
	c.status.IPv4 = ip4
	c.status.IPv6 = ip6
	c.status.Message = ""
	c.mu.Unlock()
	if err := runProton("prune", []string{old.Private, r.Private}, nil); err != nil {
		c.cleanupNote = "Route verified; certificate cleanup pending"
	} else {
		c.cleanupNote = ""
	}
	return nil
}

// Callers hold op. Keep the management listener available while the switch starts.
func (c *controller) initializeSwitch() error {
	if !c.needsInitialBlock {
		return nil
	}
	if err := setEgress("blocked"); err != nil {
		return err
	}
	c.needsInitialBlock = false
	return nil
}

func (c *controller) tick(refresh bool) {
	c.op.Lock()
	defer c.op.Unlock()
	if err := c.initializeSwitch(); err != nil {
		c.setMessage(err.Error())
		return
	}
	if c.invalidPower {
		if err := setEgress("blocked"); err != nil {
			c.setMessage(err.Error())
		} else {
			c.setMessage(invalidPowerMessage)
		}
		return
	}
	if !c.status.Power.VPN {
		if err := c.off(c.status.Power); err != nil {
			c.setMessage(err.Error())
		}
		return
	}
	if c.recoverCommitted {
		if err := setEgress("blocked"); err != nil {
			c.setMessage(err.Error())
			return
		}
		if err := c.tunnel("running"); err != nil {
			c.setMessage(err.Error())
			return
		}
		if err := c.apply(c.active); err != nil {
			c.setMessage("Retrying committed route: " + err.Error())
			return
		}
		// The API accepted the persisted profile. Ordinary health checks now determine
		// whether to retain a pin or fail over to another physical endpoint.
		c.recoverCommitted = false
	}
	if refresh {
		if err := c.loadCatalog(); err != nil {
			c.refreshError = err.Error() + "; cached catalog retained"
		} else {
			c.refreshError = ""
		}
	}
	e := c.check(1)
	if e == nil {
		c.failures = 0
		c.retryDelay = 0
		c.retryAfter = time.Time{}
	} else {
		c.failures++
		c.setMessage(e.Error())
	}
	fault := c.failures >= 2
	if fault && c.status.Policy.Server != "" {
		c.setMessage("Pinned server unavailable")
		return
	}
	if e != nil && !fault {
		return
	}
	if refresh && c.refreshError != "" && !fault {
		c.setMessage(c.refreshError)
		return
	}
	if refresh || fault {
		if fault {
			if time.Now().Before(c.retryAfter) {
				return
			}
			c.bad[c.active.Node.Endpoint] = time.Now().Add(3 * time.Minute)
		}
		if e = c.selectNode(c.status.Policy, false, fault); e != nil {
			if fault {
				if c.retryDelay == 0 {
					c.retryDelay = 30 * time.Second
				} else {
					c.retryDelay = min(2*c.retryDelay, 10*time.Minute)
				}
				c.retryAfter = time.Now().Add(c.retryDelay)
			}
			c.setMessage(e.Error())
			return
		}
	}
	if e == nil {
		c.setMessage(c.refreshError)
	}
}

func (c *controller) loop() {
	last := time.Time{}
	for {
		refresh := time.Since(last) >= c.refresh
		c.tick(refresh)
		if refresh {
			last = time.Now()
		}
		time.Sleep(20 * time.Second)
	}
}
