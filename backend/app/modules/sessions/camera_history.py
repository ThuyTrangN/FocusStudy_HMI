"""Persist server-observed camera intervals, independently of vision quality."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import select
from .models import CameraIntervalModel, StudySessionModel
from .repository import Repository

LEASE_SECONDS = 30

def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def close(db, sid, reason, *, stream_id=None, now=None):
    now = now or datetime.now(timezone.utc)
    rows = db.scalars(select(CameraIntervalModel).where(
        CameraIntervalModel.session_id == str(sid), CameraIntervalModel.ended_at.is_(None)))
    for row in rows:
        if stream_id is not None and row.stream_id != str(stream_id):
            continue
        deadline = utc(row.last_seen_at) + timedelta(seconds=LEASE_SECONDS)
        row.ended_at = max(utc(row.started_at), min(now, deadline))
        row.end_reason = 'connection_timeout' if deadline < now else reason

def update(db, sid, stream_id, action, now=None):
    now = now or datetime.now(timezone.utc)
    Repository(db).begin_write()
    study = db.get(StudySessionModel, str(sid))
    if study is None:
        return
    row = db.scalar(select(CameraIntervalModel).where(
        CameraIntervalModel.session_id == str(sid), CameraIntervalModel.ended_at.is_(None)))
    if action == 'on':
        if study.status != 'running':
            return
        if row and row.stream_id == str(stream_id) and now <= utc(row.last_seen_at) + timedelta(seconds=LEASE_SECONDS):
            row.last_seen_at = now
            return
        close(db, sid, 'stream_replaced', now=now)
        db.add(CameraIntervalModel(id=str(uuid4()), session_id=str(sid), stream_id=str(stream_id),
            started_at=now, last_seen_at=now))
    elif action == 'touch':
        if row and row.stream_id == str(stream_id):
            if now > utc(row.last_seen_at) + timedelta(seconds=LEASE_SECONDS):
                close(db, sid, 'connection_timeout', stream_id=stream_id, now=now)
            elif study.status == 'running':
                row.last_seen_at = now
    else:
        close(db, sid, action, stream_id=stream_id, now=now)

def report(db, study, cutoff):
    from ..reports.calculations import duration
    rows = list(db.scalars(select(CameraIntervalModel).where(
        CameraIntervalModel.session_id == study.id, CameraIntervalModel.started_at <= cutoff
    ).order_by(CameraIntervalModel.started_at, CameraIntervalModel.id)))
    history=[]
    ranges=[]
    for row in rows:
        start=utc(row.started_at)
        deadline=utc(row.last_seen_at)+timedelta(seconds=LEASE_SECONDS)
        end=min(utc(row.ended_at) if row.ended_at else deadline, cutoff)
        end=max(start,end)
        ranges.append((start,end))
        history.append(dict(id=row.id, stream_id=row.stream_id, started_at=start,
            ended_at=utc(row.ended_at) if row.ended_at and utc(row.ended_at)<=cutoff else None,
            counted_until=end, duration_ms=int((end-start).total_seconds()*1000),
            end_reason=row.end_reason if row.ended_at and utc(row.ended_at)<=cutoff else
                ('connection_timeout' if deadline<=cutoff else None)))
    complete=study.camera_history_started_at is not None
    return dict(status='complete' if complete else 'partial' if rows else 'unknown',
        used=True if rows else False if complete else None,
        total_on_ms=duration(ranges) if rows or complete else None,
        intervals=history, timeout_seconds=LEASE_SECONDS)
