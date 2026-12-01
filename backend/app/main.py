"""FastAPI backend for the adaptive assistant prototype.

Demo auth: the frontend sends X-User-Id. Every query is scoped by the org
and user resolved from it, which is how tenant isolation is shown (D3). A
real system would use proper single sign-on instead."""

import json
import secrets
import os

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Load backend/.env if present (no extra dependency needed).
_env = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(_env):
    for _line in open(_env, encoding="utf-8"):
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.strip().split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

from . import logic
from .db import db, init_db, now, row, rows
from .providers import get_provider

app = FastAPI(title="Adaptive AI assistant prototype (student project)")


# Optional password gate for a public demo. Set APP_PASSWORD in the server's
# environment (never in the repo). Without it the app is open, as in local dev.
import hashlib
import hmac
from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
_TOKEN = hmac.new(APP_PASSWORD.encode(), b"prototype-login", hashlib.sha256).hexdigest() if APP_PASSWORD else ""
LOGIN_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in</title><style>body{{font-family:system-ui,sans-serif;background:#f4f5f9;display:grid;place-items:center;height:100vh;margin:0}}
form{{background:#fff;padding:28px;border-radius:12px;border:1px solid #e3e5ee;width:300px}}h1{{font-size:18px;margin:0 0 4px}}
p{{color:#6b7088;font-size:13px;margin:0 0 14px}}input{{width:100%;box-sizing:border-box;padding:9px;border:1px solid #e3e5ee;border-radius:8px;margin-bottom:10px}}
button{{width:100%;padding:9px;border:0;border-radius:8px;background:#5b47e0;color:#fff;font-weight:600}}.err{{color:#c2353b}}</style></head>
<body><form method="post" action="/login"><h1>Adaptive assistant</h1><p>Student prototype (LUT course project). Enter the password.</p>
{error}<input type="password" name="password" autofocus placeholder="Password"><button>Sign in</button></form></body></html>"""


@app.middleware("http")
async def password_gate(request: Request, call_next):
    if not APP_PASSWORD or request.url.path in ("/login", "/api/health"):
        return await call_next(request)
    if hmac.compare_digest(request.cookies.get("proto_auth", ""), _TOKEN):
        return await call_next(request)
    if request.url.path.startswith("/api/"):
        return HTMLResponse("Sign in first", status_code=401)
    return RedirectResponse("/login", status_code=303)


@app.get("/login", include_in_schema=False)
def login_page():
    return HTMLResponse(LOGIN_PAGE.format(error=""))


@app.post("/login", include_in_schema=False)
async def login(request: Request):
    from urllib.parse import parse_qs
    form = parse_qs((await request.body()).decode())
    if APP_PASSWORD and hmac.compare_digest(form.get("password", [""])[0], APP_PASSWORD):
        r = RedirectResponse("/", status_code=303)
        r.set_cookie("proto_auth", _TOKEN, httponly=True, secure=request.url.scheme == "https" or
                     request.headers.get("x-forwarded-proto") == "https", samesite="lax", max_age=60 * 60 * 24 * 30)
        return r
    return HTMLResponse(LOGIN_PAGE.format(error='<p class="err">Wrong password.</p>'), status_code=401)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
init_db()
provider = get_provider()

TABS = ["Products and Services", "Brand", "Market and Competitors", "Marketing", "Legal"]
TEMPLATES = [
    {"id": "linkedin", "title": "LinkedIn post", "prompt": "Write a LinkedIn post about "},
    {"id": "newsletter", "title": "Newsletter intro", "prompt": "Write a newsletter intro about "},
    {"id": "brainstorm", "title": "Brainstorm content ideas", "prompt": "Brainstorm content ideas for "},
    {"id": "results", "title": "Summarise campaign results", "prompt": "Analyse these campaign results: "},
]


# ------------------------------------------------------------------ auth

def current_user(x_user_id: int | None = Header(default=None)):
    if not x_user_id:
        raise HTTPException(401, "Unknown user")
    with db() as c:
        u = row(c.execute("SELECT * FROM users WHERE id=?", (x_user_id,)).fetchone())
    # The seeded users are templates only: nobody works in them directly, so
    # no visitor can change what the next one sees.
    if not u or u["sandbox"] is None:
        raise HTTPException(401, "Unknown user")
    return u


def require_admin(user):
    if user["role"] != "admin":
        raise HTTPException(403, "Organisation knowledge can only be changed by an admin")


def get_brand(c, user, brand_id):
    b = row(c.execute("SELECT * FROM brands WHERE id=? AND org_id=?", (brand_id, user["org_id"])).fetchone())
    if not b:
        raise HTTPException(404, "Brand not found in your organisation")
    return b


def get_project(c, user, project_id):
    if not project_id:
        return None
    p = row(c.execute("SELECT * FROM projects WHERE id=? AND org_id=? AND user_id=?",
                      (project_id, user["org_id"], user["id"])).fetchone())
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def get_conv(c, user, conv_id):
    conv = row(c.execute("SELECT * FROM conversations WHERE id=? AND org_id=? AND user_id=?",
                         (conv_id, user["org_id"], user["id"])).fetchone())
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv


def level_rows(c, user, level, scope_id):
    if level == "brand":
        q = "SELECT * FROM settings WHERE level='brand' AND scope_id=? AND org_id=?"
        return rows(c.execute(q, (scope_id, user["org_id"])).fetchall())
    q = "SELECT * FROM settings WHERE level=? AND scope_id=? AND org_id=? AND user_id=?"
    return rows(c.execute(q, (level, scope_id, user["org_id"], user["id"])).fetchall())


def effective_for(c, user, brand, project, preset, overrides):
    names = {"brand": brand["name"], "personal": "Me", "preset": logic.PRESETS[preset]["label"],
             "project": project["name"] if project else "", "task": "This chat"}
    return logic.resolve(
        level_rows(c, user, "brand", brand["id"]),
        level_rows(c, user, "personal", user["id"]),
        level_rows(c, user, "project", project["id"]) if project else [],
        preset, overrides, names)


# ------------------------------------------------------------- basics

@app.get("/api/health")
def health():
    return {"ok": True, "provider": provider.name, "provider_label": provider.label}


@app.get("/api/demo-users")
def demo_users(user=Depends(current_user)):
    """The users in this visitor's own sandbox: the visitor and their copy of
    the other company, for the tenant-isolation demo."""
    with db() as c:
        return rows(c.execute("""SELECT users.id, users.name, orgs.name AS org FROM users
                                 JOIN orgs ON orgs.id=users.org_id WHERE users.sandbox=?
                                 ORDER BY users.org_id""", (user["sandbox"],)).fetchall())


# ---------------------------------------------------------- visitors (fair onboarding)

class VisitorIn(BaseModel):
    mode: str = "setup"  # setup | example


def new_id(c, table):
    """Random, non-reusable id: a deleted visitor's id never comes back, and
    one visitor can't guess another's (the demo has no real login)."""
    while True:
        i = 10_000 + secrets.randbelow(2**50)
        if not c.execute(f"SELECT 1 FROM {table} WHERE id=?", (i,)).fetchone():
            return i


def copy_org(c, sandbox, org, t):
    """Copy one seeded org (brands, knowledge, brand settings) into a sandbox.
    Returns the new org id and a map from old to new brand ids."""
    oid = c.execute("INSERT INTO orgs(name, sandbox) VALUES (?,?)", (org["name"], sandbox)).lastrowid
    brand_map = {}
    for b in c.execute("SELECT * FROM brands WHERE org_id=? ORDER BY id", (org["id"],)).fetchall():
        bid = c.execute("INSERT INTO brands(org_id, name, description) VALUES (?,?,?)",
                        (oid, b["name"], b["description"])).lastrowid
        brand_map[b["id"]] = bid
        for k in c.execute("SELECT * FROM knowledge WHERE brand_id=? ORDER BY id", (b["id"],)).fetchall():
            c.execute("INSERT INTO knowledge(org_id, brand_id, tab, title, body, updated_at) VALUES (?,?,?,?,?,?)",
                      (oid, bid, k["tab"], k["title"], k["body"], t))
        for s in c.execute("SELECT * FROM settings WHERE level='brand' AND scope_id=?", (b["id"],)).fetchall():
            c.execute("""INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at)
                         VALUES (?,?,?,?,?,?,?,?)""", (oid, None, "brand", bid, s["key"], s["value"], s["origin"], t))
    return oid, brand_map


@app.post("/api/visitor")
def new_visitor(v: VisitorIn):
    """Each visitor gets a private copy of the demo: both made-up companies,
    their knowledge and brand settings, and their own users. Nothing a visitor
    adds, edits or deletes can reach another visitor. 'example' also
    copies the seeded marketer's preferences and projects; 'setup' starts
    with none."""
    t = now()
    with db() as c:
        orgs = rows(c.execute("SELECT * FROM orgs WHERE sandbox IS NULL ORDER BY id").fetchall())
        sandbox = new_id(c, "users")
        uid = None
        for i, org in enumerate(orgs):
            oid, brand_map = copy_org(c, sandbox, org, t)
            for su in c.execute("SELECT * FROM users WHERE org_id=? ORDER BY id", (org["id"],)).fetchall():
                main = i == 0 and uid is None
                new_uid = sandbox if main else new_id(c, "users")
                name = su["name"] if (not main or v.mode == "example") else "You"
                c.execute("INSERT INTO users(id, org_id, name, role, sandbox) VALUES (?,?,?,?,?)",
                          (new_uid, oid, name, "admin", sandbox))
                if main:
                    uid = new_uid
                if main and v.mode != "example":
                    # Sensible defaults for the switches; the visitor sees and can change them.
                    for key, value in (("alternatives", True), ("ask_when_missing", True)):
                        c.execute("""INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at)
                                     VALUES (?,?,?,?,?,?,?,?)""", (oid, uid, "personal", uid, key, json.dumps(value), "default", t))
                    continue
                for s in c.execute("SELECT * FROM settings WHERE level='personal' AND scope_id=?", (su["id"],)).fetchall():
                    c.execute("""INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at)
                                 VALUES (?,?,?,?,?,?,?,?)""", (oid, new_uid, "personal", new_uid, s["key"], s["value"], "example", t))
                for p in c.execute("SELECT * FROM projects WHERE user_id=? ORDER BY id", (su["id"],)).fetchall():
                    pid = c.execute("""INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at)
                                       VALUES (?,?,?,?,?,?)""", (oid, new_uid, brand_map[p["brand_id"]], p["name"], p["goal"], t)).lastrowid
                    for s in c.execute("SELECT * FROM settings WHERE level='project' AND scope_id=?", (p["id"],)).fetchall():
                        c.execute("""INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at)
                                     VALUES (?,?,?,?,?,?,?,?)""", (oid, new_uid, "project", pid, s["key"], s["value"], "example", t))
    return {"user_id": uid}


@app.delete("/api/visitor")
def end_visitor(user=Depends(current_user)):
    """'Start over': delete this visitor's whole sandbox, every org and user in it."""
    with db() as c:
        org_ids = [r[0] for r in c.execute("SELECT id FROM orgs WHERE sandbox=?", (user["sandbox"],))]
        for oid in org_ids:
            c.execute("DELETE FROM messages WHERE conversation_id IN (SELECT id FROM conversations WHERE org_id=?)", (oid,))
            for table in ("conversations", "changes", "settings", "projects", "knowledge", "brands", "users"):
                c.execute(f"DELETE FROM {table} WHERE org_id=?", (oid,))
            c.execute("DELETE FROM orgs WHERE id=?", (oid,))
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    with db() as c:
        org = row(c.execute("SELECT * FROM orgs WHERE id=?", (user["org_id"],)).fetchone())
        brands = rows(c.execute("SELECT * FROM brands WHERE org_id=?", (user["org_id"],)).fetchall())
    return {"user": user, "org": org, "brands": brands, "setting_defs": logic.SETTING_DEFS,
            "presets": {k: v["label"] for k, v in logic.PRESETS.items()}, "tabs": TABS,
            "provider": provider.label, "provider_name": provider.name}


@app.get("/api/templates")
def templates():
    return TEMPLATES


# ---------------------------------------------------------- knowledge

class KnowledgeIn(BaseModel):
    brand_id: int
    tab: str
    title: str
    body: str


@app.get("/api/knowledge")
def list_knowledge(brand_id: int, user=Depends(current_user)):
    with db() as c:
        get_brand(c, user, brand_id)
        items = rows(c.execute("SELECT * FROM knowledge WHERE brand_id=? AND org_id=? ORDER BY id",
                               (brand_id, user["org_id"])).fetchall())
        brand_settings = level_rows(c, user, "brand", brand_id)
    return {"items": items, "brand_settings": brand_settings}


@app.post("/api/knowledge")
def add_knowledge(k: KnowledgeIn, user=Depends(current_user)):
    require_admin(user)
    if k.tab not in TABS:
        raise HTTPException(400, "Unknown tab")
    with db() as c:
        get_brand(c, user, k.brand_id)
        kid = c.execute("INSERT INTO knowledge(org_id, brand_id, tab, title, body, updated_at) VALUES (?,?,?,?,?,?)",
                        (user["org_id"], k.brand_id, k.tab, k.title, k.body, now())).lastrowid
    return {"id": kid}


@app.put("/api/knowledge/{kid}")
def edit_knowledge(kid: int, k: KnowledgeIn, user=Depends(current_user)):
    require_admin(user)
    with db() as c:
        c.execute("UPDATE knowledge SET title=?, body=?, updated_at=? WHERE id=? AND org_id=?",
                  (k.title, k.body, now(), kid, user["org_id"]))
    return {"ok": True}


@app.delete("/api/knowledge/{kid}")
def delete_knowledge(kid: int, user=Depends(current_user)):
    require_admin(user)
    with db() as c:
        c.execute("DELETE FROM knowledge WHERE id=? AND org_id=?", (kid, user["org_id"]))
    return {"ok": True}


# ---------------------------------------------------------- settings

class SettingIn(BaseModel):
    level: str
    scope_id: int
    key: str
    value: object


def check_scope(c, user, level, scope_id):
    if level == "brand":
        get_brand(c, user, scope_id)
        if user["role"] != "admin":
            raise HTTPException(403, "Only brand admins can change brand settings")
    elif level == "personal":
        if scope_id != user["id"]:
            raise HTTPException(403, "Not your settings")
    elif level == "project":
        get_project(c, user, scope_id)
    else:
        raise HTTPException(400, "Unknown level")


def upsert(c, user, level, scope_id, key, value, origin="manual"):
    if key not in logic.SETTING_DEFS:
        raise HTTPException(400, "Unknown setting")
    if logic.SETTING_DEFS[key].get("brand_only") and level != "brand":
        raise HTTPException(400, "Brand rules can only be set at brand level")
    user_id = None if level == "brand" else user["id"]
    c.execute("""INSERT INTO settings(org_id, user_id, level, scope_id, key, value, origin, updated_at)
                 VALUES (?,?,?,?,?,?,?,?)
                 ON CONFLICT(level, scope_id, key) DO UPDATE SET value=excluded.value,
                 origin=excluded.origin, updated_at=excluded.updated_at""",
              (user["org_id"], user_id, level, scope_id, key, json.dumps(value), origin, now()))


@app.put("/api/settings")
def put_setting(s: SettingIn, user=Depends(current_user)):
    with db() as c:
        check_scope(c, user, s.level, s.scope_id)
        if s.value in (None, "", []):
            c.execute("DELETE FROM settings WHERE level=? AND scope_id=? AND key=? AND org_id=?",
                      (s.level, s.scope_id, s.key, user["org_id"]))
        else:
            upsert(c, user, s.level, s.scope_id, s.key, s.value)
    return {"ok": True}


@app.delete("/api/settings/{sid}")
def delete_setting(sid: int, user=Depends(current_user)):
    """Real delete (GDPR erasure). Also removes the change log rows that
    hold the old value, so nothing of it stays behind."""
    with db() as c:
        s = row(c.execute("SELECT * FROM settings WHERE id=? AND org_id=?", (sid, user["org_id"])).fetchone())
        if not s or s["level"] == "brand" or s["user_id"] != user["id"]:
            raise HTTPException(404, "Setting not found")
        c.execute("DELETE FROM settings WHERE id=?", (sid,))
        c.execute("DELETE FROM changes WHERE level=? AND scope_id=? AND key=? AND user_id=?",
                  (s["level"], s["scope_id"], s["key"], user["id"]))
    return {"ok": True}


@app.get("/api/memory")
def memory(brand_id: int, user=Depends(current_user)):
    """'What I know' (F4): everything stored that shapes answers, by level."""
    with db() as c:
        brand = get_brand(c, user, brand_id)
        projects = rows(c.execute("SELECT * FROM projects WHERE org_id=? AND user_id=? AND brand_id=?",
                                  (user["org_id"], user["id"], brand_id)).fetchall())
        out = {
            "brand": {"name": brand["name"], "settings": level_rows(c, user, "brand", brand_id)},
            "personal": level_rows(c, user, "personal", user["id"]),
            "projects": [{**p, "settings": level_rows(c, user, "project", p["id"])} for p in projects],
            "not_stored": ["Your expertise level", "A profile built from your past chats (History keeps them, but they are not mined)",
                           "Anything you did not save yourself"],
        }
    return out


@app.delete("/api/me/data")
def erase_me(user=Depends(current_user)):
    """Delete everything stored about this user: personal and project
    settings, projects, chats, change log."""
    with db() as c:
        conv_ids = [r[0] for r in c.execute("SELECT id FROM conversations WHERE user_id=?", (user["id"],))]
        for cid in conv_ids:
            c.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        c.execute("DELETE FROM conversations WHERE user_id=?", (user["id"],))
        c.execute("DELETE FROM settings WHERE user_id=?", (user["id"],))
        c.execute("DELETE FROM projects WHERE user_id=?", (user["id"],))
        c.execute("DELETE FROM changes WHERE user_id=?", (user["id"],))
    return {"ok": True}


# ---------------------------------------------------------- projects

class ProjectIn(BaseModel):
    brand_id: int
    name: str
    goal: str = ""
    settings: dict = {}


@app.get("/api/projects")
def list_projects(brand_id: int, user=Depends(current_user)):
    with db() as c:
        get_brand(c, user, brand_id)
        return rows(c.execute("SELECT * FROM projects WHERE org_id=? AND user_id=? AND brand_id=? ORDER BY id",
                              (user["org_id"], user["id"], brand_id)).fetchall())


@app.post("/api/projects")
def create_project(p: ProjectIn, user=Depends(current_user)):
    with db() as c:
        get_brand(c, user, p.brand_id)
        pid = c.execute("INSERT INTO projects(org_id, user_id, brand_id, name, goal, created_at) VALUES (?,?,?,?,?,?)",
                        (user["org_id"], user["id"], p.brand_id, p.name, p.goal, now())).lastrowid
        for k, v in p.settings.items():
            if v not in (None, "", []) and k in logic.SETTING_DEFS and not logic.SETTING_DEFS[k].get("brand_only"):
                upsert(c, user, "project", pid, k, v, origin="setup")
    return {"id": pid}


@app.put("/api/projects/{pid}")
def edit_project(pid: int, p: ProjectIn, user=Depends(current_user)):
    with db() as c:
        get_project(c, user, pid)
        c.execute("UPDATE projects SET name=?, goal=? WHERE id=?", (p.name, p.goal, pid))
    return {"ok": True}


@app.delete("/api/projects/{pid}")
def delete_project(pid: int, user=Depends(current_user)):
    with db() as c:
        get_project(c, user, pid)
        c.execute("DELETE FROM settings WHERE level='project' AND scope_id=?", (pid,))
        c.execute("DELETE FROM changes WHERE level='project' AND scope_id=?", (pid,))
        c.execute("UPDATE conversations SET project_id=NULL WHERE project_id=?", (pid,))
        c.execute("DELETE FROM projects WHERE id=?", (pid,))
    return {"ok": True}


class ExamplesIn(BaseModel):
    examples: list[str]


@app.post("/api/setup/from-examples")
def setup_from_examples(e: ExamplesIn, user=Depends(current_user)):
    examples = [x for x in e.examples if x.strip()]
    if not examples:
        raise HTTPException(400, "Paste at least one example")
    # The examples are used once to suggest settings and are not stored (D9).
    return provider.extract_style(examples)


# ---------------------------------------------------------- chat

class ChatIn(BaseModel):
    brand_id: int
    project_id: int | None = None
    conversation_id: int | None = None
    message: str
    preset: str | None = None  # "write" | "analyse" | None for automatic


def context_for(c, user, conv, request):
    brand = get_brand(c, user, conv["brand_id"])
    project = get_project(c, user, conv["project_id"]) if conv["project_id"] else None
    knowledge = rows(c.execute("SELECT tab, title, body FROM knowledge WHERE brand_id=? AND org_id=?",
                               (brand["id"], user["org_id"])).fetchall())
    eff = effective_for(c, user, brand, project, conv["task_preset"], conv["overrides"])
    return {"brand": brand, "project": project, "knowledge": knowledge, "effective": eff,
            "preset": conv["task_preset"], "request": request}


def active_view(ctx, conv):
    return {"brand": ctx["brand"]["name"], "project": ctx["project"]["name"] if ctx["project"] else None,
            "preset": conv["task_preset"], "preset_manual": bool(conv["preset_manual"]),
            "effective": ctx["effective"]}


@app.get("/api/active")
def active(brand_id: int, project_id: int | None = None, conversation_id: int | None = None,
           preset: str | None = None, user=Depends(current_user)):
    """What the settings bar shows before and between messages (F3)."""
    with db() as c:
        if conversation_id:
            conv = get_conv(c, user, conversation_id)
        else:
            conv = {"brand_id": brand_id, "project_id": project_id, "task_preset": preset or "chat",
                    "preset_manual": bool(preset), "overrides": {}}
        ctx = context_for(c, user, conv, "")
        return active_view(ctx, conv)


@app.post("/api/chat")
def chat(m: ChatIn, user=Depends(current_user)):
    text = m.message.strip()
    if not text:
        raise HTTPException(400, "Empty message")
    with db() as c:
        if m.conversation_id:
            conv = get_conv(c, user, m.conversation_id)
        else:
            get_brand(c, user, m.brand_id)
            get_project(c, user, m.project_id)
            cid = c.execute("""INSERT INTO conversations(org_id, user_id, brand_id, project_id, title,
                               created_at, updated_at) VALUES (?,?,?,?,?,?,?)""",
                            (user["org_id"], user["id"], m.brand_id, m.project_id, text[:60], now(), now())).lastrowid
            conv = get_conv(c, user, cid)

        proposals = logic.detect_preferences(text)
        if not proposals and provider.name != "mock" and len(text) < 120:
            proposals = provider.extract_preferences(text)
        revision = logic.is_revision(text, proposals) and bool(conv["last_request"])

        # Task preset: chosen by the user if they did, otherwise picked from the request (F5).
        if m.preset in logic.PRESETS:
            conv["task_preset"], conv["preset_manual"] = m.preset, 1
        elif not conv["preset_manual"] and not revision:
            conv["task_preset"] = logic.classify_task(text)

        # Requested changes apply to this answer right away, as 'this chat'
        # settings. Saving them for longer needs a click (F6, D7).
        conv["overrides"] = logic.apply_to_overrides(conv["overrides"], proposals)
        request = conv["last_request"] if revision else text
        if not revision:
            conv["last_request"] = text

        history = rows(c.execute("SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id",
                                 (conv["id"],)).fetchall())
        ctx = context_for(c, user, conv, text if provider.name != "mock" else request)
        answer, system_prompt = provider.generate(ctx, history)

        c.execute("INSERT INTO messages(conversation_id, role, content, meta, created_at) VALUES (?,?,?,?,?)",
                  (conv["id"], "user", text, json.dumps({}), now()))
        meta = {"used": logic.settings_used_summary(ctx["effective"], conv["task_preset"]),
                "materials": sorted({k["tab"] for k in ctx["knowledge"]}),
                "proposals": proposals, "revision": revision, "system_prompt": system_prompt,
                "provider": provider.label}
        mid = c.execute("INSERT INTO messages(conversation_id, role, content, meta, created_at) VALUES (?,?,?,?,?)",
                        (conv["id"], "assistant", answer, json.dumps(meta), now())).lastrowid
        c.execute("""UPDATE conversations SET task_preset=?, preset_manual=?, overrides=?, last_request=?,
                     updated_at=? WHERE id=?""",
                  (conv["task_preset"], conv["preset_manual"], json.dumps(conv["overrides"]),
                   conv["last_request"], now(), conv["id"]))
        msg = row(c.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone())
    return {"conversation_id": conv["id"], "message": msg, "active": active_view(ctx, conv)}


class PresetIn(BaseModel):
    preset: str  # write | analyse | auto


@app.post("/api/conversations/{cid}/preset")
def set_preset(cid: int, p: PresetIn, user=Depends(current_user)):
    with db() as c:
        get_conv(c, user, cid)
        if p.preset == "auto":
            c.execute("UPDATE conversations SET preset_manual=0 WHERE id=?", (cid,))
        elif p.preset in logic.PRESETS:
            c.execute("UPDATE conversations SET task_preset=?, preset_manual=1 WHERE id=?", (p.preset, cid))
    return {"ok": True}


class SaveIn(BaseModel):
    conversation_id: int
    proposals: list[dict]
    target: str  # project | personal | chat
    message_id: int | None = None


@app.post("/api/proposals/save")
def save_proposals(s: SaveIn, user=Depends(current_user)):
    """User clicked 'Save for this project / for me'. Writes the setting,
    logs the change for the notice + undo, and clears the chat-only copy."""
    with db() as c:
        conv = get_conv(c, user, s.conversation_id)
        if s.message_id:  # remember the choice so the question isn't shown again
            m = row(c.execute("SELECT meta FROM messages WHERE id=? AND conversation_id=?",
                              (s.message_id, conv["id"])).fetchone())
            if m:
                c.execute("UPDATE messages SET meta=? WHERE id=?",
                          (json.dumps({**m["meta"], "saved": s.target}), s.message_id))
        if s.target == "chat":
            return {"changes": []}
        if s.target == "project":
            if not conv["project_id"]:
                raise HTTPException(400, "This chat has no project")
            level, scope = "project", conv["project_id"]
        elif s.target == "personal":
            level, scope = "personal", user["id"]
        else:
            raise HTTPException(400, "Unknown target")
        changes = []
        overrides = dict(conv["overrides"])
        for p in s.proposals:
            key, value = p["key"], p["value"]
            if key not in logic.SETTING_DEFS:
                continue
            old = row(c.execute("SELECT value FROM settings WHERE level=? AND scope_id=? AND key=? AND org_id=?",
                                (level, scope, key, user["org_id"])).fetchone())
            before = old["value"] if old else None
            if logic.SETTING_DEFS[key]["type"] == "list":
                after = list(before or [])
                if value not in after:
                    after.append(value)
            else:
                after = value
            upsert(c, user, level, scope, key, after, origin="chat")
            chid = c.execute("""INSERT INTO changes(org_id, user_id, level, scope_id, key, before, after, created_at)
                                VALUES (?,?,?,?,?,?,?,?)""",
                             (user["org_id"], user["id"], level, scope, key, json.dumps(before),
                              json.dumps(after), now())).lastrowid
            changes.append({"id": chid, "level": level, "key": key, "label": p.get("label", key)})
            overrides.pop(key, None)
        c.execute("UPDATE conversations SET overrides=? WHERE id=?", (json.dumps(overrides), conv["id"]))
    return {"changes": changes}


@app.post("/api/changes/{chid}/undo")
def undo_change(chid: int, user=Depends(current_user)):
    with db() as c:
        ch = row(c.execute("SELECT * FROM changes WHERE id=? AND user_id=? AND undone=0", (chid, user["id"])).fetchone())
        if not ch:
            raise HTTPException(404, "Nothing to undo")
        if ch["before"] is None:
            c.execute("DELETE FROM settings WHERE level=? AND scope_id=? AND key=? AND org_id=?",
                      (ch["level"], ch["scope_id"], ch["key"], user["org_id"]))
        else:
            upsert(c, user, ch["level"], ch["scope_id"], ch["key"], ch["before"], origin="undo")
        c.execute("UPDATE changes SET undone=1 WHERE id=?", (chid,))
    return {"ok": True}


class SpanIn(BaseModel):
    message_id: int
    start: int
    end: int
    instruction: str


@app.post("/api/revise-span")
def revise_span(s: SpanIn, user=Depends(current_user)):
    """Rewrite only the selected part of an answer (F11, proposed R8)."""
    with db() as c:
        msg = row(c.execute("SELECT * FROM messages WHERE id=?", (s.message_id,)).fetchone())
        if not msg or msg["role"] != "assistant":
            raise HTTPException(404, "Message not found")
        conv = get_conv(c, user, msg["conversation_id"])
        text = msg["content"]
        if not (0 <= s.start < s.end <= len(text)):
            raise HTTPException(400, "Bad selection")
        selected = text[s.start:s.end]
        ctx = context_for(c, user, conv, s.instruction)
        new_part = provider.rewrite_span(ctx, text, selected, s.instruction)
        new_text = text[:s.start] + new_part + text[s.end:]
        meta = msg["meta"]
        meta.setdefault("edits", []).append({"before": selected, "after": new_part, "instruction": s.instruction})
        c.execute("UPDATE messages SET content=?, meta=? WHERE id=?", (new_text, json.dumps(meta), s.message_id))
        msg = row(c.execute("SELECT * FROM messages WHERE id=?", (s.message_id,)).fetchone())
    return {"message": msg, "span": {"start": s.start, "end": s.start + len(new_part)}}


@app.get("/api/conversations")
def list_conversations(brand_id: int, user=Depends(current_user)):
    with db() as c:
        return rows(c.execute("""SELECT conversations.id, title, task_preset, updated_at, projects.name AS project
                                 FROM conversations LEFT JOIN projects ON projects.id=conversations.project_id
                                 WHERE conversations.org_id=? AND conversations.user_id=? AND conversations.brand_id=?
                                 ORDER BY updated_at DESC""",
                              (user["org_id"], user["id"], brand_id)).fetchall())


@app.get("/api/conversations/{cid}")
def get_conversation(cid: int, user=Depends(current_user)):
    with db() as c:
        conv = get_conv(c, user, cid)
        msgs = rows(c.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (cid,)).fetchall())
        ctx = context_for(c, user, conv, "")
    return {"conversation": conv, "messages": msgs, "active": active_view(ctx, conv)}


@app.delete("/api/conversations/{cid}")
def delete_conversation(cid: int, user=Depends(current_user)):
    with db() as c:
        get_conv(c, user, cid)
        c.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        c.execute("DELETE FROM conversations WHERE id=?", (cid,))
    return {"ok": True}


@app.post("/api/conversations/{cid}/clear-chat-settings")
def clear_overrides(cid: int, user=Depends(current_user)):
    with db() as c:
        get_conv(c, user, cid)
        c.execute("UPDATE conversations SET overrides='{}' WHERE id=?", (cid,))
    return {"ok": True}


# Serve the built frontend if it exists (single-process demo).
dist = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
if os.path.isdir(dist):
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
