# YouTube Shorts AI Agent (Windows + MySQL 8 + Redis)

Local-first FastAPI project. It discovers trend signals, drafts an original idea/script with a configurable LangChain-supported LLM, creates narration with Edge TTS, renders a vertical MP4 with FFmpeg, checks basic output properties, and optionally uploads through YouTube OAuth.

## Important limitations of this starter
- Google Trends RSS is an unofficial discovery feed and is not a guaranteed complete trend ranking. It can return no results; the project also supports YouTube most-popular discovery when `YOUTUBE_API_KEY` is set.
- The renderer currently creates branded text-card scenes, not cinematic AI-generated footage. Plug a licensed stock-video or image/video generation provider into `app/services/rendering.py` for richer visuals.
- `AUTO_PUBLISH=false` and YouTube privacy is `private` by default. Do not enable unattended public publishing until you have reviewed several outputs.
- YouTube upload requires OAuth 2.0 user consent. An API key alone cannot upload.
- Analytics reporting is scaffolded in the schema; YouTube Analytics API integration is a later extension.

## 1. Prerequisites
1. Python 3.11 or 3.12 (64-bit).
2. MySQL Server 8 running locally.
3. Redis running locally (native Redis-compatible Windows service or Docker Desktop).
4. FFmpeg and FFprobe installed and available on PATH.
5. An API key for your selected LLM provider (or a local Ollama server).
6. Google Cloud project with YouTube Data API v3 enabled and OAuth consent configured.

Check tools in PowerShell:
```powershell
python --version
mysql --version
redis-cli ping
ffmpeg -version
ffprobe -version
```

## 2. Create database
In MySQL Workbench or mysql CLI:
```sql
CREATE DATABASE yt_shorts_agent CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'shorts_app'@'localhost' IDENTIFIED BY 'choose_a_strong_password';
GRANT ALL PRIVILEGES ON yt_shorts_agent.* TO 'shorts_app'@'localhost';
FLUSH PRIVILEGES;
```

## 3. Setup
Extract the ZIP, open PowerShell in the project directory:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env`: set MySQL credentials, choose `LLM_PROVIDER` and `LLM_MODEL`, provide the corresponding provider key, and leave `AUTO_PUBLISH=false` initially.

The default configuration is Groq (`LLM_PROVIDER=groq`, `LLM_MODEL=llama-3.3-70b-versatile`). Supported `LLM_PROVIDER` values are `google_genai`, `groq`, `anthropic`, and `ollama`. Set `GOOGLE_API_KEY`, `GROQ_API_KEY`, or `ANTHROPIC_API_KEY` for the selected cloud provider. Ollama runs locally and does not need a provider key. Both the script-generation pipeline and Deep Agents use this same provider configuration. Add another LangChain provider by installing its LangChain integration and registering its provider identifier in `app/agents/model_provider.py`.

## 4. Start Redis
If using Docker Desktop:
```powershell
docker run -d --name shorts-redis -p 6379:6379 --restart unless-stopped redis:7-alpine
```
Check:
```powershell
redis-cli ping
```
Expected: `PONG`.

## 5. Install FFmpeg
Install FFmpeg (for example with `winget install Gyan.FFmpeg`) and reopen PowerShell. Confirm `ffmpeg -version` and `ffprobe -version`.

## 6. Run database migration
```powershell
alembic upgrade head
```
If you need to create the first DB manually, run the SQL in section 2 first. Alembic creates the application tables.

## 7. Configure YouTube OAuth
1. Open Google Cloud Console: https://console.cloud.google.com/
2. Create/select a project and enable **YouTube Data API v3**.
3. Configure the OAuth consent screen. Add your Google account as a test user if the app is in testing.
4. Create OAuth client ID → **Desktop app**.
5. Download the JSON and save it as `credentials/youtube_client_secret.json`.
6. Keep the file private; do not commit it.
7. The first upload opens a browser for consent and stores `credentials/youtube_token.json`.

The app requests `youtube.upload`. Uploads are set to private by default. Google may apply additional verification or quota restrictions to projects.

## 8. Start the application (three PowerShell windows)
Window 1 — API:
```powershell
.\.venv\Scripts\Activate.ps1
python run.py
```
Docs: http://127.0.0.1:8000/docs

Window 2 — Celery worker (Windows uses solo pool):
```powershell
.\.venv\Scripts\Activate.ps1
celery -A app.celery_app.celery_app worker --loglevel=INFO --pool=solo
```

Window 3 — Celery Beat scheduler:
```powershell
.\.venv\Scripts\Activate.ps1
celery -A app.celery_app.celery_app beat --loglevel=INFO
```
Keep all three processes running. The PC must remain awake and connected to the internet. For production-like Windows operation, use Task Scheduler or NSSM to restart these processes after reboot.

## 9. Test the API
- `GET http://127.0.0.1:8000/api/v1/health`
- `GET http://127.0.0.1:8000/api/v1/trends`
- `POST http://127.0.0.1:8000/api/v1/generate` with `{"publish": false}`

The Celery worker receives the job. Check the returned task id with `GET /api/v1/tasks/{task_id}`.

## 10. Manual pipeline run
```powershell
python -c "from app.agents.orchestrator import ShortsOrchestrator; print(ShortsOrchestrator().run_daily_pipeline())"
```
This generates a video but does not upload unless `AUTO_PUBLISH=true` or upload is explicitly wired into the task. Use the API task path for the scheduled flow.

## 11. Enable uploading
After a successful private test and OAuth consent:
- Keep `YOUTUBE_PRIVACY_STATUS=private` for validation.
- Set `AUTO_PUBLISH=true` only after checking output quality, rights, factual accuracy, and metadata.
- Set `YOUTUBE_PRIVACY_STATUS=public` if you deliberately want public uploads.
- Restart worker and Beat after changing `.env`.

## Troubleshooting
- `Can't connect to MySQL`: check MySQL service, port, database/user grants and `.env`.
- `Error 111/Connection refused` to Redis: start Redis and verify `redis-cli ping`.
- `ffmpeg not recognized`: add FFmpeg `bin` folder to PATH and reopen terminal.
- OAuth redirect/consent errors: check Desktop OAuth client, enabled API, consent-screen test users, and local browser.
- LLM errors: verify the selected provider key, model access, and network (or that the Ollama service is running).
- Windows Celery: use `--pool=solo`; do not use the default prefork pool on Windows.

## Security
Never share `.env`, OAuth client secrets, or `youtube_token.json`. Rotate credentials if exposed. Keep generated assets and third-party footage licensed for commercial use.

---
# V2 — Deep Agents SDK hierarchical runtime

V2 adds the **actual Python Deep Agents SDK** (`deepagents.create_deep_agent`), with SDK-managed `task` delegation and three specialized child agents (trend researcher, creative director, production editor). Agent files are persisted in a shared local filesystem workspace; durable task lifecycle/results are stored in MySQL independently of Celery's Redis result TTL.

## V2 configuration
The requested modes are defaults: `SPAWNING_MODE=dynamic`, `ORGANIZATION_MODE=hierarchical`, `PUBLISHING_MODE=private`, `INTERFACE_MODE=both`. The supervisor delegates through the Deep Agents SDK's subagent middleware. Dynamic fan-out is enabled through SDK task delegation; this V2 implementation does not fake subagents with ordinary Python functions.

## Upgrade
1. Back up your V1 database and project folder.
2. Install/activate the existing `.venv` and run `pip install -r requirements.txt`.
3. Configure `LLM_PROVIDER`, `LLM_MODEL`, and the selected provider's API key as described above.
4. Run `alembic upgrade head` to create `deep_agent_tasks`.
5. Start API and Celery worker as in V1. Windows Celery uses `--pool=solo`.

## V2 interfaces
- Dashboard: open `dashboard/index.html` locally while API runs. It submits tasks and lists task records.
- Terminal: `python -m app.agents.terminal "Research a trend and draft a Short"`
- API submit: `POST /api/v2/agent/tasks` JSON `{"prompt":"..."}`
- API task status: `GET /api/v2/agent/tasks/{uuid}`
- API task list: `GET /api/v2/agent/tasks`
- Workspace index: `GET /api/v2/agent/workspace`
- Swagger: `http://127.0.0.1:8000/docs`

## OAuth and publishing safety
V1 YouTube OAuth integration remains. Private is the configured publication mode and `AUTO_PUBLISH=false` remains the default. SDK agent tasks do not automatically upload or publish; an explicit publishing workflow should be reviewed and authorized separately. Store Google OAuth client/token files under `credentials/` and never commit them.

## Validation
Run `pytest -q`. Then verify migrations with `alembic upgrade head`, submit a task through the dashboard/API, and inspect its durable MySQL status and workspace artifacts. LLM execution requires working provider credentials and network access.
