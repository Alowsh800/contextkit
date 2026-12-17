# ContextKit

**Know what your AI coding agent needs to read before it reads everything.**

ContextKit is a dependency-free, local-first Python CLI that inventories a project, estimates the size of candidate source files, and produces a compact Markdown brief or JSON report for AI-assisted development. No AI API, account, or network service is required.

## Quick start

Requires Python 3.10+ and optionally Git.

### Install as a terminal command

With [pipx](https://pipx.pypa.io/) and Git installed:

```sh
pipx install 'git+https://github.com/Alowsh800/contextkit.git'
contextkit --version
contextkit /path/to/project --agent claude --budget 8000
```

To install with the optional tokenizer dependency:

```sh
pipx install 'contextkit-local[tokenizer] @ git+https://github.com/Alowsh800/contextkit.git'
```

Alternatively, install in an activated Python virtual environment using `python -m pip install 'git+https://github.com/Alowsh800/contextkit.git'`. The distribution is named `contextkit-local`, and the installed command is `contextkit`. This project is not currently published on PyPI.

### Run from source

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

### Claude Code report and optional local tokenizer

Generate a Claude-oriented project inventory without modifying existing instructions:

```sh
python3 contextkit.py /path/to/project --agent claude --budget 8000
```

For counts from a compatible tokenizer you already have locally, install the optional dependency and provide its JSON file:

```sh
python3 -m pip install tokenizers
python3 contextkit.py /path/to/project --tokenizer-file /path/to/tokenizer.json --budget 8000
```

ContextKit loads the tokenizer locally, disables padding and truncation, and counts source text without added special tokens. No model assets are downloaded by ContextKit. The optional dependency installation may require internet access. Files over 1 MiB, invalid UTF-8, binary-like files, and files that cannot be tokenized fall back to the byte-based estimate. Reports identify the fallback count. Tokenizer-specific counts are **not Claude token counts** unless the supplied tokenizer actually matches Claude's model; they also exclude prompt framing, tool output, and conversation history. Tokenization reads eligible source contents locally but does not include them in reports. Existing CLAUDE.md files are not edited.

Machine-readable output and optional local privacy checks:

```sh
python3 contextkit.py /path/to/project --json
python3 contextkit.py /path/to/project --scan-secrets
```

Review the report before sharing it with Claude Code, Cursor, Codex, or another tool. It does not modify existing agent instructions.

### Terminal dashboard

```sh
contextkit /path/to/project --dashboard --budget 8000
```

The opt-in dashboard shows inventory totals, budget utilization (including a numeric percentage), recommended files and local privacy warnings. Inventory notes show recorded skip and fallback events, not unique skipped files; ignored directories may not be enumerated. Without a budget it shows the largest candidates instead. It uses plain ASCII text, no terminal control sequences or additional dependencies, and works when redirected to a file. Paths are escaped; review them before sharing. The dashboard is not interactive and cannot be combined with `--json`. Markdown remains the default output.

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

Reports contain paths and sizes, not source contents or matched credentials. Filenames themselves may contain sensitive information: review before sharing. The optional scan is heuristic, limited to supported text files up to 256 KiB, and is not a substitute for a dedicated secret scanner. It may miss credentials or flag harmless placeholders. Paths with sensitive-looking filenames or directory components are excluded from content scans and tokenization. This is a heuristic and may exclude harmless paths. Git mode respects standard ignore rules for untracked files; tracked files may still appear. Non-Git fallback applies built-in and explicitly supplied exclusions, not arbitrary ignore files. Default token estimates use bytes divided by four and may differ substantially from actual model usage. Optional local tokenizer counts apply only to eligible files and can fall back to estimates. ContextKit currently inventories files and identifies manifests; it does not parse dependency graphs, summarize code semantics, or directly change agent usage limits. No token savings are guaranteed.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## Roadmap

- Dependency summaries from supported manifests
- More compact agent-specific report formats

## Contributing

Reproducible bug reports, privacy improvements and tested changes are welcome. This project was developed with AI assistance.

## Acknowledgments

- **Alowsh800** — project creator and maintainer.
- **ChatGPT (OpenAI)** — AI-assisted development, terminal dashboard design, tests, documentation and maintenance.

This acknowledgment credits the AI tool used in development; it does not imply official OpenAI sponsorship, affiliation or endorsement.

## License

MIT. See [LICENSE](LICENSE).
