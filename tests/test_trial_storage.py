"""Regression coverage for trial paths, legacy data and interrupted writes."""

import copy
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from sats_testbed.storage import Store, identifier, now


class TrialStorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / 'dados')
        self.project = self.store.create('Missão São José')
        self.run = self.store.save_run(self.project, 'HIL', 'Exploratório', 'real', {})
        self.source = self.root / 'log.txt'
        self.source.write_text('resultado 42\n', encoding='utf-8')

    def import_log(self, filename='obc.txt'):
        return self.store.import_artifact(self.project, kind='log',
                                          sources=[(filename, self.source)], run_id=self.run['id'])

    def snapshot(self):
        directory = self.store.project_dir(self.project)
        return {p.relative_to(directory).as_posix(): p.read_bytes()
                for p in directory.rglob('*') if p.is_file()}

    def legacy_fixture(self):
        self.run.pop('folder')
        directory = self.store.project_dir(self.project)
        capture = self.store.journal(self.project, self.run)
        capture.parent.mkdir(parents=True)
        capture.write_bytes(b'{"seq":1,"role":"obc","kind":"SYS"}\n')
        for kind, filename in (('log', 'obc.txt'), ('log', 'obc.txt'), ('script', 'roteiro.txt')):
            item = {'id': identifier(), 'kind': kind, 'name': filename, 'phase': self.run['phase'],
                    'case': self.run['case'], 'created': now(), 'files': [filename],
                    'sha256': hashlib.sha256(self.source.read_bytes()).hexdigest()}
            if kind == 'log':
                item['run'] = self.run['id']
            original = self.store.original_dir(self.project, item)
            original.mkdir(parents=True)
            shutil.copy2(self.source, original / filename)
            self.project['artifacts'].append(item)
        self.store.save(self.project)
        return directory, capture.read_bytes()

    def test_short_paths_collisions_and_failed_import(self):
        first = self.import_log()
        second = self.import_log('OBC.txt')
        self.assertEqual(first['files'], ['obc.txt'])
        self.assertEqual(second['files'], ['OBC (2).txt'])
        self.assertEqual(first['sha256'], second['sha256'])
        self.assertEqual(first['storagePath'], 'ensaios/HIL/001-Exploratório')
        with patch.object(self.store, 'save', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                self.import_log()
        self.assertEqual((self.store.original_dir(self.project, first) / 'obc.txt').read_bytes(),
                         self.source.read_bytes())
        self.assertFalse((self.store.original_dir(self.project, first) / 'obc (3).txt').exists())
        imported_capture = self.import_log('captura.jsonl')
        self.assertEqual(imported_capture['files'], ['captura-importada.jsonl'])
        self.assertFalse(self.store.journal(self.project, self.run).exists())

    def test_cases_and_packages_keep_readable_names_and_hashes(self):
        run = self.store.save_run(self.project, 'MIL', 'Aquisição: verão? / teste.', 'real', {})
        self.assertEqual(run['folder'], '002-Aquisição_ verão_ _ teste')
        other = self.root / 'other.txt'
        other.write_text('outro dado', encoding='utf-8')
        args = dict(kind='script', sources=[('pasta/um.txt', self.source), ('pasta/dois.txt', other)],
                    name='Procedimento nominal', phase='MIL', case=run['case'])
        first = self.store.import_artifact(self.project, **args)
        second = self.store.import_artifact(self.project, **args)
        self.assertEqual(first['storagePath'], 'ensaios/MIL/roteiros/Procedimento nominal')
        self.assertEqual(second['storagePath'], first['storagePath'] + ' (2)')
        self.assertEqual(first['files'], second['files'])
        self.assertEqual(first['sha256'], second['sha256'])

    def test_legacy_migration_preserves_ids_capture_and_archive(self):
        directory, capture = self.legacy_fixture()
        original = copy.deepcopy(self.project)
        reopened = Store(self.store.root)
        self.assertEqual(reopened.warnings, [])
        project = reopened.projects[self.project['id']]
        self.assertEqual(reopened.journal(project, reopened.run(project)).read_bytes(), capture)
        self.assertEqual([a['id'] for a in original['artifacts']], [a['id'] for a in project['artifacts']])
        self.assertEqual([a['sha256'] for a in original['artifacts']], [a['sha256'] for a in project['artifacts']])
        for item in project['artifacts']:
            path = reopened.original_dir(project, item) / item['files'][0]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item['sha256'])
        self.assertFalse((directory / 'ensaios' / self.run['phase'] / self.run['id']).exists())
        package = self.root / 'Missão.zip'
        reopened.export_project(project, package)
        with ZipFile(package) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn('Missão São José/ensaios/HIL/001-Exploratório/obc.txt', archive.namelist())
            self.assertIn('Missão São José/ensaios/HIL/001-Exploratório/obc (2).txt', archive.namelist())
            self.assertFalse(any('/originais/' in p or self.run['id'] in p for p in archive.namelist()))
        before = (directory / 'projeto.json').read_bytes()
        Store(self.store.root)
        self.assertEqual((directory / 'projeto.json').read_bytes(), before)

    def test_failure_rolls_back_entire_project(self):
        self.legacy_fixture()
        before = self.snapshot()
        with patch.object(self.store, 'save', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                self.store._compact_trial_paths(self.project)
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn('folder', self.run)

    def test_interrupted_migration_is_recovered_on_next_open(self):
        directory, capture = self.legacy_fixture()
        with patch.object(self.store, 'save', side_effect=SystemExit('simulated power loss')):
            with self.assertRaises(SystemExit):
                self.store._compact_trial_paths(self.project)
        self.assertTrue((directory / '.ensaios-migration.json').exists())
        reopened = Store(self.store.root)
        self.assertEqual(reopened.warnings, [])
        project = reopened.projects[self.project['id']]
        self.assertEqual(reopened.journal(project, reopened.run(project)).read_bytes(), capture)
        self.assertFalse((directory / '.ensaios-migration.json').exists())
        self.assertFalse(any(p.name.startswith('.ensaios-') for p in directory.iterdir()))


if __name__ == '__main__':
    unittest.main()
