package main

import (
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"time"
)

// hand runs launch.py and waits. Ctrl+C reaches both: here it is taken and dropped, launch.py closes the app and ends.
func hand(cmd []string, root string) (int, error) {
	signal.Notify(make(chan os.Signal, 1), os.Interrupt)
	c := exec.Command(cmd[0], cmd[1:]...)
	c.Dir, c.Stdin, c.Stdout, c.Stderr = root, os.Stdin, os.Stdout, os.Stderr
	err := c.Run()
	if e := new(exec.ExitError); errors.As(err, &e) {
		return max(e.ExitCode(), 1), nil
	}
	if err != nil {
		return 1, err
	}
	return 0, nil
}

func fetch(url string) ([]byte, error) {
	client := &http.Client{Timeout: 10 * time.Minute}
	r, err := client.Get(url)
	if err != nil {
		return nil, err
	}
	defer r.Body.Close()
	if r.StatusCode != 200 {
		return nil, fmt.Errorf("the server answered %s", r.Status)
	}
	return io.ReadAll(io.LimitReader(r.Body, 80<<20)) // no file of uv is near this size
}
