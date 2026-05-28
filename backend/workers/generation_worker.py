import queue
import threading
import time
from datetime import datetime, timezone

from database import SessionLocal
from models import Generation, GenerationStatus
from providers import get_provider_by_name


class GenerationWorker:
    def __init__(self):
        self._queue: queue.Queue = queue.Queue()
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self, timeout: int = 30):
        self._running = False
        if self._thread:
            self._thread.join(timeout=timeout)

    def enqueue(self, generation_id: str, provider_name: str, delay_seconds: int = 0):
        poll_at = time.time() + delay_seconds
        self._queue.put((generation_id, provider_name, poll_at))

    def _run_loop(self):
        while self._running:
            try:
                item = self._queue.get(timeout=1.0)
            except queue.Empty:
                continue
            gen_id, provider_name, poll_at = item
            if time.time() < poll_at:
                self._queue.put(item)
                continue
            try:
                self._process(gen_id, provider_name)
            except Exception as e:
                # Mark as failed in DB if something goes wrong
                db = SessionLocal()
                try:
                    gen = db.query(Generation).filter(Generation.id == gen_id).first()
                    if gen and gen.status in (GenerationStatus.pending, GenerationStatus.processing):
                        gen.status = GenerationStatus.failed
                        gen.error_message = str(e)[:500]
                        db.commit()
                except Exception:
                    db.rollback()
                finally:
                    db.close()

    def _process(self, gen_id: str, provider_name: str):
        db = SessionLocal()
        try:
            gen = db.query(Generation).filter(Generation.id == gen_id).first()
            if not gen or gen.status not in (GenerationStatus.pending, GenerationStatus.processing):
                return

            provider = get_provider_by_name(provider_name)
            if not provider:
                gen.status = GenerationStatus.failed
                gen.error_message = f"Provider '{provider_name}' not found"
                db.commit()
                return

            # Update to processing if still pending
            if gen.status == GenerationStatus.pending:
                gen.status = GenerationStatus.processing
                gen.progress = 10
                db.commit()

            # Query task status from provider
            result = provider.query_task(gen.external_task_id)

            if result is None:
                # Still processing - re-enqueue with delay
                gen.progress = min((gen.progress or 0) + 10, 90)
                db.commit()
                self.enqueue(gen_id, provider_name, delay_seconds=10)

            elif result.video_url:
                # Completed successfully
                gen.status = GenerationStatus.completed
                gen.video_url = result.video_url
                gen.duration = result.duration
                gen.progress = 100
                gen.video_url_fetched_at = datetime.now(timezone.utc)
                gen.user.total_generated += 1
                db.commit()

            elif result.error_message:
                # Failed at provider level
                gen.status = GenerationStatus.failed
                gen.error_message = result.error_message
                db.commit()
            else:
                # Unknown/ambiguous response
                gen.status = GenerationStatus.failed
                gen.error_message = "Provider returned ambiguous result"
                db.commit()

        except Exception as e:
            db.rollback()
            try:
                gen = db.query(Generation).filter(Generation.id == gen_id).first()
                if gen:
                    gen.status = GenerationStatus.failed
                    gen.error_message = str(e)[:500]
                    db.commit()
            except Exception:
                db.rollback()
        finally:
            db.close()
