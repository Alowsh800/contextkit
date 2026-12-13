#!/usr/bin/env python3
"""Build a compact, local-only inventory for AI coding agents."""
import argparse
from collections import Counter
from fnmatch import fnmatchcase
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
__version__ = '0.1.0'
MAX_SCAN = 256 * 1024
MAX_TOKENIZE = 1024 * 1024


def candidates(root):
    if (root / '.git').exists() and shutil.which('git'):
        result = subprocess.run(['git', '-C', str(root), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], capture_output=True, check=True)
        return 'git', sorted(set(os.fsdecode(p) for p in result.stdout.split(b'\0') if p))
    paths = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE and not (Path(directory) / d).is_symlink())
        paths.extend((Path(directory) / f).relative_to(root).as_posix() for f in files)
    return 'walk', sorted(paths)


def load_token_counter(filename):
    """Use a local tokenizer file without fetching model assets."""
    try:
        from tokenizers import Tokenizer
    except ImportError:
        raise ValueError('Install the optional tokenizers package to use --tokenizer-file.') from None
    try:
        tokenizer = Tokenizer.from_file(str(filename))
        tokenizer.no_truncation()
        tokenizer.no_padding()
    except Exception:
        raise ValueError('Could not load the local tokenizer JSON file.') from None
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)


def file_cost(file):
    return file.get('token_count', file['rough_tokens'])


def budget_plan(files, manifests, budget, limit):
    """Choose a bounded starter list; relevance is not inferred from source."""
    priority = set(manifests)
    ordered = sorted(files, key=lambda f: (
        0 if f['path'] in priority else
        1 if Path(f['path']).name.lower().startswith('readme') else 2,
        file_cost(f), f['path']))
    selected, used = [], 0
    for file in ordered:
        cost = file_cost(file)
        if len(selected) >= limit:
            break
        if cost and used + cost <= budget:
            selected.append(file)
            used += cost
    return {'budget': budget, 'estimated_tokens': used, 'remaining': budget - used,
            'selected': selected, 'omitted_files': len(files) - len(selected)}


def inspect(root, limit=20, scan_secrets=False, budget=None, exclude=(), token_counter=None):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('Expected a project directory.')
    if not 1 <= limit <= 200:
        raise ValueError('Limit must be between 1 and 200.')
    if budget is not None and (not isinstance(budget, int) or not 1 <= budget <= 100_000_000):
        raise ValueError('Budget must be between 1 and 100000000 tokens.')
    mode, paths = candidates(root)
    files, warnings, manifests = [], [], []
    skipped = Counter()
    for name in paths:
        rel = Path(name)
        if rel.is_absolute() or '..' in rel.parts or any(p in EXCLUDE for p in rel.parts):
            skipped['excluded'] += 1
            continue
        if any(fnmatchcase(rel.as_posix(), pattern) for pattern in exclude):
            skipped['custom-excluded'] += 1
            continue
        if any(SENSITIVE.search(part) for part in rel.parts):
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
            entry = {'path': name, 'bytes': size, 'rough_tokens': (size + 3) // 4}
            if token_counter is not None:
                if size <= MAX_TOKENIZE:
                    try:
                        with path.open('rb') as stream:
                            data = stream.read(MAX_TOKENIZE + 1)
                        if len(data) > MAX_TOKENIZE or b'\0' in data:
                            raise ValueError('Unsupported input')
                        entry['token_count'] = token_counter(data.decode('utf-8'))
                    except (OSError, UnicodeError, ValueError, RuntimeError):
                        skipped['tokenizer-fallback'] += 1
                else:
                    skipped['tokenizer-fallback'] += 1
            files.append(entry)
        except (OSError, RuntimeError, ValueError):
            skipped['unreadable'] += 1
    files.sort(key=lambda f: (-f['bytes'], f['path']))
    report = {'inventory_mode': mode, 'files': len(files), 'rough_tokens': sum(f['rough_tokens'] for f in files), 'extensions': dict(sorted(Counter(Path(f['path']).suffix or '(none)' for f in files).items())), 'manifests': sorted(manifests), 'largest_files': files[:limit], 'warnings': sorted(warnings, key=lambda w: (w['path'], w['kind'])), 'skipped': dict(sorted(skipped.items()))}
    if token_counter is not None:
        report['token_counting'] = {'method': 'local-tokenizer-with-estimated-fallback',
            'total': sum(file_cost(f) for f in files),
            'tokenized_files': sum('token_count' in f for f in files),
            'fallback_files': sum('token_count' not in f for f in files)}
    if budget is not None:
        report['budget_plan'] = budget_plan(files, manifests, budget, limit)
    return report


def markdown(report, agent='generic'):
    # JSON encoding makes filenames with control characters unambiguous.
    lines = ['# Project context inventory', '', f"Candidate files: {report['files']}", f"Rough full-source token estimate: {report['rough_tokens']} (bytes / 4, not model-specific)", '', '## Project signals']
    if 'token_counting' in report:
        counts = report['token_counting']
        lines[3:3] = [f"Local tokenizer / fallback total: {counts['total']} (fallback files: {counts['fallback_files']})"]
    lines.extend('- ' + json.dumps(p) for p in report['manifests'])
    lines.extend(['', '## Largest context candidates'])
    lines.extend(f"- {json.dumps(f['path'])}: ~{file_cost(f)} tokens" for f in report['largest_files'])
    if 'budget_plan' in report:
        plan = report['budget_plan']
        lines.extend(['', '## Suggested starter files',
                      f"Estimated source tokens: {plan['estimated_tokens']} / {plan['budget']}",
                      f"Not selected: {plan['omitted_files']} candidate files"])
        lines.extend(f"- {json.dumps(f['path'])}: ~{file_cost(f)} tokens" for f in plan['selected'])
        lines.append('Heuristic only: prioritize files relevant to your task and reserve room for prompts and tool output.')
    if agent == 'claude':
        lines.extend(['', '## Claude Code workflow',
                      '- Review existing CLAUDE.md before making changes.',
                      '- Use this inventory to choose relevant files, not as a directive to load them all.',
                      '- Keep project instructions concise; inspect context usage with /context.'])
    lines.extend(['', '## Local privacy warnings'])
    lines.extend(f"- {w['kind']}: {json.dumps(w['path'])}" for w in report['warnings'])
    lines.extend(['', '## Suggested agent instructions', '- Read relevant files on demand; avoid loading the entire repository.', '- Inspect manifests before changing dependencies.', '- Do not read or transmit credentials; review warning paths locally.', '- Run relevant project tests before claiming completion.', '', 'Inventory only: filenames may themselves contain sensitive information. Review before sharing.'])
    return '\n'.join(lines) + '\n'


def dashboard(report):
    """Render a plain-text terminal dashboard; escape all untrusted paths."""
    counts = report.get('token_counting')
    total = counts['total'] if counts else report['rough_tokens']
    method = 'local tokenizer + fallback' if counts else 'bytes / 4 estimate'
    lines = ['CONTEXT / KIT', 'Local project inventory', '=' * 48,
             f"Candidates: {report['files']:,}  |  Mode: {report['inventory_mode']}",
             f"Source tokens: {total:,} ({method})"]
    if counts:
        lines.append(f"Tokenizer fallback files: {counts['fallback_files']}")
    skipped = report.get('skipped', {})
    lines.extend(['', 'INVENTORY NOTES'])
    lines.extend(f"  {reason}: {count:,}" for reason, count in sorted(skipped.items()))
    if not skipped:
        lines.append('  No recorded skip or fallback events.')
    lines.append('  Counts are events, not unique files; ignored directories may be absent.')
    plan = report.get('budget_plan')
    if plan:
        used, budget = plan['estimated_tokens'], plan['budget']
        filled = 20 * used // budget
        lines.extend(['', 'CONTEXT BUDGET',
                      f"[{'#' * filled}{'.' * (20 - filled)}] {used:,} / {budget:,} tokens ({100 * used / budget:.1f}% used)",
                      f"Remaining: {plan['remaining']:,}  |  Not selected: {plan['omitted_files']}",
                      '', 'RECOMMENDED CONTEXT'])
        files = plan['selected']
    else:
        lines.extend(['', 'No budget set; use --budget to plan starter files.',
                      '', 'LARGEST CANDIDATES'])
        files = report['largest_files']
    lines.extend(f"  {file_cost(f):>10,}  {json.dumps(f['path'])}" for f in files)
    if not files:
        lines.append('  (none)')
    lines.extend(['', 'LOCAL PRIVACY', f"Warnings: {len(report['warnings'])}"])
    lines.extend(f"  {w['kind']}: {json.dumps(w['path'])}" for w in report['warnings'])
    lines.extend(['', 'Heuristic inventory only; review paths before sharing.',
                  'Reserve context for prompts and tool output.'])
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=f'ContextKit {__version__}')
    parser.add_argument('directory', nargs='?', default='.')
    parser.add_argument('--limit', type=int, default=20)
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--json', action='store_true')
    output.add_argument('--dashboard', action='store_true', help='Plain-text terminal dashboard.')
    parser.add_argument('--agent', choices=['generic', 'claude'], default='generic', help='Markdown report format.')
    parser.add_argument('--tokenizer-file', type=Path, help='Optional local tokenizer.json; reads eligible source files locally.')
    parser.add_argument('--budget', type=int, help='Estimated source-token budget for a suggested starter list.')
    parser.add_argument('--exclude', action='append', default=[], metavar='GLOB', help='Exclude paths by case-sensitive glob (repeatable).')
    parser.add_argument('--scan-secrets', action='store_true', help='Opt in to limited local credential-pattern checks; never print matched values.')
    args = parser.parse_args(argv)
    try:
        counter = load_token_counter(args.tokenizer_file) if args.tokenizer_file else None
        report = inspect(args.directory, args.limit, args.scan_secrets, args.budget, args.exclude, counter)
    except ValueError as exc:
        print(f'ContextKit: {exc}', file=sys.stderr)
        return 2
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f'ContextKit: {type(exc).__name__}; check the directory and Git installation.', file=sys.stderr)
        return 2
    if args.dashboard:
        print(dashboard(report), end='')
    else:
        print(json.dumps(report, indent=2) if args.json else markdown(report, args.agent), end='\n' if args.json else '')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
