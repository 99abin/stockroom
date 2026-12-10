#!/usr/bin/env python3
"""Build a reviewed repository ZIP, including evidence and portable Git history.

Only VIDEO_LINK.txt needs editing. Uses Python's standard library and Git.
"""
import argparse
import hashlib
import html
import json
import re
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = 'PASTE_PUBLIC_VIDEO_LINK_HERE'
REQUIRED = {
    'README.md', 'SUBMISSION.md', 'START_HERE.html', 'VIDEO_LINK.txt', '.env.example',
    'requirements.txt', 'requirements-dev.txt', 'docs/AS_BUILT.md', 'docs/API.md',
    'docs/AUTOMATED_DEPLOYMENT.md', 'docs/DEPLOYMENT.md', 'docs/CLEANUP.md',
    'docs/TESTING.md', 'docs/AWS_RESULTS.md', 'docs/VALIDATION.md', 'docs/DEMO.md',
    'docs/architecture.svg', 'docs/evidence/aws-tests.json', 'docs/evidence/as-built.json',
    'docs/evidence/aws-dashboard.png', 'docs/evidence/stockroom.crt',
    'stockroom/__init__.py', 'stockroom/api.py', 'stockroom/models.py',
    'stockroom/templates/index.html', 'stockroom/static/app.js', 'stockroom/static/style.css',
    'deploy/lab_deploy.py', 'deploy/lab_bootstrap.sh', 'deploy/instance_configure.py',
    'deploy/aws_validate.py', 'deploy/export_evidence.py', 'deploy/stockroom.service',
    'deploy/nginx.conf', 'deploy/cloudwatch-agent.json', 'tests/test_app.py',
}
SECRET = re.compile(rb'(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')
BLOCKED_DIRS = {'.git', '.venv', 'venv', 'instance', '__pycache__', '.pytest_cache',
                '.playwright-cli', 'node_modules', 'output', 'dist', '.aws', '.ssh', '.stockroom-deployment'}


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def build(output=None, allow_placeholder=False):
    video = (ROOT / 'VIDEO_LINK.txt').read_text().strip()
    preview = video == PLACEHOLDER
    if preview and not allow_placeholder:
        raise ValueError('Paste the public video URL into VIDEO_LINK.txt first. Use --allow-placeholder only for a preview.')
    if not preview:
        parts = urlsplit(video)
        if len(video.splitlines()) != 1 or parts.scheme != 'https' or not parts.hostname or parts.username or parts.password or re.search(r'[\s<>"\x00-\x1f]', video):
            raise ValueError('VIDEO_LINK.txt must contain exactly one public HTTPS video URL, without login credentials.')
    tracked = {p for p in git('ls-files', '-z').decode().split('\0') if p}
    missing = REQUIRED - tracked
    if missing:
        raise ValueError('Required files must be present and tracked: ' + ', '.join(sorted(missing)))
    payloads = {}
    for name in sorted(tracked):
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or BLOCKED_DIRS.intersection(path.parts):
            raise ValueError('Refusing excluded path: ' + name)
        if path.name == '.env' or (path.name.startswith('.env.') and path.name != '.env.example') or path.suffix.lower() in {'.key', '.pem', '.p12', '.pfx', '.db', '.sqlite', '.sqlite3'}:
            raise ValueError('Refusing credential/local-data file: ' + name)
        source = ROOT / name
        if source.is_symlink() or not source.is_file():
            raise ValueError('Tracked path must be a regular file: ' + name)
        data = source.read_bytes()
        if SECRET.search(data):
            raise ValueError('Possible credential/private key in: ' + name)
        payloads[name] = data
    report = json.loads(payloads['docs/evidence/aws-tests.json'])
    if len(report.get('results', [])) != 32 or not all(r.get('passed') is True for r in report['results']):
        raise ValueError('The expected reviewed 32-check AWS report is missing or contains a failure.')
    if not preview:
        cover = payloads['START_HERE.html'].decode()
        marker = r'<a id="video-link" href="[^"]*">[^<]*</a>'
        if len(re.findall(marker, cover)) != 1:
            raise ValueError('Submission cover video marker is missing.')
        cover = re.sub(marker, lambda _: f'<a id="video-link" href="{html.escape(video, quote=True)}">Open the video demonstration</a>', cover)
        payloads['START_HERE.html'] = cover.encode()
        submission = payloads['SUBMISSION.md'].decode()
        submission = re.sub(r'^\*\*Video:\*\* .*$', lambda _: '**Video:** [Open the demonstration](<' + video + '>)', submission, count=1, flags=re.MULTILINE)
        payloads['SUBMISSION.md'] = submission.encode()
    commit = git('rev-parse', 'HEAD').decode().strip()
    status = git('status', '--short', '--untracked-files=no').decode().strip()
    payloads['COMMIT_HISTORY.txt'] = git('log', '--date=iso-strict', '--format=commit %H%nDate: %ad%nSubject: %s%n', 'HEAD')
    target = Path(output).expanduser().resolve() if output else ROOT / 'dist' / ('Stockroom_CC_PREVIEW.zip' if preview else 'Stockroom_CC.zip')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='stockroom-submission-') as temp:
        bundle = Path(temp) / 'repository-history.bundle'
        subprocess.run(['git', '-C', str(ROOT), 'bundle', 'create', str(bundle), 'HEAD', '--branches', '--tags'], check=True, capture_output=True)
        subprocess.run(['git', '-C', str(ROOT), 'bundle', 'verify', str(bundle)], check=True, capture_output=True)
        payloads['repository-history.bundle'] = bundle.read_bytes()
    payloads['PACKAGE_MANIFEST.json'] = json.dumps({
        'project': 'Stockroom', 'repository_url': 'https://github.com/99abin/stockroom',
        'video_url': None if preview else video, 'preview': preview,
        'packaged_at_utc': datetime.now(timezone.utc).isoformat(), 'history_head': commit,
        'tracked_working_tree_changes': status or None,
        'note': 'History reflects committed files; archive source reflects tracked working-tree content. No live AWS availability or video access check is implied.',
        'files': {n: hashlib.sha256(data).hexdigest() for n, data in sorted(payloads.items())},
    }, indent=2).encode()
    prefix = 'Stockroom_CC/'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payloads.items()):
            archive.writestr(prefix + name, data)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError('Archive integrity check failed.')
        assert {prefix + n for n in REQUIRED} <= set(archive.namelist())
        for name, digest in json.loads(archive.read(prefix + 'PACKAGE_MANIFEST.json'))['files'].items():
            assert hashlib.sha256(archive.read(prefix + name)).hexdigest() == digest
    print(('PREVIEW — video link is still missing. ' if preview else 'Submission ZIP created. ') + str(target))
    print(f'{len(payloads)} files; source, evidence, offline cover/diagram, commit log and verified Git history bundle included.')
    print('Final filename must use your actual NIU_NamaLengkap_CC.zip. Verify the public video and repository links before submitting.')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', help='Destination ZIP path; defaults to dist/Stockroom_CC.zip')
    parser.add_argument('--allow-placeholder', action='store_true', help='Build a clearly named preview before the video URL is available')
    args = parser.parse_args()
    try:
        build(args.output, args.allow_placeholder)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Cannot build submission: {error}\n')
