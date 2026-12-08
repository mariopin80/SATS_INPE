"""Projects and revisions stored in the v0.1.0 SATS directory format."""

import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import zipfile
from collections import deque
from datetime import datetime
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

ROLES = {"obc": "OBC", "pl": "Carga útil"}
PHASES = ("MIL", "SIL", "HIL")
KINDS = {
    "model": "Modelo UPPAAL", "create": "Modelo CREATE", "code": "Código gerado",
    "sketch": "Sketch Arduino", "library": "Biblioteca", "guide": "Guia",
    "script": "Roteiro", "log": "Log",
}
LINEAGE = ("model", "create", "code", "sketch")
FOLDERS = {
    "model": "modelos/UPPAAL", "create": "modelos/CREATE", "code": "codigo-gerado",
    "sketch": "firmware/sketches", "library": "firmware/bibliotecas", "guide": "guias",
    "script": "ensaios", "log": "ensaios",
}
ASSETS = Path(__file__).with_name("assets")
DEMO = Path(__file__).resolve().parent.parent / "demo"
MAX_IMPORT = 80 * 1024 * 1024
MAX_FILES = 1000


def now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def local_date(value):
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y · %H:%M")
    except (ValueError, TypeError):
        return value or "—"


def identifier():
    return secrets.token_hex(8)


def checked_id(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{16}", value):
        raise ValueError("Identificador de projeto, artefato ou ensaio inválido.")
    return value


def label(value, title, maximum):
    result = value.strip()
    if not result or len(result) > maximum or any(c in result for c in "\r\n\0"):
        raise ValueError(f"Informe {title} com até {maximum} caracteres.")
    return result


def default_data_dir():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "SATS Testbed"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".sats-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def relative_file(value):
    raw = value.replace("\\", "/")
    parts = raw.split("/")
    if len(raw) > 220 or any(not part or part in (".", "..") for part in parts):
        raise ValueError("O pacote contém um caminho inválido.")
    for part in parts:
        base = part.split(".")[0].upper()
        if (any(c in part for c in ':*?"<>|\0\r\n') or part.endswith((".", " "))
                or base in ("CON", "PRN", "AUX", "NUL")
                or re.fullmatch(r"(COM|LPT)[0-9¹²³]", base)):
            raise ValueError(f"Nome incompatível com Windows: {part}")
    return PurePosixPath(raw)


def source_files(paths, folder=False):
    if not paths:
        raise ValueError("Selecione os arquivos a importar.")
    if not folder:
        return [(p.name, p) for p in paths]
    root = paths[0]
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Selecione uma pasta de arquivos.")
    files = []
    for directory, subdirs, names in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if not d.startswith(".") and d != "__MACOSX")
        for name in sorted(names):
            if name.startswith("."):
                continue
            source = Path(directory) / name
            files.append((source.relative_to(root.parent).as_posix(), source))
            if len(files) > MAX_FILES:
                raise ValueError(f"A pasta excede {MAX_FILES} arquivos.")
    return files


def artifact_label(artifact):
    revision = artifact.get("revision", "")
    return f"{artifact['name']} · {revision}" if revision else artifact["name"]


def zip_sketch_root(path):
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_IMPORT:
            raise ValueError("O ZIP de sketch excede o limite da importação.")
        files = []
        for entry in entries:
            if entry.is_dir() or entry.filename.startswith("__MACOSX/"):
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("O ZIP do sketch contém links simbólicos.")
            files.append(relative_file(entry.filename))
    if len({str(p).casefold() for p in files}) != len(files):
        raise ValueError("O ZIP contém nomes duplicados.")
    return main_sketch(files)


def main_sketch(files):
    candidates = [p for p in files if p.suffix.lower() == ".ino"
                  and (p.parent == PurePosixPath(".") or p.stem == p.parent.name)]
    if len(candidates) != 1:
        raise ValueError("O pacote deve ter um único .ino principal na raiz ou em uma pasta com o mesmo nome.")
    return candidates[0]


class Store:
    def __init__(self, data_dir):
        self.root = Path(data_dir).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.projects = {}
        self.warnings = []
        settings_file = self.root / "preferencias.json"
        try:
            self.settings = read_json(settings_file) if settings_file.exists() else {}
            if not isinstance(self.settings, dict):
                raise ValueError("Preferências inválidas.")
        except (OSError, ValueError) as error:
            self.settings = {}
            self.warnings.append(f"Preferências: {error}")
        for index in sorted((self.root / "projetos").glob("*/projeto.json")):
            try:
                project = read_json(index)
                project_id = checked_id(project["id"])
                if (project_id != index.parent.name or not isinstance(project.get("name"), str)
                        or not isinstance(project.get("artifacts"), list)
                        or not isinstance(project.get("runs"), list)
                        or not any(run["id"] == project.get("activeRun") for run in project["runs"])):
                    raise ValueError("Índice de projeto inválido.")
                self.projects[project_id] = project
            except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
                self.warnings.append(f"{index.parent.name}: {error}")

    def project_dir(self, project):
        return self.root / "projetos" / checked_id(project["id"])

    def sorted_projects(self):
        return sorted(self.projects.values(), key=lambda p: p["name"].casefold())

    def save(self, project):
        write_json(self.project_dir(project) / "projeto.json", project)

    def activate(self, project_id):
        if project_id not in self.projects:
            raise ValueError("Projeto não encontrado.")
        new = {**self.settings, "active": project_id}
        write_json(self.root / "preferencias.json", new)
        self.settings = new
        return self.projects[project_id]

    def create(self, name, demo=False):
        name = label(name, "o nome do projeto", 80)
        for item in self.projects.values():
            if item["name"].casefold() == name.casefold():
                if demo and item.get("demo"):
                    return item
                raise ValueError("Já existe um projeto com esse nome.")
        run = {"id": identifier(), "phase": "SIL" if demo else "HIL",
               "case": "Fluxo nominal · demonstrador" if demo else "Exploratório",
               "mode": "sim" if demo else "real", "created": now()}
        project = {
            "id": identifier(), "name": name, "title": "Bancada de interoperabilidade",
            "created": now(), "demo": demo, "artifacts": [], "runs": [run],
            "activeRun": run["id"], "builds": [], "uploads": [],
            "panels": {role: {"name": caption, "port": "", "baud": 115200,
                               "timestamp": True, "lines": True, "ending": "none"}
                       for role, caption in ROLES.items()},
        }
        directory = self.project_dir(project)
        directory.mkdir(parents=True, exist_ok=False)
        try:
            self.save(project)
            if demo:
                self._add_demo(project, run)
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise
        self.projects[project["id"]] = project
        return project

    @staticmethod
    def artifact(project, artifact_id):
        return next((item for item in project["artifacts"] if item["id"] == artifact_id), None)

    @staticmethod
    def run(project, run_id=None):
        return next((item for item in project["runs"] if item["id"] == (run_id or project["activeRun"])), None)

    def artifact_dir(self, project, artifact):
        kind = artifact["kind"]
        target = self.project_dir(project) / FOLDERS[kind]
        role = artifact.get("role")
        if role in ROLES:
            target /= role
        if kind in ("script", "log"):
            phase = artifact["phase"]
            if phase not in PHASES:
                raise ValueError("Fase de ensaio inválida.")
            target /= phase
            target = target / "roteiros" if kind == "script" else target / checked_id(artifact["run"]) / "logs"
        return target / checked_id(artifact["id"])

    def original_dir(self, project, artifact):
        return self.artifact_dir(project, artifact) / "originais"

    def import_artifact(self, project, *, kind, sources, name="", revision="", role="",
                        phase="", case="", run_id="", related="", detail="", maximum=MAX_IMPORT):
        if kind not in KINDS or not sources or len(sources) > MAX_FILES:
            raise ValueError("Selecione um tipo válido e pelo menos um arquivo.")
        if (kind in ("create", "code", "sketch") and role not in ROLES
                or role and role not in ROLES):
            raise ValueError("Selecione OBC ou Carga útil para esse artefato.")
        if kind in (*LINEAGE, "library"):
            revision = label(revision, "a revisão", 60)
        meta = {"id": identifier(), "kind": kind, "created": now()}
        if role:
            meta["role"] = role
        if revision:
            meta["revision"] = revision
        if related:
            if kind == "model" or kind not in LINEAGE:
                raise ValueError("Este tipo não aceita vínculo de origem.")
            source = self.artifact(project, related)
            previous = LINEAGE[LINEAGE.index(kind) - 1]
            if not source or source["kind"] != previous or source.get("role") not in (None, "", role):
                raise ValueError("Escolha uma revisão de origem do mesmo componente ou compartilhada.")
            meta["source"] = related
        if kind == "script":
            if phase not in PHASES:
                raise ValueError("Selecione a fase do roteiro.")
            meta.update(phase=phase, case=label(case, "o caso de teste", 120))
        if kind == "log":
            run = self.run(project, run_id)
            if not run:
                raise ValueError("Selecione a execução do log.")
            meta.update(phase=run["phase"], case=run["case"], run=run["id"])
        if detail:
            meta["detail"] = detail
        files = {}
        folded = set()
        for raw, path in sources:
            name_in_package = relative_file(raw).as_posix()
            if name_in_package.casefold() in folded or not path.is_file() or path.is_symlink():
                raise ValueError(f"Arquivo repetido, indisponível ou link simbólico: {raw}")
            folded.add(name_in_package.casefold())
            files[name_in_package] = path

        target = self.artifact_dir(project, meta)
        target.parent.mkdir(parents=True, exist_ok=True)
        moved = False
        try:
            with tempfile.TemporaryDirectory(prefix=".import-", dir=target.parent) as temporary:
                staged = Path(temporary) / "artefato"
                originals = staged / "originais"
                digest = hashlib.sha256()
                used = 0
                for item_name in sorted(files):
                    destination = originals / item_name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with files[item_name].open("rb") as source, destination.open("xb") as output:
                        expected_size = os.fstat(source.fileno()).st_size
                        if len(files) > 1:
                            digest.update(f"{item_name}\0{expected_size}\0".encode())
                        copied = 0
                        while block := source.read(1024 * 1024):
                            used += len(block)
                            copied += len(block)
                            if used > maximum:
                                raise ValueError("O tamanho máximo da importação foi excedido.")
                            digest.update(block)
                            output.write(block)
                        if copied != expected_size:
                            raise ValueError(f"O arquivo mudou durante a importação: {item_name}")
                self._inspect(meta, originals, sorted(files))
                first = PurePosixPath(min(files)).name
                default = first if len(files) == 1 else f"{first} e mais {len(files) - 1}"
                if kind == "sketch" and len(files) > 1:
                    default = main_sketch([PurePosixPath(p) for p in files]).stem
                meta.update(name=label(name or default, "o nome do arquivo", 160),
                            files=sorted(files), sha256=digest.hexdigest())
                staged.rename(target)
                moved = True
            project["artifacts"].append(meta)
            try:
                self.save(project)
            except OSError:
                project["artifacts"].pop()
                raise
        except Exception:
            if moved:
                shutil.rmtree(target, ignore_errors=True)
            raise
        return meta

    @staticmethod
    def _inspect(meta, directory, files):
        kind = meta["kind"]
        suffixes = {PurePosixPath(item).suffix.lower() for item in files}
        if kind == "model":
            if len(files) != 1 or suffixes != {".xml"}:
                raise ValueError("Escolha um único XML exportado pelo UPPAAL.")
            root = ElementTree.parse(directory / files[0]).getroot()
            templates = len(root.findall("template"))
            if root.tag != "nta" or templates == 0:
                raise ValueError("O XML não é um modelo UPPAAL com templates.")
            meta["detail"] = f"{templates} templates · {len(root.findall('queries/query'))} consultas"
        if kind == "create" and not (suffixes & {".scm", ".sct", ".zip"}):
            raise ValueError("Escolha um modelo do CREATE em .scm, .sct ou ZIP.")
        if kind == "code" and not (suffixes & {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".zip"}):
            raise ValueError("Escolha os fontes C/C++ e cabeçalhos ou o ZIP da exportação.")
        if kind == "sketch":
            if len(files) == 1 and suffixes == {".zip"}:
                main = zip_sketch_root(directory / files[0])
            else:
                main = main_sketch([PurePosixPath(p) for p in files])
            meta["detail"] = f"Sketch principal: {main.as_posix()}"

    def _add_demo(self, project, run):
        def add(kind, filename, name, rev="", role="", related="", **extras):
            path = DEMO / filename
            paths = source_files([path], folder=path.is_dir())
            return self.import_artifact(project, kind=kind, sources=paths, name=name,
                                        revision=rev, role=role, related=related, **extras)
        model = add("model", "SATS_v1.0.xml", "SATS v1.0 · UPPAAL", "1.0")
        snapshots = {}
        for role, prefix in (("obc", "OBC"), ("pl", "PL")):
            chart = add("create", f"{prefix}_Export.scm", f"{prefix} · Statechart",
                        "Nota 2", role, model["id"])
            code = add("code", f"{prefix}-code.zip", f"{prefix} · Código gerado",
                       "Nota 2", role, chart["id"])
            sketch = add("sketch", f"SATS_{prefix}_I2C", f"SATS_{prefix}_I2C",
                         "I²C 0x13", role, code["id"])
            snapshots[role] = {"model": model["id"], "create": chart["id"],
                               "code": code["id"], "sketch": sketch["id"]}
        add("guide", "GUIA-BANCADA.md", "Guia de montagem e gravação")
        add("script", "ROTEIRO-HIL.md", "Roteiro de ensaio nos dois Unos",
            phase="HIL", case="Fluxo nominal e timeout")
        run.update(model=model["id"], firmware={r: s["sketch"] for r, s in snapshots.items()},
                   revisions=snapshots)
        self.save(project)

    def set_source(self, project, artifact, source_id):
        kind = artifact["kind"]
        if kind not in LINEAGE[1:]:
            raise ValueError("Este tipo não aceita vínculo de origem.")
        if source_id:
            source = self.artifact(project, source_id)
            previous = LINEAGE[LINEAGE.index(kind) - 1]
            if not source or source["kind"] != previous or source.get("role") not in (None, "", artifact.get("role")):
                raise ValueError("Selecione uma revisão de origem compatível.")
        old = artifact.get("source")
        if source_id:
            artifact["source"] = source_id
        else:
            artifact.pop("source", None)
        try:
            self.save(project)
        except OSError:
            if old:
                artifact["source"] = old
            else:
                artifact.pop("source", None)
            raise

    def revisions_for_run(self, run):
        rows = {role: dict(run.get("revisions", {}).get(role, {})) for role in ROLES}
        for role, values in rows.items():
            if run.get("model") and "model" not in values:
                values["model"] = run["model"]
            sketch = run.get("firmware", {}).get(role)
            if sketch and "sketch" not in values:
                values["sketch"] = sketch
        return rows

    def save_run(self, project, phase, case, mode, revisions, run=None):
        if phase not in PHASES or mode not in ("real", "sim"):
            raise ValueError("Selecione fase e fonte da captura.")
        case = label(case, "o caso de teste", 120)
        result = {"id": identifier(), "phase": phase, "case": case, "mode": mode,
                  "created": now(), "revisions": revisions}
        for role, parts in revisions.items():
            for kind, item_id in parts.items():
                item = self.artifact(project, item_id)
                if not item or item["kind"] != kind or item.get("role") not in (None, "", role):
                    raise ValueError("A revisão escolhida pertence a outro tipo ou componente.")
                if item.get("source") and kind in LINEAGE[1:]:
                    previous = LINEAGE[LINEAGE.index(kind) - 1]
                    if parts.get(previous) and parts[previous] != item["source"]:
                        raise ValueError(f"A origem de {item['name']} é diferente da revisão selecionada.")
        if run:
            old = run.copy()
            run["revisions"] = revisions
            for key in ("model", "firmware"):
                run.pop(key, None)
            try:
                self.save(project)
            except OSError:
                run.clear()
                run.update(old)
                raise
            return run
        project["runs"].append(result)
        previous = project.get("activeRun")
        project["activeRun"] = result["id"]
        try:
            self.save(project)
        except OSError:
            project["runs"].pop()
            project["activeRun"] = previous
            raise
        return result

    def choose_run(self, project, run_id):
        if not self.run(project, run_id):
            raise ValueError("Execução não encontrada.")
        previous = project["activeRun"]
        project["activeRun"] = run_id
        try:
            self.save(project)
        except OSError:
            project["activeRun"] = previous
            raise

    def journal(self, project, run):
        if run["phase"] not in PHASES:
            raise ValueError("Fase de ensaio inválida.")
        return self.project_dir(project) / "ensaios" / run["phase"] / checked_id(run["id"]) / "captura.jsonl"

    def recent_events(self, project, run, limit=600):
        target = self.journal(project, run)
        events = deque(maxlen=limit)
        if target.exists():
            with target.open("rb") as stream:
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    events.append(json.loads(line))
        return list(events)
