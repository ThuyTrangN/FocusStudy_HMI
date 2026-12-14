import csv
import io
import json
import sqlite3
from copy import deepcopy
from uuid import uuid4
import pytest
from sqlalchemy import event
from backend.app.main import app
from backend.app.modules.evaluation.calculations import sus_score
from backend.app.modules.evaluation import repository
from backend.app.modules.reports.export import safe
from backend.tests.evaluation.test_versioned_surveys import ctx, V1, V2, FINAL


@pytest.mark.parametrize('answers,score', [([3]*10,50),([5,1]*5,100),([1,5]*5,0),([1]*10,50),([5]*10,50)])
def test_sus_known(answers,score):
    before=deepcopy(answers)
    assert sus_score('sus-vi-pilot-v1',answers)==dict(status='available',score=score)
    assert sus_score('sus-vi-pilot-v2',answers)['score']==score
    assert answers==before


@pytest.mark.parametrize('answers',[None,[],[3]*9,[3]*11,[None]*10,[True]*10,[0]*10,[6]*10,['3']*10,[3.0]*10,'3333333333'])
def test_sus_invalid(answers):
    assert sus_score('sus-vi-pilot-v1',answers)==dict(status='invalid_answers',score=None)
    assert sus_score('unknown',answers)==dict(status='unsupported_version',score=None)


def admin(ctx):
    uid=ctx['login']('admin')
    with sqlite3.connect(ctx['path']) as db: db.execute("update users set role='admin' where id=?",(uid,))


def complete(ctx):
    api=ctx['api'];e=ctx['evaluation'](False);sid=ctx['session'](e['id'])
    api('PUT',f'/sessions/{sid}/survey',V1)
    b=ctx['session'](e['id'],'B');api('PUT',f'/sessions/{b}/survey',V2)
    api('PUT',f"/evaluations/{e['id']}/survey",FINAL)
    # An edit is a revision, not an additional sample.
    api('PUT',f'/sessions/{sid}/survey',V2)
    return e['id'],sid


def test_admin_permissions_filters_summary_export(ctx):
    api=ctx['api']; eid,sid=complete(ctx); empty=ctx['evaluation']()['id']
    paths=['/admin/evaluations','/admin/evaluations/summary','/admin/evaluations/export.csv',f'/admin/evaluations/{eid}',f'/admin/evaluations/{eid}/survey/history',f'/admin/sessions/{sid}/survey/history']
    for path in paths: api('GET',path,status=403)
    ctx['c'].cookies.clear()
    for path in paths: api('GET',path,status=401)
    admin(ctx)
    for path in paths: api('GET',path)
    page=api('GET','/admin/evaluations?limit=1').json()
    assert page['total_evaluations']==2 and page['next_cursor']
    second=api('GET','/admin/evaluations',headers={}).json()
    cursor=page['next_cursor']
    import base64
    malformed=json.loads(base64.urlsafe_b64decode(cursor))
    malformed['after'][1]=123
    encoded=base64.urlsafe_b64encode(json.dumps(malformed).encode()).decode()
    api('GET','/admin/evaluations?cursor='+encoded,status=422)
    tail=api('GET','/admin/evaluations?limit=1&cursor='+cursor).json()
    assert tail['items'][0]['id']!=page['items'][0]['id']
    assert tail['next_cursor'] is None
    api('GET','/admin/evaluations?status=complete&cursor='+cursor,status=422)
    for query in ('cursor=bad','limit=101','status=bad','order=bad','created_from=2020-01-01','created_from=2026-01-02T00:00:00Z&created_to=2026-01-01T00:00:00Z','questionnaire_version=session-pilot-v2','questionnaire_scope=wrong&questionnaire_version=x'):
        api('GET','/admin/evaluations?'+query,status=422)
    detail=api('GET',f'/admin/evaluations/{eid}').json()
    assert detail['pair_complete'] and detail['final_submitted'] and detail['sus']['score']==100
    assert detail['consent_status']=='legacy' and detail['consented_at'] is None
    assert len(detail['sessions'])==2
    api('GET',f'/admin/evaluations/{uuid4()}',status=404)
    filters='status=complete&questionnaire_scope=final&questionnaire_version=sus-vi-pilot-v1&order=A_FIRST'
    items=api('GET','/admin/evaluations?'+filters).json()['items']
    summary=api('GET','/admin/evaluations/summary?'+filters).json()
    exported=api('GET','/admin/evaluations/export.csv?'+filters)
    assert exported.content.startswith(b'\xef\xbb\xbf')
    csv_rows=list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    assert [r['id'] for r in items]==[r['Mã buổi thử'] for r in csv_rows]==[eid]
    assert summary['total_evaluations']==1 and summary['pair_complete']==1
    assert summary['sus_by_version']==[dict(version='sus-vi-pilot-v1',submitted=1,sample_size=1,not_calculable=0,mean_score=100)]
    assert summary['session_surveys_by_version']=={'session-pilot-v2':2}
    assert not any(k in json.dumps(detail) for k in ('password_hash','token_hash','csrf_token','storage_key','owner_id','email_normalized'))
    # Every admin view leaves the owner route private.
    api('GET',f'/evaluations/{eid}',status=404)
    api('GET',f'/sessions/{sid}/survey',status=404)


def test_cursor_detects_edits_and_query_count_is_bounded(ctx):
    api=ctx['api'];eid,sid=complete(ctx);ctx['evaluation']();admin(ctx)
    statements=[]
    def observe(conn,cursor,statement,*args):
        if statement.lstrip().upper().startswith('SELECT'): statements.append(statement)
    event.listen(app.state.engine,'before_cursor_execute',observe)
    try: page=api('GET','/admin/evaluations?limit=1').json()
    finally: event.remove(app.state.engine,'before_cursor_execute',observe)
    # 2 identity reads + 3 bulk data queries, independent of number of evaluations/sessions.
    assert len(statements)<=5
    with sqlite3.connect(ctx['path']) as db:
        db.execute('update session_surveys set payload=? where session_id=?',(json.dumps(dict(V2,actual_experience='changed')),sid))
    api('GET','/admin/evaluations?limit=1&cursor='+page['next_cursor'],status=409)


def test_unknown_version_invalid_sus_and_csv_safety(ctx):
    api=ctx['api'];eid,sid=complete(ctx)
    with sqlite3.connect(ctx['path']) as db:
        db.execute('update evaluation_surveys set payload=? where evaluation_id=?',(json.dumps(dict(FINAL,questionnaire_version='future-v9')),eid))
        payload=json.loads(db.execute('select payload from evaluations where id=?',(eid,)).fetchone()[0])
        payload['participant_code']=' \t=HYPERLINK("bad")'
        db.execute('update evaluations set payload=? where id=?',(json.dumps(payload),eid))
        db.execute('update session_surveys set payload=? where session_id=?',(json.dumps(dict(V2,actual_experience='<img src=x>\n"Tiếng Việt"')),sid))
    admin(ctx)
    view=api('GET',f'/admin/evaluations/{eid}').json()
    assert view['final_survey']['status']=='unsupported_version' and view['sus']['score'] is None
    summary=api('GET','/admin/evaluations/summary').json()
    assert summary['sus_by_version'][0]['sample_size']==0 and summary['sus_by_version'][0]['not_calculable']==1
    csv_rows=list(csv.DictReader(io.StringIO(api('GET','/admin/evaluations/export.csv').content.decode('utf-8-sig'))))
    assert csv_rows[0]['Mã người tham gia'].startswith("'")
    assert csv_rows[0]['[Điều kiện A] Trải nghiệm thực tế']=='<img src=x>\n"Tiếng Việt"'
    with sqlite3.connect(ctx['path']) as db:
        db.execute('update evaluation_surveys set payload=? where evaluation_id=?',(json.dumps(dict(FINAL,sus_answers=[True]*10)),eid))
    assert api('GET',f'/admin/evaluations/{eid}').json()['sus']==dict(status='invalid_answers',score=None)


@pytest.mark.parametrize('value',['=1',' +1','-2',' @cmd','\ttext',' \ttext',' \rtext',' \ntext',' \t=1'])
def test_formula_policy_all_cells(value):
    assert safe(value)=="'"+value


def test_scope_limit_is_explicit_not_truncated(ctx,monkeypatch):
    ctx['evaluation']();ctx['evaluation']();admin(ctx)
    monkeypatch.setattr(repository,'ADMIN_MAX_EVALUATIONS',1)
    for path in ('','/summary','/export.csv'):
        result=ctx['api']('GET','/admin/evaluations'+path,status=422)
        assert result.json()['error']['code']=='ADMIN_SCOPE_TOO_LARGE'


def test_b_first_cancelled_retry_missing_and_owner_progress_agree(ctx):
    from backend.tests.evaluation.test_versioned_surveys import META
    from datetime import datetime, timezone
    api=ctx['api'];eid=api('POST','/evaluations',dict(META,order='B_FIRST'),201).json()['id']
    cancelled=ctx['session'](eid,'B',False)
    snap=api('GET',f'/sessions/{cancelled}').json()
    api('POST',f'/sessions/{cancelled}/cancel',dict(event_id=str(uuid4()),expected_state_version=snap['state_version'],client_at=datetime.now(timezone.utc).isoformat()))
    first=ctx['session'](eid,'B');api('PUT',f'/sessions/{first}/survey',V1)
    second=ctx['session'](eid,'A')
    before=api('GET',f'/evaluations/{eid}').json()
    admin(ctx)
    detail=api('GET',f'/admin/evaluations/{eid}').json()
    assert len(detail['sessions'])==3 and detail['sessions'][0]['status']=='cancelled'
    assert detail['pair_complete']==before['pair_complete']==False
    assert detail['next_condition']==before['next_condition'] is None
    assert detail['status']=='incomplete'
    assert detail['sessions'][-1]['survey']['status']=='not_submitted'
    ctx['login']('owner',False);api('PUT',f'/sessions/{second}/survey',V2)
    completed=api('GET',f'/evaluations/{eid}').json()
    ctx['login']('admin',False)
    assert api('GET',f'/admin/evaluations/{eid}').json()['pair_complete']==completed['pair_complete']==True
    ctx['login']('owner',False);api('DELETE',f'/sessions/{first}',status=204)
    missing=api('GET',f'/evaluations/{eid}').json();ctx['login']('admin',False)
    detail=api('GET',f'/admin/evaluations/{eid}').json()
    assert detail['pair_complete']==missing['pair_complete']==False
    assert detail['next_condition']==missing['next_condition'] is None


def test_dates_exact_duplicate_participant_and_private_pdf(ctx):
    from backend.tests.documents.test_documents import pdf
    api=ctx['api'];first=ctx['evaluation']()['id'];second=ctx['evaluation']()['id']
    r=ctx['c'].post('/api/v1/documents',files={'file':('private.pdf',pdf(),'application/pdf')},headers={'X-CSRF-Token':ctx['c'].cookies['csrf_token']})
    assert r.status_code==201;did=r.json()['id']
    with sqlite3.connect(ctx['path']) as db:
        db.execute('update evaluations set created_at=? where id=?',('2020-01-01T00:00:00+00:00',first))
        db.execute('update evaluations set created_at=? where id=?',('2020-02-01T00:00:00+00:00',second))
    admin(ctx)
    assert len(api('GET','/admin/evaluations?participant_code=TEST').json()['items'])==2
    assert api('GET','/admin/evaluations?participant_code=TES').json()['items']==[]
    url='/admin/evaluations?created_from=2020-01-01T07:00:00%2B07:00&created_to=2020-01-01T00:00:00Z'
    assert [r['id'] for r in api('GET',url).json()['items']]==[first]
    api('GET',f'/documents/{did}/file',status=404)
    api('GET',f'/documents/{did}',status=404)


def test_csv_export_flattens_readable_survey_columns(ctx):
    api = ctx['api']
    eid = ctx['evaluation']()['id']
    sid_a = ctx['session'](eid, 'A')
    api('PUT', f'/sessions/{sid_a}/survey', dict(V2, difficulty_steps=['choose_pdf', 'read_pdf'], actual_experience='=FORMULA', prompt_exposure='seen', prompt_timeliness=4, prompt_clarity=5))
    sid_b = ctx['session'](eid, 'B')
    api('PUT', f'/sessions/{sid_b}/survey', V1)
    api('PUT', f'/evaluations/{eid}/survey', dict(
        FINAL,
        questionnaire_version='sus-vi-pilot-v2',
        improvement_priority=['pdf', 'prompts'],
        comments='Tot',
    ))
    admin(ctx)
    exported = api('GET', '/admin/evaluations/export.csv')
    rows = list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    assert len(rows) == 1
    row = rows[0]
    assert row['Thứ tự A/B'] == 'A rồi B'
    assert row['[Điều kiện A] Phiên bản khảo sát'] == 'session-pilot-v2'
    assert row['[Điều kiện A] Bước gặp khó khăn (tối đa 3)'] == 'Chọn hoặc gắn PDF; Đọc PDF'
    assert row['[Điều kiện A] Trải nghiệm thực tế'] == "'=FORMULA"
    assert row['[Điều kiện A] Bạn đã thấy lời nhắc trong phiên này chưa?'] == 'Đã thấy'
    assert row['[Điều kiện B] Phiên bản khảo sát'] == 'session-pilot-v1'
    assert row['[Điều kiện B] Bạn cảm thấy phiền đến mức nào?'] == str(V1['answers']['annoyance'])
    assert row['[Cuối buổi] Điểm SUS (0–100)'] == '100.0'
    assert row['[Cuối buổi] SUS 1: Tôi muốn sử dụng hệ thống này thường xuyên.'] == '5'
    assert row['[Cuối buổi] SUS 10: Tôi cần học nhiều thứ trước khi có thể sử dụng hệ thống.'] == '1'
    assert row['[Cuối buổi] Ưu tiên cải thiện demo (tối đa 3)'] == 'Đọc và quản lý PDF; Lời nhắc'
    assert row['[Cuối buổi] Nhận xét'] == 'Tot'
