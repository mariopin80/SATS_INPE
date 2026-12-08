package main

import (
	"crypto/subtle"
	"embed"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"io/fs"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

//go:embed web demo
var assets embed.FS

type App struct {
	mu           sync.Mutex
	data         string
	token        string
	settings     Settings
	projects     map[string]*Project
	sessions     map[string]*Session
	panelErrors  map[string]string
	busy         bool
	uploadRole   string
	uploadPort   string
	events       []Event
	eventSeq     uint64
	eventWarning string
	sim          Simulation
	quit         chan struct{}
}

func main() {
	showVersion := flag.Bool("version", false, "mostra a versão")
	noBrowser := flag.Bool("no-browser", false, "inicia sem abrir o navegador")
	dir := flag.String("data-dir", "", "diretório dos projetos")
	port := flag.Int("port", 0, "porta HTTP local")
	flag.Parse()
	if *showVersion {
		fmt.Println(version)
		return
	}
	if err := runApp(*dir, *port, *noBrowser); err != nil {
		presentStartupError(err.Error())
		log.Fatal(err)
	}
}

func runApp(dir string, port int, noBrowser bool) error {
	if dir == "" {
		root := os.Getenv("LOCALAPPDATA")
		if root == "" || runtime.GOOS != "windows" {
			var err error
			root, err = os.UserConfigDir()
			if err != nil {
				return err
			}
		}
		dir = filepath.Join(root, "SATS Testbed")
	}
	data, err := filepath.Abs(dir)
	if err != nil {
		return err
	}
	a := &App{
		data: data, token: newID() + newID(), projects: make(map[string]*Project),
		sessions: make(map[string]*Session), panelErrors: make(map[string]string), quit: make(chan struct{}, 1),
	}
	lock, err := lockData(data)
	if err != nil {
		return err
	}
	defer lock()
	if err := a.loadProjects(); err != nil {
		return err
	}
	l, err := net.Listen("tcp4", fmt.Sprintf("127.0.0.1:%d", port))
	if err != nil {
		return err
	}
	defer l.Close()
	base := "http://" + l.Addr().String()
	handler, err := a.handler(l.Addr().String())
	if err != nil {
		return err
	}
	server := &http.Server{
		Handler: handler, ReadHeaderTimeout: 8 * time.Second, IdleTimeout: 30 * time.Second,
	}
	errCh := make(chan error, 1)
	go func() { errCh <- server.Serve(l) }()
	fmt.Println(base)
	if !noBrowser {
		closed, err := openApp(base, data)
		if err != nil {
			_ = server.Close()
			return fmt.Errorf("não foi possível abrir a interface em %s: %w", base, err)
		}
		if closed != nil {
			go func() {
				<-closed
				for {
					a.mu.Lock()
					running := a.busy
					a.mu.Unlock()
					if !running {
						a.requestQuit()
						return
					}
					time.Sleep(500 * time.Millisecond)
				}
			}()
		}
	}
	select {
	case <-a.quit:
		a.mu.Lock()
		a.detachAll("Aplicativo encerrado.")
		a.mu.Unlock()
		return server.Close()
	case err := <-errCh:
		if !errors.Is(err, http.ErrServerClosed) {
			return err
		}
	}
	return nil
}

func (a *App) requestQuit() {
	select {
	case a.quit <- struct{}{}:
	default:
	}
}

func openApp(url, data string) (<-chan struct{}, error) {
	if runtime.GOOS == "windows" {
		profile := filepath.Join(data, "navegador")
		browsers := []struct {
			path string
			name string
		}{
			{os.Getenv("ProgramFiles(x86)"), "Microsoft/Edge/Application/msedge.exe"},
			{os.Getenv("ProgramFiles"), "Microsoft/Edge/Application/msedge.exe"},
			{os.Getenv("ProgramFiles"), "Google/Chrome/Application/chrome.exe"},
			{os.Getenv("ProgramFiles(x86)"), "Google/Chrome/Application/chrome.exe"},
			{os.Getenv("LOCALAPPDATA"), "Google/Chrome/Application/chrome.exe"},
		}
		for _, b := range browsers {
			if b.path == "" {
				continue
			}
			binary := filepath.Join(b.path, filepath.FromSlash(b.name))
			if !regularFile(binary) {
				continue
			}
			cmd := exec.Command(binary, "--app="+url, "--user-data-dir="+profile,
				"--no-first-run", "--no-default-browser-check", "--disable-background-mode")
			if cmd.Start() == nil {
				closed := make(chan struct{})
				go func() {
					start := time.Now()
					err := cmd.Wait()
					if err != nil || time.Since(start) < 2*time.Second {
						return
					}
					close(closed)
				}()
				return closed, nil
			}
		}
		return nil, exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", url).Start()
	}
	if runtime.GOOS == "darwin" {
		return nil, exec.Command("open", url).Start()
	}
	return nil, exec.Command("xdg-open", url).Start()
}

func regularFile(path string) bool {
	info, err := os.Stat(path)
	return err == nil && info.Mode().IsRegular()
}

type apiError struct {
	status  int
	message string
}

func (e *apiError) Error() string { return e.message }

func bad(message string) error      { return &apiError{http.StatusBadRequest, message} }
func conflict(message string) error { return &apiError{http.StatusConflict, message} }
func missing(message string) error  { return &apiError{http.StatusNotFound, message} }

func jsonReply(w http.ResponseWriter, value any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(value)
}

func jsonInput(w http.ResponseWriter, r *http.Request, value any) error {
	d := json.NewDecoder(http.MaxBytesReader(w, r.Body, 128<<10))
	d.DisallowUnknownFields()
	if err := d.Decode(value); err != nil {
		return bad("Os campos enviados são inválidos.")
	}
	if err := d.Decode(&struct{}{}); err != io.EOF {
		return bad("Os campos enviados são inválidos.")
	}
	return nil
}

type endpoint func(http.ResponseWriter, *http.Request) error

func (a *App) handler(host string) (http.Handler, error) {
	mux := http.NewServeMux()
	route := func(pattern string, fn endpoint) {
		mux.HandleFunc(pattern, func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Cache-Control", "no-store")
			err := fn(w, r)
			if err == nil {
				return
			}
			code := http.StatusInternalServerError
			var api *apiError
			if errors.As(err, &api) {
				code = api.status
			}
			w.Header().Set("Content-Type", "application/json; charset=utf-8")
			w.WriteHeader(code)
			json.NewEncoder(w).Encode(map[string]string{"error": err.Error()})
		})
	}
	route("GET /api/info", a.info)
	route("GET /api/project/{id}", a.getProject)
	route("POST /api/project", a.postProject)
	route("POST /api/project/{id}/activate", a.activate)
	route("POST /api/project/{id}/settings", a.projectSettings)
	route("POST /api/project/{id}/folder", a.openFolder)
	route("POST /api/project/{id}/run", a.createRun)
	route("POST /api/project/{id}/run/{run}/select", a.selectRun)
	route("POST /api/project/{id}/artifact", a.postArtifact)
	route("GET /api/project/{id}/artifact/{artifact}", a.downloadArtifact)
	route("GET /api/project/{id}/bench", a.bench)
	route("POST /api/project/{id}/panel/{role}", a.panelAction)
	route("POST /api/project/{id}/log", a.saveLog)
	route("GET /api/ports", a.ports)
	route("POST /api/arduino", a.configureArduino)
	route("POST /api/project/{id}/build", a.compile)
	route("GET /api/project/{id}/build/{build}/{file}", a.getBuildFile)
	route("POST /api/project/{id}/upload", a.upload)
	route("GET /api/project/{id}/upload/{upload}", a.getUploadReport)
	route("POST /api/quit", a.quitRequest)
	web, err := fs.Sub(assets, "web")
	if err != nil {
		return nil, err
	}
	mux.Handle("GET /", http.FileServerFS(web))
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host {
			http.Error(w, "Endereço inválido", http.StatusForbidden)
			return
		}
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Content-Security-Policy",
			"default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
		origin := r.Header.Get("Origin")
		if (origin != "" && origin != "http://"+host) || r.Header.Get("Sec-Fetch-Site") == "cross-site" {
			http.Error(w, "Origem inválida", http.StatusForbidden)
			return
		}
		if r.Method != http.MethodGet && r.Method != http.MethodHead &&
			subtle.ConstantTimeCompare([]byte(r.Header.Get("X-SATS-Token")), []byte(a.token)) != 1 {
			http.Error(w, "Sessão inválida. Recarregue a página.", http.StatusForbidden)
			return
		}
		mux.ServeHTTP(w, r)
	}), nil
}

func (a *App) info(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	defer a.mu.Unlock()
	jsonReply(w, map[string]any{
		"version": version, "token": a.token, "projects": a.projectList(),
		"active": a.settings.Active, "baudRates": baudRates,
		"cli": locateArduino(a.settings.CLI), "cliOverride": a.settings.CLI,
	})
	return nil
}

func (a *App) project(id string) (*Project, error) {
	p := a.projects[id]
	if p == nil {
		return nil, missing("Projeto não encontrado.")
	}
	return p, nil
}

func (a *App) activeProject(id string) (*Project, error) {
	if id != a.settings.Active {
		return nil, conflict("Abra o projeto antes de usar a bancada.")
	}
	return a.project(id)
}

func (a *App) getProject(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.project(r.PathValue("id"))
	if err != nil {
		return err
	}
	jsonReply(w, p)
	return nil
}

func (a *App) changeProject(p *Project, disconnect bool) error {
	if p.ID == a.settings.Active {
		return nil
	}
	if a.uploadRole != "" {
		return conflict("Aguarde o fim da gravação antes de trocar de projeto.")
	}
	if a.connected() && !disconnect {
		return conflict("Desconecte os monitores antes de trocar de projeto.")
	}
	a.detachAll("Troca de projeto.")
	old := a.settings.Active
	if err := a.loadEvents(p, p.run()); err != nil {
		return err
	}
	a.settings.Active = p.ID
	if err := a.saveSettings(); err != nil {
		a.settings.Active = old
		if previous := a.projects[old]; previous != nil {
			_ = a.loadEvents(previous, previous.run())
		}
		return err
	}
	return nil
}

func (a *App) postProject(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Name string `json:"name"`
		Demo bool   `json:"demo"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	if req.Demo {
		req.Name = "Demonstrador SATS"
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.createProject(req.Name, req.Demo)
	if err != nil {
		return err
	}
	if !a.connected() && a.uploadRole == "" {
		if err := a.changeProject(p, false); err != nil {
			return err
		}
	}
	jsonReply(w, map[string]any{"project": p, "projects": a.projectList(), "active": a.settings.Active})
	return nil
}

func (a *App) activate(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Disconnect bool `json:"disconnect"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.project(r.PathValue("id"))
	if err == nil {
		err = a.changeProject(p, req.Disconnect)
	}
	if err != nil {
		return err
	}
	jsonReply(w, p)
	return nil
}

func (a *App) projectSettings(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Title string            `json:"title"`
		Names map[string]string `json:"names"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	req.Title = field(req.Title, 100)
	if !validLabel(req.Title) {
		return bad("Informe o título da bancada.")
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.project(r.PathValue("id"))
	if err != nil {
		return err
	}
	oldTitle, oldPanels := p.Title, p.Panels
	panels := make(map[string]PanelConfig, len(roles))
	for _, role := range roles {
		cfg := oldPanels[role]
		if req.Names != nil {
			cfg.Name = field(req.Names[role], 48)
			if !validLabel(cfg.Name) {
				return bad("Informe o nome dos dois painéis.")
			}
		}
		panels[role] = cfg
	}
	p.Title, p.Panels = req.Title, panels
	if err := a.saveProject(p); err != nil {
		p.Title, p.Panels = oldTitle, oldPanels
		return err
	}
	jsonReply(w, p)
	return nil
}

func (a *App) openFolder(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	p, err := a.project(r.PathValue("id"))
	a.mu.Unlock()
	if err != nil {
		return err
	}
	target := a.projectDir(p.ID)
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		cmd = exec.Command("explorer.exe", target)
	case "darwin":
		cmd = exec.Command("open", target)
	default:
		cmd = exec.Command("xdg-open", target)
	}
	if err := cmd.Start(); err != nil {
		return err
	}
	go cmd.Wait()
	jsonReply(w, map[string]string{"path": target})
	return nil
}

func (a *App) quitRequest(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	busy := a.busy
	a.mu.Unlock()
	if busy {
		return conflict("Aguarde o fim da operação do Arduino CLI.")
	}
	jsonReply(w, map[string]bool{"ok": true})
	go func() {
		time.Sleep(250 * time.Millisecond)
		a.requestQuit()
	}()
	return nil
}

func toSlash(path string) string { return strings.TrimPrefix(filepath.ToSlash(path), "./") }
