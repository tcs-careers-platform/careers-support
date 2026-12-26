"""One delivery per transaction. Failed deliveries never roll back ticket updates."""

import os
import sys
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from .main import Outbox, engine


def deliver():
    with Session(engine) as db:
        older = aliased(Outbox)
        blocked = (
            select(older.id)
            .where(
                older.ticket == Outbox.ticket,
                older.seq < Outbox.seq,
                older.status != "sent",
            )
            .exists()
        )
        row = db.scalar(
            select(Outbox)
            .where(Outbox.status == "pending", Outbox.due <= time.time(), ~blocked)
            .order_by(Outbox.due)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not row:
            return False
        try:
            r = httpx.post(
                os.environ["INBOX_URL"] + "/v1/inbox",
                json=row.payload,
                headers={
                    "x-delivery": os.environ["DELIVERY_KEY"],
                    "x-request-id": row.payload["correlation_id"],
                },
                timeout=3,
                trust_env=False,
            )
            r.raise_for_status()
            row.status = "sent"
        except httpx.HTTPError:
            row.attempts += 1
            row.due = time.time() + min(60, 2**row.attempts)
            if row.attempts >= 12:
                row.status = "quarantined"
        print(row.id, row.status, flush=True)
        db.commit()
        return True


if __name__ == "__main__":
    if len(sys.argv) > 1:
        with Session(engine) as db:
            row = db.get(Outbox, sys.argv[1])
            if not row:
                sys.exit("Unknown event")
            row.status = "pending"
            row.attempts = 0
            row.due = time.time()
            db.commit()
            print("Requested replay", row.id)
    else:
        while True:
            if not deliver():
                time.sleep(1)
