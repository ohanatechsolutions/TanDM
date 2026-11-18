import hashlib
import hmac
import json
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tandm.app import COOKIE, Settings, connect, create_app, store_session


@pytest.fixture
def ctx(tmp_path):
    settings = Settings(DATABASE=str(tmp_path / 'tandm.sqlite3'), ORIGIN='http://127.0.0.1:8000',
        BOOTSTRAP_EMAIL='admin@example.org', META_APP_SECRET='test-secret',
        META_VERIFY_TOKEN='test-verify', META_PAGE_ID='page-7', META_INSTAGRAM_ID='ig-8')
    app = create_app(settings)
    client = TestClient(app, base_url='http://127.0.0.1:8000')
    with connect(settings) as db:
        admin_id = db.execute("INSERT INTO users(email,google_sub,name) VALUES ('admin@example.org','google-1','Admin')").lastrowid
        agent_id = db.execute("INSERT INTO users(email,google_sub,name) VALUES ('agent@example.org','google-2','Agent')").lastrowid
        org_id = db.execute("SELECT id FROM organizations").fetchone()[0]
        db.execute("INSERT INTO memberships VALUES (?,?,?)",(org_id,admin_id,'admin'))
        db.execute("INSERT INTO memberships VALUES (?,?,?)",(org_id,agent_id,'agent'))
        admin_token,admin_csrf = store_session(db,admin_id)
        agent_token,agent_csrf = store_session(db,agent_id)
    return client,settings,org_id,(admin_token,admin_csrf,admin_id),(agent_token,agent_csrf,agent_id)


def session(client, identity):
    client.cookies.set(COOKIE,identity[0]); return {'X-CSRF-Token':identity[1], 'Origin':'http://127.0.0.1:8000'}


def webhook(client, provider='page', bus='page-7', mid='m-1', sender='customer-9', text='Hello from customer'):
    payload={'object':provider,'entry':[{'id':bus,'messaging':[{'sender':{'id':sender},
        'recipient':{'id':bus},'timestamp':int(time.time()*1000),
        'message':{'mid':mid,'text':text}}]}]}
    raw=json.dumps(payload).encode()
    signature='sha256='+hmac.new(b'test-secret',raw,hashlib.sha256).hexdigest()
    return client.post('/webhooks/meta',content=raw,headers={'X-Hub-Signature-256':signature})


def test_health_and_browser_assets(ctx):
    client,*_=ctx
    assert client.get('/health').json()=={'status':'ok'}
    assert '<title>TanDM' in client.get('/').text
    assert client.get('/static/app.js').status_code==200
    assert client.get('/static/no.js').status_code==404
    assert 'default-src' in client.get('/').headers['Content-Security-Policy']


def test_google_not_configured_and_auth_required(ctx):
    client,_,org,admin,agent=ctx
    assert client.get('/auth/google',follow_redirects=False).status_code==503
    assert client.get('/api/me').status_code==401
    assert client.get(f'/api/conversations?org_id={org}').status_code==401
    session(client,admin)
    assert client.get('/api/me').json()['organizations'][0]['role']=='admin'


def test_webhook_verify_signature_dedupe_and_both_channels(ctx):
    client,settings,org,admin,agent=ctx
    assert client.get('/webhooks/meta?hub.mode=subscribe&hub.verify_token=test-verify&hub.challenge=hello').text=='hello'
    assert client.get('/webhooks/meta?hub.mode=subscribe&hub.verify_token=bad').status_code==403
    assert client.post('/webhooks/meta',content=b'{}').status_code==403
    assert webhook(client).json()['inserted']==1
    assert webhook(client).json()['inserted']==0
    assert webhook(client,'instagram','ig-8','ig-1','ig-customer','DM question').json()['inserted']==1
    assert webhook(client,'page','unapproved','x').json()['inserted']==0
    with connect(settings) as db:
        assert db.execute('SELECT count(*) FROM messages').fetchone()[0]==2
        assert db.execute('SELECT count(*) FROM conversations').fetchone()[0]==2
    session(client,admin)
    rows=client.get(f'/api/conversations?org_id={org}').json()['items']
    assert {r['provider'] for r in rows}=={'facebook','instagram'}
    detail=client.get(f'/api/conversations/{rows[0]["id"]}').json()
    assert detail['send_available'] is False
    assert len(detail['messages'])==1


def test_assign_notes_and_role_enforcement(ctx):
    client,settings,org,admin,agent=ctx
    webhook(client)
    with connect(settings) as db: conv=db.execute('SELECT id FROM conversations').fetchone()[0]
    headers=session(client,agent)
    assert client.post(f'/api/conversations/{conv}/notes',json={'body':'Team only'},headers=headers).status_code==403
    assert client.post(f'/api/conversations/{conv}/assign',json={'assignee_id':admin[2]},headers=headers).status_code==403
    assert client.post(f'/api/conversations/{conv}/assign',json={'assignee_id':agent[2]}).status_code==403 # CSRF
    assert client.post(f'/api/conversations/{conv}/assign',json={'assignee_id':agent[2]},headers=headers).status_code==200
    assert client.post(f'/api/conversations/{conv}/notes',json={'body':'Call tomorrow'},headers=headers).status_code==200
    assert client.post(f'/api/conversations/{conv}/notes',json={'body':'   '},headers=headers).status_code==422
    data=client.get(f'/api/conversations/{conv}').json()
    assert data['notes'][0]['body']=='Call tomorrow'
    assert len(client.get(f'/api/conversations?org_id={org}&filter=mine').json()['items'])==1


def test_admin_controls_team_replies_and_cross_org_denial(ctx):
    client,settings,org,admin,agent=ctx
    headers=session(client,agent)
    assert client.post(f'/api/team?org_id={org}',json={'email':'new@example.org','role':'admin'},headers=headers).status_code==403
    assert client.post(f'/api/saved-replies?org_id={org}',json={'title':'Hello','body':'Aloha'},headers=headers).status_code==403
    headers=session(client,admin)
    assert client.post(f'/api/team?org_id={org}',json={'email':'NEW@EXAMPLE.ORG','role':'agent'},headers=headers).status_code==200
    assert client.post(f'/api/saved-replies?org_id={org}',json={'title':'Greetings','body':'Aloha!'},headers=headers).status_code==200
    assert client.post(f'/api/saved-replies?org_id={org}',json={'title':'Greetings','body':'Duplicate'},headers=headers).status_code==409
    assert client.get(f'/api/saved-replies?org_id={org}').json()['items'][0]['body']=='Aloha!'
    assert client.get('/api/team?org_id=999999').status_code==403
    assert client.post(f'/api/team?org_id={org}',json={'email':'invalid','role':'admin'},headers=headers).status_code==422
    with connect(settings) as db:
        assert db.execute('SELECT count(*) FROM audit_events').fetchone()[0]>=2


def test_logout_origin_and_session_expiry(ctx):
    client,settings,org,admin,agent=ctx
    headers=session(client,admin)
    assert client.post('/auth/logout',headers={**headers,'Origin':'https://evil.example'}).status_code==403
    assert client.post('/auth/logout',headers=headers).status_code==200
    assert client.get('/api/me').status_code==401
    session(client,agent)
    with connect(settings) as db: db.execute('UPDATE sessions SET expires_at=0 WHERE user_id=?',(agent[2],))
    assert client.get('/api/me').status_code==401


def test_reject_invalid_webhook_and_unsanctioned_echo(ctx):
    client,settings,*_=ctx
    assert client.post('/webhooks/meta',content=b'x'*270000,headers={'Content-Length':'270000'}).status_code==413
    raw=b'{"object":"unknown","entry":[]}'
    sig='sha256='+hmac.new(b'test-secret',raw,hashlib.sha256).hexdigest()
    assert client.post('/webhooks/meta',content=raw,headers={'X-Hub-Signature-256':sig}).status_code==400
    assert webhook(client,sender='page-7').json()['inserted']==0
    assert webhook(client,text='Hello').json()['inserted']==1