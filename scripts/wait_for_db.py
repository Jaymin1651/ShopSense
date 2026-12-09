"""Wait until the database accepts connections (used by the container start command).

On a first cloud deploy the database is often still starting when the API container starts, and its host name
may not resolve yet. Without this wait the migrations fail, the container exits and the platform restarts it.

    python -m scripts.wait_for_db            # waits up to DB_WAIT_SECONDS (default 300)
"""
import os
import sys
import time

from sqlalchemy import text

from app.database import engine


def main() -> int:
    limit = float(os.getenv('DB_WAIT_SECONDS', '300'))
    start, attempt = time.monotonic(), 0
    while True:
        attempt += 1
        try:
            with engine.connect() as conn:
                conn.execute(text('SELECT 1'))
            print(f'wait_for_db: database ready after {attempt} attempt(s)', flush=True)
            return 0
        except Exception as exc:  # DNS not ready, connection refused, database starting up
            waited = time.monotonic() - start
            reason = str(exc).splitlines()[0][:160]
            if waited >= limit:
                print(f'wait_for_db: database not reachable after {waited:.0f} s: {reason}', flush=True)
                return 1
            print(f'wait_for_db: waiting for the database ({waited:.0f} s): {reason}', flush=True)
            time.sleep(5)


if __name__ == '__main__':
    sys.exit(main())
