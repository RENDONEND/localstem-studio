"""Ejecución de motores IA en proceso hijo (plan R9: aislamiento + cancelación)."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

_PCT = re.compile(r"(\d{1,3})\s*%")
_PCT_BARS = re.compile(r"(\d{1,3})\s*/\s*(\d{1,3})\b")


def run_separation(
    cmd: list[str],
    *,
    title: str,
    cancel_flag: Any,
    on_progress: Callable[[float, str], None],
    env: dict[str, str] | None = None,
) -> None:
    """Ejecuta `cmd`, emite progreso parseando porcentajes, y cancela (termina) bajo demanda."""
    base_env = dict(os.environ)
    if env:
        base_env.update(env)
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, env=base_env,
    )
    drained: list[str] = []
    cancelled = False

    def _maybe_progress(line: str) -> None:
        m = _PCT.search(line)
        if m:
            on_progress(max(0.0, min(1.0, float(m.group(1)) / 100.0)), line.strip()[:80])
            return
        m = _PCT_BARS.search(line)
        if m and float(m.group(2)) > 0:
            on_progress(float(m.group(1)) / float(m.group(2)), line.strip()[:80])

    def drain() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            drained.append(line)
            _maybe_progress(line)

    def guard() -> None:
        nonlocal cancelled
        while proc.poll() is None:
            if cancel_flag is not None and cancel_flag.is_set():
                cancelled = True
                proc.terminate()
                return
            time.sleep(0.2)
        if proc.poll() is not None and cancel_flag is not None and cancel_flag.is_set():
            cancelled = True
            proc.terminate()

    td = threading.Thread(target=drain, daemon=True)
    tg = threading.Thread(target=guard, daemon=True)
    td.start()
    tg.start()
    try:
        proc.wait(timeout=24 * 3600)
    finally:
        td.join(timeout=5)
        tg.join(timeout=5)
    if cancelled:
        raise InterruptedError("cancelado")
    if proc.returncode != 0:
        tail = "".join(drained[-8:])
        raise RuntimeError(f"{title} falló (exit {proc.returncode}): {tail[:400]}")