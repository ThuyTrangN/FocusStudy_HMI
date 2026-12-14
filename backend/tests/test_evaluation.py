from datetime import datetime, timezone
from uuid import uuid4
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pypdf import PdfWriter

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from backend.app.main import app


def test_pilot_with_real_auth_and_migrations(tmp_path, monkeypatch):
    path = tmp_path / "evaluation.sqlite"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(path))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(tmp_path / "docs"))
    config = Config("backend/alembic.ini")
    # Current application code requires the current schema. Legacy preservation
    # is covered by dedicated migration tests.
    command.upgrade(config, "head")
    with TestClient(app) as client:
        def api(method, url, payload=None, status=200):
            token = client.cookies.get("csrf_token", "")
            response = client.request(method, "/api/v1"+url, json=payload, headers={"X-CSRF-Token":token})
            assert response.status_code == status, (url, response.text)
            return response.json() if response.content else None

        def login(name, register=False):
            data = {"email":name+"@example.org","password":"password123"}
            if register:
                api("POST","/auth/register",dict(data,name=name),201)
            return api("POST","/auth/login",data)

        login("trang", True)
        stream = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(stream)
        pdf = client.post("/api/v1/documents", files={"file": ("pilot.pdf",stream.getvalue(),"application/pdf")},
                          headers={"X-CSRF-Token":client.cookies["csrf_token"]})
        assert pdf.status_code == 201
        did = pdf.json()["id"]
        ordinary = dict(document_id=did,goal="Pilot", planned_duration_ms=60000, activity_mode="reading", condition="B")
        old = api("POST","/sessions",ordinary,201)
        def command_session(s, action):
            return api("POST","/sessions/"+s["id"]+"/"+action,dict(
                event_id=str(uuid4()),expected_state_version=s["state_version"],
                client_at=datetime.now(timezone.utc).isoformat()))
        command_session(old,"cancel")
        command.upgrade(config, "head")
        assert api("GET","/sessions/"+old["id"])["status"] == "cancelled"
        client.cookies.clear()
        api("GET","/evaluations",status=401)
        login("trang")
        meta = dict(participant_code="P01",order="B_FIRST",document_codes=["DOC1","DOC2"],consent=True)
        eid = api("POST","/evaluations",meta,201)["id"]
        request_key = str(uuid4())
        headers = {"X-CSRF-Token":client.cookies["csrf_token"],
                   "X-Idempotency-Key":request_key}
        first = client.post("/api/v1/evaluations", json=meta, headers=headers)
        repeat = client.post("/api/v1/evaluations", json=meta, headers=headers)
        assert first.status_code == repeat.status_code == 201
        assert first.json()["id"] == repeat.json()["id"]
        changed = client.post("/api/v1/evaluations",
                              json=dict(meta, participant_code="P02"), headers=headers)
        assert changed.status_code == 409
        assert len(api("GET", "/evaluations")) == 2
        concurrent_headers = dict(headers, **{"X-Idempotency-Key":str(uuid4())})
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(
                lambda _: client.post("/api/v1/evaluations", json=meta, headers=concurrent_headers),
                range(2)))
        assert all(response.status_code == 201 for response in responses)
        assert responses[0].json()["id"] == responses[1].json()["id"]
        assert len(api("GET", "/evaluations")) == 3
        url = "/evaluations/"+eid
        data = dict(ordinary,evaluation_id=eid)
        api("POST","/sessions",dict(data,evaluation_id=str(uuid4())),404)
        login("other",True)
        api("GET",url,status=404)
        api("POST","/sessions",data,404)
        other = api("POST","/evaluations",meta,201)["id"]
        login("trang")
        api("POST","/sessions",dict(data,condition="A"),409)
        command_session(api("POST","/sessions",data,201),"cancel")
        survey = dict(questionnaire_version="session-pilot-v1",answers=dict(
            annoyance=1,helpfulness=None,control=4,self_reported_focus=3))
        final = dict(questionnaire_version="sus-vi-pilot-v1",sus_answers=[5,1]*5,comments="Dễ dùng")
        api("PUT",url+"/survey",final,409)
        for condition in ("B","A"):
            s = api("POST","/sessions",dict(data,condition=condition),201)
            base = "/sessions/"+s["id"]
            api("PUT",base+"/survey",survey,409)
            s = command_session(s,"start")
            now = datetime.now(timezone.utc).isoformat()
            batch = dict(batch_id=str(uuid4()),items=[dict(type="key",count=2,at=now)])
            api("POST",base+"/interactions",batch)
            api("POST",base+"/interactions",batch)
            api("POST",base+"/interactions",dict(batch,items=[dict(batch["items"][0],count=3)]),409)
            api("POST",base+"/interactions",dict(batch,items=batch["items"]*101),422)
            api("POST",base+"/interactions",dict(batch,batch_id=str(uuid4()),items=[dict(batch["items"][0],at="2000-01-01T00:00:00Z")]),409)
            note = dict(event_id=str(uuid4()),label="neutral",start_ms=0,end_ms=0,scope="technical-test")
            api("POST",base+"/annotations",note,403)
            monkeypatch.setenv("FOCUSSTUDY_TECHNICAL_ANNOTATORS",api("GET","/auth/me")["id"])
            monkeypatch.setenv("FOCUSSTUDY_TECHNICAL_SESSIONS",s["id"])
            api("POST",base+"/annotations",note)
            api("POST",base+"/annotations",note)
            api("POST",base+"/annotations",dict(note,label="no_face"),409)
            api("POST",base+"/annotations",dict(note,start_ms=1),422)
            command_session(s,"finish")
            api("POST","/sessions",dict(data,condition=condition),409)
            api("PUT",base+"/survey",dict(survey,questionnaire_version="old"),422)
            api("PUT",base+"/survey",dict(survey,answers={}),422)
            api("PUT",base+"/survey",survey)
            api("PUT",base+"/survey",survey)
            assert api("GET",base+"/survey")==survey
        for answers in ([1]*9,[True]*10,[6]*10):
            api("PUT",url+"/survey",dict(final,sus_answers=answers),422)
        api("PUT",url+"/survey",final)
        assert api("GET",url+"/survey")==final
        assert api("GET",url)["pair_complete"]
        with sqlite3.connect(path) as reopened:
            assert reopened.execute("select count(*) from interaction_items").fetchone()==(2,)
            assert reopened.execute("pragma foreign_key_check").fetchall()==[]
        api("DELETE",base,status=204)
        assert not api("GET",url)["pair_complete"]
        api("DELETE","/users/me/study-data",status=204)
        assert api("GET","/evaluations")==[]
        assert client.get("/api/v1/documents/"+did+"/file").content == stream.getvalue()
        with sqlite3.connect(path) as reopened:
            for table in ("annotations","interaction_items","interaction_batches","session_surveys","evaluation_surveys"):
                assert reopened.execute("select count(*) from "+table).fetchone()==(0,)
        login("other")
        assert api("GET","/evaluations/"+other)["id"]==other
