package gateway

import (
	"errors"
	"fmt"
	"net/http"
	"os"
	"strings"
	"syscall"
	"time"
)

// Run executes the gateway command with the arguments following the program name.
func Run(args []string) error {
	op := "serve"
	if len(args) > 0 {
		op = args[0]
	}
	if op == "admin-token" {
		b, e := os.ReadFile(state + "/admin")
		if e == nil {
			fmt.Println(strings.TrimSpace(string(b)))
		}
		return e
	}
	lock, e := os.OpenFile(state+"/lock", os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return e
	}
	defer lock.Close()
	if e = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); e != nil {
		return errors.New("state in use; stop the web service before running setup or signin")
	}
	switch op {
	case "setup":
		if len(args) != 2 {
			return errors.New("usage: gateway setup COUNTRY_CODE")
		}
		return setup(strings.ToUpper(args[1]))
	case "signin":
		return signin()
	case "serve":
		var c *controller
		if _, e := os.Stat(shared + "/wg0.conf"); !errors.Is(e, os.ErrNotExist) {
			c, e = newController()
			if e != nil {
				return e
			}
			go c.loop()
		}
		b, e := token(state + "/admin")
		if e != nil || len(b) < 16 {
			return errors.New("missing admin credential")
		}
		s := http.Server{Addr: ":8080", Handler: router(c, strings.TrimSpace(string(b))), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second}
		return s.ListenAndServe()
	default:
		return errors.New("unknown command")
	}
}

func env(k, v string) string {
	if s := os.Getenv(k); s != "" {
		return s
	}
	return v
}
