#!/usr/bin/env python3
"""Build the lecturer's ZIP from tracked deliverables; no local data or developer tools."""
import argparse
import html
import re
import subprocess
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    'README.md', 'START_HERE.html', '.env.example', 'requirements.txt', 'requirements-dev.txt',
    'docs/AS_BUILT.md', 'docs/API.md', 'docs/DEPLOYMENT.md', 'docs/CLEANUP.md', 'docs/TESTING.md',
    'docs/architecture.svg', 'docs/evidence/aws-tests.json', 'docs/evidence/as-built.json',
    'docs/evidence/aws-dashboard.png', 'docs/evidence/stockroom.crt',
    'stockroom/__init__.py', 'stockroom/api.py', 'stockroom/models.py', 'stockroom/storage.py',
    'stockroom/templates/index.html', 'stockroom/static/app.js', 'stockroom/static/style.css',
    'deploy/lab_deploy.py', 'deploy/lab_bootstrap.sh', 'deploy/instance_configure.py',
    'deploy/aws_validate.py', 'deploy/export_evidence.py', 'deploy/stockroom.service',
    'deploy/nginx.conf', 'deploy/cloudwatch-agent.json', 'tests/test_app.py', 'tests/conftest.py', 'pytest.ini',
}
EXCLUDED = {'.github', 'tools', 'VIDEO_LINK.txt'}
BLOCKED = {'.git', '.venv', 'venv', 'instance', '__pycache__', '.pytest_cache', '.playwright-cli',
           'node_modules', 'output', 'dist', '.aws', '.ssh', '.stockroom-deployment'}
SECRET = re.compile(rb'(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----')


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def build(output=None):
    video = (ROOT / 'VIDEO_LINK.txt').read_text().strip()
    parsed = urlsplit(video)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or re.search(r'[\s<>"\x00-\x1f]', video):
        raise ValueError('VIDEO_LINK.txt must contain one HTTPS video URL without credentials.')
    names = {p for p in git('ls-files', '-z').decode().split('\0') if p}
    missing = REQUIRED - names
    if missing:
        raise ValueError('Required tracked files missing: ' + ', '.join(sorted(missing)))
    files = {}
    for name in sorted(names):
        path = PurePosixPath(name)
        if path.parts[0] in EXCLUDED:
            continue
        if path.is_absolute() or '..' in path.parts or BLOCKED.intersection(path.parts):
            raise ValueError('Excluded local path: ' + name)
        if path.name == '.env' or (path.name.startswith('.env.') and path.name != '.env.example') or path.suffix.lower() in {'.key', '.pem', '.p12', '.pfx', '.db', '.sqlite', '.sqlite3'}:
            raise ValueError('Excluded credential/data file: ' + name)
        source = ROOT / name
        if source.is_symlink() or not source.is_file():
            raise ValueError('Expected a regular file: ' + name)
        data = source.read_bytes()
        if SECRET.search(data):
            raise ValueError('Possible secret in ' + name)
        files[name] = data
    cover = files['START_HERE.html'].decode()
    marker = r'<a id="video-link" href="[^"]*">[^<]*</a>'
    if len(re.findall(marker, cover)) != 1:
        raise ValueError('Expected one video anchor in the cover.')
    files['START_HERE.html'] = re.sub(marker, lambda _: f'<a id="video-link" href="{html.escape(video, quote=True)}">Open the video demonstration</a>', cover).encode()
    files['COMMIT_HISTORY.txt'] = git('log', '--date=iso-strict', '--format=commit %H%nDate: %ad%nSubject: %s%n', 'HEAD')
    target = Path(output).expanduser().resolve() if output else ROOT / 'dist' / '544012_M Bintang H M_CC.zip'
    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = '544012_M Bintang H M_CC/'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(prefix + name, data)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None or not {prefix + n for n in REQUIRED} <= set(archive.namelist()):
            raise ValueError('ZIP integrity/content verification failed.')
    print(f'{target}\n{len(files)} files; {target.stat().st_size} bytes')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output')
    args = parser.parse_args()
    try:
        build(args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Cannot build ZIP: {error}\n')
