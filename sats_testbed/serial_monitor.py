"""Independent serial readers and a per-run capture shared by both panels."""

import base64
import codecs
import json
import os
import queue
import re
import threading
from time import monotonic

from PySide6.QtCore import QObject, Qt, QTimer, Signal
import serial
from serial.tools import list_ports

from . import VERSION
from .i18n import tr
from .storage import KINDS, LINEAGE, ROLES, artifact_label, now

BAUD_RATES = (300, 600, 750, 1200, 2400, 4800, 9600, 19200, 31250, 38400,
              57600, 74880, 115200, 230400, 250000, 460800, 500000, 921600,
              1000000, 2000000)
ENDINGS = {"none": b"", "lf": b"\n", "cr": b"\r", "crlf": b"\r\n"}
RECEIVE_BATCH = 32 * 1024


def device_options():
    items = sorted(list_ports.comports())
    return [(item.device, item.description) for item in items]


def describe_bytes(payload):
    text = payload.decode("utf-8", errors="backslashreplace")
    return "".join(
        {"\n": r"\n", "\r": r"\r", "\t": r"\t"}.get(c, f"\\x{ord(c):02x}" if ord(c) < 32 else c)
        for c in text
    )


class Journal:
    def __init__(self, target, seq=0):
        self.target = target
        self.seq = seq
        self.handle = None

    def append(self, role, panel, kind, data=b"", message="", timestamp=None):
        self.seq += 1
        event = {"seq": self.seq, "time": timestamp or now(), "role": role, "panel": panel, "kind": kind}
        if data:
            event["data"] = base64.b64encode(data).decode("ascii")
        if message:
            event["message"] = message
        if self.handle is None:
            self.target.parent.mkdir(parents=True, exist_ok=True)
            self.handle = self.target.open("ab+")
            try:
                self._remove_partial_tail()
            except OSError:
                self.close()
                raise
        self.handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
        self.handle.flush()
        return event

    def _remove_partial_tail(self):
        end = self.handle.tell()
        if not end:
            return
        self.handle.seek(max(0, end - 262144))
        tail = self.handle.read()
        if tail.endswith(b"\n"):
            return
        last = tail.rfind(b"\n")
        if last < 0 and end > len(tail):
            raise OSError(tr("A última linha da captura está danificada."))
        self.handle.truncate(end - len(tail) + last + 1)
        self.handle.seek(0, os.SEEK_END)

    def close(self):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


def export_log(store, project, run, target, role="both"):
    path = store.journal(project, run)
    if not path.is_file():
        raise ValueError(tr("Esta execução ainda não tem captura serial."))
    mode = "SIMULAÇÃO DA INTERFACE" if run["mode"] == "sim" else "PORTAS SERIAIS"
    lineage = store.revisions_for_run(run)
    count = 0
    with target.open("w", encoding="utf-8", newline="\n") as output, path.open("rb") as stream:
        output.write(
            f"SATS Testbed {VERSION} | {mode}\nProjeto: {project['name']}\n"
            f"Fase: {run['phase']}\nCaso: {run['case']}\nExecução: {run['id']}\n"
            f"Exportação: {now()}\n"
        )
        for component, name in ROLES.items():
            config = project["panels"][component]
            output.write(f"\n{name} · {config['name']}\n")
            port = f"SIM-{component.upper()}" if run["mode"] == "sim" else config.get("port", "—")
            output.write(f"Configuração: {port or '—'} · {config['baud']} baud · 8N1\n")
            for kind in LINEAGE:
                item = store.artifact(project, lineage[component].get(kind))
                if item:
                    output.write(f"{KINDS[kind]}: {artifact_label(item)} · SHA-256 {item['sha256']}\n")
        output.write("\nBlocos recebidos e enviados, na ordem de captura e no horário do computador. "
                     "CR e LF aparecem como \\r e \\n.\n\n")
        for raw in stream:
            if not raw.endswith(b"\n"):
                break
            event = json.loads(raw)
            if role != "both" and event["role"] != role:
                continue
            detail = describe_bytes(base64.b64decode(event["data"])) if event.get("data") else event.get("message", "")
            output.write(f"{event['seq']:06d}  {event['time']}  [{ROLES.get(event['role'], event['role'])} / "
                         f"{event['panel']}] {event['kind']}  {detail}\n")
            count += 1
    if not count:
        raise ValueError(tr("Este painel ainda não tem registros na execução."))


class Framer:
    """Decode arbitrarily split UTF-8, LF, CR and CRLF reads."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.line = ""
        self.skip_lf = False

    def lines(self, payload):
        text = self.decoder.decode(payload)
        if not text:
            return []
        if self.skip_lf and text.startswith("\n"):
            text = text[1:]
        self.skip_lf = text.endswith("\r")
        parts = re.split(r"\r\n|\r|\n", self.line + text)
        self.line = parts.pop()
        if len(self.line) > 16000:
            parts.append(self.line[:16000] + " …")
            self.line = self.line[16000:]
        return parts


class PortWorker(threading.Thread):
    def __init__(self, role, token, port, baud, notices):
        super().__init__(daemon=True, name=f"SATS-{role}")
        self.role, self.token, self.port, self.baud = role, token, port, baud
        self.notices = notices
        self.stop = threading.Event()
        self.commands = queue.Queue(maxsize=32)

    def emit(self, kind, payload=None):
        event = self.role, self.token, kind, payload, now()
        while not self.stop.is_set():
            try:
                self.notices.put(event, timeout=0.1)
                return
            except queue.Full:
                pass

    def run(self):
        device = None
        try:
            device = serial.Serial(port=None, baudrate=self.baud, timeout=0.05,
                                   write_timeout=1, bytesize=serial.EIGHTBITS,
                                   parity=serial.PARITY_NONE, stopbits=serial.STOPBITS_ONE)
            device.port = self.port
            device.dtr = True
            device.rts = True
            device.open()
            self.emit("open")
            pending = bytearray()
            batch_start = monotonic()
            while not self.stop.is_set():
                try:
                    tx = self.commands.get_nowait()
                except queue.Empty:
                    tx = None
                if tx is not None:
                    if pending:
                        self.emit("rx", bytes(pending))
                        pending.clear()
                    sent = device.write(tx)
                    if sent:
                        self.emit("tx", tx[:sent])
                    if sent != len(tx):
                        self.emit("notice", tr("A porta aceitou apenas parte do comando."))
                incoming = device.read(max(1, min(device.in_waiting, 4096)))
                if incoming and not pending:
                    batch_start = monotonic()
                pending.extend(incoming)
                if pending and (not incoming or len(pending) >= RECEIVE_BATCH or monotonic() - batch_start >= 0.025):
                    self.emit("rx", bytes(pending))
                    pending.clear()
            if pending:
                try:
                    self.notices.put_nowait((self.role, self.token, "rx", bytes(pending), now()))
                except queue.Full:
                    pass
        except (OSError, ValueError) as error:
            self.emit("error", str(error))
        finally:
            if device is not None and device.is_open:
                try:
                    device.close()
                except (OSError, ValueError):
                    pass
            # Always deliver closure, including a stop requested during an open.
            while True:
                try:
                    self.notices.put((self.role, self.token, "closed", None, now()), timeout=0.1)
                    break
                except queue.Full:
                    pass


class Monitor(QObject):
    captured = Signal(object)
    state_changed = Signal(str, str)
    warning = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.inbox = queue.Queue(maxsize=320)
        self.panels = {}
        self.reopen = {}
        self.serial_count = 0
        self.project = self.run = self.journal = None
        self.sim_cycle = 0
        self.sim_state = {"obc": "OCIOSO", "pl": "PRONTA"}
        self.sim_received = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.drain)
        self.timer.start(25)

    def attach(self, store, project, run):
        recent = store.recent_events(project, run)
        self.stop_all()
        if self.journal:
            self.journal.close()
        self.project, self.run = project, run
        self.journal = Journal(store.journal(project, run), recent[-1]["seq"] if recent else 0) if run else None
        return recent

    def record(self, role, kind, data=b"", message="", timestamp=None):
        if self.journal is None:
            return
        panel = self.project["panels"][role]["name"]
        try:
            event = self.journal.append(role, panel, kind, data, message, timestamp)
        except (OSError, ValueError) as error:
            self.warning.emit(tr("Falha ao registrar a captura: {error}", error=error))
            return
        self.captured.emit(event)

    def state(self, role):
        return self.panels.get(role, {}).get("state", "idle")

    def _state(self, role, state):
        if role in self.panels:
            self.panels[role]["state"] = state
        self.state_changed.emit(role, state)

    def connect_panel(self, role, port, baud):
        if role in self.panels or self.journal is None:
            return
        virtual = self.run["mode"] == "sim"
        if virtual:
            port = f"SIM-{role.upper()}"
        if not port:
            raise ValueError(tr("Selecione uma porta serial."))
        if any(s["port"].casefold() == port.casefold() for s in self.panels.values()):
            raise ValueError(tr("A porta {port} já está em uso pelo outro painel.", port=port))
        self.serial_count += 1
        token = self.serial_count
        entry = {"port": port, "baud": baud, "token": token, "worker": None, "state": "starting"}
        self.panels[role] = entry
        self._state(role, "starting")
        if virtual:
            self.sim_state[role] = "OCIOSO" if role == "obc" else "PRONTA"
            if role == "obc":
                self.sim_received = False
            self.record(role, "SYS", message=tr("Canal simulado {port} aberto.", port=port))
            QTimer.singleShot(250, self, lambda: self._ready(role, token, simulated=True))
        else:
            worker = PortWorker(role, token, port, baud, self.inbox)
            entry["worker"] = worker
            worker.start()

    def disconnect_panel(self, role, reason="Porta desconectada."):
        entry = self.panels.get(role)
        if entry is None:
            return
        self.record(role, "SYS", message=tr(reason))
        worker = entry["worker"]
        if worker:
            self._state(role, "closing")
            worker.stop.set()
        else:
            self.panels.pop(role)
            if role == "obc":
                self.sim_cycle += 1
            self._state(role, "idle")

    def reset(self, role):
        entry = self.panels.get(role)
        if entry is None or entry["state"] != "connected":
            return
        self.record(role, "SYS", message=tr("Reset solicitado · reabrindo apenas esta porta."))
        self.reopen[role] = (entry["port"], entry["baud"])
        self.disconnect_panel(role, "Porta fechada para reset.")
        if entry["worker"] is None:
            self.connect_panel(role, *self.reopen.pop(role))

    def _ready(self, role, token, simulated=False):
        entry = self.panels.get(role)
        if not entry or entry["token"] != token or entry["state"] != "starting":
            return
        self._state(role, "connected")
        if simulated:
            messages = {"obc": "SATS OBC I2C: n=iniciar; s=estado",
                        "pl": "SATS PL I2C: endereco 0x13; s=estado"}
            self._sim_rx(role, messages[role])
            self._sim_rx(role, f"{role.upper()}: estado={self.sim_state[role]}")

    def send(self, role, text, ending):
        if self.state(role) != "connected":
            return
        payload = text.encode() + ENDINGS[ending]
        if not payload:
            return
        if len(payload) > 4096:
            raise ValueError(tr("O comando excede 4.096 bytes."))
        worker = self.panels[role]["worker"]
        if worker:
            try:
                worker.commands.put_nowait(payload)
            except queue.Full:
                raise ValueError(tr("A fila de envio está cheia. Tente novamente."))
        else:
            self.record(role, "TX", data=payload)
            self._sim_send(role, text.lower())

    def _sim_rx(self, role, text):
        if role in self.panels:
            self.record(role, "RX", data=(text + "\r\n").encode())

    def _sim_send(self, role, text):
        for command in text:
            if command == "s":
                result = f"{role.upper()}={self.sim_state[role]}"
                if role == "obc":
                    result += f"; dadoOBC={42 if self.sim_received else 0}; recebido={str(self.sim_received).lower()}"
                self._sim_rx(role, result)
            if command == "n" and role == "obc":
                if self.sim_state["obc"] == "OCIOSO":
                    self._sim_start()
                else:
                    self._sim_rx("obc", "Aguarde o OBC voltar a OCIOSO.")

    def _sim_start(self):
        self.sim_cycle += 1
        cycle = self.sim_cycle
        payload = self.panels.get("pl")
        self.sim_state["obc"], self.sim_received = "AguardaPronto", False
        self._sim_rx("obc", "OBC: iniciar -> I2C START")
        self._sim_rx("obc", "OBC: estado=AguardaPronto")
        if payload:
            self.sim_state["pl"] = "ADQUIRINDO"
            self._sim_rx("pl", "I2C START -> PL: iniciar")
            self._sim_rx("pl", "PL: estado=ADQUIRINDO")
            self._simulate_after(5000, lambda: self._sim_result(cycle, payload))
        self._simulate_after(10000, lambda: self._sim_timeout(cycle))

    def _simulate_after(self, milliseconds, action):
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.timeout.connect(action)
        timer.timeout.connect(timer.deleteLater)
        timer.start(milliseconds)

    def _sim_result(self, cycle, payload):
        if cycle != self.sim_cycle or self.panels.get("pl") is not payload:
            return
        for role, message in (
            ("pl", "PL: estado=DadosProntos"), ("pl", "PL: pronto -> I2C READY"),
            ("pl", "PL: estado=AguardaLeitura"), ("obc", "I2C READY -> OBC: pronto"),
            ("obc", "OBC: ler -> I2C READ"), ("obc", "OBC: estado=AguardaDados"),
            ("pl", "I2C READ -> PL: ler"), ("pl", "PL: dados -> I2C DATA=42"),
            ("pl", "PL: estado=PRONTA"), ("obc", "I2C DATA -> OBC: dados=42"),
            ("obc", "OBC: estado=OCIOSO"), ("obc", "RESULTADO OBC: 42"),
        ):
            self._sim_rx(role, message)
        self.sim_state.update(obc="OCIOSO", pl="PRONTA")
        self.sim_received = True

    def _sim_timeout(self, cycle):
        if cycle != self.sim_cycle or self.sim_state["obc"] != "AguardaPronto":
            return
        self.sim_state.update(obc="OCIOSO", pl="PRONTA")
        for msg in ("OBC: estado=FalhaTimeout", "OBC: timeout -> I2C CANCEL", "OBC: estado=OCIOSO"):
            self._sim_rx("obc", msg)

    def drain(self):
        for _ in range(96):
            try:
                role, token, kind, payload, timestamp = self.inbox.get_nowait()
            except queue.Empty:
                break
            entry = self.panels.get(role)
            if not entry or entry["token"] != token:
                continue
            if kind == "open" and entry["state"] == "starting":
                self.record(role, "SYS",
                            message=tr("Porta {port} aberta · {baud} baud · 8N1 · DTR/RTS ativos.", port=entry["port"], baud=entry["baud"]))
                QTimer.singleShot(1200, self, lambda r=role, t=token: self._ready(r, t))
            elif kind in ("rx", "tx"):
                self.record(role, kind.upper(), data=payload, timestamp=timestamp)
            elif kind in ("notice", "error"):
                self.record(role, "SYS", message=payload)
                self.warning.emit(f"{self.project['panels'][role]['name']}: {payload}")
                if kind == "error":
                    self.reopen.pop(role, None)
            elif kind == "closed":
                self.panels.pop(role, None)
                self._state(role, "idle")
                if role in self.reopen:
                    self.connect_panel(role, *self.reopen.pop(role))

    def stop_all(self, reason="Troca de contexto."):
        self.reopen.clear()
        for role in list(self.panels):
            self.disconnect_panel(role, reason)
        for role, entry in list(self.panels.items()):
            worker = entry["worker"]
            if worker is not None:
                worker.join(timeout=0.02)
        deadline = monotonic() + 1.4
        while self.panels and monotonic() < deadline:
            self.drain()
            for entry in list(self.panels.values()):
                if entry["worker"]:
                    entry["worker"].join(timeout=0.02)
        if self.panels:
            raise ValueError(tr("Aguarde o fechamento das portas e tente novamente."))

    def close(self):
        self.stop_all("Aplicativo encerrado.")
        if self.journal:
            self.journal.close()
