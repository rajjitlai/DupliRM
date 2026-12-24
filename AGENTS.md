# AGENTS.md

Guidance for AI coding agents working in the **DupliRM** repository.

## Project Overview

DupliRM is a zero-dependency Python CLI application that detects duplicate files (images, videos, general files) across dynamic source directories using a multi-stage exact hashing pipeline (`size -> partial BLAKE2b -> full BLAKE2b`) paired with filename copy-marker heuristics (`(1)`, `(2)`, etc.).

## Architecture

- `src/duplirm/scanner.py` — recursive file discovery, extension filtering, directory exclusion.
- `src/duplirm/matcher.py` — copy-suffix regex parsing, chunked hashing, duplicate grouping, original-file ranking, and name-conflict detection.
- `src/duplirm/perceptual.py` — optional 64-bit dHash perceptual image similarity detection using `Pillow`.
- `src/duplirm/actions.py` — dry-run report formatting, OS Recycle Bin moves (`send2trash` or native Windows `SHFileOperationW`), quarantine moves, and explicit deletion.
- `src/duplirm/gui.py` — Tkinter desktop UI (`duplirm` default entry point).
- `src/duplirm/cli.py` — optional `argparse` CLI (`duplirm-cli`).
- `tests/` — `unittest` test suites runnable via `python -m unittest` or `pytest`.

## Commands

- Run tests: `python -m unittest discover -s tests -v` (or `pytest -v`)
- Run CLI locally: `PYTHONPATH=src python -m duplirm <path>`
- Editable install: `pip install -e ".[dev]"`
- Lint/format (when dev extras installed): `ruff check .` and `black --check .`

## Coding Conventions

- Target Python 3.11+ (compatible with 3.12+).
- Use type hints on every function signature (`from __future__ import annotations`).
- Follow PEP 8 with an 88-character line limit (Black).
- Keep functions short (<30 lines) and focused with low cyclomatic complexity.
- Keep modules under 300 lines; split if they grow larger.
- Prefer standard library modules for core runtime functionality; make heavy optional deps (e.g., perceptual hashing via `Pillow`/`imagehash`) optional extras in `pyproject.toml`.

## Safety Rules

- **Never delete by filename alone.** A file named `photo (1).jpg` may have different contents from `photo.jpg`.
- **Dry-run is always the default.** Destructive actions (`--quarantine`, `--delete`) must be explicit opt-ins.
- **Avoid reading entire files into memory.** Always hash files in fixed-size chunks so multi-GB videos remain safe.
- **Handle OS/permission errors gracefully** (e.g., unreadable files) without crashing an entire scan.
- Do not commit `.env` files, secrets, or generated quarantine directories (`.duplirm_trash/`).

## Git Conventions

- Use Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `style:`).
- Write concise commit bodies explaining the *why*.
