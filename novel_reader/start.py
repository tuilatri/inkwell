#!/usr/bin/env python3
"""One-click launcher for Inkwell Novel Reader (backend + frontend).

Double-click start.bat on Windows, or run `python start.py` from anywhere.
Both servers start in their own console; closing this launcher (or pressing
Ctrl+C here) stops both. Child output is mirrored to logs/*.log and the ports
actually used are recorded in drafts/runtime-ports.json (gitignored).
Secrets stay in the untracked .env file.

Ports (A): read BACKEND_PORT / FRONTEND_PORT from novel_reader/.env, so each
checkout can use its own pair instead of fighting over 8000/5173.
Escape hatch (B): `--auto-ports` keeps the configured pair when it is free and
otherwise picks the next free pair, prints the final URLs and records them.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

if os.name == "nt":  # Windows: react to closing the launcher window
    import ctypes
    from ctypes import wintypes

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
LOGS = ROOT / "logs"
DRAFTS = ROOT.parent / "drafts"
PORT_STATE = DRAFTS / "runtime-ports.json"
ENV_FILE = ROOT / ".env"
VENV_PY = BACKEND / ".venv" / "Scripts" / ("python.exe" if os.name == "nt" else "python")
DEFAULT_BACKEND_PORT = 8000
DEFAULT_FRONTEND_PORT = 5173
MAX_PORT_SCAN = 200
MAX_RESTARTS = 5
READY_TIMEOUT = 300  # worst case: a full rescan + FTS rebuild over 25k images

CLOSE_EVENT = threading.Event()
_CONSOLE_HANDLER = None  # keep the ctypes callback alive for the process lifetime


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def tcp_open(port: int, timeout: float = 0.25) -> bool:
    """True if something accepts on 127.0.0.1 or ::1 — Vite binds ::1 first."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            try:
                if sock.connect_ex((host, port)) == 0:
                    return True
            except OSError:
                continue
    return False


def wait_until_ready(backend_port: int, frontend_port: int) -> int:
    """Block until the API answers /health and the dev server accepts connections.

    The first scan after a Docker run (or a fingerprint change) can take ~2
    minutes; opening the browser before that hits Vite's proxy 500. Returns the
    seconds waited so the launcher can report it.
    """
    health_url = f"http://127.0.0.1:{backend_port}/health"
    started = time.monotonic()
    last_report = -10
    while time.monotonic() - started < READY_TIMEOUT:
        elapsed = int(time.monotonic() - started)
        if http_ok(health_url) and tcp_open(frontend_port):
            return elapsed
        if elapsed - last_report >= 10:
            last_report = elapsed
            print(f"... still starting ({elapsed}s): backend scanning / frontend booting")
        time.sleep(0.5)
    return int(time.monotonic() - started)


def read_env_file(path: Path) -> dict[str, str]:
    """Minimal .env parser (no dependency): KEY=VALUE per line, '#' comments."""
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def configured_ports() -> tuple[int, int]:
    env = read_env_file(ENV_FILE)
    backend = _parse_port(env.get("BACKEND_PORT"), "BACKEND_PORT", DEFAULT_BACKEND_PORT)
    frontend = _parse_port(env.get("FRONTEND_PORT"), "FRONTEND_PORT", DEFAULT_FRONTEND_PORT)
    return backend, frontend


def _parse_port(raw: str | None, name: str, default: int) -> int:
    try:
        return int(raw) if raw else default
    except (TypeError, ValueError):
        print(f"[WARN] {name}={raw!r} is not a number - using {default}")
        return default


def port_busy(port: int) -> bool:
    """Check both stacks: a Vite socket on ::1 is still a conflict on 127.0.0.1-only checks."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.25)
            try:
                if sock.connect_ex((host, port)) == 0:
                    return True
            except OSError:
                continue
    return False


def next_free_port(start: int) -> int:
    for port in range(start, min(start + MAX_PORT_SCAN, 65535) + 1):
        if not port_busy(port):
            return port
    raise RuntimeError(f"no free port found in {start}..{start + MAX_PORT_SCAN}")


def resolve_ports(backend: int, frontend: int, auto: bool) -> tuple[int, int, list[str]]:
    """Keep the configured pair unless --auto-ports is given and it is taken."""
    if not auto:
        return backend, frontend, []
    shifts: list[str] = []
    if port_busy(backend):
        chosen = next_free_port(backend)
        shifts.append(f"backend {backend} -> {chosen}")
        backend = chosen
    if port_busy(frontend):
        chosen = next_free_port(frontend)
        shifts.append(f"frontend {frontend} -> {chosen}")
        frontend = chosen
    return backend, frontend, shifts


def write_port_state(backend: int, frontend: int) -> None:
    DRAFTS.mkdir(exist_ok=True)
    PORT_STATE.write_text(json.dumps({"backend": backend, "frontend": frontend}), encoding="utf-8")


def hold_window() -> None:
    """Keep the double-clicked window open long enough to read an error."""
    if os.name == "nt" and sys.stdin is not None and sys.stdin.isatty():
        try:
            input("Press Enter to close...")
        except EOFError:
            pass


def stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.killpg(os.getpgid(proc.pid), 15)
        except (ProcessLookupError, PermissionError):
            proc.terminate()


def spawn(cmd: list[str], cwd: Path, log: Path, extra_env: dict[str, str]) -> subprocess.Popen:
    """Start one child in its own console with output mirrored to a log file."""
    LOGS.mkdir(exist_ok=True)
    handle = log.open("a", encoding="utf-8", buffering=1)
    env = os.environ.copy()
    env.update(extra_env)
    kwargs = {"cwd": str(cwd), "env": env,
              "stdout": handle, "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    try:
        return subprocess.Popen(cmd, **kwargs)
    finally:
        handle.close()  # the child owns a duplicated handle


def make_worker(label: str, cmd: list[str], cwd: Path, env: dict[str, str]) -> dict:
    log = LOGS / f"{label}.log"
    return {"label": label, "cmd": cmd, "cwd": cwd, "env": env, "log": log,
            "proc": spawn(cmd, cwd, log, env), "restarts": 0}


def install_close_handler() -> None:
    """Flag window close / logoff only - never call subprocess from this thread."""
    global _CONSOLE_HANDLER
    if os.name != "nt":
        return

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    def on_console_event(event: int) -> bool:
        # 0=Ctrl+C, 1=Ctrl+Break, 2=window close, 5=logoff/shutdown.
        # Windows' default handler terminates the process immediately on these
        # (0xC000013A) and skips `finally`, orphaning the children. Swallow them
        # here and let the main loop exit cleanly with cleanup.
        if event in (0, 1, 2, 5):
            CLOSE_EVENT.set()
            return True
        return False

    _CONSOLE_HANDLER = on_console_event
    ctypes.windll.kernel32.SetConsoleCtrlHandler(_CONSOLE_HANDLER, True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--auto-ports", action="store_true",
                        help="use the configured ports and pick the next free pair instead "
                             "of failing when they are busy")
    args = parser.parse_args()

    problems: list[str] = []
    if not VENV_PY.is_file():
        problems.append(f"Missing backend venv: {VENV_PY}")
    if not (FRONTEND / "node_modules").is_dir():
        problems.append(f"Frontend deps missing - run: npm ci  (in {FRONTEND})")
    if problems:
        print("Cannot start Inkwell Novel Reader:\n  - " + "\n  - ".join(problems))
        hold_window()
        return 1

    wanted_backend, wanted_frontend = configured_ports()
    try:
        backend_port, frontend_port, shifts = resolve_ports(
            wanted_backend, wanted_frontend, args.auto_ports)
    except RuntimeError as error:
        print(f"Cannot start Inkwell Novel Reader:\n  - {error}")
        hold_window()
        return 1

    if not args.auto_ports:
        for port, label in ((backend_port, "backend"), (frontend_port, "frontend")):
            if port_busy(port):
                problems.append(
                    f"Port {port} already in use ({label}). Re-run with --auto-ports or set "
                    f"BACKEND_PORT/FRONTEND_PORT in {ENV_FILE.name}.")
    if problems:
        print("Cannot start Inkwell Novel Reader:\n  - " + "\n  - ".join(problems))
        hold_window()
        return 1

    front_url = f"http://localhost:{frontend_port}"
    back_url = f"http://localhost:{backend_port}"
    # Both children must agree, or Vite proxies /api to the wrong server and
    # the browser blocks CORS: set env (env wins over .env for the child).
    port_env = {
        "BACKEND_PORT": str(backend_port),
        "FRONTEND_PORT": str(frontend_port),
        "CORS_ORIGINS": front_url,
    }
    workers: list[dict] = []
    try:
        # No --reload: on Windows uvicorn's reloader sends CTRL_C_EVENT to the
        # whole console and restarts the app, which can close the child's tab.
        workers.append(make_worker(
            "backend",
            [str(VENV_PY), "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(backend_port)],
            BACKEND, port_env,
        ))
        npm = "npm.cmd" if os.name == "nt" else "npm"
        workers.append(make_worker(
            "frontend", [shutil.which(npm) or npm, "run", "dev"], FRONTEND, port_env
        ))
        install_close_handler()
        # Record only after both children started, so a crash leaves no stale state.
        write_port_state(backend_port, frontend_port)

        print(f"Inkwell Novel Reader starting...\n  frontend: {front_url}\n  backend:  {back_url}")
        if shifts:
            print("Ports shifted by --auto-ports: " + ", ".join(shifts))
        print(f"Logs: {LOGS / 'backend.log'} , {LOGS / 'frontend.log'}  |  ports: {PORT_STATE}")
        print("Close this window (or press Ctrl+C) to stop both servers.")
        if CLOSE_EVENT.is_set():
            return 0

        ready_seconds = wait_until_ready(backend_port, frontend_port)
        if CLOSE_EVENT.is_set():
            return 0
        if ready_seconds >= READY_TIMEOUT:
            print(f"[WARN] not ready after {READY_TIMEOUT}s - check {LOGS} (opening anyway)")
        else:
            print(f"Ready in {ready_seconds}s.")
        if not args.no_browser:
            webbrowser.open(front_url)

        # Supervise: a crashed child is restarted; only a real close request or
        # exhausting the restart budget ends the launcher. No silent timeouts.
        while not CLOSE_EVENT.is_set():
            for worker in workers:
                proc = worker["proc"]
                if proc.poll() is None or CLOSE_EVENT.is_set():
                    continue
                label, log = worker["label"], worker["log"]
                if worker["restarts"] >= MAX_RESTARTS:
                    print(f"[ERROR] {label} keeps exiting (code {proc.returncode}) after "
                          f"{MAX_RESTARTS} restarts - see {log}")
                    return 1
                worker["restarts"] += 1
                print(f"[WARN] {label} exited with code {proc.returncode} - "
                      f"restarting ({worker['restarts']}/{MAX_RESTARTS}), log: {log}")
                CLOSE_EVENT.wait(2)
                if CLOSE_EVENT.is_set():
                    break
                worker["proc"] = spawn(worker["cmd"], worker["cwd"], log, worker["env"])
            CLOSE_EVENT.wait(0.5)
        return 0
    except KeyboardInterrupt:
        print("\nStopping both servers...")
        return 0
    finally:
        for worker in workers:
            stop(worker["proc"])


if __name__ == "__main__":
    sys.exit(main())