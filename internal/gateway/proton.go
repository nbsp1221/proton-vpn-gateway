package gateway

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"sort"
	"time"
)

type Node struct {
	Name      string `json:"name"`
	Country   string `json:"country"`
	City      string `json:"city"`
	Load      int    `json:"load"`
	Endpoint  string `json:"endpoint"`
	PublicKey string `json:"public_key"`
	Label     string `json:"label"`
}

type Catalog struct {
	At    time.Time
	Nodes []Node
}

func runProton(op string, input, output any) error {
	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()
	c := exec.CommandContext(ctx, "python3", "-B", "/app/proton_client.py", op)
	if input != nil {
		buf, e := json.Marshal(input)
		if e != nil {
			return e
		}
		c.Stdin = bytes.NewReader(buf)
	}
	b, e := c.Output()
	if e != nil {
		return fmt.Errorf("Proton %s failed; check session or connectivity", op)
	}
	if output != nil {
		return json.Unmarshal(b, output)
	}
	return nil
}

func fetchCatalog() (Catalog, error) {
	c := Catalog{At: time.Now().UTC()}
	e := runProton("catalog", nil, &c.Nodes)
	if e != nil {
		return c, e
	}
	if len(c.Nodes) == 0 {
		return c, errors.New("empty catalog")
	}
	sort.Slice(c.Nodes, func(i, j int) bool {
		a, b := c.Nodes[i], c.Nodes[j]
		if a.Load != b.Load {
			return a.Load < b.Load
		}
		if a.Name != b.Name {
			return a.Name < b.Name
		}
		return a.Endpoint < b.Endpoint
	})
	return c, writeJSON(state+"/catalog.json", c)
}

func issueProfile(n Node) (Record, error) {
	var key struct {
		Private string `json:"private_key"`
		Expiry  int64  `json:"expiry"`
	}
	e := runProton("peer", n, &key)
	return Record{n, key.Expiry, key.Private}, e
}

func signin() error {
	c := exec.Command("python3", "-B", "/app/proton_client.py", "signin")
	c.Stdin = os.Stdin
	c.Stdout = os.Stdout
	c.Stderr = os.Stderr
	return c.Run()
}
