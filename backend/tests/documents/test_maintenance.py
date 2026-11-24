import hashlib
import os
import sqlite3
import time
from uuid import uuid4
import pytest
from backend.app.modules.documents import maintenance as m


@pytest.fixture
def store(tmp_path):
    db=tmp_path/'db.sqlite3'; root=tmp_path/'pdf'; root.mkdir()
    with sqlite3.connect(db) as c:
        c.execute('create table documents(storage_key text,file_size integer,sha256 text)')
    return db,root


def add(store, metadata=True, suffix=''):
    db,root=store; key=uuid4().hex+'.pdf'; data=b'%PDF-test-recovery'
    (root/(key+suffix)).write_bytes(data)
    if metadata:
        with sqlite3.connect(db) as c:
            c.execute('insert into documents values (?,?,?)',(key,len(data),hashlib.sha256(data).hexdigest()))
    return key


def apply(store,monkeypatch,action,keys):
    monkeypatch.setattr(m,'process_alive',lambda pid:False)
    return m.reconcile(*store,apply=True,action=action,keys=keys,confirmed=True,pids=[123])


def test_report_does_not_change_files_or_db(store):
    db,root=store
    restored=add(store,suffix='.deleting'); orphan=add(store,False)
    deleted=add(store,False,'.deleting'); missing=add(store); (root/missing).unlink()
    conflict=add(store); (root/(conflict+'.deleting')).write_bytes(b'evidence')
    old=uuid4().hex+'.part'; (root/old).write_bytes(b'old'); os.utime(root/old,(0,0))
    fresh=uuid4().hex+'.part'; (root/fresh).write_bytes(b'upload')
    before={p.name:p.read_bytes() for p in root.iterdir()}; db_before=db.read_bytes()
    report=m.reconcile(db,root)
    assert {i['kind'] for i in report['issues']}=={'restore_candidate','orphan_pdf','orphan_deleting','missing','conflict','stale_part','recent_part'}
    assert before=={p.name:p.read_bytes() for p in root.iterdir()} and db.read_bytes()==db_before


def test_restore_and_repeat_safe(store,monkeypatch):
    key=add(store,suffix='.deleting'); db_before=store[0].read_bytes()
    assert apply(store,monkeypatch,'restore',[key])['actions'][0]['result']=='moved'
    assert (store[1]/key).read_bytes()==b'%PDF-test-recovery'
    assert apply(store,monkeypatch,'restore',[key])['actions'][0]['result']=='no_candidate'
    assert store[0].read_bytes()==db_before


def test_conflict_and_corrupt_restore_refused(store,monkeypatch):
    key=add(store); (store[1]/(key+'.deleting')).write_bytes(b'evidence')
    assert apply(store,monkeypatch,'restore',[key])['actions'][0]['result']=='refused'
    (store[1]/key).unlink()
    assert apply(store,monkeypatch,'restore',[key])['actions'][0]['result']=='error'
    assert (store[1]/(key+'.deleting')).read_bytes()==b'evidence'


def test_quarantine_retains_bytes_and_repeat(store,monkeypatch):
    keys=[add(store,False),add(store,False,'.deleting')+'.deleting']
    report=apply(store,monkeypatch,'quarantine-orphans',keys)
    assert all(a['result']=='moved' for a in report['actions'])
    files=list((store[1]/'.quarantine').iterdir())
    assert len(files)==2 and all(p.read_bytes()==b'%PDF-test-recovery' for p in files)
    assert all(a['result']=='no_candidate' for a in apply(store,monkeypatch,'quarantine-orphans',keys)['actions'])


def test_part_requires_offline_and_age(store,monkeypatch):
    root=store[1]; old=uuid4().hex+'.part'; fresh=uuid4().hex+'.part'
    for key in (old,fresh): (root/key).write_bytes(b'partial')
    os.utime(root/old,(0,0))
    with pytest.raises(ValueError): m.reconcile(*store,apply=True,action='quarantine-parts',keys=[old])
    with pytest.raises(ValueError): m.reconcile(*store,apply=True,action='quarantine-parts',keys=[old],confirmed=True,pids=[os.getpid()])
    assert (root/old).exists() and (root/fresh).exists()
    result=apply(store,monkeypatch,'quarantine-parts',[old,fresh])['actions']
    assert [a['result'] for a in result]==['moved','refused']
    assert (root/fresh).exists()


def test_invalid_metadata_fails_closed(store,monkeypatch):
    with sqlite3.connect(store[0]) as c: c.execute("insert into documents values ('../private.pdf',1,'x')")
    report=m.reconcile(*store)
    assert '../private.pdf' not in str(report)
    with pytest.raises(ValueError): apply(store,monkeypatch,'restore',['../private.pdf'])


def test_move_never_overwrites(store):
    from backend.app.modules.documents.file_storage import move_no_replace
    a=store[1]/'a';b=store[1]/'b';a.write_bytes(b'a');b.write_bytes(b'b')
    with pytest.raises(OSError): move_no_replace(a,b)
    assert a.read_bytes()==b'a' and b.read_bytes()==b'b'


def test_actual_stopped_process_check():
    import subprocess, sys
    process=subprocess.Popen([sys.executable,'-c','pass'])
    process.wait(timeout=10)
    assert m.process_alive(process.pid) is False
    assert m.process_alive(os.getpid()) is True


def test_cli_default_report_and_refusal(store,capsys):
    import json
    key=add(store,False)
    args=['--db',str(store[0]),'--storage',str(store[1])]
    assert m.main(args)==0
    assert json.loads(capsys.readouterr().out)['mode']=='dry-run'
    assert m.main(args+['--apply','--action','quarantine-orphans','--key',key])==2
    assert 'confirm-all-writers-stopped' in capsys.readouterr().out
    assert (store[1]/key).exists()


def test_apply_explicit_action_and_key_required(store,monkeypatch):
    monkeypatch.setattr(m,'process_alive',lambda pid:False)
    for kwargs in ({},{'action':'restore'},{'keys':['a']}):
        with pytest.raises(ValueError):
            m.reconcile(*store,apply=True,confirmed=True,pids=[123],**kwargs)
