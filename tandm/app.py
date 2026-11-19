"""TanDM web application: authenticated team inbox and signed Meta event ingestion.

Local SQLite is authoritative for collaboration state. Meta remains authoritative
for customer delivery. Customer sends require explicit authenticated user action and are disabled by default.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import asyncio
import uuid
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .integrations import send_meta_message, ask_local_ai, ProviderRejected, DeliveryUncertain

BASE = Path(__file__).resolve().parent
OAUTH_AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
COOKIE = "tandm_session"
OAUTH_COOKIE = "tandm_oauth"
SESSION_SECONDS = 12 * 60 * 60


class Settings:
    def __init__(self, **overrides: str):
        def get(key: str, default: str = "") -> str:
            return overrides.get(key, os.environ.get("TANDM_" + key, default))

        self.database = Path(get("DATABASE", "instance/tandm.sqlite3")).expanduser().resolve()
        self.origin = get("ORIGIN", "http://127.0.0.1:8000").rstrip("/")
        if not (self.origin.startswith("https://") or self.origin.startswith("http://127.0.0.1:") or self.origin.startswith("http://localhost:")):
            raise ValueError("ORIGIN must be HTTPS except for loopback development")
        self.google_client_id = get("GOOGLE_CLIENT_ID")
        self.google_client_secret = get("GOOGLE_CLIENT_SECRET")
        self.bootstrap_email = get("BOOTSTRAP_EMAIL").strip().casefold()
        self.org_name = get("ORG_NAME", "Island Craft Fairs")
        self.org_slug = get("ORG_SLUG", "island-craft-fairs")
        self.meta_app_secret = get("META_APP_SECRET")
        self.meta_verify_token = get("META_VERIFY_TOKEN")
        self.meta_page_id = get("META_PAGE_ID")
        self.meta_ig_id = get("META_INSTAGRAM_ID")
        for business_id in (self.meta_page_id,self.meta_ig_id):
            if business_id and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",business_id):
                raise ValueError("Meta business ID must contain only safe identifier characters")
        self.meta_facebook_token = get("META_FACEBOOK_TOKEN")
        self.meta_instagram_token = get("META_INSTAGRAM_TOKEN")
        # Optional self-hosted multi-organization account registration, no tokens stored in SQLite.
        # The administrator first creates the organization, then provisions token environment keys.
        try:
            supplied_bindings = json.loads(get("META_CHANNEL_BINDINGS", "[]"))
        except ValueError as exc:
            raise ValueError("META_CHANNEL_BINDINGS must be valid JSON") from exc
        if not isinstance(supplied_bindings,list) or len(supplied_bindings) > 50:
            raise ValueError("META_CHANNEL_BINDINGS must be an array of at most 50 channels")
        self.channel_bindings: list[tuple[str,str,str]] = []
        self.channel_tokens: dict[tuple[str,str],str] = {}
        for item in supplied_bindings:
            if not isinstance(item,dict) or set(item) != {"org_slug","provider","business_id","token_env"}:
                raise ValueError("Invalid channel binding fields")
            slug,provider,business,secret_key = (item[k] for k in ("org_slug","provider","business_id","token_env"))
            if (not all(isinstance(v,str) for v in (slug,provider,business,secret_key))
                    or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug)
                    or provider not in ("facebook","instagram")
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",business)
                    or not re.fullmatch(r"TANDM_CHANNEL_TOKEN_[A-Z0-9_]{1,60}",secret_key)):
                raise ValueError("Invalid channel binding values")
            key=(provider,business)
            if key in self.channel_tokens:
                raise ValueError("Channel is defined more than once")
            self.channel_bindings.append((slug,provider,business))
            self.channel_tokens[key] = os.environ.get(secret_key, "")

        self.enable_sending = get("ENABLE_SENDING", "false").lower() == "true"
        self.enable_ai = get("ENABLE_AI", "false").lower() == "true"
        self.ai_url = get("AI_URL", "http://127.0.0.1:1234").rstrip("/")
        self.ai_model = get("AI_MODEL", "local-model")
        self.ai_key = get("AI_KEY")
        self.ai_remote_approved = get("AI_REMOTE_APPROVED", "false").lower() == "true"
        self.smtp_enabled = get("SMTP_ENABLED", "false").lower() == "true"
        self.smtp_host = get("SMTP_HOST")
        self.smtp_port = int(get("SMTP_PORT", "587"))
        self.smtp_user = get("SMTP_USER")
        self.smtp_password = get("SMTP_PASSWORD")
        self.smtp_from = get("SMTP_FROM")
        ai_loopback = self.ai_url.startswith(("http://127.0.0.1:", "http://localhost:"))
        if self.enable_ai and not (self.ai_url.startswith("https://") or ai_loopback):
            raise ValueError("AI_URL must be HTTPS or local loopback")
        if self.enable_ai and not ai_loopback and not self.ai_remote_approved:
            raise ValueError("Remote AI requires explicit TANDM_AI_REMOTE_APPROVED=true")
        if self.smtp_enabled and not all((self.smtp_host,self.smtp_user,self.smtp_password,self.smtp_from)):
            raise ValueError("SMTP configuration incomplete")
        if self.smtp_port not in (465, 587):
            raise ValueError("SMTP port must use TLS (465 or 587)")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", self.org_slug):
            raise ValueError("ORG_SLUG must be lowercase URL-safe text")
        if self.bootstrap_email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.bootstrap_email):
            raise ValueError("BOOTSTRAP_EMAIL must be a valid email")


    def token_for_channel(self, provider: str, business_id: str) -> str:
        key=(provider,business_id)
        if key in self.channel_tokens:
            return self.channel_tokens[key]
        if provider=="facebook" and business_id==self.meta_page_id:
            return self.meta_facebook_token
        if provider=="instagram" and business_id==self.meta_ig_id:
            return self.meta_instagram_token
        return ""

    def is_configured_channel(self, provider: str, business_id: str) -> bool:
        return ((provider,business_id) in self.channel_tokens or
                (provider=="facebook" and bool(self.meta_page_id) and business_id==self.meta_page_id) or
                (provider=="instagram" and bool(self.meta_ig_id) and business_id==self.meta_ig_id))


    @property
    def secure(self) -> bool:
        return self.origin.startswith("https://")


SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS organizations (
 id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 google_sub TEXT UNIQUE, name TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '#7b8eff'
);
CREATE TABLE IF NOT EXISTS memberships (
 org_id INTEGER NOT NULL REFERENCES organizations(id),
 user_id INTEGER NOT NULL REFERENCES users(id),
 role TEXT NOT NULL CHECK (role IN ('admin','agent')),
 PRIMARY KEY (org_id,user_id)
);
CREATE TABLE IF NOT EXISTS org_policies (
 org_id INTEGER PRIMARY KEY REFERENCES organizations(id),
 agent_scope TEXT NOT NULL DEFAULT 'all' CHECK(agent_scope IN ('all','assigned'))
);
CREATE TABLE IF NOT EXISTS channels (
 id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES organizations(id),
 provider TEXT NOT NULL CHECK (provider IN ('facebook','instagram')),
 business_id TEXT NOT NULL, UNIQUE(provider,business_id)
);
CREATE TABLE IF NOT EXISTS conversations (
 id INTEGER PRIMARY KEY, channel_id INTEGER NOT NULL REFERENCES channels(id),
 customer_id TEXT NOT NULL, assignee_id INTEGER REFERENCES users(id),
 last_message_at INTEGER NOT NULL, last_preview TEXT NOT NULL DEFAULT '',
 UNIQUE(channel_id,customer_id)
);
CREATE INDEX IF NOT EXISTS conversation_recent ON conversations(channel_id,last_message_at DESC);
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id),
 external_id TEXT NOT NULL, body TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'text',
 created_at INTEGER NOT NULL, direction TEXT NOT NULL DEFAULT 'inbound',
 sender_user_id INTEGER REFERENCES users(id),
 UNIQUE(conversation_id,external_id)
);
CREATE TABLE IF NOT EXISTS notes (
 id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id),
 user_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS saved_replies (
 id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES organizations(id),
 title TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(org_id,title)
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 csrf TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oauth_states (
 state_hash TEXT PRIMARY KEY, verifier TEXT NOT NULL, nonce TEXT NOT NULL,
 expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS outbound_requests (
 id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id),
 user_id INTEGER NOT NULL REFERENCES users(id), request_key TEXT NOT NULL,
 body_hash TEXT NOT NULL, body TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('processing','sent','rejected','uncertain')),
 external_id TEXT, created_at INTEGER NOT NULL,
 UNIQUE(conversation_id,request_key)
);
CREATE TABLE IF NOT EXISTS notification_outbox (
 id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES organizations(id),
 recipient_id INTEGER NOT NULL REFERENCES users(id), conversation_id INTEGER NOT NULL REFERENCES conversations(id),
 subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
 attempts INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL, next_attempt_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_entries (
 id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES organizations(id),
 title TEXT NOT NULL, content TEXT NOT NULL, UNIQUE(org_id,title)
);
CREATE TABLE IF NOT EXISTS audit_events (
 id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES organizations(id),
 user_id INTEGER REFERENCES users(id), event TEXT NOT NULL,
 resource_id INTEGER, created_at INTEGER NOT NULL
);
"""


def connect(settings: Settings) -> sqlite3.Connection:
    db = sqlite3.connect(settings.database, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=10000")
    return db


@contextmanager
def db_session(settings: Settings):
    db = connect(settings)
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transaction(db: sqlite3.Connection):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def init_db(settings: Settings) -> None:
    settings.database.parent.mkdir(parents=True, exist_ok=True)
    if not settings.database.exists():
        fd = os.open(str(settings.database), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    with db_session(settings) as db:
        db.executescript(SCHEMA)
        # Forward-only additive migration of the original draft database.
        columns = {row[1] for row in db.execute("PRAGMA table_info(messages)")}
        if "direction" not in columns:
            db.execute("ALTER TABLE messages ADD COLUMN direction TEXT NOT NULL DEFAULT 'inbound'")
        if "sender_user_id" not in columns:
            db.execute("ALTER TABLE messages ADD COLUMN sender_user_id INTEGER REFERENCES users(id)")
        db.execute("PRAGMA user_version=2")
        db.execute("INSERT OR IGNORE INTO organizations(slug,name) VALUES (?,?)", (settings.org_slug, settings.org_name))
        org_id = db.execute("SELECT id FROM organizations WHERE slug=?", (settings.org_slug,)).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO org_policies(org_id,agent_scope) VALUES (?,'all')",(org_id,))
        all_bindings = [(settings.org_slug,"facebook",settings.meta_page_id),
                        (settings.org_slug,"instagram",settings.meta_ig_id)] + settings.channel_bindings
        for slug,provider,business_id in all_bindings:
            if not business_id:
                continue
            target = db.execute("SELECT id FROM organizations WHERE slug=?", (slug,)).fetchone()
            if not target:
                continue  # The operator can configure channels before creating this organization.
            existing = db.execute("SELECT org_id FROM channels WHERE provider=? AND business_id=?",
                                  (provider,business_id)).fetchone()
            if existing and existing["org_id"] != target["id"]:
                raise ValueError("Channel is already owned by a different organization")
            db.execute("INSERT OR IGNORE INTO channels(org_id,provider,business_id) VALUES (?,?,?)",
                       (target["id"],provider,business_id))


def public_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def store_session(db: sqlite3.Connection, user_id: int) -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    db.execute("INSERT INTO sessions(token_hash,user_id,csrf,expires_at) VALUES (?,?,?,?)", (
        hashlib.sha256(token.encode()).hexdigest(), user_id, csrf, int(time.time()) + SESSION_SECONDS))
    return token, csrf


def current_user(request: Request, db: sqlite3.Connection) -> sqlite3.Row:
    token = request.cookies.get(COOKIE, "")
    if not token:
        raise HTTPException(401, "Sign in with Google first")
    row = db.execute("""SELECT u.id,u.email,u.name,u.color,s.csrf,s.expires_at
        FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=?""",
        (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    if not row or row["expires_at"] <= int(time.time()):
        raise HTTPException(401, "Session expired; sign in again")
    return row


def membership(db: sqlite3.Connection, user_id: int, org_id: int) -> str:
    row = db.execute("SELECT role FROM memberships WHERE org_id=? AND user_id=?", (org_id,user_id)).fetchone()
    if not row:
        raise HTTPException(403, "You do not have access to this organization")
    return row["role"]


def csrf_guard(request: Request, user: sqlite3.Row, settings: Settings) -> None:
    if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), user["csrf"]):
        raise HTTPException(403, "Invalid or missing CSRF token")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != settings.origin:
        raise HTTPException(403, "Unexpected request origin")


def accessible_conversation(db: sqlite3.Connection, user_id: int, conversation_id: int) -> tuple[sqlite3.Row, str]:
    conv = db.execute("""SELECT c.*,ch.org_id,ch.provider,ch.business_id FROM conversations c
         JOIN channels ch ON ch.id=c.channel_id WHERE c.id=?""", (conversation_id,)).fetchone()
    if not conv:
        raise HTTPException(404, "Conversation not found")
    role = membership(db,user_id,conv["org_id"])
    if role == "agent":
        policy = db.execute("SELECT agent_scope FROM org_policies WHERE org_id=?",(conv["org_id"],)).fetchone()
        if policy and policy["agent_scope"] == "assigned" and conv["assignee_id"] not in (None,user_id):
            raise HTTPException(403,"This conversation is assigned to another employee")
    return conv, role


def audit(db: sqlite3.Connection, org_id: int, user_id: int | None, event: str, resource_id: int | None) -> None:
    db.execute("INSERT INTO audit_events(org_id,user_id,event,resource_id,created_at) VALUES (?,?,?,?,?)",
               (org_id,user_id,event,resource_id,int(time.time())))


def validate_email(email: str) -> str:
    email = email.strip().casefold()
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,200}\.[^@\s]{2,50}", email):
        raise ValueError("Valid email address required")
    return email


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SendInput(StrictInput):
    body: str = Field(min_length=1, max_length=1000)
    request_key: str = Field(min_length=36, max_length=36)

    @field_validator("body")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()

    @field_validator("request_key")
    @classmethod
    def key_valid(cls, value: str) -> str:
        try:
            if str(uuid.UUID(value, version=4)) != value:
                raise ValueError("Expected a version-4 UUID")
        except (ValueError, AttributeError) as exc:
            raise ValueError("Invalid request key") from exc
        return value


class OrganizationInput(StrictInput):
    slug: str = Field(min_length=1, max_length=70, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Organization name cannot be blank")
        return value.strip()


class OrgPolicyInput(StrictInput):
    agent_scope: str

    @field_validator("agent_scope")
    @classmethod
    def validate_scope(cls, value: str) -> str:
        if value not in {"all", "assigned"}:
            raise ValueError("Invalid employee access scope")
        return value


class AIInput(StrictInput):
    action: str

    @field_validator("action")
    @classmethod
    def action_valid(cls, value: str) -> str:
        if value not in {"summary", "draft", "automation"}:
            raise ValueError("Unsupported AI action")
        return value


class KnowledgeInput(StrictInput):
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=5000)

    @field_validator("title", "content")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value cannot be blank")
        return value.strip()


class AssignInput(StrictInput):
    assignee_id: int | None


class NoteInput(StrictInput):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def clean(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Note cannot be blank")
        return value.strip()


class TeamInput(StrictInput):
    email: str = Field(max_length=255)
    role: str

    @field_validator("email")
    @classmethod
    def email_valid(cls, value: str) -> str:
        return validate_email(value)

    @field_validator("role")
    @classmethod
    def role_valid(cls, value: str) -> str:
        if value not in ("admin", "agent"):
            raise ValueError("Invalid role")
        return value


class SavedReplyInput(StrictInput):
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("title", "body")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Value cannot be blank")
        return value.strip()


def verify_meta_signature(secret: str, body: bytes, signature: str) -> bool:
    if not secret or not re.fullmatch(r"sha256=[0-9a-f]{64}", signature):
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, signature)


def ingest_events(db: sqlite3.Connection, payload: dict[str, Any]) -> int:
    object_type = payload.get("object")
    provider = {"page": "facebook", "instagram": "instagram"}.get(object_type) if isinstance(object_type, str) else None
    if not provider or not isinstance(payload.get("entry"), list):
        raise ValueError("Unexpected Meta event type")
    if len(payload["entry"]) > 100:
        raise ValueError("Too many webhook entries")
    created = 0
    with transaction(db):
        for entry in payload["entry"]:
            if not isinstance(entry, dict):
                continue
            business_id = str(entry.get("id", ""))
            channel = db.execute("SELECT id,org_id FROM channels WHERE provider=? AND business_id=?",
                                 (provider,business_id)).fetchone()
            if not channel:
                continue  # Never ingest unregistered businesses.
            items = entry.get("messaging", [])
            if not isinstance(items, list):
                continue
            if len(items) > 200:
                raise ValueError("Too many messaging events")
            for event in items:
                if not isinstance(event, dict) or not isinstance(event.get("message"), dict):
                    continue
                message = event["message"]
                sender = str((event.get("sender") or {}).get("id", ""))
                recipient = str((event.get("recipient") or {}).get("id", ""))
                if not sender or sender == business_id or recipient != business_id or message.get("is_echo"):
                    continue
                mid = message.get("mid")
                if not isinstance(mid, str) or not (1 <= len(mid) <= 255):
                    continue
                body = message.get("text")
                kind = "text"
                if not isinstance(body, str) or not body.strip():
                    if not message.get("attachments"):
                        continue
                    kind, body = "attachment", "[Attachment — open in Meta Business Suite]"
                body = body[:10000]
                at = event.get("timestamp")
                created_at = int(at / 1000) if isinstance(at, (int,float)) and at > 0 else int(time.time())
                db.execute("""INSERT INTO conversations(channel_id,customer_id,last_message_at,last_preview)
                    VALUES(?,?,?,?) ON CONFLICT(channel_id,customer_id) DO NOTHING""",
                    (channel["id"],sender,created_at,body[:180]))
                conv_id = db.execute("SELECT id FROM conversations WHERE channel_id=? AND customer_id=?",
                                     (channel["id"],sender)).fetchone()[0]
                result = db.execute("INSERT OR IGNORE INTO messages(conversation_id,external_id,body,kind,created_at) VALUES (?,?,?,?,?)",
                                    (conv_id,mid,body,kind,created_at))
                if result.rowcount:
                    created += 1
                    db.execute("""UPDATE conversations SET last_message_at=?,last_preview=?
                        WHERE id=? AND last_message_at<=?""", (created_at,body[:180],conv_id,created_at))
    return created


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    init_db(settings)
    app = FastAPI(title="TanDM", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        return response

    @app.get("/", include_in_schema=False)
    async def home():
        return FileResponse(BASE / "static" / "index.html")

    @app.get("/static/{name}", include_in_schema=False)
    async def asset(name: str):
        if name not in {"app.js", "style.css"}:
            raise HTTPException(404)
        return FileResponse(BASE / "static" / name)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/auth/google")
    async def google_start():
        if not settings.google_client_id or not settings.google_client_secret:
            raise HTTPException(503, "Google sign-in is not configured")
        state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        challenge = hashlib.sha256(verifier.encode()).digest()
        import base64
        pkce_challenge = base64.urlsafe_b64encode(challenge).decode().rstrip("=")
        with db_session(settings) as db:
            db.execute("DELETE FROM oauth_states WHERE expires_at<?", (int(time.time()),))
            db.execute("INSERT INTO oauth_states VALUES(?,?,?,?)", (
                hashlib.sha256(state.encode()).hexdigest(), verifier, nonce, int(time.time())+600))
        qs = urlencode({"client_id": settings.google_client_id, "redirect_uri": settings.origin + "/auth/callback",
                      "response_type": "code", "scope": "openid email profile", "state": state,
                      "nonce": nonce, "code_challenge": pkce_challenge, "code_challenge_method": "S256", "prompt":"select_account"})
        redirect = RedirectResponse(OAUTH_AUTHORIZE + "?" + qs, status_code=302)
        redirect.set_cookie(OAUTH_COOKIE, hashlib.sha256(state.encode()).hexdigest(), max_age=600,
                            httponly=True, secure=settings.secure, samesite="lax", path="/")
        return redirect

    @app.get("/auth/callback")
    async def google_callback(request: Request, code: str = "", state: str = ""):
        if not code or not state:
            raise HTTPException(400, "Google did not provide a valid sign-in response")
        state_hash = hashlib.sha256(state.encode()).hexdigest()
        if not hmac.compare_digest(request.cookies.get(OAUTH_COOKIE, ""), state_hash):
            raise HTTPException(400, "Sign-in browser state mismatch")
        with db_session(settings) as db:
            with transaction(db):
                record = db.execute("SELECT * FROM oauth_states WHERE state_hash=?", (state_hash,)).fetchone()
                if not record or record["expires_at"] <= int(time.time()):
                    raise HTTPException(400, "Sign-in link expired or already used")
                db.execute("DELETE FROM oauth_states WHERE state_hash=?", (record["state_hash"],))
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                r = await client.post(OAUTH_TOKEN, data={"code":code,"client_id":settings.google_client_id,
                    "client_secret":settings.google_client_secret,"redirect_uri":settings.origin + "/auth/callback",
                    "grant_type":"authorization_code","code_verifier":record["verifier"]})
                r.raise_for_status()
                id_token = r.json().get("id_token", "")
            # Google publishes rotated signing keys. PyJWT verifies signature, audience, issuer and expiry.
            jwks_client = jwt.PyJWKClient(GOOGLE_JWKS, cache_jwk_set=True, lifespan=300, timeout=5)
            key = jwks_client.get_signing_key_from_jwt(id_token)
            claims = jwt.decode(id_token, key.key, algorithms=["RS256"], audience=settings.google_client_id,
                                issuer=["accounts.google.com", "https://accounts.google.com"])
            if claims.get("nonce") != record["nonce"] or claims.get("email_verified") is not True:
                raise ValueError("Google email/nonce verification failed")
            sub = str(claims["sub"])
            email = validate_email(str(claims["email"]))
        except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError, TypeError, ConnectionError, TimeoutError) as exc:
            raise HTTPException(401, "Google identity verification failed") from exc
        with db_session(settings) as db:
            with transaction(db):
                user = db.execute("SELECT * FROM users WHERE google_sub=?", (sub,)).fetchone()
                if not user:
                    user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                    if user and user["google_sub"]:
                        raise HTTPException(403, "Account identity mismatch; contact an administrator")
                    if not user and email == settings.bootstrap_email:
                        db.execute("INSERT INTO users(email,google_sub,name) VALUES (?,?,?)", (email,sub,str(claims.get("name") or email)))
                        user = db.execute("SELECT * FROM users WHERE google_sub=?", (sub,)).fetchone()
                        org = db.execute("SELECT id FROM organizations WHERE slug=?", (settings.org_slug,)).fetchone()
                        db.execute("INSERT INTO memberships(org_id,user_id,role) VALUES (?,?,?)", (org["id"],user["id"],"admin"))
                    elif user:
                        db.execute("UPDATE users SET google_sub=?,name=? WHERE id=?", (sub,str(claims.get("name") or email),user["id"]))
                        user = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
                if not user or not db.execute("SELECT 1 FROM memberships WHERE user_id=?", (user["id"],)).fetchone():
                    raise HTTPException(403, "An administrator must add your Google account first")
                token, _ = store_session(db,user["id"])
        response = RedirectResponse("/",status_code=303)
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, secure=settings.secure,
                            samesite="lax", path="/")
        response.delete_cookie(OAUTH_COOKIE,path="/")
        return response

    @app.post("/api/organizations")
    async def create_organization(request: Request, payload: OrganizationInput):
        with db_session(settings) as db:
            with transaction(db):
                admin = current_user(request,db)
                csrf_guard(request,admin,settings)
                if not db.execute("SELECT 1 FROM memberships WHERE user_id=? AND role='admin'",(admin["id"],)).fetchone():
                    raise HTTPException(403,"Administrator role required to create an organization")
                for slug,provider,business in settings.channel_bindings:
                    if slug == payload.slug:
                        existing = db.execute("SELECT org_id FROM channels WHERE provider=? AND business_id=?",
                                              (provider,business)).fetchone()
                        if existing:
                            raise HTTPException(409,"This Meta business account is already assigned")
                try:
                    result = db.execute("INSERT INTO organizations(slug,name) VALUES (?,?)",(payload.slug,payload.name))
                except sqlite3.IntegrityError as exc:
                    raise HTTPException(409,"Organization slug already exists") from exc
                org_id=result.lastrowid
                db.execute("INSERT INTO memberships(org_id,user_id,role) VALUES (?,?,'admin')",(org_id,admin["id"]))
                db.execute("INSERT INTO org_policies(org_id,agent_scope) VALUES (?,'all')",(org_id,))
                audit(db,org_id,admin["id"],"organization.created",org_id)
        # Re-evaluate operator-provisioned token ENV bindings without accepting browser credentials.
        init_db(settings)
        return {"id":org_id,"slug":payload.slug,"name":payload.name,"role":"admin"}

    @app.get("/api/me")
    async def me(request: Request):
        with db_session(settings) as db:
            user = current_user(request,db)
            orgs = [dict(row) for row in db.execute("""SELECT o.id,o.name,m.role FROM memberships m
               JOIN organizations o ON o.id=m.org_id WHERE m.user_id=?""", (user["id"],))]
            return {"id":user["id"],"email":user["email"],"name":user["name"],
                    "color":user["color"],"csrf":user["csrf"],"organizations":orgs}

    @app.post("/auth/logout")
    async def logout(request: Request):
        with db_session(settings) as db:
            user = current_user(request,db)
            csrf_guard(request,user,settings)
            db.execute("DELETE FROM sessions WHERE token_hash=?", (
                hashlib.sha256(request.cookies[COOKIE].encode()).hexdigest(),))
        result = JSONResponse({"ok": True})
        result.delete_cookie(COOKIE,path="/")
        return result

    @app.get("/api/conversations")
    async def conversations(request: Request, org_id: int, filter: str = "all", q: str = ""):
        if filter not in ("all", "assigned", "unassigned", "mine") or len(q) > 120:
            raise HTTPException(422, "Invalid filter or search")
        with db_session(settings) as db:
            user = current_user(request,db)
            role = membership(db,user["id"],org_id)
            policy = db.execute("SELECT agent_scope FROM org_policies WHERE org_id=?",(org_id,)).fetchone()
            sql = """SELECT c.id,ch.provider,c.customer_id,c.assignee_id,c.last_message_at,c.last_preview,
               u.name AS assignee_name,u.color AS assignee_color FROM conversations c
               JOIN channels ch ON ch.id=c.channel_id LEFT JOIN users u ON u.id=c.assignee_id
               WHERE ch.org_id=?"""
            args: list[Any] = [org_id]
            if role == "agent" and policy and policy["agent_scope"] == "assigned":
                sql += " AND (c.assignee_id IS NULL OR c.assignee_id=?)"
                args.append(user["id"])
            if filter == "assigned":
                sql += " AND c.assignee_id IS NOT NULL"
            elif filter == "unassigned":
                sql += " AND c.assignee_id IS NULL"
            elif filter == "mine":
                sql += " AND c.assignee_id=?"; args.append(user["id"])
            if q:
                sql += " AND (c.customer_id LIKE ? OR c.last_preview LIKE ? OR EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id=c.id AND m.body LIKE ?))"
                args.extend(["%"+q+"%", "%"+q+"%", "%"+q+"%"])
            sql += " ORDER BY c.last_message_at DESC,c.id DESC LIMIT 100"
            return {"items": [dict(row) for row in db.execute(sql,args)]}

    @app.get("/api/conversations/{conversation_id}")
    async def conversation_detail(request: Request, conversation_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            conv, role = accessible_conversation(db,user["id"],conversation_id)
            messages = [dict(r) for r in db.execute("""SELECT m.id,m.body,m.kind,m.created_at,m.direction,
                  u.name AS sender_name,u.color AS sender_color FROM messages m
                  LEFT JOIN users u ON u.id=m.sender_user_id
                  WHERE m.conversation_id=? ORDER BY m.created_at DESC,m.id DESC LIMIT 500""", (conversation_id,))]
            messages.reverse()
            notes = [dict(r) for r in db.execute("""SELECT n.id,n.body,n.created_at,u.name AS author,u.color FROM notes n
                  JOIN users u ON u.id=n.user_id WHERE n.conversation_id=? ORDER BY n.id""", (conversation_id,))]
            token = settings.token_for_channel(conv["provider"],conv["business_id"])
            account_match = settings.is_configured_channel(conv["provider"],conv["business_id"])
            recent = db.execute("SELECT MAX(created_at) FROM messages WHERE conversation_id=? AND direction='inbound'", (conversation_id,)).fetchone()[0]
            permitted = role == "admin" or conv["assignee_id"] == user["id"]
            send_ok = bool(settings.enable_sending and token and account_match and permitted and recent and int(time.time()) - recent < 86400)
            reason = "" if send_ok else ("Claim this conversation to reply" if not permitted else "Sending requires a configured Meta token, enabled sending, and a customer message within 24 hours")
            return {"conversation":dict(conv),"role":role,"messages":messages,"notes":notes,
                    "send_available":send_ok,"send_reason":reason,
                    "ai_available":settings.enable_ai}

    @app.post("/api/conversations/{conversation_id}/assign")
    async def assign(request: Request, conversation_id: int, payload: AssignInput):
        with db_session(settings) as db:
            with transaction(db):
                user = current_user(request,db)
                csrf_guard(request,user,settings)
                conv,role = accessible_conversation(db,user["id"],conversation_id)
                if role != "admin" and (payload.assignee_id != user["id"] or
                    conv["assignee_id"] not in (None, user["id"])):
                    raise HTTPException(403, "Only administrators can reassign or unassign")
                if payload.assignee_id is not None:
                    membership(db,payload.assignee_id,conv["org_id"])
                old_assignee = conv["assignee_id"]
                db.execute("UPDATE conversations SET assignee_id=? WHERE id=?",(payload.assignee_id,conversation_id))
                if payload.assignee_id is not None and payload.assignee_id != old_assignee:
                    title = "TanDM: conversation assigned to you"
                    body = f"A conversation has been assigned to you in TanDM. Sign in at {settings.origin} to view it."
                    db.execute("""INSERT INTO notification_outbox(org_id,recipient_id,conversation_id,subject,body,created_at,next_attempt_at)
                        VALUES (?,?,?,?,?,?,?)""",(conv["org_id"],payload.assignee_id,conversation_id,title,body,int(time.time()),int(time.time())))
                audit(db,conv["org_id"],user["id"],"conversation.assigned",conversation_id)
        return {"ok":True,"email_notification":"queued" if payload.assignee_id is not None and payload.assignee_id != old_assignee else "not_required"}

    @app.post("/api/conversations/{conversation_id}/notes")
    async def add_note(request: Request, conversation_id: int, payload: NoteInput):
        with db_session(settings) as db:
            with transaction(db):
                user = current_user(request,db)
                csrf_guard(request,user,settings)
                conv,role = accessible_conversation(db,user["id"],conversation_id)
                if role != "admin" and conv["assignee_id"] != user["id"]:
                    raise HTTPException(403, "Claim this conversation before adding a note")
                row = db.execute("INSERT INTO notes(conversation_id,user_id,body,created_at) VALUES (?,?,?,?)",
                                 (conversation_id,user["id"],payload.body,int(time.time())))
                audit(db,conv["org_id"],user["id"],"note.added",conversation_id)
                return {"id":row.lastrowid,"ok":True}

    @app.post("/api/conversations/{conversation_id}/send")
    async def send_reply(request: Request, conversation_id: int, payload: SendInput):
        # Record the request under an exclusive transaction BEFORE network I/O.
        # A repeated key must never cause another Meta send, even after an ambiguous timeout.
        with db_session(settings) as db:
            with transaction(db):
                user = current_user(request,db)
                csrf_guard(request,user,settings)
                conv, role = accessible_conversation(db,user["id"],conversation_id)
                if role != "admin" and conv["assignee_id"] != user["id"]:
                    raise HTTPException(403,"Assign this conversation to yourself first")
                body_hash = hashlib.sha256(payload.body.encode()).hexdigest()
                existing = db.execute("SELECT status,body_hash,external_id FROM outbound_requests WHERE conversation_id=? AND request_key=?",
                    (conversation_id,payload.request_key)).fetchone()
                if existing:
                    if existing["body_hash"] != body_hash:
                        raise HTTPException(409,"Request key was already used for different text")
                    return {"status": existing["status"], "message_id": existing["external_id"], "replayed":True}
                token = settings.token_for_channel(conv["provider"],conv["business_id"])
                if not settings.enable_sending or not token or not settings.is_configured_channel(conv["provider"],conv["business_id"]):
                    raise HTTPException(503,"This channel is not enabled for sending")
                recent = db.execute("SELECT MAX(created_at) FROM messages WHERE conversation_id=? AND direction='inbound'",
                                    (conversation_id,)).fetchone()[0]
                if not recent or int(time.time())-recent >= 86400:
                    raise HTTPException(409,"Reply window expired; use Meta to check eligibility")
                if db.execute("SELECT count(*) FROM outbound_requests WHERE user_id=? AND created_at>=?",
                              (user["id"],int(time.time())-60)).fetchone()[0] >= 10:
                    raise HTTPException(429,"Please slow down before sending more messages")
                db.execute("""INSERT INTO outbound_requests(conversation_id,user_id,request_key,body_hash,body,status,created_at)
                    VALUES(?,?,?,?,?,'processing',?)""",(conversation_id,user["id"],payload.request_key,body_hash,payload.body,int(time.time())))
                audit(db,conv["org_id"],user["id"],"message.send_requested",conversation_id)
        try:
            message_id = await send_meta_message(conv["provider"],conv["business_id"],conv["customer_id"],payload.body,token)
            status = "sent"
        except ProviderRejected:
            message_id, status = None, "rejected"
        except DeliveryUncertain:
            message_id, status = None, "uncertain"
        with db_session(settings) as db:
            with transaction(db):
                db.execute("UPDATE outbound_requests SET status=?,external_id=? WHERE conversation_id=? AND request_key=?",
                           (status,message_id,conversation_id,payload.request_key))
                if status == "sent":
                    db.execute("""INSERT OR IGNORE INTO messages(conversation_id,external_id,body,kind,created_at,direction,sender_user_id)
                        VALUES (?,? ,?,'text',?,'outbound',?)""",
                        (conversation_id,message_id,payload.body,int(time.time()),user["id"]))
                    db.execute("UPDATE conversations SET last_preview=?,last_message_at=? WHERE id=?",
                               (payload.body[:180],int(time.time()),conversation_id))
                audit(db,conv["org_id"],user["id"],"message."+status,conversation_id)
        if status != "sent":
            return JSONResponse({"status":status,"message_id":None,"replayed":False},status_code=502)
        return {"status":"sent","message_id":message_id,"replayed":False}

    @app.post("/api/conversations/{conversation_id}/ai")
    async def ai_assist(request: Request, conversation_id: int, payload: AIInput):
        if not settings.enable_ai:
            raise HTTPException(503,"Local AI is not enabled")
        with db_session(settings) as db:
            user = current_user(request,db)
            csrf_guard(request,user,settings)
            conv, _ = accessible_conversation(db,user["id"],conversation_id)
            if db.execute("SELECT count(*) FROM audit_events WHERE user_id=? AND event='ai.requested' AND created_at>=?",
                          (user["id"],int(time.time())-60)).fetchone()[0] >= 3:
                raise HTTPException(429,"AI request limit reached; retry after a minute")
            knowledge = "\n".join(r["title"]+": "+r["content"] for r in db.execute(
                "SELECT title,content FROM knowledge_entries WHERE org_id=? ORDER BY id LIMIT 20",(conv["org_id"],)))
            recent_rows = list(db.execute(
                "SELECT direction,body FROM messages WHERE conversation_id=? ORDER BY created_at DESC,id DESC LIMIT 30",(conversation_id,)))
            context = "\n".join(r["direction"]+": "+r["body"] for r in reversed(recent_rows))
            db.execute("INSERT INTO audit_events(org_id,user_id,event,resource_id,created_at) VALUES (?,?,?,?,?)",
                        (conv["org_id"],user["id"],"ai.requested",conversation_id,int(time.time())))
        try:
            result = await ask_local_ai(settings.ai_url,settings.ai_key,settings.ai_model,payload.action,context,knowledge)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
            raise HTTPException(502,"Local AI unavailable; retry or compose a manual reply") from exc
        return {"result":result,"action":payload.action,"sent":False}

    @app.get("/api/knowledge")
    async def knowledge_list(request: Request, org_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            role = membership(db,user["id"],org_id)
            if role != "admin":
                raise HTTPException(403,"Administrator required")
            return {"items":[dict(r) for r in db.execute("SELECT id,title,content FROM knowledge_entries WHERE org_id=? ORDER BY title",(org_id,))]}

    @app.post("/api/knowledge")
    async def knowledge_add(request: Request, org_id: int, payload: KnowledgeInput):
        with db_session(settings) as db:
            with transaction(db):
                user = current_user(request,db)
                csrf_guard(request,user,settings)
                if membership(db,user["id"],org_id) != "admin":
                    raise HTTPException(403,"Administrator required")
                db.execute("""INSERT INTO knowledge_entries(org_id,title,content) VALUES (?,?,?)
                    ON CONFLICT(org_id,title) DO UPDATE SET content=excluded.content""",(org_id,payload.title,payload.content))
                audit(db,org_id,user["id"],"knowledge.saved",None)
        return {"ok":True}

    @app.get("/api/org-settings")
    async def org_settings(request: Request, org_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            role = membership(db,user["id"],org_id)
            row = db.execute("SELECT agent_scope FROM org_policies WHERE org_id=?",(org_id,)).fetchone()
            channels = [dict(r) for r in db.execute(
                "SELECT provider,business_id FROM channels WHERE org_id=? ORDER BY provider",(org_id,))] if role=="admin" else []
            return {"agent_scope":row["agent_scope"] if row else "all", "can_edit":role=="admin",
                    "configured_channels":channels}

    @app.post("/api/org-settings")
    async def edit_org_settings(request: Request, org_id: int, payload: OrgPolicyInput):
        with db_session(settings) as db:
            with transaction(db):
                admin = current_user(request,db)
                csrf_guard(request,admin,settings)
                if membership(db,admin["id"],org_id) != "admin":
                    raise HTTPException(403,"Administrator required")
                db.execute("""INSERT INTO org_policies(org_id,agent_scope) VALUES (?,?)
                    ON CONFLICT(org_id) DO UPDATE SET agent_scope=excluded.agent_scope""",(org_id,payload.agent_scope))
                audit(db,org_id,admin["id"],"org.policy_changed",None)
        return {"agent_scope":payload.agent_scope}

    @app.get("/api/admin/overview")
    async def admin_overview(request: Request, org_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            if membership(db,user["id"],org_id) != "admin":
                raise HTTPException(403,"Administrator required")
            stats = dict(db.execute("""SELECT COUNT(*) AS total,
                SUM(CASE WHEN c.assignee_id IS NULL THEN 1 ELSE 0 END) AS unassigned
                FROM conversations c JOIN channels ch ON ch.id=c.channel_id WHERE ch.org_id=?""",(org_id,)).fetchone())
            stats["unassigned"] = stats["unassigned"] or 0
            stats["members"] = db.execute("SELECT count(*) FROM memberships WHERE org_id=?",(org_id,)).fetchone()[0]
            stats["queued_notifications"] = db.execute("SELECT count(*) FROM notification_outbox WHERE org_id=? AND status='queued'",(org_id,)).fetchone()[0]
            events = [dict(r) for r in db.execute("""SELECT a.event,a.created_at,a.resource_id,u.name AS actor
                FROM audit_events a LEFT JOIN users u ON a.user_id=u.id
                WHERE a.org_id=? ORDER BY a.id DESC LIMIT 30""",(org_id,))]
            return {"metrics":stats,"events":events}

    @app.get("/api/stream")
    async def stream(request: Request, org_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            membership(db,user["id"],org_id)
            uid = user["id"]
        async def events():
            previous = None
            # Close periodically; native EventSource automatically reconnects.
            for _ in range(25):
                if await request.is_disconnected():
                    break
                with db_session(settings) as db:
                    if not db.execute("SELECT 1 FROM sessions WHERE token_hash=? AND expires_at>?",
                            (hashlib.sha256(request.cookies[COOKIE].encode()).hexdigest(),int(time.time()))).fetchone():
                        break
                    membership(db,uid,org_id)
                    latest_msg = db.execute("""SELECT COALESCE(MAX(m.id),0) FROM messages m JOIN conversations c ON m.conversation_id=c.id
                        JOIN channels ch ON c.channel_id=ch.id WHERE ch.org_id=?""",(org_id,)).fetchone()[0]
                    latest_audit = db.execute("SELECT COALESCE(MAX(id),0) FROM audit_events WHERE org_id=?",(org_id,)).fetchone()[0]
                    revision = f"{latest_msg}:{latest_audit}"
                if previous is not None and revision != previous:
                    yield "event: refresh\ndata: {}\n\n"
                else:
                    yield ": heartbeat\n\n"
                previous = revision
                await asyncio.sleep(2)
        return StreamingResponse(events(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})

    @app.get("/api/team")
    async def get_team(request: Request, org_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            membership(db,user["id"],org_id)
            return {"items":[dict(r) for r in db.execute("""SELECT u.id,u.name,u.email,u.color,m.role
                FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.org_id=? ORDER BY u.name,u.id""",(org_id,))]}

    @app.post("/api/team")
    async def add_team(request: Request, org_id: int, payload: TeamInput):
        with db_session(settings) as db:
            with transaction(db):
                admin = current_user(request,db)
                csrf_guard(request,admin,settings)
                if membership(db,admin["id"],org_id) != "admin":
                    raise HTTPException(403, "Administrator required")
                db.execute("INSERT OR IGNORE INTO users(email,name) VALUES (?,?)",(payload.email,payload.email))
                target = db.execute("SELECT id FROM users WHERE email=?",(payload.email,)).fetchone()
                previous_role = db.execute("SELECT role FROM memberships WHERE org_id=? AND user_id=?",(org_id,target["id"])).fetchone()
                if previous_role and previous_role["role"] == "admin" and payload.role == "agent":
                    remaining = db.execute("SELECT COUNT(*) FROM memberships WHERE org_id=? AND role='admin'",(org_id,)).fetchone()[0]
                    if target["id"] == admin["id"] or remaining <= 1:
                        raise HTTPException(409,"Transfer administrator access before demoting this account")
                db.execute("INSERT INTO memberships(org_id,user_id,role) VALUES (?,?,?) ON CONFLICT(org_id,user_id) DO UPDATE SET role=excluded.role",
                           (org_id,target["id"],payload.role))
                colors = ("#82afff", "#ffa77c", "#9edfae", "#d5a6ff", "#f4d47b", "#8fdae0")
                if db.execute("SELECT color FROM users WHERE id=?",(target["id"],)).fetchone()[0] == "#7b8eff":
                    db.execute("UPDATE users SET color=? WHERE id=?",(colors[target["id"] % len(colors)],target["id"]))
                audit(db,org_id,admin["id"],"membership.upserted",target["id"])
                return {"ok":True,"user_id":target["id"]}

    @app.delete("/api/team/{member_id}")
    async def remove_team(request: Request, member_id: int, org_id: int):
        with db_session(settings) as db:
            with transaction(db):
                admin = current_user(request,db)
                csrf_guard(request,admin,settings)
                if membership(db,admin["id"],org_id) != "admin":
                    raise HTTPException(403,"Administrator required")
                if member_id == admin["id"]:
                    raise HTTPException(409,"You cannot remove your own administrator access")
                membership(db,member_id,org_id)
                db.execute("""UPDATE conversations SET assignee_id=NULL WHERE assignee_id=? AND channel_id IN
                    (SELECT id FROM channels WHERE org_id=?)""",(member_id,org_id))
                db.execute("DELETE FROM notification_outbox WHERE org_id=? AND recipient_id=? AND status='queued'",(org_id,member_id))
                db.execute("DELETE FROM memberships WHERE org_id=? AND user_id=?",(org_id,member_id))
                if not db.execute("SELECT 1 FROM memberships WHERE user_id=?",(member_id,)).fetchone():
                    db.execute("DELETE FROM sessions WHERE user_id=?",(member_id,))
                audit(db,org_id,admin["id"],"membership.revoked",member_id)
        return {"ok":True}

    @app.delete("/api/saved-replies/{reply_id}")
    async def delete_saved_reply(request: Request, reply_id: int, org_id: int):
        with db_session(settings) as db:
            with transaction(db):
                admin = current_user(request,db)
                csrf_guard(request,admin,settings)
                if membership(db,admin["id"],org_id) != "admin":
                    raise HTTPException(403,"Administrator required")
                if not db.execute("DELETE FROM saved_replies WHERE org_id=? AND id=?",(org_id,reply_id)).rowcount:
                    raise HTTPException(404,"Saved reply not found")
                audit(db,org_id,admin["id"],"saved_reply.deleted",reply_id)
        return {"ok":True}

    @app.delete("/api/knowledge/{entry_id}")
    async def delete_knowledge(request: Request, entry_id: int, org_id: int):
        with db_session(settings) as db:
            with transaction(db):
                admin = current_user(request,db)
                csrf_guard(request,admin,settings)
                if membership(db,admin["id"],org_id) != "admin":
                    raise HTTPException(403,"Administrator required")
                if not db.execute("DELETE FROM knowledge_entries WHERE org_id=? AND id=?",(org_id,entry_id)).rowcount:
                    raise HTTPException(404,"Knowledge entry not found")
                audit(db,org_id,admin["id"],"knowledge.deleted",entry_id)
        return {"ok":True}

    @app.get("/api/saved-replies")
    async def saved_replies(request: Request, org_id: int):
        with db_session(settings) as db:
            user = current_user(request,db)
            membership(db,user["id"],org_id)
            return {"items":[dict(r) for r in db.execute("SELECT id,title,body FROM saved_replies WHERE org_id=? ORDER BY title",(org_id,))]}

    @app.post("/api/saved-replies")
    async def create_saved_reply(request: Request, org_id: int, payload: SavedReplyInput):
        with db_session(settings) as db:
            with transaction(db):
                user = current_user(request,db)
                csrf_guard(request,user,settings)
                if membership(db,user["id"],org_id) != "admin":
                    raise HTTPException(403, "Administrator required")
                try:
                    row = db.execute("INSERT INTO saved_replies(org_id,title,body) VALUES (?,?,?)",(org_id,payload.title,payload.body))
                except sqlite3.IntegrityError as exc:
                    raise HTTPException(409, "Saved reply title already exists") from exc
                audit(db,org_id,user["id"],"saved_reply.created",row.lastrowid)
                return {"ok":True,"id":row.lastrowid}

    @app.get("/webhooks/meta")
    async def meta_verify(request: Request):
        q = request.query_params
        token = q.get("hub.verify_token","")
        if (not settings.meta_verify_token or q.get("hub.mode") != "subscribe" or
                not hmac.compare_digest(token, settings.meta_verify_token)):
            raise HTTPException(403, "Webhook verification rejected")
        return PlainTextResponse(q.get("hub.challenge", ""))

    @app.post("/webhooks/meta")
    async def meta_receive(request: Request):
        try:
            declared = int(request.headers.get("content-length", "0"))
        except ValueError as exc:
            raise HTTPException(400, "Invalid content length") from exc
        if declared > 262144:
            raise HTTPException(413, "Webhook body too large")
        data = await request.body()
        if len(data) > 262144:
            raise HTTPException(413, "Webhook body too large")
        if not verify_meta_signature(settings.meta_app_secret, data, request.headers.get("x-hub-signature-256", "")):
            raise HTTPException(403, "Webhook signature rejected")
        try:
            payload = json.loads(data)
            if not isinstance(payload,dict):
                raise ValueError("Expected object")
            with db_session(settings) as db:
                created = ingest_events(db,payload)
        except (ValueError, TypeError, sqlite3.DatabaseError) as exc:
            raise HTTPException(400,"Invalid webhook payload") from exc
        return {"received":True,"inserted":created}

    return app


app = create_app()