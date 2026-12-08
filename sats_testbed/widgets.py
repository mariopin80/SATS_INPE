"""Qt widgets shared by the application windows."""

import base64
from collections import deque

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from .serial_monitor import BAUD_RATES, Framer, describe_bytes
from .i18n import tr
from .storage import ROLES

ALIGN_CENTER = Qt.AlignmentFlag.AlignCenter


def localize(widget, **strings):
    widget.setProperty("satsStrings", {**(widget.property("satsStrings") or {}), **strings})
    refresh_language(widget)


def refresh_language(widget):
    for name, source in (widget.property("satsStrings") or {}).items():
        widget.setProperty(name, tr(source))
    headers = widget.property("satsHeaders")
    if headers:
        widget.setHorizontalHeaderLabels([tr(header) for header in headers])


def text(value="", style=None):
    widget = QLabel()
    if value:
        localize(widget, text=value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if style:
        widget.setObjectName(style)
    return widget


def button(value, callback=None, style="secondary"):
    widget = QPushButton()
    if value:
        localize(widget, text=value)
    widget.setProperty("variant", style)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if callback:
        widget.clicked.connect(callback)
    return widget


def box(vertical=False, spacing=8, margins=(0, 0, 0, 0)):
    layout = QVBoxLayout() if vertical else QHBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(*margins)
    return layout


def card(layout, style="card"):
    widget = QFrame()
    widget.setObjectName(style)
    widget.setLayout(layout)
    return widget


def combo(options, value=None):
    widget = QComboBox()
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(8)
    fill_combo(widget, options, value)
    return widget


def fill_combo(widget, options, value=None):
    with QSignalBlocker(widget):
        widget.clear()
        for label, data in options:
            widget.addItem(label, data)
            widget.setItemData(widget.count()-1, label, Qt.ItemDataRole.ToolTipRole)
        index = widget.findData(value) if value is not None else 0
        widget.setCurrentIndex(max(0, index))


def new_table(headers, sizes):
    table = QTableWidget(0, len(headers))
    table.setProperty("satsHeaders", headers)
    refresh_language(table)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(42)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    header = table.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for col, width in enumerate(sizes):
        if width:
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            header.resizeSection(col, width)
        else:
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
    return table


def fill_table(table, rows, selected=None):
    with QSignalBlocker(table):
        table.clearContents()
        table.setRowCount(len(rows))
        chosen = -1
        for row, (identifier, values) in enumerate(rows):
            if identifier == selected:
                chosen = row
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                cell.setData(Qt.ItemDataRole.UserRole, identifier)
                table.setItem(row, col, cell)
        if rows:
            table.selectRow(max(0, chosen))


def selected_id(table):
    cell = table.item(table.currentRow(), 0)
    return cell.data(Qt.ItemDataRole.UserRole) if cell else None


def labeled(caption, control):
    layout = box(vertical=True, spacing=4)
    label = text(caption, "fieldLabel")
    label.setBuddy(control)
    localize(control, accessibleName=caption)
    layout.addWidget(label)
    layout.addWidget(control)
    return layout


def flag(language):
    pixmap = QPixmap(48, 32)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(QColor("#009739" if language == "pt-BR" else "#012169"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if language == "pt-BR":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffdf00"))
        painter.drawPolygon(QPolygonF([QPointF(2, 8), QPointF(12, 1.6), QPointF(22, 8), QPointF(12, 14.4)]))
        globe = QPainterPath()
        globe.addEllipse(QRectF(7.5, 3.5, 9, 9))
        painter.fillPath(globe, QColor("#002776"))
        painter.setClipPath(globe)
        stripe = QPainterPath(QPointF(6.8, 6.2))
        stripe.quadTo(12.5, 5.8, 17.1, 10.1)
        painter.setPen(QPen(QColor("white"), 1.15))
        painter.drawPath(stripe)
        painter.setPen(QPen(QColor("white"), 0.45))
        for x, y in ((9, 8), (11.5, 9.2), (11, 10.4), (13.1, 10.8), (14.8, 11), (13.8, 6.5)):
            painter.drawPoint(QPointF(x, y))
    else:
        painter.setPen(QPen(QColor("white"), 3.5))
        painter.drawLine(QPointF(0, 0), QPointF(24, 16))
        painter.drawLine(QPointF(0, 16), QPointF(24, 0))
        painter.setPen(QPen(QColor("#c8102e"), 1.4))
        for start, end in (((0, -0.8), (12, 7.2)), ((12, 8.8), (24, 16.8)),
                           ((0, 16.8), (12, 8.8)), ((12, 7.2), (24, -0.8))):
            painter.drawLine(QPointF(*start), QPointF(*end))
        for colour, width in (("white", 5.1), ("#c8102e", 2.9)):
            painter.setPen(QPen(QColor(colour), width))
            painter.drawLine(QPointF(12, 0), QPointF(12, 16))
            painter.drawLine(QPointF(0, 8), QPointF(24, 8))
    painter.end()
    return pixmap


def symbol(kind, color="#a6c7e4", size=18):
    pixmap = QPixmap(QSize(size * 2, size * 2))
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size/18, size/18)
    painter.setPen(QPen(QColor(color), 1.25))
    if kind == "files":
        painter.drawRoundedRect(QRectF(2, 6, 14, 9), 1.4, 1.4)
        painter.drawLine(3, 6, 3, 3)
        painter.drawLine(3, 3, 8, 3)
        painter.drawLine(8, 3, 10, 6)
    elif kind == "bench":
        painter.drawRoundedRect(QRectF(2, 3, 14, 10), 1.5, 1.5)
        painter.drawLine(3, 10, 15, 10)
        painter.drawLine(7, 16, 11, 16)
        painter.drawLine(9, 13, 9, 16)
    elif kind == "runs":
        painter.drawRoundedRect(QRectF(4, 2, 10, 14), 1.4, 1.4)
        painter.drawLine(7, 7, 11, 7)
        painter.drawLine(7, 10, 11, 10)
    elif kind == "down":
        painter.drawLine(5, 7, 9, 11)
        painter.drawLine(9, 11, 13, 7)
    painter.end()
    return pixmap


class SerialPanel(QFrame):
    connect_toggle = Signal()
    reset = Signal()
    save_log = Signal()
    send = Signal(str, str)
    config_changed = Signal()

    def __init__(self, role):
        super().__init__()
        self.setObjectName("card")
        self.role = role
        self.events = deque(maxlen=650)
        self.framer = Framer()
        self.has_raw_line = False
        self.trailing_cr = False
        self.config = {}
        self.virtual = False
        self.connection_state = "idle"
        layout = box(vertical=True, spacing=10, margins=(12, 12, 12, 12))
        self.setLayout(layout)

        head = box(spacing=9)
        chip = text(role.upper(), "roleObc" if role == "obc" else "rolePl")
        chip.setAlignment(ALIGN_CENTER)
        chip.setFixedSize(36, 32)
        head.addWidget(chip)
        name_box = box(vertical=True, spacing=1)
        self.name = text("", "panelName")
        sub = text("Computador de bordo" if role == "obc" else "Carga útil", "smallMuted")
        name_box.addWidget(self.name)
        name_box.addWidget(sub)
        self.status = text("●  Desconectado", "statusIdle")
        head.addLayout(name_box)
        head.addStretch()
        head.addWidget(self.status)
        layout.addLayout(head)

        self.port = combo([])
        self.baud = combo([(str(rate), rate) for rate in BAUD_RATES], 115200)
        self.connect_button = button("Conectar", self.connect_toggle.emit)
        config_box = box(spacing=8)
        config_box.addLayout(labeled("Porta serial", self.port), 5)
        config_box.addLayout(labeled("Velocidade (baud)", self.baud), 4)
        config_box.addWidget(self.connect_button, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(config_box)

        options = box(spacing=7)
        self.timestamp = QCheckBox("Timestamp")
        self.lines = QCheckBox()
        localize(self.lines, text="Uma linha por mensagem")
        self.reset_button = button("Reset", self.reset.emit, "subtle")
        clear_button = button("Limpar", self.clear, "subtle")
        log_button = button("↓  Log", self.save_log.emit, "subtle")
        localize(self.reset_button, toolTip="Fecha e reabre apenas a porta deste monitor.")
        localize(clear_button, toolTip="Limpa a tela e mantém a captura do ensaio.")
        for control in (self.timestamp, self.lines, self.reset_button, clear_button, log_button):
            control.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        options.addWidget(self.timestamp)
        options.addWidget(self.lines)
        options.addStretch()
        options.addWidget(self.reset_button)
        options.addWidget(clear_button)
        options.addWidget(log_button)
        layout.addLayout(options)

        terminal = box(vertical=True, spacing=0)
        bar = box(spacing=0, margins=(10, 3, 10, 3))
        bar.addWidget(text("CONSOLE SERIAL", "terminalLabel"))
        bar.addStretch()
        self.count = text("0 registros", "terminalLabel")
        bar.addWidget(self.count)
        terminal.addWidget(card(bar, "terminalHead"))
        self.output = QPlainTextEdit()
        self.output.setObjectName("serialOutput")
        self.output.setReadOnly(True)
        localize(self.output, placeholderText="Aguardando conexão")
        self.output.setUndoRedoEnabled(False)
        self.output.setMaximumBlockCount(1000)
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        mono.setPointSize(9)
        self.output.setFont(mono)
        self.output.setMinimumHeight(185)
        terminal.addWidget(self.output, 1)
        layout.addWidget(card(terminal, "terminal"), 1)

        sendbox = box(spacing=8)
        self.command = QLineEdit()
        localize(self.command, placeholderText="Digite um comando")
        self.command.setMaxLength(4096)
        self.ending = combo([(tr("Nenhum"), "none"), ("LF", "lf"), ("CR", "cr"), ("CR + LF", "crlf")], "none")
        self.send_button = button("Enviar  ↵", self._send)
        self.command.returnPressed.connect(self._send)
        sendbox.addLayout(labeled("Comando", self.command), 5)
        sendbox.addLayout(labeled("Final de linha", self.ending), 3)
        sendbox.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(sendbox)
        for selector in (self.port, self.baud, self.ending):
            selector.currentIndexChanged.connect(self._changed)
        for check in (self.timestamp, self.lines):
            check.toggled.connect(self._view_changed)
        self.retranslate([])

    def _send(self):
        self.send.emit(self.command.text(), self.ending.currentData() or "none")

    def _changed(self, _=None):
        self.config_changed.emit()
        self.set_state(self.connection_state)

    def _view_changed(self, _):
        self.config_changed.emit()
        self.redraw()

    def settings_from(self, config, ports, virtual):
        self.config = config
        self.virtual = virtual
        self.update_name()
        self.refresh_ports(ports)
        with QSignalBlocker(self.baud), QSignalBlocker(self.timestamp), QSignalBlocker(self.lines), QSignalBlocker(self.ending):
            self.baud.setCurrentIndex(max(0, self.baud.findData(config.get("baud", 115200))))
            self.timestamp.setChecked(config.get("timestamp", True))
            self.lines.setChecked(config.get("lines", True))
            self.ending.setCurrentIndex(max(0, self.ending.findData(config.get("ending", "none"))))
        self.command.clear()
        localize(self.output, placeholderText="Aguardando conexão")
        self.set_state("idle")

    def update_name(self):
        default = ROLES[self.role]
        name = self.config.get("name", default)
        self.name.setText(tr(default) if name == default else name)
        self.output.setAccessibleName(tr("Console serial {role}", role=tr(default)))

    def retranslate(self, ports):
        self.update_name()
        self.ending.setItemText(0, tr("Nenhum"))
        self.ending.setItemData(0, tr("Nenhum"), Qt.ItemDataRole.ToolTipRole)
        self.refresh_ports(ports)
        self.set_state(self.connection_state)
        self._update_count()

    def refresh_ports(self, ports):
        if self.virtual:
            port = "SIM-" + self.role.upper()
            fill_combo(self.port, [(port, port)], port)
            return
        selected = self.config.get("port", "")
        options = [(tr("Selecione a porta" if ports else "Nenhuma porta detectada"), "")]
        options.extend((port, port) for port, _ in ports)
        if selected and selected not in [port for _, port in options] and not selected.startswith("SIM-"):
            options.append((selected + tr(" · não detectada"), selected))
        fill_combo(self.port, options, selected)
        descriptions = dict(ports)
        for i in range(1, self.port.count()):
            description = descriptions.get(self.port.itemData(i))
            if description:
                self.port.setItemData(i, description, Qt.ItemDataRole.ToolTipRole)
        self.set_state(self.connection_state)

    def config_value(self):
        return {
            "name": self.config["name"],
            "port": self.config.get("port", "") if self.virtual else (self.port.currentData() or ""),
            "baud": self.baud.currentData(), "timestamp": self.timestamp.isChecked(),
            "lines": self.lines.isChecked(), "ending": self.ending.currentData(),
        }

    def set_state(self, state):
        self.connection_state = state
        kind, caption = {
            "idle": ("statusIdle", "Desconectado"), "starting": ("statusWait", "Inicializando"),
            "connected": ("statusOk", "Conectado"), "closing": ("statusWait", "Desconectando"),
        }[state]
        self.status.setObjectName(kind)
        self.status.setText("●  " + tr(caption))
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        idle = state == "idle"
        self.port.setEnabled(idle and not self.virtual)
        self.baud.setEnabled(idle)
        self.connect_button.setEnabled((idle and bool(self.port.currentData())) or state in ("starting", "connected"))
        self.connect_button.setText(tr("Conectar" if idle else "Desconectar"))
        for control in (self.reset_button, self.send_button, self.command):
            control.setEnabled(state == "connected")

    def set_events(self, events):
        self.events = deque((e for e in events if e["role"] == self.role), maxlen=650)
        self.redraw()

    def clear(self):
        self.events.clear()
        localize(self.output, placeholderText="Monitor limpo")
        self.redraw()

    def redraw(self):
        self.output.clear()
        self.framer.reset()
        self.has_raw_line = self.trailing_cr = False
        for event in self.events:
            self._draw(event, track_scroll=False)
        self._update_count()

    def receive(self, event):
        self.events.append(event)
        self._draw(event)
        self._update_count()

    def _update_count(self):
        count = len(self.events)
        self.count.setText(tr("{count} registro" if count == 1 else "{count} registros", count=count))

    def _draw(self, event, track_scroll=True):
        if self.output.document().characterCount() > 360000:
            self.output.setPlainText(self.output.toPlainText()[-220000:])
        stamp = event["time"][11:23] + "  " if self.timestamp.isChecked() else ""
        kind = event["kind"]
        cursor = QTextCursor(self.output.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        scroll = self.output.verticalScrollBar()
        bottom = scroll.value() >= scroll.maximum() - 5
        old_scroll = scroll.value()

        def append(value, color):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            cursor.insertText(value, fmt)

        if kind == "RX":
            payload = base64.b64decode(event["data"])
            if self.lines.isChecked():
                for line in self.framer.lines(payload):
                    color = "#8ee5c3" if line.startswith("RESULTADO") else "#dbe9f7"
                    append(stamp + "RX  " + line + "\n", color)
            else:
                chunk = self.framer.decoder.decode(payload)
                if chunk:
                    normalized = chunk.replace("\r\n", "\n").replace("\r", "\n")
                    if self.trailing_cr and chunk.startswith("\n"):
                        normalized = normalized[1:]
                    if self.timestamp.isChecked() and not self.has_raw_line:
                        append(stamp, "#8cafc9")
                    append(normalized, "#dbe9f7")
                    if normalized:
                        self.has_raw_line = not normalized.endswith("\n")
                    self.trailing_cr = chunk.endswith("\r")
        else:
            self.trailing_cr = False
            if self.has_raw_line:
                append("\n", "#dbe9f7")
                self.has_raw_line = False
            if kind == "SYS":
                if self.framer.line and self.lines.isChecked():
                    append(stamp + "RX  " + self.framer.line + "\n", "#dbe9f7")
                self.framer.reset()
                append(stamp + "•  " + event.get("message", "") + "\n", "#aebed1")
            elif kind == "TX":
                append(stamp + "TX  " + describe_bytes(base64.b64decode(event["data"])) + "\n", "#ffd08b")
        if track_scroll and not bottom:
            scroll.setValue(old_scroll)
        else:
            scroll.setValue(scroll.maximum())
