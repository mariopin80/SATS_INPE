package main

import (
	"errors"
	"fmt"
	"net/http"
	"regexp"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"time"

	"go.bug.st/serial"
)

type serialDevice interface {
	Read([]byte) (int, error)
	Write([]byte) (int, error)
	Close() error
}

type Session struct {
	port   string
	baud   int
	id     string
	ready  time.Time
	device serialDevice
	closed chan struct{}
}

type PanelStatus struct {
	Connected bool   `json:"connected"`
	Starting  bool   `json:"starting"`
	Uploading bool   `json:"uploading"`
	Port      string `json:"port,omitempty"`
	Baud      int    `json:"baud,omitempty"`
	Error     string `json:"error,omitempty"`
	Session   string `json:"session,omitempty"`
}

type panelRequest struct {
	Action string      `json:"action"`
	Config PanelConfig `json:"config"`
	Text   string      `json:"text"`
}

var endings = map[string]string{"none": "", "lf": "\n", "cr": "\r", "crlf": "\r\n"}
var comPort = regexp.MustCompile(`(?i)^COM[1-9][0-9]{0,4}$`)
var devicePort = regexp.MustCompile(`^/dev/(tty[A-Za-z0-9_.-]+|cu\.[A-Za-z0-9_.-]+|pts/[0-9]+)$`)

func portOK(s string) bool {
	if runtime.GOOS == "windows" {
		return comPort.MatchString(s)
	}
	return devicePort.MatchString(s)
}

func simPort(role string) string { return "SIM-" + strings.ToUpper(role) }

func (a *App) ports(w http.ResponseWriter, r *http.Request) error {
	list, err := serial.GetPortsList()
	if err != nil {
		return fmt.Errorf("não foi possível listar as portas seriais: %w", err)
	}
	list = slices.DeleteFunc(list, func(p string) bool { return !portOK(p) })
	slices.SortFunc(list, func(x, y string) int {
		if comPort.MatchString(x) && comPort.MatchString(y) {
			first, _ := strconv.Atoi(x[3:])
			second, _ := strconv.Atoi(y[3:])
			return first - second
		}
		return strings.Compare(x, y)
	})
	if list == nil {
		list = []string{}
	}
	jsonReply(w, list)
	return nil
}

func (a *App) connected() bool { return len(a.sessions) != 0 }

func (a *App) status() map[string]PanelStatus {
	result := make(map[string]PanelStatus, len(roles))
	for _, role := range roles {
		s := a.sessions[role]
		b := PanelStatus{Error: a.panelErrors[role], Uploading: a.uploadRole == role}
		if s != nil {
			b.Connected = true
			b.Starting = time.Now().Before(s.ready)
			b.Port, b.Baud, b.Session = s.port, s.baud, s.id
		}
		result[role] = b
	}
	return result
}

func (a *App) closePanel(role, reason string) {
	s := a.sessions[role]
	if s == nil {
		return
	}
	delete(a.sessions, role)
	close(s.closed)
	if s.device != nil {
		if err := s.device.Close(); err != nil {
			a.record(role, "SYS", nil, "Falha ao fechar a porta: "+err.Error())
		}
	} else {
		a.simDisconnected(role)
	}
	a.record(role, "SYS", nil, reason)
}

func (a *App) detachAll(reason string) {
	for _, role := range roles {
		a.closePanel(role, reason)
	}
	clear(a.panelErrors)
}

func normalizedConfig(c PanelConfig) (PanelConfig, error) {
	c.Name = field(c.Name, 48)
	c.Port = strings.TrimSpace(c.Port)
	_, ending := endings[c.Ending]
	if !validLabel(c.Name) || !slices.Contains(baudRates, c.Baud) || !ending ||
		(c.Port != "" && !portOK(c.Port) && c.Port != "SIM-OBC" && c.Port != "SIM-PL") {
		return c, bad("Revise o nome, a porta, a velocidade e a terminação do painel.")
	}
	if runtime.GOOS == "windows" && comPort.MatchString(c.Port) {
		c.Port = strings.ToUpper(c.Port)
	}
	return c, nil
}

func (a *App) storePanelConfig(p *Project, role string, c PanelConfig) error {
	old := p.Panels[role]
	if old == c {
		return nil
	}
	p.Panels[role] = c
	if err := a.saveProject(p); err != nil {
		p.Panels[role] = old
		return err
	}
	return nil
}

func (a *App) startPanel(p *Project, role string, c PanelConfig, resumed bool) error {
	run := p.run()
	virtual := run.Mode == "sim"
	if virtual {
		c.Port = simPort(role)
	} else if !portOK(c.Port) {
		return bad("Selecione uma porta serial da placa.")
	}
	if a.matchesOtherPort(role, c.Port) || (a.uploadPort != "" && strings.EqualFold(c.Port, a.uploadPort)) {
		return conflict("A porta está em uso por outro painel ou pela gravação.")
	}
	var dev serialDevice
	if !virtual {
		var err error
		dev, err = openSerial(c.Port, c.Baud)
		if err != nil {
			return conflict(fmt.Sprintf("Não foi possível abrir %s. Confira o cabo, o driver e se outro programa está usando a porta. Detalhe: %s", c.Port, err))
		}
	}
	wait := 1200 * time.Millisecond
	if virtual {
		wait = 350 * time.Millisecond
	}
	s := &Session{
		device: dev, id: newID(), port: c.Port, baud: c.Baud, ready: time.Now().Add(wait), closed: make(chan struct{}),
	}
	a.sessions[role] = s
	delete(a.panelErrors, role)
	detail := fmt.Sprintf("Porta %s aberta em %d baud, 8N1. DTR/RTS ativos; abertura pode reiniciar a placa.", c.Port, c.Baud)
	if virtual {
		detail = fmt.Sprintf("Canal simulado %s aberto.", c.Port)
	}
	if resumed {
		detail = "Reconexão. " + detail
	}
	a.record(role, "SYS", nil, detail)
	// Rows in a previous USB session can include an unfinished text record.
	if virtual {
		a.simConnected(role, s)
	} else {
		go a.readSerial(role, s)
	}
	return nil
}

func (a *App) matchesOtherPort(role, port string) bool {
	for other, s := range a.sessions {
		if other != role && strings.EqualFold(s.port, port) {
			return true
		}
	}
	return false
}

func (a *App) readSerial(role string, s *Session) {
	b := make([]byte, 4096)
	for {
		select {
		case <-s.closed:
			return
		default:
		}
		n, err := s.device.Read(b)
		if n == 0 && err == nil {
			continue
		}
		a.mu.Lock()
		if a.sessions[role] != s {
			a.mu.Unlock()
			return
		}
		if n > 0 {
			a.record(role, "RX", b[:n], "")
		}
		if err != nil {
			msg := "A leitura da porta foi interrompida: " + err.Error()
			a.panelErrors[role] = msg
			a.closePanel(role, msg)
			a.mu.Unlock()
			return
		}
		a.mu.Unlock()
	}
}

func (a *App) panelAction(w http.ResponseWriter, r *http.Request) error {
	var req panelRequest
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	role := r.PathValue("role")
	if !slices.Contains(roles, role) {
		return missing("Painel não encontrado.")
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.activeProject(r.PathValue("id"))
	if err != nil {
		return err
	}
	s := a.sessions[role]
	cfg := p.Panels[role]
	switch req.Action {
	case "configure", "connect":
		if a.uploadRole == role {
			return conflict("Gravação em andamento neste painel.")
		}
		c, err := normalizedConfig(req.Config)
		if err != nil {
			return err
		}
		if p.run().Mode == "sim" {
			// The virtual address is selected by the run, preserving any physical COM.
			c.Port = cfg.Port
		} else if c.Port != "" && !portOK(c.Port) {
			c.Port = ""
		}
		if s != nil && ((p.run().Mode == "real" && !strings.EqualFold(s.port, c.Port)) || s.baud != c.Baud) {
			return conflict("Desconecte o painel para alterar porta ou velocidade.")
		}
		if req.Action == "connect" && s != nil {
			return conflict("O painel já está conectado.")
		}
		if err := a.storePanelConfig(p, role, c); err != nil {
			return err
		}
		if req.Action == "connect" {
			if err := a.startPanel(p, role, c, false); err != nil {
				a.panelErrors[role] = err.Error()
				a.record(role, "SYS", nil, err.Error())
				return err
			}
		}
	case "disconnect":
		a.closePanel(role, "Porta desconectada.")
	case "reset":
		if s == nil || a.uploadRole == role {
			return conflict("Conecte o painel para reiniciar sua porta.")
		}
		a.record(role, "SYS", nil, "Reset solicitado. Reabrindo somente a porta deste painel.")
		port, baud := s.port, s.baud
		a.closePanel(role, "Porta fechada para reset.")
		cfg.Port, cfg.Baud = port, baud
		if err := a.startPanel(p, role, cfg, true); err != nil {
			a.panelErrors[role] = err.Error()
			a.record(role, "SYS", nil, err.Error())
			return err
		}
	case "send":
		if s == nil || a.uploadRole == role || time.Now().Before(s.ready) {
			return conflict("Aguarde a porta ficar disponível para enviar.")
		}
		if len(req.Text) > 4096 {
			return bad("O comando excede 4.096 bytes.")
		}
		ending := endings[cfg.Ending]
		data := []byte(req.Text + ending)
		if len(data) == 0 {
			return bad("Digite um comando para enviar.")
		}
		if s.device != nil {
			n, err := s.device.Write(data)
			if n > 0 {
				a.record(role, "TX", data[:n], "")
			}
			if err != nil || n != len(data) {
				if err == nil {
					err = errors.New("a porta aceitou apenas parte da mensagem")
				}
				msg := "Falha no envio: " + err.Error()
				a.panelErrors[role] = msg
				a.record(role, "SYS", nil, msg)
				return conflict(msg)
			}
		} else {
			a.record(role, "TX", data, "")
			a.simSend(role, req.Text)
		}
	case "clear":
		// Clearing is a browser view operation. The capture resumes unchanged.
	default:
		return bad("Comando de painel inválido.")
	}
	jsonReply(w, map[string]any{
		"config": p.Panels[role], "panels": a.status(), "cursor": a.eventSeq,
	})
	return nil
}

type Simulation struct {
	generation uint64
	obcState   string
	plState    string
	data       int
}

func (a *App) simRX(role, message string) {
	if s := a.sessions[role]; s != nil && s.device == nil {
		a.record(role, "RX", []byte(message+"\r\n"), "")
	}
}

func (a *App) simConnected(role string, s *Session) {
	if role == "obc" {
		a.sim.obcState, a.sim.data = "OCIOSO", 0
	} else {
		a.sim.plState = "PRONTA"
	}
	time.AfterFunc(time.Until(s.ready), func() {
		a.mu.Lock()
		defer a.mu.Unlock()
		if a.sessions[role] != s {
			return
		}
		if role == "obc" {
			a.simRX(role, "SATS OBC I2C: n=iniciar; s=estado")
			a.simRX(role, "OBC: estado="+a.sim.obcState)
		} else {
			a.simRX(role, "SATS PL I2C: endereco 0x13; s=estado")
			a.simRX(role, "PL: estado="+a.sim.plState)
		}
	})
}

func (a *App) simDisconnected(role string) {
	if role == "obc" {
		a.sim.generation++
		a.sim.obcState = "OCIOSO"
	}
	a.sim.plState = "PRONTA"
}

func (a *App) simSend(role, command string) {
	for _, letter := range command {
		switch {
		case (letter == 's' || letter == 'S') && role == "obc":
			a.simRX("obc", fmt.Sprintf("OBC=%s; dadoOBC=%d; recebido=%t", a.sim.obcState, a.sim.data, a.sim.data != 0))
		case letter == 's' || letter == 'S':
			a.simRX("pl", "PL="+a.sim.plState)
		case (letter == 'n' || letter == 'N') && role == "obc":
			if a.sim.obcState != "OCIOSO" {
				a.simRX("obc", "Aguarde o OBC voltar a OCIOSO.")
			} else {
				a.simStart()
			}
		}
	}
}

func (a *App) simStart() {
	a.sim.generation++
	generation := a.sim.generation
	pl := a.sessions["pl"]
	a.sim.obcState, a.sim.data = "AguardaPronto", 0
	a.simRX("obc", "OBC: iniciar -> I2C START")
	a.simRX("obc", "OBC: estado=AguardaPronto")
	if pl != nil {
		a.sim.plState = "ADQUIRINDO"
		a.simRX("pl", "I2C START -> PL: iniciar")
		a.simRX("pl", "PL: estado=ADQUIRINDO")
		time.AfterFunc(5*time.Second, func() {
			a.mu.Lock()
			defer a.mu.Unlock()
			if a.sim.generation != generation || a.sessions["pl"] != pl || a.sim.obcState != "AguardaPronto" {
				return
			}
			a.sim.plState = "PRONTA"
			a.simRX("pl", "PL: estado=DadosProntos")
			a.simRX("pl", "PL: pronto -> I2C READY")
			a.simRX("pl", "PL: estado=AguardaLeitura")
			a.simRX("obc", "I2C READY -> OBC: pronto")
			a.simRX("obc", "OBC: ler -> I2C READ")
			a.simRX("obc", "OBC: estado=AguardaDados")
			a.simRX("pl", "I2C READ -> PL: ler")
			a.simRX("pl", "PL: dados -> I2C DATA=42")
			a.simRX("pl", "PL: estado=PRONTA")
			a.simRX("obc", "I2C DATA -> OBC: dados=42")
			a.sim.obcState, a.sim.data = "OCIOSO", 42
			a.simRX("obc", "OBC: estado=OCIOSO")
			a.simRX("obc", "RESULTADO OBC: 42")
		})
	}
	time.AfterFunc(10*time.Second, func() {
		a.mu.Lock()
		defer a.mu.Unlock()
		if a.sim.generation != generation || a.sim.obcState != "AguardaPronto" {
			return
		}
		a.sim.obcState, a.sim.plState = "OCIOSO", "PRONTA"
		a.simRX("obc", "OBC: estado=FalhaTimeout")
		a.simRX("obc", "OBC: timeout -> I2C CANCEL")
		a.simRX("obc", "OBC: estado=OCIOSO")
	})
}
