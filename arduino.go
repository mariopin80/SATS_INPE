package main

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"strings"
	"time"
)

type CLIInfo struct {
	Path   string `json:"path"`
	Source string `json:"source"`
}

func locateArduino(override string) CLIInfo {
	if override != "" {
		cli := CLIInfo{Path: override, Source: "configurado"}
		if !regularFile(override) {
			cli.Source = "inválido"
		}
		return cli
	}
	name := "arduino-cli"
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	if exe, err := os.Executable(); err == nil {
		sibling := filepath.Join(filepath.Dir(exe), name)
		if regularFile(sibling) {
			return CLIInfo{sibling, "junto ao aplicativo"}
		}
	}
	if path, err := exec.LookPath(name); err == nil {
		return CLIInfo{path, "PATH"}
	}
	if runtime.GOOS == "windows" {
		for _, root := range []string{os.Getenv("LOCALAPPDATA"), os.Getenv("ProgramFiles"), os.Getenv("ProgramFiles(x86)")} {
			if root == "" {
				continue
			}
			suffix := filepath.Join("Arduino IDE", "resources", "app", "lib", "backend", "resources", name)
			for _, candidate := range []string{filepath.Join(root, suffix), filepath.Join(root, "Programs", suffix)} {
				if regularFile(candidate) {
					return CLIInfo{candidate, "Arduino IDE 2"}
				}
			}
		}
	}
	return CLIInfo{}
}

func arduinoCommand(ctx context.Context, cli CLIInfo, args ...string) *exec.Cmd {
	if cli.Source == "Arduino IDE 2" || strings.Contains(strings.ToLower(filepath.ToSlash(cli.Path)), "/arduino ide/resources/") {
		if root, err := os.UserHomeDir(); err == nil {
			cfg := filepath.Join(root, ".arduinoIDE", "arduino-cli.yaml")
			if regularFile(cfg) {
				args = append([]string{"--config-file", cfg}, args...)
			}
		}
	}
	cmd := exec.CommandContext(ctx, cli.Path, args...)
	hideProcess(cmd)
	return cmd
}

func cliVersion(cli CLIInfo) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 7*time.Second)
	defer cancel()
	cmd := arduinoCommand(ctx, cli, "version")
	out, err := cmd.CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("não foi possível executar Arduino CLI: %w", err)
	}
	version := field(string(out), 230)
	if !strings.Contains(strings.ToLower(version), "arduino-cli") {
		return "", errors.New("o arquivo selecionado não retornou uma versão do Arduino CLI")
	}
	return version, nil
}

func (a *App) configureArduino(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Path string `json:"path"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	req.Path = strings.Trim(strings.TrimSpace(req.Path), `"`)
	if req.Path != "" {
		expected := "arduino-cli"
		if runtime.GOOS == "windows" {
			expected += ".exe"
		}
		if !filepath.IsAbs(req.Path) || !strings.EqualFold(filepath.Base(req.Path), expected) || !regularFile(req.Path) {
			return bad("Informe o caminho completo do executável " + expected + ".")
		}
		if _, err := cliVersion(CLIInfo{req.Path, "configurado"}); err != nil {
			return bad(err.Error())
		}
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	old := a.settings.CLI
	a.settings.CLI = req.Path
	if err := a.saveSettings(); err != nil {
		a.settings.CLI = old
		return err
	}
	jsonReply(w, locateArduino(req.Path))
	return nil
}

func (a *App) buildDir(p *Project, id string) string {
	return filepath.Join(a.projectDir(p.ID), "firmware", "compilacoes", id)
}

func (a *App) uploadDir(p *Project, id string) string {
	return filepath.Join(a.projectDir(p.ID), "firmware", "gravacoes", id)
}

var fqbnPattern = regexp.MustCompile(`^[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+(:[A-Za-z0-9_.=,-]+)?$`)

func (a *App) compile(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Sketch    string   `json:"sketch"`
		FQBN      string   `json:"fqbn"`
		Libraries []string `json:"libraries"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	req.FQBN = strings.TrimSpace(req.FQBN)
	if len(req.FQBN) > 180 || !fqbnPattern.MatchString(req.FQBN) {
		return bad("Informe uma FQBN válida, por exemplo arduino:avr:uno.")
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.project(r.PathValue("id"))
	if err != nil {
		return err
	}
	if a.busy {
		return conflict("O Arduino CLI já está executando uma operação.")
	}
	cli := locateArduino(a.settings.CLI)
	if cli.Path == "" || cli.Source == "inválido" {
		return bad("Configure o Arduino CLI antes de compilar.")
	}
	sketch := p.artifact(req.Sketch)
	if sketch == nil || sketch.Kind != "sketch" || sketch.Root == "" {
		return bad("Selecione um sketch Arduino importado.")
	}
	var libraries []Artifact
	for _, id := range req.Libraries {
		if len(libraries) >= 32 {
			return bad("Selecione até 32 bibliotecas por compilação.")
		}
		m := p.artifact(id)
		if m == nil || m.Kind != "library" {
			return bad("Selecione bibliotecas Arduino do projeto.")
		}
		libraries = append(libraries, *m)
	}
	b := Build{ID: newID(), Sketch: sketch.ID, FQBN: req.FQBN, Libraries: req.Libraries,
		Created: now(), State: "running", Message: "Compilando…"}
	dir := a.buildDir(p, b.ID)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	p.Builds = append(p.Builds, b)
	if err := a.saveProject(p); err != nil {
		p.Builds = p.Builds[:len(p.Builds)-1]
		_ = os.RemoveAll(dir)
		return err
	}
	a.busy = true
	go a.runBuild(p, b, *sketch, libraries, cli)
	jsonReply(w, b)
	return nil
}

func (a *App) runBuild(p *Project, b Build, sketch Artifact, libraries []Artifact, cli CLIInfo) {
	b.State, b.Message = "error", "Falha na compilação."
	defer func() {
		a.mu.Lock()
		defer a.mu.Unlock()
		*p.build(b.ID) = b
		a.busy = false
		if err := a.saveProject(p); err != nil {
			p.build(b.ID).Message += " Falha ao salvar o índice: " + err.Error()
		}
	}()
	dir := a.buildDir(p, b.ID)
	report, err := os.Create(filepath.Join(dir, "compilacao.txt"))
	if err != nil {
		b.Message = "Não foi possível criar o relatório de compilação: " + err.Error()
		return
	}
	defer report.Close()
	fail := func(err error) {
		b.Message = "Falha na compilação. Consulte o relatório."
		fmt.Fprintln(report, "\nErro:", err)
	}
	b.CLI, err = cliVersion(cli)
	fmt.Fprintf(report, "SATS Testbed %s | Compilação\nData: %s\nSketch: %s\nRevisão: %s\nSHA-256: %s\nFQBN: %s\nCLI: %s\n\n",
		version, b.Created, sketch.Name, sketch.Revision, sketch.SHA256, b.FQBN, b.CLI)
	if err != nil {
		fail(err)
		return
	}

	// Build a detached copy to keep the indexed sources read-only to the CLI.
	src := filepath.Join(a.artifactDir(p, sketch), filepath.FromSlash(sketch.Root))
	copyPath := filepath.Join(dir, "entrada", filepath.Base(src))
	if err := os.CopyFS(copyPath, os.DirFS(src)); err != nil {
		fail(err)
		return
	}
	output := filepath.Join(dir, "binarios")
	if err := os.MkdirAll(output, 0700); err != nil {
		fail(err)
		return
	}
	args := []string{"compile", "--fqbn", b.FQBN, "--output-dir", output}
	for i, library := range libraries {
		src := filepath.Join(a.artifactDir(p, library), filepath.FromSlash(library.Root))
		local := filepath.Join(dir, "dependencias", fmt.Sprintf("%02d", i), filepath.Base(src))
		if err := os.CopyFS(local, os.DirFS(src)); err != nil {
			fail(err)
			return
		}
		fmt.Fprintf(report, "Biblioteca: %s · %s · SHA-256 %s\n", library.Name, library.Revision, library.SHA256)
		args = append(args, "--library", local)
	}
	args = append(args, copyPath)
	fmt.Fprintln(report)
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Minute)
	defer cancel()
	cmd := arduinoCommand(ctx, cli, args...)
	cmd.Stdout, cmd.Stderr = report, report
	if err := cmd.Run(); err != nil {
		fail(err)
		return
	}
	entries, err := os.ReadDir(output)
	if err != nil {
		fail(err)
		return
	}
	for _, entry := range entries {
		if !entry.Type().IsRegular() {
			continue
		}
		switch strings.ToLower(filepath.Ext(entry.Name())) {
		case ".hex", ".elf", ".bin", ".eep", ".uf2", ".zip":
			b.Binaries = append(b.Binaries, entry.Name())
		}
	}
	if len(b.Binaries) == 0 {
		fail(errors.New("Arduino CLI não produziu binários reconhecidos"))
		return
	}
	b.State, b.Message = "ok", "Compilação concluída."
	fmt.Fprintln(report, "\nCompilação concluída.")
}

func (a *App) getBuildFile(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	p, err := a.project(r.PathValue("id"))
	var build Build
	if err == nil {
		b := p.build(r.PathValue("build"))
		if b == nil {
			err = missing("Compilação não encontrada.")
		} else {
			build = *b
		}
	}
	a.mu.Unlock()
	if err != nil {
		return err
	}
	file := r.PathValue("file")
	dir := a.buildDir(p, build.ID)
	if file == "compilacao.txt" {
		return serveDownload(w, r, file, filepath.Join(dir, file))
	}
	if !slices.Contains(build.Binaries, file) {
		return missing("Binário não encontrado.")
	}
	return serveDownload(w, r, file, filepath.Join(dir, "binarios", file))
}

func (a *App) upload(w http.ResponseWriter, r *http.Request) error {
	var req struct {
		Build string `json:"build"`
		Port  string `json:"port"`
	}
	if err := jsonInput(w, r, &req); err != nil {
		return err
	}
	req.Port = strings.TrimSpace(req.Port)
	if !portOK(req.Port) {
		return bad("Selecione a porta serial da placa a gravar.")
	}
	if runtime.GOOS == "windows" {
		req.Port = strings.ToUpper(req.Port)
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	p, err := a.activeProject(r.PathValue("id"))
	if err != nil {
		return err
	}
	if p.run().Mode != "real" {
		return conflict("Selecione uma execução com portas seriais para gravar o Arduino.")
	}
	if a.busy {
		return conflict("O Arduino CLI já está executando uma operação.")
	}
	cli := locateArduino(a.settings.CLI)
	if cli.Path == "" || cli.Source == "inválido" {
		return bad("Configure o Arduino CLI antes de gravar.")
	}
	b := p.build(req.Build)
	if b == nil || b.State != "ok" {
		return bad("Selecione uma compilação concluída.")
	}
	sketch := p.artifact(b.Sketch)
	if sketch == nil {
		return missing("Sketch não encontrado.")
	}
	role := sketch.Role
	if a.matchesOtherPort(role, req.Port) {
		return conflict("A porta selecionada está em uso pelo outro componente.")
	}
	current, reopen := a.sessions[role], false
	cfg := p.Panels[role]
	if current != nil {
		if !strings.EqualFold(current.port, req.Port) {
			return conflict("O monitor deste componente está em outra porta. Selecione a mesma porta ou desconecte-o.")
		}
		reopen, cfg.Port, cfg.Baud = true, current.port, current.baud
	}
	u := Upload{ID: newID(), Build: b.ID, Role: role, Port: req.Port, Created: now(),
		State: "running", Message: "Gravando…"}
	dir := a.uploadDir(p, u.ID)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	p.Uploads = append(p.Uploads, u)
	if err := a.saveProject(p); err != nil {
		p.Uploads = p.Uploads[:len(p.Uploads)-1]
		_ = os.RemoveAll(dir)
		return err
	}
	a.uploadRole, a.uploadPort, a.busy = role, req.Port, true
	a.record(role, "SYS", nil, "Gravação solicitada em "+req.Port+" · "+sketch.Name+" · "+sketch.Revision+" · compilação "+b.ID+".")
	if reopen {
		a.closePanel(role, "Porta liberada para o Arduino CLI.")
	}
	go a.runUpload(p, u, *b, *sketch, cli, cfg, reopen)
	jsonReply(w, u)
	return nil
}

func (a *App) runUpload(p *Project, u Upload, b Build, sketch Artifact, cli CLIInfo, cfg PanelConfig, reopen bool) {
	u.State, u.Message = "error", "Falha na gravação."
	defer func() {
		a.mu.Lock()
		defer a.mu.Unlock()
		a.uploadRole, a.uploadPort, a.busy = "", "", false
		a.record(u.Role, "SYS", nil, u.Message)
		if reopen {
			if err := a.startPanel(p, u.Role, cfg, true); err != nil {
				a.panelErrors[u.Role] = err.Error()
				a.record(u.Role, "SYS", nil, "Reconexão falhou: "+err.Error())
				u.Message += " O monitor precisa ser reconectado manualmente."
			}
		}
		for i := range p.Uploads {
			if p.Uploads[i].ID == u.ID {
				p.Uploads[i] = u
				break
			}
		}
		if err := a.saveProject(p); err != nil {
			a.eventWarning = "Falha ao indexar a gravação: " + err.Error()
		}
	}()
	report, err := os.Create(filepath.Join(a.uploadDir(p, u.ID), "gravacao.txt"))
	if err != nil {
		u.Message = "Não foi possível criar o relatório de gravação: " + err.Error()
		return
	}
	defer report.Close()
	fmt.Fprintf(report, "SATS Testbed %s | Gravação\nData: %s\nPorta: %s\nComponente: %s\nFQBN: %s\nSketch: %s\nRevisão: %s\nSHA-256: %s\nCompilação: %s\n\n",
		version, u.Created, u.Port, roleName(u.Role), b.FQBN, sketch.Name, sketch.Revision, sketch.SHA256, b.ID)
	buildPath := a.buildDir(p, b.ID)
	src := filepath.Join(a.artifactDir(p, sketch), filepath.FromSlash(sketch.Root))
	in := filepath.Join(buildPath, "entrada", filepath.Base(src))
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Minute)
	defer cancel()
	cmd := arduinoCommand(ctx, cli, "upload", "--fqbn", b.FQBN, "--port", u.Port,
		"--input-dir", filepath.Join(buildPath, "binarios"), in)
	cmd.Stdout, cmd.Stderr = report, report
	if err := cmd.Run(); err != nil {
		fmt.Fprintln(report, "\nErro:", err)
		u.Message = "Falha na gravação. Consulte o relatório."
		return
	}
	u.State, u.Message = "ok", "Arduino CLI confirmou a gravação em "+u.Port+"."
	fmt.Fprintln(report, "\n"+u.Message)
}

func (a *App) getUploadReport(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	p, err := a.project(r.PathValue("id"))
	var id string
	if err == nil {
		for _, u := range p.Uploads {
			if u.ID == r.PathValue("upload") {
				id = u.ID
				break
			}
		}
	}
	a.mu.Unlock()
	if err != nil {
		return err
	}
	if id == "" {
		return missing("Relatório de gravação não encontrado.")
	}
	return serveDownload(w, r, "gravacao.txt", filepath.Join(a.uploadDir(p, id), "gravacao.txt"))
}
