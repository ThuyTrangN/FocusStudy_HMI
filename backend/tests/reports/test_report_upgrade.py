from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
from sqlalchemy.orm import Session
from backend.tests.sessions.test_sessions import auth_client
from backend.tests.sessions.test_break_countdown import start,command
from backend.app.modules.sessions.models import StudySessionModel,SessionIntervalModel
from backend.app.modules.sessions.repository import Repository
from backend.app.modules.sessions.auto_finish import finish_due
from backend.app.modules.reports.audit import ReportAuditRow,decision,delay,transition
from backend.app.modules.support.models import PromptRow,FeedbackRow,RatingRow
from backend.app.modules.calibration.models import SignalSummaryRow

def test_end_reasons_and_legacy_are_explicit(auth_client):
    c=auth_client;s=start(c);url='/api/v1/sessions/'+s['id']
    done=c.post(url+'/finish',json=command(s));assert done.status_code==200
    assert c.get(url+'/report').json()['end_reason']=='user_finish'
    s=start(c);url='/api/v1/sessions/'+s['id'];assert c.post(url+'/cancel',json=command(s)).status_code==200
    assert c.get(url+'/report').json()['end_reason']=='user_cancel'
    with Session(c.app.state.engine) as db:
        row=db.get(StudySessionModel,s['id']);row.end_reason=None;db.commit()
    assert c.get(url+'/report').json()['end_reason'] is None

def test_deadline_clips_camera_prompt_feedback_and_samples(auth_client):
    c=auth_client;s=start(c);sid=s['id'];now=datetime.now(timezone.utc);begin=now-timedelta(seconds=20);end=begin+timedelta(seconds=10)
    from backend.app.modules.sessions.models import CameraIntervalModel
    with Session(c.app.state.engine) as db:
        repo=Repository(db);repo.begin_write();row=db.get(StudySessionModel,sid);row.started_at=begin;row.planned_duration_ms=10000
        iv=repo.get_intervals(sid)[0];iv.started_at=begin
        db.add(CameraIntervalModel(id=str(uuid4()),session_id=sid,stream_id=str(uuid4()),started_at=begin,last_seen_at=now))
        p=PromptRow(id=str(uuid4()),session_id=sid,kind='nudge',reason='no_face',message_key='no_face',choices_json=['taking_notes'],status='answered',eligible_at=(end-timedelta(seconds=2)).isoformat(),sent_at=(end-timedelta(seconds=2)).isoformat(),shown_at=(end-timedelta(seconds=1)).isoformat(),closed_at=(end+timedelta(seconds=1)).isoformat(),expires_at=(end+timedelta(seconds=14)).isoformat(),policy_version='2')
        db.add(p);db.flush();db.add(FeedbackRow(prompt_id=p.id,event_id=str(uuid4()),choice='taking_notes',effects_json={},created_at=(end+timedelta(seconds=1)).isoformat()))
        bucket=(end-timedelta(seconds=1)).replace(microsecond=0)
        db.add(SignalSummaryRow(session_id=sid,bucket_start=bucket,samples_json=[[0,None,None,True],[500,None,None,False]],last_context=[str(uuid4()),1,None],last_frame_id=2))
        assert finish_due(db,row,now);assert row.end_reason=='time_limit';assert not finish_due(db,row,now);db.commit()
    body=c.get('/api/v1/sessions/'+sid+'/report').json()
    assert body['end_reason']=='time_limit';assert body['summary']['active_ms']==10000
    assert body['prompt_stats']['shown']==1 and body['prompt_stats']['answered']==0
    assert body['camera']['total_on_ms']==10000
    assert body['quality']['head']['valid_samples']==body['quality']['head']['total_samples']==2
    csv=c.get('/api/v1/sessions/'+sid+'/export.csv');assert csv.status_code==200;assert 'time_limit' in csv.text

def test_audit_dedup_union_replacement_and_links(auth_client):
    c=auth_client;s=start(c);sid=s['id'];begin=datetime.now(timezone.utc)-timedelta(seconds=20)
    with Session(c.app.state.engine) as db:
        row=db.get(StudySessionModel,sid);row.started_at=begin;repo=Repository(db);iv=repo.get_intervals(sid)[0];iv.started_at=begin
        a=decision(db,sid,'blocked','cooldown',['a'],begin)
        b=decision(db,sid,'blocked','cooldown',['a'],begin+timedelta(seconds=1));assert a.id==b.id
        decision(db,sid,'sent','no_face',['a','b'],begin+timedelta(seconds=2),prompt_id='p')
        delay(db,sid,'snooze',begin,begin+timedelta(seconds=10))
        delay(db,sid,'taking_notes',begin+timedelta(seconds=5),begin+timedelta(seconds=15),scope='downward')
        delay(db,sid,'disabled',begin+timedelta(seconds=17));delay(db,sid,'disabled',begin+timedelta(seconds=19),enabled=False)
        db.commit()
    body=c.get('/api/v1/sessions/'+sid+'/report').json();h=body['support_history']
    assert len(h['decisions'])==2
    assert h['decisions'][1]['observation_ids']==['a','b']
    assert h['total_active_ms']==17000
    assert body['metadata']['session_kind']=='self_study' and body['metadata']['condition'] is None
    assert body['provenance']['contexts'][0]['kind']=='configuration'

def test_observation_breakdown_only_uses_evidence(auth_client):
    c=auth_client;s=start(c);sid=s['id'];begin=(datetime.now(timezone.utc)-timedelta(seconds=10)).replace(microsecond=0)
    with Session(c.app.state.engine) as db:
        row=db.get(StudySessionModel,sid);row.started_at=begin;iv=Repository(db).get_intervals(sid)[0];iv.started_at=begin
        for i in range(4):db.add(SignalSummaryRow(session_id=sid,bucket_start=begin+timedelta(seconds=i),samples_json=[[0,'no_face','no_face',i==0]],last_context=[str(uuid4()),1,None],last_frame_id=i))
        db.commit()
    body=c.get('/api/v1/sessions/'+sid+'/report').json();d=body['observation_details']
    assert d['exclusive'] is True
    assert any(v['reason']=='no_face' and v['duration_ms']==3000 for v in d['items'])
    assert not any(v['reason'] in ['camera_off','tab_hidden','disconnected'] for v in d['items'])
    assert sum(v['duration_ms'] for v in d['items'])==d['unknown_ms']
    assert body['quality']['head']['valid_samples']==0 and body['quality']['head']['total_samples']==4

def test_runtime_context_changes_preserve_history(auth_client):
    c=auth_client;s=start(c);sid=s['id'];now=datetime.now(timezone.utc)
    with Session(c.app.state.engine) as db:
        transition(db,sid,'model_context',{'head':{'sha256':'old'}},now-timedelta(seconds=2))
        transition(db,sid,'model_context',{'head':{'sha256':'new'}},now-timedelta(seconds=1));db.commit()
    data=c.get('/api/v1/sessions/'+sid+'/report').json()['provenance']['contexts']
    models=[v for v in data if v['kind']=='model_context'];assert [v['values']['head']['sha256'] for v in models]==['old','new'];assert models[0]['until'] is not None

def test_late_frame_cannot_extend_or_add_samples_past_deadline(auth_client):
    from backend.app.modules.behavior.runtime_state import record_signal,get_coverage
    from backend.app.modules.vision.schemas import VisionSignal,Head,Branch
    c=auth_client;s=start(c);sid=s['id'];now=datetime.now(timezone.utc);begin=now-timedelta(seconds=20)
    with Session(c.app.state.engine) as db:
        row=db.get(StudySessionModel,sid);row.started_at=begin;row.planned_duration_ms=10000
        iv=Repository(db).get_intervals(sid)[0];iv.started_at=begin;db.commit()
    at=begin+timedelta(seconds=11)
    frame=VisionSignal(session_id=UUID(sid),stream_id=uuid4(),frame_id=1,state_version=s['state_version'],captured_at_ms=int(at.timestamp()*1000),processed_at=now,face_count=1,
        head=Head(valid=True,calibrated=True,reasons=[],yaw_deg=0,pitch_deg=0,roll_deg=0),gaze=Branch(valid=True,calibrated=True,reasons=[],yaw_deg=0,pitch_deg=0))
    record_signal(UUID(sid),frame)
    with Session(c.app.state.engine) as db:
        assert db.query(SignalSummaryRow).filter_by(session_id=sid).count()==0
        row=db.get(StudySessionModel,sid);assert row.status=='completed' and row.end_reason=='time_limit'
