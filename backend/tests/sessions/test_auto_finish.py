from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from backend.tests.sessions.test_sessions import auth_client
from backend.tests.sessions.test_break_countdown import start, command
from backend.app.modules.sessions.models import StudySessionModel
from backend.app.modules.sessions.repository import Repository
from backend.app.modules.sessions.auto_finish import finish_due


def test_deadline_uses_accumulated_active_time_and_exact_end(auth_client):
    client = auth_client
    s = start(client)
    engine = client.app.state.engine
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        repo = Repository(db);repo.begin_write()
        row = db.get(StudySessionModel, s['id'])
        row.planned_duration_ms = 60000
        iv = repo.get_intervals(row.id)[0]
        iv.started_at = now - timedelta(seconds=90)
        deadline = now - timedelta(seconds=30)
        assert finish_due(db, row, now)
        assert row.ended_at == deadline
        assert not finish_due(db, row, now)
        db.commit()
    value = client.get('/api/v1/sessions/'+s['id']).json()
    assert value['status'] == 'completed'
    assert value['active_ms'] == 60000
    assert client.get('/api/v1/sessions/'+s['id']).json()['active_ms'] == 60000


def test_paused_and_break_do_not_consume_study_budget(auth_client):
    client = auth_client
    s = start(client)
    path = '/api/v1/sessions/'+s['id']
    s = client.post(path+'/pause',json=command(s)).json()
    with Session(client.app.state.engine) as db:
        row = db.get(StudySessionModel,s['id'])
        assert not finish_due(db,row,datetime.now(timezone.utc)+timedelta(days=1))
    s = client.post(path+'/break',json=command(s)).json()
    with Session(client.app.state.engine) as db:
        row = db.get(StudySessionModel,s['id'])
        assert not finish_due(db,row,datetime.now(timezone.utc)+timedelta(days=1))


def test_background_sweep_counts_previous_active_but_not_pause(auth_client):
    from backend.app.modules.sessions.auto_finish import sweep
    from backend.app.modules.sessions.models import SessionIntervalModel
    from uuid import uuid4
    s = start(auth_client)
    engine = auth_client.app.state.engine
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        row = db.get(StudySessionModel,s['id']);row.planned_duration_ms=60000
        current = Repository(db).get_intervals(row.id)[0]
        current.started_at=now-timedelta(seconds=90)
        db.add(SessionIntervalModel(id=str(uuid4()),session_id=row.id,kind='active',
            started_at=now-timedelta(seconds=200),ended_at=now-timedelta(seconds=180)))
        db.add(SessionIntervalModel(id=str(uuid4()),session_id=row.id,kind='paused',
            started_at=now-timedelta(seconds=180),ended_at=now-timedelta(seconds=90)))
        db.commit()
    sweep(engine)
    with Session(engine) as db:
        row = db.get(StudySessionModel,s['id'])
        assert row.status=='completed'
        from backend.app.core.timezones import ensure_utc
        assert ensure_utc(row.ended_at)==now-timedelta(seconds=50)
    value=auth_client.get('/api/v1/sessions/'+s['id']).json()
    assert value['active_ms']==60000 and value['paused_ms']==90000
