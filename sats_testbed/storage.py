"""Project directories, artifact revisions and test records."""

import base64
import copy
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

from .i18n import tr

ROLES = {"obc": "OBC", "pl": "Carga útil"}
PHASES = ("MIL", "SIL", "HIL")
VERDICTS = {"": "Não informado", "pass": "Aprovado", "fail": "Reprovado", "inconclusive": "Inconclusivo"}
DEFAULT_BENCH_TITLE = "Bancada de interoperabilidade"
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
WINDOWS_DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])")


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
        raise ValueError(tr("Identificador de projeto, artefato ou ensaio inválido."))
    return value


def label(value, title, maximum):
    result = value.strip()
    if not result or len(result) > maximum or any(c in result for c in "\r\n\0"):
        raise ValueError(tr("Informe {field} com até {maximum} caracteres.", field=tr(title), maximum=maximum))
    return result


def folder_name(value, fallback):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip().rstrip(". ")
    if not name:
        return fallback
    if WINDOWS_DEVICE.fullmatch(name.partition(".")[0].rstrip().upper()):
        return "_" + name
    return name


def available_folder(parent, name):
    occupied = {entry.name.casefold() for entry in parent.iterdir()} if parent.exists() else set()
    path = parent / name
    suffix = 1
    while path.name.casefold() in occupied:
        suffix += 1
        path = parent / f"{name} ({suffix})"
    return path


def available_file(parent, name):
    occupied = {entry.name.casefold() for entry in parent.iterdir()} if parent.exists() else set()
    original = Path(name)
    path = parent / name
    suffix = 1
    while path.name.casefold() in occupied:
        suffix += 1
        path = parent / f"{original.stem} ({suffix}){original.suffix}"
    return path


def trial_folder(parent, number, case):
    caption = folder_name(case, "Ensaio")[:60].rstrip(". ")
    return available_folder(parent, f"{number:03d}-{caption}").name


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
        raise ValueError(tr("O pacote contém um caminho inválido."))
    for part in parts:
        base = part.split(".")[0].upper()
        if (any(c in part for c in ':*?"<>|\0\r\n') or part.endswith((".", " "))
                or base in ("CON", "PRN", "AUX", "NUL")
                or re.fullmatch(r"(COM|LPT)[0-9¹²³]", base)):
            raise ValueError(tr("Nome incompatível com Windows: {name}", name=part))
    return PurePosixPath(raw)


def source_files(paths, folder=False):
    if not paths:
        raise ValueError(tr("Selecione os arquivos a importar."))
    if not folder:
        return [(p.name, p) for p in paths]
    root = paths[0]
    if not root.is_dir() or root.is_symlink():
        raise ValueError(tr("Selecione uma pasta de arquivos."))
    files = []
    for directory, subdirs, names in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if not d.startswith(".") and d != "__MACOSX")
        for name in sorted(names):
            if name.startswith("."):
                continue
            source = Path(directory) / name
            files.append((source.relative_to(root.parent).as_posix(), source))
            if len(files) > MAX_FILES:
                raise ValueError(tr("A pasta excede {count} arquivos.", count=MAX_FILES))
    return files


def artifact_label(artifact):
    revision = artifact.get("revision", "")
    return f"{artifact['name']} · {revision}" if revision else artifact["name"]


def zip_sketch_root(path):
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_IMPORT:
            raise ValueError(tr("O ZIP de sketch excede o limite da importação."))
        files = []
        for entry in entries:
            if entry.is_dir() or entry.filename.startswith("__MACOSX/"):
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(tr("O ZIP do sketch contém links simbólicos."))
            files.append(relative_file(entry.filename))
    if len({str(p).casefold() for p in files}) != len(files):
        raise ValueError(tr("O ZIP contém nomes duplicados."))
    return main_sketch(files)


def main_sketch(files):
    candidates = [p for p in files if p.suffix.lower() == ".ino"
                  and (p.parent == PurePosixPath(".") or p.stem == p.parent.name)]
    if len(candidates) != 1:
        raise ValueError(tr("O pacote deve ter um único .ino principal na raiz ou em uma pasta com o mesmo nome."))
    return candidates[0]


class Store:
    def __init__(self, data_dir):
        self.root = Path(data_dir).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.projects = {}
        self.project_dirs = {}
        self.warnings = []
        settings_file = self.root / "preferencias.json"
        try:
            self.settings = read_json(settings_file) if settings_file.exists() else {}
            if not isinstance(self.settings, dict):
                raise ValueError(tr("Preferências inválidas."))
        except (OSError, ValueError) as error:
            self.settings = {}
            self.warnings.append(tr("Preferências: {error}", error=error))
        for index in sorted((self.root / "projetos").glob("*/projeto.json")):
            if index.is_symlink() or index.parent.is_symlink() or index.parent.is_junction():
                continue
            try:
                self._recover_removal(index.parent)
                self._recover_trial_paths(index.parent)
                project = read_json(index)
                project_id = checked_id(project["id"])
                if (not isinstance(project.get("name"), str)
                        or not isinstance(project.get("artifacts"), list)
                        or not isinstance(project.get("runs"), list)
                        or (project["runs"] and not any(run["id"] == project.get("activeRun") for run in project["runs"]))
                        or (not project["runs"] and project.get("activeRun"))):
                    raise ValueError(tr("Índice de projeto inválido."))
                if project_id in self.projects:
                    raise ValueError(tr("O identificador do projeto já está em uso."))
                self.projects[project_id] = project
                self.project_dirs[project_id] = index.parent
                try:
                    self._compact_trial_paths(project)
                except (OSError, ValueError) as error:
                    self.warnings.append(tr("Falha ao reorganizar os ensaios: {error}", error=error))
            except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
                self.warnings.append(f"{index.parent.name}: {error}")

    def project_dir(self, project):
        return self.project_dirs[checked_id(project["id"])]

    def sorted_projects(self):
        return sorted(self.projects.values(), key=lambda p: p["name"].casefold())

    def save(self, project):
        write_json(self.project_dir(project) / "projeto.json", project)

    def activate(self, project_id):
        if project_id not in self.projects:
            raise ValueError(tr("Projeto não encontrado."))
        new = {**self.settings, "active": project_id}
        write_json(self.root / "preferencias.json", new)
        self.settings = new
        return self.projects[project_id]

    def set_language(self, language):
        settings = {**self.settings, "language": language}
        write_json(self.root / "preferencias.json", settings)
        self.settings = settings

    def create(self, name, demo=False):
        name = label(name, "o nome do projeto", 80)
        if demo:
            existing = next((item for item in self.projects.values() if item.get("demo")), None)
            if existing:
                return existing
        run = {"id": identifier(), "phase": "SIL" if demo else "HIL",
               "case": "Fluxo nominal · demonstrador" if demo else "",
               "mode": "sim" if demo else "real", "created": now()}
        run["folder"] = "001-" + folder_name(run["case"], "Ensaio")[:60].rstrip(". ")
        project = {
            "id": identifier(), "name": name, "title": DEFAULT_BENCH_TITLE,
            "created": now(), "demo": demo, "artifacts": [], "runs": [run] if demo else [],
            "activeRun": run["id"] if demo else None, "builds": [], "uploads": [],
            "panels": {role: {"name": caption, "port": "", "baud": 115200,
                               "timestamp": True, "lines": True, "ending": "none"}
                       for role, caption in ROLES.items()},
        }
        parent = self.root / "projetos"
        directory = available_folder(parent, folder_name(name, "Projeto"))
        directory.mkdir(parents=True, exist_ok=False)
        self.project_dirs[project["id"]] = directory
        try:
            self.save(project)
            if demo:
                self._add_demo(project, run)
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            del self.project_dirs[project["id"]]
            raise
        self.projects[project["id"]] = project
        return project

    @staticmethod
    def artifact(project, artifact_id):
        return next((item for item in project["artifacts"] if item["id"] == artifact_id), None)

    @staticmethod
    def run(project, run_id=None):
        return next((item for item in project["runs"] if item["id"] == (run_id or project.get("activeRun"))), None)

    def run_dir(self, project, run):
        if run["phase"] not in PHASES:
            raise ValueError(tr("Fase de ensaio inválida."))
        name = run.get("folder", checked_id(run["id"]))
        if len(relative_file(name).parts) != 1:
            raise ValueError(tr("Pasta de ensaio inválida."))
        return self.project_dir(project) / "ensaios" / run["phase"] / name

    def _trial_destination(self, project, artifact, files, root=None):
        if artifact["kind"] == "log":
            base = self.run_dir(project, self.run(project, artifact["run"]))
        else:
            base = self.project_dir(project) / "ensaios" / artifact["phase"] / "roteiros"
        if root is not None:
            base = root / base.relative_to(self.project_dir(project) / "ensaios")
        first = min(files)
        if len(files) == 1:
            filename = PurePosixPath(first).name
            if artifact["kind"] == "log" and filename.casefold() == "captura.jsonl":
                filename = "captura-importada.jsonl"
            target = available_file(base, filename)
            return base, {target.name: files[first]}
        package = folder_name(artifact.get("name") or PurePosixPath(first).stem, "Pacote")[:60].rstrip(". ")
        return available_folder(base, package), files

    @staticmethod
    def _recover_trial_paths(directory):
        marker = directory / ".ensaios-migration.json"
        if not marker.exists():
            return
        record = read_json(marker)
        name = record["staging"]
        if (len(relative_file(name).parts) != 1 or not name.startswith(".ensaios-")
                or (directory.parent / name).is_symlink()):
            raise ValueError(tr("Registro de reorganização de ensaios inválido."))
        staging = directory.parent / name
        backup = staging / "original"
        current = directory / "ensaios"
        if backup.exists():
            if current.exists():
                shutil.rmtree(current)
            backup.rename(current)
        elif not record["hadTrials"] and current.exists():
            shutil.rmtree(current)
        write_json(directory / "projeto.json", read_json(staging / "indice-anterior.json"))
        marker.unlink()
        shutil.rmtree(staging)

    def _compact_trial_paths(self, project):
        pending_runs = any("folder" not in run for run in project["runs"])
        pending_files = any(item["kind"] in ("script", "log") and "storagePath" not in item
                            for item in project["artifacts"])
        if not pending_runs and not pending_files:
            return
        directory = self.project_dir(project)
        trials = directory / "ensaios"
        staging = Path(tempfile.mkdtemp(prefix=".ensaios-", dir=directory.parent))
        marker = directory / ".ensaios-migration.json"
        updated = copy.deepcopy(project)
        prepared = staging / "prepared"
        try:
            if trials.exists():
                for path in trials.rglob("*"):
                    if path.is_symlink() or path.is_junction():
                        raise ValueError(tr("O projeto contém um link que não pode ser exportado: {name}", name=path.name))
                shutil.copytree(trials, prepared)
            else:
                prepared.mkdir()
            for number, run in enumerate(updated["runs"], 1):
                if "folder" in run:
                    continue
                old = self.run_dir(project, run).relative_to(trials)
                run["folder"] = trial_folder(prepared / run["phase"], number, run["case"])
                source = prepared / old
                target = prepared / run["phase"] / run["folder"]
                if source.exists():
                    source.rename(target)
            for artifact in updated["artifacts"]:
                if artifact["kind"] not in ("script", "log") or "storagePath" in artifact:
                    continue
                original = self.artifact_dir(project, artifact).relative_to(trials)
                if artifact["kind"] == "log":
                    run = self.run(updated, artifact["run"])
                    original = Path(run["phase"]) / run["folder"] / "logs" / checked_id(artifact["id"])
                source = prepared / original
                originals = source / "originais"
                for name in artifact["files"]:
                    if not (originals / relative_file(name)).is_file():
                        raise ValueError(tr("Arquivo indisponível: {name}", name=name))
                sources = {name: originals / relative_file(name) for name in artifact["files"]}
                target, files = self._trial_destination(updated, artifact, sources, root=prepared)
                target.mkdir(parents=True, exist_ok=True)
                for name, path in files.items():
                    destination = target / relative_file(name)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, destination)
                for path in originals.rglob("*"):
                    if path.is_file() and path not in sources.values():
                        relative = path.relative_to(originals)
                        parent = target / relative.parent
                        parent.mkdir(parents=True, exist_ok=True)
                        destination = available_file(parent, relative.name)
                        shutil.copy2(path, destination)
                artifact["files"] = sorted(files)
                artifact["storagePath"] = (Path("ensaios") / target.relative_to(prepared)).as_posix()
                shutil.rmtree(source)
            for path in sorted(prepared.rglob("*"), key=lambda path: len(path.parts), reverse=True):
                if path.is_dir() and not any(path.iterdir()):
                    path.rmdir()
            shutil.copy2(directory / "projeto.json", staging / "indice-anterior.json")
            # The marker makes an interrupted directory/index swap recoverable on the next open.
            write_json(marker, {"staging": staging.name, "hadTrials": trials.exists()})
            if trials.exists():
                trials.rename(staging / "original")
            prepared.rename(trials)
            self.save(updated)
            marker.unlink()
        except Exception:
            if marker.exists():
                self._recover_trial_paths(directory)
            else:
                shutil.rmtree(staging)
            raise
        shutil.rmtree(staging, ignore_errors=True)
        project.clear()
        project.update(updated)

    def artifact_base(self, project, artifact):
        kind = artifact["kind"]
        target = self.project_dir(project) / FOLDERS[kind]
        role = artifact.get("role")
        if role in ROLES:
            target /= role
        if kind in ("script", "log"):
            phase = artifact["phase"]
            if phase not in PHASES:
                raise ValueError(tr("Fase de ensaio inválida."))
            target /= phase
            target = target / "roteiros" if kind == "script" else target / checked_id(artifact["run"]) / "logs"
        return target

    def artifact_dir(self, project, artifact):
        if "storagePath" in artifact:
            path = relative_file(artifact["storagePath"])
            if artifact["kind"] not in ("script", "log") or path.parts[0] != "ensaios":
                raise ValueError(tr("Pasta de ensaio inválida."))
            return self.project_dir(project) / path
        version_folder = artifact.get("versionFolder")
        if version_folder is not None:
            if (artifact["kind"] not in (*LINEAGE, "library") or
                    len(relative_file(version_folder).parts) != 1):
                raise ValueError(tr("Pasta de versão inválida no índice do projeto."))
            return self.artifact_base(project, artifact) / version_folder
        return self.artifact_base(project, artifact) / checked_id(artifact["id"])

    def original_dir(self, project, artifact):
        directory = self.artifact_dir(project, artifact)
        return directory if "versionFolder" in artifact or "storagePath" in artifact else directory / "originais"

    def import_artifact(self, project, *, kind, sources, name="", revision="", role="",
                        phase="", case="", run_id="", related="", detail="", maximum=MAX_IMPORT):
        if kind not in KINDS or not sources or len(sources) > MAX_FILES:
            raise ValueError(tr("Selecione um tipo válido e pelo menos um arquivo."))
        if (kind in ("create", "code", "sketch") and role not in ROLES
                or role and role not in ROLES):
            raise ValueError(tr("Selecione OBC ou Carga útil para esse artefato."))
        if kind in (*LINEAGE, "library"):
            revision = label(revision, "a revisão", 60)
        meta = {"id": identifier(), "kind": kind, "created": now()}
        if name:
            meta["name"] = label(name, "o nome do arquivo", 160)
        if role:
            meta["role"] = role
        if revision:
            meta["revision"] = revision
        if related:
            if kind == "model" or kind not in LINEAGE:
                raise ValueError(tr("Este tipo não aceita vínculo de origem."))
            source = self.artifact(project, related)
            previous = LINEAGE[LINEAGE.index(kind) - 1]
            if not source or source["kind"] != previous or source.get("role") not in (None, "", role):
                raise ValueError(tr("Escolha uma revisão de origem do mesmo componente ou compartilhada."))
            meta["source"] = related
        if kind == "script":
            if phase not in PHASES:
                raise ValueError(tr("Selecione a fase do roteiro."))
            meta.update(phase=phase, case=label(case, "o caso de teste", 120))
        if kind == "log":
            run = self.run(project, run_id)
            if not run:
                raise ValueError(tr("Selecione a execução do log."))
            meta.update(phase=run["phase"], case=run["case"], run=run["id"])
        if detail:
            meta["detail"] = detail
        files = {}
        folded = set()
        for raw, path in sources:
            name_in_package = relative_file(raw).as_posix()
            if name_in_package.casefold() in folded or not path.is_file() or path.is_symlink():
                raise ValueError(tr("Arquivo repetido, indisponível ou link simbólico: {name}", name=raw))
            folded.add(name_in_package.casefold())
            files[name_in_package] = path

        if revision and kind in (*LINEAGE, "library"):
            base = self.artifact_base(project, meta)
            meta["versionFolder"] = available_folder(base, folder_name(revision, "Versão")).name
        default_name = PurePosixPath(min(files)).name
        direct_file = kind in ("script", "log") and len(files) == 1
        if kind in ("script", "log"):
            base, files = self._trial_destination(project, meta, files)
            meta["storagePath"] = base.relative_to(self.project_dir(project)).as_posix()
        target = self.artifact_dir(project, meta)
        if direct_file:
            target /= next(iter(files))
        target.parent.mkdir(parents=True, exist_ok=True)
        moved = False
        try:
            with tempfile.TemporaryDirectory(prefix=".import-", dir=target.parent) as temporary:
                staged = Path(temporary) / "artefato"
                originals = staged if "versionFolder" in meta or "storagePath" in meta else staged / "originais"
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
                                raise ValueError(tr("O tamanho máximo da importação foi excedido."))
                            digest.update(block)
                            output.write(block)
                        if copied != expected_size:
                            raise ValueError(tr("O arquivo mudou durante a importação: {name}", name=item_name))
                self._inspect(meta, originals, sorted(files))
                first = PurePosixPath(min(files)).name
                default = default_name if len(files) == 1 else f"{first} e mais {len(files) - 1}"
                if kind == "sketch" and len(files) > 1:
                    default = main_sketch([PurePosixPath(p) for p in files]).stem
                meta.update(name=label(name or default, "o nome do arquivo", 160), defaultName=default,
                            files=sorted(files), sha256=digest.hexdigest())
                if target.exists() or target.is_symlink():
                    raise FileExistsError(tr("A pasta de destino já existe. Importe novamente."))
                (originals / next(iter(files)) if direct_file else staged).rename(target)
                moved = True
            project["artifacts"].append(meta)
            try:
                self.save(project)
            except OSError:
                project["artifacts"].pop()
                raise
        except Exception:
            if moved:
                if direct_file:
                    target.unlink(missing_ok=True)
                else:
                    shutil.rmtree(target, ignore_errors=True)
            raise
        return meta

    @staticmethod
    def _inspect(meta, directory, files):
        kind = meta["kind"]
        suffixes = {PurePosixPath(item).suffix.lower() for item in files}
        if kind == "model":
            if len(files) != 1 or suffixes != {".xml"}:
                raise ValueError(tr("Escolha um único XML exportado pelo UPPAAL."))
            root = ElementTree.parse(directory / files[0]).getroot()
            templates = len(root.findall("template"))
            if root.tag != "nta" or templates == 0:
                raise ValueError(tr("O XML não é um modelo UPPAAL com templates."))
            meta["detail"] = f"{templates} templates · {len(root.findall('queries/query'))} consultas"
        if kind == "create" and not (suffixes & {".scm", ".sct", ".zip"}):
            raise ValueError(tr("Escolha um modelo do CREATE em .scm, .sct ou ZIP."))
        if kind == "code" and not (suffixes & {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".zip"}):
            raise ValueError(tr("Escolha os fontes C/C++ e cabeçalhos ou o ZIP da exportação."))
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
            raise ValueError(tr("Este tipo não aceita vínculo de origem."))
        if source_id:
            source = self.artifact(project, source_id)
            previous = LINEAGE[LINEAGE.index(kind) - 1]
            if not source or source["kind"] != previous or source.get("role") not in (None, "", artifact.get("role")):
                raise ValueError(tr("Selecione uma revisão de origem compatível."))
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
        run = run or {}
        rows = {role: dict(run.get("revisions", {}).get(role, {})) for role in ROLES}
        for role, values in rows.items():
            if run.get("model") and "model" not in values:
                values["model"] = run["model"]
            sketch = run.get("firmware", {}).get(role)
            if sketch and "sketch" not in values:
                values["sketch"] = sketch
        return rows

    def save_run(self, project, phase, case, mode, revisions, run=None, *, verification=None, repeated_from=None):
        if phase not in PHASES or mode not in ("real", "sim"):
            raise ValueError(tr("Selecione fase e fonte da captura."))
        case = label(case, "o caso de teste", 120)
        result = {"id": identifier(), "phase": phase, "case": case, "mode": mode,
                  "created": now(), "revisions": revisions}
        result["folder"] = trial_folder(self.project_dir(project) / "ensaios" / phase,
                                        len(project["runs"]) + 1, case)
        if repeated_from:
            if not self.run(project, repeated_from):
                raise ValueError(tr("Execução não encontrada."))
            result["repeatedFrom"] = repeated_from
        if verification is not None:
            requirement = verification.get("requirement", "").strip()
            verdict = verification.get("verdict", "")
            if verdict not in VERDICTS:
                raise ValueError(tr("Selecione um veredito válido."))
            result["verification"] = {
                "requirement": label(requirement, "o ID do requisito", 120) if requirement else "",
                "expected": verification.get("expected", "").strip(),
                "observed": verification.get("observed", "").strip(),
                "verdict": verdict,
            }
        for role, parts in revisions.items():
            for kind, item_id in parts.items():
                item = self.artifact(project, item_id)
                if not item or item["kind"] != kind or item.get("role") not in (None, "", role):
                    raise ValueError(tr("A revisão escolhida pertence a outro tipo ou componente."))
                if item.get("source") and kind in LINEAGE[1:]:
                    previous = LINEAGE[LINEAGE.index(kind) - 1]
                    if parts.get(previous) and parts[previous] != item["source"]:
                        raise ValueError(tr("A origem de {name} é diferente da revisão selecionada.", name=item["name"]))
        if run:
            old = run.copy()
            run["revisions"] = revisions
            if verification is not None:
                run["verification"] = result["verification"]
            for key in ("model", "firmware"):
                run.pop(key, None)
            try:
                self.save(project)
            except OSError:
                run.clear()
                run.update(old)
                raise
            return run
        if repeated_from and "verification" in result:
            result["verification"].update(observed="", verdict="")
        occupied = {r.get("folder", "").casefold() for r in project["runs"] if r["phase"] == phase}
        base_folder = result["folder"]
        suffix = 1
        while result["folder"].casefold() in occupied:
            suffix += 1
            result["folder"] = f"{base_folder} ({suffix})"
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

    def export_project(self, project, target):
        directory = self.project_dir(project).resolve()
        target = Path(target)
        if target.suffix.lower() != ".zip":
            raise ValueError(tr("Escolha um nome de arquivo com a extensão .zip."))
        if target.resolve().is_relative_to(directory):
            raise ValueError(tr("Salve o ZIP fora da pasta do projeto."))
        if not (directory / "projeto.json").is_file():
            raise ValueError(tr("O índice do projeto não foi encontrado."))

        def walk_error(error):
            raise error

        with tempfile.TemporaryDirectory(prefix=".sats-export-", dir=target.parent) as staging:
            prepared = Path(staging) / "projeto.zip"
            with zipfile.ZipFile(prepared, "w", zipfile.ZIP_DEFLATED) as archive:
                for parent, folders, files in directory.walk(on_error=walk_error):
                    archive.write(parent, parent.relative_to(directory.parent))
                    file_names = set(files)
                    for name in sorted(folders + files):
                        path = parent / name
                        if path.is_symlink() or path.is_junction():
                            raise ValueError(tr("O projeto contém um link que não pode ser exportado: {name}",
                                                name=path.relative_to(directory)))
                        if name in file_names:
                            if not path.is_file():
                                raise ValueError(tr("Arquivo indisponível: {name}", name=name))
                            archive.write(path, path.relative_to(directory.parent))
            with zipfile.ZipFile(prepared) as archive:
                failure = archive.testzip()
                if failure:
                    raise ValueError(tr("O ZIP contém um arquivo danificado: {name}", name=failure))
                archive.getinfo(f"{directory.name}/projeto.json")
                members = set(archive.namelist())
                for item in project["artifacts"]:
                    originals = self.original_dir(project, item)
                    for name in item["files"]:
                        file = originals / relative_file(name)
                        if file.relative_to(directory.parent).as_posix() not in members:
                            raise ValueError(tr("Arquivo indisponível: {name}", name=file.relative_to(directory)))
            os.replace(prepared, target)

    def choose_run(self, project, run_id):
        if not self.run(project, run_id):
            raise ValueError(tr("Execução não encontrada."))
        previous = project["activeRun"]
        project["activeRun"] = run_id
        try:
            self.save(project)
        except OSError:
            project["activeRun"] = previous
            raise

    def journal(self, project, run):
        if run["phase"] not in PHASES:
            raise ValueError(tr("Fase de ensaio inválida."))
        return self.run_dir(project, run) / "captura.jsonl"

    def recent_events(self, project, run, limit=600):
        if run is None:
            return []
        target = self.journal(project, run)
        events = deque(maxlen=limit)
        if target.exists():
            with target.open("rb") as stream:
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    events.append(json.loads(line))
        return list(events)


    def folder_preference(self, key):
        value = self.settings.get("folders", {}).get(key, "")
        path = Path(value).expanduser() if value else Path.home()
        return str(path if path.is_dir() else Path.home())

    def remember_folder(self, key, directory):
        directory = Path(directory).resolve()
        if not directory.is_dir():
            return
        settings = {**self.settings, "folders": {**self.settings.get("folders", {}), key: str(directory)}}
        write_json(self.root / "preferencias.json", settings)
        self.settings = settings

    @staticmethod
    def default_artifact_name(item):
        if item.get("defaultName"):
            return item["defaultName"]
        files = item["files"]
        if item["kind"] == "sketch" and len(files) > 1:
            return main_sketch([PurePosixPath(name) for name in files]).stem
        first = PurePosixPath(min(files)).name
        return first if len(files) == 1 else f"{first} e mais {len(files) - 1}"

    def rename_artifact(self, project, item, name):
        name = label(name or self.default_artifact_name(item), "o nome do arquivo", 160)
        old = item["name"]
        item["name"] = name
        try:
            self.save(project)
        except Exception:
            item["name"] = old
            raise

    def artifact_dependencies(self, project, item):
        dependencies = [tr("Origem de {name}", name=artifact_label(other))
                        for other in project["artifacts"] if other.get("source") == item["id"]]
        for run in project["runs"]:
            if any(item["id"] in parts.values() for parts in self.revisions_for_run(run).values()):
                dependencies.append(tr("Ensaio {case} ({phase}, {id})", case=run["case"],
                                       phase=run["phase"], id=run["id"]))
        for record in project.get("builds", []) + project.get("uploads", []):
            if item["id"] in json.dumps(record, ensure_ascii=False):
                dependencies.append(tr("Registro de compilação ou gravação"))
        return dependencies

    @staticmethod
    def _recover_removal(directory):
        marker = directory / ".remocao.json"
        if not marker.exists():
            return
        record = read_json(marker)
        name = record["staging"]
        if len(relative_file(name).parts) != 1 or not name.startswith(".remocao-"):
            raise ValueError(tr("Registro de exclusão inválido."))
        staging = directory.parent / name
        if staging.is_symlink():
            raise ValueError(tr("Registro de exclusão inválido."))
        for number, relative in enumerate(record["paths"]):
            saved = staging / str(number)
            target = directory / relative_file(relative)
            if saved.exists():
                if target.exists():
                    raise ValueError(tr("Não foi possível recuperar a exclusão."))
                target.parent.mkdir(parents=True, exist_ok=True)
                saved.rename(target)
        write_json(directory / "projeto.json", read_json(staging / "indice-anterior.json"))
        marker.unlink()
        shutil.rmtree(staging)

    def _remove_entries(self, project, updated, paths):
        directory = self.project_dir(project)
        staging = Path(tempfile.mkdtemp(prefix=".remocao-", dir=directory.parent))
        marker = directory / ".remocao.json"
        paths = list(dict.fromkeys(paths))
        try:
            for path in paths:
                if not path.is_relative_to(directory) or path == directory or path.is_symlink():
                    raise ValueError(tr("Caminho de exclusão inválido."))
            write_json(staging / "indice-anterior.json", project)
            write_json(marker, {"staging": staging.name,
                                "paths": [p.relative_to(directory).as_posix() for p in paths]})
            for number, path in enumerate(paths):
                if path.exists():
                    path.rename(staging / str(number))
            self.save(updated)
            marker.unlink()
        except Exception:
            if marker.exists():
                self._recover_removal(directory)
            else:
                shutil.rmtree(staging, ignore_errors=True)
            raise
        project.clear()
        project.update(updated)
        shutil.rmtree(staging, ignore_errors=True)

    def delete_artifact(self, project, item):
        if self.artifact_dependencies(project, item):
            raise ValueError(tr("O arquivo possui vínculos e não pode ser excluído."))
        originals = self.original_dir(project, item)
        paths = [originals / relative_file(name) for name in item["files"]]
        # File-level removal keeps neighbouring logs, captures and unregistered files.
        updated = copy.deepcopy(project)
        updated["artifacts"] = [a for a in updated["artifacts"] if a["id"] != item["id"]]
        for other in updated["artifacts"]:
            other_paths = {self.original_dir(project, other) / relative_file(n) for n in other["files"]}
            if set(paths) & other_paths:
                raise ValueError(tr("O arquivo possui vínculos e não pode ser excluído."))
        self._remove_entries(project, updated, paths)

    def delete_run(self, project, run):
        directory = self.run_dir(project, run)
        logs = [a for a in project["artifacts"] if a.get("run") == run["id"] and a["kind"] == "log"]
        log_ids = {a["id"] for a in logs}
        for item in logs:
            if self.artifact_dependencies(project, item):
                raise ValueError(tr("O arquivo possui vínculos e não pode ser excluído."))
        for item in project["artifacts"]:
            if item["id"] not in log_ids and self.original_dir(project, item).is_relative_to(directory):
                raise ValueError(tr("A pasta contém arquivos compartilhados com outro registro."))
        paths = [directory]
        for item in logs:
            paths.extend(self.original_dir(project, item) / relative_file(n) for n in item["files"]
                         if not (self.original_dir(project, item) / relative_file(n)).is_relative_to(directory))
        updated = copy.deepcopy(project)
        updated["runs"] = [r for r in updated["runs"] if r["id"] != run["id"]]
        updated["artifacts"] = [a for a in updated["artifacts"] if a["id"] not in log_ids]
        if updated.get("activeRun") == run["id"]:
            updated["activeRun"] = updated["runs"][-1]["id"] if updated["runs"] else None
        self._remove_entries(project, updated, paths)

    def rename_project(self, project, name):
        name = label(name, "o nome do projeto", 80)
        old_dir = self.project_dir(project)
        desired = folder_name(name, "Projeto")
        target = (old_dir.parent / desired if old_dir.name.casefold() == desired.casefold()
                  else available_folder(old_dir.parent, desired))
        old_name = project["name"]
        moved = old_dir.name != target.name
        intermediate = old_dir.parent / (".renomear-" + identifier())
        location = old_dir
        try:
            if moved:
                if old_dir.name.casefold() == target.name.casefold():
                    old_dir.rename(intermediate)
                    location = intermediate
                    intermediate.rename(target)
                    location = target
                else:
                    old_dir.rename(target)
                    location = target
            self.project_dirs[project["id"]] = target
            project["name"] = name
            self.save(project)
        except Exception:
            project["name"] = old_name
            if location.name != old_dir.name and location.exists():
                location.rename(old_dir)
            self.project_dirs[project["id"]] = old_dir
            raise

    def integrity(self, project, item):
        result = {"id": item["id"], "name": item["name"], "baseline": item.get("sha256", ""),
                  "measured": "", "status": "", "files": []}
        digest = hashlib.sha256()
        try:
            directory = self.original_dir(project, item)
            missing = []
            for name in sorted(item["files"]):
                path = directory / relative_file(name)
                if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != self.root.parent):
                    raise OSError(tr("Link simbólico não permitido."))
                try:
                    with path.open("rb") as handle:
                        size = os.fstat(handle.fileno()).st_size
                        if len(item["files"]) > 1:
                            digest.update(f"{name}\0{size}\0".encode())
                        copied = 0
                        while block := handle.read(1024 * 1024):
                            copied += len(block)
                            digest.update(block)
                        if copied != size:
                            raise OSError(tr("O arquivo mudou durante a leitura."))
                except FileNotFoundError:
                    missing.append(name)
            result["files"] = missing
            if missing:
                result["status"] = "Ausente"
            else:
                result["measured"] = digest.hexdigest()
                result["status"] = "Íntegro" if result["measured"] == result["baseline"] else "Alterado"
        except (OSError, ValueError) as error:
            result["status"] = "Falha na leitura"
            result["files"] = [str(error)]
        return result

    def import_project(self, archive_path):
        parent = self.root / "projetos"
        parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".projeto-", dir=parent) as temp:
            stage = Path(temp)
            with zipfile.ZipFile(archive_path) as archive:
                entries = archive.infolist()
                if len(entries) > 10000 or sum(e.file_size for e in entries) > 512 * 1024 * 1024:
                    raise ValueError(tr("O ZIP do projeto excede o limite de importação."))
                paths = {}
                spellings = {}
                for entry in entries:
                    raw = entry.filename.rstrip("/")
                    path = relative_file(raw)
                    if ((entry.external_attr >> 16) & 0o170000 not in (0, 0o040000, 0o100000)
                            or len(path.parts) > 16):
                        raise ValueError(tr("O ZIP contém links ou caminhos inválidos."))
                    for depth in range(1, len(path.parts) + 1):
                        spelling = str(PurePosixPath(*path.parts[:depth]))
                        folded = spelling.casefold()
                        if folded in spellings and spellings[folded] != spelling:
                            raise ValueError(tr("O ZIP contém nomes duplicados."))
                        spellings[folded] = spelling
                    key = str(path).casefold()
                    if key in paths:
                        raise ValueError(tr("O ZIP contém nomes duplicados."))
                    paths[key] = entry
                indices = [e for e in entries if PurePosixPath(e.filename).name == "projeto.json" and not e.is_dir()]
                if len(indices) != 1:
                    raise ValueError(tr("O ZIP deve conter um único índice projeto.json."))
                prefix = PurePosixPath(indices[0].filename).parent
                if any(not PurePosixPath(e.filename).is_relative_to(prefix) for e in entries):
                    raise ValueError(tr("O ZIP contém arquivos fora da pasta do projeto."))
                for entry in entries:
                    path = stage / relative_file(entry.filename.rstrip("/"))
                    if entry.is_dir():
                        path.mkdir(parents=True, exist_ok=True)
                    else:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(entry) as source, path.open("xb") as target:
                            shutil.copyfileobj(source, target)
            directory = stage / prefix
            if any((directory / name).exists() for name in (".remocao.json", ".ensaios-migration.json")):
                raise ValueError(tr("O ZIP contém uma operação incompleta."))
            project = read_json(directory / "projeto.json")
            self._validate_project(project)
            old_id = project["id"]
            # Import always makes an independent copy. No project is overwritten.
            project["id"] = identifier()
            project["importedFrom"] = {"id": old_id, "created": now(), "archive": Path(archive_path).name}
            self.project_dirs[project["id"]] = directory
            try:
                registered = set()
                for item in project["artifacts"]:
                    for filename in item["files"]:
                        path = self.original_dir(project, item) / relative_file(filename)
                        if path in registered:
                            raise ValueError(tr("O índice contém arquivos duplicados."))
                        registered.add(path)
                    result = self.integrity(project, item)
                    if result["status"] != "Íntegro":
                        raise ValueError(tr("Falha na integridade do arquivo: {name}", name=item["name"]))
                for run in project["runs"]:
                    capture = self.journal(project, run)
                    if capture.exists():
                        previous_seq = 0
                        with capture.open("rb") as handle:
                            for line in handle:
                                if not line.endswith(b"\n"):
                                    break
                                event = json.loads(line)
                                if (event["role"] not in ROLES or event["kind"] not in ("SYS", "RX", "TX")
                                        or not isinstance(event["seq"], int) or event["seq"] <= previous_seq
                                        or not isinstance(event.get("message", ""), str)):
                                    raise ValueError(tr("Captura inválida no projeto importado."))
                                previous_seq = event["seq"]
                                datetime.fromisoformat(event["time"])
                                if "data" in event:
                                    base64.b64decode(event["data"], validate=True)
                write_json(directory / "projeto.json", project)
                self._compact_trial_paths(project)
                target = available_folder(parent, folder_name(project["name"], "Projeto"))
                directory.rename(target)
                self.project_dirs[project["id"]] = target
            except Exception:
                self.project_dirs.pop(project["id"], None)
                raise
            self.projects[project["id"]] = project
            return project

    @staticmethod
    def _validate_project(project):
        checked_id(project["id"])
        label(project["name"], "o nome do projeto", 80)
        label(project["title"], "o título da bancada", 100)
        if not isinstance(project["runs"], list) or not isinstance(project["artifacts"], list):
            raise ValueError(tr("Índice de projeto inválido."))
        all_ids = set()
        for record in project["runs"] + project["artifacts"]:
            value = checked_id(record["id"])
            if value in all_ids:
                raise ValueError(tr("O identificador já está em uso."))
            all_ids.add(value)
            if not isinstance(record["created"], str):
                raise ValueError(tr("Índice de projeto inválido."))
        runs = {r["id"] for r in project["runs"]}
        artifacts = {a["id"]: a for a in project["artifacts"]}
        if (runs and project.get("activeRun") not in runs) or (not runs and project.get("activeRun")):
            raise ValueError(tr("Índice de projeto inválido."))
        for run in project["runs"]:
            if run["phase"] not in PHASES or run["mode"] not in ("real", "sim"):
                raise ValueError(tr("Fase de ensaio inválida."))
            label(run["case"], "o caso de teste", 120)
            verification = run.get("verification", {})
            if (not isinstance(verification, dict) or verification.get("verdict", "") not in VERDICTS
                    or any(not isinstance(verification.get(key, ""), str) for key in ("requirement", "expected", "observed"))):
                raise ValueError(tr("Índice de projeto inválido."))
            if run.get("repeatedFrom"):
                checked_id(run["repeatedFrom"])
            for role, parts in Store.revisions_for_run(None, run).items():
                for kind, value in parts.items():
                    item = artifacts.get(value)
                    if kind not in LINEAGE or not item or item["kind"] != kind or item.get("role") not in (None, "", role):
                        raise ValueError(tr("Revisão inválida no índice do projeto."))
        for item in project["artifacts"]:
            if item["kind"] not in KINDS or not isinstance(item["files"], list) or not item["files"]:
                raise ValueError(tr("Índice de projeto inválido."))
            label(item["name"], "o nome do arquivo", 160)
            if not re.fullmatch("[a-f0-9]{64}", item["sha256"]):
                raise ValueError(tr("Hash inválido no índice do projeto."))
            if len({name.casefold() for name in item["files"]}) != len(item["files"]):
                raise ValueError(tr("O índice contém arquivos duplicados."))
            for name in item["files"]:
                relative_file(name)
            if any(not isinstance(item.get(key, ""), str) for key in ("revision", "detail", "defaultName")):
                raise ValueError(tr("Índice de projeto inválido."))
            if item["kind"] in ("script", "log"):
                if item["phase"] not in PHASES:
                    raise ValueError(tr("Fase de ensaio inválida."))
                label(item["case"], "o caso de teste", 120)
            if item.get("role") not in (None, "", *ROLES):
                raise ValueError(tr("Componente inválido no índice do projeto."))
            if item.get("source"):
                source = artifacts.get(item["source"])
                kind = item["kind"]
                if (kind not in LINEAGE[1:] or not source or source["kind"] != LINEAGE[LINEAGE.index(kind)-1]
                        or source.get("role") not in (None, "", item.get("role"))):
                    raise ValueError(tr("Origem inválida no índice do projeto."))
            if item["kind"] == "log" and item.get("run") not in runs:
                raise ValueError(tr("Execução não encontrada."))
        for role in ROLES:
            panel = project["panels"][role]
            label(panel["name"], "o nome do painel", 48)
            if not isinstance(panel["baud"], int) or not 1 <= panel["baud"] <= 4000000 or panel["ending"] not in ("none", "lf", "cr", "crlf"):
                raise ValueError(tr("Configuração do painel inválida."))
