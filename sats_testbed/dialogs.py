"""Native project, import and run dialogs."""

import math
from pathlib import Path

from PySide6.QtCore import Qt

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QLineEdit,
    QMessageBox, QPlainTextEdit, QWidget,
)

from .i18n import tr
from .storage import KINDS, LINEAGE, PHASES, ROLES, VERDICTS, artifact_label, local_date, source_files
from .widgets import box, button, combo, fill_combo, text


class Editor(QDialog):
    def __init__(self, owner, title, accept="Salvar"):
        super().__init__(owner)
        self.setWindowTitle(tr(title))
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
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr(accept))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty("variant", "primary")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Cancelar"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.content.addWidget(self.buttons)

    def add_field(self, caption, widget):
        self.form.addRow(tr(caption), widget)


class ImportDialog(Editor):
    def __init__(self, owner, store, project, initial_kind, active_run):
        super().__init__(owner, "Importar arquivos", "Importar")
        self.store, self.project = store, project
        active_run = active_run or {}
        self.paths = []
        self.folder = False
        self.kind = combo([(tr(name), key) for key, name in KINDS.items()], initial_kind)
        self.role = combo([])
        self.display_name = QLineEdit()
        self.display_name.setPlaceholderText(tr("Usa o nome do arquivo se vazio"))
        self.revision = QLineEdit()
        self.revision.setPlaceholderText(tr("Ex. v1.0"))
        self.source = combo([])
        self.phase = combo([(p, p) for p in PHASES], active_run.get("phase", "HIL"))
        self.case = QLineEdit()
        self.run = combo([(f"{item['phase']} · {item['case']} · {local_date(item['created'])}", item["id"])
                          for item in reversed(project["runs"])], active_run.get("id"))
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
        for caption, widget in (("Tipo", self.kind), ("Componente", self.role), ("Nome no projeto", self.display_name),
                                ("Revisão", self.revision), ("Revisão de origem", self.source), ("Fase", self.phase),
                                ("Caso de teste", self.case), ("Execução", self.run)):
            self.add_field(caption, widget)
        self.form.addRow(file_widget)
        self.form.addRow(self.chosen)
        self.form.addRow(self.hint)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.role.currentIndexChanged.connect(self._update_sources)
        self._kind_changed()

    def _kind_changed(self, _=None):
        self.paths = []
        self.chosen.setText(tr("Nenhum arquivo selecionado"))
        kind = self.kind.currentData()
        mandatory_role = kind in ("create", "code", "sketch")
        roles = [(tr(caption), role) for role, caption in ROLES.items()]
        fill_combo(self.role, roles if mandatory_role else [(tr("Compartilhado"), ""), *roles],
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
        self.hint.setText(tr(hints[kind]))
        self._update_sources()

    def _update_sources(self, _=None):
        kind, role = self.kind.currentData(), self.role.currentData()
        if kind in LINEAGE[1:]:
            previous = LINEAGE[LINEAGE.index(kind) - 1]
            options = [(artifact_label(item), item["id"]) for item in reversed(self.project["artifacts"])
                       if item["kind"] == previous and item.get("role") in (None, "", role)]
            fill_combo(self.source, [(tr("Não informado"), ""), *options], self.source.currentData())

    def _picked(self, paths, folder=False):
        if paths:
            self.paths = [Path(p) for p in paths]
            self.folder = folder
            summary = self.paths[0].name if len(paths) == 1 else tr("{count} arquivos selecionados", count=len(paths))
            self.chosen.setText(summary)
            self.chosen.setToolTip("\n".join(paths))

    def pick_files(self):
        directory = self.store.folder_preference("import:" + self.kind.currentData())
        if self.kind.currentData() == "model":
            path, _ = QFileDialog.getOpenFileName(self, tr("Selecionar modelo UPPAAL"), directory, tr("Modelo UPPAAL (*.xml)"))
            selected = [path] if path else []
        else:
            paths, _ = QFileDialog.getOpenFileNames(self, tr("Selecionar arquivos"), directory)
            selected = paths
        self._picked(selected)
        if selected:
            self._remember_folder(self.paths[0].parent)

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Selecionar pasta"),
                                                self.store.folder_preference("import:" + self.kind.currentData()))
        self._picked([path] if path else [], folder=True)
        if path:
            self._remember_folder(path)

    def _remember_folder(self, directory):
        try:
            self.store.remember_folder("import:" + self.kind.currentData(), directory)
        except OSError as error:
            QMessageBox.warning(self, tr("Importar arquivos"), str(error))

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
            QMessageBox.warning(self, tr("Importar arquivos"), str(error))
            return
        super().accept()


class RunDialog(Editor):
    def __init__(self, owner, store, project, current, editing=False, repeating=False):
        super().__init__(owner, "Editar ensaio" if editing else "Nova execução",
                         "Salvar" if editing else "Criar execução")
        current = current or {}
        self.store, self.project, self.current = store, project, current
        self.editing = editing
        self.setMinimumWidth(690)
        self.phase = combo([(p, p) for p in PHASES], current.get("phase", "HIL"))
        self.case = QLineEdit(current.get("case", "") if editing or repeating else "")
        self.case.setPlaceholderText(tr("Ex. Aquisição nominal"))
        self.case.setMaxLength(120)
        self.mode = combo([(tr("Portas seriais"), "real"), (tr("Simulação da interface"), "sim")], current.get("mode", "real"))
        for field, title in ((self.phase, "Fase"), (self.case, "Caso de teste"), (self.mode, "Fonte da captura")):
            self.add_field(title, field)
            field.setEnabled(not editing)
        verification = dict(current.get("verification", {})) if editing or repeating else {}
        if repeating:
            verification.update(observed="", verdict="")
        self.requirement = QLineEdit(verification.get("requirement", ""))
        self.requirement.setMaxLength(120)
        self.expected = QPlainTextEdit(verification.get("expected", ""))
        self.observed = QPlainTextEdit(verification.get("observed", ""))
        self.verdict = combo([(tr(caption), code) for code, caption in VERDICTS.items()], verification.get("verdict"))
        for field in (self.expected, self.observed):
            field.setTabChangesFocus(True)
            field.setProperty("verification", True)
            field.ensurePolished()
            margins = field.contentsMargins()
            height = math.ceil(3 * field.fontMetrics().lineSpacing() + 2 * field.document().documentMargin()
                               + 2 * field.frameWidth() + margins.top() + margins.bottom() + 12)
            height = max(88, height)
            field.setStyleSheet(f"min-height: {height}px; max-height: {height}px;")
            field.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        for caption, field in (("ID do requisito", self.requirement), ("Resultado esperado", self.expected),
                               ("Resultado observado", self.observed), ("Veredito", self.verdict)):
            self.add_field(caption, field)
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
                select = combo([(tr("Não informado"), ""), *options], initial[role].get(kind))
                select.setAccessibleName(f"{tr(caption)} · {tr(KINDS[kind])}")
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

    def verification_values(self):
        return {"requirement": self.requirement.text(), "expected": self.expected.toPlainText(),
                "observed": self.observed.toPlainText(), "verdict": self.verdict.currentData()}

    def accept(self):
        if not self.case.text().strip():
            QMessageBox.warning(self, tr("Execução"), tr("Informe o caso de teste."))
            return
        super().accept()
