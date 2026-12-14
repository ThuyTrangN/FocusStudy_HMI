import csv
import io
import json
from itertools import combinations
from uuid import uuid4
import sqlite3
import pytest
from backend.tests.evaluation.test_versioned_surveys import ctx, V1, V2
from backend.tests.evaluation.test_admin import admin, complete
from backend.app.modules.evaluation import repository

def rows(response):
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["cache-control"]=="private, no-store"
    assert response.content.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))

COMBOS=[g for n in (1,2,3) for g in combinations(("sessions","surveys","feedback"),n)]

@pytest.mark.parametrize("groups",COMBOS)
def test_groups_one_row_no_cross_product(ctx,groups):
    eid,sid=complete(ctx);admin(ctx);api=ctx["api"]
    response=api("GET","/admin/evaluations/export.csv?"+"&".join("groups="+g for g in groups))
    result=rows(response);assert len(result)==1
    row=result[0];assert row["evaluation_id"]==eid
    assert ("sessions_json" in row)==("sessions" in groups)
    assert ("current_final_survey_json" in row)==("surveys" in groups)
    assert ("participant_feedback_json" in row)==("feedback" in groups)
    if "sessions" in groups:
        sessions=json.loads(row["sessions_json"]);assert len(sessions)==2
        assert all("planned_duration_ms" in s and "active_ms" in s for s in sessions)
        assert all("answers" not in s and "survey" not in s for s in sessions)
    if "surveys" in groups:
        assert len(json.loads(row["current_session_surveys_json"]))==2
        assert json.loads(row["current_final_survey_json"])["sus_answers"]==[5,1]*5

@pytest.mark.parametrize("query",["groups=","groups=bad","groups=sessions,feedback","groups=sessions&groups=sessions"])
def test_invalid(ctx,query):
    admin(ctx);ctx["api"]("GET","/admin/evaluations/export.csv?"+query,status=422)

def test_default_legacy_format(ctx):
    complete(ctx);admin(ctx)
    row=rows(ctx["api"]("GET","/admin/evaluations/export.csv"))[0]
    assert "sessions_current_json" in row and "final_survey_json" in row
    assert "sessions_json" not in row and len(row)==18

def test_filters_empty_caps_and_permissions(ctx,monkeypatch):
    eid,sid=complete(ctx);ctx["evaluation"]()
    url="/admin/evaluations/export.csv?groups=sessions"
    ctx["api"]("GET",url,status=403)
    ctx["c"].cookies.clear();ctx["api"]("GET",url,status=401)
    admin(ctx)
    assert len(rows(ctx["api"]("GET",url+"&status=complete&order=A_FIRST&questionnaire_scope=final&questionnaire_version=sus-vi-pilot-v1")))==1
    assert rows(ctx["api"]("GET",url+"&participant_code=NOTFOUND"))==[]
    monkeypatch.setattr(repository,"ADMIN_MAX_EVALUATIONS",1)
    ctx["api"]("GET",url,status=422)
    monkeypatch.setattr(repository,"ADMIN_MAX_EVALUATIONS",1000)
    monkeypatch.setattr(repository,"ADMIN_MAX_SESSIONS",1)
    ctx["api"]("GET",url,status=422)

def test_feedback_current_and_csv_escaping(ctx):
    eid,sid=complete(ctx);api=ctx["api"]
    text='=SUM(1,2)\nGóp ý "tiếng Việt"'
    api("PUT",f"/sessions/{sid}/survey",dict(V2,actual_experience=text))
    admin(ctx)
    url=f"/admin/sessions/{sid}/survey/review"
    token=api("GET",url).json()["source_token"]
    api("PATCH",url,dict(source_token=token,internal_note='@note,"nội bộ"\nDòng hai',handled=True))
    result=rows(api("GET","/admin/evaluations/export.csv?groups=feedback"))[0]
    entries=json.loads(result["participant_feedback_json"])
    handling=json.loads(result["admin_feedback_reviews_json"])
    item=next(x for x in entries if x["target_id"]==sid)
    assert item["participant_feedback"]["actual_experience"]==text
    review=next(x for x in handling if x["target_id"]==sid)["admin_review"]
    assert review["handled"]
    assert "source_payload" not in review
    assert "answers" not in json.dumps(item)
    ctx["login"]("owner",register=False)
    api("PUT",f"/sessions/{sid}/survey",dict(V2,actual_experience="New"))
    ctx["login"]("admin",register=False)
    exported=rows(api("GET","/admin/evaluations/export.csv?groups=feedback"))[0]
    entries=json.loads(exported["participant_feedback_json"])
    handling=json.loads(exported["admin_feedback_reviews_json"])
    review=next(x for x in handling if x["target_id"]==sid)["admin_review"]
    assert not review["handled"] and review["internal_note"]==""
    assert text not in json.dumps(entries,ensure_ascii=False)

def test_missing_durations_and_foreign_owner_session_excluded(ctx):
    eid,sid=complete(ctx);api=ctx["api"]
    other=ctx["login"]("other")
    with sqlite3.connect(ctx["path"]) as db:
        db.execute("DELETE FROM session_intervals WHERE session_id=?",(sid,))
        db.execute("INSERT INTO study_sessions(id,owner_id,evaluation_id,goal,planned_duration_ms,activity_mode,condition,status,state_version,config_version,model_versions_json,created_at) VALUES (?,?,?,?,?,'reading','A','cancelled',0,'1.0','{}','2026-01-01')",
                   (str(uuid4()),other,eid,"PRIVATE",999999))
    admin(ctx)
    response=api("GET","/admin/evaluations/export.csv?groups=sessions")
    sessions=json.loads(rows(response)[0]["sessions_json"])
    assert len(sessions)==2 and "PRIVATE" not in response.text
    missing=next(s for s in sessions if s["session_id"]==sid)
    assert missing["active_ms"] is None and missing["duration_source"]=="missing"
    assert missing["planned_duration_ms"]==1000


def test_csv_injection_and_interval_cap(ctx,monkeypatch):
    from backend.app.modules.evaluation import selected_export
    eid,sid=complete(ctx)
    with sqlite3.connect(ctx["path"]) as db:
        db.execute("UPDATE evaluations SET payload=json_set(payload,'$.participant_code',?) WHERE id=?",('=1+1',eid))
    admin(ctx)
    response=ctx["api"]("GET","/admin/evaluations/export.csv?groups=sessions")
    assert rows(response)[0]["participant_code"]=="'=1+1"
    monkeypatch.setattr(selected_export,"MAX_INTERVALS",0)
    result=ctx["api"]("GET","/admin/evaluations/export.csv?groups=sessions",status=422)
    assert result.json()["error"]["code"]=="ADMIN_SCOPE_TOO_LARGE"
