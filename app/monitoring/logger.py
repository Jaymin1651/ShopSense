"""Logging for the API, workflows and scripts.

* ``logs/shopsense.log``: everything at LOG_LEVEL and above, rotated at 5 MB, 5 files kept.
* ``logs/access.log``: one line per API request (method, path, status, ms, user role).
* Console: same as shopsense.log, so container platforms (Docker, Render) collect it.

Lines are ``key=value`` so they are easy to grep and to load into a log tool.
Tokens, passwords and query strings are never logged.
"""
from __future__ import annotations

import logging
import os
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.config import settings

FORMAT = '%(asctime)s level=%(levelname)s logger=%(name)s %(message)s'
_CONFIGURED = False


def setup_logging(log_dir: str | None = None) -> Path | None:
    """Configure handlers once per process. Returns the log folder, or None if it is not writable."""
    global _CONFIGURED
    if _CONFIGURED:
        return Path(log_dir or settings.log_dir)
    _CONFIGURED = True
    root = logging.getLogger('shopsense')
    root.setLevel(settings.log_level.upper())
    root.propagate = False
    formatter = logging.Formatter(FORMAT)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)
    folder = Path(log_dir or settings.log_dir)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        main = RotatingFileHandler(folder / 'shopsense.log', maxBytes=5_000_000, backupCount=5, encoding='utf-8')
        main.setFormatter(formatter)
        root.addHandler(main)
        access = RotatingFileHandler(folder / 'access.log', maxBytes=5_000_000, backupCount=5, encoding='utf-8')
        access.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
        access_log = logging.getLogger('shopsense.access')
        access_log.addHandler(access)
        access_log.propagate = False  # keep request lines out of the main log and console
        access_log.setLevel(logging.INFO)
    except OSError:
        root.warning('event=log_dir_unwritable path=%s', folder)
        return None
    return folder


def log(message: str, **fields) -> None:
    """Plan helper: ``log('Model retrained', model='InventoryForecast', version=3)``."""
    extra = ' '.join(f'{k}={v}' for k, v in fields.items())
    logging.getLogger('shopsense').info(f'event="{message}" {extra}'.strip())


async def access_log_middleware(request, call_next):
    """Record every request; slow ones (> 1 s) and server errors also go to the main log."""
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        ms = (time.perf_counter() - started) * 1000
        line = f'method={request.method} path={request.url.path} status={status} ms={ms:.1f} pid={os.getpid()}'
        logging.getLogger('shopsense.access').info(line)
        if status >= 500:
            logging.getLogger('shopsense.api').error('event=server_error %s', line)
        elif ms > 1000:
            logging.getLogger('shopsense.api').warning('event=slow_request %s', line)


def tail(name: str = 'shopsense.log', lines: int = 50) -> list[str]:
    path = Path(settings.log_dir) / name
    if not path.exists():
        return []
    with path.open('rb') as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - 200_000))
        data = fh.read().decode('utf-8', errors='replace').splitlines()
    return data[-lines:]
