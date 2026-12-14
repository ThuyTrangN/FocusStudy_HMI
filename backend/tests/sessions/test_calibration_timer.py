from datetime import datetime,timedelta,timezone
from uuid import uuid4
from sqlalchemy.orm import Session
from backend.tests.sessions.test_sessions import auth_client
from backend.tests.sessions.test_break_countdown import start,command
from backend.app.modules.sessions.models import StudySessionModel
from backend.app.modules.sessions.repository import Repository
from backend.app.modules.sessions.auto_finish import finish_due
from backend.app.modules.calibration import timing

def begin(client,s,branch='head',event=None):
    return client.post('/api/v1/sessions/'+s['id']+'/calibrations',json=dict(branch=branch,profile='center',event_id=event or str(uuid4()),expected_state_version=s['state_version'],client_at=datetime.now(timezone.utc).isoformat()))

def test_calibration_freezes_active_and_report_separates_time(auth_client):
    c=auth_client;s=start(c);path='/api/v1/sessions/'+s['id'];event=str(uuid4())
    r=begin(c,s,event=event);assert r.status_code==201,r.text;cid=r.json()['id']
    first=c.get(path).json();assert first['calibration_active']
    assert begin(c,s,event=event).json()['id']==cid
    assert begin(c,s,branch='gaze').status_code==409
    again=c.get(path).json();assert again['active_ms']==first['active_ms']
    report=c.get(path+'/report');assert report.status_code==200,report.text
    summary=report.json()['summary'];assert summary['active_ms']==first['active_ms'];assert summary['calibration_ms'] is not None
    assert summary['elapsed_ms']-sum(summary[k] for k in ['active_ms','paused_ms','break_ms','calibration_ms']) in range(0,4)
    result=c.post(path+'/calibrations/'+cid+'/cancel',json={'event_id':str(uuid4())});assert result.status_code==200,result.text
    assert not c.get(path).json()['calibration_active']
    with Session(c.app.state.engine) as db:
        ivs=Repository(db).get_intervals(s['id']);assert [iv.kind for iv in ivs]==['active','calibration','active']
    assert c.post(path+'/calibrations/'+cid+'/cancel',json={'event_id':str(uuid4())}).status_code==200

def test_finish_failure_and_pause_cleanup_do_not_resume_paused_session(auth_client):
    c=auth_client;s=start(c);path='/api/v1/sessions/'+s['id'];cid=begin(c,s).json()['id']
    finished=c.post(path+'/calibrations/'+cid+'/finish',json={'event_id':str(uuid4())});assert finished.status_code==200,finished.text
    assert finished.json()['status']=='failed';assert not c.get(path).json()['calibration_active']
    cid=begin(c,s).json()['id'];paused=c.post(path+'/pause',json=command(s));assert paused.status_code==200,paused.text
    assert c.post(path+'/calibrations/'+cid+'/cancel',json={'event_id':str(uuid4())}).status_code==200
    assert c.get(path).json()['status']=='paused'
    with Session(c.app.state.engine) as db:assert Repository(db).get_open_interval(s['id']).kind=='paused'

def test_persisted_calibration_expires_without_consuming_study_deadline(auth_client):
    c=auth_client;s=start(c);cid=begin(c,s).json()['id']
    with Session(c.app.state.engine) as db:
        repo=Repository(db);repo.begin_write();row=db.get(StudySessionModel,s['id']);iv=repo.get_open_interval(s['id']);deadline=iv.started_at.replace(tzinfo=timezone.utc)+timedelta(minutes=5)
        assert not finish_due(db,row,deadline-timedelta(seconds=1))
        assert repo.get_open_interval(s['id']).kind=='calibration'
        assert not finish_due(db,row,deadline+timedelta(seconds=1))
        assert repo.get_open_interval(s['id']).kind=='active'
        assert db.get(type(iv),cid).ended_at==deadline
        db.commit()


def test_workspace_holds_before_between_and_after_runs_until_explicit_resume(auth_client):
    c=auth_client;s=start(c);path='/api/v1/sessions/'+s['id']
    body=dict(branch='head',profile='center',**command(s))
    r=c.post(path+'/calibration-workspace',json=body)
    assert r.status_code==200,r.text
    held=r.json();assert held['calibration_active']
    assert c.post(path+'/calibration-workspace',json=body).json()['active_ms']==held['active_ms']
    assert c.get(path).json()['active_ms']==held['active_ms']
    cid=begin(c,s).json()['id']
    r=c.post(path+'/calibrations/'+cid+'/finish',json={'event_id':str(uuid4())})
    assert r.status_code==200,r.text
    assert c.get(path).json()['calibration_active']
    assert c.get(path).json()['active_ms']==held['active_ms']
    with Session(c.app.state.engine) as db:
        assert db.get(StudySessionModel,s['id']).calibration_hold
        assert Repository(db).get_open_interval(s['id']).kind=='paused'
    paused=c.post(path+'/pause',json=command(s)).json()
    assert paused['status']=='paused' and not paused['calibration_active']
    assert paused['active_ms']==held['active_ms']
    resumed=c.post(path+'/resume',json=command(paused)).json()
    assert resumed['status']=='running' and not resumed['calibration_active']
    assert c.get(path+'/report').status_code==200


def test_workspace_requires_owner_and_current_running_state(auth_client):
    c=auth_client;s=start(c);path='/api/v1/sessions/'+s['id']
    body=dict(branch='head',profile='center',**command(s))
    assert c.post(path+'/calibration-workspace',json={**body,'expected_state_version':0}).status_code==409
    paused=c.post(path+'/pause',json=command(s)).json()
    assert c.post(path+'/calibration-workspace',json={**body,'expected_state_version':paused['state_version']}).status_code==409


def test_workspace_can_resume_explicitly_after_reload(auth_client):
    c=auth_client;s=start(c);path='/api/v1/sessions/'+s['id']
    assert c.post(path+'/calibration-workspace',json=dict(branch='head',profile='center',**command(s))).status_code==200
    held=c.get(path).json();assert held['calibration_active']
    r=c.post(path+'/resume',json=command(held));assert r.status_code==200,r.text
    assert not r.json()['calibration_active'] and r.json()['status']=='running'
    with Session(c.app.state.engine) as db:
        assert not db.get(StudySessionModel,s['id']).calibration_hold
        assert Repository(db).get_open_interval(s['id']).kind=='active'
