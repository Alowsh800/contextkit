#!/usr/bin/env python3
"""Build a compact, local-only inventory for AI coding agents."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

EXCLUDE = {'.git', 'node_modules', '.venv', 'venv', '__pycache__', 'dist', 'build', 'coverage', '.next', '.cache', '.idea', '.pytest_cache'}
TEXT = {'.py', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '.html', '.css', '.scss', '.json', '.toml', '.yaml', '.yml', '.md', '.txt', '.rs', '.go', '.java', '.kt', '.rb', '.php', '.cs', '.c', '.cpp', '.h', '.sh', '.sql', '.vue', '.svelte', '.swift', '.dart'}
MANIFESTS = {'package.json', 'pyproject.toml', 'requirements.txt', 'Cargo.toml', 'go.mod', 'Gemfile', 'composer.json', 'pom.xml', 'pubspec.yaml', 'Dockerfile', 'Makefile', 'AGENTS.md', 'CLAUDE.md'}
SENSITIVE = re.compile(r'(^\.env(?:\.|$)|^id_(rsa|ed25519|ecdsa)(?:\.|$)|credential|secret|\.(pem|key|p12|pfx)$)', re.I)
PATTERNS = {'private-key-marker': re.compile(r'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----'), 'possible-literal-credential': re.compile(r'''(?im)\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*["']?\s*[:=]\s*["']([^"'\r\n]{12,})["']''')}
MAX_SCAN = 256 * 1024


def candidates(root):
    if (root / '.git').exists() and shutil.which('git'):
        result = subprocess.run(['git', '-C', str(root), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], capture_output=True, check=True)
        return 'git', sorted(set(os.fsdecode(p) for p in result.stdout.split(b'\0') if p))
    paths = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE and not (Path(directory) / d).is_symlink())
        paths.extend((Path(directory) / f).relative_to(root).as_posix() for f in files)
    return 'walk', sorted(paths)


def inspect(root, limit=20, scan_secrets=False):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('Expected a project directory.')
    if not 1 <= limit <= 200:
        raise ValueError('Limit must be between 1 and 200.')
    mode, paths = candidates(root)
    files, warnings, manifests = [], [], []
    skipped = Counter()
    for name in paths:
        rel = Path(name)
        if rel.is_absolute() or '..' in rel.parts or any(p in EXCLUDE for p in rel.parts):
            skipped['excluded'] += 1
            continue
        if SENSITIVE.search(rel.name):
            warnings.append({'path': name, 'kind': 'sensitive-filename'})
            skipped['sensitive'] += 1
            continue
        path = root / rel
        try:
            if any((root / Path(*rel.parts[:i])).is_symlink() for i in range(1, len(rel.parts) + 1)) or not path.resolve().is_relative_to(root) or not path.is_file():
                skipped['nonregular'] += 1
                continue
            if rel.suffix.lower() not in TEXT and rel.name not in MANIFESTS:
                skipped['unsupported'] += 1
                continue
            size = path.stat().st_size
            if rel.name in MANIFESTS:
                manifests.append(name)
            if scan_secrets and size <= MAX_SCAN:
                with path.open('rb') as stream:
                    data = stream.read(MAX_SCAN + 1)
                if len(data) <= MAX_SCAN and b'\0' not in data:
                    source = data.decode('utf-8', errors='replace')
                    for kind, pattern in PATTERNS.items():
                        if pattern.search(source):
                            warnings.append({'path': name, 'kind': kind})
                else:
                    skipped['scan-unavailable'] += 1
            elif scan_secrets:
                skipped['scan-size-limit'] += 1
            files.append({'path': name, 'bytes': size, 'rough_tokens': (size + 3) // 4})
        except (OSError, RuntimeError, ValueError):
            skipped['unreadable'] += 1
    files.sort(key=lambda f: (-f['bytes'], f['path']))
    return {'inventory_mode': mode, 'files': len(files), 'rough_tokens': sum(f['rough_tokens'] for f in files), 'extensions': dict(sorted(Counter(Path(f['path']).suffix or '(none)' for f in files).items())), 'manifests': sorted(manifests), 'largest_files': files[:limit], 'warnings': sorted(warnings, key=lambda w: (w['path'], w['kind'])), 'skipped': dict(sorted(skipped.items()))}


def markdown(report):
    # JSON encoding makes filenames with control characters unambiguous.
    lines = ['# Project context inventory', '', f"Candidate files: {report['files']}", f"Rough full-source token estimate: {report['rough_tokens']} (bytes / 4, not model-specific)", '', '## Project signals']
    lines.extend('- ' + json.dumps(p) for p in report['manifests'])
    lines.extend(['', '## Largest context candidates'])
    lines.extend(f"- {json.dumps(f['path'])}: ~{f['rough_tokens']} tokens" for f in report['largest_files'])
    lines.extend(['', '## Local privacy warnings'])
    lines.extend(f"- {w['kind']}: {json.dumps(w['path'])}" for w in report['warnings'])
    lines.extend(['', '## Suggested agent instructions', '- Read relevant files on demand; avoid loading the entire repository.', '- Inspect manifests before changing dependencies.', '- Do not read or transmit credentials; review warning paths locally.', '- Run relevant project tests before claiming completion.', '', 'Inventory only: filenames may themselves contain sensitive information. Review before sharing.'])
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', default='.')
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--scan-secrets', action='store_true', help='Opt in to limited local credential-pattern checks; never print matched values.')
    args = parser.parse_args(argv)
    try:
        report = inspect(args.directory, args.limit, args.scan_secrets)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'ContextKit: {type(exc).__name__}; check the directory and Git installation.', file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2) if args.json else markdown(report), end='\n' if args.json else '')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
