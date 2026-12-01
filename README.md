# Adaptive AI assistant: student prototype

This is a student prototype. It uses no company branding or real customer data. All companies in the demo are made up.

## What it shows

The idea from the survey (n=79): **the assistant knows your brand, project and preferences, shows you which ones it is using, and never changes them behind your back.** Typical assistants today hold organisation-level knowledge only; this prototype adds the personal, project and task levels on top of it.

| Feature | Where in the app | Survey basis |
|---|---|---|
| F1 Four levels (brand, me, project, this chat) and project profiles | Projects, My preferences, Knowledge → Brand | Q11, Q14, Q16 |
| F2 Audience, tone, brand rules, phrases to avoid | All settings pages | Q8, Q9 |
| F3 Active settings bar, "shaped by" list under each answer | Chat panel, above the input | Q20 |
| F4 "What I know": view, edit, delete; delete all my data | 🧠 button in the chat panel; My preferences | Q17, Q20 |
| F5 Task presets Write / Analyse, picked automatically, one click to change | Task chip in the settings bar | Q12a, Q15 |
| F6 Change it in chat, then "save for project / for me / just this chat", with undo | Type e.g. "shorter, less salesy" | Q19, Q20 |
| F7 Guided setup: questions, example texts, or a sample profile, then review | Projects → New project | Q18 |
| F8 Ask one question when audience or goal is missing | Chat with no project selected | Q12c |
| F9 Alternatives within the task, on by default | Write answers | Q12b |
| F10 Quick actions: Shorter, More formal, Simpler, Less salesy | Under each answer | Q19, TH Q8 |
| F11 Revise only a selected part | Select text in an answer | Q21 |

## Run it

You need Python 3.11+ and Node 20+.

**Backend** (port 8000):

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The database (`backend/prototype.db`) is created and filled with demo data on first start. Delete the file to reset the demo.

**Frontend** (port 5173), in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

**Single process instead** (good for the fair laptop): run `npm run build` in `frontend`, then start only the backend and open http://localhost:8000. The backend serves the built frontend.

## Real model: Gemini on Vertex AI (EU)

Without a key the app runs on a **mock model**: answers are built from templates using the same settings, so the whole adaptation flow works, but the text is canned. The red badge at the top says "Mock model (no API key)".

To use Gemini:

1. A Google Cloud project with the Vertex AI API enabled (`gcloud services enable aiplatform.googleapis.com`).
2. Log in once: `gcloud auth application-default login` (or point `GOOGLE_APPLICATION_CREDENTIALS` to a service-account key).
3. Copy `backend/.env.example` to `backend/.env` and set:

   ```
   LLM_PROVIDER=vertex
   GOOGLE_CLOUD_PROJECT=<your project id>
   GOOGLE_CLOUD_LOCATION=europe-north1
   VERTEX_MODEL=gemini-2.5-flash
   ```

4. Restart the backend. The badge turns green and shows the model and region.

If Vertex AI can't start (missing project or credentials), the backend prints why and falls back to the mock.

Only Vertex AI in an EU region is supported, because the project requires data to stay in Europe. To try another model (for example the European open model Poro 2), add a class in `backend/app/providers.py`.

## Password for a public demo

Set `APP_PASSWORD` in the server's environment (not in the repo). The app then shows a sign-in page and keeps visitors signed in for 30 days with a cookie. Without it, the app is open, which is what you want locally.

## Code layout

```
backend/app/
  main.py        API, every query scoped to the caller's org and user
  logic.py       setting levels, task presets, chat change detection, system prompt
  providers.py   mock model and Gemini on Vertex AI
  db.py          SQLite schema
  seed.py        made-up demo organisations, brands, projects
frontend/src/
  App.jsx        layout: top bar, side nav, pages, chat panel
  Chat.jsx       chat panel, settings bar, What I know, revise selection
  Settings.jsx   knowledge tabs, projects, my preferences, guided setup
DECISIONS.md     design decisions with rationale
```

## Known limits

- Demo login: the user is picked from a menu and sent as a header. A real version would use proper single sign-on.
- Chat change detection uses rules for common phrases; with Vertex AI the model is asked when no rule matches.
- The mock model's text is canned and its "revise part" only knows a few instructions.
- No roles beyond "admin can edit brand settings", no retrieval over large knowledge bases.
