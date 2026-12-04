"""SQLAlchemy database session and dependency."""
import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from app.config import settings


class Base(DeclarativeBase):
    pass


connect_args = {'check_same_thread': False} if settings.database_url.startswith('sqlite') else {}
# Pool sized for FastAPI's 40-thread request pool; fail in 10 s instead of 30 if it is ever exhausted.
_pool = {} if ':memory:' in settings.database_url or settings.database_url == 'sqlite://' else {
    'pool_size': int(os.getenv('DB_POOL_SIZE', '20')), 'max_overflow': int(os.getenv('DB_MAX_OVERFLOW', '20')),
    'pool_timeout': 10}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=connect_args, **_pool)

if settings.database_url.startswith('sqlite') and ':memory:' not in settings.database_url:
    @event.listens_for(engine, 'connect')
    def _sqlite_pragmas(dbapi_connection, _record):
        """WAL lets dashboard reads run while orders are written; wait instead of failing on a lock."""
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA busy_timeout=5000')
        cursor.execute('PRAGMA synchronous=NORMAL')
        cursor.close()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


async def get_db():
    # An async dependency: FastAPI runs its clean-up on the event loop. A plain generator would need a free
    # worker thread just to close the session, and under heavy load every thread can be busy waiting for a
    # pooled connection that only that clean-up would return (found in the Milestone 4 500-user load test).
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
