import logging
import os
import signal

from backend.database.connection import SessionLocal
from backend.services.email_analysis_worker import EmailAnalysisWorker


def main() -> None:
    logging.basicConfig(
        level=os.getenv("WINGMATE_WORKER_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    poll_interval = float(
        os.getenv("WINGMATE_WORKER_POLL_SECONDS", "2")
    )

    if poll_interval <= 0:
        raise ValueError(
            "WINGMATE_WORKER_POLL_SECONDS must be positive."
        )

    worker = EmailAnalysisWorker(
        session_factory=SessionLocal,
        poll_interval=poll_interval,
    )

    def handle_shutdown(signum, frame):
        logging.getLogger(__name__).info(
            "Received shutdown signal %s.", signum
        )
        worker.request_stop()

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    worker.run_forever()


if __name__ == "__main__":
    main()
