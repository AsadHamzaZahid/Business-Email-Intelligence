import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.models.email import Email
from backend.models.email_analysis_job import EmailAnalysisJob
from backend.services.email_intelligence_persistence import (
    persist_email_intelligence,
)
from backend.services.email_processing_service import (
    analyze_email_for_email,
)

logger = logging.getLogger(__name__)

LEASE_SECONDS = 300
RETRY_DELAYS_SECONDS = {
    1: 30,
    2: 120,
}
MAX_DATABASE_BACKOFF_SECONDS = 30


def utc_now() -> datetime:
    return datetime.now(timezone.utc)




def _normalize_datetime(value: datetime | None) -> datetime | None:
    """Normalize datetimes to UTC for reliable SQLite/PostgreSQL comparisons."""
    if value is None:
        return None

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def recover_expired_jobs(db: Session) -> int:
    now = utc_now()

    statement = (
        select(EmailAnalysisJob)
        .where(
            EmailAnalysisJob.status == "processing",
            EmailAnalysisJob.locked_until.is_not(None),
            EmailAnalysisJob.locked_until <= now,
        )
        .with_for_update(skip_locked=True)
    )

    jobs = db.execute(statement).scalars().all()
    recovered = 0

    for job in jobs:
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.last_error = "Worker lease expired after maximum attempts."
            job.next_retry_at = None
        else:
            job.status = "pending"
            job.next_retry_at = now
            job.last_error = "Previous worker lease expired."

        job.locked_at = None
        job.locked_until = None
        job.updated_at = now
        recovered += 1

    if recovered:
        db.commit()

    return recovered


def claim_next_job(db: Session) -> tuple[UUID, datetime] | None:
    """
    Returns (job_id, claim_token).

    locked_at is the stable ownership token.
    locked_until is the renewable lease expiry.
    """

    now = utc_now()

    statement = (
        select(EmailAnalysisJob)
        .where(
            EmailAnalysisJob.status == "pending",
            EmailAnalysisJob.attempts < EmailAnalysisJob.max_attempts,
            or_(
                EmailAnalysisJob.next_retry_at.is_(None),
                EmailAnalysisJob.next_retry_at <= now,
            ),
        )
        .order_by(
            EmailAnalysisJob.priority.desc(),
            EmailAnalysisJob.created_at.asc(),
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    job = db.execute(statement).scalars().first()

    if job is None:
        db.rollback()
        return None

    claim_token = now
    lease_until = now + timedelta(seconds=LEASE_SECONDS)

    result = db.execute(
        update(EmailAnalysisJob)
        .where(
            EmailAnalysisJob.id == job.id,
            EmailAnalysisJob.status == "pending",
            EmailAnalysisJob.attempts < EmailAnalysisJob.max_attempts,
        )
        .values(
            status="processing",
            attempts=EmailAnalysisJob.attempts + 1,
            locked_at=claim_token,
            locked_until=lease_until,
            started_at=now,
            updated_at=now,
        )
    )

    if result.rowcount != 1:
        db.rollback()
        return None

    job_id = job.id
    db.commit()

    return job_id, claim_token


def renew_job_lease(
    session_factory: sessionmaker,
    job_id: UUID,
    claim_token: datetime,
) -> bool:
    now = utc_now()
    new_expiry = now + timedelta(seconds=LEASE_SECONDS)

    with session_factory() as db:
        result = db.execute(
            update(EmailAnalysisJob)
            .where(
                EmailAnalysisJob.id == job_id,
                EmailAnalysisJob.status == "processing",
                EmailAnalysisJob.locked_at == claim_token,
                EmailAnalysisJob.locked_until > now,
            )
            .values(
                locked_until=new_expiry,
                updated_at=now,
            )
        )
        db.commit()

        return result.rowcount == 1


def _heartbeat_loop(
    session_factory: sessionmaker,
    job_id: UUID,
    claim_token: datetime,
    stop_event: threading.Event,
    interval: float,
) -> None:
    while not stop_event.wait(interval):
        try:
            renewed = renew_job_lease(
                session_factory,
                job_id,
                claim_token,
            )

            if not renewed:
                logger.warning(
                    "Worker could not renew lease; ownership may be lost "
                    "(job_id=%s).",
                    job_id,
                )
                return

        except Exception:
            logger.exception(
                "Lease heartbeat failed (job_id=%s).",
                job_id,
            )


def _complete_claimed_job(
    session_factory: sessionmaker,
    job_id: UUID,
    claim_token: datetime,
) -> bool:
    """
    Perform inference outside a transaction.

    Then open a short transaction, verify ownership, persist intelligence,
    and complete the job atomically.
    """

    result = analyze_email_for_email(
        session_factory=session_factory,
        email_id=_get_email_id(session_factory, job_id),
    )

    now = utc_now()

    with session_factory() as db:
        job = db.execute(
            select(EmailAnalysisJob)
            .where(EmailAnalysisJob.id == job_id)
            .with_for_update()
        ).scalar_one_or_none()

        if job is None:
            db.rollback()
            return False

        if (
            job.status != "processing"
            or _normalize_datetime(job.locked_at) != _normalize_datetime(claim_token)
            or job.locked_until is None
            or _normalize_datetime(job.locked_until) <= _normalize_datetime(now)
        ):
            db.rollback()
            return False

        email = db.get(Email, job.email_id)

        if email is None:
            raise ValueError(
                "The email associated with this job no longer exists."
            )

        if email.intelligence is None:
            if result is None:
                raise RuntimeError(
                    "Analysis result is missing for an unanalyzed email."
                )

            persist_email_intelligence(
                session=db,
                email_id=email.id,
                result=result,
            )

        completion = db.execute(
            update(EmailAnalysisJob)
            .where(
                EmailAnalysisJob.id == job_id,
                EmailAnalysisJob.status == "processing",
                EmailAnalysisJob.locked_at == claim_token,
                EmailAnalysisJob.locked_until > utc_now(),
            )
            .values(
                status="completed",
                completed_at=utc_now(),
                updated_at=utc_now(),
                locked_at=None,
                locked_until=None,
                next_retry_at=None,
                last_error=None,
            )
        )

        if completion.rowcount != 1:
            db.rollback()
            return False

        db.commit()
        return True


def _get_email_id(
    session_factory: sessionmaker,
    job_id: UUID,
) -> UUID:
    """
    Fetch only the email identifier in a short-lived session.
    """

    with session_factory() as db:
        job = db.get(EmailAnalysisJob, job_id)

        if job is None:
            raise ValueError("Analysis job no longer exists.")

        return job.email_id


def _record_failure(
    session_factory: sessionmaker,
    job_id: UUID,
    claim_token: datetime,
    exception: Exception,
) -> None:
    now = utc_now()

    with session_factory() as db:
        job = db.execute(
            select(EmailAnalysisJob)
            .where(
                EmailAnalysisJob.id == job_id,
                EmailAnalysisJob.status == "processing",
                EmailAnalysisJob.locked_at == claim_token,
                EmailAnalysisJob.locked_until > now,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if job is None:
            db.rollback()
            return

        job.last_error = (
            f"{type(exception).__name__}: analysis attempt failed."
        )[:500]
        job.locked_at = None
        job.locked_until = None
        job.updated_at = now

        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.next_retry_at = None
        else:
            delay = RETRY_DELAYS_SECONDS.get(
                job.attempts,
                RETRY_DELAYS_SECONDS[2],
            )
            job.status = "pending"
            job.next_retry_at = now + timedelta(seconds=delay)

        db.commit()


class EmailAnalysisWorker:
    def __init__(
        self,
        session_factory: sessionmaker,
        poll_interval: float = 2.0,
    ):
        if poll_interval <= 0:
            raise ValueError("poll_interval must be positive.")

        self.session_factory = session_factory
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        """
        Stop future claims. An active job is allowed to finish.
        """
        self._stop_event.set()

    def run_once(self) -> bool:
        if self._stop_event.is_set():
            return False

        with self.session_factory() as db:
            recover_expired_jobs(db)
            claimed = claim_next_job(db)

        if claimed is None:
            return False

        job_id, claim_token = claimed
        stop_heartbeat = threading.Event()
        heartbeat_interval = max(0.1, LEASE_SECONDS / 3)

        heartbeat = threading.Thread(
            target=_heartbeat_loop,
            args=(
                self.session_factory,
                job_id,
                claim_token,
                stop_heartbeat,
                heartbeat_interval,
            ),
            name=f"email-job-heartbeat-{job_id}",
            daemon=True,
        )
        heartbeat.start()

        try:
            completed = _complete_claimed_job(
                self.session_factory,
                job_id,
                claim_token,
            )

            if completed:
                logger.info("Email analysis job completed: %s", job_id)
            else:
                logger.warning(
                    "Email analysis job lost its lease: %s",
                    job_id,
                )

        except Exception as exc:
            logger.exception(
                "Email analysis job failed (job_id=%s, type=%s)",
                job_id,
                type(exc).__name__,
            )

            stop_heartbeat.set()
            heartbeat.join()

            _record_failure(
                self.session_factory,
                job_id,
                claim_token,
                exc,
            )
            return True

        finally:
            stop_heartbeat.set()
            heartbeat.join()

        return True

    def run_forever(self) -> None:
        logger.info(
            "Email analysis worker started (poll_interval=%s seconds).",
            self.poll_interval,
        )

        consecutive_errors = 0

        while not self._stop_event.is_set():
            try:
                processed = self.run_once()
                consecutive_errors = 0

                if not processed:
                    self._stop_event.wait(self.poll_interval)

            except KeyboardInterrupt:
                logger.info("Email analysis worker stopping.")
                self.request_stop()
                return

            except Exception:
                consecutive_errors += 1
                backoff = min(
                    self.poll_interval * (
                        2 ** min(consecutive_errors, 5)
                    ),
                    MAX_DATABASE_BACKOFF_SECONDS,
                )

                logger.exception(
                    "Worker cycle failed. Retrying in %.1f seconds "
                    "(consecutive failures=%s).",
                    backoff,
                    consecutive_errors,
                )
                self._stop_event.wait(backoff)

        logger.info("Email analysis worker stopped.")


__all__ = [
    "EmailAnalysisWorker",
    "claim_next_job",
    "recover_expired_jobs",
    "renew_job_lease",
]
