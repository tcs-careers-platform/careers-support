"""Ticket ownership, optimistic concurrency and a durable PostgreSQL outbox."""

import hashlib
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import JSON, Column, Float, Integer, String, create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, declarative_base
from sqlalchemy.orm.exc import StaleDataError

from .identity import identity

engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///support.db"), pool_pre_ping=True
)
Base = declarative_base()


class Ticket(Base):
    __tablename__ = "tickets"
    id = Column(String, primary_key=True)
    owner = Column(String, nullable=False)
    data = Column(JSON, nullable=False)
    version = Column(Integer, nullable=False)
    __mapper_args__ = {"version_id_col": version}


class Outbox(Base):
    __tablename__ = "outbox"
    id = Column(String, primary_key=True)
    scope = Column(String, unique=True, nullable=False)
    fingerprint = Column(String, nullable=False)
    payload = Column(JSON, nullable=False)
    actor = Column(String, nullable=False)
    ticket = Column(String, nullable=False)
    seq = Column(Integer, nullable=False)
    status = Column(String, default="pending")
    attempts = Column(Integer, default=0)
    due = Column(Float, default=time.time)


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Candidate support", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health():
    with engine.connect() as conn:
        conn.exec_driver_sql("SELECT 1")
    return {"service": "support"}


class Create(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=5000)


class Reply(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reply: str = Field(min_length=1, max_length=5000)
    version: int


@app.get("/v1/tickets")
def tickets(actor=Depends(identity)):
    with Session(engine) as db:
        query = select(Ticket)
        if actor["role"] != "Support":
            query = query.where(Ticket.owner == actor["sub"])
        return [dict(t.data, id=t.id, version=t.version) for t in db.scalars(query)]


def write(request, actor, form, ref=None):
    scope = (
        actor["sub"] + ":" + request.headers.get("idempotency-key", uuid.uuid4().hex)
    )
    fp = hashlib.sha256((str(ref) + form.model_dump_json()).encode()).hexdigest()
    now = datetime.now(timezone.utc).isoformat()
    with Session(engine) as db:
        prior = db.scalar(select(Outbox).where(Outbox.scope == scope))
        if prior:
            if prior.fingerprint != fp:
                raise HTTPException(409, "Key reused with different input")
            return {"id": prior.ticket}
        if ref:
            t = db.get(Ticket, ref)
            if not t:
                raise HTTPException(404, "Ticket unavailable")
            if t.version != form.version or t.data["status"] != "Open":
                raise HTTPException(409, "Ticket changed. Refresh first.")
            t.data = dict(t.data, reply=form.reply, status="Resolved", resolved=now)
            recipient = t.owner
            action = "replied"
        else:
            t = Ticket(
                id="T" + uuid.uuid4().hex[:12],
                owner=actor["sub"],
                data={
                    **form.model_dump(),
                    "from": actor["role"],
                    "status": "Open",
                    "at": now,
                },
            )
            db.add(t)
            recipient = "user-support"
            action = "created"
        try:
            db.flush()
            event = uuid.uuid4().hex
            payload = dict(
                id=event,
                type="support.ticket." + action + ".v1",
                ticket_id=t.id,
                recipient_id=recipient,
                version=t.version,
                occurred_at=now,
                correlation_id=request.headers.get("x-request-id", event),
            )
            db.add(
                Outbox(
                    id=event,
                    actor=actor["sub"],
                    fingerprint=fp,
                    scope=scope,
                    payload=payload,
                    ticket=t.id,
                    seq=t.version,
                )
            )
            result = {"id": t.id}
            db.commit()
            return result
        except (StaleDataError, IntegrityError):
            raise HTTPException(409, "Concurrent update. Refresh first.")


@app.post("/v1/tickets")
def create(request: Request, form: Create, actor=Depends(identity)):
    return write(request, actor, form)


@app.post("/v1/tickets/{ref}/replies")
def resolve(request: Request, ref: str, form: Reply, actor=Depends(identity)):
    if actor["role"] != "Support":
        raise HTTPException(403)
    return write(request, actor, form, ref)
