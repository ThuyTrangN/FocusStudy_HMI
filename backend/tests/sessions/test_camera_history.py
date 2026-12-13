from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from backend.tests.sessions.test_sessions import auth_client
from backend.app.main import app
from backend.app.modules.sessions import camera_history as history
from backend.app.modules.sessions.models import StudySessionModel, CameraIntervalModel

def cmd(s):
    return dict(event_id=str(uuid4()),expected_state_version=s['state_version'],client_at=datetime.now(timezone.utc).isoformat())

def start(client):
    s=client.post('/api/v1/sessions',json=dict(goal='Camera',planned_duration_ms=600000,activity_mode='reading',condition='A')).json()
    return client.post(f'/api/v1/sessions/{s["id"]}/start',json=cmd(s)).json()

def test_history_persistence_retries_reconnect_timeout(auth_client):
    s=start(auth_client); sid=s['id']; stream=uuid4(); t=datetime.now(timezone.utc)
    with Session(app.state.engine) as db:
        history.update(db,sid,stream,'on',now=t)
        db.commit()
    with Session(app.state.engine) as db:
        history.update(db,sid,stream,'on',now=t+timedelta(seconds=1))
        db.commit()
        assert len(list(db.scalars(select(CameraIntervalModel))))==1
        history.update(db,sid,stream,'camera_off',now=t+timedelta(seconds=5))
        db.commit()
        row=db.get(StudySessionModel,sid)
        r=history.report(db,row,t+timedelta(seconds=6))
        assert r['used'] is True and r['total_on_ms']==5000
        assert r['intervals'][0]['end_reason']=='camera_off'
        history.update(db,sid,stream,'on',now=t+timedelta(seconds=7));db.commit()
        newer=uuid4()
        history.update(db,sid,newer,'on',now=t+timedelta(seconds=10));db.commit()
        # Old socket cleanup cannot close new stream.
        history.update(db,sid,stream,'disconnected',now=t+timedelta(seconds=11));db.commit()
        open_row=db.scalar(select(CameraIntervalModel).where(CameraIntervalModel.ended_at.is_(None)))
        assert open_row.stream_id==str(newer)
        r=history.report(db,row,t+timedelta(seconds=100))
        assert r['total_on_ms']==38000
        assert r['intervals'][-1]['end_reason']=='connection_timeout'

def test_api_final_csv_and_cleanup(auth_client):
    s=start(auth_client); sid=s['id']; path=f'/api/v1/sessions/{sid}'
    r=auth_client.get(path+'/report').json()
    assert r['camera']['status']=='complete' and r['camera']['used'] is False
    with Session(app.state.engine) as db:
        history.update(db,sid,uuid4(),'on');db.commit()
    finished=auth_client.post(path+'/finish',json=cmd(s))
    assert finished.status_code==200
    r=auth_client.get(path+'/report').json()
    assert r['camera']['used'] is True
    assert r['camera']['intervals'][0]['end_reason']=='finish'
    assert r['camera']['intervals'][0]['ended_at'] is not None
    assert 'camera,total_on_ms' in auth_client.get(path+'/export.csv').text
    assert auth_client.delete(path).status_code==204
    with Session(app.state.engine) as db:
        assert list(db.scalars(select(CameraIntervalModel)))==[]

def test_legacy_unknown_not_false(auth_client):
    s=start(auth_client)
    with Session(app.state.engine) as db:
        row=db.get(StudySessionModel,s['id']);row.camera_history_started_at=None;db.commit()
    r=auth_client.get(f'/api/v1/sessions/{s["id"]}/report').json()['camera']
    assert r['status']=='unknown' and r['used'] is None and r['total_on_ms'] is None

def test_websocket_on_off_reaches_report(auth_client):
    s=start(auth_client); path=f'/api/v1/sessions/{s["id"]}'
    with auth_client.websocket_connect(path+'/stream',headers={'origin':'http://localhost:8082'}) as ws:
        ws.receive_json()
        ws.send_json(dict(type='camera_status',status='on'))
        ws.send_json(dict(type='heartbeat',sequence=1)); ws.receive_json()
        assert auth_client.get(path+'/report').json()['camera']['used'] is True
        ws.send_json(dict(type='camera_status',status='off'))
        ws.send_json(dict(type='heartbeat',sequence=2)); ws.receive_json()
    r=auth_client.get(path+'/report').json()['camera']
    assert len(r['intervals'])==1 and r['intervals'][0]['end_reason']=='camera_off'

def test_disconnect_and_pause_close_current_interval(auth_client):
    s=start(auth_client); path=f'/api/v1/sessions/{s["id"]}'
    with auth_client.websocket_connect(path+'/stream',headers={'origin':'http://localhost:8082'}) as ws:
        ws.receive_json()
        ws.send_json(dict(type='camera_status',status='on'))
        ws.send_json(dict(type='heartbeat',sequence=1));ws.receive_json()
    r=auth_client.get(path+'/report').json()['camera']
    assert r['intervals'][0]['end_reason']=='disconnected'
    with Session(app.state.engine) as db:
        history.update(db,s['id'],uuid4(),'on');db.commit()
    paused=auth_client.post(path+'/pause',json=cmd(s))
    assert paused.status_code==200
    r=auth_client.get(path+'/report').json()['camera']
    assert len(r['intervals'])==2 and r['intervals'][-1]['end_reason']=='pause'
