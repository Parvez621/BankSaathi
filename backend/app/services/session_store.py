import hashlib
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from sqlalchemy import JSON, String, create_engine, delete, func, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


MAX_STORED_SESSIONS = 5000


class SessionCapacityReached(Exception):
    pass


class SessionUnavailable(Exception):
    pass


class Base(DeclarativeBase):
    pass


class Journey(Base):
    __tablename__ = "workflow_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    review_revision: Mapped[int] = mapped_column(server_default="0")
    token_hash: Mapped[str] = mapped_column(String(64))
    workflow_id: Mapped[str]
    language: Mapped[str]
    state: Mapped[str]
    step: Mapped[str | None]
    fields: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[int] = mapped_column(index=True)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SessionStore:
    def __init__(self, path: Path, ttl_seconds: int):
        self.ttl_seconds = ttl_seconds
        self.engine = create_engine(
            URL.create("sqlite", database=str(path.resolve())), hide_parameters=True
        )

    def initialize(self):
        with self.engine.begin() as db:
            db.exec_driver_sql("BEGIN IMMEDIATE")
            Base.metadata.create_all(db)
            columns = db.exec_driver_sql("PRAGMA table_info(workflow_sessions)")
            if "review_revision" not in {row[1] for row in columns}:
                db.exec_driver_sql("ALTER TABLE workflow_sessions ADD COLUMN review_revision INTEGER NOT NULL DEFAULT 0")
        self.cleanup()

    def cleanup(self):
        with Session(self.engine) as db, db.begin():
            self._delete_expired(db, int(time.time()))

    @staticmethod
    def _delete_expired(db: Session, now: int):
        db.execute(delete(Journey).where(Journey.expires_at <= now))

    @contextmanager
    def create(self, workflow_id: str, language: str, step: str | None, fields: dict):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        journey = Journey(
            id=str(uuid4()),
            token_hash=token_hash(token),
            review_revision=0,
            workflow_id=workflow_id,
            language=language,
            state="CREATED",
            step=step,
            fields=fields,
            expires_at=now + self.ttl_seconds,
        )
        with Session(self.engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            self._delete_expired(db, now)
            if db.scalar(select(func.count()).select_from(Journey)) >= MAX_STORED_SESSIONS:
                raise SessionCapacityReached
            db.add(journey)
            yield journey, token

    @contextmanager
    def open(self, session_id: str, token: str, *, write: bool = False):
        verifier = token_hash(token)
        with Session(self.engine) as db, db.begin():
            if write:
                # Serialize SQLite read-modify-write operations across workers.
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            journey = db.get(Journey, session_id)
            expected = journey.token_hash if journey else "0" * 64
            matches = secrets.compare_digest(verifier, expected)
            if not matches or journey is None or journey.expires_at <= int(time.time()):
                raise SessionUnavailable
            yield journey
