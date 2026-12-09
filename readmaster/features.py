"""Read shipping switches once per client process, including in frozen builds."""
import json
import os
from pathlib import Path
import sys


LABELS = {
    'paper-library': '文献库',
    'bilingual-reader': '双语阅读',
    'model-profiles': '模型连接设置',
    'paper-translation': '翻译任务',
    'pdf-export': '译文 PDF 导出',
    'model-diagnostics': '本地模型诊断',
}


def load_switches():
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
    path = Path(os.environ.get('HARNESS_GATE_SNAPSHOT', root / 'config' / 'feature-gates.json'))
    flags = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(flags, dict) or set(flags) != set(LABELS) or any(type(v) is not bool for v in flags.values()):
        raise ValueError('功能开关文件缺少有效配置')
    return flags


SWITCHES = load_switches()


def unavailable(feature):
    return f'{LABELS[feature]}已关闭'


def route_feature(path):
    if path in ('/api/documents', '/api/import', '/api/delete'):
        return 'paper-library'
    if path == '/api/export' or (path.startswith('/api/document/') and '/export/' in path):
        return 'pdf-export'
    if path.startswith('/api/document/') or path == '/api/progress':
        return 'bilingual-reader'
    if path in ('/api/settings', '/api/models', '/api/login', '/api/codex/status') or path.startswith('/api/models/'):
        return 'model-profiles'
    if path in ('/api/start', '/api/pause'):
        return 'paper-translation'
    return None
