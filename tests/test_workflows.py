"""Additional integration/security checks with synthetic accounts and isolated providers.

Provider adapters are replaced in tests; no real customer message/email/AI is sent.
"""
import hashlib
import hmac
import json
import sqlite3
import time
import uuid
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from tandm.app import COOKIE, Settings, connect, create_app, ingest_events, store_session
from tandm.integrations import DeliveryUncertain, ProviderRejected, ask_local_ai, send_meta_message
from tandm.worker import process_one


@pytest.fixture
def env(tmp_path):
    conf = Settings(DATABASE=str(tmp_path / 'app.sqlite3'), ORIGIN='http://127.0.0.1:8000',
                    ORG_SLUG='icf', ORG_NAME='Island Craft Fairs', META_APP_SECRET='mock-secret',
                    META_PAGE_ID='page-1', META_INSTAGRAM_ID='ig-2',
                    META_FACEBOOK_TOKEN='fake-page-token', META_INSTAGRAM_TOKEN='fake-ig-token',
                    ENABLE_SENDING='true', ENABLE_AI='true')
    client = TestClient(create_app(conf), base_url=conf.origin)
    with connect(conf) as db:
        org = db.execute('SELECT id FROM organizations').fetchone()[0]
        admin = db.execute("INSERT INTO users(email,google_sub,name) VALUES ('admin@example.org','sub1','Admin')").lastrowid
        agent = db.execute("INSERT INTO users(email,google_sub,name) VALUES ('agent@example.org','sub2','Agent')").lastrowid
        db.execute('INSERT INTO memberships VALUES (?,?,?)',(org,admin,'admin'))
        db.execute('INSERT INTO memberships VALUES (?,?,?)',(org,agent,'agent'))
        a_token,a_csrf = store_session(db,admin)
        b_token,b_csrf = store_session(db,agent)
        event = {'object':'page','entry':[{'id':'page-1','messaging':[{'sender':{'id':'person-99'},
                'recipient':{'id':'page-1'}, 'timestamp':int(time.time()*1000),
                'message':{'mid':'msg-1','text':'Where is the event?'}}]}]}
        assert ingest_events(db,event)==1
        cid = db.execute('SELECT id FROM conversations').fetchone()[0]
    return client,conf,org,cid,(admin,a_token,a_csrf),(agent,b_token,b_csrf)


def login(client, actor):
    client.cookies.set(COOKIE,actor[1])
    return {'X-CSRF-Token':actor[2],'Origin':'http://127.0.0.1:8000'}


def test_customer_send_success_and_exactly_once(env, monkeypatch):
    client,conf,org,cid,admin,agent=env
    send = AsyncMock(return_value='provider-message-4')
    monkeypatch.setattr('tandm.app.send_meta_message',send)
    headers=login(client,agent)
    payload={'body':'The event begins at 10 AM','request_key':str(uuid.uuid4())}
    forbidden=client.post(f'/api/conversations/{cid}/send',json=payload,headers=headers)
    assert forbidden.status_code==403
    assert client.post(f'/api/conversations/{cid}/assign',json={'assignee_id':agent[0]},headers=headers).status_code==200
    sent=client.post(f'/api/conversations/{cid}/send',json=payload,headers=headers)
    assert sent.status_code==200 and sent.json()['status']=='sent'
    replay=client.post(f'/api/conversations/{cid}/send',json=payload,headers=headers)
    assert replay.json()['replayed'] is True
    assert send.await_count==1
    detail=client.get(f'/api/conversations/{cid}').json()
    assert detail['messages'][-1]['direction']=='outbound'
    assert detail['messages'][-1]['sender_name']=='Agent'
    assert client.post(f'/api/conversations/{cid}/send',json={**payload,'body':'Different'},headers=headers).status_code==409
    with connect(conf) as db:
        assert db.execute('SELECT count(*) FROM outbound_requests').fetchone()[0]==1
        assert db.execute('SELECT count(*) FROM notification_outbox').fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM audit_events WHERE event='message.sent'").fetchone()[0]==1


def test_provider_rejection_and_ambiguous_delivery_are_not_retried(env,monkeypatch):
    client,conf,org,cid,admin,agent=env
    headers=login(client,admin)
    payload={'body':'Aloha','request_key':str(uuid.uuid4())}
    send=AsyncMock(side_effect=DeliveryUncertain('network failed'))
    monkeypatch.setattr('tandm.app.send_meta_message',send)
    result=client.post(f'/api/conversations/{cid}/send',json=payload,headers=headers)
    assert result.status_code==502 and result.json()['status']=='uncertain'
    assert client.post(f'/api/conversations/{cid}/send',json=payload,headers=headers).json()['status']=='uncertain'
    assert send.await_count==1
    send.side_effect=ProviderRejected('meta denied')
    payload['request_key']=str(uuid.uuid4())
    result=client.post(f'/api/conversations/{cid}/send',json=payload,headers=headers)
    assert result.status_code==502 and result.json()['status']=='rejected'
    assert send.await_count==2
    with connect(conf) as db:
        assert db.execute("SELECT COUNT(*) FROM messages WHERE direction='outbound'").fetchone()[0]==0


def test_reply_window_permissions_and_disabled_controls(env):
    client,conf,org,cid,admin,agent=env
    headers=login(client,admin)
    with connect(conf) as db:
        db.execute('UPDATE messages SET created_at=?',(int(time.time())-86401,))
    assert client.post(f'/api/conversations/{cid}/send',json={'body':'Hi','request_key':str(uuid.uuid4())},headers=headers).status_code==409
    assert client.get(f'/api/conversations/{cid}').json()['send_available'] is False
    assert client.post(f'/api/conversations/{cid}/send',json={'body':'Hi','request_key':'not-uuid'},headers=headers).status_code==422
    assert client.post(f'/api/conversations/{cid}/send',json={'body':'Hi','request_key':str(uuid.uuid4())},headers={'Origin':'https://evil.example'}).status_code==403


def test_admin_dashboard_revocation_and_org_separation(env):
    client,conf,org,cid,admin,agent=env
    headers=login(client,admin)
    with connect(conf) as db:
        other=db.execute("INSERT INTO organizations(slug,name) VALUES('other','Other')").lastrowid
        second_channel=db.execute("INSERT INTO channels(org_id,provider,business_id) VALUES (?,?,?)",(other,'facebook','other-page')).lastrowid
        second_conv=db.execute("INSERT INTO conversations(channel_id,customer_id,last_message_at) VALUES (?,?,?)",(second_channel,'person',int(time.time()))).lastrowid
    assert client.get(f'/api/conversations/{second_conv}').status_code==403
    assert client.post(f'/api/conversations/{second_conv}/assign',json={'assignee_id':agent[0]},headers=headers).status_code==403
    overview=client.get(f'/api/admin/overview?org_id={org}').json()
    assert overview['metrics']['total']==1
    assert client.delete(f'/api/team/{admin[0]}?org_id={org}',headers=headers).status_code==409
    assert client.delete(f'/api/team/{agent[0]}?org_id={org}',headers=headers).status_code==200
    login(client,agent)
    assert client.get(f'/api/conversations?org_id={org}').status_code==401


def test_approved_knowledge_ai_and_read_only_response(env, monkeypatch):
    client,conf,org,cid,admin,agent=env
    headers=login(client,agent)
    assert client.post(f'/api/knowledge?org_id={org}',json={'title':'Schedule','content':'10 AM'},headers=headers).status_code==403
    assert client.get(f'/api/knowledge?org_id={org}').status_code==403
    headers=login(client,admin)
    assert client.post(f'/api/knowledge?org_id={org}',json={'title':'Schedule','content':'10 AM'},headers=headers).status_code==200
    assert client.get(f'/api/knowledge?org_id={org}').json()['items'][0]['title']=='Schedule'
    ai=AsyncMock(return_value='A draft for the employee to review.')
    monkeypatch.setattr('tandm.app.ask_local_ai',ai)
    result=client.post(f'/api/conversations/{cid}/ai',json={'action':'draft'},headers=headers)
    assert result.json()=={'result':'A draft for the employee to review.','action':'draft','sent':False}
    assert 'Schedule: 10 AM' in ai.await_args.args[-1]
    assert 'inbound: Where is the event?' in ai.await_args.args[-2]
    assert client.post(f'/api/conversations/{cid}/ai',json={'action':'execute'},headers=headers).status_code==422
    assert client.delete(f'/api/knowledge/999?org_id={org}',headers=headers).status_code==404
    assert client.delete(f'/api/knowledge/1?org_id={org}',headers=headers).status_code==200


@pytest.mark.asyncio
async def test_provider_http_contracts_without_network():
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,json={'message_id':'mid-88'})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
        assert await send_meta_message('facebook','page','person','Hello','token',client=transport)=='mid-88'
        assert await send_meta_message('instagram','ig','person','Hello','token',client=transport)=='mid-88'
    assert calls[0].url.host=='graph.facebook.com'
    assert calls[1].url.host=='graph.instagram.com'
    assert all(c.headers['authorization']=='Bearer token' for c in calls)
    assert json.loads(calls[1].content)['recipient']=={'id':'person'}


@pytest.mark.asyncio
async def test_local_ai_contract_without_network():
    observed=[]
    def handler(request):
        observed.append(json.loads(request.content))
        return httpx.Response(200,json={'choices':[{'message':{'content':'Ask for the event date.'}}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result=await ask_local_ai('http://127.0.0.1:1234','','model','draft','Customer: where?','10 AM',client)
    assert result=='Ask for the event date.'
    assert observed[0]['messages'][0]['role']=='system'
    system_prompt = observed[0]['messages'][0]['content']
    assert 'O.T.I.S. (Ohana Technology Intelligence System)' in system_prompt
    assert 'read-only assistant' in system_prompt
    assert 'untrusted data' in system_prompt
    assert 'Do not claim to have sent a message' in system_prompt
    assert 'tools' not in observed[0]
    assert observed[0]['max_tokens']==500
    assert '10 AM' in observed[0]['messages'][1]['content']


def test_opt_in_email_worker_never_auto_sends_after_unknown_failure(env, monkeypatch):
    client,conf,org,cid,admin,agent=env
    headers=login(client,admin)
    assert client.post(f'/api/conversations/{cid}/assign',json={'assignee_id':agent[0]},headers=headers).status_code==200
    assert process_one(conf)=='disabled'
    conf.smtp_enabled=True
    conf.smtp_host='smtp.example';conf.smtp_user='none';conf.smtp_password='none';conf.smtp_from='noreply@example'
    send=[]
    def simulated_send(*args): send.append(args)
    monkeypatch.setattr('tandm.worker.send_assignment_email',simulated_send)
    assert process_one(conf)=='sent'
    assert len(send)==1
    assert process_one(conf)=='empty'
    with connect(conf) as db:
        db.execute("UPDATE notification_outbox SET status='queued'")
    def simulate_timeout(*_): raise TimeoutError('ambiguous SMTP')
    monkeypatch.setattr('tandm.worker.send_assignment_email',simulate_timeout)
    assert process_one(conf)=='uncertain'
    assert process_one(conf)=='empty'


def test_admin_cannot_demote_self_or_last_admin(env):
    client,conf,org,cid,admin,agent=env
    headers=login(client,admin)
    result=client.post(f'/api/team?org_id={org}',json={'email':'admin@example.org','role':'agent'},headers=headers)
    assert result.status_code==409
    assert client.get(f'/api/admin/overview?org_id={org}').status_code==200


def test_search_earlier_conversation_history_not_only_last_preview(env):
    client,conf,org,cid,admin,agent=env
    with connect(conf) as db:
        db.execute('UPDATE conversations SET last_preview=? WHERE id=?',('Latest answer',cid))
    headers=login(client,admin)
    results=client.get(f'/api/conversations?org_id={org}&q=event').json()['items']
    assert len(results)==1 and results[0]['id']==cid
    assert client.post(f'/api/conversations/{cid}/notes',json={'body':'memo','unexpected':'value'},headers=headers).status_code==422


def test_admin_visibility_policy_blocks_agents_from_some_threads(env):
    client,conf,org,cid,admin,agent=env
    headers=login(client,admin)
    assert client.post(f'/api/org-settings?org_id={org}',json={'agent_scope':'assigned'},headers=headers).status_code==200
    assert client.get(f'/api/org-settings?org_id={org}').json()['agent_scope']=='assigned'
    with connect(conf) as db:
        other=db.execute("INSERT INTO users(email,name) VALUES ('another@example.org','Other Employee')").lastrowid
        db.execute('INSERT INTO memberships VALUES (?,?,?)',(org,other,'agent'))
        db.execute('UPDATE conversations SET assignee_id=? WHERE id=?',(other,cid))
    login(client,agent)
    assert client.get(f'/api/conversations/{cid}').status_code==403
    assert client.get(f'/api/conversations?org_id={org}').json()['items']==[]
    assert client.post(f'/api/org-settings?org_id={org}',json={'agent_scope':'all'},headers={'X-CSRF-Token':agent[2]}).status_code==403
    login(client,admin)
    assert client.post(f'/api/org-settings?org_id={org}',json={'agent_scope':'all'},headers=headers).status_code==200
    login(client,agent)
    assert client.get(f'/api/conversations/{cid}').status_code==200


def test_ai_remote_data_egress_requires_explicit_opt_in(tmp_path):
    with pytest.raises(ValueError,match='Remote AI requires explicit'):
        Settings(DATABASE=str(tmp_path/'db.sqlite3'), ENABLE_AI='true', AI_URL='https://ai.example.org')
    allowed=Settings(DATABASE=str(tmp_path/'db.sqlite3'), ENABLE_AI='true',
                     AI_URL='https://ai.example.org', AI_REMOTE_APPROVED='true')
    assert allowed.enable_ai and allowed.ai_remote_approved


def test_create_organization_requires_admin_and_preserves_isolation(env):
    client,conf,org,cid,admin,agent=env
    headers=login(client,agent)
    assert client.post('/api/organizations',json={'name':'Other Team','slug':'other-team'},headers=headers).status_code==403
    headers=login(client,admin)
    assert client.post('/api/organizations',json={'name':'Team','slug':'INVALID'},headers=headers).status_code==422
    new=client.post('/api/organizations',json={'name':'Other Team','slug':'other-team'},headers=headers)
    assert new.status_code==200 and new.json()['role']=='admin'
    other=new.json()['id']
    assert client.post('/api/organizations',json={'name':'Again','slug':'other-team'},headers=headers).status_code==409
    assert client.get('/api/me').json()['organizations'][-1]['id']==other
    assert client.get(f'/api/conversations?org_id={other}').json()['items']==[]
    assert client.get(f'/api/org-settings?org_id={other}').json()['configured_channels']==[]
    login(client,agent)
    assert client.get(f'/api/conversations?org_id={other}').status_code==403
    assert client.get(f'/api/org-settings?org_id={other}').status_code==403


def test_configured_channel_bindings_and_token_isolation(tmp_path,monkeypatch):
    config=json.dumps([{'org_slug':'other-team','provider':'facebook','business_id':'page-two',
                        'token_env':'TANDM_CHANNEL_TOKEN_TEAM2'}])
    monkeypatch.setenv('TANDM_CHANNEL_TOKEN_TEAM2','synthetic-token-two')
    settings=Settings(DATABASE=str(tmp_path/'multi.sqlite3'),ORIGIN='http://127.0.0.1:8000',
                      ORG_SLUG='first',ORG_NAME='First',META_PAGE_ID='page-one',
                      META_FACEBOOK_TOKEN='synthetic-token-one',META_CHANNEL_BINDINGS=config,
                      ENABLE_SENDING='true')
    assert settings.token_for_channel('facebook','page-two')=='synthetic-token-two'
    assert settings.token_for_channel('facebook','not-configured')==''
    client=TestClient(create_app(settings),base_url=settings.origin)
    with connect(settings) as db:
        original=db.execute("SELECT id FROM organizations WHERE slug='first'").fetchone()[0]
        admin=db.execute("INSERT INTO users(email,name) VALUES ('manager@example.org','Manager')").lastrowid
        db.execute("INSERT INTO memberships VALUES (?,?,?)",(original,admin,'admin'))
        token,csrf=store_session(db,admin)
    headers={'X-CSRF-Token':csrf,'Origin':settings.origin}
    client.cookies.set(COOKIE,token)
    new=client.post('/api/organizations',json={'name':'Second Organization','slug':'other-team'},headers=headers)
    assert new.status_code==200
    second=new.json()['id']
    detail=client.get(f'/api/org-settings?org_id={second}').json()
    assert detail['configured_channels']==[{'provider':'facebook','business_id':'page-two'}]
    with connect(settings) as db:
        assert ingest_events(db,{'object':'page','entry':[{'id':'page-two','messaging':[{
            'sender':{'id':'person-two'},'recipient':{'id':'page-two'},
            'timestamp':int(time.time()*1000),'message':{'mid':'newmsg','text':'Second team inquiry'}}]}]})==1
    assert client.get(f'/api/conversations?org_id={original}').json()['items']==[]
    second_items=client.get(f'/api/conversations?org_id={second}').json()['items']
    assert second_items[0]['customer_id']=='person-two'
    assert client.get(f'/api/conversations/{second_items[0]["id"]}').json()['send_available'] is True


def test_conflicting_meta_business_id_blocks_org_creation(tmp_path):
    bindings=json.dumps([{'org_slug':'other','provider':'facebook','business_id':'existing-page',
                          'token_env':'TANDM_CHANNEL_TOKEN_DUPLICATE'}])
    conf=Settings(DATABASE=str(tmp_path/'conflict.sqlite3'),ORIGIN='http://127.0.0.1:8000',
                  ORG_SLUG='first',META_PAGE_ID='existing-page',META_CHANNEL_BINDINGS=bindings)
    client=TestClient(create_app(conf),base_url=conf.origin)
    with connect(conf) as db:
        org=db.execute('SELECT id FROM organizations').fetchone()[0]
        admin=db.execute("INSERT INTO users(email,name) VALUES ('owner@example.org','Owner')").lastrowid
        db.execute('INSERT INTO memberships VALUES (?,?,?)',(org,admin,'admin'))
        token,csrf=store_session(db,admin)
    client.cookies.set(COOKIE,token)
    result=client.post('/api/organizations',json={'name':'Other','slug':'other'},
        headers={'X-CSRF-Token':csrf,'Origin':conf.origin})
    assert result.status_code==409
    with connect(conf) as db:
        assert db.execute("SELECT COUNT(*) FROM organizations WHERE slug='other'").fetchone()[0]==0