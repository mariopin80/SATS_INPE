"""Native project, import and run dialogs."""

from pathlib import Path

from PySide6.QtCore import Qt

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QLineEdit,
    QMessageBox, QWidget,
)

from .storage import KINDS, LINEAGE, PHASES, ROLES, artifact_label, local_date, source_files
from .widgets import box, button, combo, fill_combo, text


class Editor(QDialog):
    def __init__(self, owner, title, accept="Salvar"):
        super().__init__(owner)
        self.setWindowTitle(title)
        self.setMinimumWidth(550)
        self.content = box(vertical=True, spacing=14, margins=(18, 18, 18, 14))
        self.setLayout(self.content)
        self.content.addWidget(text(title, "dialogTitle"))
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(16)
        self.form.setVerticalSpacing(10)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.content.addLayout(self.form)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(accept)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("variant", "primary")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.content.addWidget(self.buttons)


class ImportDialog(Editor):
    def __init__(self, owner, store, project, initial_kind, active_run):
        super().__init__(owner, "Importar arquivos", "Importar")
        self.store, self.project = store, project
        self.paths = []
        self.folder = False
        self.kind = combo([(name, key) for key, name in KINDS.items()], initial_kind)
        self.role = combo([("Compartilhado", ""), *[(title, role) for role, title in ROLES.items()]])
        self.display_name = QLineEdit()
        self.display_name.setPlaceholderText("Usa o nome do arquivo se vazio")
        self.revision = QLineEdit()
        self.revision.setPlaceholderText("Ex. v1.0")
        self.source = combo([])
        self.phase = combo([(p, p) for p in PHASES], active_run["phase"])
        self.case = QLineEdit()
        self.run = combo([(f"{item['phase']} · {item['case']} · {local_date(item['created'])}", item["id"])
                          for item in reversed(project["runs"])], active_run["id"])
        file_actions = box(spacing=7)
        file_actions.addWidget(button("Selecionar arquivos…", self.pick_files))
        file_actions.addWidget(button("Selecionar pasta…", self.pick_folder))
        file_actions.addStretch()
        file_widget = QWidget()
        file_widget.setLayout(file_actions)
        self.chosen = text("", "smallMuted")
        self.chosen.setWordWrap(True)
        self.chosen.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.hint = text("", "smallMuted")
        self.hint.setWordWrap(True)
        self.form.addRow("Tipo", self.kind)
        self.form.addRow("Componente", self.role)
        self.form.addRow("Nome no projeto", self.display_name)
        self.form.addRow("Revisão", self.revision)
        self.form.addRow("Revisão de origem", self.source)
        self.form.addRow("Fase", self.phase)
        self.form.addRow("Caso de teste", self.case)
        self.form.addRow("Execução", self.run)
        self.form.addRow(file_widget)
        self.form.addRow(self.chosen)
        self.form.addRow(self.hint)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.role.currentIndexChanged.connect(self._update_sources)
        self._kind_changed()

    def _kind_changed(self, _=None):
        self.paths = []
        self.chosen.setText("Nenhum arquivo selecionado")
        kind = self.kind.currentData()
        mandatory_role = kind in ("create", "code", "sketch")
        fill_combo(self.role, [(caption, role) for role, caption in ROLES.items()] if mandatory_role else
                   [("Compartilhado", ""), *[(caption, role) for role, caption in ROLES.items()]],
                   self.role.currentData())
        self.form.setRowVisible(self.role, kind in LINEAGE)
        self.form.setRowVisible(self.revision, kind in (*LINEAGE, "library"))
        self.form.setRowVisible(self.source, kind in LINEAGE[1:])
        self.form.setRowVisible(self.phase, kind == "script")
        self.form.setRowVisible(self.case, kind == "script")
        self.form.setRowVisible(self.run, kind == "log")
        hints = {
            "model": "Selecione o XML exportado pelo UPPAAL.",
            "create": "Selecione o .scm, .sct ou ZIP do CREATE.",
            "code": "Selecione a pasta do código, o ZIP ou todos os fontes e cabeçalhos gerados.",
            "sketch": "Selecione a pasta completa, o ZIP ou o .ino com os arquivos auxiliares.",
            "library": "Selecione a biblioteca e seus arquivos.",
            "guide": "Selecione os arquivos do guia.",
            "script": "Associe o roteiro à fase e ao caso que ele descreve.",
            "log": "Associe o registro à execução correspondente.",
        }
        self.hint.setText(hints[kind])
        self._update_sources()

    def _update_sources(self, _=None):
        kind, role = self.kind.currentData(), self.role.currentData()
        if kind in LINEAGE[1:]:
            previous = LINEAGE[LINEAGE.index(kind) - 1]
            options = [(artifact_label(item), item["id"]) for item in reversed(self.project["artifacts"])
                       if item["kind"] == previous and item.get("role") in (None, "", role)]
            fill_combo(self.source, [("Não informado", ""), *options], self.source.currentData())

    def _picked(self, paths, folder=False):
        if paths:
            self.paths = [Path(p) for p in paths]
            self.folder = folder
            summary = self.paths[0].name if len(paths) == 1 else f"{len(paths)} arquivos selecionados"
            self.chosen.setText(summary)
            self.chosen.setToolTip("\n".join(paths))

    def pick_files(self):
        if self.kind.currentData() == "model":
            path, _ = QFileDialog.getOpenFileName(self, "Selecionar modelo UPPAAL", "", "Modelo UPPAAL (*.xml)")
            self._picked([path] if path else [])
        else:
            paths, _ = QFileDialog.getOpenFileNames(self, "Selecionar arquivos")
            self._picked(paths)

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Selecionar pasta")
        self._picked([path] if path else [], folder=True)

    def accept(self):
        kind = self.kind.currentData()
        try:
            self.result_artifact = self.store.import_artifact(
                self.project, kind=kind, sources=source_files(self.paths, self.folder),
                name=self.display_name.text(), revision=self.revision.text() if kind in (*LINEAGE, "library") else "",
                role=self.role.currentData() if kind in LINEAGE else "",
                related=self.source.currentData() if kind in LINEAGE[1:] else "",
                phase=self.phase.currentData(), case=self.case.text(), run_id=self.run.currentData(),
            )
        except Exception as error:
            QMessageBox.warning(self, "Importar arquivos", str(error))
            return
        super().accept()


class RunDialog(Editor):
    def __init__(self, owner, store, project, current, editing=False):
        super().__init__(owner, "Vincular revisões do ensaio" if editing else "Nova execução",
                         "Salvar vínculos" if editing else "Criar execução")
        self.store, self.project, self.current = store, project, current
        self.editing = editing
        self.setMinimumWidth(690)
        self.phase = combo([(p, p) for p in PHASES], current["phase"])
        self.case = QLineEdit(current["case"] if editing else "")
        self.case.setPlaceholderText("Ex. Aquisição nominal")
        self.case.setMaxLength(120)
        self.mode = combo([("Portas seriais", "real"), ("Simulação da interface", "sim")], current["mode"])
        for field, title in ((self.phase, "Fase"), (self.case, "Caso de teste"), (self.mode, "Fonte da captura")):
            self.form.addRow(title, field)
            field.setEnabled(not editing)
        initial = store.revisions_for_run(current)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        self.revisions = {}
        for col, (role, caption) in enumerate(ROLES.items(), 1):
            grid.addWidget(text(caption, "fieldLabel"), 0, col)
            self.revisions[role] = {}
            for row, kind in enumerate(LINEAGE, 1):
                if col == 1:
                    grid.addWidget(text(KINDS[kind], "fieldLabel"), row, 0)
                options = [(artifact_label(item), item["id"]) for item in reversed(project["artifacts"])
                           if item["kind"] == kind and item.get("role") in (None, "", role)]
                select = combo([("Não informado", ""), *options], initial[role].get(kind))
                select.setAccessibleName(f"{caption} · {KINDS[kind]}")
                select.currentIndexChanged.connect(lambda _, r=role, k=kind: self._trace(r, k))
                grid.addWidget(select, row, col)
                self.revisions[role][kind] = select
        wrapper = QWidget()
        wrapper.setLayout(grid)
        self.form.addRow(wrapper)
        if not editing:
            for role in ROLES:
                for kind in reversed(LINEAGE[1:]):
                    if self.revisions[role][kind].currentData():
                        self._trace(role, kind)
                        break

    def _trace(self, role, kind):
        selectors = self.revisions[role]
        start = LINEAGE.index(kind)
        item = self.store.artifact(self.project, selectors[kind].currentData())
        for pos in range(start - 1, -1, -1):
            if not item or not item.get("source"):
                break
            back = item["source"]
            selector = selectors[LINEAGE[pos]]
            idx = selector.findData(back)
            if idx < 0:
                break
            selector.setCurrentIndex(idx)
            item = self.store.artifact(self.project, back)

    def values(self):
        revisions = {role: {kind: selector.currentData() for kind, selector in fields.items()
                            if selector.currentData()}
                     for role, fields in self.revisions.items()}
        return self.phase.currentData(), self.case.text(), self.mode.currentData(), revisions

    def accept(self):
        if not self.case.text().strip():
            QMessageBox.warning(self, "Execução", "Informe o caso de teste.")
            return
        super().accept()
