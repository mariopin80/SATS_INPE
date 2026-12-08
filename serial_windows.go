package main

import (
	"errors"
	"fmt"
	"sync"

	"golang.org/x/sys/windows"
)

type windowsSerial struct {
	handle windows.Handle
	mu     sync.RWMutex
	closed bool
}

func openSerial(port string, baud int) (serialDevice, error) {
	name, err := windows.UTF16PtrFromString(`\\.\` + port)
	if err != nil {
		return nil, err
	}
	handle, err := windows.CreateFile(name, windows.GENERIC_READ|windows.GENERIC_WRITE,
		0, nil, windows.OPEN_EXISTING, windows.FILE_FLAG_OVERLAPPED, 0)
	if err != nil {
		return nil, err
	}
	keep := false
	defer func() {
		if !keep {
			_ = windows.CloseHandle(handle)
		}
	}()
	var mode windows.DCB
	if err := windows.GetCommState(handle, &mode); err != nil {
		return nil, fmt.Errorf("ler parâmetros seriais: %w", err)
	}
	mode.BaudRate = uint32(baud)
	mode.ByteSize, mode.Parity, mode.StopBits = 8, windows.NOPARITY, windows.ONESTOPBIT
	// Binary mode with DTR and RTS asserted. Hardware and software flow control are disabled.
	mode.Flags = 1 | windows.DTR_CONTROL_ENABLE | windows.RTS_CONTROL_ENABLE
	mode.XonChar, mode.XoffChar = 17, 19
	if err := windows.SetCommState(handle, &mode); err != nil {
		return nil, fmt.Errorf("configurar 8N1 e DTR/RTS: %w", err)
	}
	// The finite timeouts also bound close and limit the effect of a stalled driver.
	timeouts := &windows.CommTimeouts{
		ReadIntervalTimeout: ^uint32(0), ReadTotalTimeoutMultiplier: ^uint32(0),
		ReadTotalTimeoutConstant: 160, WriteTotalTimeoutConstant: 400, WriteTotalTimeoutMultiplier: 1,
	}
	if err := windows.SetCommTimeouts(handle, timeouts); err != nil {
		return nil, fmt.Errorf("configurar espera da porta: %w", err)
	}
	keep = true
	return &windowsSerial{handle: handle}, nil
}

func (p *windowsSerial) io(data []byte, operation func(windows.Handle, []byte, *uint32, *windows.Overlapped) error) (int, error) {
	p.mu.RLock()
	defer p.mu.RUnlock()
	if p.closed {
		return 0, errors.New("a porta está fechada")
	}
	event, err := windows.CreateEvent(nil, 1, 0, nil)
	if err != nil {
		return 0, err
	}
	defer windows.CloseHandle(event)
	op := &windows.Overlapped{HEvent: event}
	var done uint32
	err = operation(p.handle, data, &done, op)
	if err == windows.ERROR_IO_PENDING {
		err = windows.GetOverlappedResult(p.handle, op, &done, true)
	}
	return int(done), err
}

func (p *windowsSerial) Read(data []byte) (int, error)  { return p.io(data, windows.ReadFile) }
func (p *windowsSerial) Write(data []byte) (int, error) { return p.io(data, windows.WriteFile) }

func (p *windowsSerial) Close() error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.closed {
		return nil
	}
	p.closed = true
	return windows.CloseHandle(p.handle)
}
