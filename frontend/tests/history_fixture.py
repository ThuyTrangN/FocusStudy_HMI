"""Historical report data, restricted to the dedicated history-test database."""
from pathlib import Path
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import sqlite3,sys,json
root=Path(__file__).resolve().parents[2]
db=Path((root/'data/ui-v5-image05/test-database.txt').read_text()).resolve()
assert db.is_relative_to((root/'data/history-tests').resolve()) and db.name=='history.sqlite3'
sid,kind=sys.argv[1:3];c=sqlite3.connect(str(db));c.execute('pragma foreign_keys=on')
base=datetime.fromisoformat(sys.argv[3]) if len(sys.argv)>3 else datetime.now(timezone.utc)-timedelta(hours=1);end=base+timedelta(minutes=25)
stamp=lambda d:d.replace(tzinfo=None).isoformat(sep=' ',timespec='microseconds')
c.execute('update study_sessions set status=?,created_at=?,started_at=?,ended_at=?,camera_history_started_at=? where id=?',('completed',stamp(base),stamp(base),stamp(end),None if kind in ('unknown','partial') else stamp(base),sid))
c.execute('delete from session_intervals where session_id=?',(sid,))
for a,b,k in [(0,10,'active'),(10,12,'paused'),(12,20,'active'),(20,25,'break')]:c.execute('insert into session_intervals(id,session_id,kind,started_at,ended_at) values(?,?,?,?,?)',(str(uuid4()),sid,k,stamp(base+timedelta(minutes=a)),stamp(base+timedelta(minutes=b))))
if kind in ('used','partial'):
 for a,b,reason in [(0,8,'off'),(12,17,'disconnect')]:
  c.execute('insert into camera_intervals(id,session_id,stream_id,started_at,last_seen_at,ended_at,end_reason) values(?,?,?,?,?,?,?)',(str(uuid4()),sid,str(uuid4()),stamp(base+timedelta(minutes=a)),stamp(base+timedelta(minutes=b)),stamp(base+timedelta(minutes=b)),reason))
 for n in range(3):
  at=base.replace(microsecond=0)+timedelta(seconds=30+n)
  c.execute('insert into signal_summaries(session_id,bucket_start,samples_json,last_context,last_frame_id) values(?,?,?,?,?)',(sid,stamp(at),json.dumps([[0,None,None if n<2 else 'eyes_unavailable',False]]),json.dumps([str(uuid4()),1,None]),n))
c.commit();c.close()
