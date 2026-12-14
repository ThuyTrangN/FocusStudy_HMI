import base64
import csv
import io
import json
import sqlite3
from itertools import combinations
import pytest
from sqlalchemy import event
from backend.app.main import app
from backend.app.modules.evaluation import repository, selected_export
from backend.tests.evaluation.test_versioned_surveys import ctx, V1, V2, FINAL
from backend.tests.evaluation.test_admin import admin, complete

def test_numbered_sorting_and_cursor_compatibility(ctx):
    api=ctx['api']
    ids=[ctx['evaluation']()['id'] for _ in range(4)]
    with sqlite3.connect(ctx['path']) as db:
        for eid,code in zip(ids,['Zebra','alpha','Beta','Beta']):
            db.execute("UPDATE evaluations SET payload=json_set(payload,'$.participant_code',?) WHERE id=?",(code,eid))
    admin(ctx)
    base='/admin/evaluations?sort_by=participant_code&sort_order=asc'
    full=api('GET',base+'&limit=100').json()['items']
    assert [r['participant_code'] for r in full]==['alpha','Beta','Beta','Zebra']
    # Jump directly to arbitrary page without reading earlier pages.
    third=api('GET',base+'&page=3&limit=1').json()
    assert third['items'][0]['id']==full[2]['id']
    assert third['total_evaluations']==third['total_pages']==4
    assert third['has_previous'] and third['has_next'] and third['next_cursor'] is None
    token=third['snapshot_token']
    first=api('GET',base+'&page=1&limit=1&snapshot_token='+token).json()
    assert first['items'][0]['id']==full[0]['id']
    assert not first['has_previous']
    assert api('GET',base+'&page=100').json()['items']==[]
    assert api('GET',base+'&page=1&participant_code=MISSING').json()['total_pages']==0
    page=api('GET',base+'&limit=2').json()
    tail=api('GET',base+'&limit=2&cursor='+page['next_cursor']).json()
    assert [r['id'] for r in page['items']+tail['items']]==[r['id'] for r in full]
    old=api('GET','/admin/evaluations?limit=1').json()
    assert set(old)=={'items','next_cursor','as_of','total_evaluations'}
    assert api('GET','/admin/evaluations?limit=1&cursor='+old['next_cursor']).json()['items']
    for suffix in ('&page=0','&page=1&cursor=x','&sort_by=unknown','&page=1&snapshot_token=bad'):
        api('GET',base+suffix,status=422)
    api('GET',base+'&page=2&sort_order=desc&snapshot_token='+token,status=422)
    with sqlite3.connect(ctx['path']) as db:
        db.execute("UPDATE evaluations SET payload=json_set(payload,'$.participant_code','changed') WHERE id=?",(ids[0],))
    api('GET',base+'&page=2&snapshot_token='+token,status=409)

def test_feedback_filters_review_tokens_and_edit_reset(ctx):
    eid,sid=complete(ctx);api=ctx['api']
    api('PUT',f'/sessions/{sid}/survey',dict(V2,actual_experience='Đọc PDF khó',difficulty_steps=['read_pdf']))
    admin(ctx)
    path='/admin/feedback'
    response=api('GET',path+'?q=PDF&kind=session&condition=A&limit=1')
    assert response.headers['cache-control']=='private, no-store'
    page=response.json();assert page['total_items']==1
    row=page['items'][0]
    assert row['target_id']==sid and row['evaluation_id']==eid and row['can_review']
    direct=api('GET',f'/admin/sessions/{sid}/survey/review').json()
    assert row['review']['source_token']==direct['source_token']
    assert 'source_payload' not in row['review']
    api('PATCH',f'/admin/sessions/{sid}/survey/review',dict(source_token=direct['source_token'],viewed=True,handled=False,internal_note='Ghi chú riêng'))
    assert api('GET',path+'?viewed=true&handled=false&q=PDF').json()['total_items']==1
    assert api('GET',path+'?viewed=false&q=PDF').json()['total_items']==0
    assert api('GET',path+'?participant_query=ES&q=PDF').json()['total_items']==1
    assert api('GET',path+'?questionnaire_scope=session&questionnaire_version=session-pilot-v2&condition=A').json()['total_items']==1
    assert api('GET',path+'?kind=final&condition=A').json()['total_items']==0
    api('GET',path+'?q=PDF&kind=session&condition=A&limit=1&snapshot_token='+page['snapshot_token'],status=409)
    ctx['login']('owner',False)
    api('PUT',f'/sessions/{sid}/survey',dict(V2,actual_experience='Nội dung mới'))
    ctx['login']('admin',False)
    changed=api('GET',path+'?kind=session&condition=A').json()['items'][0]
    assert not changed['review']['viewed'] and not changed['review']['handled']
    assert changed['review']['internal_note']==''
    api('PATCH',f'/admin/sessions/{sid}/survey/review',dict(source_token=direct['source_token'],handled=True),status=409)

def test_feedback_sort_pagination_no_missing_or_revision_duplicates(ctx):
    complete(ctx);admin(ctx);api=ctx['api']
    base='/admin/feedback?sort_by=updated_at&sort_order=desc'
    full=api('GET',base).json()
    # 2 v2 exposure responses + 1 final comment, revisions are not extra rows.
    assert full['total_items']==3
    seen=[]
    for p in range(1,4):
        row=api('GET',base+f'&page={p}&limit=1&snapshot_token='+full['snapshot_token']).json()
        seen.extend((r['kind'],r['target_id']) for r in row['items'])
    assert len(set(seen))==3
    assert api('GET','/admin/feedback?q=notfound').json()['total_items']==0
    for suffix in ('page=0','limit=101','kind=bad','handled=bad','sort_by=bad','snapshot_token=bad'):
        api('GET','/admin/feedback?'+suffix,status=422)

COMBOS=[None]+[list(g) for size in (1,2,3) for g in combinations(('sessions','surveys','feedback'),size)]
@pytest.mark.parametrize('groups',COMBOS,ids=['legacy','sessions','surveys','feedback','sessions-surveys','sessions-feedback','surveys-feedback','all'])
def test_preview_exactly_matches_csv(ctx,groups):
    eid,sid=complete(ctx);admin(ctx);api=ctx['api']
    query='&'.join('groups='+g for g in (groups or []))
    url='/admin/evaluations/export-preview'+('?' + query if query else '')
    response=api('GET',url)
    preview=response.json()
    assert response.headers['cache-control']=='private, no-store'
    assert preview['total_rows']==1 and preview['rows'][0][0]==eid
    download='/admin/evaluations/export.csv?'+query+('&' if query else '')+'preview_token='+preview['preview_token']
    csv_response=api('GET',download)
    parsed=list(csv.reader(io.StringIO(csv_response.content.decode('utf-8-sig'))))
    assert preview['columns']==parsed[0] and preview['rows']==parsed[1:]
    assert not any(word in csv_response.text for word in ('password_hash','csrf_token','storage_key','email_normalized','source_token'))
    # JSON column values are the actual CSV cells, not a different summary model.
    if groups and 'feedback' in groups:
        row=dict(zip(preview['columns'],preview['rows'][0]))
        assert len(json.loads(row['participant_feedback_json']))==3

def test_preview_pagination_filters_and_rejects_changed_selection(ctx):
    complete(ctx);ctx['evaluation']();ctx['evaluation']();admin(ctx);api=ctx['api']
    base='/admin/evaluations/export-preview?groups=surveys'
    all_rows=api('GET',base).json()
    third=api('GET',base+'&page=3&limit=1&preview_token='+all_rows['preview_token']).json()
    assert third['rows']==all_rows['rows'][2:3] and third['total_pages']==3
    empty=api('GET',base+'&participant_code=MISSING').json()
    assert empty['rows']==[] and empty['columns'] and empty['total_pages']==0
    for suffix in ('groups=','groups=bad','groups=surveys&groups=surveys','page=0','limit=101','preview_token=bad'):
        api('GET','/admin/evaluations/export-preview?'+suffix,status=422)
    api('GET','/admin/evaluations/export.csv?groups=feedback&preview_token='+all_rows['preview_token'],status=422)

def test_preview_detects_survey_review_and_running_time_changes(ctx):
    eid,sid=complete(ctx);api=ctx['api'];admin(ctx)
    path='/admin/evaluations/export-preview?groups=feedback'
    preview=api('GET',path).json()
    review=api('GET',f'/admin/sessions/{sid}/survey/review').json()
    api('PATCH',f'/admin/sessions/{sid}/survey/review',dict(source_token=review['source_token'],handled=True))
    api('GET','/admin/evaluations/export.csv?groups=feedback&preview_token='+preview['preview_token'],status=409)
    # Session-only CSV remains valid when an unrelated review changes.
    sessions=api('GET','/admin/evaluations/export-preview?groups=sessions').json()
    api('PATCH',f'/admin/sessions/{sid}/survey/review',dict(source_token=review['source_token'],internal_note='new'))
    api('GET','/admin/evaluations/export.csv?groups=sessions&preview_token='+sessions['preview_token'])

@pytest.mark.parametrize('path',['/admin/feedback','/admin/evaluations?page=1','/admin/evaluations/export-preview'])
def test_permissions_and_caps(ctx,path,monkeypatch):
    ctx['evaluation']();ctx['evaluation']();api=ctx['api']
    api('GET',path,status=403)
    ctx['c'].cookies.clear();api('GET',path,status=401)
    admin(ctx)
    monkeypatch.setattr(repository,'ADMIN_MAX_EVALUATIONS',1)
    assert api('GET',path,status=422).json()['error']['code']=='ADMIN_SCOPE_TOO_LARGE'

def test_feedback_query_count_is_bulk(ctx):
    complete(ctx);admin(ctx);statements=[]
    def observe(conn,cursor,statement,*args):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(statement)
    event.listen(app.state.engine,'before_cursor_execute',observe)
    try:
        ctx['api']('GET','/admin/feedback')
    finally:
        event.remove(app.state.engine,'before_cursor_execute',observe)
    assert len(statements)<=10

def test_running_preview_is_pinned_and_finishing_invalidates(ctx):
    from datetime import datetime, timezone
    from time import sleep
    from uuid import uuid4
    api=ctx['api']; eid=ctx['evaluation']()['id']; sid=ctx['session'](eid,complete=False)
    state=api('GET',f'/sessions/{sid}').json()
    api('POST',f'/sessions/{sid}/start',dict(event_id=str(uuid4()),expected_state_version=state['state_version'],client_at=datetime.now(timezone.utc).isoformat()))
    admin(ctx)
    preview=api('GET','/admin/evaluations/export-preview?groups=sessions').json()
    sleep(0.03)
    downloaded=api('GET','/admin/evaluations/export.csv?groups=sessions&preview_token='+preview['preview_token'])
    assert list(csv.reader(io.StringIO(downloaded.content.decode('utf-8-sig'))))[1:]==preview['rows']
    ctx['login']('owner',False)
    state=api('GET',f'/sessions/{sid}').json()
    api('POST',f'/sessions/{sid}/finish',dict(event_id=str(uuid4()),expected_state_version=state['state_version'],client_at=datetime.now(timezone.utc).isoformat()))
    ctx['login']('admin',False)
    api('GET','/admin/evaluations/export.csv?groups=sessions&preview_token='+preview['preview_token'],status=409)

def test_foreign_owner_excluded_and_unknown_payload_read_only(ctx):
    from uuid import uuid4
    eid,sid=complete(ctx);api=ctx['api']; other=ctx['login']('other')
    with sqlite3.connect(ctx['path']) as db:
        foreign=str(uuid4())
        db.execute("INSERT INTO study_sessions(id,owner_id,evaluation_id,goal,planned_duration_ms,activity_mode,condition,status,state_version,config_version,model_versions_json,created_at) VALUES (?,?,?,?,?,'reading','A','completed',0,'1.0','{}','2026-01-01')",(foreign,other,eid,'PRIVATE',1000))
        db.execute("INSERT INTO session_surveys(session_id,payload,submitted_at) VALUES (?,?,?)",(foreign,json.dumps(dict(V2,actual_experience='PRIVATE')),'2026-01-01T00:00:00Z'))
        db.execute('UPDATE session_surveys SET payload=? WHERE session_id=?',(json.dumps(dict(V2,questionnaire_version='future-v99',actual_experience='Unknown version feedback')),sid))
    admin(ctx)
    data=api('GET','/admin/feedback').json()
    assert 'PRIVATE' not in json.dumps(data)
    row=next(r for r in data['items'] if r['target_id']==sid)
    assert row['survey_status']=='unsupported_version' and not row['can_review'] and row['review'] is None
    assert row['participant_feedback']['actual_experience']=='Unknown version feedback'

def test_preview_keeps_formula_protection_and_escaped_text(ctx):
    eid,sid=complete(ctx);api=ctx['api']
    text='=SUM(1,2)\nTiếng Việt "dòng hai"'
    api('PUT',f'/sessions/{sid}/survey',dict(V2,actual_experience=text))
    with sqlite3.connect(ctx['path']) as db:
        db.execute("UPDATE evaluations SET payload=json_set(payload,'$.participant_code',?) WHERE id=?",(' =1+1',eid))
    admin(ctx)
    preview=api('GET','/admin/evaluations/export-preview?groups=feedback').json()
    row=dict(zip(preview['columns'],preview['rows'][0]))
    assert row['participant_code']=="' =1+1"
    assert next(s for s in json.loads(row['participant_feedback_json']) if s['target_id']==sid)['participant_feedback']['actual_experience']==text

def test_preview_interval_cap_matches_download(ctx,monkeypatch):
    complete(ctx);admin(ctx)
    monkeypatch.setattr(selected_export,'MAX_INTERVALS',0)
    for path in ('/admin/evaluations/export-preview?groups=sessions','/admin/evaluations/export.csv?groups=sessions'):
        assert ctx['api']('GET',path,status=422).json()['error']['code']=='ADMIN_SCOPE_TOO_LARGE'

