from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
import csv
import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError
from backend.app.main import app
from backend.app.core.database import Base, open_engine
from backend.app.core.errors import AppError
from backend.app.modules.sessions.models import StudySessionModel, SessionIntervalModel
from backend.app.modules.reports import service
from backend.app.modules.reports.calculations import time_summary
from backend.app.modules.reports.sources import SourceData, Coverage, PromptRecord, get_sources
from backend.app.modules.reports.schemas import TimelineItem

T = datetime(2026, 1, 1, tzinfo=timezone.utc)
def at(minutes): return T + timedelta(minutes=minutes)

@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("FOCUSSTUDY_DB", str(tmp_path / "test.sqlite3"))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    engine = open_engine(tmp_path / "test.sqlite3")
    Base.metadata.create_all(engine)
    engine.dispose()
    with TestClient(app) as client:
        payload = {"email":"report@example.org", "name":"Trang", "password":"password123"}
        user = client.post('/api/v1/auth/register', json=payload).json()
        login = client.post('/api/v1/auth/login', json={k:payload[k] for k in ('email','password')})
        assert login.status_code == 200
        sid = uuid4()
        with Session(app.state.engine) as db:
            db.add(StudySessionModel(id=str(sid), owner_id=user['id'], goal='=Học, tiếng Việt',
                planned_duration_ms=1020000, activity_mode='reading', condition='A',
                status='completed', started_at=T, ended_at=at(17)))
            db.flush()
            for kind,a,b in [('active',0,10),('paused',10,12),('active',12,17)]:
                db.add(SessionIntervalModel(session_id=str(sid),kind=kind,started_at=at(a),ended_at=at(b)))
            db.commit()
        yield client, sid, user['id']
    app.dependency_overrides.pop(get_sources, None)


def test_real_auth_time_csv_and_owner(setup):
    client,sid,uid=setup
    url=f'/api/v1/sessions/{sid}'
    response=client.get(url+'/report'); assert response.status_code==200, response.text
    r=response.json()
    assert r['summary']['active_ms']==900000
    assert r['summary']['paused_ms']==120000
    assert r['summary']['elapsed_ms']==1020000
    assert r['summary']['unknown_ms'] is None
    assert r['availability']['events']=='available'
    assert r['availability']['support']=='available'
    assert r['prompt_stats']['eligible']==0
    assert r['prompt_stats']['shown']==0
    assert 'no-store' in response.headers['cache-control']
    export=client.get(url+'/export.csv'); assert export.status_code==200
    assert export.content.startswith(b'\xef\xbb\xbf')
    rows=list(csv.reader(io.StringIO(export.content.decode('utf-8-sig'))))
    assert ['goal','','\'=Học, tiếng Việt',''] in rows
    assert ['summary','active_ms','900000','ms'] in rows
    client.post('/api/v1/auth/register',json={'email':'other@example.org','name':'Other','password':'password123'})
    client.post('/api/v1/auth/login',json={'email':'other@example.org','password':'password123'})
    for route in ('report','events','export.csv','export.xlsx'):
        assert client.get(url+'/'+route).status_code==404
    client.cookies.clear()
    for route in ('report','events','export.csv','export.xlsx'):
        assert client.get(url+'/'+route).status_code==401


def test_export_xlsx_structure_and_deduped_prompts(setup):
    from openpyxl import load_workbook
    from backend.app.modules.support.models import PromptRow, FeedbackRow, RatingRow
    client, sid, _ = setup
    pid = str(uuid4())
    with Session(app.state.engine) as db:
        db.add(PromptRow(
            id=pid, session_id=str(sid), kind='nudge', reason='gaze_away',
            message_key='gaze_away', choices_json=['taking_notes', 'return_to_study'],
            status='answered', eligible_at=at(3).isoformat(), sent_at=at(3).isoformat(),
            shown_at=at(3).isoformat(), closed_at=at(4).isoformat(),
            expires_at=at(5).isoformat(), policy_version='2',
        ))
        db.flush()
        db.add(FeedbackRow(
            prompt_id=pid, event_id=str(uuid4()), choice='taking_notes',
            effects_json={}, created_at=at(4).isoformat(),
        ))
        db.add(RatingRow(
            prompt_id=pid, helpful=True,
            created_at=at(4).isoformat(), updated_at=at(4).isoformat(),
        ))
        db.commit()
    resp = client.get(f'/api/v1/sessions/{sid}/export.xlsx')
    assert resp.status_code == 200, resp.text
    assert 'spreadsheetml.sheet' in resp.headers['content-type']
    assert f'focusstudy-{sid}.xlsx' in resp.headers['content-disposition']
    assert 'no-store' in resp.headers['cache-control']
    wb = load_workbook(io.BytesIO(resp.content))
    assert wb.sheetnames == ['Tổng quan phiên', 'Nhắc học & Phản hồi']
    overview_values = [cell.value for row in wb['Tổng quan phiên'].iter_rows() for cell in row if cell.value is not None]
    assert "'=Học, tiếng Việt" in overview_values
    assert '15 phút' in overview_values
    assert '2 phút' in overview_values
    prompts_sheet = wb['Nhắc học & Phản hồi']
    data_rows = [
        [cell.value for cell in row]
        for row in prompts_sheet.iter_rows(min_row=4)
        if any(cell.value is not None for cell in row)
    ]
    assert len(data_rows) == 1
    assert data_rows[0][0] == 1
    assert data_rows[0][2] == 'Hướng nhìn lệch khỏi vùng học'
    assert data_rows[0][3] == 'Đã phản hồi'
    assert data_rows[0][4] == 'Đang ghi chép'
    assert data_rows[0][6] == 'Hữu ích'


def test_timeline_cursor_filter(setup):
    client,sid,_=setup
    url=f'/api/v1/sessions/{sid}/events'
    ids=[]; cursor=None
    for _ in range(5):
        page=client.get(url,params={'limit':1,**({'cursor':cursor} if cursor else {})}).json()
        ids.extend(e['id'] for e in page['items'])
        cursor=page['next_cursor']
        if cursor is None: break
    assert len(ids)==len(set(ids))==4
    assert len(client.get(url,params={'type':'session_active'}).json()['items'])==2
    assert client.get(url,params={'cursor':'%%%'}).status_code==422
    first=client.get(url,params={'limit':1}).json()
    assert client.get(url,params={'cursor':first['next_cursor'],'type':'session_active'}).status_code==422


def test_available_sources_union_and_ratings(setup):
    client,sid,_=setup
    def event(a,b):
        return TimelineItem(id=uuid4(),type='head_down',source='head',start=at(a),end=at(b),quality=None,calibration_version=None)
    class Fixture:
        def load(self, db, session_id, as_of):
            assert session_id==sid
            return SourceData(events=[event(1,4),event(3,5)],
                coverage=Coverage(head=[(at(0),at(8))],gaze=[(at(5),at(10))],head_valid=8,head_total=10),
                calibration_ranges=[(at(-1),at(0))],
                prompts=[PromptRecord('1','answered',at(2),shown_at=at(2),feedback='taking_notes',helpful=True),
                         PromptRecord('2','shown',at(6),shown_at=at(6),helpful=False)])
    app.dependency_overrides[get_sources]=lambda:Fixture()
    r=client.get(f'/api/v1/sessions/{sid}/report').json()
    assert r['event_totals'][0]['duration_ms']==240000
    assert r['summary']['observed_ms']==600000
    assert r['summary']['unknown_ms']==300000
    assert r['summary']['calibration_ms']==60000
    assert r['quality']['gaze']['valid_ratio'] is None
    assert r['response_rate']==.5
    assert r['rating_stats']=={'rated':2,'helpful':1,'helpful_ratio':.5}
    assert r['feedback_counts']=={'taking_notes':1}


def test_event_end_is_capped_in_timeline_and_csv(setup):
    client, sid, _ = setup
    event_id = uuid4()

    class FutureEnd:
        def load(self, db, session_id, as_of):
            return SourceData(events=[TimelineItem(
                id=event_id, type='head_down', source='head',
                start=at(15), end=at(20), quality=None, calibration_version=None)])

    app.dependency_overrides[get_sources] = lambda: FutureEnd()
    base = f'/api/v1/sessions/{sid}'
    report = client.get(base + '/report').json()
    timeline = client.get(base + '/events').json()['items']
    visible = next(item for item in timeline if item['id'] == str(event_id))
    assert datetime.fromisoformat(visible['end']) == at(17)
    assert report['event_totals'][0]['duration_ms'] == 120000
    exported = client.get(base + '/export.csv').content.decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(exported)))
    ends = [row[2] for row in rows if row[0] == 'timeline' and row[1].endswith('.end')]
    assert all(datetime.fromisoformat(value) != at(20) for value in ends if value)
    assert any(datetime.fromisoformat(value) == at(17) for value in ends if value)


def test_empty_available_and_db_error_not_hidden(setup):
    client,sid,_=setup
    class Empty:
        def load(self,*args): return SourceData(events=[],prompts=[])
    app.dependency_overrides[get_sources]=lambda:Empty()
    r=client.get(f'/api/v1/sessions/{sid}/report').json()
    assert r['availability']['events']=='available'
    assert r['response_rate'] is None
    assert r['rating_stats']['helpful_ratio'] is None
    class Broken:
        def load(self,*args): raise OperationalError('query',{},Exception('failure'))
    with Session(app.state.engine) as db:
        with pytest.raises(OperationalError): service.report(sid,user_id=setup[2],db=db,sources=Broken())


def test_live_ready_and_final_without_start(setup):
    client,sid,uid=setup
    with Session(app.state.engine) as db:
        row=db.get(StudySessionModel,str(sid));row.status='running';row.ended_at=None
        last=db.query(SessionIntervalModel).filter_by(session_id=str(sid),kind='active').order_by(SessionIntervalModel.started_at.desc()).first()
        last.ended_at=None;db.commit()
        r=service.report(sid,user_id=uid,db=db,now=at(20))
        assert r.summary['active_ms']==1080000 and not r.is_final
    assert client.get(f'/api/v1/sessions/{sid}/export.csv').status_code==409
    assert client.get(f'/api/v1/sessions/{sid}/export.xlsx').status_code==409
    empty=SimpleNamespace(status='ready',started_at=None,ended_at=None)
    summary,*_=time_summary(empty,[],at(1));assert summary['elapsed_ms']==0
    empty.status='cancelled';empty.ended_at=at(1)
    assert time_summary(empty,[],at(2))[0]['elapsed_ms']==0


@pytest.mark.parametrize('ranges', [[('active',0,10),('paused',9,12)],[('active',1,0)],[('active',0,18)]])
def test_invalid_intervals(ranges):
    row=SimpleNamespace(status='completed',started_at=T,ended_at=at(17))
    intervals=[SimpleNamespace(kind=k,started_at=at(a),ended_at=at(b)) for k,a,b in ranges]
    with pytest.raises(AppError):time_summary(row,intervals,at(20))


def test_gaps_and_closed_interval_freeze():
    row=SimpleNamespace(status='completed',started_at=T,ended_at=at(17))
    intervals=[SimpleNamespace(kind='active',started_at=at(1),ended_at=None)]
    summary,*_=time_summary(row,intervals,at(100))
    assert summary['active_ms']==960000
    assert summary['unaccounted_ms']==60000


def test_live_pages_pin_cutoff_and_reject_changed_session(setup):
    client, sid, uid = setup
    with Session(app.state.engine) as db:
        row=db.get(StudySessionModel,str(sid));row.status='running';row.ended_at=None
        last=db.query(SessionIntervalModel).filter_by(session_id=str(sid)).order_by(SessionIntervalModel.started_at.desc()).first()
        last.ended_at=None;db.commit()
    cutoffs=[]
    class Fixture:
        def load(self,db,session_id,as_of):
            cutoffs.append(as_of)
            return SourceData(events=[])
    app.dependency_overrides[get_sources]=lambda:Fixture()
    base=f'/api/v1/sessions/{sid}'
    first=client.get(base+'/events',params={'as_of':at(20).isoformat(),'limit':1,'expected_state_version':0}).json()
    second=client.get(base+'/events',params={'cursor':first['next_cursor'],'limit':1}).json()
    third=client.get(base+'/events',params={'cursor':second['next_cursor'],'limit':1}).json()
    assert first['as_of']==second['as_of']==third['as_of']
    assert cutoffs==[at(20)]*3
    assert datetime.fromisoformat(third['items'][0]['end'].replace('Z','+00:00'))==at(20)
    with Session(app.state.engine) as db:
        r=service.report(sid,user_id=uid,db=db,now=at(20))
        assert r.summary['elapsed_ms']==1200000 and r.summary['active_ms']==1080000
    with Session(app.state.engine) as db:
        db.get(StudySessionModel,str(sid)).state_version+=1;db.commit()
    assert client.get(base+'/events',params={'cursor':first['next_cursor']}).status_code==409
    assert client.get(base+'/events',params={'as_of':at(21).isoformat(),'cursor':first['next_cursor']}).status_code==422
    assert client.get(base+'/events',params={'as_of':'2026-01-01T00:00:00'}).status_code==422
    assert client.get(base+'/events',params={'as_of':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}).status_code==422


def test_open_prestart_overlapping_events_and_boundaries_share_csv_cutoff(setup):
    client,sid,_=setup
    original=[TimelineItem(id=uuid4(),type='head_down',source='head',start=at(a),end=at(b) if b is not None else None,quality=None,calibration_version=None)
              for a,b in [(-2,3),(1,5),(15,None),(17,17)]]
    class Fixture:
        def load(self,*args): return SourceData(events=original)
    app.dependency_overrides[get_sources]=lambda:Fixture()
    base=f'/api/v1/sessions/{sid}'
    report=client.get(base+'/report').json()
    assert report['event_totals']==[{'type':'head_down','count':4,'duration_ms':420000}]
    assert report['quality']['any_event_ms']==420000
    rows=client.get(base+'/events',params={'type':'head_down'}).json()['items']
    assert datetime.fromisoformat(rows[0]['start'].replace('Z','+00:00'))==at(-2)
    opened=next(r for r in rows if r['id']==str(original[2].id))
    assert opened['source_end_open'] and datetime.fromisoformat(opened['end'].replace('Z','+00:00'))==at(17)
    assert original[2].end is None  # Projection never mutates producer data.
    exported=list(csv.reader(io.StringIO(client.get(base+'/export.csv').content.decode('utf-8-sig'))))
    assert ['event_totals','[0].duration_ms','420000','ms'] in exported
    assert ['as_of','',report['as_of'],''] in exported
    assert any(r[1].endswith('.source_end_open') and r[2]=='True' for r in exported)


@pytest.mark.parametrize('kind',['future','reversed','duplicate'])
def test_invalid_producer_event_is_not_silently_filtered(setup,kind):
    client,sid,_=setup
    item=TimelineItem(id=uuid4(),type='head_down',source='head',start=at(18 if kind=='future' else 5),end=at(4 if kind=='reversed' else 20),quality=None,calibration_version=None)
    class Fixture:
        def load(self,*args): return SourceData(events=[item,item] if kind=='duplicate' else [item])
    app.dependency_overrides[get_sources]=lambda:Fixture()
    for endpoint in ('report','events','export.csv','export.xlsx'):
        r=client.get(f'/api/v1/sessions/{sid}/{endpoint}')
        assert r.status_code==409 and r.json()['error']['code']=='REPORT_DATA_INVALID'
