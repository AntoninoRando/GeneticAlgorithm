"""Commands the app runs: one ``Job`` per command, its output kept in a file.

A job is an ordinary command line built by ``menu.py`` (the app never runs a
command string the browser sent).  Its record and output are kept under
``metrics/app/`` (``<id>.json`` and ``<id>.log``), so the history survives a
restart of the app and a run can be read again later.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

RUNNING, FINISHED, FAILED, STOPPED, INTERRUPTED = (
    "running", "finished", "failed", "stopped", "interrupted")


class Job:
    def __init__(self, store: "JobStore", ident: str, kind: str, title: str,
                 command: List[str], info: Optional[dict] = None):
        self.store, self.id, self.kind, self.title = store, ident, kind, title
        self.command = list(command)
        self.info = dict(info or {})
        self.status = RUNNING
        self.returncode: Optional[int] = None
        self.started = time.time()
        self.ended: Optional[float] = None
        self.process: Optional[subprocess.Popen] = None
        self._stop_requested = False
        self.log_path = store.folder / f"{ident}.log"
        self.record_path = store.folder / f"{ident}.json"

    # ── record ──────────────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title,
                "command": self.command, "info": self.info, "status": self.status,
                "returncode": self.returncode, "started": self.started, "ended": self.ended,
                "pid": self.process.pid if self.process else None}

    def save(self) -> None:
        tmp = self.record_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, self.record_path)

    # ── running ─────────────────────────────────────────────────────────────
    def start(self, real_command: Sequence[str], cwd: Path, env: Dict[str, str]) -> None:
        self.save()
        log = self.log_path.open("wb")
        log.write(("$ " + " ".join(self.command) + "\n").encode())
        log.flush()
        kwargs = {}
        if os.name == "posix":
            kwargs["start_new_session"] = True          # its own process group, for stop()
        else:
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        try:
            self.process = subprocess.Popen(list(real_command), cwd=str(cwd), env=env,
                                            stdout=log, stderr=subprocess.STDOUT,
                                            stdin=subprocess.DEVNULL, **kwargs)
        except OSError as exc:
            log.write(f"\nCould not start: {exc}\n".encode())
            log.close()
            self._finish(127)
            return
        log.close()                                      # the child holds its own handle
        self.save()
        threading.Thread(target=self._wait, daemon=True).start()

    def _wait(self) -> None:
        code = self.process.wait()
        self._finish(code)

    def _finish(self, code: int) -> None:
        self.returncode = code
        self.ended = time.time()
        if self._stop_requested:
            self.status = STOPPED
        else:
            self.status = FINISHED if code == 0 else FAILED
        took = self.ended - self.started
        with self.log_path.open("ab") as log:
            log.write(f"\n[app] {self.status} after {took:.1f} s (exit code {code})\n".encode())
        self.save()

    def stop(self) -> None:
        """Ctrl-C first (main.py and the experiment scripts stop cleanly on
        it), then terminate, then kill."""
        if self.status != RUNNING or self.process is None:
            return
        self._stop_requested = True
        threading.Thread(target=self._escalate, daemon=True).start()

    def _escalate(self) -> None:
        steps = [(signal.SIGINT, 5.0), (signal.SIGTERM, 5.0)] if os.name == "posix" else []
        for sig, wait in steps:
            if self.process.poll() is not None:
                return
            try:
                os.killpg(self.process.pid, sig)
            except (ProcessLookupError, PermissionError):
                return
            try:
                self.process.wait(timeout=wait)
                return
            except subprocess.TimeoutExpired:
                continue
        if self.process.poll() is None:
            self.process.kill()

    def read_log(self, offset: int = 0, limit: int = 256 * 1024) -> Dict[str, object]:
        try:
            size = self.log_path.stat().st_size
            with self.log_path.open("rb") as handle:
                if offset < 0:                          # the last `limit` bytes
                    offset = max(0, size - limit)
                handle.seek(offset)
                data = handle.read(limit)
        except OSError:
            return {"text": "", "offset": offset, "size": 0}
        return {"text": data.decode("utf-8", "replace"), "offset": offset + len(data),
                "size": size}


class JobStore:
    """All jobs: the ones started since the app runs and the ones on disk."""

    def __init__(self, root: Path, folder: Optional[Path] = None, python: str = sys.executable):
        self.root = Path(root)
        self.folder = Path(folder) if folder else self.root / "metrics" / "app"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.python = python
        self.jobs: Dict[str, Job] = {}
        self.lock = threading.Lock()
        self._load()

    def _load(self) -> None:
        for path in sorted(self.folder.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            job = Job(self, data["id"], data.get("kind", ""), data.get("title", ""),
                      data.get("command", []), data.get("info"))
            job.status = data.get("status", FINISHED)
            job.returncode, job.started, job.ended = (
                data.get("returncode"), data.get("started", 0), data.get("ended"))
            if job.status == RUNNING:                    # the app was closed while it ran
                job.status = INTERRUPTED
            self.jobs[job.id] = job

    def new_id(self, kind: str) -> str:
        base = f"{kind}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        ident, n = base, 2
        with self.lock:
            while ident in self.jobs or (self.folder / f"{ident}.json").exists():
                ident, n = f"{base}_{n}", n + 1
        return ident

    def environment(self) -> Dict[str, str]:
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"                    # live output from Python
        env.setdefault("PYTHONIOENCODING", "utf-8")
        return env

    def real_command(self, command: Sequence[str]) -> List[str]:
        """The command as it is executed: ``python3`` becomes the Python the
        app runs under, and on Linux ``stdbuf -oL`` makes the C++ part print
        line by line (std::cout is block-buffered when it writes to a file)."""
        real = [self.python if token == "python3" else token for token in command]
        stdbuf = shutil.which("stdbuf") if os.name == "posix" else None
        return ([stdbuf, "-oL", "-eL"] if stdbuf else []) + real

    def start(self, kind: str, title: str, command: List[str], info: Optional[dict] = None,
              ident: Optional[str] = None) -> Job:
        job = Job(self, ident or self.new_id(kind), kind, title, command, info)
        with self.lock:
            self.jobs[job.id] = job
        job.start(self.real_command(command), self.root, self.environment())
        return job

    def get(self, ident: str) -> Optional[Job]:
        return self.jobs.get(ident)

    def list(self) -> List[dict]:
        return sorted((job.to_dict() for job in self.jobs.values()),
                      key=lambda d: d["started"] or 0, reverse=True)

    def running(self) -> List[Job]:
        return [job for job in self.jobs.values() if job.status == RUNNING]

    def stop_all(self) -> None:
        for job in self.running():
            job.stop()
