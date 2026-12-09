"""Exercise one shipping capability in an isolated library using a synthetic paper."""
from contextlib import contextmanager
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from readmaster import server
from readmaster.babeldoc_replay import ApprovedReplay

SOURCE = 'Reading two versions of a paper helps students compare the results.'
TRANSLATION = '对照阅读论文的两种版本，有助于学生比较研究结果。'


def pdf_bytes(line):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 220), line)
        return pdf.tobytes()


@contextmanager
def library(folder):
    server.DATA = folder
    server.atomic_json(folder / 'settings.json', {'provider': 'codex'})
    http = server.create_server()
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{http.server_port}'
    finally:
        http.shutdown()
        http.server_close()
        thread.join()
        logging.shutdown()


def request(base, path, data=None):
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode()
    req = Request(base + path, data, {'X-ReadMaster': '1'})
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        value = response.read()
        if response.headers.get_content_type() == 'application/json':
            value = json.loads(value)
        return response.status, value


def denied(response, label):
    status, body = response
    assert (status, body) == (503, {'error': label + '已关闭'}), response
    return body['error']


def import_paper(base, data):
    return request(base, '/api/import?name=Reading-study.pdf', data)


def paper_library(base, evidence):
    pdf = pdf_bytes(SOURCE)
    ident = hashlib.sha256(pdf).hexdigest()[:24]
    status, body = import_paper(base, pdf)
    if status == 503:
        result = denied((status, body), '文献库')
        denied(request(base, '/api/documents'), '文献库')
        assert not (server.DATA / 'documents' / ident).exists()
        return [('导入合成 PDF 并查看文献库', 'HTTP 503；未创建文献目录')], result
    assert (status, body) == (200, {'id': ident, 'cached': False})
    assert request(base, '/api/import?name=renamed.pdf', pdf) == (200, {'id': ident, 'cached': True})
    status, listing = request(base, '/api/documents')
    assert status == 200 and [row['id'] for row in listing] == [ident]
    assert (server.DATA / 'documents' / ident / 'original.pdf').read_bytes() == pdf
    return [('导入 Reading-study.pdf', 'HTTP 200；原 PDF 字节一致'),
            ('改名再次导入后查看文献库', f"cached=true；列表有 {len(listing)} 篇")], 'PDF 已保存，重复导入复用文献'


def synthetic_doc(base):
    status, result = import_paper(base, pdf_bytes(SOURCE))
    assert status == 200, result
    return server.DOCS[result['id']]


def bilingual_reader(base, evidence):
    from PIL import Image
    doc = synthetic_doc(base)
    for block in doc['blocks']:
        block['translations'] = {sentence['id']: TRANSLATION for sentence in block['sentences']}
        block['status'] = 'accepted'
    server.save(doc)
    subprocess.run(['node', ROOT / 'tests/feature-reader.cjs', base, str(evidence), SOURCE, TRANSLATION],
                   cwd=ROOT, check=True, timeout=90)
    observed = json.loads((evidence / 'reader.json').read_text(encoding='utf-8'))
    if observed['state'] == 'off':
        return [('从文献库打开 Reading-study.pdf', observed['message'])], observed['message']
    frames = []
    for name in ('library', 'translated', 'original', 'restored'):
        with Image.open(evidence / (name + '.png')) as screen:
            frames.append(screen.convert('RGB'))
    frames[0].save(evidence / 'recording.gif', save_all=True, append_images=frames[1:], duration=1500, loop=0)
    return [('从文献库打开论文', observed['translated']), ('点击译文', observed['source']),
            ('再次点击原句', observed['restored'])], '已在阅读页切换译文和原句'


def model_profiles(base, evidence):
    before = server.MODELS.path.read_bytes()
    status, body = request(base, '/api/models/save', {'id': 'codex', 'provider': 'codex',
                           'name': 'Reading Lab', 'model': 'demo', 'max_revisions': 3})
    if status == 503:
        result = denied((status, body), '模型连接设置')
        denied(request(base, '/api/models'), '模型连接设置')
        assert server.MODELS.path.read_bytes() == before
        return [('保存 Reading Lab 连接', 'HTTP 503；原有配置文件内容相同')], result
    assert status == 200 and body['id'] == 'codex', body
    status, models = request(base, '/api/models')
    profile = next(p for p in models['profiles'] if p['id'] == 'codex')
    assert status == 200 and (profile['name'], profile['max_revisions']) == ('Reading Lab', 3), profile
    return [('保存并重新打开模型连接', f"HTTP {status}；{profile['name']}，修订上限 3")], '模型连接设置已保存并可读回'


def paper_translation(base, evidence):
    doc = synthetic_doc(base)
    ident = doc['id']
    # Isolate the external model call while exercising the production task scheduler.
    started = threading.Event()
    with patch.object(server, 'process_document', side_effect=lambda *args: started.set()):
        response = request(base, '/api/start', {'id': ident, 'start_page': 1, 'end_page': 1})
        if response[0] == 503:
            result = denied(response, '翻译任务')
            assert not started.is_set() and doc['state'] == 'ready' and ident not in server.ACTIVE_TASKS
            return [('提交第 1 页翻译任务', 'HTTP 503；文献保持 ready，无排队任务')], result
        assert response == (200, {'ok': True}) and started.wait(5)
        assert doc['state'] == 'processing' and ident in server.ACTIVE_TASKS
        status, body = request(base, '/api/pause', {'id': ident})
        assert status == 200 and body['ok'] and server.STOPS[ident].is_set()
    return [('开始处理第 1 页', 'HTTP 200；文献状态 processing'), ('暂停翻译', body['message'])], '单页任务已启动并收到暂停请求'


def pdf_export(base, evidence):
    doc = synthetic_doc(base)
    ident = doc['id']
    route = '/api/document/' + ident + '/export/mono'
    response = request(base, '/api/export', {'id': ident})
    with patch('readmaster.babeldoc_runtime.available', return_value=True):
        status, listing = request(base, '/api/document/' + ident)
        assert status == 200
    if response[0] == 503:
        result = denied(response, '译文 PDF 导出')
        denied(request(base, route), '译文 PDF 导出')
        denied(request(base, route.replace('/mono', '/dual')), '译文 PDF 导出')
        assert 'pdf_export' not in doc and listing['pdf_export_available'] is False
        return [('请求生成和下载译文 PDF', '两个入口都返回 HTTP 503；没有启动导出')], result
    assert response == (400, {'error': '请先完成正文翻译和验收，再导出最终 PDF'}), response
    assert listing['pdf_export_available'] is True
    for block in doc['blocks']:
        block['status'] = 'accepted'
        block['translations'] = {s['id']: TRANSLATION for s in block['sentences']}
    folder = server.DATA / 'documents' / ident / 'exports'
    folder.mkdir()
    doc['pdf_export'] = {'state': 'ready', 'translation_version': ApprovedReplay(doc).version,
                         'paths': {}}
    for kind in ('mono', 'dual'):
        artifact = folder / f'{kind}.pdf'
        marker = f'Synthetic approved {kind} export.'
        artifact.write_bytes(pdf_bytes(marker))
        doc['pdf_export']['paths'][f'{kind}_pdf_path'] = str(artifact)
        status, data = request(base, f'/api/document/{ident}/export/{kind}')
        assert status == 200 and data == artifact.read_bytes()
        with pymupdf.open(stream=data, filetype='pdf') as pdf:
            assert marker in pdf[0].get_text()
    return [('对未验收论文请求生成 PDF', response[1]['error']),
            ('分别下载已有的合成单语与双语导出', '两次 HTTP 200；各自对应的 PDF 字节和页面内容一致')], '导出检查和已生成 PDF 下载通过'


def model_diagnostics(folder):
    report = folder / 'diagnostic.json'
    result = subprocess.run([sys.executable, ROOT / 'launcher.py', '--check-models', report], cwd=ROOT, timeout=30)
    info = json.loads(report.read_text(encoding='utf-8'))
    if info.get('error') == '本地模型诊断已关闭':
        assert result.returncode == 1 and info == {'passed': False, 'error': '本地模型诊断已关闭'}
        return [('运行 --check-models', info['error'])], info['error']
    assert info['scope'].startswith('routing') and result.returncode == int(not info['passed'])
    if info['passed']:
        assert set(info['models']) == {'kiwi', 'xcomet'}
    else:
        assert info['error']
    return [('运行 --check-models 并打开 JSON 报告', f"模式 {info['mode']}；资源检查 passed={info['passed']}")], '已生成模型路由诊断报告'


def main():
    feature = sys.argv[1]
    evidence = Path(os.environ['HARNESS_EVIDENCE_DIR'])
    actions = {'paper-library': paper_library, 'bilingual-reader': bilingual_reader,
               'model-profiles': model_profiles, 'paper-translation': paper_translation, 'pdf-export': pdf_export}
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        if feature == 'model-diagnostics':
            trace, line = model_diagnostics(folder)
        else:
            with library(folder) as base:
                trace, line = actions[feature](base, evidence)
    evidence.joinpath('trace.json').write_text(json.dumps([{'action': a, 'result': r} for a, r in trace],
                                                ensure_ascii=False, indent=2), encoding='utf-8')
    print(line)


if __name__ == '__main__':
    main()
