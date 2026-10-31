from __future__ import annotations

import asyncio
import logging
import multiprocessing
import shutil
import time
import uuid
from pathlib import Path

from app.audio import utils
from app.jobs.pipeline import PipelineError, run_pipeline, sha256_file
from app.storage.store import Store

log = logging.getLogger(__name__)


def _cleanup_intermediates(job_dir: Path) -> None:
    """Borra intermedios de un trabajo cancelado (DoD Fase 1)."""
    for sub in ("input", "stems", "peaks", "exports"):
        shutil.rmtree(job_dir / sub, ignore_errors=True)


class EventHub:
    """Reenvía eventos a suscriptores WebSocket."""

    def __init__(self):
        self.subscribers: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subscribers.discard(q)

    async def broadcast(self, event: dict) -> None:
        for q in list(self.subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass


class JobManager:
    """Cola en proceso, un worker pesado a la vez, cancelación cooperativa."""

    def __init__(self, store: Store, data_dir: Path, models_dir: Path | None = None,
                 ttl_hours: float = 24.0):
        self.store = store
        self.data_dir = data_dir
        self.models_dir = models_dir or data_dir / "models"
        self.ttl_hours = ttl_hours
        self.events = EventHub()
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._worker_task: asyncio.Task | None = None
        self._janitor_task: asyncio.Task | None = None
        self._cancel: dict[str, multiprocessing.Event] = {}
        self._pending_err: dict[str, str] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._log_dir = self.data_dir / "logs"
        self._log_dir.mkdir(parents=True, exist_ok=True)

    def _log(self, job_id: str, msg: str) -> None:
        try:
            log_path = self._log_dir / f"{job_id}.log"
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            with log_path.open("a", encoding="utf-8") as f:
                f.write(f"[{ts}] {msg}\n")
        except Exception:
            pass

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        if self._worker_task is None:
            self._worker_task = asyncio.create_task(self._worker())
        if self._janitor_task is None:
            self._janitor_task = asyncio.create_task(self._janitor())

    async def stop(self) -> None:
        if self._worker_task is not None:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except (asyncio.CancelledError, RuntimeError):
                pass
            self._worker_task = None
        if self._janitor_task is not None:
            self._janitor_task.cancel()
            try:
                await self._janitor_task
            except (asyncio.CancelledError, RuntimeError):
                pass
            self._janitor_task = None
        self._loop = None

    async def _worker(self) -> None:
        while True:
            job_id = await self._queue.get()
            await self._process(job_id)
            self._queue.task_done()

    async def _janitor(self) -> None:
        # TTL automático: borra trabajos expirados (plan §5, Fase 4).
        while True:
            try:
                await asyncio.sleep(60)
                cutoff = time.time() - (self.ttl_hours * 3600)
                for job_id in self.store.purge_expired(cutoff):
                    shutil.rmtree(self.data_dir / "jobs" / job_id, ignore_errors=True)
            except asyncio.CancelledError:
                return
            except Exception as exc:  # noqa: BLE001
                log.warning("janitor: %s", exc)

    def _emit(self, job_id: str, pct: float, message: str) -> None:
        # se llama desde un hilo (asyncio.to_thread); programar en el loop principal
        if self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(
            self.events.broadcast({"type": "progress", "job_id": job_id, "pct": round(pct, 1), "message": message}),
            self._loop,
        )

    async def _process(self, job_id: str) -> None:
        job = self.store.get_job(job_id)
        if job is None or job["state"] in ("done", "cancelled", "error"):
            return
        job_dir = self.data_dir / "jobs" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        self._log(job_id, "Job iniciado")
        input_dir = job_dir / "input"
        files = list(input_dir.iterdir()) if input_dir.exists() else []
        if not files:
            self.store.update_job(job_id, state="error", error_code="NO_INPUT")
            self._log(job_id, "Error: NO_INPUT")
            return
        input_path = next((p for p in files if p.is_file()), None)
        if input_path is None:
            self.store.update_job(job_id, state="error", error_code="NO_INPUT")
            return

        cancel_event = multiprocessing.Event()
        self._cancel[job_id] = cancel_event
        self._log(job_id, f"Preset={job.get('preset')}")
        try:
            analysis = await asyncio.to_thread(
                run_pipeline,
                store=self.store,
                job_id=job_id,
                input_path=input_path,
                job_dir=job_dir,
                preset=job.get("preset", "dsp"),
                options=dict(job.get("options", {})),
                cancel_flag=cancel_event,
                emit=self._emit,
            )
            await self._finalize(job_id, job_dir, analysis)
        except InterruptedError:
            self.store.update_job(job_id, state="cancelled", stage="cancelled")
            self._log(job_id, "Cancelado por usuario")
            await self._bc({"type": "cancelled", "job_id": job_id, "message": "Cancelado por el usuario"})
            _cleanup_intermediates(job_dir)
        except PipelineError as e:
            self.store.update_job(job_id, state="error", error_code=e.code)
            self._log(job_id, f"Error pipeline {e.code}: {e.message}")
            await self._bc({"type": "error", "job_id": job_id, "code": e.code, "message": e.message})
        except Exception as e:  # noqa: BLE001
            self.store.update_job(job_id, state="error", error_code="INTERNAL")
            self._log(job_id, f"Error interno: {e}")
            await self._bc({"type": "error", "job_id": job_id, "code": "INTERNAL", "message": str(e)})
        finally:
            self._cancel.pop(job_id, None)

    async def _finalize(self, job_id: str, job_dir: Path, analysis: dict) -> None:
        rows = self.store.list_stems(job_id)
        out_dir = job_dir / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        zip_path = job_dir / "download.zip"
        shutil.rmtree(zip_path, ignore_errors=True)
        utils.export_zip(job_dir, zip_path, analysis)
        self.store.update_job(job_id, state="done", stage="done", pct=100)
        await self._bc(
            {
                "type": "done",
                "job_id": job_id,
                "stems": [r["name"] for r in rows],
                "download": f"/api/jobs/{job_id}/download.zip",
            }
        )

    async def _bc(self, event: dict) -> None:
        if self._loop is not None:
            await self.events.broadcast(event)

    # ---- operaciones (llamadas desde la API, en el loop principal) ----
    def create_job(self, *, filename: str, data: bytes, preset: str, options: dict) -> str:
        job_id = f"j_{uuid.uuid4().hex[:10]}"
        job_options = dict(options)
        job_options.setdefault("models_dir", str(self.models_dir))
        self.store.create_job(job_id, preset, job_options, title=Path(filename).stem)
        job_dir = self.data_dir / "jobs" / job_id
        (job_dir / "input").mkdir(parents=True, exist_ok=True)
        safe = Path(filename).name
        input_path = job_dir / "input" / safe
        input_path.write_bytes(data)
        self.store.save_track(
            track_id=f"t_{job_id}",
            job_id=job_id,
            filename=safe,
            title=Path(filename).stem,
            artist="",
            duration_s=0.0,
            sample_rate=0,
            channels=0,
            sha256=sha256_file(job_dir / "input" / safe),
        )
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, job_id)
        return job_id

    def cancel_job(self, job_id: str) -> bool:
        ev = self._cancel.get(job_id)
        if ev is None:
            return False
        ev.set()
        return True

    def delete_job(self, job_id: str) -> None:
        self.store.delete_job(job_id)
        shutil.rmtree(self.data_dir / "jobs" / job_id, ignore_errors=True)