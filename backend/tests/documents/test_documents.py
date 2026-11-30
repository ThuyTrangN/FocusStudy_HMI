from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4
import pytest
from sqlalchemy import MetaData, Table, Column, String, text
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from backend.app.main import app
from backend.app.core.database import Base, open_engine, get_db
from backend.app.core.dependencies import require_identity
from backend.app.modules.documents.dependencies import get_storage, get_detach
from backend.app.modules.documents.file_storage import FileStorage
from backend.app.modules.documents.models import DocumentRecord
from backend.app.modules.documents import service
from backend.app.modules.sessions.models import StudySessionModel
from backend.app.modules.sessions.service import detach_document as detach

def pdf(encrypted=False, empty=False):
    writer = PdfWriter()
    if not empty: writer.add_blank_page(width=100, height=100)
    if encrypted: writer.encrypt("test-only")
    stream = BytesIO(); writer.write(stream); return stream.getvalue()

@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = open_engine(tmp_path / "test.db")
    meta = Base.metadata
    meta.create_all(engine)
    a,b = str(uuid4()),str(uuid4())
    with engine.begin() as conn:
        conn.execute(
            text("insert into users(id,email_normalized,name,password_hash,role,created_at) values (:a,:ae,:an,:ph,'user',:ts),(:b,:be,:bn,:ph,'user',:ts)"),
            dict(a=a,ae=f"{a}@t.test",an="UserA",b=b,be=f"{b}@t.test",bn="UserB",ph="x",ts="2026-01-01 00:00:00.000000"),
        )
    storage=FileStorage(tmp_path/'files')
    def database():
        with Session(engine) as db: yield db
    monkeypatch.setenv("FOCUSSTUDY_DB",str(tmp_path/'app.db'))
    monkeypatch.setenv("FOCUSSTUDY_DOCS",str(tmp_path/'appfiles'))
    app.dependency_overrides.update({get_db:database,require_identity:lambda:SimpleNamespace(id=a),get_storage:lambda:storage,get_detach:lambda:detach})
    with TestClient(app) as client: yield client,engine,storage,a,b,detach
    app.dependency_overrides.clear(); engine.dispose()

def send(c,data=None):
    return c.post('/api/v1/documents',files={'file':('../lesson.pdf',pdf() if data is None else data,'application/pdf')})

def test_lifecycle(env):
    c,e,s,a,b,detach=env
    res=send(c); assert res.status_code==201,res.text
    d=res.json(); did=d['id']; assert d['filename']=='lesson.pdf'
    assert set(d)=={'id','filename','file_size','page_count','created_at'}
    assert send(c).json()['id']==did
    assert c.get('/api/v1/documents').json()['items']==[d]
    assert c.get('/api/v1/documents?query=absent').json()['items']==[]
    assert c.get('/api/v1/documents?cursor=bad').status_code==422
    assert c.get(f'/api/v1/documents/{did}/file').content==pdf()
    with Session(e) as db:
        db.add(StudySessionModel(id='session',owner_id=a,document_id=did,goal='test',planned_duration_ms=1500000,activity_mode='reading',condition='A',status='ready',state_version=3))
        db.commit()
    app.dependency_overrides[require_identity]=lambda:SimpleNamespace(id=b)
    for suffix in ('','/file'): assert c.get(f'/api/v1/documents/{did}'+suffix).status_code==404
    assert c.delete(f'/api/v1/documents/{did}').status_code==404
    assert c.get('/api/v1/documents').json()['items']==[]
    assert send(c).json()['id']!=did
    app.dependency_overrides[require_identity]=lambda:SimpleNamespace(id=a)
    with Session(e) as db: assert str(service.get_owned_document(db,a,did).id)==did
    assert c.delete(f'/api/v1/documents/{did}').status_code==204
    with e.connect() as conn:
        assert conn.execute(text('select document_id,state_version from study_sessions')).one()==(None,4)
        assert not conn.execute(text('pragma foreign_key_check')).all()
    assert len(list(s.root.glob('*.pdf')))==1

@pytest.mark.parametrize('data',[b'',b'not pdf',b'%PDF-1.7 broken',pdf(encrypted=True),pdf(empty=True)])
def test_invalid(env,data):
    c,e,s,*_=env
    assert send(c,data).status_code==422
    assert not list(s.root.iterdir())

def test_limit(env):
    c,e,s,*_=env; s.max_bytes=10
    assert send(c).status_code==413
    assert not list(s.root.iterdir())

def test_db_failure_cleanup(env,monkeypatch):
    c,e,s,a,*_=env
    with Session(e) as db:
        monkeypatch.setattr(db,'commit',lambda:(_ for _ in ()).throw(RuntimeError('injected')))
        with pytest.raises(RuntimeError): service.upload(db,a,BytesIO(pdf()),'a.pdf',s)
    assert not list(s.root.iterdir())

def test_write_failure(env,monkeypatch):
    c,e,s,a,*_=env
    monkeypatch.setattr(s,'publish',lambda key:(_ for _ in ()).throw(OSError('injected')))
    with Session(e) as db:
        with pytest.raises(OSError): service.upload(db,a,BytesIO(pdf()),'a.pdf',s)
    assert not list(s.root.iterdir())

def test_delete_rollback(env,monkeypatch):
    c,e,s,a,b,detach=env; did=send(c).json()['id']
    with Session(e) as db:
        monkeypatch.setattr(db,'commit',lambda:(_ for _ in ()).throw(RuntimeError('injected')))
        with pytest.raises(RuntimeError): service.delete_document(db,a,did,s,detach)
    assert c.get(f'/api/v1/documents/{did}/file').status_code==200


def test_migration(tmp_path,monkeypatch):
    from alembic.config import Config
    from alembic import command
    dbpath=tmp_path/'migration.db'; monkeypatch.setenv('FOCUSSTUDY_DB',str(dbpath))
    config=Config('backend/alembic.ini')
    # Full migration chain: 0001 (core/auth/sessions) → documents_001
    # Both run cleanly on a fresh DB; users table is created by 0001 before documents_001 runs
    command.upgrade(config,'head')
    engine=open_engine(dbpath)
    with engine.connect() as conn:
        assert conn.execute(text("select name from sqlite_master where name='documents'")).scalar()=='documents'
        assert conn.execute(text("select name from sqlite_master where name='users'")).scalar()=='users'
        assert not conn.execute(text('pragma foreign_key_check')).all()
    command.downgrade(config,'base'); engine.dispose()


def test_concurrent_duplicate(env):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    c,e,s,a,*_=env
    barrier=Barrier(2)
    def run():
        with Session(e) as db:
            barrier.wait()
            return service.upload(db,a,BytesIO(pdf()),'same.pdf',s).id
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:run(),range(2)))
    assert results[0]==results[1]
    assert len(list(s.root.glob('*.pdf')))==1


def test_stream_ranges_and_unicode(env, monkeypatch):
    from pathlib import Path
    from urllib.parse import unquote
    c,e,s,a,b,_=env
    data=pdf()
    did=c.post('/api/v1/documents',files={'file':('Bài học tiếng Việt.pdf',data,'application/pdf')}).json()['id']
    url=f'/api/v1/documents/{did}/file'
    def forbidden(*args, **kwargs):
        raise AssertionError('whole-file read_bytes forbidden')
    monkeypatch.setattr(Path,'read_bytes',forbidden)
    full=c.get(url)
    assert full.status_code==200 and full.content==data
    assert full.headers['content-type']=='application/pdf'
    assert 'Bài học tiếng Việt.pdf' in unquote(full.headers['content-disposition'])
    assert full.headers['content-disposition'].startswith('inline;')
    for value,expected in [('bytes=0-9',data[:10]),('bytes=10-',data[10:]),('bytes=-10',data[-10:])]:
        r=c.get(url,headers={'Range':value})
        assert r.status_code==206 and r.content==expected
        assert int(r.headers['content-length'])==len(expected)
        assert r.headers['cache-control']=='private, no-store'
        assert r.headers['x-content-type-options']=='nosniff'
    r=c.get(url,headers={'Range':'bytes=0-9'})
    assert r.headers['content-range']==f'bytes 0-9/{len(data)}'
    beyond=c.get(url,headers={'Range':'bytes=999999-'})
    assert beyond.status_code==416 and beyond.headers['content-range']==f'bytes */{len(data)}'
    assert c.get(url,headers={'Range':'nonsense'}).status_code==400
    for tag in (full.headers['etag'],full.headers['last-modified']):
        assert c.get(url,headers={'Range':'bytes=0-9','If-Range':tag}).content==data[:10]
    r=c.get(url,headers={'Range':'bytes=0-9','If-Range':'"stale"'})
    assert r.status_code==200 and r.content==data
    app.dependency_overrides[require_identity]=lambda:SimpleNamespace(id=b)
    assert c.get(url,headers={'Range':'bytes=0-9'}).status_code==404
    app.dependency_overrides.pop(require_identity)
    assert c.get(url,headers={'Range':'bytes=0-9'}).status_code==401


@pytest.mark.parametrize('key',['../secret.pdf','bad:stream.pdf','missing.pdf'])
def test_unavailable_path_private(env,key):
    c,e,s,a,*_=env; did=send(c).json()['id']
    with Session(e) as db:
        db.get(DocumentRecord,did).storage_key=key; db.commit()
    r=c.get(f'/api/v1/documents/{did}/file')
    assert r.status_code==503
    assert key not in r.text and str(s.root) not in r.text


def test_file_disappears_before_open(env,monkeypatch):
    import anyio
    c,e,s,*_=env; did=send(c).json()['id']
    async def fail(*args,**kwargs): raise FileNotFoundError('private path')
    monkeypatch.setattr(anyio,'open_file',fail)
    r=c.get(f'/api/v1/documents/{did}/file')
    assert r.status_code==503 and 'private path' not in r.text


def test_delete_rename_failure_rolls_back(env,monkeypatch):
    c,e,s,a,b,detach=env; did=send(c).json()['id']
    def fail(*args): raise PermissionError('private path')
    monkeypatch.setattr(service,'move_no_replace',fail)
    r=c.delete(f'/api/v1/documents/{did}')
    assert r.status_code==409 and r.json()['error']['code']=='DOCUMENT_FILE_BUSY'
    assert c.get(f'/api/v1/documents/{did}/file').status_code==200


def test_delete_cleanup_reports_commit(env,monkeypatch):
    from pathlib import Path
    c,e,s,*_=env; did=send(c).json()['id']
    original=Path.unlink
    def fail(path,*args,**kwargs):
        if str(path).endswith('.deleting'): raise PermissionError('injected')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',fail)
    r=c.delete(f'/api/v1/documents/{did}')
    assert r.status_code==503 and r.json()['error']['details']['deletion_committed'] is True
    assert c.get(f'/api/v1/documents/{did}').status_code==404
    assert len(list(s.root.glob('*.deleting')))==1


def test_delete_existing_trash_never_overwritten(env):
    c,e,s,*_=env; did=send(c).json()['id']
    main=next(s.root.glob('*.pdf')); trash=main.with_name(main.name+'.deleting')
    trash.write_bytes(b'recovery evidence')
    r=c.delete(f'/api/v1/documents/{did}')
    assert r.status_code==409 and trash.read_bytes()==b'recovery evidence'
    assert c.get(f'/api/v1/documents/{did}/file').status_code==200


def test_delete_failed_compensation_preserves_recovery(env,monkeypatch):
    from backend.app.core.errors import AppError
    c,e,s,a,b,detach=env; did=send(c).json()['id']
    original=service.move_no_replace
    def move(source,target):
        if str(source).endswith('.deleting'): raise PermissionError('injected restore failure')
        original(source,target)
    monkeypatch.setattr(service,'move_no_replace',move)
    with Session(e) as db:
        monkeypatch.setattr(db,'commit',lambda:(_ for _ in ()).throw(RuntimeError('injected')))
        with pytest.raises(AppError) as error: service.delete_document(db,a,did,s,detach)
    assert error.value.details['deletion_committed'] is False
    assert c.get(f'/api/v1/documents/{did}').status_code==200
    assert len(list(s.root.glob('*.deleting')))==1


def test_large_response_reads_bounded_chunks(env,monkeypatch):
    import anyio
    c,e,s,*_=env; did=send(c).json()['id']
    main=next(s.root.glob('*.pdf')); data=pdf()+b'\n%padding'+b' '*200000
    main.write_bytes(data)
    sizes=[]; original=anyio.AsyncFile.read
    async def read(file,size=-1):
        sizes.append(size)
        assert 0<size<=65536
        return await original(file,size)
    monkeypatch.setattr(anyio.AsyncFile,'read',read)
    result=c.get(f'/api/v1/documents/{did}/file')
    assert result.content==data and len(sizes)>=4


def test_directory_is_not_served(env):
    c,e,s,*_=env; did=send(c).json()['id']
    main=next(s.root.glob('*.pdf')); main.unlink(); main.mkdir()
    assert c.get(f'/api/v1/documents/{did}/file').status_code==503


def test_symlink_is_rejected(env,monkeypatch):
    from pathlib import Path
    c,e,s,*_=env; did=send(c).json()['id']; main=next(s.root.glob('*.pdf'))
    original=Path.is_symlink
    monkeypatch.setattr(Path,'is_symlink',lambda p: True if p==main else original(p))
    assert c.get(f'/api/v1/documents/{did}/file').status_code==503


def test_commit_succeeded_but_ack_failed_does_not_restore(env,monkeypatch):
    from backend.app.core.errors import AppError
    c,e,s,a,b,detach=env; did=send(c).json()['id']
    with Session(e) as db:
        commit=db.commit
        def lost_ack(): commit(); raise RuntimeError('lost acknowledgement')
        monkeypatch.setattr(db,'commit',lost_ack)
        with pytest.raises(AppError) as error: service.delete_document(db,a,did,s,detach)
    assert error.value.details['deletion_committed'] is True
    assert c.get(f'/api/v1/documents/{did}').status_code==404
    assert not list(s.root.glob('*.pdf')) and len(list(s.root.glob('*.deleting')))==1


def test_rollback_restores_session_links_and_active_version(env,monkeypatch):
    from backend.app.modules.sessions.models import SessionDocumentModel
    c,e,s,a,b,detach=env; did=send(c).json()['id']; sid=str(uuid4())
    with Session(e) as db:
        db.add(StudySessionModel(id=sid,owner_id=a,document_id=did,goal='test',planned_duration_ms=1000,activity_mode='reading',condition='A',status='completed',state_version=3))
        db.flush(); db.add(SessionDocumentModel(session_id=sid,document_id=did)); db.commit()
    with Session(e) as db:
        monkeypatch.setattr(db,'commit',lambda:(_ for _ in ()).throw(RuntimeError('injected')))
        with pytest.raises(RuntimeError): service.delete_document(db,a,did,s,detach)
    with Session(e) as db:
        row=db.get(StudySessionModel,sid)
        assert row.document_id==did and row.state_version==3
        assert db.get(SessionDocumentModel,(sid,did)) is not None
    assert c.get(f'/api/v1/documents/{did}/file').status_code==200


def test_windows_reader_blocks_delete_without_losing_metadata(env):
    import os
    if os.name!='nt': pytest.skip('Windows file sharing semantics')
    c,e,s,*_=env; did=send(c).json()['id']; main=next(s.root.glob('*.pdf'))
    with main.open('rb') as reader:
        assert reader.read(5)==b'%PDF-'
        result=c.delete(f'/api/v1/documents/{did}')
        assert result.status_code==409
        assert c.get(f'/api/v1/documents/{did}').status_code==200
    assert c.delete(f'/api/v1/documents/{did}').status_code==204
