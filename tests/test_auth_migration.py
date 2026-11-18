import hashlib
import json
import sqlite3
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from tandm.app import COOKIE, SCHEMA, Settings, connect, create_app, init_db


def test_verified_google_oidc_bootstrap_and_replayed_state(tmp_path,monkeypatch):
    settings=Settings(DATABASE=str(tmp_path/'oidc.sqlite3'),ORIGIN='http://127.0.0.1:8000',
        BOOTSTRAP_EMAIL='admin@example.org',GOOGLE_CLIENT_ID='test-app',GOOGLE_CLIENT_SECRET='test-secret')
    client=TestClient(create_app(settings),base_url=settings.origin)
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    class FakeJWK:
        def __init__(self,*args,**kwargs):pass
        def get_signing_key_from_jwt(self,token):
            return type('Key',(),{'key':key.public_key()})()
    monkeypatch.setattr('tandm.app.jwt.PyJWKClient',FakeJWK)
    class FakeResponse:
        def raise_for_status(self):pass
        def json(self):return {'id_token':id_token}
    class FakeHTTP:
        def __init__(self,*args,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,*args,**kwargs):return FakeResponse()
    monkeypatch.setattr('tandm.app.httpx.AsyncClient',FakeHTTP)
    begin=client.get('/auth/google',follow_redirects=False)
    assert begin.status_code==302
    params=parse_qs(urlparse(begin.headers['location']).query)
    assert params['code_challenge_method']==['S256'] and params['scope']==['openid email profile']
    state=params['state'][0]
    with connect(settings) as db:
        record=db.execute('SELECT nonce FROM oauth_states WHERE state_hash=?',(hashlib.sha256(state.encode()).hexdigest(),)).fetchone()
        nonce=record['nonce']
    id_token=jwt.encode({'sub':'google-subject','email':'admin@example.org','email_verified':True,
        'aud':'test-app','iss':'https://accounts.google.com','nonce':nonce,
        'iat':int(time.time()),'exp':int(time.time())+300},key,algorithm='RS256')
    end=client.get('/auth/callback?code=code&state='+state,follow_redirects=False)
    assert end.status_code==303
    assert client.get('/api/me').json()['organizations'][0]['role']=='admin'
    assert client.get('/auth/callback?code=code&state='+state).status_code==400
    assert client.get('/api/team?org_id=999').status_code==403


def test_unapproved_google_account_cannot_bootstrap(tmp_path,monkeypatch):
    settings=Settings(DATABASE=str(tmp_path/'nojoin.sqlite3'),ORIGIN='http://127.0.0.1:8000',
        BOOTSTRAP_EMAIL='admin@example.org',GOOGLE_CLIENT_ID='test-app',GOOGLE_CLIENT_SECRET='test-secret')
    client=TestClient(create_app(settings),base_url=settings.origin)
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    class JWK:
        def __init__(self,*a,**kw):pass
        def get_signing_key_from_jwt(self,*a):return type('Key',(),{'key':key.public_key()})()
    monkeypatch.setattr('tandm.app.jwt.PyJWKClient',JWK)
    first=client.get('/auth/google',follow_redirects=False)
    state=parse_qs(urlparse(first.headers['location']).query)['state'][0]
    with connect(settings) as db:
        nonce=db.execute('SELECT nonce FROM oauth_states').fetchone()[0]
    identity=jwt.encode({'sub':'stranger','email':'notapproved@example.org','email_verified':True,
        'aud':'test-app','iss':'https://accounts.google.com','nonce':nonce,'exp':int(time.time())+300},key,algorithm='RS256')
    class FakeResponse:
        def raise_for_status(self):pass
        def json(self):return {'id_token':identity}
    class FakeHTTP:
        def __init__(self,*a,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def post(self,*a,**kw):return FakeResponse()
    monkeypatch.setattr('tandm.app.httpx.AsyncClient',FakeHTTP)
    assert client.get('/auth/callback?code=a&state='+state).status_code==403
    assert client.get('/api/me').status_code==401
    with connect(settings) as db:
        assert db.execute('SELECT count(*) FROM memberships').fetchone()[0]==0


def test_forward_migration_and_isolated_backup_restore(tmp_path):
    src=tmp_path/'old.sqlite3'
    sql=SCHEMA.replace(" created_at INTEGER NOT NULL, direction TEXT NOT NULL DEFAULT 'inbound',\n sender_user_id INTEGER REFERENCES users(id),", " created_at INTEGER NOT NULL,")
    with sqlite3.connect(src) as db:
        db.executescript(sql)
        assert 'direction' not in {r[1] for r in db.execute('PRAGMA table_info(messages)')}
    settings=Settings(DATABASE=str(src),ORG_SLUG='test-org',ORG_NAME='Test')
    init_db(settings)
    with connect(settings) as db:
        names={r[1] for r in db.execute('PRAGMA table_info(messages)')}
        assert {'direction','sender_user_id'}.issubset(names)
        assert db.execute('PRAGMA user_version').fetchone()[0]==2
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        dst=tmp_path/'backup.sqlite3'
        with sqlite3.connect(dst) as backup:db.backup(backup)
    with sqlite3.connect(dst) as backup:
        assert backup.execute("SELECT name FROM organizations WHERE slug='test-org'").fetchone()[0]=='Test'
        assert backup.execute('PRAGMA integrity_check').fetchone()[0]=='ok'