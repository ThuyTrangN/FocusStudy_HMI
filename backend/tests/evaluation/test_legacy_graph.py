from alembic.script import ScriptDirectory
"""Historical graph fixture; assigning its revision represents its true old graph."""
from pathlib import Path
import importlib.util
import sqlite3
from uuid import uuid4
import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine,URL
from sqlalchemy.exc import OperationalError
from backend.migrations.legacy_copy import reconcile_copy


def legacy(tmp_path,monkeypatch):
    source=tmp_path/'historical.sqlite3'
    monkeypatch.setenv('FOCUSSTUDY_DB',str(source));monkeypatch.setenv('FOCUSSTUDY_DOCS',str(tmp_path/'pdf'));monkeypatch.setenv('FOCUSSTUDY_MODELS',str(tmp_path/'models'))
    command.upgrade(Config('backend/alembic.ini'),'documents_001')
    ids=[str(uuid4()) for _ in range(3)]
    with sqlite3.connect(source) as db:
        db.execute("insert into users(id,email_normalized,name,password_hash,created_at) values (?,'legacy@test.invalid','fixture','test-only','2020-01-01')",(ids[0],))
        db.execute("insert into documents(id,owner_id,filename,storage_key,file_size,sha256,page_count,created_at) values (?,?,'fixture.pdf','fixture.pdf',5,'test',1,'2020-01-01')",(ids[1],ids[0]))
        db.execute("insert into study_sessions(id,owner_id,document_id,goal,planned_duration_ms,activity_mode,condition,status,created_at) values (?,?,?,'fixture',1000,'reading','A','ready','2020-01-01')",(ids[2],ids[0],ids[1]))
    engine=create_engine(URL.create('sqlite',database=str(source)))
    with engine.begin() as conn:
        # 0003's operations are unchanged from the published documents_001 parent;
        # execute directly to reproduce that historical database, NOT stamp an upgrade.
        spec=importlib.util.spec_from_file_location('old0003',Path('backend/migrations/versions/0003_session_documents_and_admin_role.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with Operations.context(MigrationContext.configure(conn)): module.upgrade()
        conn.exec_driver_sql("update alembic_version set version_num='0003_session_docs_admin'")
    engine.dispose()
    return source


def test_known_old_graph_requires_copy_reconciliation(tmp_path,monkeypatch):
    source=legacy(tmp_path,monkeypatch);before=source.read_bytes()
    failed=tmp_path/'failed-upgrade.sqlite3'
    with sqlite3.connect(source) as src,sqlite3.connect(failed) as dest:src.backup(dest)
    monkeypatch.setenv('FOCUSSTUDY_DB',str(failed))
    with pytest.raises(OperationalError,match='no such table: evaluations'):command.upgrade(Config('backend/alembic.ini'),'head')
    copy=reconcile_copy(source,tmp_path/'reconciled.sqlite3')
    monkeypatch.setenv('FOCUSSTUDY_DB',str(copy));command.upgrade(Config('backend/alembic.ini'),'head')
    with sqlite3.connect(copy) as db,sqlite3.connect(source) as old:
        for table in ('users','documents','study_sessions','session_documents'):
            columns=','.join('"'+r[1]+'"' for r in old.execute('pragma table_xinfo('+table+')'))
            assert db.execute('select '+columns+' from '+table).fetchall()==old.execute('select '+columns+' from '+table).fetchall()
        assert db.execute('select role from users').fetchone()==('user',)
        assert db.execute('select count(*) from evaluations').fetchone()==(0,)
        assert db.execute('select count(*) from session_survey_revisions').fetchone()==(0,)
        assert db.execute('pragma integrity_check').fetchall()==[('ok',)]
        assert db.execute('pragma foreign_key_check').fetchall()==[]
        assert db.execute('select version_num from alembic_version').fetchone()==(ScriptDirectory.from_config(Config('backend/alembic.ini')).get_current_head(),)
    assert source.read_bytes()==before
    with pytest.raises(ValueError,match='new database'):reconcile_copy(source,copy)
    with pytest.raises(ValueError,match='known legacy'):reconcile_copy(copy,tmp_path/'refused.sqlite3')


def test_reconciliation_refuses_ambiguous_legacy_links(tmp_path,monkeypatch):
    source=legacy(tmp_path,monkeypatch)
    with sqlite3.connect(source) as db:db.execute("update study_sessions set evaluation_id='unknown-legacy-owner'")
    before=source.read_bytes();destination=tmp_path/'must-not-exist.sqlite3'
    with pytest.raises(ValueError,match='ownership'):reconcile_copy(source,destination)
    assert not destination.exists() and source.read_bytes()==before


def test_copy_includes_committed_wal_rows(tmp_path,monkeypatch):
    source=legacy(tmp_path,monkeypatch)
    with sqlite3.connect(source) as writer:
        assert writer.execute('pragma journal_mode=WAL').fetchone()==('wal',)
        writer.execute("insert into users(id,email_normalized,name,password_hash,created_at) values (?,'wal@test.invalid','fixture','test-only','2020-01-01')",(str(uuid4()),))
        writer.commit()
        assert Path(str(source)+'-wal').stat().st_size > 0
        copy=reconcile_copy(source,tmp_path/'wal-copy.sqlite3')
        with sqlite3.connect(copy) as db:
            assert db.execute('select count(*) from users').fetchone()==(2,)
            assert db.execute("select count(*) from users where role='user'").fetchone()==(2,)
            assert db.execute('pragma foreign_key_check').fetchall()==[]
        assert writer.execute('select count(*) from users').fetchone()==(2,)
