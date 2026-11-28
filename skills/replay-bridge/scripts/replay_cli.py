#!/usr/bin/env python3
"""Replay Bridge CLI: discover/start replay-server-win and run voice conversion jobs via HTTP API."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any


APPDATA_REPLAY = Path(os.environ.get("APPDATA", "")) / "Replay" / "com.replay.Replay"
INSTALL_REPLAY = Path(os.environ["REPLAY_HOME"]) if os.environ.get("REPLAY_HOME") else None


def _first_existing(paths: list[Path]) -> Path | None:
    for p in paths:
        if p and p.exists():
            return p
    return None


def resolve_paths(
    models_path: str | None = None,
    weights_path: str | None = None,
    outputs_path: str | None = None,
) -> tuple[Path, Path, Path]:
    """Resolve Replay models, weights, and outputs directories."""
    m = Path(models_path) if models_path else _first_existing([APPDATA_REPLAY / "models", INSTALL_REPLAY / "models"])
    w = Path(weights_path) if weights_path else _first_existing([APPDATA_REPLAY / "weights", INSTALL_REPLAY / "weights"])
    o = Path(outputs_path) if outputs_path else _first_existing([APPDATA_REPLAY / "outputs", INSTALL_REPLAY / "outputs"])
    if not m or not w:
        raise FileNotFoundError("Could not locate Replay models/weights directories.")
    if not o:
        o = APPDATA_REPLAY / "outputs"
        o.mkdir(parents=True, exist_ok=True)
    return m, w, o


def find_server_url() -> str | None:
    """Find running replay-server-win.exe listening port on 127.0.0.1."""
    ps_cmd = (
        "Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | "
        "Where-Object { $_.LocalAddress -eq '127.0.0.1' -or $_.LocalAddress -eq '0.0.0.0' } | "
        "ForEach-Object { "
        "  $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue; "
        "  if ($p -and $p.ProcessName -eq 'replay-server-win') { $_.LocalPort } "
        "} | Select-Object -First 1"
    )
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        capture_output=True,
        text=True,
        timeout=10,
    )
    port_str = res.stdout.strip()
    if port_str.isdigit():
        return f"http://127.0.0.1:{port_str}"
    return None


def start_server_headless(wait_seconds: int = 30) -> str:
    """Start replay-server-win.exe headless if not running and wait for its port."""
    exe = _first_existing([
        APPDATA_REPLAY / "server" / "replay-server-win.exe",
        INSTALL_REPLAY / "server" / "replay-server-win.exe",
    ])
    if not exe:
        raise FileNotFoundError("Could not find replay-server-win.exe.")
    creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=creationflags)
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        url = find_server_url()
        if url:
            try:
                http_json("GET", f"{url}/health", timeout=2)
                return url
            except Exception:
                pass
        time.sleep(0.8)
    raise TimeoutError("Timed out waiting for replay-server-win.exe to start.")


def ensure_server(url: str | None = None, auto_start: bool = True) -> str:
    """Return active Replay server URL, optionally starting it headless."""
    if url:
        return url.rstrip("/")
    found = find_server_url()
    if found:
        return found
    if not auto_start:
        raise RuntimeError("Replay server is not running. Start Replay or pass --auto-start.")
    return start_server_headless()


def is_replay_gui_running() -> bool:
    """Return True if Replay.exe Electron GUI is currently running."""
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "if (Get-Process -Name 'Replay' -ErrorAction SilentlyContinue) { '1' }"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    return res.stdout.strip() == "1"


def sync_to_db_json(
    job_id: str,
    input_file: Path,
    model_id: str,
    models_dir: Path,
    weights_dir: Path,
    outputs_dir: Path,
    payload_options: dict[str, Any],
    prog: dict[str, Any],
    src_vocal: Path | None,
    date_started_ms: int,
    force: bool = False,
) -> tuple[bool, str]:
    """Safely append a completed song entry to Replay's db.json when Replay.exe is closed."""
    db_path = APPDATA_REPLAY / "db.json"
    if not db_path.exists():
        return False, "db.json not found"
    if is_replay_gui_running() and not force:
        return False, "Replay.exe is running (skipped to avoid overwrite)"

    raw = db_path.read_text(encoding="utf-8")
    db = json.loads(raw)
    songs = db.setdefault("songs", {})

    entry_id = str(uuid.uuid4())
    batch_id = str(uuid.uuid4())
    now_ms = int(time.time() * 1000)

    song_path = prog.get("songPath") or str(outputs_dir / job_id / f"final.{payload_options.get('outputFormat', 'wav')}")
    orig_vocals = prog.get("originalVocalsPath") or str(input_file)
    conv_vocals = str(src_vocal) if src_vocal else (prog.get("convertedVocalsPath") or song_path)
    orig_file = prog.get("originalFilePath") or str(input_file)

    songs[entry_id] = {
        "batchId": batch_id,
        "jobId": job_id,
        "originalFilePath": orig_file,
        "originalRawInput": str(input_file),
        "dateStarted": date_started_ms,
        "status": "completed",
        "modelData": [{"modelId": model_id, "weight": 1}],
        "modelName": model_id,
        "modelPath": str(models_dir),
        "outputDirectory": str(outputs_dir),
        "weightsPath": str(weights_dir),
        "id": entry_id,
        "options": payload_options,
        "type": "cover",
        "invalid": False,
        "songPath": song_path,
        "originalVocalsPath": orig_vocals,
        "convertedVocalsPath": conv_vocals,
        "parsedTrackName": input_file.stem,
        "dateCompleted": now_ms,
    }

    tmp_path = db_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(db_path)
    return True, entry_id


def http_json(method: str, url: str, payload: dict[str, Any] | None = None, timeout: int = 15) -> Any:
    """Send JSON HTTP request and decode JSON response."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {url}: {body}") from exc


def cmd_status(args: argparse.Namespace) -> int:
    url = find_server_url() if not args.url else args.url.rstrip("/")
    if not url and args.auto_start:
        url = start_server_headless()
    if not url:
        print(json.dumps({"running": False}, ensure_ascii=False, indent=2))
        return 1
    health = http_json("GET", f"{url}/health")
    jobs = http_json("GET", f"{url}/jobs")
    devices = http_json("GET", f"{url}/device_options")
    print(json.dumps({"running": True, "url": url, "health": health, "devices": devices, "jobs": jobs}, ensure_ascii=False, indent=2))
    return 0


def cmd_models(args: argparse.Namespace) -> int:
    models_dir, _, _ = resolve_paths(args.models_path, args.weights_path, args.outputs_path)
    items = sorted(p.name for p in models_dir.iterdir() if p.is_dir())
    if args.filter:
        kw = args.filter.lower()
        items = [m for m in items if kw in m.lower()]
    print(json.dumps({"modelsPath": str(models_dir), "count": len(items), "models": items}, ensure_ascii=False, indent=2))
    return 0


def run_single_conversion(
    url: str,
    input_file: Path,
    model_id: str,
    models_dir: Path,
    weights_dir: Path,
    outputs_dir: Path,
    out_target: Path | None,
    args: argparse.Namespace,
) -> dict[str, Any]:
    """Submit a conversion job, poll until done, and copy output if out_target is given."""
    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")
    if not (models_dir / model_id).exists():
        raise FileNotFoundError(f"Model '{model_id}' not found in {models_dir}")

    payload = {
        "outputDirectory": str(outputs_dir),
        "modelsPath": str(models_dir),
        "weightsPath": str(weights_dir),
        "modelData": [{"modelId": model_id, "weight": 1.0}],
        "songUrlOrFilePath": str(input_file),
        "options": {
            "pitch": args.pitch,
            "instrumentalsPitch": args.instrumentals_pitch,
            "preStemmed": args.pre_stemmed,
            "vocalsOnly": args.vocals_only,
            "deEchoDeReverb": args.de_echo,
            "f0Method": args.f0,
            "device": args.device,
            "stemmingMethod": "9_HP2-UVR",
            "indexRatio": args.index,
            "crepeHopLength": 160,
            "filterRadius": 3,
            "consonantProtection": args.protect,
            "outputFormat": args.format,
            "volumeEnvelope": args.volume,
            "startTime": 0.0,
            "endTime": 0.0,
            "key": None,
            "bpm": None,
        },
    }

    date_started_ms = int(time.time() * 1000)
    resp = http_json("POST", f"{url}/create_song", payload, timeout=30)
    job_id = resp["jobId"]

    last_progress = None
    while True:
        prog = http_json("POST", f"{url}/song_progress", {"jobId": job_id}, timeout=15)
        status = prog.get("status")
        if prog.get("progress") != last_progress:
            last_progress = prog.get("progress")
            print(f"[{input_file.name}] status={status} progress={last_progress}", file=sys.stderr, flush=True)
        if status == "completed":
            break
        if status in ("error", "failed", "stopped"):
            raise RuntimeError(f"Job {job_id} ended with status={status}: {json.dumps(prog, ensure_ascii=False)}")
        time.sleep(1.5)

    # Locate converted vocal file
    src_vocal = None
    for key in ("convertedVocalsPath", "songPath"):
        val = prog.get(key)
        if val and Path(val).exists():
            src_vocal = Path(val)
            break
    if not src_vocal:
        candidate = outputs_dir / job_id / "audio-outputs" / f"converted_vocals.{args.format}"
        if candidate.exists():
            src_vocal = candidate
        else:
            fallback = outputs_dir / job_id / f"final.{args.format}"
            if fallback.exists():
                src_vocal = fallback

    copied_to = None
    if out_target and src_vocal:
        if out_target.suffix.lower() in (".wav", ".mp3"):
            out_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_vocal, out_target)
            copied_to = str(out_target)
        else:
            out_target.mkdir(parents=True, exist_ok=True)
            dest_file = out_target / input_file.name
            shutil.copy2(src_vocal, dest_file)
            copied_to = str(dest_file)

    db_synced = False
    db_sync_info = "disabled"
    if args.sync_db:
        db_synced, db_sync_info = sync_to_db_json(
            job_id=job_id,
            input_file=input_file,
            model_id=model_id,
            models_dir=models_dir,
            weights_dir=weights_dir,
            outputs_dir=outputs_dir,
            payload_options=payload["options"],
            prog=prog,
            src_vocal=src_vocal,
            date_started_ms=date_started_ms,
            force=args.force_sync_db,
        )

    return {
        "jobId": job_id,
        "input": str(input_file),
        "modelId": model_id,
        "sourceOutput": str(src_vocal) if src_vocal else None,
        "copiedTo": copied_to,
        "dbSynced": db_synced,
        "dbSyncInfo": db_sync_info,
    }


def cmd_convert(args: argparse.Namespace) -> int:
    url = ensure_server(args.url, auto_start=args.auto_start)
    models_dir, weights_dir, outputs_dir = resolve_paths(args.models_path, args.weights_path, args.outputs_path)
    out_target = Path(args.out) if args.out else None
    result = run_single_conversion(url, Path(args.input), args.model, models_dir, weights_dir, outputs_dir, out_target, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    url = ensure_server(args.url, auto_start=args.auto_start)
    models_dir, weights_dir, outputs_dir = resolve_paths(args.models_path, args.weights_path, args.outputs_path)
    src_dir = Path(args.dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(src_dir.glob(args.pattern))
    results: list[dict[str, Any]] = []
    skipped: list[str] = []

    for f in files:
        dest_file = out_dir / f.name
        if args.skip_existing and dest_file.exists():
            skipped.append(f.name)
            continue
        res = run_single_conversion(url, f, args.model, models_dir, weights_dir, outputs_dir, dest_file, args)
        results.append(res)

    print(json.dumps({"converted": results, "skipped": skipped}, ensure_ascii=False, indent=2))
    return 0


def add_conversion_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--model", required=True, help="Model folder name under models/, e.g. singer_model_v1")
    p.add_argument("--pitch", type=int, default=0, help="Vocal pitch shift (default: 0)")
    p.add_argument("--instrumentals-pitch", type=int, default=None, help="Instrumentals pitch shift (default: null)")
    p.add_argument("--pre-stemmed", action=argparse.BooleanOptionalAction, default=True, help="Input is pre-stemmed vocal (default: true)")
    p.add_argument("--vocals-only", action=argparse.BooleanOptionalAction, default=False, help="Vocals only flag (default: false)")
    p.add_argument("--de-echo", action=argparse.BooleanOptionalAction, default=True, help="De-echo and de-reverb (default: true)")
    p.add_argument("--f0", default="rmvpe", choices=["pm", "crepe", "crepe-tiny", "mangio-crepe", "mangio-crepe-tiny", "rmvpe"])
    p.add_argument("--device", default="cuda", help="Inference device (default: cuda)")
    p.add_argument("--index", type=float, default=0.5, help="Index ratio (default: 0.5)")
    p.add_argument("--protect", type=float, default=0.33, help="Consonant protection (default: 0.33)")
    p.add_argument("--volume", type=float, default=1.0, help="Volume envelope (default: 1.0)")
    p.add_argument("--format", default="wav", choices=["wav", "mp3_192k", "mp3_320k"], help="Output format (default: wav)")
    p.add_argument("--sync-db", action=argparse.BooleanOptionalAction, default=True, help="Sync completed job to Replay db.json when Replay.exe is closed (default: true)")
    p.add_argument("--force-sync-db", action="store_true", default=False, help="Force write db.json even if Replay.exe is running")


def main() -> int:
    parser = argparse.ArgumentParser(prog="replay-cli", description="CLI bridge for local Replay voice conversion server.")
    parser.add_argument("--url", help="Explicit Replay server URL, e.g. http://127.0.0.1:62362")
    parser.add_argument("--auto-start", action=argparse.BooleanOptionalAction, default=True, help="Auto-start replay-server-win.exe headless if not running")
    parser.add_argument("--models-path", help="Override models directory")
    parser.add_argument("--weights-path", help="Override weights directory")
    parser.add_argument("--outputs-path", help="Override Replay internal outputs directory")

    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Check Replay server status and active jobs")
    p_status.set_defaults(func=cmd_status)

    p_models = sub.add_parser("models", help="List available voice models")
    p_models.add_argument("--filter", help="Case-insensitive substring filter")
    p_models.set_defaults(func=cmd_models)

    p_convert = sub.add_parser("convert", help="Convert a single vocal file")
    p_convert.add_argument("--input", required=True, help="Input vocal audio path")
    p_convert.add_argument("--out", help="Output file path or directory to copy converted vocal")
    add_conversion_flags(p_convert)
    p_convert.set_defaults(func=cmd_convert)

    p_batch = sub.add_parser("batch", help="Batch convert vocal files in a directory")
    p_batch.add_argument("--dir", required=True, help="Source directory containing vocal files")
    p_batch.add_argument("--out", required=True, help="Target directory for converted vocal files")
    p_batch.add_argument("--pattern", default="*-人声.wav", help="Glob pattern (default: *-人声.wav)")
    p_batch.add_argument("--skip-existing", action=argparse.BooleanOptionalAction, default=True, help="Skip if target file already exists")
    add_conversion_flags(p_batch)
    p_batch.set_defaults(func=cmd_batch)

    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

