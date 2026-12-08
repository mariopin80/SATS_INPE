package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
)

const eventLimit = 1600

type Event struct {
	Seq     uint64 `json:"seq"`
	Time    string `json:"time"`
	Role    string `json:"role"`
	Panel   string `json:"panel"`
	Kind    string `json:"kind"`
	Data    []byte `json:"data,omitempty"`
	Message string `json:"message,omitempty"`
}

func (a *App) journal(p *Project, run *Run) string {
	return filepath.Join(a.projectDir(p.ID), "ensaios", run.Phase, run.ID, "captura.jsonl")
}

func (a *App) record(role, kind string, data []byte, message string) {
	p := a.projects[a.settings.Active]
	if p == nil {
		return
	}
	a.eventSeq++
	e := Event{a.eventSeq, now(), role, p.Panels[role].Name, kind, slices.Clone(data), message}
	a.addEvent(e)
	target := a.journal(p, p.run())
	if err := appendEvent(target, e); err != nil {
		a.eventWarning = "Falha ao registrar a captura no disco: " + err.Error()
	}
}

func appendEvent(target string, e Event) error {
	if err := os.MkdirAll(filepath.Dir(target), 0700); err != nil {
		return err
	}
	f, err := os.OpenFile(target, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	err = json.NewEncoder(f).Encode(e)
	if closeErr := f.Close(); err == nil {
		err = closeErr
	}
	return err
}

func (a *App) addEvent(e Event) {
	// Trim in blocks to keep small writes from moving the entire retained history.
	if len(a.events) >= eventLimit {
		copy(a.events, a.events[eventLimit/4:])
		clear(a.events[eventLimit-eventLimit/4:])
		a.events = a.events[:eventLimit-eventLimit/4]
	}
	a.events = append(a.events, e)
}

func eachEvent(reader io.Reader, apply func(Event) error) error {
	line := bufio.NewReaderSize(reader, 16<<10)
	for {
		b, err := line.ReadSlice('\n')
		if err == io.EOF && len(b) == 0 {
			return nil
		}
		if err != nil && err != io.EOF {
			return err
		}
		var e Event
		if decodeErr := json.Unmarshal(b, &e); decodeErr != nil {
			if err == io.EOF {
				// An abrupt process stop can leave a partial final line.
				return nil
			}
			return decodeErr
		}
		if err := apply(e); err != nil {
			return err
		}
		if err == io.EOF {
			return nil
		}
	}
}

func repairJournal(file *os.File) error {
	info, err := file.Stat()
	if err != nil || info.Size() == 0 {
		return err
	}
	const maxLine = 16 << 10
	size := min(info.Size(), maxLine)
	tail := make([]byte, size)
	if _, err := file.ReadAt(tail, info.Size()-size); err != nil {
		return err
	}
	if tail[len(tail)-1] == '\n' {
		return nil
	}
	last := strings.LastIndexByte(string(tail), '\n')
	if last < 0 && info.Size() > maxLine {
		return errors.New("final da captura serial inválido")
	}
	return file.Truncate(info.Size() - size + int64(last+1))
}

func (a *App) loadEvents(p *Project, run *Run) error {
	f, err := os.OpenFile(a.journal(p, run), os.O_RDWR, 0600)
	if errors.Is(err, fs.ErrNotExist) {
		a.events, a.eventSeq, a.eventWarning = nil, 0, ""
		return nil
	}
	if err != nil {
		return err
	}
	defer f.Close()
	if err := repairJournal(f); err != nil {
		return err
	}
	oldEvents, oldSeq, oldWarning := a.events, a.eventSeq, a.eventWarning
	a.events, a.eventSeq, a.eventWarning = nil, 0, ""
	err = eachEvent(f, func(e Event) error {
		a.addEvent(e)
		a.eventSeq = max(a.eventSeq, e.Seq)
		return nil
	})
	if err != nil {
		a.events, a.eventSeq, a.eventWarning = oldEvents, oldSeq, oldWarning
		return fmt.Errorf("não foi possível ler a captura serial: %w", err)
	}
	return nil
}

func (a *App) bench(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.activeProject(r.PathValue("id"))
	if err != nil {
		return err
	}
	raw := r.URL.Query().Get("after")
	after, _ := strconv.ParseUint(raw, 10, 64)
	if r.URL.Query().Get("run") != p.ActiveRun {
		after = 0
	}
	idx := 0
	for idx < len(a.events) && a.events[idx].Seq <= after {
		idx++
	}
	out := a.events[idx:]
	if out == nil {
		out = []Event{}
	}
	jsonReply(w, map[string]any{
		"run": p.ActiveRun, "cursor": a.eventSeq, "events": out, "panels": a.status(),
		"warning": a.eventWarning, "busy": a.busy, "trimmed": len(a.events) > 0 && after+1 < a.events[0].Seq,
	})
	return nil
}

func (a *App) changeRun(p *Project, dest *Run, disconnect bool) error {
	if p.ActiveRun == dest.ID {
		return nil
	}
	active := a.settings.Active == p.ID
	if active {
		if a.uploadRole != "" {
			return conflict("Aguarde o fim da gravação para trocar de execução.")
		}
		if a.connected() && !disconnect {
			return conflict("Desconecte os monitores antes de trocar de execução.")
		}
		a.detachAll("Troca de execução.")
		if err := a.loadEvents(p, dest); err != nil {
			return err
		}
	}
	saved := p.ActiveRun
	p.ActiveRun = dest.ID
	if err := a.saveProject(p); err != nil {
		p.ActiveRun = saved
		if active {
			_ = a.loadEvents(p, p.run())
		}
		return err
	}
	return nil
}

func (a *App) createRun(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Phase      string            `json:"phase"`
		Case       string            `json:"case"`
		Mode       string            `json:"mode"`
		Model      string            `json:"model"`
		Firmware   map[string]string `json:"firmware"`
		Disconnect bool              `json:"disconnect"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	req.Case = field(req.Case, 120)
	if !slices.Contains(phases, req.Phase) || !validLabel(req.Case) || !slices.Contains([]string{"real", "sim"}, req.Mode) {
		return bad("Informe fase, caso e fonte da captura.")
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.project(r.PathValue("id"))
	if err != nil {
		return err
	}
	if req.Model != "" {
		m := p.artifact(req.Model)
		if m == nil || m.Kind != "model" {
			return bad("Selecione um modelo UPPAAL do projeto.")
		}
	}
	for role, id := range req.Firmware {
		if !slices.Contains(roles, role) {
			return bad("Componente inválido para a execução.")
		}
		m := p.artifact(id)
		if m == nil || m.Kind != "sketch" || m.Role != role {
			return bad("Selecione um firmware do componente correspondente.")
		}
	}
	run := Run{newID(), req.Phase, req.Case, req.Mode, now(), req.Model, req.Firmware}
	p.Runs = append(p.Runs, run)
	if err := a.changeRun(p, &run, req.Disconnect); err != nil {
		p.Runs = p.Runs[:len(p.Runs)-1]
		return err
	}
	jsonReply(w, p)
	return nil
}

func (a *App) selectRun(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Disconnect bool `json:"disconnect"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.project(r.PathValue("id"))
	if err != nil {
		return err
	}
	for i := range p.Runs {
		if p.Runs[i].ID != r.PathValue("run") {
			continue
		}
		if err := a.changeRun(p, &p.Runs[i], req.Disconnect); err != nil {
			return err
		}
		jsonReply(w, p)
		return nil
	}
	return missing("Execução não encontrada.")
}

func logEscaped(data []byte) string {
	return strconv.QuoteToGraphic(string(data))
}

func logRevision(m *Artifact) string {
	if m == nil {
		return "sem revisão informada"
	}
	return fmt.Sprintf("%s · %s · SHA-256 %s", m.Name, m.Revision, m.SHA256)
}

func logPanelConfig(role string, cfg PanelConfig, mode string) string {
	port := cfg.Port
	if mode == "sim" {
		port = simPort(role)
	}
	if port == "" || (mode == "real" && !portOK(port)) {
		port = "sem porta selecionada"
	}
	ending := strings.ToUpper(cfg.Ending)
	if cfg.Ending == "none" {
		ending = "nenhuma"
	}
	return fmt.Sprintf("%s (%s): %s · %d baud · 8N1 · terminação TX: %s",
		roleName(role), cfg.Name, port, cfg.Baud, ending)
}

func (a *App) saveLog(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Role string `json:"role"`
		Name string `json:"name"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	if req.Role != "both" && !slices.Contains(roles, req.Role) {
		return bad("Selecione o painel ou log combinado.")
	}
	req.Name = field(req.Name, 110)
	if req.Name == "" {
		req.Name = "serial-" + req.Role + "-" + newID()[:8] + ".txt"
	}
	if !strings.EqualFold(filepath.Ext(req.Name), ".txt") {
		req.Name += ".txt"
	}
	if strings.ContainsAny(req.Name, "/\\") {
		return bad("Informe somente o nome do arquivo.")
	}
	if _, err := cleanFile(req.Name); err != nil {
		return err
	}
	a.mu.Lock()
	p, err := a.activeProject(r.PathValue("id"))
	if err != nil {
		a.mu.Unlock()
		return err
	}
	run := *p.run()
	filename := a.journal(p, &run)
	projectName := p.Name
	model := logRevision(p.artifact(run.Model))
	obc := logRevision(p.artifact(run.Firmware["obc"]))
	pl := logRevision(p.artifact(run.Firmware["pl"]))
	panelName := p.Panels[req.Role].Name
	panelConfigs := make([]string, 0, len(roles))
	for _, role := range roles {
		if req.Role == "both" || req.Role == role {
			panelConfigs = append(panelConfigs, logPanelConfig(role, p.Panels[role], run.Mode))
		}
	}
	f, err := os.Open(filename)
	var limit int64
	if err == nil {
		defer f.Close()
		info, statErr := f.Stat()
		if statErr != nil {
			f.Close()
			err = statErr
		} else {
			limit = info.Size()
		}
	}
	a.mu.Unlock()
	if errors.Is(err, fs.ErrNotExist) || (err == nil && limit == 0) {
		return bad("Ainda não há registros para salvar nesta execução.")
	}
	if err != nil {
		return err
	}
	if panelName == "" {
		panelName = "Combinado"
	}
	mode := "Portas seriais do computador"
	if run.Mode == "sim" {
		mode = "SIMULAÇÃO DA INTERFACE"
	}
	out, err := os.CreateTemp(a.data, ".export-*.txt")
	if err != nil {
		return err
	}
	defer os.Remove(out.Name())
	writer := bufio.NewWriter(out)
	fmt.Fprintf(writer,
		"SATS Testbed %s | %s\nProjeto: %s\nFase: %s\nCaso: %s\nExecução: %s\nModelo: %s\nFirmware OBC (declarado): %s\nFirmware carga útil (declarado): %s\nExportação: %s\nPainel: %s\nConfiguração na exportação:\n%s\n\nOrdem de recepção do aplicativo. Horário local do computador. RX/TX mostra os blocos de bytes com CR/LF escapados.\n\n",
		version, mode, projectName, run.Phase, run.Case, run.ID, model, obc, pl, now(), panelName, strings.Join(panelConfigs, "\n"))
	count := 0
	err = eachEvent(io.LimitReader(f, limit), func(e Event) error {
		if req.Role != "both" && e.Role != req.Role {
			return nil
		}
		if count == 0 {
			fmt.Fprintln(writer, "SEQ     HORÁRIO                          ORIGEM / EVENTO")
		}
		count++
		detail := e.Message
		if len(e.Data) > 0 {
			detail = logEscaped(e.Data)
		}
		_, err := fmt.Fprintf(writer, "%06d  %s  [%s / %s] %s  %s\n", e.Seq, e.Time, roleName(e.Role), e.Panel, e.Kind, detail)
		return err
	})
	if flushErr := writer.Flush(); err == nil {
		err = flushErr
	}
	if closeErr := out.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	if count == 0 {
		return bad("Ainda não há registros neste painel.")
	}
	info, err := os.Stat(out.Name())
	if err != nil {
		return err
	}
	m, err := a.stageArtifactWithLimit(p, Artifact{Kind: "log", Name: req.Name, Phase: run.Phase, Case: run.Case, Run: run.ID, Detail: panelName},
		[]artifactInput{{req.Name, func() (io.ReadCloser, error) { return os.Open(out.Name()) }}}, info.Size())
	if err != nil {
		return err
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if err := a.appendArtifact(p, m); err != nil {
		return err
	}
	jsonReply(w, m)
	return nil
}
