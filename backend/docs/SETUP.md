# Environment and deployment setup

## Local environment

Edit `backend/.env` locally. Never paste credentials into chat or commit them. `.env.example` contains comments and blank credential values; comment colour is controlled by the editor's dotenv/language theme. No ANSI colour codes belong in an environment file.

`JWT_SECRET` has been generated locally using Python's `secrets.token_urlsafe(64)`. Keep it private. `python -m scripts.generate_secret` fills only an empty value and never prints or replaces an existing one. Production uses a separate Render-generated secret. The account API issues access tokens, rotates refresh cookies, and creates separate scoped MCP or evaluation credentials.

## MongoDB Atlas: needed for Phase 0 readiness

1. Open [MongoDB Atlas](https://cloud.mongodb.com/), create or select a project and cluster.
2. Create a **database user**, separate from your Atlas login, with `readWrite` access limited to the `twiggy` database. Use a generated password.
3. Add your current development IP in Network Access. For deployment, allow the service's documented outbound IP ranges. Prefer scoped access over opening access to all addresses.
4. Choose **Connect > Drivers > Python** and copy the connection string into `MONGODB_URI`. Replace the database username/password placeholders; percent-encode reserved characters in credentials. Do not leave angle-bracket placeholders in the URI.
5. Set `MONGODB_DB=twiggy`. Restart the API, then request `/readyz`.

An API key for managing Atlas is not the database connection credential. Keep test and production database names/users separate. See [Atlas connection prerequisites](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/).

## Gemini: needed in Phase 6

Open [Google AI Studio API keys](https://aistudio.google.com/apikey), select the appropriate project, and create a key. Put it in `GEMINI_API_KEY`. See [Google's key setup guide](https://ai.google.dev/gemini-api/docs/api-key). Both Gemini IDs in the environment files are listed in the [free-tier pricing table](https://aistudio.google.com/docs/pricing). Check account access when enabling the adapter.

## Groq for fallback and voice

Open [Groq Console API Keys](https://console.groq.com/keys), create a key, and set `GROQ_API_KEY`. Follow the [Groq quickstart](https://console.groq.com/docs/quickstart). Both Groq IDs in the environment files are listed in the [free-plan limits](https://console.groq.com/docs/rate-limits). Check account access when enabling the adapters.

## URLs and allowlists

These are configuration values, not API keys:

- `PUBLIC_BASE_URL`: API origin, e.g. the actual HTTPS Render origin after deployment. No trailing slash or path.
- `TRUSTED_HOSTS`: JSON array containing actual API hostnames without a scheme or path.
- `CORS_ORIGINS`: JSON array containing frontend origins. Local development can use `["*"]`, which disables cross-origin cookies. Use explicit origins for cookie-based sessions. Production requires HTTPS origins.
- `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS`: explicit allowlists for the MCP transport. The public origin configured in `PUBLIC_BASE_URL` is included. Keep `127.0.0.1:*` in MCP hosts and `127.0.0.1` in `TRUSTED_HOSTS` when the local Genie server connects over loopback. Add browser client origins only when needed.

OAuth requires a registered client ID and exact callbacks in the JSON object `OAUTH_CLIENTS`. Set `OAUTH_CONSENT_URL` to the frontend's consent page on an explicit allowed origin. Leave both settings empty until that page is ready. The local bearer mode works independently. [Frontend consent contract](../README.md#phone-approval-and-optional-oauth)

## Render deployment

The user will perform deployment after the project is complete. These instructions and hosted checks are retained for that stage; connecting Render or deploying now is not required to continue local implementation.

The required repository must be public and created after brief unlock. Publish only after checking that `.env` and `.venv` are excluded. No repository or deployment is created merely by adding these files.

1. In Render create a Blueprint from the project repository, selecting `backend/render.yaml` as its Blueprint path. The service root is `backend`.
2. Supply `MONGODB_URI`, `GEMINI_API_KEY`, `GROQ_API_KEY` and the actual HTTPS `PUBLIC_BASE_URL`. Set `TRUSTED_HOSTS` to a JSON array including the public hostname and `127.0.0.1` for Genie’s MCP calls. The Blueprint generates a production JWT secret. Set `CORS_ORIGINS` to the exact HTTPS frontend origin for browser sessions.
3. Render installs the pinned runtime requirements and runs one Uvicorn worker using the application factory. The hosting `PORT` is read by the start command.
4. Add the required deployment egress addresses to Atlas's IP allowlist. Use the addresses under the service's **Connect** menu. [Render outbound IPs](https://render.com/docs/outbound-ip-addresses)
5. From a trusted development machine, point the local seed process at the dedicated production database using process environment overrides. Verify the target database and run `python -m scripts.seed` from `backend` in the virtual environment. This creates indexes and writes the supplied catalog. Check the reported counts of 120 restaurants and 3,000 dishes. Restore the development environment after seeding.
6. Verify both routes from `backend` after deployment. Supply your deployed origin without a trailing slash.

```powershell
$api = Read-Host 'Deployed API origin'
.\.venv\Scripts\python.exe -m scripts.check_health --base-url $api
.\.venv\Scripts\python.exe -m scripts.check_mcp --base-url $api --out docs/eval/mcp-live.md
.\.venv\Scripts\python.exe -m scripts.eval --base-url $api --run hosted --ids all --provider gemini
```

The health script exits nonzero if either endpoint fails. The hosted evaluation uses public chat evidence and the deployed model configuration. Keep the deployed eval endpoint enabled for judging. Save the hosted reports separately from local results. The free service can sleep after 15 minutes of inactivity, so allow for a cold start before the client checks. [Render free services](https://render.com/docs/free)

Record the live API, MCP and frontend URLs in the root README. Run the eight-tool discovery from a real client, verify sign-in and refresh from the frontend origin, then demonstrate the chat trace, cart, receipt, explicit approval, voice and group flows. Check the actual published Git history for secrets and verify the README numbers against the report in the public repository. [Render FastAPI deployment](https://render.com/docs/deploy-fastapi) · [Blueprint settings](https://render.com/docs/blueprint-spec) · [Python version selection](https://render.com/docs/python-version)
