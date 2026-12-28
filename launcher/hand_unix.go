//go:build !windows

package main

import (
	"errors"
	"os"
	"os/exec"
	"syscall"
)

// hand gives this very process to Python, so that Ctrl+C and the exit code are those of launch.py.
func hand(cmd []string, root string) (int, error) {
	if err := os.Chdir(root); err != nil {
		return 1, err
	}
	return 1, syscall.Exec(cmd[0], cmd, os.Environ())
}

// fetch uses the program curl, which every Mac has and most Linux machines, or wget. That keeps this file small. What comes is compared with its SHA-256 in any case.
func fetch(url string) ([]byte, error) {
	for _, c := range [][]string{{"curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https", "--max-time", "600", url}, {"wget", "-qO-", "--timeout=60", url}} {
		if _, err := exec.LookPath(c[0]); err == nil {
			cmd := exec.Command(c[0], c[1:]...)
			cmd.Stderr = os.Stderr
			return cmd.Output()
		}
	}
	return nil, errors.New("neither curl nor wget is here")
}
