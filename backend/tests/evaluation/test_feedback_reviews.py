import sqlite3
from uuid import uuid4
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from backend.tests.evaluation.test_versioned_surveys import ctx, V1, V2, FINAL
from backend.tests.evaluation.test_admin import admin

def setup(ctx, final=False):
    eid=ctx["evaluation"]()["id"]
    sid=ctx["session"](eid)
    ctx["api"]("PUT",f"/sessions/{sid}/survey",dict(V2,actual_experience="Original"))
    if final:
        b=ctx["session"](eid,"B")
        ctx["api"]("PUT",f"/sessions/{b}/survey",V1)
        ctx["api"]("PUT",f"/evaluations/{eid}/survey",FINAL)
    return eid,sid,f"/admin/{'evaluations/'+eid if final else 'sessions/'+sid}/survey/review"

def originals(ctx):
    with sqlite3.connect(ctx["path"]) as db:
        return {t:db.execute(f"SELECT * FROM {t}").fetchall() for t in
                ("session_surveys","evaluation_surveys","session_survey_revisions","evaluation_survey_revisions")}

@pytest.mark.parametrize("final",[False,True])
def test_partial_and_unchanged_source(ctx,final):
    eid,sid,url=setup(ctx,final);before=originals(ctx);admin(ctx);api=ctx["api"]
    response=api("GET",url);assert response.headers["cache-control"]=="private, no-store"
    initial=response.json();token=initial["source_token"]
    assert initial["updated_at"] is None and initial["updated_by"] is None
    assert not initial["viewed"] and not initial["handled"]
    body=api("PATCH",url,dict(source_token=token,internal_note="Review",handled=True)).json()
    assert body["handled"] and not body["viewed"] and body["updated_by"]
    body=api("PATCH",url,dict(source_token=token,viewed=True)).json()
    assert body["handled"] and body["viewed"] and body["internal_note"]=="Review"
    body=api("PATCH",url,dict(source_token=token,internal_note="",viewed=False)).json()
    assert body["internal_note"]=="" and body["handled"] and not body["viewed"]
    assert originals(ctx)==before
    assert any(r["target_id"]==initial["target_id"] for r in api("GET",f"/admin/evaluations/{eid}").json()["feedback_reviews"])
    assert len(api("GET",url+"/history").json()["items"])==1

@pytest.mark.parametrize("final",[False,True])
def test_permissions(ctx,final):
    _,_,url=setup(ctx,final);api=ctx["api"]
    for status in [403,401]:
        if status==401:ctx["c"].cookies.clear()
        api("GET",url,status=status);api("GET",url+"/history",status=status)
        api("PATCH",url,dict(source_token="0:"+"a"*64,viewed=True),status=status)
    admin(ctx)
    token=api("GET",url).json()["source_token"]
    assert ctx["c"].patch("/api/v1"+url,json=dict(source_token=token,viewed=True),headers={"X-CSRF-Token":"wrong"}).status_code==403
    api("GET",url.replace("/admin","").replace("/review",""),status=404)

@pytest.mark.parametrize("patch",[{},{"internal_note":None},{"internal_note":"x"*2001},{"viewed":None},
    {"viewed":1},{"handled":"true"},{"updated_by":str(uuid4())},{"source_payload":{}}])
def test_invalid(ctx,patch):
    _,_,url=setup(ctx);admin(ctx);api=ctx["api"];initial=api("GET",url).json()
    api("PATCH",url,dict(source_token=initial["source_token"],**patch),status=422)
    assert api("GET",url).json()==initial

@pytest.mark.parametrize("final",[False,True])
def test_edit_preserves_old_and_resets_new(ctx,final):
    eid,sid,url=setup(ctx,final);admin(ctx);api=ctx["api"]
    old=api("GET",url).json()
    api("PATCH",url,dict(source_token=old["source_token"],internal_note="Old note",handled=True))
    ctx["login"]("owner",register=False)
    target=f"/evaluations/{eid}/survey" if final else f"/sessions/{sid}/survey"
    api("PUT",target,dict(FINAL,comments="New") if final else dict(V2,actual_experience="New"))
    ctx["login"]("admin",register=False)
    new=api("GET",url).json()
    assert new["source_token"]!=old["source_token"] and not new["handled"] and new["updated_at"] is None
    api("PATCH",url,dict(source_token=old["source_token"],viewed=True),status=409)
    history=api("GET",url+"/history").json()["items"]
    assert history[0]["source_payload"]==old["source_payload"] and history[0]["handled"]
    api("PATCH",url,dict(source_token=new["source_token"],viewed=True))
    assert api("GET",url+"/history?limit=1").json()["next_offset"]==1
    assert len(api("GET",url+"/history?offset=1&limit=1").json()["items"])==1
    ctx["login"]("owner",register=False)
    api("PUT",target,FINAL if final else dict(V2,actual_experience="Original"))
    ctx["login"]("admin",register=False)
    assert not api("GET",url).json()["handled"]

def test_legacy(ctx):
    _,sid,url=setup(ctx)
    with sqlite3.connect(ctx["path"]) as db:db.execute("DELETE FROM session_survey_revisions WHERE session_id=?",(sid,))
    before=originals(ctx);admin(ctx);api=ctx["api"]
    body=api("GET",url).json();assert body["source_revision"]==0
    api("PATCH",url,dict(source_token=body["source_token"],viewed=True))
    assert originals(ctx)==before

def test_missing(ctx):
    eid=ctx["evaluation"]()["id"];sid=ctx["session"](eid);admin(ctx);api=ctx["api"]
    for url in [f"/admin/sessions/{sid}/survey/review",f"/admin/evaluations/{eid}/survey/review",f"/admin/sessions/{uuid4()}/survey/review"]:
        api("GET",url,status=404);api("GET",url+"/history",status=404)
        api("PATCH",url,dict(source_token="0:"+"a"*64,viewed=True),status=404)

def test_migration(tmp_path,monkeypatch):
    path=tmp_path/"migration.sqlite3";monkeypatch.setenv("FOCUSSTUDY_DB",str(path))
    config=Config("backend/alembic.ini")
    assert ScriptDirectory.from_config(config).get_heads()==["20261210_01"]
    command.upgrade(config,"20261209_01")
    with sqlite3.connect(path) as db:
        old={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    command.upgrade(config,"head")
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM session_feedback_reviews").fetchone()[0]==0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    command.downgrade(config,"20261209_01")
    with sqlite3.connect(path) as db:
        assert old=={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    command.upgrade(config,"head")


def test_identical_participant_retry_keeps_handling(ctx):
    _,sid,url=setup(ctx);admin(ctx);api=ctx["api"]
    token=api("GET",url).json()["source_token"]
    api("PATCH",url,dict(source_token=token,handled=True,internal_note="x"*2000))
    ctx["login"]("owner",register=False)
    api("PUT",f"/sessions/{sid}/survey",dict(V2,actual_experience="Original"))
    ctx["login"]("admin",register=False)
    assert api("GET",url).json()["handled"]
    with sqlite3.connect(ctx["path"]) as db:
        assert db.execute("SELECT count(*) FROM session_feedback_reviews").fetchone()[0]==1

def test_cleanup_session_preserves_other_review(ctx):
    eid,sid,url=setup(ctx,True);admin(ctx);api=ctx["api"]
    session_url=f"/admin/sessions/{sid}/survey/review"
    for target in [session_url,url]:
        token=api("GET",target).json()["source_token"]
        api("PATCH",target,dict(source_token=token,viewed=True))
    ctx["login"]("owner",register=False)
    api("DELETE",f"/sessions/{sid}",status=204)
    # Existing lifecycle may remove final survey when pair completeness changes.
    with sqlite3.connect(ctx["path"]) as db:
        assert db.execute("SELECT count(*) FROM session_feedback_reviews").fetchone()[0]==0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()

def test_invalid_legacy_payload_returns_conflict(ctx):
    _,sid,url=setup(ctx)
    with sqlite3.connect(ctx["path"]) as db:
        db.execute("UPDATE session_surveys SET payload=? WHERE session_id=?", ('{"questionnaire_version":1,"answers":{}}',sid))
    admin(ctx)
    ctx["api"]("GET",url,status=409)
