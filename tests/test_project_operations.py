"""Project interchange, traceability and recoverable destructive operations."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from sats_testbed.i18n import set_language
from sats_testbed.reports import save_report, trial_report
from sats_testbed.storage import DEMO, Store, read_json


class ProjectOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root / 'dados')
        self.project = self.store.create('Missão São José')
        self.source = self.root / 'a.txt'
        self.source.write_text('conteúdo 42\n', encoding='utf-8')
        set_language('pt-BR')

    def add(self, kind='guide', **kw):
        return self.store.import_artifact(self.project, kind=kind, sources=[('a.txt', self.source)], **kw)

    def trial(self, case='Nominal'):
        return self.store.save_run(self.project, 'HIL', case, 'real', {}, verification={
            'requirement':'REQ-01','expected':'Receber 42','observed':'Recebeu 42','verdict':'pass'})

    def snapshot(self):
        directory = self.store.project_dir(self.project)
        return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob('*') if p.is_file()}

    def test_empty_projects_reopen_import_materials_and_last_trial_deletion(self):
        self.assertEqual(self.project['runs'], [])
        self.assertIsNone(self.store.run(self.project))
        self.add()
        self.add('script', phase='MIL', case='Nominal')
        reopened = Store(self.store.root)
        self.assertFalse(reopened.warnings)
        self.assertEqual(len(reopened.projects[self.project['id']]['artifacts']), 2)
        run = self.trial()
        self.store.delete_run(self.project, run)
        self.assertEqual(self.project['runs'], [])
        self.assertIsNone(self.project['activeRun'])
        self.assertEqual(len(self.project['artifacts']), 2)
        self.assertEqual(Store(self.store.root).warnings, [])

    def test_names_preserve_ids_content_paths_and_hashes(self):
        item = self.add(name='Apelido')
        before = self.store.original_dir(self.project, item)
        self.store.rename_artifact(self.project, item, 'Novo nome')
        expected = copy.deepcopy(item)
        self.store.rename_artifact(self.project, item, '')
        self.assertEqual(item['name'], 'a.txt')
        for key in ('id','sha256','files'):
            self.assertEqual(item[key], expected[key])
        self.assertEqual(self.store.original_dir(self.project, item), before)
        with patch.object(self.store, 'save', side_effect=OSError('disco')):
            with self.assertRaises(OSError):
                self.store.rename_artifact(self.project, item, 'Erro')
        self.assertEqual(item['name'], 'a.txt')

    def test_deletion_blocks_source_and_trial_dependencies(self):
        model = self.store.import_artifact(self.project, kind='model',
              sources=[('sats.xml', DEMO/'SATS_v1.0.xml')], revision='v1')
        chart = self.store.import_artifact(self.project, kind='create',
              sources=[('OBC.scm', DEMO/'OBC_Export.scm')], revision='v1', role='obc', related=model['id'])
        self.assertIn('OBC.scm', self.store.artifact_dependencies(self.project, model)[0])
        with self.assertRaises(ValueError):
            self.store.delete_artifact(self.project, model)
        run = self.store.save_run(self.project, 'MIL', 'Modelo', 'real', {'obc': {'model': model['id']}})
        self.store.delete_artifact(self.project, chart)
        self.assertTrue(self.store.artifact_dependencies(self.project, model))
        self.store.delete_run(self.project, run)
        self.store.delete_artifact(self.project, model)
        self.assertFalse(self.project['artifacts'])

    def test_delete_one_log_keeps_siblings_and_capture(self):
        run = self.trial()
        first = self.add('log', run_id=run['id'])
        second = self.add('log', run_id=run['id'])
        capture = self.store.journal(self.project, run)
        capture.write_text('{"seq":1}\n')
        self.store.delete_artifact(self.project, first)
        self.assertTrue((self.store.original_dir(self.project, second)/second['files'][0]).is_file())
        self.assertEqual(capture.read_text(), '{"seq":1}\n')
        self.assertFalse((self.store.original_dir(self.project, first)/first['files'][0]).exists())

    def test_delete_trial_keeps_other_trial_and_shared_artifacts(self):
        first = self.trial('Primeiro')
        self.add('log', run_id=first['id'])
        self.add('script', phase='HIL', case='Primeiro')
        second = self.trial('Segundo')
        log = self.add('log', run_id=second['id'])
        self.store.delete_run(self.project, first)
        self.assertEqual([r['id'] for r in self.project['runs']], [second['id']])
        self.assertEqual(len(self.project['artifacts']), 2)
        self.assertTrue((self.store.original_dir(self.project, log)/log['files'][0]).is_file())

    def test_failed_delete_rolls_back_index_and_content(self):
        run = self.trial()
        self.add('log', run_id=run['id'])
        before = self.snapshot()
        with patch.object(self.store, 'save', side_effect=OSError('disco')):
            with self.assertRaises(OSError):
                self.store.delete_run(self.project, run)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.project['runs'][0]['id'], run['id'])

    def test_interrupted_delete_recovers_on_reopen(self):
        run = self.trial()
        self.add('log', run_id=run['id'])
        before = self.snapshot()
        with patch.object(self.store, 'save', side_effect=SystemExit('interrupção')):
            with self.assertRaises(SystemExit):
                self.store.delete_run(self.project, run)
        reopened = Store(self.store.root)
        self.assertFalse(reopened.warnings)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(reopened.projects[self.project['id']]['runs']), 1)

    def test_rename_project_sanitizes_collisions_and_rolls_back(self):
        self.trial()
        self.add()
        self.store.create('_CON')
        old_id = self.project['id']
        self.store.rename_project(self.project, 'CON')
        self.assertEqual(self.store.project_dir(self.project).name, '_CON (2)')
        before = self.snapshot()
        previous_dir = self.store.project_dir(self.project)
        with patch.object(self.store, 'save', side_effect=OSError('disco')):
            with self.assertRaises(OSError):
                self.store.rename_project(self.project, 'Erro')
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.store.project_dir(self.project), previous_dir)
        reopened = Store(self.store.root)
        self.assertFalse(reopened.warnings)
        self.assertEqual(reopened.projects[old_id]['name'], 'CON')
        self.store.rename_project(self.project, 'Maiúscula')
        self.store.rename_project(self.project, 'maiúscula')
        self.assertEqual(self.store.project_dir(self.project).name, 'maiúscula')

    def test_integrity_single_multi_modified_missing_and_unreadable(self):
        one = self.add()
        multi = self.store.import_artifact(self.project, kind='guide', sources=[('a.txt',self.source),('sub/b.txt',self.source)])
        self.assertEqual(self.store.integrity(self.project, one)['status'], 'Íntegro')
        baseline = multi['sha256']
        result = self.store.integrity(self.project, multi)
        self.assertEqual(result['status'], 'Íntegro')
        path = self.store.original_dir(self.project, multi)/'sub/b.txt'
        path.write_text('alterado')
        self.assertEqual(self.store.integrity(self.project, multi)['status'], 'Alterado')
        path.unlink()
        self.assertEqual(self.store.integrity(self.project, multi)['files'], ['sub/b.txt'])
        self.assertEqual(multi['sha256'], baseline)
        path.mkdir()
        self.assertEqual(self.store.integrity(self.project, multi)['status'], 'Falha na leitura')

    def test_repeat_fresh_identity_results_and_folder_after_deletion(self):
        original = self.trial()
        other = self.trial('Outro')
        self.store.delete_run(self.project, original)
        original = self.store.run(self.project, other['id'])
        repeated = self.store.save_run(self.project, original['phase'], original['case'], original['mode'],
                  copy.deepcopy(original['revisions']), verification=original['verification'], repeated_from=original['id'])
        self.assertNotEqual(repeated['id'], original['id'])
        self.assertNotEqual(repeated['folder'], original['folder'])
        self.assertEqual(repeated['repeatedFrom'], original['id'])
        self.assertEqual(repeated['verification'], {'requirement':'REQ-01','expected':'Receber 42','observed':'','verdict':''})
        self.assertFalse(self.store.journal(self.project, repeated).exists())

    def test_zip_round_trip_independent_copy_and_hashes(self):
        run = self.trial()
        self.add('log', run_id=run['id'])
        self.add('script', phase='HIL', case=run['case'])
        self.store.import_artifact(self.project, kind='guide', sources=[('.projeto.txt', self.source)])
        capture = self.store.journal(self.project, run)
        capture.write_text(json.dumps({'seq':1,'role':'obc','kind':'SYS','time':run['created']}) + '\n')
        archive = self.root/'Projeto.zip'
        self.store.export_project(self.project, archive)
        restored = self.store.import_project(archive)
        self.assertNotEqual(restored['id'], self.project['id'])
        self.assertEqual(restored['runs'], self.project['runs'])
        self.assertEqual(restored['artifacts'], self.project['artifacts'])
        self.assertEqual(self.store.project_dir(restored).name, 'Missão São José (2)')
        self.assertEqual(self.store.journal(restored, self.store.run(restored)).read_bytes(), capture.read_bytes())
        self.assertEqual(Store(self.store.root).warnings, [])

    def test_empty_zip_round_trip(self):
        archive = self.root/'vazio.zip'
        self.store.export_project(self.project, archive)
        restored = self.store.import_project(archive)
        self.assertFalse(restored['runs'])
        self.assertIsNone(self.store.run(restored))

    def test_legacy_zip_migrates_without_changing_hash(self):
        run = self.trial()
        run.pop('folder')
        item = {'id':'1234567890abcdef','kind':'script','name':'Antigo','phase':'MIL','case':'Teste',
                'created':run['created'],'files':['old.txt'],'sha256':hashlib.sha256(b'old').hexdigest()}
        directory = self.store.original_dir(self.project, item)
        directory.mkdir(parents=True)
        (directory/'old.txt').write_bytes(b'old')
        self.project['artifacts'].append(item)
        self.store.save(self.project)
        archive = self.root/'antigo.zip'
        self.store.export_project(self.project, archive)
        restored = self.store.import_project(archive)
        artifact = restored['artifacts'][0]
        self.assertEqual(artifact['storagePath'], 'ensaios/MIL/roteiros')
        self.assertEqual(self.store.integrity(restored, artifact)['status'], 'Íntegro')
        self.assertIn('folder', restored['runs'][0])

    def test_reject_bad_archives_without_creating_project(self):
        item = self.add()
        archive = self.root/'bom.zip'
        self.store.export_project(self.project, archive)
        with ZipFile(archive) as z:
            content = {i.filename: z.read(i.filename) for i in z.infolist() if not i.is_dir()}
        index = next(n for n in content if n.endswith('/projeto.json'))
        source = next(n for n in content if n.endswith('/a.txt'))
        symlink = ZipInfo('Missão São José/link')
        symlink.external_attr = (0o120777 << 16)
        variants = [
            {**content, '../escape.txt':b'no'},
            {**content, 'C:/escape.txt':b'no'},
            {k:v for k,v in content.items() if k != source},
            {**content, source:b'changed'},
            {**content, index:b'{"id":"invalid"}'},
        ]
        before = self.snapshot()
        for number, entries in enumerate(variants):
            bad = self.root/f'bad{number}.zip'
            with ZipFile(bad,'w') as z:
                for name,value in entries.items():
                    z.writestr(name,value)
            with self.assertRaises((ValueError,KeyError)):
                self.store.import_project(bad)
        with ZipFile(self.root/'link.zip','w') as z:
            for name,value in content.items():
                z.writestr(name,value)
            z.writestr(symlink,b'/tmp')
        with self.assertRaises(ValueError):
            self.store.import_project(self.root/'link.zip')
        self.assertEqual(len(self.store.projects), 1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(list((self.store.root/'projetos').iterdir())), 1)
        self.assertEqual(item['name'], 'a.txt')

    def test_report_bilingual_escaped_and_complete(self):
        run = self.trial('<script> & nominal')
        self.project['name'] = 'Missão <b>'
        run['verification']['observed'] = 'Linha 1\nLinha 2'
        run['revisions'] = {'obc': {}}
        text = trial_report(self.store, self.project, run, 'pt-BR')
        self.assertIn('&lt;script&gt;', text)
        self.assertNotIn('<script>', text)
        self.assertIn('Linha 1<br>Linha 2', text)
        self.assertIn('Aprovado', text)
        self.assertIn('captura.jsonl', text)
        set_language('en-GB')
        english = trial_report(self.store, self.project, run, 'en-GB')
        self.assertIn('Test run report', english)
        self.assertIn('Pass', english)
        self.assertNotIn('Resultado observado', english)
        target = self.root/'report.html'
        save_report(target, english)
        self.assertEqual(target.read_text(), english)
        set_language('pt-BR')

    def test_folder_preferences_persist_and_missing_directory_falls_back(self):
        directory = self.root/'Espaços e acentos'
        directory.mkdir()
        self.store.remember_folder('import:model',directory)
        self.assertEqual(Store(self.store.root).folder_preference('import:model'), str(directory))
        directory.rmdir()
        self.assertEqual(self.store.folder_preference('import:model'), str(Path.home()))
        self.assertEqual(read_json(self.store.root/'preferencias.json')['folders']['import:model'], str(directory))


if __name__ == '__main__':
    unittest.main()
