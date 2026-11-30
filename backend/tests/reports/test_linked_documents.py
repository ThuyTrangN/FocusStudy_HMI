"""Real API flows on migrated fixture data only; no production storage."""
from datetime import datetime, timezone
from uuid import uuid4
import csv
import io
from backend.tests.evaluation.test_versioned_surveys import ctx, V1
from backend.tests.documents.test_documents import pdf


def test_current_links_detach_delete_preserve_session_survey_and_owner(ctx):
    api=ctx['api'];client=ctx['c'];eid=ctx['evaluation']()['id'];sid=ctx['session'](eid,complete=False)
    response=client.post('/api/v1/documents',files={'file':('=Tiếng Việt.pdf',pdf(),'application/pdf')},headers={'X-CSRF-Token':client.cookies['csrf_token']})
    assert response.status_code==201;did=response.json()['id']
    base=f'/sessions/{sid}'
    api('PUT',base+'/documents/'+did)
    report=api('GET',base+'/report').json()
    assert report['documents_scope']=='currently_linked'
    assert report['linked_documents'][0]['filename']=='=Tiếng Việt.pdf'
    assert set(report['linked_documents'][0])=={'document_id','filename','linked_at'}
    api('DELETE',base+'/documents/'+did)
    assert api('GET',base+'/report').json()['linked_documents']==[]
    api('GET',f'/documents/{did}/file')
    api('PUT',base+'/documents/'+did)
    api('PUT',base+'/active-document/'+did)
    for action in ('start','finish'):
        snapshot=api('GET',base).json()
        api('POST',base+'/'+action,dict(event_id=str(uuid4()),expected_state_version=snapshot['state_version'],client_at=datetime.now(timezone.utc).isoformat()))
    api('PUT',base+'/survey',V1)
    before=api('GET',base+'/report').json()
    csv_rows=list(csv.reader(io.StringIO(api('GET',base+'/export.csv').content.decode('utf-8-sig'))))
    assert ['linked_documents','[0].filename',"'=Tiếng Việt.pdf",''] in csv_rows
    api('DELETE','/documents/'+did,status=204)
    after=api('GET',base+'/report').json()
    assert after['linked_documents']==[] and after['summary']==before['summary']
    assert after['as_of']==before['as_of'] and after['state_version']>before['state_version']
    assert api('GET',base+'/survey').json()==V1
    assert '=Tiếng Việt.pdf' not in api('GET',base+'/export.csv').text
    ctx['login']('other')
    for endpoint in ('report','events','export.csv'):
        api('GET',base+'/'+endpoint,status=404)
