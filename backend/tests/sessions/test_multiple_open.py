from backend.tests.sessions.test_sessions import auth_client
from backend.tests.sessions.test_break_countdown import command


def test_many_ready_paused_sessions_keep_only_one_active_timer(auth_client):
    c=auth_client
    def create(goal):
        r=c.post('/api/v1/sessions',json=dict(goal=goal,planned_duration_ms=1500000,activity_mode='reading',condition='A'))
        assert r.status_code==201,r.text
        return r.json()
    def act(s,action,status=200):
        r=c.post('/api/v1/sessions/'+s['id']+'/'+action,json=command(s))
        assert r.status_code==status,r.text
        return r.json()
    a,b=create('A'),create('B')
    a=act(a,'start')
    error=act(b,'start',409)
    assert error['error']['code']=='ACTIVE_SESSION_EXISTS'
    assert error['error']['details']['active_session_id']==a['id']
    assert c.get('/api/v1/sessions/'+b['id']).json()['status']=='ready'
    a=act(a,'pause');frozen=a['active_ms']
    b=act(b,'start');b=act(b,'break')
    third=create('Third while another rests')
    act(a,'resume',409)
    b=act(b,'pause');a=act(a,'resume');a=act(a,'pause')
    all_rows=c.get('/api/v1/sessions?page=1&limit=100').json()
    assert all_rows['total_items']==3
    assert {r['status'] for r in all_rows['items']}=={'ready','paused'}
    assert c.get('/api/v1/sessions/'+third['id']).json()['active_ms']==0
    assert a['active_ms']>=frozen
    assert c.get('/api/v1/sessions/'+a['id']).json()['active_ms']==a['active_ms']


def test_many_ready_sessions_can_be_created_without_duplicates(auth_client):
    c=auth_client
    ids=[]
    for n in range(12):
        r=c.post('/api/v1/sessions',json=dict(goal=f'Study {n}',planned_duration_ms=60000,activity_mode='reading',condition='A'))
        assert r.status_code==201,r.text
        ids.append(r.json()['id'])
    assert len(set(ids))==12
    page=c.get('/api/v1/sessions?page=2&limit=10&status=ready').json()
    assert page['total_items']==12 and page['total_pages']==2 and len(page['items'])==2


def test_concurrent_start_cannot_run_two_timers(auth_client):
    from concurrent.futures import ThreadPoolExecutor
    c=auth_client
    sessions=[c.post('/api/v1/sessions',json=dict(goal='Parallel',planned_duration_ms=60000,activity_mode='reading',condition='A')).json() for _ in range(2)]
    def start(s):
        return c.post('/api/v1/sessions/'+s['id']+'/start',json=command(s)).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses=list(pool.map(start,sessions))
    assert sorted(statuses)==[200,409]
    rows=c.get('/api/v1/sessions?status=running').json()['items']
    assert len(rows)==1


def test_multiple_session_migration_preserves_data_and_refuses_lossy_downgrade(tmp_path,monkeypatch):
    from alembic import command as migrations
    from alembic.config import Config
    from backend.app.core.database import open_engine
    from backend.app.modules.auth.models import UserModel
    from backend.app.modules.sessions.models import StudySessionModel
    from sqlalchemy.orm import Session
    from datetime import datetime,timezone
    import sqlite3,pytest
    path=tmp_path/'multiple.sqlite3';monkeypatch.setenv('FOCUSSTUDY_DB',str(path))
    config=Config('backend/alembic.ini');migrations.upgrade(config,'head')
    engine=open_engine(path)
    with Session(engine) as db:
        user=UserModel(email_normalized='migration@example.test',name='Migration',password_hash='unused');db.add(user);db.flush()
        rows=[StudySessionModel(owner_id=user.id,goal=str(n),planned_duration_ms=60000,activity_mode='reading',condition='A',status='ready') for n in range(2)]
        db.add_all(rows);db.commit()
        ids=[r.id for r in rows]
    with pytest.raises(RuntimeError,match='multiple unfinished'):
        migrations.downgrade(config,'20261215_02')
    with sqlite3.connect(path) as db:
        assert db.execute('select count(*) from study_sessions').fetchone()[0]==2
        assert db.execute('select version_num from alembic_version').fetchone()[0]=='20261215_03'
    with Session(engine) as db:
        row=db.get(StudySessionModel,ids[1]);row.status='cancelled';row.ended_at=datetime.now(timezone.utc);db.commit()
    migrations.downgrade(config,'20261215_02');migrations.upgrade(config,'head')
    with sqlite3.connect(path) as db:
        assert db.execute('select count(*) from study_sessions').fetchone()[0]==2
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
    engine.dispose()
