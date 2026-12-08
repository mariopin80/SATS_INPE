package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"mime"
	"mime/multipart"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

const artifactLimit = 80 << 20

type artifactInput struct {
	path string
	open func() (io.ReadCloser, error)
}

var artifactFolders = map[string]string{
	"model":   "modelos/UPPAAL",
	"code":    "codigo-gerado",
	"sketch":  "firmware/sketches",
	"library": "firmware/bibliotecas",
	"guide":   "guias",
	"script":  "ensaios",
	"log":     "ensaios",
	"create":  "modelos/CREATE",
}

func (a *App) artifactDir(p *Project, m Artifact) string {
	dir := filepath.Join(a.projectDir(p.ID), filepath.FromSlash(artifactFolders[m.Kind]))
	if m.Role != "" {
		dir = filepath.Join(dir, m.Role)
	}
	switch m.Kind {
	case "script":
		dir = filepath.Join(dir, m.Phase, "roteiros")
	case "log":
		dir = filepath.Join(dir, m.Phase, m.Run, "logs")
	}
	return filepath.Join(dir, m.ID)
}

func cleanFile(raw string) (string, error) {
	name := strings.ReplaceAll(raw, "\\", "/")
	if !fs.ValidPath(name) || name == "." || len(name) > 220 {
		return "", bad("O pacote contém um caminho inválido.")
	}
	for _, part := range strings.Split(name, "/") {
		if strings.ContainsAny(part, ":*?\"<>|\x00\r\n") || strings.HasSuffix(part, ".") || strings.HasSuffix(part, " ") {
			return "", bad("O pacote contém um nome incompatível com o Windows.")
		}
		base, _, _ := strings.Cut(strings.ToUpper(part), ".")
		switch base {
		case "CON", "PRN", "AUX", "NUL", "COM0", "COM1", "COM2", "COM3", "COM4", "COM5",
			"COM6", "COM7", "COM8", "COM9", "LPT0", "LPT1", "LPT2", "LPT3", "LPT4",
			"LPT5", "LPT6", "LPT7", "LPT8", "LPT9":
			return "", bad("O pacote contém um nome reservado pelo Windows.")
		}
	}
	return name, nil
}

func copyBounded(dst string, source io.Reader, budget *int64) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0700); err != nil {
		return err
	}
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_WRONLY|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	n, err := io.Copy(out, io.LimitReader(source, *budget+1))
	if closeErr := out.Close(); err == nil {
		err = closeErr
	}
	*budget -= n
	if *budget < 0 {
		return bad("O arquivo excedeu o limite desta operação.")
	}
	return err
}

func placeInput(dst string, input artifactInput, budget *int64) error {
	src, err := input.open()
	if err != nil {
		return err
	}
	defer src.Close()
	return copyBounded(dst, src, budget)
}

func dataInput(name string, data []byte) artifactInput {
	return artifactInput{path: name, open: func() (io.ReadCloser, error) {
		return io.NopCloser(bytes.NewReader(data)), nil
	}}
}

func extractZip(filename, dir string) error {
	pkg, err := zip.OpenReader(filename)
	if err != nil {
		return bad("O ZIP está inválido.")
	}
	defer pkg.Close()
	if len(pkg.File) > 1000 {
		return bad("O ZIP contém mais de 1.000 entradas.")
	}
	budget := int64(artifactLimit)
	seen := map[string]bool{}
	for _, entry := range pkg.File {
		if strings.HasPrefix(entry.Name, "__MACOSX/") {
			continue
		}
		name, err := cleanFile(strings.TrimSuffix(entry.Name, "/"))
		if err != nil {
			return err
		}
		if entry.FileInfo().IsDir() {
			continue
		}
		if !entry.Mode().IsRegular() || seen[strings.ToLower(name)] {
			return bad("O ZIP contém um link ou nomes duplicados.")
		}
		seen[strings.ToLower(name)] = true
		open := func() (io.ReadCloser, error) { return entry.Open() }
		if err := placeInput(filepath.Join(dir, filepath.FromSlash(name)), artifactInput{name, open}, &budget); err != nil {
			return err
		}
	}
	return nil
}

var sketchName = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$`)

func arduinoRoot(stage string, m *Artifact) error {
	contents := filepath.Join(stage, "originais")
	if len(m.Files) == 1 && strings.EqualFold(path.Ext(m.Files[0]), ".zip") {
		contents = filepath.Join(stage, "conteudo")
		zipped := filepath.Join(stage, "originais", filepath.FromSlash(m.Files[0]))
		if err := extractZip(zipped, contents); err != nil {
			return err
		}
	}
	var candidates []string
	err := filepath.WalkDir(contents, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			if strings.HasPrefix(d.Name(), ".") {
				return fs.SkipDir
			}
			return nil
		}
		if m.Kind == "library" && strings.EqualFold(d.Name(), "library.properties") {
			candidates = append(candidates, p)
		}
		if m.Kind == "sketch" && strings.EqualFold(filepath.Ext(d.Name()), ".ino") {
			stem := strings.TrimSuffix(d.Name(), filepath.Ext(d.Name()))
			if sketchName.MatchString(stem) && (filepath.Dir(p) == contents || filepath.Base(filepath.Dir(p)) == stem) {
				candidates = append(candidates, p)
			}
		}
		return nil
	})
	if err != nil {
		return err
	}
	if len(candidates) != 1 {
		if m.Kind == "library" {
			return bad("Importe uma biblioteca Arduino por vez, com library.properties.")
		}
		return bad("Importe um sketch por vez. O .ino principal deve ter o mesmo nome da pasta, ou estar na raiz dos arquivos enviados.")
	}
	mainPath := candidates[0]
	dir := filepath.Dir(mainPath)
	if dir == contents && m.Kind == "sketch" {
		stem := strings.TrimSuffix(filepath.Base(mainPath), filepath.Ext(mainPath))
		dir = filepath.Join(stage, "sketch", stem)
		if err := os.CopyFS(dir, os.DirFS(contents)); err != nil {
			return err
		}
	}
	rel, err := filepath.Rel(stage, dir)
	if err != nil {
		return err
	}
	m.Root = filepath.ToSlash(rel)
	return nil
}

func uppaalInfo(filename string) (string, error) {
	file, err := os.Open(filename)
	if err != nil {
		return "", err
	}
	defer file.Close()
	var model struct {
		XMLName   xml.Name   `xml:"nta"`
		Templates []struct{} `xml:"template"`
		Queries   []struct{} `xml:"queries>query"`
	}
	if err = xml.NewDecoder(file).Decode(&model); err != nil || len(model.Templates) == 0 {
		return "", bad("Selecione um XML do UPPAAL com ao menos um template.")
	}
	return fmt.Sprintf("%d templates · %d consultas", len(model.Templates), len(model.Queries)), nil
}

func (a *App) stageArtifact(p *Project, m Artifact, inputs []artifactInput) (Artifact, error) {
	return a.stageArtifactWithLimit(p, m, inputs, artifactLimit)
}

func (a *App) stageArtifactWithLimit(p *Project, m Artifact, inputs []artifactInput, limit int64) (Artifact, error) {
	if len(inputs) == 0 || len(inputs) > 1000 {
		return m, bad("Selecione de 1 a 1.000 arquivos.")
	}
	m.ID, m.Created = newID(), now()
	dest := a.artifactDir(p, m)
	parent := filepath.Dir(dest)
	if err := os.MkdirAll(parent, 0700); err != nil {
		return m, err
	}
	temp, err := os.MkdirTemp(parent, ".import-")
	if err != nil {
		return m, err
	}
	defer os.RemoveAll(temp)

	budget := limit
	seen := map[string]bool{}
	for _, input := range inputs {
		name, err := cleanFile(input.path)
		if err != nil {
			return m, err
		}
		key := strings.ToLower(name)
		if seen[key] {
			return m, bad("Há nomes de arquivo repetidos. Use uma pasta ou um ZIP para preservar os caminhos.")
		}
		seen[key] = true
		if err := placeInput(filepath.Join(temp, "originais", filepath.FromSlash(name)), input, &budget); err != nil {
			return m, err
		}
		m.Files = append(m.Files, name)
	}
	slices.Sort(m.Files)
	digest := sha256.New()
	for _, name := range m.Files {
		if len(m.Files) > 1 {
			digest.Write([]byte(name + "\x00"))
		}
		f, err := os.Open(filepath.Join(temp, "originais", filepath.FromSlash(name)))
		if err != nil {
			return m, err
		}
		if len(m.Files) > 1 {
			stat, err := f.Stat()
			if err != nil {
				f.Close()
				return m, err
			}
			fmt.Fprintf(digest, "%d\x00", stat.Size())
		}
		_, err = io.Copy(digest, f)
		f.Close()
		if err != nil {
			return m, err
		}
	}
	m.SHA256 = hex.EncodeToString(digest.Sum(nil))
	switch m.Kind {
	case "model":
		if len(m.Files) != 1 || !strings.EqualFold(path.Ext(m.Files[0]), ".xml") {
			return m, bad("Importe um modelo XML por vez.")
		}
		m.Detail, err = uppaalInfo(filepath.Join(temp, "originais", filepath.FromSlash(m.Files[0])))
	case "library", "sketch":
		err = arduinoRoot(temp, &m)
	case "code":
		ok := false
		for _, name := range m.Files {
			switch strings.ToLower(path.Ext(name)) {
			case ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".zip":
				ok = true
			}
		}
		if !ok {
			return m, bad("Selecione os fontes C/C++ ou o ZIP da exportação.")
		}
	}
	if err != nil {
		return m, err
	}
	if m.Name == "" {
		m.Name = path.Base(m.Files[0])
		if len(m.Files) > 1 {
			m.Name = fmt.Sprintf("%s e mais %d", m.Name, len(m.Files)-1)
		}
	}
	if err := os.Rename(temp, dest); err != nil {
		return m, err
	}
	return m, nil
}

func (a *App) appendArtifact(p *Project, m Artifact) error {
	p.Artifacts = append(p.Artifacts, m)
	if err := a.saveProject(p); err != nil {
		p.Artifacts = p.Artifacts[:len(p.Artifacts)-1]
		_ = os.RemoveAll(a.artifactDir(p, m))
		return err
	}
	return nil
}

func formInputs(files []*multipart.FileHeader, paths []string) ([]artifactInput, error) {
	if len(paths) > 0 && len(paths) != len(files) {
		return nil, bad("Os caminhos selecionados estão incompletos.")
	}
	out := make([]artifactInput, 0, len(files))
	for i, f := range files {
		name := f.Filename
		if len(paths) > 0 {
			name = paths[i]
		}
		out = append(out, artifactInput{name, func() (io.ReadCloser, error) { return f.Open() }})
	}
	return out, nil
}

func (a *App) postArtifact(w http.ResponseWriter, r *http.Request) error {
	r.Body = http.MaxBytesReader(w, r.Body, artifactLimit+(2<<20))
	if err := r.ParseMultipartForm(4 << 20); err != nil {
		return bad("O pacote é inválido ou excede 80 MiB.")
	}
	defer r.MultipartForm.RemoveAll()
	m := Artifact{
		Kind: r.FormValue("kind"), Name: field(r.FormValue("name"), 100),
		Revision: field(r.FormValue("revision"), 60), Role: r.FormValue("role"),
		Phase: r.FormValue("phase"), Case: field(r.FormValue("case"), 120), Run: r.FormValue("run"),
	}
	if artifactFolders[m.Kind] == "" {
		return bad("Selecione o tipo de arquivo.")
	}
	if (m.Name != "" && !validLabel(m.Name)) || (m.Revision != "" && !validLabel(m.Revision)) {
		return bad("O nome ou a revisão contém uma quebra de linha.")
	}
	if m.Kind == "code" || m.Kind == "sketch" || m.Kind == "create" {
		if !slices.Contains(roles, m.Role) {
			return bad("Selecione o componente.")
		}
	} else {
		m.Role = ""
	}
	if slices.Contains([]string{"model", "code", "sketch", "library", "create"}, m.Kind) && !validLabel(m.Revision) {
		return bad("Informe a revisão do artefato.")
	}
	switch m.Kind {
	case "script":
		m.Run = ""
		if !slices.Contains(phases, m.Phase) || !validLabel(m.Case) {
			return bad("Informe a fase e o caso de teste do roteiro.")
		}
	case "log":
	default:
		m.Phase, m.Case, m.Run = "", "", ""
	}
	inputs, err := formInputs(r.MultipartForm.File["files"], r.MultipartForm.Value["rel"])
	if err != nil {
		return err
	}
	a.mu.Lock()
	p, err := a.project(r.PathValue("id"))
	if err == nil && m.Kind == "log" {
		var run *Run
		for i := range p.Runs {
			if p.Runs[i].ID == m.Run {
				run = &p.Runs[i]
				break
			}
		}
		if run == nil {
			err = bad("Selecione a execução à qual o log pertence.")
		} else {
			m.Phase, m.Case = run.Phase, run.Case
		}
	}
	a.mu.Unlock()
	if err != nil {
		return err
	}
	m, err = a.stageArtifact(p, m, inputs)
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

func disposition(name string) string {
	return mime.FormatMediaType("attachment", map[string]string{"filename": filepath.Base(name)})
}

func serveDownload(w http.ResponseWriter, r *http.Request, filename, target string) error {
	if !regularFile(target) {
		return missing("Arquivo indisponível.")
	}
	w.Header().Set("Content-Disposition", disposition(filename))
	http.ServeFile(w, r, target)
	return nil
}

func (a *App) downloadArtifact(w http.ResponseWriter, r *http.Request) error {
	a.mu.Lock()
	p, err := a.project(r.PathValue("id"))
	var m Artifact
	if err == nil {
		match := p.artifact(r.PathValue("artifact"))
		if match == nil {
			err = missing("Arquivo não encontrado.")
		} else {
			m = *match
		}
	}
	a.mu.Unlock()
	if err != nil {
		return err
	}
	dir := filepath.Join(a.artifactDir(p, m), "originais")
	if len(m.Files) == 1 {
		return serveDownload(w, r, path.Base(m.Files[0]), filepath.Join(dir, filepath.FromSlash(m.Files[0])))
	}
	for _, name := range m.Files {
		if !regularFile(filepath.Join(dir, filepath.FromSlash(name))) {
			return missing("O pacote está incompleto na pasta do projeto.")
		}
	}
	w.Header().Set("Content-Type", "application/zip")
	w.Header().Set("Content-Disposition", disposition("SATS-"+m.Kind+"-"+m.ID+".zip"))
	pkg := zip.NewWriter(w)
	defer pkg.Close()
	for _, name := range m.Files {
		f, err := os.Open(filepath.Join(dir, filepath.FromSlash(name)))
		if err != nil {
			return err
		}
		dst, err := pkg.Create(name)
		if err == nil {
			_, err = io.Copy(dst, f)
		}
		f.Close()
		if err != nil {
			return err
		}
	}
	return nil
}

func (a *App) addDemo(p *Project) error {
	type item struct {
		meta   Artifact
		source string
	}
	items := []item{
		{Artifact{Kind: "model", Revision: "1.0", Name: "SATS v1.0 · UPPAAL"}, "SATS_v1.0.xml"},
		{Artifact{Kind: "create", Role: "obc", Revision: "Nota 2", Name: "OBC · Statechart"}, "OBC_Export.scm"},
		{Artifact{Kind: "create", Role: "pl", Revision: "Nota 2", Name: "Carga útil · Statechart"}, "PL_Export.scm"},
		{Artifact{Kind: "code", Role: "obc", Revision: "Nota 2", Name: "OBC · Código gerado"}, "OBC-code.zip"},
		{Artifact{Kind: "code", Role: "pl", Revision: "Nota 2", Name: "Carga útil · Código gerado"}, "PL-code.zip"},
		{Artifact{Kind: "sketch", Role: "obc", Revision: "I²C 0x13", Name: "SATS_OBC_I2C"}, "SATS_OBC_I2C"},
		{Artifact{Kind: "sketch", Role: "pl", Revision: "I²C 0x13", Name: "SATS_PL_I2C"}, "SATS_PL_I2C"},
		{Artifact{Kind: "guide", Name: "Guia de montagem e gravação"}, "GUIA-BANCADA.md"},
		{Artifact{Kind: "script", Phase: "HIL", Case: "Fluxo nominal e timeout", Name: "Roteiro de ensaio no Arduino"}, "ROTEIRO-HIL.md"},
	}
	for _, item := range items {
		base := "demo/" + item.source
		var inputs []artifactInput
		err := fs.WalkDir(assets, base, func(name string, d fs.DirEntry, err error) error {
			if err != nil || d.IsDir() {
				return err
			}
			content, err := assets.ReadFile(name)
			if err != nil {
				return err
			}
			short := path.Base(name)
			if name != base {
				short = strings.TrimPrefix(name, "demo/")
			}
			inputs = append(inputs, dataInput(short, content))
			return nil
		})
		if err != nil {
			return err
		}
		m, err := a.stageArtifact(p, item.meta, inputs)
		if err != nil {
			return fmt.Errorf("demonstrador: %w", err)
		}
		p.Artifacts = append(p.Artifacts, m)
		if m.Kind == "model" {
			p.run().Model = m.ID
		}
	}
	if len(p.Artifacts) == 0 {
		return errors.New("Demonstrador indisponível.")
	}
	// Prefixos virtuais são usados somente em execuções simuladas.
	p.Panels["obc"] = PanelConfig{Name: "OBC", Port: "SIM-OBC", Baud: 115200, Timestamp: true, Lines: true, Ending: "none"}
	p.Panels["pl"] = PanelConfig{Name: "Carga útil", Port: "SIM-PL", Baud: 115200, Timestamp: true, Lines: true, Ending: "none"}
	return nil
}
