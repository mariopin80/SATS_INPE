"""Desktop entry point and application workspaces."""

import argparse
import os
import sys
import tempfile
import traceback
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QSignalBlocker, QSize, QTranslator, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFileDialog, QFrame, QInputDialog,
    QLineEdit, QMainWindow, QMessageBox, QScrollArea, QStackedWidget, QWidget,
    QMenu, QToolButton, QTextBrowser, QHeaderView,
)

from . import VERSION
from .access import project_lock
from .dialogs import Editor, ImportDialog, RunDialog
from .i18n import DEFAULT_LANGUAGE, LANGUAGES, set_language, tr
from .serial_monitor import Monitor, device_options, export_log
from .reports import integrity_report, save_report, trial_report
from .storage import (
    ASSETS, DEFAULT_BENCH_TITLE, KINDS, LINEAGE, PHASES, ROLES, VERDICTS, Store,
    artifact_label, default_data_dir, folder_name, label, local_date, relative_file,
)
from .widgets import (
    SerialPanel, box, button, card, combo, fill_combo, fill_table, flag, localize,
    new_table, refresh_language, selected_id, symbol, text,
)

NAVIGATION = {"files": "Arquivos", "runs": "Ensaios", "bench": "Bancada"}


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.translator = QTranslator(self)
        translations = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        self.translator.load("qtbase_pt_BR", translations)
        self._set_locale(store.settings.get("language", DEFAULT_LANGUAGE))
        self.project = None
        self.current_run = None
        self.port_list = []
        self.log_run_filter = None
        self.monitor = Monitor(self)
        self.setWindowIcon(QIcon(str(ASSETS / "inpe.png")))
        self.setWindowTitle(f"SATS Testbed  {VERSION}")
        self.setMinimumSize(990, 645)
        self.resize(1360, 870)

        body = box(True, 0)
        self.setCentralWidget(card(body, "root"))
        body.addWidget(self._header())
        middle = box(spacing=0)
        body.addLayout(middle, 1)
        middle.addWidget(self._rail())
        self.pages = QStackedWidget()
        middle.addWidget(self.pages, 1)
        self.page_indices = {}
        for key, page in (("empty", self._empty()), ("files", self._files()),
                          ("bench", self._bench()), ("runs", self._runs())):
            scroll = QScrollArea()
            scroll.setObjectName("workspace")
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.page_indices[key] = self.pages.addWidget(scroll)
        self.monitor.captured.connect(self._serial_event)
        self.monitor.state_changed.connect(self._panel_state)
        self.monitor.warning.connect(lambda message: self.statusBar().showMessage(message, 12000))

        self._list_projects()
        projects = store.sorted_projects()
        active = store.settings.get("active")
        if projects:
            self._set_project(store.projects.get(active, projects[0])["id"], "files")
        else:
            self.go("empty")
        if store.warnings:
            self.statusBar().showMessage(" · ".join(store.warnings), 15000)

    def _header(self):
        bar = box(spacing=14, margins=(22, 10, 25, 10))
        logo = text()
        localize(logo, accessibleName="Logomarca do INPE")
        logo.setPixmap(QPixmap(str(ASSETS / "inpe.png")).scaled(
            53, 47, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        bar.addWidget(logo)
        divider = QFrame()
        divider.setObjectName("logoDivider")
        divider.setFixedSize(1, 35)
        bar.addWidget(divider)
        identity = box(True, 2)
        title = box(spacing=8)
        title.addWidget(text("SATS Testbed", "brand"))
        title.addWidget(text("v" + VERSION, "version"))
        title.addStretch()
        identity.addLayout(title)
        identity.addWidget(text("Mario Pin - SQG-214 - 2026", "smallMuted"))
        bar.addLayout(identity)
        bar.addStretch()
        bar.addWidget(text("Projeto ativo", "fieldLabel"))
        self.project_pick = combo([])
        self.project_pick.setMinimumWidth(178)
        localize(self.project_pick, accessibleName="Projeto ativo")
        self.project_pick.currentIndexChanged.connect(self._project_changed)
        bar.addWidget(self.project_pick)
        bar.addWidget(button("+  Novo projeto", self.new_project))
        project_menu = QToolButton()
        localize(project_menu, text="Projeto", accessibleName="Ações do projeto")
        project_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(project_menu)
        self.project_actions = []
        for caption, callback in (("Importar projeto (.zip)", self.import_project), ("Renomear projeto", self.rename_project)):
            action = menu.addAction(tr(caption), callback)
            localize(action, text=caption)
            self.project_actions.append(action)
        project_menu.setMenu(menu)
        bar.addWidget(project_menu)
        frame = card(bar, "header")
        frame.setMinimumHeight(72)
        return frame

    def _rail(self):
        rail = box(True, 5, (12, 22, 12, 14))
        heading = text("ÁREAS DO PROJETO", "railTitle")
        heading.setContentsMargins(8, 0, 0, 7)
        rail.addWidget(heading)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav = {}
        for key, title in NAVIGATION.items():
            control = button(title, lambda _, k=key: self.go(k), "nav")
            control.setCheckable(True)
            control.setIcon(QIcon(symbol(key)))
            localize(control, accessibleName=title)
            self.nav_group.addButton(control)
            self.nav[key] = control
            rail.addWidget(control)
        rail.addStretch()
        rail.addWidget(button("Abrir demonstrador", self.open_demo, "railAction"))
        rail.addWidget(button("Encerrar", self.close, "railAction"))
        footer = text("●  Ambiente local", "railFoot")
        footer.setContentsMargins(8, 10, 0, 2)
        rail.addWidget(footer)
        actions = box(spacing=6, margins=(8, 0, 0, 0))
        self.language_group = QButtonGroup(self)
        self.language_buttons = {}
        for language, caption in LANGUAGES.items():
            control = button("", lambda _, code=language: self.change_language(code), "language")
            control.setCheckable(True)
            control.setChecked(language == self.language)
            control.setIcon(QIcon(flag(language)))
            control.setIconSize(QSize(24, 16))
            control.setFixedSize(38, 27)
            control.setToolTip(caption)
            control.setAccessibleName(caption)
            self.language_group.addButton(control)
            self.language_buttons[language] = control
            actions.addWidget(control)
        actions.addStretch()
        rail.addLayout(actions)
        frame = card(rail, "rail")
        frame.setFixedWidth(198)
        return frame

    @staticmethod
    def _layout_page():
        page = QWidget()
        page.setObjectName("page")
        layout = box(True, 13, (25, 22, 25, 17))
        page.setLayout(layout)
        return page, layout

    @staticmethod
    def _heading(eyebrow, title, *actions):
        header = box(spacing=10)
        stack = box(True, 4)
        tag = box(spacing=7)
        marker = QFrame()
        marker.setObjectName("marker")
        marker.setFixedSize(15, 3)
        tag.addWidget(marker)
        tag.addWidget(text(eyebrow, "eyebrow"))
        tag.addStretch()
        stack.addLayout(tag)
        title_label = text(title, "pageTitle")
        title_label.setWordWrap(True)
        stack.addWidget(title_label)
        header.addLayout(stack, 1)
        for widget in actions:
            header.addWidget(widget, 0, Qt.AlignmentFlag.AlignBottom)
        return header, title_label

    def _empty(self):
        page, layout = self._layout_page()
        layout.addStretch()
        content = box(True, 11, (30, 28, 30, 28))
        title = text("Abra um projeto SATS", "pageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(title)
        caption = text("Organize modelos, sketches, roteiros e logs por projeto.", "muted")
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(caption)
        controls = box()
        controls.addStretch()
        controls.addWidget(button("Criar projeto", self.new_project, "primary"))
        controls.addWidget(button("Abrir demonstrador", self.open_demo))
        controls.addWidget(button("Importar projeto (.zip)", self.import_project))
        controls.addStretch()
        content.addLayout(controls)
        frame = card(content)
        frame.setMaximumWidth(650)
        layout.addWidget(frame, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(2)
        return page

    def _files(self):
        page, layout = self._layout_page()
        head, _ = self._heading("MATERIAIS DO PROJETO", "Arquivos",
                                button("Abrir pasta do projeto", self.open_project_folder),
                                button("Exportar projeto (.zip)", self.export_project),
                                button("+  Importar arquivos", self.import_files, "primary"))
        layout.addLayout(head)
        top = box(spacing=9)
        self.artifact_filter = combo(self._artifact_types())
        localize(self.artifact_filter, accessibleName="Tipo de artefato")
        self.artifact_filter.currentIndexChanged.connect(self._file_filter_changed)
        self.file_search = QLineEdit()
        localize(self.file_search, placeholderText="Buscar arquivo, componente ou revisão", accessibleName="Buscar arquivos")
        self.file_search.setClearButtonEnabled(True)
        self.file_search.textChanged.connect(self.render_files)
        self.file_count = text("", "smallMuted")
        top.addWidget(self.artifact_filter)
        top.addWidget(self.file_search, 2)
        top.addStretch()
        top.addWidget(button("Verificar projeto", self.check_project))
        top.addWidget(self.file_count)
        self.file_table = new_table(["Arquivo", "Tipo", "Componente", "Revisão", "Pasta no projeto"], [0, 130, 104, 100, 0])
        localize(self.file_table, accessibleName="Índice de arquivos do projeto")
        self.file_table.itemSelectionChanged.connect(self._file_details)
        self.file_table.doubleClicked.connect(self.open_artifact)
        layout.addLayout(top)
        layout.addWidget(self.file_table, 1)
        details = box(True, 5, (11, 8, 11, 8))
        self.file_info = text("Selecione um arquivo para ver seus vínculos.", "muted")
        self.file_info.setWordWrap(True)
        self.file_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details.addWidget(self.file_info)
        bottom = box()
        self.file_open = button("Abrir arquivo", self.open_artifact)
        self.file_location = button("Abrir localização", self.open_artifact_folder)
        bottom.addWidget(self.file_open)
        bottom.addWidget(self.file_location)
        self.file_link = button("Vincular origem", self.edit_origin)
        bottom.addWidget(self.file_link)
        self.file_edit = button("Editar", self.edit_artifact)
        self.file_delete = button("Excluir arquivo", self.delete_artifact)
        self.file_check = button("Verificar integridade", self.check_artifact)
        for control in (self.file_edit, self.file_delete, self.file_check):
            bottom.addWidget(control)
        bottom.addStretch()
        details.addLayout(bottom)
        layout.addWidget(card(details))
        return page

    def _bench(self):
        page, layout = self._layout_page()
        head, self.bench_title = self._heading("MONITORAMENTO SERIAL", "Bancada de interoperabilidade",
                                              button("Editar bancada", self.edit_bench),
                                              button("↓  Salvar log combinado", lambda: self.save_log("both"), "primary"))
        layout.addLayout(head)
        runbar = box(spacing=10, margins=(10, 7, 10, 7))
        self.mode_badge = text("", "mode")
        runbar.addWidget(self.mode_badge)
        runbar.addWidget(text("Execução ativa", "fieldLabel"))
        self.run_pick = combo([])
        localize(self.run_pick, accessibleName="Execução ativa")
        self.run_pick.setMaximumWidth(520)
        self.run_pick.currentIndexChanged.connect(self._run_changed)
        runbar.addWidget(self.run_pick, 1)
        runbar.addStretch()
        runbar.addWidget(button("+  Nova execução", self.new_run, "subtle"))
        layout.addWidget(card(runbar))

        demo_layout = box(spacing=10, margins=(10, 8, 10, 8))
        title = box(True, 3)
        title.addWidget(text("Simulação da interface", "demoTitle"))
        demo_note = text("Conecte os dois painéis e envie n no OBC. Use s para consultar o estado.", "demoNote")
        demo_note.setWordWrap(True)
        title.addWidget(demo_note)
        demo_layout.addLayout(title, 1)
        self.demo_connect = button("Conectar simulação", self.connect_demo)
        demo_layout.addWidget(self.demo_connect)
        self.demo_banner = card(demo_layout, "demoBanner")
        layout.addWidget(self.demo_banner)
        self.no_run_note = text("Crie ou selecione uma execução para conectar os monitores e registrar logs.", "muted")
        self.no_run_note.setWordWrap(True)
        layout.addWidget(self.no_run_note)
        row = box()
        row.addWidget(text("Monitores seriais", "sectionTitle"))
        row.addStretch()
        row.addWidget(button("↻  Atualizar portas", self.refresh_ports, "subtle"))
        layout.addLayout(row)
        monitors = box(spacing=12)
        self.panels = {}
        for role in ROLES:
            panel = SerialPanel(role)
            self.panels[role] = panel
            panel.connect_toggle.connect(lambda r=role: self.toggle_panel(r))
            panel.reset.connect(lambda r=role: self._act(lambda: self.monitor.reset(r)))
            panel.save_log.connect(lambda r=role: self.save_log(r))
            panel.send.connect(lambda command, ending, r=role: self.send_command(r, command, ending))
            panel.config_changed.connect(lambda r=role: self.save_panel(r))
            monitors.addWidget(panel, 1)
        layout.addLayout(monitors, 1)
        self.bench_note = text("Os timestamps seguem o relógio do computador.", "smallMuted")
        layout.addWidget(self.bench_note)
        return page

    def _runs(self):
        page, layout = self._layout_page()
        head, _ = self._heading("MIL · SIL · HIL", "Ensaios",
                                button("Importar roteiro", lambda: self.import_files("script")),
                                button("+  Nova execução", self.new_run, "primary"))
        layout.addLayout(head)
        filters = box()
        filters.addWidget(text("Fase das execuções", "fieldLabel"))
        self.phase_filter = combo(self._phases())
        localize(self.phase_filter, accessibleName="Filtrar fase das execuções")
        self.phase_filter.currentIndexChanged.connect(self.render_runs)
        filters.addWidget(self.phase_filter)
        filters.addWidget(text("Veredito", "fieldLabel"))
        self.verdict_filter = combo(self._verdicts())
        localize(self.verdict_filter, accessibleName="Filtrar veredito")
        self.verdict_filter.currentIndexChanged.connect(self.render_runs)
        filters.addWidget(self.verdict_filter)
        filters.addStretch()
        self.run_count = text("", "smallMuted")
        filters.addWidget(self.run_count)
        layout.addLayout(filters)
        self.run_table = new_table(["Caso de teste", "Fase", "Fonte", "Veredito", "Registros", "Criado em"], [0, 60, 120, 120, 80, 145])
        localize(self.run_table, accessibleName="Execuções do projeto")
        self.run_table.itemSelectionChanged.connect(self._run_details)
        self.run_table.doubleClicked.connect(self.open_selected_run)
        self.run_table.setMinimumHeight(200)
        layout.addWidget(self.run_table, 3)
        controls = box()
        controls.addWidget(button("Abrir na bancada", self.open_selected_run))
        controls.addWidget(button("Editar ensaio", self.edit_run))
        controls.addWidget(button("Ver logs", self.show_run_logs))
        controls.addWidget(button("Importar log", lambda: self.import_files("log")))
        controls.addStretch()
        layout.addLayout(controls)
        actions = box()
        self.run_repeat = button("Repetir ensaio", self.repeat_run)
        self.run_delete = button("Excluir ensaio", self.delete_run)
        self.run_report = button("Exportar relatório", self.export_report)
        for control in (self.run_repeat, self.run_delete, self.run_report):
            actions.addWidget(control)
        actions.addStretch()
        layout.addLayout(actions)
        self.run_info = text("", "muted")
        self.run_info.setWordWrap(True)
        layout.addWidget(self.run_info)
        self.revision_details = new_table(["Artefato", "OBC", "Carga útil"], [180, 0, 0])
        self.verification_details = new_table(["Campo", "Valor"], [180, 0])
        for table in (self.revision_details, self.verification_details):
            table.setWordWrap(True)
            table.horizontalHeader().setMinimumSectionSize(80)
            table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            layout.addWidget(table)
        layout.addWidget(text("Roteiros do projeto", "sectionTitle"))
        self.script_table = new_table(["Roteiro", "Fase", "Caso de teste"], [0, 72, 0])
        localize(self.script_table, accessibleName="Roteiros de teste")
        self.script_table.setMinimumHeight(110)
        self.script_table.doubleClicked.connect(self.open_script)
        layout.addWidget(self.script_table, 2)
        return page

    @staticmethod
    def _artifact_types():
        return [(tr("Todos os tipos"), ""), *[(tr(title), key) for key, title in KINDS.items()]]

    @staticmethod
    def _phases():
        return [(tr("Todas"), ""), *[(phase, phase) for phase in PHASES]]

    @staticmethod
    def _verdicts():
        return [(tr("Todos"), "all"), *[(tr(title), key) for key, title in VERDICTS.items()]]

    def _set_locale(self, language):
        self.language = set_language(language)
        app = QApplication.instance()
        app.removeTranslator(self.translator)
        if self.language == DEFAULT_LANGUAGE and not self.translator.isEmpty():
            app.installTranslator(self.translator)

    def change_language(self, language):
        if language == self.language:
            return
        try:
            self.store.set_language(language)
        except OSError as error:
            self.language_buttons[self.language].setChecked(True)
            QMessageBox.warning(self, "SATS Testbed", str(error))
            return
        self._set_locale(language)
        self.language_buttons[self.language].setChecked(True)
        for widget in self.findChildren(QWidget):
            refresh_language(widget)
        for action in self.project_actions:
            refresh_language(action)
        fill_combo(self.verdict_filter, self._verdicts(), self.verdict_filter.currentData())
        fill_combo(self.artifact_filter, self._artifact_types(), self.artifact_filter.currentData())
        fill_combo(self.phase_filter, self._phases(), self.phase_filter.currentData())
        self._list_projects()
        for panel in self.panels.values():
            panel.retranslate(self.port_list)
        if self.project:
            self._bench_labels()
            self._list_runs()
            self.render_files()
            self.render_runs()
        self.statusBar().clearMessage()

    def _act(self, action):
        try:
            return action()
        except Exception as error:
            QMessageBox.warning(self, "SATS Testbed", str(error))
            return None

    def go(self, page):
        if not self.project:
            page = "empty"
        if page in self.nav:
            self.nav[page].setChecked(True)
        self.pages.setCurrentIndex(self.page_indices[page])
        if page == "files":
            self.render_files()
        if page == "runs":
            self.render_runs()

    def _list_projects(self):
        projects = self.store.sorted_projects()
        counts = Counter(project["name"].casefold() for project in projects)
        pairs = []
        for project in projects:
            name = project["name"]
            if counts[name.casefold()] > 1:
                folder = self.store.project_dir(project).name
                if folder != name:
                    name += f" · {folder}"
            pairs.append((name, project["id"]))
        value = self.project["id"] if self.project else self.store.settings.get("active")
        fill_combo(self.project_pick, pairs or [(tr("Nenhum projeto"), "")], value)
        self.project_pick.setEnabled(bool(pairs))
        for nav in self.nav.values():
            nav.setEnabled(bool(pairs))

    def _confirm_switch(self, message):
        if not self.monitor.panels:
            return True
        return QMessageBox.question(self, tr("Monitores seriais"), tr(message),
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def _project_changed(self, _):
        value = self.project_pick.currentData()
        if not value or self.project and self.project["id"] == value:
            return
        if self._confirm_switch("Trocar de projeto e desconectar os monitores?"):
            self._act(lambda: self._set_project(value, "files"))
        self._list_projects()

    def _set_project(self, project_id, page):
        target = self.store.projects[project_id]
        run = self.store.run(target)
        previous = self.project, self.current_run
        self.show_context(target, run)
        try:
            self.store.activate(project_id)
        except OSError:
            if previous[0]:
                self.show_context(*previous)
            raise
        self.log_run_filter = None
        with QSignalBlocker(self.artifact_filter), QSignalBlocker(self.file_search):
            self.artifact_filter.setCurrentIndex(0)
            self.file_search.clear()
        self._list_projects()
        self.go(page)

    def new_project(self):
        dialog = Editor(self, "Novo projeto", "Criar projeto")
        name = QLineEdit()
        name.setMaxLength(80)
        name.setPlaceholderText(tr("Nome da missão ou do experimento"))
        dialog.add_field("Nome do projeto", name)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if self._confirm_switch("Criar projeto e desconectar os monitores?"):
            self._act(lambda: self._set_project(self.store.create(name.text())["id"], "files"))

    def open_demo(self):
        existing = next((item for item in self.store.sorted_projects() if item.get("demo")), None)
        if existing and self.project is existing:
            self.go("bench")
            return
        if self._confirm_switch("Abrir o demonstrador e desconectar os monitores?"):
            self._act(lambda: self._set_project(self.store.create("Demonstrador SATS", demo=True)["id"], "bench"))

    def show_context(self, project, run):
        history = self.monitor.attach(self.store, project, run)
        self.project, self.current_run = project, run
        self._bench_labels()
        self._list_runs()
        self.refresh_ports(announce=False)
        for role, panel in self.panels.items():
            panel.settings_from(project["panels"][role], self.port_list, bool(run and run["mode"] == "sim"))
            panel.set_events(history)

    def _bench_labels(self):
        title = self.project["title"]
        self.bench_title.setText(tr(title) if title == DEFAULT_BENCH_TITLE else title)
        run = self.current_run
        virtual = bool(run and run["mode"] == "sim")
        self.mode_badge.setText(tr("Simulação" if virtual else "Portas seriais"))
        self.mode_badge.setProperty("simulation", virtual)
        self.mode_badge.style().unpolish(self.mode_badge)
        self.mode_badge.style().polish(self.mode_badge)
        self.demo_banner.setVisible(virtual)
        self.no_run_note.setVisible(not run)
        if not run:
            self.mode_badge.setText(tr("Sem execução"))
        for panel in self.panels.values():
            panel.setEnabled(bool(run))
        self._update_simulation_label()
        self.bench_note.setText(tr("Eventos simulados registrados pelo relógio do computador." if virtual
                                   else "Os timestamps seguem o relógio do computador."))

    def _list_runs(self):
        options = [(f"{item['phase']} · {item['case']} · {local_date(item['created'])}", item["id"])
                   for item in reversed(self.project["runs"])]
        fill_combo(self.run_pick, options, self.current_run["id"] if self.current_run else None)

    def refresh_ports(self, announce=True):
        try:
            self.port_list = device_options()
        except (OSError, ValueError) as error:
            self.statusBar().showMessage(tr("Não foi possível listar as portas: {error}", error=error), 8000)
            return
        if self.project:
            for panel in self.panels.values():
                if panel.config:
                    panel.refresh_ports(self.port_list)
        if announce:
            count = len(self.port_list)
            if count > 1:
                message = tr("{count} portas seriais disponíveis.", count=count)
            else:
                message = tr("Uma porta serial disponível." if count else "Nenhuma porta serial detectada.")
            self.statusBar().showMessage(message, 5000)

    def edit_bench(self):
        dialog = Editor(self, "Editar bancada")
        title = QLineEdit(self.project["title"])
        title.setMaxLength(100)
        dialog.add_field("Título da bancada", title)
        fields = {}
        for role, caption in ROLES.items():
            field = QLineEdit(self.project["panels"][role]["name"])
            field.setMaxLength(48)
            dialog.form.addRow(tr("Nome do painel · {role}", role=tr(caption)), field)
            fields[role] = field
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        def save():
            names = {role: label(field.text(), "o nome do painel", 48) for role, field in fields.items()}
            new_title = label(title.text(), "o título da bancada", 100)
            old_title = self.project["title"]
            old_names = {r: self.project["panels"][r]["name"] for r in ROLES}
            self.project["title"] = new_title
            for role, name in names.items():
                self.project["panels"][role]["name"] = name
            try:
                self.store.save(self.project)
            except OSError:
                self.project["title"] = old_title
                for role in old_names:
                    self.project["panels"][role]["name"] = old_names[role]
                raise
            self._bench_labels()
            for panel in self.panels.values():
                panel.update_name()
        self._act(save)

    def save_panel(self, role):
        if self.project is None:
            return
        panel = self.panels[role]
        config = self.project["panels"][role]
        before = config.copy()
        config.update(panel.config_value())
        if before == config:
            return
        try:
            self.store.save(self.project)
        except OSError as error:
            config.update(before)
            self.statusBar().showMessage(tr("Falha ao salvar a configuração do painel: {error}", error=error), 10000)

    def toggle_panel(self, role):
        if not self._require_run():
            return
        if self.monitor.state(role) == "idle":
            panel = self.panels[role]
            self.save_panel(role)
            self._act(lambda: self.monitor.connect_panel(role, panel.port.currentData(), panel.baud.currentData()))
        else:
            self._act(lambda: self.monitor.disconnect_panel(role))

    def connect_demo(self):
        for role in ROLES:
            if self.monitor.state(role) == "idle":
                self.toggle_panel(role)

    def send_command(self, role, value, ending):
        try:
            self.monitor.send(role, value, ending)
        except ValueError as error:
            self.statusBar().showMessage(str(error), 7500)
        else:
            self.panels[role].command.clear()

    def _panel_state(self, role, state):
        self.panels[role].set_state(state)
        self._update_simulation_label()

    def _update_simulation_label(self):
        ready = all(self.monitor.state(r) == "connected" for r in ROLES)
        self.demo_connect.setText(tr("Simulação conectada" if ready else "Conectar simulação"))
        self.demo_connect.setEnabled(not ready)

    def _serial_event(self, event):
        self.panels[event["role"]].receive(event)

    def save_log(self, role):
        if not self._require_run():
            return
        base = self.current_run["phase"].lower()
        default = base + ("-combinado.txt" if role == "both" else f"-{role}.txt")
        value, accepted = QInputDialog.getText(self, tr("Salvar log"), tr("Nome do arquivo"), text=default)
        if not accepted:
            return

        def save():
            name = label(value, "o nome do log", 110)
            if not name.lower().endswith(".txt"):
                name += ".txt"
            if len(relative_file(name).parts) != 1:
                raise ValueError(tr("Informe somente o nome do arquivo."))
            with tempfile.TemporaryDirectory(prefix="sats-log-") as tmp:
                target = Path(tmp) / name
                export_log(self.store, self.project, self.current_run, target, role)
                self.store.import_artifact(
                    self.project, kind="log", sources=[(name, target)], run_id=self.current_run["id"],
                    detail="Combinado" if role == "both" else ROLES[role], maximum=target.stat().st_size,
                )
            self.render_files()
            self.render_runs()
            self.statusBar().showMessage(tr("Log salvo na execução: {name}", name=name), 8000)
        self._act(save)

    def _file_filter_changed(self, _):
        self.log_run_filter = None
        self.render_files()

    def render_files(self, _=None):
        if not self.project:
            return
        kind = self.artifact_filter.currentData()
        word = self.file_search.text().strip().casefold()
        rows = []
        for item in reversed(self.project["artifacts"]):
            if kind and item["kind"] != kind or self.log_run_filter and item.get("run") != self.log_run_filter:
                continue
            loc = self.store.artifact_dir(self.project, item).relative_to(self.store.project_dir(self.project))
            fields = (item["name"], tr(KINDS[item["kind"]]), tr(ROLES.get(item.get("role"), "Compartilhado")),
                      item.get("revision") or "—", loc.as_posix())
            if not word or word in " ".join(fields).casefold():
                rows.append((item["id"], fields))
        previous = selected_id(self.file_table)
        fill_table(self.file_table, rows, previous)
        caption = tr("{count} arquivo" if len(rows) == 1 else "{count} arquivos", count=len(rows))
        if self.log_run_filter:
            caption += tr(" · execução filtrada")
        self.file_count.setText(caption)
        self._file_details()

    def _file_details(self):
        item = self.store.artifact(self.project, selected_id(self.file_table)) if self.project else None
        for control in (self.file_edit, self.file_delete, self.file_check):
            control.setEnabled(bool(item))
        self.file_open.setEnabled(bool(item))
        self.file_location.setEnabled(bool(item))
        self.file_link.setEnabled(bool(item) and item["kind"] in LINEAGE[1:])
        if not item:
            self.file_info.setText(tr("Nenhum arquivo nesta seleção."))
            return
        names = item["files"]
        files = ", ".join(names[:3]) + (tr(" e mais {count}", count=len(names) - 3) if len(names) > 3 else "")
        linked = self.store.artifact(self.project, item.get("source"))
        origin = tr(" · Origem: {name}", name=artifact_label(linked)) if linked else ""
        run = self.store.run(self.project, item.get("run")) if item.get("run") else None
        case = f" · {run['phase']} · {run['case']}" if run else ""
        detail = f"{tr(item['detail'])} · " if item.get("detail") else ""
        self.file_info.setText(detail + files + origin + case + "\nSHA-256 " + item["sha256"])

    def edit_origin(self):
        item = self.store.artifact(self.project, selected_id(self.file_table))
        if not item or item["kind"] not in LINEAGE[1:]:
            return
        previous = LINEAGE[LINEAGE.index(item["kind"]) - 1]
        options = [(artifact_label(source), source["id"]) for source in reversed(self.project["artifacts"])
                   if source["kind"] == previous and source.get("role") in (None, "", item.get("role"))]
        dialog = Editor(self, "Vincular origem")
        field = combo([(tr("Não informado"), ""), *options], item.get("source"))
        dialog.form.addRow(text(artifact_label(item), "muted"))
        dialog.add_field(KINDS[previous], field)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._act(lambda: self.store.set_source(self.project, item, field.currentData()))
            self.render_files()

    def import_files(self, kind="model"):
        if not isinstance(kind, str):
            kind = "model"
        run = self._selected_run() if kind == "log" else self.current_run
        dialog = ImportDialog(self, self.store, self.project, kind, run or self.current_run)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.log_run_filter = None
            self.render_files()
            self.render_runs()
            self.statusBar().showMessage(tr("Artefato importado e indexado."), 6000)

    @staticmethod
    def _open_path(path):
        if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            raise ValueError(tr("Não foi possível abrir {name}.", name=path.name))

    def open_project_folder(self):
        self._act(lambda: self._open_path(self.store.project_dir(self.project)))

    def export_project(self):
        name = folder_name(self.project["name"], "SATS") + ".zip"
        title = tr("Exportar projeto (.zip)")
        target, _ = QFileDialog.getSaveFileName(self, title, str(Path(self.store.folder_preference("export:project")) / name), tr("Arquivo ZIP (*.zip)"))
        if not target:
            return
        if not target.lower().endswith(".zip"):
            target += ".zip"
            if Path(target).exists() and QMessageBox.question(
                self, title, tr("Substituir o ZIP existente?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return

        def save():
            self.store.export_project(self.project, target)
            self._remember_folder("export:project", Path(target).parent)
            self.statusBar().showMessage(tr("Projeto exportado: {name}", name=target), 10000)

        self._act(save)

    def _open_item(self, identifier, folder=False):
        item = self.store.artifact(self.project, identifier)
        if item:
            originals = self.store.original_dir(self.project, item)
            path = originals if folder or len(item["files"]) != 1 else originals / relative_file(item["files"][0])
            self._act(lambda: self._open_path(path))

    def open_artifact(self):
        self._open_item(selected_id(self.file_table))

    def open_artifact_folder(self):
        self._open_item(selected_id(self.file_table), folder=True)

    def open_script(self):
        self._open_item(selected_id(self.script_table))

    def new_run(self):
        dialog = RunDialog(self, self.store, self.project, self.current_run)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if not self._confirm_switch("Criar uma execução e desconectar os monitores?"):
            return

        def create():
            self.monitor.stop_all()
            run = self.store.save_run(self.project, *dialog.values(), verification=dialog.verification_values())
            self.show_context(self.project, run)
            self.go("bench")
        self._act(create)

    def _selected_run(self):
        run_id = selected_id(self.run_table)
        return self.store.run(self.project, run_id) if self.project and run_id else None

    def edit_run(self):
        item = self._selected_run()
        if not item:
            return
        dialog = RunDialog(self, self.store, self.project, item, editing=True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._act(lambda: self.store.save_run(self.project, *dialog.values(), run=item,
                                                  verification=dialog.verification_values()))
            self.render_runs()

    def _run_changed(self, _):
        run_id = self.run_pick.currentData()
        if run_id:
            self._switch_run(run_id)

    def open_selected_run(self):
        item = self._selected_run()
        if item and self._switch_run(item["id"]):
            self.go("bench")

    def _switch_run(self, run_id):
        if self.current_run and run_id == self.current_run["id"]:
            return True
        if not self._confirm_switch("Trocar de execução e desconectar os monitores?"):
            self._list_runs()
            return False

        def switch():
            previous = self.current_run
            run = self.store.run(self.project, run_id)
            self.show_context(self.project, run)
            try:
                self.store.choose_run(self.project, run_id)
            except OSError:
                self.show_context(self.project, previous)
                raise
            return True
        changed = self._act(switch)
        if not changed:
            self._list_runs()
        return changed

    def render_runs(self, _=None):
        if not self.project:
            return
        phase = self.phase_filter.currentData()
        verdict = self.verdict_filter.currentData()
        records = [r for r in reversed(self.project["runs"])
                   if (not phase or r["phase"] == phase)
                   and (verdict == "all" or r.get("verification", {}).get("verdict", "") == verdict)]
        self.run_count.setText(tr("{count} execução" if len(records) == 1 else "{count} execuções", count=len(records)))
        log_counts = {}
        for item in self.project["artifacts"]:
            if item["kind"] == "log":
                run_id = item.get("run")
                log_counts[run_id] = log_counts.get(run_id, 0) + 1
        rows = [(item["id"], (item["case"] + (tr(" · Ativa") if self.current_run and item["id"] == self.current_run["id"] else ""), item["phase"],
                              tr("Simulação" if item["mode"] == "sim" else "Portas seriais"),
                              tr(VERDICTS.get(item.get("verification", {}).get("verdict", ""), VERDICTS[""])),
                              str(log_counts.get(item["id"], 0)), local_date(item["created"])))
                for item in records]
        fill_table(self.run_table, rows, selected_id(self.run_table) or (self.current_run["id"] if self.current_run else None))
        scripts = [(item["id"], (item["name"], item["phase"], item["case"]))
                   for item in reversed(self.project["artifacts"])
                   if item["kind"] == "script"]
        fill_table(self.script_table, scripts, selected_id(self.script_table))
        self._run_details()

    def _run_details(self):
        item = self._selected_run()
        for control in (self.run_repeat, self.run_delete, self.run_report):
            control.setEnabled(bool(item))
        for table in (self.revision_details, self.verification_details):
            table.setVisible(bool(item))
        if not item:
            self.run_info.setText(tr("Nenhum ensaio. Use Nova execução para criar seu primeiro caso de teste." if not self.project or not self.project["runs"]
                                     else "Nenhuma execução neste filtro."))
            return
        self.run_info.setText(tr("ID do ensaio") + " · " + item["id"])
        revisions = self.store.revisions_for_run(item)
        rows = []
        for kind in LINEAGE:
            values = [tr(KINDS[kind])]
            for role in ROLES:
                artifact = self.store.artifact(self.project, revisions[role].get(kind))
                values.append(artifact_label(artifact) if artifact else tr("Não informado"))
            rows.append((kind, values))
        fill_table(self.revision_details, rows)
        verification = item.get("verification", {})
        rows = []
        for caption, key in (("ID do requisito", "requirement"), ("Resultado esperado", "expected"),
                             ("Resultado observado", "observed"), ("Veredito", "verdict")):
            value = verification.get(key, "")
            if key == "verdict":
                value = tr(VERDICTS.get(value, VERDICTS[""]))
            rows.append((key, (tr(caption), value or "—")))
        fill_table(self.verification_details, rows)
        self._fit_details()

    def _fit_details(self):
        for table in (self.revision_details, self.verification_details):
            table.resizeRowsToContents()
            height = table.horizontalHeader().height() + 6 + sum(table.rowHeight(i) for i in range(table.rowCount()))
            table.setFixedHeight(min(500, max(150, height)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "revision_details"):
            self._fit_details()

    def _require_run(self):
        if self.current_run:
            return True
        QMessageBox.information(self, tr("Execução"), tr("Crie ou selecione uma execução para conectar os monitores e registrar logs."))
        return False

    def _remember_folder(self, key, directory):
        try:
            self.store.remember_folder(key, directory)
        except OSError as error:
            self.statusBar().showMessage(str(error), 8000)

    def import_project(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Importar projeto (.zip)"),
                                               self.store.folder_preference("import:project"), tr("Arquivo ZIP (*.zip)"))
        if not path:
            return
        self._remember_folder("import:project", Path(path).parent)
        question = tr("O projeto será importado como uma cópia independente. Nomes de pastas repetidos receberão um sufixo. Nenhum projeto existente será substituído. Continuar?")
        if QMessageBox.question(self, tr("Importar projeto (.zip)"), question,
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                               QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        if not self._confirm_switch("Trocar de projeto e desconectar os monitores?"):
            return
        def load():
            project = self.store.import_project(path)
            self._set_project(project["id"], "files")
            self.statusBar().showMessage(tr("Projeto importado: {name}", name=project["name"]), 10000)
        self._act(load)

    def rename_project(self):
        if not self.project:
            return
        dialog = Editor(self, "Renomear projeto")
        name = QLineEdit(self.project["name"])
        name.setMaxLength(80)
        dialog.add_field("Nome do projeto", name)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        value = name.text()
        if not self._confirm_switch("Renomear o projeto e desconectar os monitores? A captura atual será interrompida."):
            return
        def rename():
            run_id = self.current_run["id"] if self.current_run else None
            self.monitor.close()
            try:
                self.store.rename_project(self.project, value)
            finally:
                self.show_context(self.project, self.store.run(self.project, run_id))
            self._list_projects()
            self.render_files()
        self._act(rename)

    def edit_artifact(self):
        item = self.store.artifact(self.project, selected_id(self.file_table))
        if not item:
            return
        dialog = Editor(self, "Editar arquivo")
        name = QLineEdit(item["name"])
        name.setMaxLength(160)
        dialog.add_field("Nome no projeto", name)
        dialog.form.addRow(button("Restaurar nome da importação", lambda: name.setText(self.store.default_artifact_name(item))))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            def rename():
                self.store.rename_artifact(self.project, item, name.text())
                self.render_files()
                self.render_runs()
            self._act(rename)

    def _confirm_delete(self, title, message):
        question = QMessageBox(QMessageBox.Icon.Warning, tr(title), message, parent=self)
        question.setTextFormat(Qt.TextFormat.PlainText)
        accept = question.addButton(tr(title), QMessageBox.ButtonRole.DestructiveRole)
        cancel = question.addButton(tr("Cancelar"), QMessageBox.ButtonRole.RejectRole)
        question.setDefaultButton(cancel)
        question.setEscapeButton(cancel)
        question.exec()
        return question.clickedButton() is accept

    def delete_artifact(self):
        item = self.store.artifact(self.project, selected_id(self.file_table))
        if not item:
            return
        dependencies = self.store.artifact_dependencies(self.project, item)
        if dependencies:
            QMessageBox.information(self, tr("Excluir arquivo"), tr("O arquivo possui vínculos e não pode ser excluído.") + "\n\n" + "\n".join(dependencies))
            return
        message = tr("Excluir {name}? Os arquivos serão removidos do projeto. Esta ação não pode ser desfeita.",
                     name=artifact_label(item)) + "\n" + tr(KINDS[item["kind"]]) + "\n" + "\n".join(item["files"])
        if not self._confirm_delete("Excluir arquivo", message):
            return
        def remove():
            self.store.delete_artifact(self.project, item)
            self.current_run = self.store.run(self.project)
            self.monitor.run = self.current_run
            self.render_files()
            self.render_runs()
        self._act(remove)

    def delete_run(self):
        item = self._selected_run()
        if not item:
            return
        message = tr("Excluir o ensaio {case} ({phase}, {id})? A captura e os logs exclusivos também serão excluídos. Esta ação não pode ser desfeita.",
                     case=item["case"], phase=item["phase"], id=item["id"])
        active = bool(self.current_run and self.current_run["id"] == item["id"])
        if active:
            message += "\n\n" + tr("Este ensaio está ativo. Os monitores serão desconectados e a captura será interrompida.")
        if not self._confirm_delete("Excluir ensaio", message):
            return
        def remove():
            if active:
                self.monitor.close()
            try:
                self.store.delete_run(self.project, item)
            finally:
                if active:
                    self.show_context(self.project, self.store.run(self.project))
            self.current_run = self.store.run(self.project)
            self.monitor.run = self.current_run
            self._list_runs()
            self.render_files()
            self.render_runs()
        self._act(remove)

    def repeat_run(self):
        item = self._selected_run()
        if not item:
            return
        dialog = RunDialog(self, self.store, self.project, item, repeating=True)
        if dialog.exec() != QDialog.DialogCode.Accepted or not self._confirm_switch("Criar uma execução e desconectar os monitores?"):
            return
        def create():
            self.monitor.stop_all()
            verification = dialog.verification_values()
            verification.update(observed="", verdict="")
            run = self.store.save_run(self.project, *dialog.values(), verification=verification, repeated_from=item["id"])
            self.show_context(self.project, run)
            self.go("bench")
        self._act(create)

    def export_report(self):
        item = self._selected_run()
        if not item:
            return
        name = folder_name(item["case"], "Ensaio")[:80] + ".html"
        target, _ = QFileDialog.getSaveFileName(self, tr("Exportar relatório"),
                        str(Path(self.store.folder_preference("export:report")) / name), tr("Relatório HTML (*.html)"))
        if not target:
            return
        if not target.lower().endswith((".html", ".htm")):
            target += ".html"
            if Path(target).exists() and not self._confirm_delete("Exportar relatório", tr("Substituir o relatório existente?")):
                return
        def save():
            path = Path(target).resolve()
            if path.is_relative_to(self.store.project_dir(self.project).resolve()):
                raise ValueError(tr("Salve o relatório fora da pasta do projeto."))
            save_report(path, trial_report(self.store, self.project, item, self.language))
            self._remember_folder("export:report", path.parent)
            self.statusBar().showMessage(tr("Relatório salvo: {name}", name=target), 10000)
        self._act(save)

    def check_artifact(self):
        item = self.store.artifact(self.project, selected_id(self.file_table))
        if item:
            self._show_integrity([item])

    def check_project(self):
        self._show_integrity(self.project["artifacts"])

    def _show_integrity(self, items):
        results = [self.store.integrity(self.project, item) for item in items]
        dialog = Editor(self, "Verificar integridade", "Fechar")
        dialog.resize(1050, 650)
        browser = QTextBrowser()
        browser.setHtml(integrity_report(results, self.language))
        dialog.content.insertWidget(1, browser, 1)
        dialog.exec()

    def show_run_logs(self):
        item = self._selected_run()
        if item:
            with QSignalBlocker(self.artifact_filter), QSignalBlocker(self.file_search):
                self.artifact_filter.setCurrentIndex(self.artifact_filter.findData("log"))
                self.file_search.clear()
            self.log_run_filter = item["id"]
            self.go("files")

    def closeEvent(self, event):
        try:
            self.monitor.close()
        except (OSError, ValueError) as error:
            self.statusBar().showMessage(str(error), 8000)
            event.ignore()
            return
        QApplication.instance().removeTranslator(self.translator)
        super().closeEvent(event)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="SATS Testbed")
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("SATS Testbed")
    app.setOrganizationName("SATS")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if os.name == "nt" else "DejaVu Sans", 9))
    sheet = (ASSETS / "style.qss").read_text(encoding="utf-8")
    app.setStyleSheet(sheet.replace("$ASSETS", ASSETS.resolve().as_posix()))
    try:
        args.data_dir.mkdir(parents=True, exist_ok=True)
        with project_lock(args.data_dir / "sats.lock"):
            window = Window(Store(args.data_dir))
            window.show()
            return app.exec()
    except Exception:
        try:
            (args.data_dir / "erro-desktop.txt").write_text(traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        QMessageBox.critical(None, "SATS Testbed", traceback.format_exc().splitlines()[-1])
        return 1
