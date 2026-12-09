"""Standalone, escaped HTML reports with project-relative evidence paths."""

import os
import tempfile
from html import escape
from pathlib import Path

from . import VERSION
from .i18n import tr
from .storage import KINDS, LINEAGE, ROLES, VERDICTS, artifact_label, local_date


def cell(value):
    return escape(str(value or '—')).replace('\n', '<br>')


def document(title, contents, language):
    return f'''<!doctype html>
<html lang="{escape(language)}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{cell(title)}</title><style>
body{{font:15px/1.5 Arial,sans-serif;color:#0e2034;max-width:1100px;margin:32px auto;padding:0 20px}}
h1{{border-bottom:4px solid #006e99;padding-bottom:12px}}h2{{margin-top:28px}}
table{{border-collapse:collapse;width:100%;table-layout:fixed;margin:12px 0 24px}}
th,td{{border:1px solid #ccdbea;padding:10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}}
th{{background:#edf4f9}}tbody tr:nth-child(even){{background:#f5f8fb}}small{{color:#47617b}}
@media print{{body{{margin:0;max-width:none}}tr{{break-inside:avoid}}}}
</style><h1>{cell(title)}</h1>{contents}
<footer><small>SATS Testbed v{VERSION} · Mario Pin - SQG-214 - 2026</small></footer></html>'''


def table(headers, rows):
    heading = ''.join(f'<th>{cell(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{cell(v)}</td>' for v in row) + '</tr>' for row in rows)
    return f'<table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table>'


def trial_report(store, project, run, language):
    info = [
        (tr('Projeto'), project['name']), (tr('ID do projeto'), project['id']),
        (tr('ID do ensaio'), run['id']), (tr('Caso de teste'), run['case']),
        (tr('Fase'), run['phase']), (tr('Fonte da captura'), tr('Simulação da interface' if run['mode'] == 'sim' else 'Portas seriais')),
        (tr('Criado em'), local_date(run['created'])), (tr('Repetido a partir de'), run.get('repeatedFrom', '')),
    ]
    content = table([tr('Campo'), tr('Valor')], info)
    verification = run.get('verification', {})
    content += '<h2>' + cell(tr('Verificação e validação')) + '</h2>'
    content += table([tr('Campo'), tr('Valor')], [
        (tr(caption), tr(VERDICTS.get(verification.get(key, ''), VERDICTS[''])) if key == 'verdict' else verification.get(key, ''))
        for caption, key in (('ID do requisito', 'requirement'), ('Resultado esperado', 'expected'),
                             ('Resultado observado', 'observed'), ('Veredito', 'verdict'))])
    rows = []
    for role, parts in store.revisions_for_run(run).items():
        for kind in LINEAGE:
            item = store.artifact(project, parts.get(kind))
            rows.append((tr(ROLES[role]), tr(KINDS[kind]), artifact_label(item) if item else '—',
                         item.get('sha256', '') if item else '—'))
    content += '<h2>' + cell(tr('Revisões utilizadas')) + '</h2>'
    content += table([tr('Componente'), tr('Artefato'), tr('Arquivo e revisão'), 'SHA-256'], rows)
    capture = store.journal(project, run)
    root = store.project_dir(project)
    evidence = [(tr('Captura'), capture.relative_to(root).as_posix(), tr('Disponível' if capture.is_file() else 'Ausente'))]
    for item in project['artifacts']:
        if item.get('run') == run['id'] and item['kind'] == 'log':
            for name in item['files']:
                path = store.original_dir(project, item) / name
                evidence.append((item['name'], path.relative_to(root).as_posix(), tr('Disponível' if path.is_file() else 'Ausente')))
    content += '<h2>' + cell(tr('Evidências')) + '</h2>'
    content += table([tr('Arquivo'), tr('Pasta no projeto'), tr('Estado')], evidence)
    content += '<p>' + cell(tr('Os hashes são os registrados na importação. Use Verificar integridade para conferir o conteúdo atual.')) + '</p>'
    return document(tr('Relatório de ensaio'), content, language)


def integrity_report(results, language):
    return document(tr('Verificar integridade'), table(
        [tr('Arquivo'), tr('Estado'), tr('Hash registrado'), tr('Hash medido'), tr('Detalhes')],
        [(r['name'], tr(r['status']), r['baseline'], r['measured'], '\n'.join(r['files'])) for r in results]), language)


def save_report(target, html):
    target = Path(target)
    fd, name = tempfile.mkstemp(dir=target.parent, prefix='.relatorio-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(html)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)
