"""Cross-feature acceptance on isolated migrated fixtures only."""
import csv
import io
import json
import sqlite3
from itertools import combinations
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pypdf import PdfWriter

from backend.tests.evaluation.test_versioned_surveys import ctx, V2
from backend.tests.evaluation.test_admin import complete, admin


def pdf_session(ctx):
    api=ctx["api"]
    writer=PdfWriter()
    for _ in range(3): writer.add_blank_page(width=100,height=100)
    stream=io.BytesIO();writer.write(stream)
    response=ctx["c"].post("/api/v1/documents",
        files={"file":("acceptance.pdf",stream.getvalue(),"application/pdf")},
        headers={"X-CSRF-Token":ctx["c"].cookies.get("csrf_token","")})
    assert response.status_code==201,response.text
    did=response.json()["id"]
    session=api("POST","/sessions",dict(goal="Acceptance PDF",planned_duration_ms=60000,
                activity_mode="reading",condition="A",document_id=did),status=201).json()
    sid=session["id"]
    url=f"/sessions/{sid}/documents/{did}/position"
    assert api("GET",url).json()["updated_at"] is None
    api("PUT",url,dict(page_number=2,zoom=125))
    return sid,did,url


def cancel(ctx,sid):
    snapshot=ctx["api"]("GET",f"/sessions/{sid}").json()
    ctx["api"]("POST",f"/sessions/{sid}/cancel",dict(event_id=str(uuid4()),
               expected_state_version=snapshot["state_version"],client_at="2026-12-10T00:00:00Z"))


def data_snapshot(path):
    with sqlite3.connect(path) as db:
        names=["users","documents","study_sessions","session_documents","session_surveys",
               "evaluation_surveys","session_survey_revisions","evaluation_survey_revisions"]
        # The tracking marker is deliberately lost when downgrading to a schema
        # before camera history; upgrade must retain unknown for those rows.
        # Likewise, pre-end_reason schemas cannot reconstruct how a session ended.
        result = {}
        for name in names:
            columns = ','.join(row[1] for row in db.execute(f'PRAGMA table_info({name})')
                               if row[1] not in ('camera_history_started_at', 'end_reason'))
            result[name] = db.execute(f'SELECT {columns} FROM {name} ORDER BY 1').fetchall()
        return result


@pytest.mark.parametrize("predecessor",["20261206_01","20261209_01"])
def test_legacy_upgrade_keeps_pdf_surveys_and_history(ctx,predecessor):
    sid,did,url=pdf_session(ctx)
    cancel(ctx,sid)
    eid,session_id=complete(ctx)
    before=data_snapshot(ctx["path"])
    config=Config("backend/alembic.ini")
    # Downgrade/upgrade exclusively this fixture DB; retain old business data.
    command.downgrade(config,predecessor)
    command.upgrade(config,"head")
    assert data_snapshot(ctx["path"])==before
    position=ctx["api"]("GET",url).json()
    assert position["page_number"]==(1 if predecessor=="20261206_01" else 2)
    admin(ctx)
    before=data_snapshot(ctx["path"])  # Registration of fixture admin is intentional.
    review=ctx["api"]("GET",f"/admin/sessions/{session_id}/survey/review").json()
    assert review["updated_at"] is None and not review["handled"]
    ctx["api"]("PATCH",f"/admin/sessions/{session_id}/survey/review",
               dict(source_token=review["source_token"],handled=True))
    assert data_snapshot(ctx["path"])==before
    with sqlite3.connect(ctx["path"]) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert not db.execute("SELECT 1 FROM study_sessions WHERE end_reason IS NOT NULL").fetchall()
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == ScriptDirectory.from_config(config).get_current_head()


def test_three_features_integrated_and_csv_matches_fixture(ctx):
    api=ctx["api"]
    sid,did,url=pdf_session(ctx)
    assert api("GET",url).json()["page_number"]==2
    api("DELETE",f"/sessions/{sid}/documents/{did}")
    api("GET",url,status=404)
    api("PUT",f"/sessions/{sid}/documents/{did}")
    assert api("GET",url).json()["updated_at"] is None
    api("PUT",url,dict(page_number=3,zoom=150))
    api("DELETE",f"/documents/{did}",status=204)
    with sqlite3.connect(ctx["path"]) as db:
        assert db.execute("SELECT count(*) FROM session_document_positions").fetchone()[0]==0
    cancel(ctx,sid)
    eid,study=complete(ctx)
    # Known fixture intervals: active 10s + pause5s + break5s. Plan remains1000ms.
    with sqlite3.connect(ctx["path"]) as db:
        db.execute("DELETE FROM session_intervals WHERE session_id=?",(study,))
        db.execute("UPDATE study_sessions SET started_at='2026-12-01 10:00:00',ended_at='2026-12-01 10:00:20' WHERE id=?",(study,))
        for kind,start,end in [("active","00","10"),("paused","10","15"),("break","15","20")]:
            db.execute("INSERT INTO session_intervals(id,session_id,kind,started_at,ended_at) VALUES (?,?,?,?,?)",
                       (str(uuid4()),study,kind,f"2026-12-01 10:00:{start}",f"2026-12-01 10:00:{end}"))
    admin(ctx)
    route=f"/admin/sessions/{study}/survey/review"
    old=api("GET",route).json()
    api("PATCH",route,dict(source_token=old["source_token"],handled=True,internal_note="Old admin note"))
    ctx["login"]("owner",register=False)
    api("PUT",f"/sessions/{study}/survey",dict(V2,actual_experience="Updated feedback"))
    before=data_snapshot(ctx["path"])
    ctx["login"]("admin",register=False)
    api("PATCH",route,dict(source_token=old["source_token"],viewed=True),status=409)
    new=api("GET",route).json()
    assert not new["handled"] and new["updated_at"] is None
    api("PATCH",route,dict(source_token=new["source_token"],viewed=True,internal_note="Current admin note"))
    assert data_snapshot(ctx["path"])==before
    for n in (1,2,3):
        for groups in combinations(("sessions","surveys","feedback"),n):
            query="&".join("groups="+g for g in groups)
            response=api("GET","/admin/evaluations/export.csv?"+query+"&status=complete")
            rows=list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
            assert len(rows)==1 and rows[0]["evaluation_id"]==eid
            if "sessions" in groups:
                sessions=json.loads(rows[0]["sessions_json"])
                record=next(s for s in sessions if s["session_id"]==study)
                assert (record["active_ms"],record["paused_ms"],record["break_ms"])==(10000,5000,5000)
                assert record["planned_duration_ms"]==1000
            if "feedback" in groups:
                assert "Old admin note" not in response.content.decode("utf-8-sig")
                assert "Current admin note" in response.content.decode("utf-8-sig")
                assert "Updated feedback" in response.content.decode("utf-8-sig")
    # Exporting and reading review/history never mutate participant records.
    assert data_snapshot(ctx["path"])==before
