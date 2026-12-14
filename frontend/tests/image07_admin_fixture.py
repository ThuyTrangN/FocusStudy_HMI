import sqlite3,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
database=Path((root/'data/ui-v5-image05/test-database.txt').read_text().strip()).resolve()
assert database.is_relative_to((root/'data/history-tests').resolve())
assert database.is_file()
if sys.argv[1]=='reset':
    with sqlite3.connect(database) as db:
        db.execute('pragma foreign_keys=off')
        for (table,) in db.execute("select name from sqlite_master where type='table'").fetchall():
            if table not in ('alembic_version','sqlite_sequence'):
                db.execute('DELETE FROM "'+table.replace('"','""')+'"')
    sys.exit(0)
if sys.argv[1]=='legacy':
    with sqlite3.connect(database) as db:db.execute("update evaluations set consent_version=NULL,consented_at=NULL where id=?",(sys.argv[2],))
    sys.exit(0)
if sys.argv[1]=='unknown':
    with sqlite3.connect(database) as db:db.execute("update session_surveys set payload=json_set(payload,'$.questionnaire_version','unknown-v99') where session_id=?",(sys.argv[2],))
    sys.exit(0)
uid,role=sys.argv[1:3];assert role in ('user','admin')
with sqlite3.connect(database) as db:db.execute('update users set role=? where id=?',(role,uid))
