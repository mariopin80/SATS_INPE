package main

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"
)

const version = "0.1.0"

var roles = []string{"obc", "pl"}
var phases = []string{"MIL", "SIL", "HIL"}
var baudRates = []int{300, 600, 750, 1200, 2400, 4800, 9600, 19200, 31250, 38400, 57600, 74880, 115200, 230400, 250000, 460800, 500000, 921600, 1000000, 2000000}

type PanelConfig struct {
	Name      string `json:"name"`
	Port      string `json:"port"`
	Baud      int    `json:"baud"`
	Timestamp bool   `json:"timestamp"`
	Lines     bool   `json:"lines"`
	Ending    string `json:"ending"`
}

type Artifact struct {
	ID       string   `json:"id"`
	Kind     string   `json:"kind"`
	Role     string   `json:"role,omitempty"`
	Name     string   `json:"name"`
	Revision string   `json:"revision,omitempty"`
	Phase    string   `json:"phase,omitempty"`
	Case     string   `json:"case,omitempty"`
	Run      string   `json:"run,omitempty"`
	Created  string   `json:"created"`
	Files    []string `json:"files"`
	SHA256   string   `json:"sha256"`
	Detail   string   `json:"detail,omitempty"`
	Root     string   `json:"root,omitempty"`
}

type Run struct {
	ID       string            `json:"id"`
	Phase    string            `json:"phase"`
	Case     string            `json:"case"`
	Mode     string            `json:"mode"`
	Created  string            `json:"created"`
	Model    string            `json:"model,omitempty"`
	Firmware map[string]string `json:"firmware,omitempty"`
}

type Build struct {
	ID        string   `json:"id"`
	Sketch    string   `json:"sketch"`
	FQBN      string   `json:"fqbn"`
	Libraries []string `json:"libraries,omitempty"`
	Created   string   `json:"created"`
	State     string   `json:"state"`
	Message   string   `json:"message"`
	CLI       string   `json:"cli,omitempty"`
	Binaries  []string `json:"binaries,omitempty"`
}

type Upload struct {
	ID      string `json:"id"`
	Build   string `json:"build"`
	Role    string `json:"role"`
	Port    string `json:"port"`
	Created string `json:"created"`
	State   string `json:"state"`
	Message string `json:"message"`
}

type Project struct {
	ID        string                 `json:"id"`
	Name      string                 `json:"name"`
	Title     string                 `json:"title"`
	Created   string                 `json:"created"`
	Demo      bool                   `json:"demo"`
	Panels    map[string]PanelConfig `json:"panels"`
	Artifacts []Artifact             `json:"artifacts"`
	Runs      []Run                  `json:"runs"`
	ActiveRun string                 `json:"activeRun"`
	Builds    []Build                `json:"builds"`
	Uploads   []Upload               `json:"uploads"`
}

type ProjectSummary struct {
	ID   string `json:"id"`
	Name string `json:"name"`
	Demo bool   `json:"demo"`
}

type Settings struct {
	CLI    string `json:"cli"`
	Active string `json:"active"`
}

func newID() string {
	var b [8]byte
	if _, err := rand.Read(b[:]); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b[:])
}

func validID(s string) bool {
	_, err := hex.DecodeString(s)
	return len(s) == 16 && err == nil
}

func now() string { return time.Now().Format("2006-01-02T15:04:05.000Z07:00") }

func field(value string, max int) string {
	value = strings.TrimSpace(value)
	r := []rune(value)
	if len(r) > max {
		return string(r[:max])
	}
	return value
}

func validLabel(s string) bool {
	return s != "" && !strings.ContainsAny(s, "\r\n\x00")
}

func defaultPanelConfig() map[string]PanelConfig {
	return map[string]PanelConfig{
		"obc": {Name: "OBC", Baud: 115200, Timestamp: true, Lines: true, Ending: "none"},
		"pl":  {Name: "Carga útil", Baud: 115200, Timestamp: true, Lines: true, Ending: "none"},
	}
}

func (p *Project) run() *Run {
	for i := range p.Runs {
		if p.Runs[i].ID == p.ActiveRun {
			return &p.Runs[i]
		}
	}
	return nil
}

func (p *Project) artifact(id string) *Artifact {
	for i := range p.Artifacts {
		if p.Artifacts[i].ID == id {
			return &p.Artifacts[i]
		}
	}
	return nil
}

func (p *Project) build(id string) *Build {
	for i := range p.Builds {
		if p.Builds[i].ID == id {
			return &p.Builds[i]
		}
	}
	return nil
}

func roleName(role string) string {
	if role == "obc" {
		return "OBC"
	}
	return "Carga útil"
}

func writeJSON(path string, data any) error {
	f, err := os.CreateTemp(filepath.Dir(path), ".sats-*.tmp")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	enc := json.NewEncoder(f)
	enc.SetIndent("", "  ")
	err = enc.Encode(data)
	if err == nil {
		err = f.Sync()
	}
	if closeErr := f.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	return os.Rename(f.Name(), path)
}

func readJSON(path string, dest any) error {
	f, err := os.Open(path)
	if err != nil {
		return err
	}
	defer f.Close()
	return json.NewDecoder(f).Decode(dest)
}

func (a *App) projectDir(id string) string {
	return filepath.Join(a.data, "projetos", id)
}

func (a *App) saveProject(p *Project) error {
	return writeJSON(filepath.Join(a.projectDir(p.ID), "projeto.json"), p)
}

func (a *App) saveSettings() error {
	return writeJSON(filepath.Join(a.data, "preferencias.json"), a.settings)
}

func (a *App) loadProjects() error {
	root := filepath.Join(a.data, "projetos")
	if err := os.MkdirAll(root, 0700); err != nil {
		return err
	}
	if err := readJSON(filepath.Join(a.data, "preferencias.json"), &a.settings); err != nil && !errors.Is(err, fs.ErrNotExist) {
		return fmt.Errorf("preferências: %w", err)
	}
	entries, err := os.ReadDir(root)
	if err != nil {
		return err
	}
	for _, entry := range entries {
		if !entry.IsDir() || !validID(entry.Name()) {
			continue
		}
		var p Project
		if err := readJSON(filepath.Join(root, entry.Name(), "projeto.json"), &p); err != nil {
			return fmt.Errorf("projeto %s: %w", entry.Name(), err)
		}
		if p.ID != entry.Name() || p.run() == nil || len(p.Panels) != len(roles) {
			return fmt.Errorf("índice inválido para o projeto %s", entry.Name())
		}
		interrupted := false
		for i := range p.Builds {
			if p.Builds[i].State == "running" {
				p.Builds[i].State, p.Builds[i].Message = "error", "Compilação interrompida pelo encerramento do aplicativo."
				interrupted = true
			}
		}
		for i := range p.Uploads {
			if p.Uploads[i].State == "running" {
				p.Uploads[i].State, p.Uploads[i].Message = "error", "Gravação interrompida pelo encerramento do aplicativo."
				interrupted = true
			}
		}
		if interrupted {
			if err := a.saveProject(&p); err != nil {
				return err
			}
		}
		a.projects[p.ID] = &p
	}
	if a.projects[a.settings.Active] == nil {
		for _, candidate := range a.projectList() {
			a.settings.Active = candidate.ID
			break
		}
	}
	if p := a.projects[a.settings.Active]; p != nil {
		return a.loadEvents(p, p.run())
	}
	return nil
}

func (a *App) projectList() []ProjectSummary {
	out := make([]ProjectSummary, 0, len(a.projects))
	for _, p := range a.projects {
		out = append(out, ProjectSummary{p.ID, p.Name, p.Demo})
	}
	slices.SortFunc(out, func(x, y ProjectSummary) int {
		return strings.Compare(strings.ToLower(x.Name), strings.ToLower(y.Name))
	})
	return out
}

func (a *App) createProject(name string, demo bool) (*Project, error) {
	name = field(name, 80)
	if !validLabel(name) {
		return nil, errors.New("Informe o nome do projeto.")
	}
	for _, existing := range a.projects {
		if strings.EqualFold(existing.Name, name) {
			if demo && existing.Demo {
				return existing, nil
			}
			return nil, errors.New("Já existe um projeto com esse nome.")
		}
	}
	r := Run{ID: newID(), Phase: "HIL", Case: "Exploratório", Mode: "real", Created: now()}
	if demo {
		r.Phase, r.Case, r.Mode = "SIL", "Fluxo nominal · simulação da interface", "sim"
	}
	p := &Project{
		ID: newID(), Name: name, Title: "Bancada de interoperabilidade", Created: now(), Demo: demo,
		Panels: defaultPanelConfig(), Artifacts: []Artifact{}, Runs: []Run{r}, ActiveRun: r.ID,
		Builds: []Build{}, Uploads: []Upload{},
	}
	dir := a.projectDir(p.ID)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return nil, err
	}
	complete := false
	defer func() {
		if !complete {
			os.RemoveAll(dir)
		}
	}()
	if demo {
		if err := a.addDemo(p); err != nil {
			return nil, err
		}
	}
	if err := a.saveProject(p); err != nil {
		return nil, err
	}
	a.projects[p.ID] = p
	complete = true
	return p, nil
}
