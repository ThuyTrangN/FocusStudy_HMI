from datetime import datetime, timedelta, timezone
from uuid import uuid4
from pathlib import Path
import pytest
from sqlalchemy.orm import Session
from backend.app.core.database import open_engine
from backend.app.modules.sessions.models import StudySessionModel
from backend.tests.sessions.test_sessions import auth_client

def command(snapshot, **extra):
    return dict(event_id=str(uuid4()), expected_state_version=snapshot['state_version'],
                client_at=datetime.now(timezone.utc).isoformat(), **extra)

def start(client):
    s = client.post('/api/v1/sessions', json=dict(goal='Break test', planned_duration_ms=1500000,
                    activity_mode='reading', condition='A')).json()
    return client.post(f'/api/v1/sessions/{s["id"]}/start', json=command(s)).json()

def test_persist_expire_retry_and_resume(auth_client, monkeypatch):
    client = auth_client
    s = start(client)
    path = f'/api/v1/sessions/{s["id"]}'
    body = command(s, duration_ms=600000)
    response = client.post(path + '/break', json=body)
    assert response.status_code == 200, response.text
    b = response.json()
    assert b['break_duration_ms'] == 600000
    assert b['break_remaining_ms'] == 600000
    assert not b['break_expired']
    assert client.get(path).json()['break_ends_at'] == b['break_ends_at']
    assert client.post(path + '/break', json=body).json() == b
    mismatch = client.post(path + '/break', json={**body, 'duration_ms': 300000})
    assert mismatch.status_code == 409
    # Independent DB connection verifies persistence and simulates an elapsed deadline.
    import os
    engine = open_engine(Path(os.environ['FOCUSSTUDY_DB']))
    with Session(engine) as db:
        row = db.get(StudySessionModel, s['id'])
        assert row.break_duration_ms == 600000
        row.break_ends_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    engine.dispose()
    expired = client.get(path).json()
    assert expired['break_remaining_ms'] == 0 and expired['break_expired']
    assert expired['status'] == 'break'
    assert expired['active_ms'] == b['active_ms']
    assert expired['state_version'] == b['state_version']
    resumed = client.post(path + '/resume', json=command(expired)).json()
    assert resumed['status'] == 'running'
    assert resumed['break_ends_at'] is None and resumed['break_duration_ms'] is None
    assert resumed['break_remaining_ms'] is None and not resumed['break_expired']

@pytest.mark.parametrize('duration', [0, -1, 59999, 86400001, True, '300000', 60000.5])
def test_invalid_duration(auth_client, duration):
    s = start(auth_client)
    assert auth_client.post(f'/api/v1/sessions/{s["id"]}/break', json=command(s, duration_ms=duration)).status_code == 422
    assert auth_client.get(f'/api/v1/sessions/{s["id"]}').json()['status'] == 'running'

@pytest.mark.parametrize('action', ['finish', 'cancel'])
def test_default_duration_and_terminal_cleanup(auth_client, action):
    s = start(auth_client)
    path = f'/api/v1/sessions/{s["id"]}'
    body = command(s)
    b = auth_client.post(path + '/break', json=body).json()
    assert b['break_duration_ms'] == 300000
    assert auth_client.post(path + '/break', json=body).json() == b
    end = auth_client.post(path + '/' + action, json=command(b)).json()
    assert end['break_ends_at'] is None and end['break_remaining_ms'] is None


def test_pause_break_closes_interval_and_clears_deadline(auth_client):
    client = auth_client
    running = start(client)
    path = f'/api/v1/sessions/{running["id"]}'
    resting = client.post(path + '/break', json=command(running)).json()
    body = command(resting)
    response = client.post(path + '/pause', json=body)
    assert response.status_code == 200, response.text
    paused = response.json()
    assert paused['status'] == 'paused'
    assert paused['break_remaining_ms'] is None and paused['break_ends_at'] is None
    assert paused['active_ms'] == resting['active_ms']
    assert client.post(path + '/pause', json=body).json() == paused
    later = client.get(path).json()
    assert later['active_ms'] == paused['active_ms']
    assert later['break_ms'] == paused['break_ms']
    resumed = client.post(path + '/resume', json=command(later)).json()
    assert resumed['status'] == 'running'
    assert resumed['break_ms'] == paused['break_ms']
