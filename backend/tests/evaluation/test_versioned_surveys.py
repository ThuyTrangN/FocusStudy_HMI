from alembic.script import ScriptDirectory
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import sqlite3
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import event
import pytest

from backend.app.main import app
from backend.app.modules.evaluation.schemas import Survey, FinalSurvey, EvaluationInput
from backend.app.modules.evaluation import repository
from backend.app.modules.evaluation.questionnaires import CATALOG

V1 = dict(questionnaire_version="session-pilot-v1", answers=dict(annoyance=1,helpfulness=None,control=4,self_reported_focus=3))
V2 = dict(V1, questionnaire_version="session-pilot-v2", prompt_exposure="not_seen")
FINAL = dict(questionnaire_version="sus-vi-pilot-v1", sus_answers=[5,1]*5, comments="v1")
META = dict(participant_code="TEST", order="A_FIRST", document_codes=["D1","D2"], consent=True)


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    dbpath=tmp_path/'evaluation.sqlite3'
    monkeypatch.setenv('FOCUSSTUDY_DB',str(dbpath))
    monkeypatch.setenv('FOCUSSTUDY_DOCS',str(tmp_path/'pdf'))
    monkeypatch.setenv('FOCUSSTUDY_MODELS',str(tmp_path/'models'))
    command.upgrade(Config('backend/alembic.ini'),'head')
    with TestClient(app) as c:
        def api(method,url,body=None,status=200,headers=None):
            r=c.request(method,'/api/v1'+url,json=body,headers={
                'X-CSRF-Token':c.cookies.get('csrf_token',''),**(headers or {})})
            assert r.status_code==status, r.text
            return r
        def login(name, register=True):
            data=dict(email=name+'@example.test',password='test-password')
            if register: api('POST','/auth/register',dict(data,name=name),201)
            api('POST','/auth/login',data)
            return api('GET','/auth/me').json()['id']
        owner=login('owner')
        def evaluation(versioned=True):
            body=dict(META)
            if versioned: body['consent_version']='participation-demo-v1'
            return api('POST','/evaluations',body,201).json()
        def session(eid,condition='A',complete=True):
            s=api('POST','/sessions',dict(evaluation_id=eid,condition=condition,goal='test',planned_duration_ms=1000,activity_mode='reading'),201).json()
            if complete:
                for action in ('start','finish'):
                    s=api('POST',f"/sessions/{s['id']}/{action}",dict(event_id=str(uuid4()),expected_state_version=s['state_version'],client_at=datetime.now(timezone.utc).isoformat())).json()
            return s['id']
        yield dict(c=c,api=api,login=login,owner=owner,evaluation=evaluation,session=session,path=dbpath)


@pytest.mark.parametrize('extra',[
    dict(prompt_exposure='unknown'),dict(prompt_exposure='seen'),
    dict(prompt_exposure='not_seen',prompt_clarity=2),dict(prompt_exposure='unsure',prompt_timeliness=1),
    dict(prompt_exposure=None,prompt_clarity=1),dict(difficulty_steps=[]),
    dict(difficulty_steps=['login']*2),dict(difficulty_steps=['login','open_session','choose_pdf','read_pdf']),
    dict(difficulty_steps=['invented']),dict(actual_experience='x'*2001),dict(expected_experience='   '),
    dict(prompt_exposure='seen',prompt_timeliness=True,prompt_clarity=3),
])
def test_v2_rejects_invalid_feedback(extra):
    with pytest.raises(ValidationError): TypeAdapter(Survey).validate_python(dict(V2,**extra))


@pytest.mark.parametrize('exposure',[None,'not_seen','unsure','seen'])
def test_v2_exposure_null_is_distinct(exposure):
    body=dict(V2,prompt_exposure=exposure)
    if exposure=='seen': body.update(prompt_timeliness=1,prompt_clarity=5)
    saved=TypeAdapter(Survey).validate_python(body)
    assert saved.prompt_exposure==exposure
    assert saved.prompt_timeliness==(1 if exposure=='seen' else None)


def test_catalog_and_schema_versions_match():
    from typing import get_args
    from backend.app.modules.evaluation.schemas import Difficulty, Priority
    assert [q[0] for q in CATALOG['session_questions']]==list(V1['answers'])
    assert len(CATALOG['sus_questions'])==10
    assert set(get_args(Difficulty))=={x[0] for x in CATALOG['difficulty_steps']}
    assert set(get_args(Priority))=={x[0] for x in CATALOG['improvement_priority']}
    assert EvaluationInput.model_validate(dict(META,consent_version=CATALOG['consent']['version']))
    for version in CATALOG['session_versions']:
        assert TypeAdapter(Survey).validate_python(dict(V1,questionnaire_version=version))
    for version in CATALOG['final_versions']:
        assert TypeAdapter(FinalSurvey).validate_python(dict(FINAL,questionnaire_version=version))
    for values in (['pdf']*2,['bad'],['pdf','navigation','prompts','other']):
        with pytest.raises(ValidationError):
            TypeAdapter(FinalSurvey).validate_python(dict(FINAL,questionnaire_version='sus-vi-pilot-v2',improvement_priority=values))


def test_consent_explicit_server_and_legacy(ctx):
    api=ctx['api']
    legacy=ctx['evaluation'](False)
    assert legacy['consent'] is True and legacy['consent_version'] is None and legacy['consented_at'] is None
    before=datetime.now(timezone.utc)
    key=str(uuid4()); body=dict(META,consent_version='participation-demo-v1')
    first=api('POST','/evaluations',body,201,{'X-Idempotency-Key':key}).json()
    second=api('POST','/evaluations',body,201,{'X-Idempotency-Key':key}).json()
    assert first==second and first['protocol_version']=='pilot-v1'
    assert datetime.fromisoformat(first['consented_at'].replace('Z','+00:00'))>=before
    for changes in (dict(consent=False),dict(consent=1),dict(consent_version='unknown'),dict(consented_at='2000-01-01T00:00:00Z')):
        api('POST','/evaluations',dict(body,**changes),422)
    api('POST','/evaluations',dict(body,participant_code='DIFFERENT'),409,{'X-Idempotency-Key':key})
    api('POST','/evaluations',{k:v for k,v in body.items() if k!='consent'},422)


def test_revisions_etag_retry_concurrency_and_admin(ctx):
    api=ctx['api']; eid=ctx['evaluation']()['id']; sid=ctx['session'](eid); path=f'/sessions/{sid}/survey'
    first=api('PUT',path,V1,headers={'If-Match':'"none"'})
    assert first.json()==V1
    etag=first.headers['etag']
    api('PUT',path,V1,headers={'If-Match':'"none"'})  # lost response retry
    changed=dict(V2,actual_experience='different')
    first_change=api('PUT',path,changed,headers={'If-Match':etag})
    api('PUT',path,dict(changed,actual_experience='stale'),409,{'If-Match':etag})
    headers={'X-CSRF-Token':ctx['c'].cookies['csrf_token'],'If-Match':first_change.headers['etag']}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda n:ctx['c'].put('/api/v1'+path,json=dict(changed,actual_experience=str(n)),headers=headers),range(2)))
    assert sorted(r.status_code for r in responses)==[200,409]
    history=f'/admin/sessions/{sid}/survey/history'
    api('GET',history,status=403)
    ctx['login']('other')
    api('GET',path,status=404);api('PUT',path,V1,status=404)
    admin=ctx['login']('admin')
    with sqlite3.connect(ctx['path']) as db: db.execute("update users set role='admin' where id=?",(admin,))
    page=api('GET',history+'?limit=1').json()
    assert page['items'][0]['payload']==V1 and page['next_cursor']=='1'
    rest=api('GET',history+'?cursor=1&limit=2').json()
    assert [r['revision'] for r in rest['items']]==[2,3] and rest['next_cursor'] is None
    assert all(r['editor_id']==ctx['owner'] and r['provenance']=='observed' for r in rest['items'])
    assert not any(secret in json.dumps(page) for secret in ('password_hash','csrf_token','token_hash','email_normalized'))
    api('GET',history+'?cursor=-1',status=422)
    api('GET',f'/admin/sessions/{uuid4()}/survey/history',status=404)
    ctx['c'].cookies.clear();api('GET',history,status=401)


@pytest.mark.parametrize('failure',['revision','current'])
def test_atomic_failure_preserves_current_and_history(ctx,monkeypatch,failure):
    api=ctx['api'];eid=ctx['evaluation']()['id'];sid=ctx['session'](eid);path=f'/sessions/{sid}/survey'
    api('PUT',path,V1)
    engine=app.state.engine
    def fail(conn,cursor,statement,parameters,context,executemany):
        target='session_survey_revisions' if failure=='revision' else 'session_surveys'
        if statement.startswith('INSERT INTO '+target+' '): raise RuntimeError('injected write failure')
    event.listen(engine,'before_cursor_execute',fail)
    try:
        with pytest.raises(RuntimeError): api('PUT',path,V2)
    finally: event.remove(engine,'before_cursor_execute',fail)
    assert api('GET',path).json()==V1
    with sqlite3.connect(ctx['path']) as db:
        assert db.execute('select count(*) from session_survey_revisions').fetchone()==(1,)


def test_legacy_snapshot_before_edit_and_cascade_scope(ctx):
    api=ctx['api']; eid=ctx['evaluation'](False)['id']; sid=ctx['session'](eid); path=f'/sessions/{sid}/survey'
    with sqlite3.connect(ctx['path']) as db:
        db.execute('insert into session_surveys(session_id,payload,submitted_at) values (?,?,?)',(sid,json.dumps(V1),'2020-01-01T00:00:00Z'))
    api('PUT',path,V1)
    with sqlite3.connect(ctx['path']) as db: assert db.execute('select count(*) from session_survey_revisions').fetchone()==(0,)
    api('PUT',path,V2)
    with sqlite3.connect(ctx['path']) as db:
        rows=db.execute('select revision,payload,provenance,editor_id,edited_at,captured_at,original_submitted_at from session_survey_revisions order by revision').fetchall()
        assert rows[0][0]==1 and json.loads(rows[0][1])==V1 and rows[0][2:5]==('legacy_snapshot',None,None)
        assert rows[0][5] != rows[0][6] and rows[0][6]=='2020-01-01T00:00:00Z'
    assert api('GET',f'/evaluations/{eid}').json()['consented_at'] is None
    other=ctx['login']('other'); other_eid=ctx['evaluation']()['id']; other_sid=ctx['session'](other_eid)
    api('PUT',f'/sessions/{other_sid}/survey',V2)
    ctx['login']('owner',False)
    api('DELETE','/users/me/study-data',status=204)
    with sqlite3.connect(ctx['path']) as db:
        assert db.execute('select session_id from session_survey_revisions').fetchall()==[(other_sid,)]
        assert db.execute('pragma foreign_key_check').fetchall()==[]
        assert db.execute('select count(*) from users').fetchone()==(2,)


def test_final_v2_gates_and_history_cascade(ctx):
    api=ctx['api'];eid=ctx['evaluation']()['id'];url=f'/evaluations/{eid}/survey'
    final=dict(FINAL,questionnaire_version='sus-vi-pilot-v2',improvement_priority=['pdf','prompts'])
    api('PUT',url,final,409)
    sid=ctx['session'](eid,complete=False)
    api('PUT',f'/sessions/{sid}/survey',V2,409)
    s=api('GET',f'/sessions/{sid}').json()
    for action in ('start','finish'):
        s=api('POST',f'/sessions/{sid}/{action}',dict(event_id=str(uuid4()),expected_state_version=s['state_version'],client_at=datetime.now(timezone.utc).isoformat())).json()
    api('PUT',f'/sessions/{sid}/survey',V1)
    sid2=ctx['session'](eid,'B');api('PUT',f'/sessions/{sid2}/survey',V2)
    api('PUT',url,FINAL);api('PUT',url,final);api('PUT',url,final)
    assert api('GET',url).json()==final
    with sqlite3.connect(ctx['path']) as db:
        assert db.execute('select count(*) from evaluation_survey_revisions').fetchone()==(2,)
    api('GET',f'/admin/evaluations/{eid}/survey/history',status=403)
    admin=ctx['login']('admin')
    with sqlite3.connect(ctx['path']) as db: db.execute("update users set role='admin' where id=?",(admin,))
    result=api('GET',f'/admin/evaluations/{eid}/survey/history').json()
    assert [r['payload']['questionnaire_version'] for r in result['items']]==['sus-vi-pilot-v1','sus-vi-pilot-v2']
    ctx['login']('owner',False)
    api('DELETE',f'/sessions/{sid}',status=204)
    with sqlite3.connect(ctx['path']) as db:
        assert db.execute('select count(*) from evaluation_survey_revisions').fetchone()==(0,)
        assert db.execute('pragma foreign_key_check').fetchall()==[]


def test_migration_preserves_legacy_on_copy_and_fresh(tmp_path,monkeypatch):
    source=tmp_path/'old.sqlite3'; upgraded=tmp_path/'copy.sqlite3'
    monkeypatch.setenv('FOCUSSTUDY_DB',str(source))
    monkeypatch.setenv('FOCUSSTUDY_DOCS',str(tmp_path/'pdf'))
    config=Config('backend/alembic.ini');command.upgrade(config,'0003_session_docs_admin')
    uid,eid,did,sid1,sid2=[str(uuid4()) for _ in range(5)]
    payload=json.dumps(dict(META,protocol_version="pilot-v1",phase="pilot"))
    with sqlite3.connect(source) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute("insert into users(id,email_normalized,name,password_hash,created_at) values (?,?,?,?,?)",(uid,'test@example.test','test','test-only','2020-01-01'))
        db.execute('insert into evaluations(id,owner_id,payload,created_at) values (?,?,?,?)',(eid,uid,payload,'2020-01-01'))
        db.execute('insert into documents(id,owner_id,filename,storage_key,file_size,sha256,page_count,created_at) values (?,?,?,?,?,?,?,?)',(did,uid,'test.pdf','test.pdf',5,'test',1,'2020-01-01'))
        for sid,condition in ((sid1,'A'),(sid2,'B')):
            db.execute("insert into study_sessions(id,owner_id,evaluation_id,document_id,goal,planned_duration_ms,activity_mode,condition,status,created_at) values (?,?,?,?,?,1000,'reading',?,'completed','2020-01-01')",(sid,uid,eid,did,'legacy',condition))
            db.execute('insert into session_documents values (?,?,?)',(sid,did,'2020-01-01'))
            db.execute('insert into session_surveys(session_id,payload,submitted_at) values (?,?,?)',(sid,json.dumps(V1),'2020-01-01T00:00:00Z'))
        db.execute('insert into evaluation_surveys(evaluation_id,payload,submitted_at) values (?,?,?)',(eid,json.dumps(FINAL),'2020-01-01T00:00:00Z'))
    before=source.read_bytes()
    with sqlite3.connect(source) as src, sqlite3.connect(upgraded) as dest: src.backup(dest)
    monkeypatch.setenv('FOCUSSTUDY_DB',str(upgraded));command.upgrade(config,'head')
    with sqlite3.connect(upgraded) as db, sqlite3.connect(source) as old:
        for table in ('users','documents','study_sessions','session_documents','session_surveys','evaluation_surveys'):
            columns = ','.join(row[1] for row in old.execute('pragma table_info('+table+')'))
            assert db.execute('select '+columns+' from '+table).fetchall()==old.execute('select '+columns+' from '+table).fetchall()
        assert db.execute('select payload,consent_version,consented_at from evaluations').fetchone()==(payload,None,None)
        assert db.execute('select count(*) from session_survey_revisions').fetchone()==(0,)
        assert db.execute('pragma integrity_check').fetchone()==('ok',)
        assert db.execute('pragma foreign_key_check').fetchall()==[]
        assert db.execute('select version_num from alembic_version').fetchone()==(ScriptDirectory.from_config(Config('backend/alembic.ini')).get_current_head(),)
    assert source.read_bytes()==before
    monkeypatch.setenv('FOCUSSTUDY_DB',str(tmp_path/'fresh.sqlite3'));command.upgrade(config,'head')
    with sqlite3.connect(tmp_path/'fresh.sqlite3') as db:
        assert db.execute('pragma integrity_check').fetchone()==('ok',)
        assert db.execute('pragma foreign_key_check').fetchall()==[]
