#!/usr/bin/env python3
"""Benchmark scan performance of SelfHost Media Orchestrator via HTTP API.

This script creates synthetic media files, triggers a library scan through the API,
and reports scan completion time and files/sec throughput.
"""

import argparse
import json
import os
import random
import shutil
import string
import time
import urllib.error
import urllib.request
from pathlib import Path

VIDEO_EXTS = [".mkv", ".mp4", ".avi"]


def _to_container_path(fixture_root: Path, host_media_root: Path, container_media_root: str) -> str:
    """Translate host fixture path to container-visible path when possible."""
    if fixture_root.is_relative_to(host_media_root):
        rel = fixture_root.relative_to(host_media_root)
        return str((Path(container_media_root) / rel).as_posix())
    return str(fixture_root)


def _request_json(url: str, method: str = "GET", payload: dict | None = None, timeout: int = 15):
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else {}


def _safe_request_json(url: str, method: str = "GET", payload: dict | None = None, timeout: int = 15):
    try:
        return _request_json(url, method=method, payload=payload, timeout=timeout)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code} calling {url}: {body}") from exc


def _make_movie_fixture(base_dir: Path, count: int, file_size_kb: int):
    base_dir.mkdir(parents=True, exist_ok=True)
    for i in range(1, count + 1):
        title = f"Benchmark Movie {i:04d}"
        year = 2000 + (i % 24)
        filename = f"{title}.{year}.1080p.BluRay.x264{random.choice(VIDEO_EXTS)}"
        target = base_dir / title / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as fp:
            fp.write(os.urandom(file_size_kb * 1024))


def _poll_task_done(api_base: str, task_name_prefix: str, timeout_sec: int, poll_interval: float):
    deadline = time.time() + timeout_sec
    selected_task = None

    while time.time() < deadline:
        tasks = _safe_request_json(f"{api_base}/api/tasks/")
        matching = [t for t in tasks if t.get("name", "").startswith(task_name_prefix)]
        if matching:
            selected_task = matching[0]
            status = selected_task.get("status")
            if status in {"done", "error"}:
                return selected_task
        time.sleep(poll_interval)

    raise TimeoutError(f"Timed out waiting for task starting with '{task_name_prefix}'")


def _delete_library(api_base: str, library_id: int):
    try:
        _safe_request_json(f"{api_base}/api/libraries/{library_id}", method="DELETE")
    except Exception:
        # Best effort cleanup
        pass


def run_benchmark(args):
    api_base = args.api_base.rstrip("/")
    run_id = "".join(random.choices(string.ascii_lowercase + string.digits, k=6))
    fixture_root = Path(args.fixture_root).resolve() / f"bench_{run_id}"
    host_media_root = Path(args.host_media_root).resolve()
    library_path = _to_container_path(fixture_root, host_media_root, args.container_media_root)
    library_name = f"Benchmark Library {run_id}"

    print(f"[1/5] Creating synthetic fixture at {fixture_root}")
    _make_movie_fixture(fixture_root, args.files, args.file_size_kb)

    print(f"      Host fixture path      : {fixture_root}")
    print(f"      Container library path : {library_path}")

    payload = {
        "name": library_name,
        "path": library_path,
        "type": "movie",
        "language": "en",
    }

    lib = None
    started = time.time()

    try:
        print(f"[2/5] Registering benchmark library '{library_name}'")
        lib = _safe_request_json(f"{api_base}/api/libraries/", method="POST", payload=payload)

        print("[3/5] Waiting for scan task completion")
        task = _poll_task_done(
            api_base=api_base,
            task_name_prefix=f"Fast Scan: {library_name}",
            timeout_sec=args.timeout_sec,
            poll_interval=args.poll_interval,
        )

        ended = time.time()
        elapsed = ended - started
        status = task.get("status")
        progress = int(task.get("progress", 0))
        total = int(task.get("total", 0))
        scanned = max(progress, total, args.files)
        throughput = scanned / elapsed if elapsed > 0 else 0.0

        print("[4/5] Benchmark result")
        print(f"  Status      : {status}")
        print(f"  Files       : {scanned}")
        print(f"  Duration(s) : {elapsed:.2f}")
        print(f"  Files/sec   : {throughput:.2f}")

        if status == "error":
            raise RuntimeError(f"Scan task failed: {task.get('message', 'unknown error')}")

        if args.output_json:
            result = {
                "status": status,
                "files": scanned,
                "duration_sec": round(elapsed, 3),
                "files_per_sec": round(throughput, 3),
                "library_name": library_name,
                "fixture_root": str(fixture_root),
                "library_path": library_path,
                "task": task,
            }
            out_path = Path(args.output_json).resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            print(f"  JSON output : {out_path}")

    finally:
        print("[5/5] Cleaning up")
        if lib and isinstance(lib, dict) and lib.get("id"):
            _delete_library(api_base, int(lib["id"]))
        if fixture_root.exists():
            shutil.rmtree(fixture_root, ignore_errors=True)


def parse_args():
    parser = argparse.ArgumentParser(description="Benchmark library scan throughput via API.")
    parser.add_argument("--api-base", default="http://localhost:8000", help="API base URL")
    parser.add_argument("--files", type=int, default=300, help="Number of synthetic files")
    parser.add_argument("--file-size-kb", type=int, default=4, help="Size of each synthetic file in KB")
    parser.add_argument("--host-media-root", default="./media", help="Host media root mounted into container")
    parser.add_argument("--container-media-root", default="/media", help="Container path corresponding to host media root")
    parser.add_argument("--fixture-root", default="./media/.benchmark", help="Root directory for temporary fixture")
    parser.add_argument("--timeout-sec", type=int, default=900, help="Timeout waiting for scan completion")
    parser.add_argument("--poll-interval", type=float, default=1.0, help="Task polling interval in seconds")
    parser.add_argument("--output-json", default="", help="Optional path to write JSON result")
    return parser.parse_args()


if __name__ == "__main__":
    run_benchmark(parse_args())
