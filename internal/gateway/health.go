package gateway

import (
	"bufio"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"
)

func probe() (string, string, error) {
	proxy, e := url.Parse(env("GATEWAY_PROXY", "http://gluetun:8888"))
	if e != nil {
		return "", "", e
	}
	tr := &http.Transport{Proxy: http.ProxyURL(proxy), DisableKeepAlives: true}
	defer tr.CloseIdleConnections()
	cli := http.Client{Transport: tr, Timeout: 5 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	result := make(chan struct {
		i int
		s string
	}, 2)
	for i, addr := range []string{"1.1.1.1", "[2606:4700:4700::1111]"} {
		go func(i int, addr string) {
			s := ""
			defer func() {
				result <- struct {
					i int
					s string
				}{i, s}
			}()
			res, e := cli.Get("https://" + addr + "/cdn-cgi/trace")
			if e != nil {
				return
			}
			defer res.Body.Close()
			if res.StatusCode != 200 {
				return
			}
			sc := bufio.NewScanner(io.LimitReader(res.Body, 8192))
			for sc.Scan() {
				v, ok := strings.CutPrefix(sc.Text(), "ip=")
				if ok {
					ip := net.ParseIP(v)
					if ip != nil && ((i == 0) == (ip.To4() != nil)) {
						s = ip.String()
					}
					return
				}
			}
		}(i, addr)
	}
	var ips [2]string
	for range 2 {
		r := <-result
		ips[r.i] = r.s
	}
	if ips[0] == "" || ips[1] == "" {
		return ips[0], ips[1], errors.New("dual-stack exit verification failed")
	}
	return ips[0], ips[1], nil
}

func verify(tries int) (a, b string, err error) {
	for i := 0; i < tries; i++ {
		if i > 0 {
			time.Sleep(time.Second)
		}
		a, b, err = probe()
		if err == nil {
			break
		}
	}
	return
}

func (c *controller) check(tries int) error {
	a, b, e := verify(tries)
	c.mu.Lock()
	defer c.mu.Unlock()
	c.status.Healthy = e == nil
	c.status.IPv4 = a
	c.status.IPv6 = b
	if e == nil {
		c.status.Verified = time.Now().UTC()
	}
	return e
}
