# Twiggy Genie — complete project setup guide

This guide sets up the separate Python backend and React frontend from a fresh checkout. Commands are for **Windows PowerShell** unless stated otherwise. You do not need to deploy to test locally. Orders and delivery are simulated; the application does not charge money or dispatch real food.

## 1. Understand what you need

| Requirement | Purpose | Check |
|---|---|---|
| Git | Download/update the source | `git --version` |
| Python 3.12 | Backend runtime; the project requires Python >=3.12,<3.13 | `py -3.12 --version` |
| Node.js 22.22 or newer compatible release | Frontend tooling | `node --version` |
| npm | Install the locked frontend dependencies | `npm.cmd --version` |
| MongoDB replica set or Atlas cluster | Transactions, accounts, carts, orders and chat persistence | Backend `/readyz` after setup |
| Gemini and/or Groq credentials | Model-backed Genie; Groq or Gemini for transcription | Configure backend `.env` |
| Modern browser | Frontend, microphone recording and optional speech | Open local frontend |

Install Git from [git-scm.com](https://git-scm.com/downloads), Python from [python.org](https://www.python.org/downloads/) and Node from [nodejs.org](https://nodejs.org/en/download). Restart PowerShell after installing them. You can have other Python versions installed, but use the explicit `py -3.12` launcher below.

The frontend dependency contract is in `frontend/package.json`. Use the existing package lock rather than upgrading packages during initial setup. An ordinary standalone MongoDB instance is insufficient for transactional checkout: use Atlas or a correctly configured local replica set.

## 2. Download the repository

In a directory where you keep projects:

```powershell
git clone https://github.com/vedantjn27/Twiggy-Genie-Order-food-from-any-AI-assistant-over-MCP.git Twiggy-Genie
cd Twiggy-Genie
```

If you already have the project, open PowerShell in its existing root instead. Do not clone over it or overwrite local `.env` files. Before pulling updates, review `git status` and preserve any work you have not committed.

The root contains `backend/`, `frontend/`, the original dataset `twiggy_genie_v1/`, this guide, [folderstructure.txt](folderstructure.txt) and [ARCHITECTURE.md](ARCHITECTURE.md). The architecture PNG is inside `media/architecture/`.

## 3. Create an isolated backend environment first

From the project root:

```powershell
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/python.exe --version
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
backend/.venv/Scripts/python.exe -m pip check
```

Expected: Python 3.12, successful package installation and “No broken requirements found.” Development requirements include runtime dependencies plus test/lint/type-check tools. No global Python dependency installation is needed.

The **root `requirements.txt` is an exact copy of `backend/requirements.txt`**, provided for discoverability. Backend is the canonical location. For a runtime-only installation, use `backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt` instead of the development command. Do not install both separately unless intentionally changing environments.

Calling the environment's Python directly avoids PowerShell execution-policy problems. Activation is optional:

```powershell
.\backend\.venv\Scripts\Activate.ps1
```

If activation is blocked, keep using the direct executable paths in this guide. On macOS/Linux, create the environment with `python3.12 -m venv backend/.venv` and substitute `backend/.venv/bin/python` for the Windows executable; use `npm` in place of `npm.cmd`.

## 4. Create backend configuration without overwriting secrets

```powershell
if (-not (Test-Path backend/.env)) {
    Copy-Item backend/.env.example backend/.env
}
```

Open `backend/.env` in your editor. This is the backend configuration file, even when the server is started from another directory. Environment variables set in the process take precedence over the file. Never commit `.env`, share screenshots of its values, or place provider credentials in frontend configuration.

All supported settings and defaults are documented in `backend/.env.example`. Its `#` lines are comments; their colour depends on your editor theme. Do not paste terminal colour escape sequences into it.

### 4.1 Configure MongoDB Atlas

1. Sign in to [MongoDB Atlas](https://cloud.mongodb.com/) and create/select a project and cluster.
2. Create a **database user**, separate from your Atlas account. Give it the database permissions needed for the development database, normally read/write on `twiggy`.
3. Add your current public IP to the project IP access list. A changed network/VPN may require updating that entry.
4. In the cluster's connection workflow, choose the driver connection string. Insert your database username/password. Percent-encode special characters in credentials; remove the example angle-bracket placeholders.
5. Put the complete URI in `MONGODB_URI` in `backend/.env`. Set `MONGODB_DB=twiggy`, or your own dedicated development database name.
6. Save the file. Do not print the URI to check it. Verify connectivity using `/readyz` later.

Atlas requires an allowed client network address and a database user; an Atlas management API key is not a database password. See the [official connection prerequisites](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/).

For a local MongoDB alternative, configure a replica set, initiate it and use its replica-set URI in `MONGODB_URI`. Use a separate test database and user for integrations. Do not aim tests or seeding at an unrelated database.

### 4.2 Generate the JWT signing secret

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.generate_secret
cd ..
```

The script fills an empty `JWT_SECRET` with a securely generated value without printing it or replacing an existing secret. This is the backend signing secret, not the account access token or an assistant connection key. Changing it invalidates existing signed credentials; do not regenerate it during routine startup.

### 4.3 Add model and transcription credentials

**Gemini:** create a key in [Google AI Studio](https://aistudio.google.com/apikey) and enter it in `GEMINI_API_KEY`. Google's [API-key guide](https://ai.google.dev/gemini-api/docs/api-key) explains project/key setup.

**Groq:** create a key in [Groq Console](https://console.groq.com/keys), then enter it in `GROQ_API_KEY`. See the [Groq quickstart](https://console.groq.com/docs/quickstart).

The repository's configured model names are `GEMINI_MODEL`, `GEMINI_LITE_MODEL`, `GROQ_MODEL` and `GROQ_STT_MODEL`. Start with the defaults in the example file, but confirm that each ID is available to your account. Model availability, quotas, free access and billing can change; a key alone does not establish access to every configured model. The chat router tries Gemini, Gemini Lite and Groq; transcription tries Groq then Gemini. Basic menu/cart ordering does not need a model to fabricate responses during a provider outage.

Audio is decoded in memory; users edit the transcript before sending it. An ImageGen API key is not needed to run the frontend: its generated imagery is already stored as local assets.

### 4.4 Check local origins and hosts

For the standard local setup use:

```dotenv
ENV=development
PORT=8000
PUBLIC_BASE_URL=http://localhost:8000
TRUSTED_HOSTS=["localhost","127.0.0.1","testserver"]
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173","https://localhost:5173"]
MCP_ALLOWED_HOSTS=["localhost:*","127.0.0.1:*"]
MCP_ALLOWED_ORIGINS=[]
```

List values are JSON arrays, not comma-separated text. Use **localhost** consistently for frontend and backend browser URLs. Wildcard CORS disables cross-origin credential support in this application, so use explicit origins for cookie-based sign-in. Genie uses loopback MCP calls; retain loopback host access.

Leave `OAUTH_CLIENTS={}` and `OAUTH_CONSENT_URL=` for initial setup. Bearer-token assistant connections work without enabling OAuth.

### 4.5 Understand the remaining settings

| Group | Settings | When to change |
|---|---|---|
| Database connectivity | `MONGODB_TIMEOUT_MS`, `MONGODB_MAX_POOL_SIZE` | Explicit connection/pool tuning |
| Session lifetime | `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_DAYS`, `MCP_TOKEN_TTL_DAYS` | Deliberate session policy changes |
| Checkout | `HIGH_VALUE_THRESHOLD`, `CONFIRMATION_TTL_SECONDS`, `MAX_CART_LINES`, `MAX_CART_ITEM_QUANTITY` | Order policy; defaults are suitable for first tests |
| Delivery simulation | `SIM_TIME_SCALE`, `AVG_SPEED_KMPH`, `ROAD_FACTOR`, `DELIVERY_FEE`, `TAX_PERCENT`, `ENFORCE_OPEN_HOURS` | Controlled scenario testing; estimates remain simulated |
| Groups | `GROUP_MAX_MEMBERS`, `GROUP_MAX_PORTIONS`, `GROUP_TTL_MINUTES` | Group caps/expiry |
| Rate limits | `AUTH_RATE_LIMIT`, `CHAT_RATE_LIMIT`, `VOICE_RATE_LIMIT`, `EVAL_RATE_LIMIT` | Intentional account traffic policy |
| Model operations | `LLM_TIMEOUT_SECONDS`, `LLM_COOLDOWN_SECONDS`, `CHAT_TURN_TIMEOUT_SECONDS`, `CHAT_MAX_TOOLS`, `CHAT_HISTORY_LIMIT` | Provider and orchestrator bounds |
| Retention | `AUDIT_EVENT_TTL_DAYS`, `LLM_USAGE_TTL_DAYS` | Audit/usage retention |
| Evaluation | `EVAL_ENDPOINT_ENABLED`, `EVAL_TOKEN_TTL_HOURS` | Explicit local/judging evaluation setup |
| Diagnostics | `LOG_LEVEL`, `API_DOCS_ENABLED`, `MAX_REQUEST_BODY_BYTES`, `PASSWORD_HASH_CONCURRENCY` | Follow backend settings validation; avoid exposing sensitive diagnostics |

Keep unneeded settings at their example defaults. Restart the backend after changing `.env`.

## 5. Validate and seed the catalog

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.seed --validate-only
.\.venv\Scripts\python.exe -m scripts.seed
```

The first command validates without writing. The second uses the configured database, provisions indexes and imports the backend catalog transactionally. Expected catalog size: **120 restaurants and 3,000 dishes**; there are **40 supplied evaluation intents**. An identical second seed should report no catalog changes. Seeding needs the real database connection and replica-set transaction support.

The untouched supplied dataset is under `twiggy_genie_v1/`; backend seed JSON is under `backend/data/`. Some restaurant names do not match their assigned cuisine, such as Dosa Junction 7 serving desserts. This is source data, not a frontend remapping error. Do not rename/reassign menus merely to match names during setup.

You are now in `backend`; stay there for the next step.

## 6. Start and verify the backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Keep this terminal running. In another terminal:

```powershell
Invoke-RestMethod http://localhost:8000/healthz
Invoke-RestMethod http://localhost:8000/readyz
Invoke-RestMethod http://localhost:8000/api/meta
```

Expect liveness `ok`, readiness `ready`, and metadata containing cities/cuisines/diets/allergens and confirmation settings. A 503 readiness result means the process is running but MongoDB is not ready. Resolve it before account/order tests. If local API docs are enabled, `http://localhost:8000/docs` displays the API explorer; production should follow its own docs policy.

## 7. Install and configure the frontend

Open a **new terminal at the project root**, then:

```powershell
cd frontend
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
npm.cmd ci
```

`npm ci` installs the committed lockfile. The frontend's `.env` should contain:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

This address is public and compiled into the frontend build. Every `VITE_` setting is potentially visible in browser code. Never add MongoDB, Gemini, Groq, JWT or personal assistant secrets here. Restart Vite after editing this file.

The frontend now includes public mode-specific settings: `.env.development` selects `http://localhost:8000` for `npm run dev`, while `.env.production` selects `https://twiggy-genie-order-food-from-any-ai-6uoq.onrender.com` for `npm run build`. They override the generic `.env`; a hosting/shell environment variable overrides the mode files. Remove a stale localhost `VITE_API_BASE_URL` from the frontend hosting environment before deploying. Production preview also uses the production backend. See [Vite's mode rules](https://vite.dev/guide/env-and-mode).

For this Render backend, set production `PUBLIC_BASE_URL` to `https://twiggy-genie-order-food-from-any-ai-6uoq.onrender.com` and include `twiggy-genie-order-food-from-any-ai-6uoq.onrender.com` in `TRUSTED_HOSTS` alongside `127.0.0.1` for loopback calls. An `Invalid host header` response means this backend host configuration must be corrected; changing the frontend URL alone cannot resolve it. Add your actual hosted frontend origin to `CORS_ORIGINS` once it exists.

## 8. Start the frontend and use the application

From `frontend`:

```powershell
npm.cmd run dev
```

Open **http://localhost:5173**. Port 5173 is strict: if occupied, stop the old dev server instead of silently using another port that is absent from the backend origin allowlist.

1. View the landing page at `/` and use Ask Genie or Log in.
2. Choose Sign up and enter a name, email and a password of 15–128 characters.
3. Set city Bengaluru, diet Vegetarian and delivery address `12 Test Street, Bengaluru`. Leave budget/allergies empty for the first order and save the profile.
4. Explore a restaurant, add an eligible dish, open Cart and click Review order.
5. Inspect the actual receipt and total. Confirm explicitly; an order above the configured threshold needs a separate exact-total acknowledgement.
6. Follow the saved simulated order under Orders. Use Genie for conversation, the microphone for editable voice transcription and Groups for shared ordering.

For detailed clicks, example requests, failure cases and expected results, follow [PROJECT_MANUAL_TESTING_GUIDE.md](PROJECT_MANUAL_TESTING_GUIDE.md). Both services must remain running. Ctrl+C stops a server.

## 9. Connect Codex with a personal MCP key

1. In the website open Profile → Connected assistants. Enter an assistant label, create a key and copy it privately. It is shown once.
2. Add the following server table to your user-level `~/.codex/config.toml`, preserving existing configuration and avoiding a duplicate `twiggy` table:

```toml
[mcp_servers.twiggy]
url = "http://localhost:8000/mcp"
bearer_token_env_var = "TWIGGY_MCP_TOKEN"
```

3. Set the Windows user environment variable without placing the key in the command history. Paste this block unchanged, then paste the key only at the hidden input prompt:

```powershell
$twiggySecret = Read-Host "Paste your Twiggy connection key" -AsSecureString
[Environment]::SetEnvironmentVariable(
    "TWIGGY_MCP_TOKEN",
    [System.Net.NetworkCredential]::new("", $twiggySecret).Password,
    "User"
)
Remove-Variable twiggySecret
```

4. Fully close/reopen Codex or VS Code and start a fresh session. Confirm `twiggy` is enabled in MCP settings. If the app still inherits an old environment, sign out/in to Windows before retrying.
5. Ask: “Use Twiggy to list its tools and find vegetarian food in Bengaluru. Do not place an order.” Expect eight user-scoped tools. Keep the local backend running.
6. To disconnect, revoke the key in the website and remove the server/environment entry when no longer needed. Never share a screenshot containing the secret. A cloud-hosted assistant cannot reach your laptop's localhost directly.

See the [Codex MCP documentation](https://learn.chatgpt.com/docs/extend/mcp) and `backend/README.md` for alternative clients and the stdio bridge. Phone approvals are an additional opt-in setting: the owner reviews external order requests in the web application. They do not require SMS or device registration.

## 10. Optional OAuth

Bearer setup is sufficient for the local workflow. For a client that requires OAuth, register its actual client ID and exact allowed callbacks in `OAUTH_CLIENTS`. Set `OAUTH_CONSENT_URL` to your frontend `/oauth/consent` URL on a configured frontend origin. Restart the backend and initiate the flow from that registered client. Do not create fake callback values or manually invent request IDs. Test both approval and rejection; deployment interoperability remains separate acceptance work.

## 11. Automated verification

From `frontend`:

```powershell
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

Build includes TypeScript checks. `npm.cmd run preview` serves a production build locally; Vite normally uses a different preview port, so configure its exact origin in the backend before testing sign-in there. Development port 5173 is the simplest initial workflow. Browser tests exist but are deferred to the user's manual review; no browser is required for the three commands above.

From `backend`, using development dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest -m "not integration"
```

### Real-database integration tests

Use a dedicated disposable **test** database with a user allowed to create indexes and write test collections. Never point these variables at production. In the same PowerShell that will run pytest, read the test URI privately:

```powershell
$testUriSecret = Read-Host "Test MongoDB URI" -AsSecureString
$env:TEST_MONGODB_URI = [System.Net.NetworkCredential]::new("", $testUriSecret).Password
$env:TEST_AUTH_MONGODB_URI = $env:TEST_MONGODB_URI
$env:TEST_MONGODB_DB = "twiggy_readiness_test"
$env:TEST_AUTH_MONGODB_DB = "twiggy_integration_test"
Remove-Variable testUriSecret
.\.venv\Scripts\python.exe -m pytest -m integration
```

Unset the four process variables afterward using `Remove-Item Env:TEST_MONGODB_URI`, and similarly for the other three names. Tests may seed the test catalog and exercise real REST/MCP transactions. Optional external-client acceptance depends on installed client binaries. If Windows denies pytest's default temp directory, specify a new unused `--basetemp` directory under the ignored project `.tmp/`; pytest manages that directory, so never point it at existing work you need to preserve.

### Model evaluation and MCP acceptance

From `backend`, with a running local API and intentional evaluation configuration:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_mcp --base-url http://localhost:8000 --out docs/eval/mcp-local.md
.\.venv\Scripts\python.exe -m scripts.eval --base-url http://localhost:8000 --run setup_check --ids all --provider gemini
```

These commands create temporary evaluation accounts and simulated orders. Model evaluations consume provider quota and are distinct from unit tests. Choose a new run name for fresh evidence; existing runs may resume saved cases. Keep original reports and failures. See `backend/docs/eval/README.md` for interpretation and prerequisites.

## 12. Optional deployment — perform only when ready

Local setup is complete before this stage. The backend and frontend deploy separately.

**Backend / Render:** use the repository Blueprint at `backend/render.yaml`, root directory `backend`. The supplied build installs backend requirements; the start command runs one Uvicorn worker. Configure production MongoDB, provider credentials, actual HTTPS API origin, trusted public/loopback hosts and explicit frontend CORS origins. Keep production secrets separate. Permit the actual hosting egress addresses in Atlas. Seed the intended production database from a trusted machine only after checking the target. Verify `/healthz` and `/readyz`. Detailed settings are in [backend/docs/SETUP.md](backend/docs/SETUP.md).

**Frontend / Vercel:** select project root `frontend`, use `npm run build` and output `dist`, and set `VITE_API_BASE_URL` to the deployed HTTPS backend origin before building. The repository's `frontend/vercel.json` supplies application-route rewrites and headers. See [Vercel's Vite guide](https://vercel.com/docs/frameworks/frontend/vite).

Once the frontend URL exists, add that exact HTTPS origin to backend CORS. Rebuild/restart as needed; test signup/login/refresh cookies, direct reloads of order routes, SSE updates, microphone permissions, all media and a real external MCP client. Keep hosted evaluation evidence separate. A successful local build is not proof of hosted acceptance. Check publication rights for supplied third-party media before release.

## 13. Troubleshooting

| Symptom | Check and action |
|---|---|
| `py -3.12` missing | Install Python 3.12/Windows launcher; reopen terminal |
| Activation blocked | Use `.venv/Scripts/python.exe` directly |
| Import/package error | Confirm the command uses the project environment; reinstall its locked requirements |
| `/readyz` is 503 | MongoDB URI, database user, IP access list, DNS/network and replica-set readiness |
| Transaction errors | Ensure MongoDB is a replica set/Atlas, not standalone |
| Host/origin rejected | Exact `TRUSTED_HOSTS`, CORS origin and MCP allowlists; do not use paths in host entries |
| Login works then disappears | Same hostname, explicit credential-supporting CORS, cookie acceptance and HTTPS/localhost context |
| Frontend cannot reach API | Backend running on 8000; correct frontend `.env`; restart Vite after changes |
| Port 5173/8000 occupied | Stop the older instance or deliberately update all matching URLs/allowlists |
| Model fails or 429 occurs | Key/model permissions, quota, account access and provider cooldown; retry later |
| Voice unavailable | Microphone permission, recording support, configured provider and HTTPS/localhost |
| Mustard warning | Expected: this allergen is not represented in the available menu ingredient data |
| Restaurant name/cuisine mismatch | Supplied dataset may contain these; menu cuisine is authoritative |
| Codex cannot see Twiggy | Fully restart host, confirm token environment inheritance, enabled server and local API connectivity |
| Direct hosted route is 404 | Frontend root/output directory and application rewrite configuration |
| New images/code not visible | Refresh frontend; rebuild/redeploy only if using a production build |

For architecture, read [ARCHITECTURE.md](ARCHITECTURE.md). For feature-by-feature acceptance, read [PROJECT_MANUAL_TESTING_GUIDE.md](PROJECT_MANUAL_TESTING_GUIDE.md). For every backend setting, use `backend/.env.example` as the authoritative field reference.
