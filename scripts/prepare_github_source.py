"""Export an allowlisted source snapshot without Git history or local runtime data."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = {'readmaster', 'web', 'scripts', 'tests', 'prompts', 'licenses', 'installer'}
SOURCE_EXTENSIONS = {'.py', '.js', '.cjs', '.html', '.css', '.md', '.txt', '.json', '.cs', '.iss', '.manifest'}
PRIVATE_NOTES = {'版本备份.md', '产品概述.md', 'PRODUCT.md', '竞品调研与产品评估.md',
                 '实现方案.md', 'Codex多智能体技术路线.md', '翻译流程决策.md',
                 '优化待办.md', 'DESIGN.md', 'GITHUB发布评估.md'}
PUBLIC_PROJECT_FILES = {
    '.github/workflows/harnessess.yml',
    'config/feature-gates.json',
    'package.json',
    'package-lock.json',
    'docs/ACCEPTANCE.md',
    'docs/FEATURES.md',
    'docs/RELEASES.md',
    'docs/evidence/features/.gitattributes',
    'docs/references/matt-pocock/.gitattributes',
    'docs/references/matt-pocock/LICENSE.txt',
    'docs/references/matt-pocock/grill-me.md',
    'docs/references/matt-pocock/grilling.md',
    'docs/README.md',
    'docs/product-specs/new-user-onboarding.md',
    'docs/verification.md',
    'tools/harness-suite.json',
    'tools/verify_behavior.py',
    'tools/.gitattributes',
    'tools/check_delivery.py',
    'tools/check_harness.py',
    'tools/closing-issues.graphql',
    'tools/current-release.json',
    'tools/docs-review-LICENSE.txt',
    'tools/feature-audit.json',
    'tools/feature-catalog.json',
    'tools/feature_evidence.py',
    'tools/feature_registry.py',
    'tools/release_features.py',
    'tools/scan_docs.py',
    'tools/workflow-gates.json',
}
PATTERNS = {
    'credential token': re.compile(r'(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|hf_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{30,}|eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,})'),
    'private key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'personal home path': re.compile(r'[A-Za-z]:[/\\]+Users[/\\]+[^/\\\s\'"<>]+' + '|/' + r'(?:Users|home)/[^/\s\'"<>]+'),
}


def allowed(path):
    parts = path.parts
    if path.as_posix() in PUBLIC_PROJECT_FILES:
        return True
    if any(part.startswith('.') for part in parts):
        return str(path) == '.gitignore'
    if any(part in {'__pycache__', 'paper_sets', 'node_modules'} for part in parts):
        return False
    if len(parts) == 1:
        return path.name in {'LICENSE', 'launcher.py'} or (
            path.suffix in {'.md', '.txt'} and path.name not in PRIVATE_NOTES)
    return (parts[0] in SOURCE_DIRS and path.suffix in SOURCE_EXTENSIONS
            or parts[:2] == ('assets', 'readme') and path.suffix == '.svg'
            or path.as_posix() in {'assets/ReadMaster.ico', 'tools/codex/codex-package.json'})


def confirmed_evidence():
    sys.path.insert(0, str(ROOT / 'tools'))
    from feature_registry import inspect_features
    report, _, _, _ = inspect_features(ROOT)
    if report['status'] != 'checked':
        raise ValueError(f"Cannot export unverified feature inventory: {report['errors']}")
    files = set()
    for review in report['evidence_reviews']:
        artifacts = [Path(name) for name in review['artifacts']]
        files.update(artifacts)
        files.add(artifacts[0].parent / 'record.json')
    return files


def main():
    candidates = subprocess.check_output(
        ['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=ROOT
    ).decode('utf-8').split('\0')
    evidence = confirmed_evidence()
    files = sorted(evidence | {Path(name) for name in candidates if name and allowed(Path(name)) and (ROOT / name).exists()})
    missing = PUBLIC_PROJECT_FILES - {path.as_posix() for path in files}
    if missing:
        raise RuntimeError(f"Public source is incomplete: {', '.join(sorted(missing))}")
    contents = {}
    for relative in files:
        source = ROOT / relative
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise RuntimeError(f'Unsafe source path: {relative}')
        data = source.read_bytes()
        if len(data) > 100 * 1024 * 1024:
            raise RuntimeError(f'File exceeds GitHub regular Git limit: {relative}')
        binary_media = relative in evidence and relative.suffix in {'.png', '.jpg', '.gif', '.webm', '.mp4'}
        if relative.suffix != '.ico' and not binary_media:
            text = data.decode('utf-8-sig')
            for label, pattern in PATTERNS.items():
                if pattern.search(text):
                    # Never include the matched secret in diagnostics.
                    raise RuntimeError(f'{label} detected in {relative}')
        contents[relative] = data
    destination = ROOT / 'output' / ('github-source-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    destination.mkdir(parents=True, exist_ok=False)
    for relative, data in contents.items():
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    archive = destination.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zipped:
        for relative in contents:
            zipped.write(destination / relative, 'ReadMaster/' + relative.as_posix())
    report = {'source_folder': str(destination.relative_to(ROOT)),
              'archive': str(archive.relative_to(ROOT)), 'files': len(contents),
              'source_bytes': sum(len(data) for data in contents.values()),
              'largest_file': max(({'path': path.as_posix(), 'bytes': len(data)}
                                   for path, data in contents.items()), key=lambda item: item['bytes']),
              'archive_bytes': archive.stat().st_size,
              'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'includes_git_history': False, 'pattern_scan': 'passed',
              'excluded': ['local credentials and sessions', 'runtime data and papers',
                           'models and environments', 'builds and backups', 'local backup notes']}
    destination.with_suffix('.audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
