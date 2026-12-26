import json
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from .main import Base, Ticket, engine


def migrate(items):
    Base.metadata.create_all(engine)
    expected = {i: (d, v, "user-" + d["from"].lower()) for k, i, d, v in items}
    with Session(engine) as db:
        if expected and not db.scalar(select(Ticket).limit(1)):
            db.execute(
                Ticket.__table__.insert(),
                [
                    dict(id=i, owner=o, data=d, version=v)
                    for i, (d, v, o) in expected.items()
                ],
            )
        actual = {
            r.id: (r.data, r.version, r.owner) for r in db.scalars(select(Ticket))
        }
        if actual != expected:
            raise ValueError("Support migration mismatch")
        db.commit()
    print("Tickets verified", len(expected))


if __name__ == "__main__":
    migrate(json.load(sys.stdin))
