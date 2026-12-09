"""UI-level lifecycle checks. Requires the optional desktop dependencies."""
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Desktop dependencies not installed')
class DesktopWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sats_testbed.storage import Store
        from sats_testbed.app import Window
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        self.project = self.store.create('Missão de teste')
        self.window = Window(self.store)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def test_empty_to_first_trial_and_last_deletion_in_both_languages(self):
        from sats_testbed.dialogs import RunDialog
        w = self.window
        for lang in ('pt-BR', 'en-GB'):
            w.change_language(lang)
            w.go('runs')
            dialog = RunDialog(w, self.store, self.project, None)
            self.assertEqual(dialog.case.text(), '')
            self.assertIsNone(w.current_run)
            self.assertFalse(w.panels['obc'].isEnabled())
            dialog.case.setText('Nominal')
            run = self.store.save_run(self.project, *dialog.values())
            dialog.deleteLater()
            w.show_context(self.project, run)
            w.render_runs()
            self.assertTrue(w.panels['obc'].isEnabled())
            with patch.object(w, '_confirm_delete', return_value=False):
                w.delete_run()
            self.assertEqual(len(self.project['runs']), 1)
            with patch.object(w, '_confirm_delete', return_value=True):
                w.delete_run()
            self.assertFalse(self.project['runs'])
            self.assertIsNone(w.current_run)
            self.assertFalse(w.panels['obc'].isEnabled())
        self.assertEqual(self.store.__class__(self.store.root).warnings, [])

    def test_filters_repeat_form_and_immutable_run_identity(self):
        from sats_testbed.dialogs import RunDialog
        run = self.store.save_run(self.project, 'MIL', 'Nominal', 'real', {}, verification={
            'requirement':'REQ-01','expected':'42','observed':'42','verdict':'pass'})
        w = self.window
        w.show_context(self.project, run)
        for lang in ('pt-BR','en-GB'):
            w.change_language(lang)
            w.go('runs')
            w.verdict_filter.setCurrentIndex(w.verdict_filter.findData('fail'))
            self.assertEqual(w.run_table.rowCount(), 0)
            w.verdict_filter.setCurrentIndex(w.verdict_filter.findData('pass'))
            self.assertEqual(w.run_table.rowCount(), 1)
            w.phase_filter.setCurrentIndex(w.phase_filter.findData('HIL'))
            self.assertEqual(w.run_table.rowCount(), 0)
            w.phase_filter.setCurrentIndex(0)
            edit = RunDialog(w, self.store, self.project, run, editing=True)
            for control in (edit.case, edit.phase, edit.mode):
                self.assertFalse(control.isEnabled())
            edit.deleteLater()
            repeat = RunDialog(w, self.store, self.project, run, repeating=True)
            self.assertEqual(repeat.case.text(), 'Nominal')
            self.assertEqual(repeat.expected.toPlainText(), '42')
            self.assertEqual(repeat.observed.toPlainText(), '')
            self.assertEqual(repeat.verdict.currentData(), '')
            self.assertTrue(repeat.case.isEnabled())
            repeat.deleteLater()

    def test_cancelled_file_dialog_keeps_selection_and_preferences(self):
        from PySide6.QtWidgets import QFileDialog
        from sats_testbed.dialogs import ImportDialog
        dialog = ImportDialog(self.window, self.store, self.project, 'model', None)
        settings = self.store.settings.copy()
        with patch.object(QFileDialog, 'getOpenFileName', return_value=('', '')):
            dialog.pick_files()
        self.assertFalse(dialog.paths)
        self.assertEqual(self.store.settings, settings)
        dialog.deleteLater()


if __name__ == '__main__':
    unittest.main()
