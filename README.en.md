# Replay Audio Skills & CLI Bridge

[简体中文](README.md) | [English](README.en.md)

A lightweight, zero-dependency Python CLI bridge and Agent Skills collection for automating AI voice conversion workflows with local **Replay** (`replay-server-win.exe`).

## What's Included

- **`skills/replay-bridge/`**:
  - `scripts/replay_cli.py`: Zero-dependency Python 3 CLI that auto-discovers a running `replay-server-win.exe` (or launches it headless on demand), submits `/create_song` jobs, polls `/song_progress`, exports converted `.wav` vocals, and safely syncs history to Replay's `db.json` when the GUI is closed.
  - `scripts/replay-cli.cmd`: Windows wrapper script.
  - `SKILL.md`: Agent skill definition for `replay-bridge`.
- **`skills/audio-production/`**:
  - `SKILL.md`: End-to-end production workflow skill covering source vocal/accompaniment collection, multi-version & format checks, batch conversion via `replay-bridge`, and final pairing.
- **`docs/index.html`**: Standalone GitHub Pages site (enable in `Settings -> Pages` -> `main` branch `/docs` folder).

## Workflow Architecture

```mermaid
flowchart LR
    A[Local Library / Cloud Drive] -->|audio-production Stage 1| B[Workspace 源/ Dir<br/>song-vocal.wav + song-inst.wav]
    B -->|replay-bridge batch| C{Detect Replay Server}
    C -->|GUI Running| D[Reuse Active Port]
    C -->|Not Running| E[Launch Headless Server]
    D --> F[POST /create_song<br/>RVC Inference]
    E --> F
    F -->|Export .wav| G[Workspace Root<br/>song-vocal.wav]
    F -.->|Safe Write if GUI Closed| H[(Replay db.json<br/>Library History)]
    G -->|audio-production Stage 2| I[Pair Accompaniment<br/>song-vocal + song-inst]
```

## Requirements

- Windows with **Replay** installed (uses `%APPDATA%\Replay\com.replay.Replay` by default, or set `REPLAY_HOME` environment variable).
  - Replay v8.7.2 (CN) Quark Drive: https://pan.quark.cn/s/18de5c6b7635?pwd=9NSb (Code: `9NSb`)
- Python 3.10+ (uses standard library only; no `pip install` needed).

## Quick Start

```powershell
# 1. Check Replay server status and available devices
python skills/replay-bridge/scripts/replay_cli.py status

# 2. List available voice models
python skills/replay-bridge/scripts/replay_cli.py models

# 3. Convert a single pre-stemmed vocal file
python skills/replay-bridge/scripts/replay_cli.py convert `
  --input "path\to\song-vocal.wav" `
  --model your_model_id `
  --out "path\to\output\song-vocal.wav"

# 4. Batch convert all matching vocal files in a directory
python skills/replay-bridge/scripts/replay_cli.py batch `
  --dir "path\to\source_dir" `
  --model your_model_id `
  --out "path\to\output_dir" `
  --pattern "*-人声.wav" `
  --skip-existing
```

## Key CLI Options

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--auto-start / --no-auto-start` | `true` | Auto-start `replay-server-win.exe` headless if not running |
| `--pre-stemmed / --no-pre-stemmed` | `true` | Input is already separated vocals |
| `--de-echo / --no-de-echo` | `true` | Enable de-echo and de-reverb |
| `--f0` | `rmvpe` | Pitch extraction (`pm`, `crepe`, `crepe-tiny`, `mangio-crepe`, `mangio-crepe-tiny`, `rmvpe`) |
| `--pitch` | `0` | Vocal pitch shift in semitones |
| `--index` | `0.5` | RVC feature index ratio |
| `--protect` | `0.33` | Consonant protection |
| `--volume` | `1.0` | Volume envelope |
| `--format` | `wav` | Output format (`wav`, `mp3_192k`, `mp3_320k`) |
| `--sync-db / --no-sync-db` | `true` | Safely append completed job to Replay `db.json` when `Replay.exe` is closed |

## License

MIT
