"""Explicit local-only demo setup; never run from application startup."""
from pathlib import Path
import os
import sqlite3
import sys
from datetime import datetime

root=Path(__file__).resolve().parents[2]
if not (root/'backend/app').is_dir():
    root=Path(r'D:\Trang\HMI')
sys.path.insert(0,str(root))
os.chdir(root)
database=root/'data/study-flow-tests/20261212-194142-249608/browser.sqlite3'
email='ui.admin.demo@example.test'
password='FocusStudyAdmin123!'
if not database.is_file():
    raise SystemExit('Fixed UI demo database is missing; do not create an admin in another database.')
from backend.app.modules.auth.service import hash_password, verify_password
from uuid import uuid4
with sqlite3.connect(database) as db:
    if not db.execute("SELECT 1 FROM users WHERE email_normalized='ui.v4.demo@example.test'").fetchone():
        raise SystemExit('This is not the expected UI demo database.')
    existing=db.execute('SELECT role,password_hash FROM users WHERE email_normalized=?',(email,)).fetchone()
    if existing:
        if existing[0]!='admin' or not verify_password(password,existing[1]):
            raise SystemExit('Demo admin already exists with different settings; no account was modified.')
    else:
        backup=root/'data/backups'/('before-ui-demo-admin-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.sqlite3')
        backup.parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(backup) as target:
            db.backup(target)
        db.execute('INSERT INTO users(id,email_normalized,name,password_hash,role,created_at) VALUES (?,?,?,?,?,?)',
            (str(uuid4()),email,'Admin demo',hash_password(password),'admin',datetime.now().isoformat()))
        db.commit()
        print('Created local demo admin; backup:',backup)
print('Ready:',email)
