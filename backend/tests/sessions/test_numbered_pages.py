from datetime import datetime, timedelta, timezone
import pytest
from backend.tests.sessions.test_sessions_history import history_ctx

def test_direct_jump_filters_sort_and_empty(history_ctx):
    client = history_ctx[0] if isinstance(history_ctx, tuple) else history_ctx['client']
    full = client.get('/api/v1/sessions?limit=100&sort_by=goal&sort_order=asc').json()['items']
    r=client.get('/api/v1/sessions',params=dict(page=3,limit=2,sort_by='goal',sort_order='asc'))
    assert r.status_code == 200, r.text
    result=r.json()
    assert [s['id'] for s in result['items']] == [s['id'] for s in full[4:5]]
    assert (result['page'],result['limit'],result['total_items'],result['total_pages']) == (3,2,5,3)
    assert result['has_previous'] and not result['has_next']
    first=client.get('/api/v1/sessions',params=dict(page=1,limit=2,sort_by='goal',sort_order='asc',as_of=result['as_of'])).json()
    assert [s['id'] for s in first['items']] == [s['id'] for s in full[:2]]
    assert not first['has_previous'] and first['has_next']
    filtered=client.get('/api/v1/sessions?page=2&limit=1&q=Math&status=completed&status=cancelled').json()
    assert filtered['total_items']==2 and filtered['total_pages']==2
    assert len(filtered['items'])==1
    empty=client.get('/api/v1/sessions?page=1&q=missing').json()
    assert empty['items']==[] and empty['total_items']==empty['total_pages']==0
    beyond=client.get('/api/v1/sessions?page=999&limit=2').json()
    assert beyond['items']==[] and beyond['total_items']==5
    # Cursor clients retain the original response shape.
    old=client.get('/api/v1/sessions?limit=2').json()
    assert set(old)=={'items','next_cursor'}
    assert client.get('/api/v1/sessions',params=dict(limit=2,cursor=old['next_cursor'])).status_code==200

@pytest.mark.parametrize('params', [dict(page=0),dict(page=-1),dict(page=1,cursor='bad'),dict(as_of='2026-01-01T00:00:00Z'),dict(page=1,as_of=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()),dict(page=1,as_of='2026-01-01T00:00:00')])
def test_invalid_pagination(history_ctx,params):
    client = history_ctx[0] if isinstance(history_ctx, tuple) else history_ctx['client']
    assert client.get('/api/v1/sessions',params=params).status_code==422


def test_cutoff_and_owner_scope(history_ctx):
    client, _ = history_ctx
    early=client.get('/api/v1/sessions',params=dict(page=1,limit=2,as_of='2026-01-01T00:00:00Z')).json()
    assert early['total_items']==0
    client.post('/api/v1/auth/register',json=dict(email='pages-other@example.test',name='Other',password='pass1234'))
    response=client.post('/api/v1/auth/login',json=dict(email='pages-other@example.test',password='pass1234'))
    assert response.status_code==200
    own=client.get('/api/v1/sessions?page=1&limit=2').json()
    assert own['items']==[] and own['total_items']==0
    client.cookies.clear()
    assert client.get('/api/v1/sessions?page=1').status_code==401


def test_total_active_time_covers_all_filtered_pages(history_ctx):
    client,_=history_ctx
    all_rows=client.get('/api/v1/sessions?limit=100&status=completed&status=cancelled').json()['items']
    page=client.get('/api/v1/sessions?page=1&limit=1&status=completed&status=cancelled').json()
    assert page['total_items']==len(all_rows)
    assert page['total_active_ms']==sum(s['active_ms'] for s in all_rows)
    empty=client.get('/api/v1/sessions?page=1&q=absent&status=completed&status=cancelled').json()
    assert empty['total_active_ms']==0
