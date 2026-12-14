from io import BytesIO
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from backend.tests.auth.test_auth import client
from backend.app.main import app

def login(c, register=True, email='settings@example.test', password='Oldpass123'):
    if register:
        assert c.post('/api/v1/auth/register',json=dict(name='Settings',email=email,password=password)).status_code==201
    r=c.post('/api/v1/auth/login',json=dict(email=email,password=password))
    assert r.status_code==200,r.text
    c.headers.update({'X-CSRF-Token':r.json()['csrf_token']})

def change(**kwargs):
    return dict(current_password='Oldpass123',new_password='Newpass456',confirm_password='Newpass456',**kwargs)

def test_name_and_email_read_only(client):
    login(client)
    r=client.patch('/api/v1/auth/me',json=dict(name='  Tên   mới  '))
    assert r.status_code==200 and r.json()['name']=='Tên mới'
    assert r.json()['email']=='settings@example.test'
    assert client.patch('/api/v1/auth/me',json=dict(name='Other',email='changed@example.test')).status_code==422
    assert client.get('/api/v1/auth/me').json()['name']=='Tên mới'

def test_password_confirm_and_revokes_other_sessions(client):
    login(client)
    with TestClient(app) as other:
        login(other,False)
        r=client.post('/api/v1/auth/me/password',json=change())
        assert r.status_code==204,r.text
        assert client.get('/api/v1/auth/me').status_code==200
        assert other.get('/api/v1/auth/me').status_code==401
    assert client.post('/api/v1/auth/login',json=dict(email='settings@example.test',password='Oldpass123')).status_code==401
    login(client,False,password='Newpass456')

@pytest.mark.parametrize('override,code,status',[
    ({'current_password':'wrong'},'CURRENT_PASSWORD_INCORRECT',400),
    ({'confirm_password':'different'},'PASSWORD_CONFIRMATION_MISMATCH',422),
    ({'new_password':'abc','confirm_password':'abc'},'WEAK_PASSWORD',422),
    ({'new_password':'x'*33,'confirm_password':'x'*33},'WEAK_PASSWORD',422),
    ({'new_password':'Oldpass123','confirm_password':'Oldpass123'},'PASSWORD_UNCHANGED',422),
])
def test_bad_password_no_mutation(client,override,code,status):
    login(client)
    r=client.post('/api/v1/auth/me/password',json={**change(),**override})
    assert r.status_code==status and r.json()['error']['code']==code
    login(client,False)

def image_bytes(format='PNG'):
    f=BytesIO();Image.new('RGB',(800,600),'green').save(f,format=format);return f.getvalue()

def test_avatar_upload_read_replace_delete_owner_only(client):
    login(client)
    assert client.get('/api/v1/auth/me').json()['avatar_url'] is None
    assert client.get('/api/v1/auth/me/avatar').status_code==404
    r=client.put('/api/v1/auth/me/avatar',files={'file':('photo.png',image_bytes(),'image/png')})
    assert r.status_code==200,r.text
    assert client.get('/api/v1/auth/me').json()['avatar_url']==r.json()['avatar_url']
    data=client.get(r.json()['avatar_url'])
    assert data.headers['content-type']=='image/png' and 'no-store' in data.headers['cache-control']
    with Image.open(BytesIO(data.content)) as img:
        assert img.size==(512,384)
    with TestClient(app) as other:
        login(other,email='other-avatar@example.test')
        assert other.get('/api/v1/auth/me/avatar').status_code==404
    assert client.put('/api/v1/auth/me/avatar',files={'file':('photo.jpg',image_bytes('JPEG'),'image/jpeg')}).status_code==200
    assert client.delete('/api/v1/auth/me/avatar').status_code==204
    assert client.delete('/api/v1/auth/me/avatar').status_code==204
    assert client.get('/api/v1/auth/me').json()['avatar_url'] is None

@pytest.mark.parametrize('data,status',[(b'<svg></svg>',422),(b'bad image',422),(b'',422),(b'x'*(5*1024*1024+1),413)], ids=['svg','corrupt','empty','oversize'])
def test_avatar_invalid_keeps_existing(client,data,status):
    login(client)
    assert client.put('/api/v1/auth/me/avatar',files={'file':('good.png',image_bytes(),'image/png')}).status_code==200
    before=client.get('/api/v1/auth/me/avatar').content
    r=client.put('/api/v1/auth/me/avatar',files={'file':('bad.png',data,'image/png')})
    assert r.status_code==status,r.text
    assert client.get('/api/v1/auth/me/avatar').content==before

def test_settings_auth_csrf_and_extra_fields(client):
    assert client.get('/api/v1/auth/me/avatar').status_code==401
    assert client.post('/api/v1/auth/me/password',json=change()).status_code==401
    login(client)
    assert client.post('/api/v1/auth/me/password',json={**change(),'email':'bad@example.test'}).status_code==422
    client.headers.pop('X-CSRF-Token')
    assert client.post('/api/v1/auth/me/password',json=change()).status_code==403
    assert client.put('/api/v1/auth/me/avatar',files={'file':('x.png',image_bytes(),'image/png')}).status_code==403
    assert client.delete('/api/v1/auth/me/avatar').status_code==403

@pytest.mark.parametrize('password', ['1234', 'abcd', 'x' * 32])
def test_password_accepts_four_to_32_characters_without_composition_rule(client,password):
    login(client)
    response=client.post('/api/v1/auth/me/password',json={**change(),'new_password':password,'confirm_password':password})
    assert response.status_code==204,response.text
    assert client.get('/api/v1/auth/me').status_code==200
    login(client,False,password=password)
