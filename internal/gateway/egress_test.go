package gateway

import (
	"errors"
	"slices"
	"testing"
)

func TestSwitchAdmission(t *testing.T) {
	for _, tc := range []struct {
		active, request, next string
		ready                 bool
		calls                 []string
	}{
		{"blocked", "prepare", "checking", false, []string{"checking"}},
		{"checking", "vpn", "vpn", true, []string{"ready", "admit"}},
		{"vpn", "prepare", "vpn", true, []string{"ready"}},
		{"vpn", "prepare", "checking", false, []string{"ready", "checking"}},
		{"direct", "direct", "direct", true, []string{"repair"}},
	} {
		t.Run(tc.active+"-"+tc.request, func(t *testing.T) {
			var calls []string
			next, err := switchMode(tc.active, tc.request, func(action string) error {
				calls = append(calls, action)
				if action == "ready" && !tc.ready {
					return errors.New("listener unavailable")
				}
				return nil
			})
			if err != nil || next != tc.next || !slices.Equal(calls, tc.calls) {
				t.Fatalf("next=%s actions=%v err=%v", next, calls, err)
			}
		})
	}
	for _, state := range []string{"blocked", "direct", "unknown"} {
		if _, err := switchMode(state, "vpn", func(action string) error {
			t.Fatalf("unexpected %s from %s", action, state)
			return nil
		}); err == nil {
			t.Fatalf("admitted unverified path from %s", state)
		}
	}
}
