package main

import (
	"log"
	"os"
	"syscall"

	"github.com/nbsp1221/proton-vpn-gateway/internal/gateway"
)

func main() {
	syscall.Umask(0077)
	if err := gateway.Run(os.Args[1:]); err != nil {
		log.Fatal(err)
	}
}
