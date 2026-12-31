"""Create, claim and finish weekly marker"""
from datetime import date
from pathlib import Path

from sqlalchemy import Connection, Engine, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.delivery import Delivery, Status

Bind = Engine | Connection

def claim_week(bind: Bind, week: date, *, previous_attempt: int | None = None) -> int | None:
    """Return the attempt number only to the sender that won the claim"""

    # Claim week
    statement = insert(Delivery).values(period_start=week, status=Status.PENDING)
    eligible = Delivery.status == Status.FAILED
    if previous_attempt is not None:
        # A scheduled run may only retry its own previous failure.
        eligible = eligible & (Delivery.attempts == previous_attempt)
    statement = statement.on_conflict_do_update(
        index_elements=[Delivery.period_start],
        where=eligible,
        set_=dict(status=Status.PENDING, attempts=Delivery.attempts + 1, updated_at=func.now()),
    ).returning(Delivery.attempts)
    with Session(bind) as db, db.begin():
        return db.scalar(statement)

def finish_week(bind: Bind, week: date, attempt: int, status: Status) -> None:
    statement = (
        update(Delivery)
        .where(Delivery.period_start == week, Delivery.attempts == attempt,
               Delivery.status == Status.PENDING)
        .values(status=status, updated_at=func.now())
        .returning(Delivery.period_start)
    )
    with Session(bind) as db, db.begin():
        if db.scalar(statement) is None:
            raise RuntimeError("Delivery claim changed. Check Gmail Sent before retrying.")

def import_markers(bind: Bind, directory: Path) -> int:
    """Import old markers once without changing files or overwriting newer records"""
    count = 0
    with Session(bind) as db, db.begin():
        for path in directory.glob("*.delivery"):
            week = date.fromisoformat(path.stem)
            status = Status.ACCEPTED if path.read_bytes().strip() == b"accepted" else Status.UNKNOWN
            statement = insert(Delivery).values(period_start=week, status=status)
            inserted = db.scalar(statement.on_conflict_do_nothing().returning(Delivery.period_start))
            if inserted is not None:
                count += 1
    return count
