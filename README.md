# ContextKit

**Know what your AI coding agent needs to read before it reads everything.**

ContextKit is a dependency-free, local-first Python CLI that inventories a project, estimates the size of candidate source files, and produces a compact Markdown brief or JSON report for AI-assisted development. No AI API, account, or network service is required.

## Quick start

Requires Python 3.10+ and optionally Git.

```sh
git clone https://github.com/Alowsh800/contextkit.git
cd contextkit
python3 contextkit.py /path/to/project
```

Export a context brief:

```sh
python3 contextkit.py /path/to/project --limit 15 > context-report.md
```

Plan a smaller starter context and exclude generated or irrelevant files:

```sh
python3 contextkit.py /path/to/project --budget 8000 --limit 25 --exclude 'generated/*' --exclude '*.lock'
```

The planner prioritizes recognized manifests, then README files, then smaller candidate files. It skips files that would exceed the estimated remaining budget, and selects at most `--limit` files. This is an approximate source-file budget, not a guarantee of total model context usage. Leave room for instructions, tool results, and conversation history. Review relevance manually. Exclusion patterns are case-sensitive globs against relative paths; `*` can match across directory separators. Repeat `--exclude` for additional patterns.

Machine-readable output and optional local privacy checks:

```sh
python3 contextkit.py /path/to/project --json
python3 contextkit.py /path/to/project --scan-secrets
```

Review the report before sharing it with Claude Code, Cursor, Codex, or another tool. It does not modify existing agent instructions.

## Features

- Rank candidate source files by size and approximate token cost.
- Suggest a bounded starter file list under an estimated source-token budget.
- Apply repeatable custom path exclusions.
- Identify common project manifests and agent instruction files.
- Ignore common dependency, cache and build directories.
- Use Git's tracked and non-ignored untracked files when run at a Git repository root with Git installed.
- Generate concise Markdown reports with suggested agent instructions or JSON for automation.
- Flag sensitive filenames and, when explicitly enabled, limited credential patterns without printing matched values.
- Skip symbolic links and avoid reading source contents by default.

## Example

```text
# Project context inventory

Candidate files: 12
Rough full-source token estimate: 3800 (bytes / 4, not model-specific)

## Project signals
- "package.json"

## Largest context candidates
- "src/app.js": ~850 tokens
```

## Privacy and limitations

Reports contain paths and sizes, not source contents or matched credentials. Filenames themselves may contain sensitive information: review before sharing. The optional scan is heuristic, limited to supported text files up to 256 KiB, and is not a substitute for a dedicated secret scanner. It may miss credentials or flag harmless placeholders. Sensitive filenames are excluded from content scans. Git mode respects standard ignore rules for untracked files; tracked files may still appear. Non-Git fallback applies built-in and explicitly supplied exclusions, not arbitrary ignore files. Token estimates use bytes divided by four, not a tokenizer, and may differ substantially from actual model usage. ContextKit currently inventories files and identifies manifests; it does not parse dependency graphs, summarize code semantics, or directly change agent usage limits. No token savings are guaranteed.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## Roadmap

- Optional tokenizer-specific estimates
- Dependency summaries from supported manifests
- More compact agent-specific report formats

## Contributing

Reproducible bug reports, privacy improvements and tested changes are welcome. This initial version was developed with AI assistance.

## License

MIT. See [LICENSE](LICENSE).
