//go:build !windows

package main

import (
	"strings"
	"time"

	"go.bug.st/serial"
)

func openSerial(port string, baud int) (serialDevice, error) {
	mode := &serial.Mode{
		BaudRate: baud, DataBits: 8, Parity: serial.NoParity, StopBits: serial.OneStopBit,
		InitialStatusBits: &serial.ModemOutputBits{DTR: true, RTS: true},
	}
	if strings.HasPrefix(port, "/dev/pts/") {
		// Pseudoterminals do not expose modem-control signals.
		mode.InitialStatusBits = nil
	}
	device, err := serial.Open(port, mode)
	if err != nil {
		return nil, err
	}
	if err := device.SetReadTimeout(160 * time.Millisecond); err != nil {
		device.Close()
		return nil, err
	}
	return device, nil
}
