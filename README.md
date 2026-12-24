# DupliRM

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-Tkinter%20Desktop-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-alpha-orange)
![Code Style](https://img.shields.io/badge/code%20style-black-000000)

A desktop duplicate file finder (with an optional CLI) written in Python. DupliRM locates exact and visually similar duplicate images, videos, and general files across one or more dynamic source folders using multi-stage content hashing, perceptual image hashing (dHash), and copy-marker filename heuristics (`(1)`, `(2)`, etc.).

## Features

- **Desktop GUI (default)** — pick multiple folders, run non-blocking background scans, review grouped results across tabs, and act only on selected duplicates.
- **Dynamic source directories** — scan any folder or multiple folders at once.
- **Multi-stage exact matching** — `size → partial BLAKE2b (64 KB head/tail) → full chunked BLAKE2b` for fast, memory-safe accuracy on large videos.
- **Perceptual image matching (dHash)** — detects resized or re-encoded similar images when `Pillow` is installed (`pip install -e ".[media]"`).
- **OS Recycle Bin integration** — moves duplicates to the Windows Recycle Bin natively via `ctypes` (or cross-platform via optional `send2trash`), plus Quarantine and Permanent Delete options.
- **Conflict warnings** — flags files like `photo (1).jpg` whose contents *differ* from `photo.jpg` so unique data is never lost.

## Installation

```bash
git clone https://github.com/rajjitlai/DupliRM.git
cd DupliRM
pip install -e .
```

Optional extras:

```bash
# Enable perceptual image hashing (dHash)
pip install -e ".[media]"

# Cross-platform Recycle Bin support (Linux/macOS; Windows works natively)
pip install -e ".[trash]"

# Development & linting tools
pip install -e ".[dev]"
```

## Usage

### Desktop UI (Default)

```bash
duplirm
# or without installing:
python -m duplirm
```

### Command Line (Optional)

```bash
duplirm-cli "D:\Photos"
duplirm-cli "D:\Photos" "E:\Backups\Photos" --similar --threshold 6
duplirm-cli "D:\Photos" --recycle
duplirm-cli "D:\Photos" --quarantine "D:\Duplicates_Review"
duplirm-cli "D:\Photos" --delete
```

## Project Structure

```text
DupliRM/
├── src/duplirm/
│   ├── __init__.py
│   ├── __main__.py   # Launches UI by default, CLI when arguments are passed
│   ├── gui.py        # Tkinter desktop application
│   ├── cli.py        # Optional argparse CLI
│   ├── scanner.py    # Recursive file discovery & filtering
│   ├── matcher.py    # Name heuristics & multi-stage exact hash pipeline
│   ├── perceptual.py # Perceptual image hashing (dHash via Pillow)
│   └── actions.py    # Reporting, Recycle Bin, quarantine, and deletion
├── tests/
│   ├── test_matcher.py
│   ├── test_perceptual_recycle.py
│   └── test_scanner_actions.py
├── pyproject.toml
├── AGENTS.md
└── README.md
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

Or with `pytest` (when dev extras are installed):

```bash
pytest -v
```

## License

MIT
