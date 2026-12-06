# DuesZero

DuesZero is an accounts receivable and recovery workspace for Indian MSMEs. It imports invoices, reconciles payments, investigates buyers, prepares recovery plans, enforces dispute holds, routes settlements to owners, and produces PDF evidence packages.

![DuesZero overview with synthetic receivables and agent activity](docs/screenshots/dashboard.png)

![DuesZero recovery case for a synthetic invoice](docs/screenshots/case.png)

## Architecture

```mermaid
flowchart LR
    Browser[Next.js workspace] -->|Bearer token| API[FastAPI]
    API --> DB[(SQLite on persistent disk)]
    API --> Graph[LangGraph recovery]
    Scheduler[Opt-in scheduler] --> Graph
    Graph -->|Structured tool selection| Model[Configured model endpoint]
    Graph --> Gateway[Deterministic policy gateway]
    Gateway --> Agents[Six domain agents]
    Agents --> DB
    Agents --> Sponsors[Crustdata and Olostep]
    Agents --> Webhook[Signed n8n events]
```

The six domain agents provide reconciliation, investigation, planning, communication, negotiation, and compliance. With a model configured, the supervisor chooses among case-scoped tools and reconsiders after each tool result. SQLite records completed steps, outcomes, and run status. An interrupted run can resume from its last saved step. Recovery plans and their history remain inspectable in the case workspace.

The model receives structured status, timing, and evidence outcomes. Payment recording, balance changes, and approval decisions stay in authenticated application code. Reminder execution is policy checked and simulated. With no model configured, the UI labels the deterministic LangGraph path. An incomplete model configuration or a failed model request is labelled as deterministic fallback.

## Run locally

Reuse `backend/.venv` and `frontend/node_modules` when available. On a fresh checkout, run `bash setup.sh`.

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend
npm run dev
```

Visit `http://localhost:3000` and create a workspace. Open **Autonomous demo** for the synthetic 11-step walkthrough, or create an invoice and select **Run recovery** in its case. In **Settings**, owners can enable scheduled reviews for overdue invoices. From **Communications**, propose installment terms for approval.

FastAPI reads `backend/.env`. See [the complete configuration example](.env.example). Process variables take precedence. The browser only needs `NEXT_PUBLIC_API_URL`, which defaults to `http://localhost:8000` in local builds.

### Model and sponsor configuration

| Feature | Backend configuration | Verification |
| --- | --- | --- |
| Model supervisor | Select Gemini, OpenAI, an OpenAI-compatible endpoint, or deterministic mode. See [provider setup](docs/provider-setup.md) for the exact variables and strict live test. | Structured HTTP contract, replanning, checkpoint resume, denied tools, and fallback exercised with simulated provider responses. |
| Crustdata | `CRUSTDATA_API_KEY` | Live company-enrichment lookup passed. Company watches are simulated. |
| Olostep | `OLOSTEP_API_KEY` | Live scrape returned the expected content from IANA's public Example Domains documentation. |
| Gemini | `GEMINI_API_KEY`, `RECOVERY_MODEL_PROVIDER=gemini` | Live Gemini 3.5 Flash Lite selected structured tools and replanned after synthetic buyer verification. The policy gate blocked an unauthorized reminder. |
| Turso Cloud | `DATABASE_BACKEND=turso`, `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | The hosted libSQL engine passed all 11 storage compatibility tests against isolated test tables. |
| n8n | `N8N_BASE_URL` and `N8N_WEBHOOK_SECRET` | Four live synthetic events received matching acknowledgments through a temporary HTTPS tunnel. Invalid signatures, expiry, and replay behavior passed. The [Cloud workflow](https://shreyagour.app.n8n.cloud/workflow/NRgjGTCIewY85xPn) now targets Render. Publication is pending successful signed receipt verification on Render. |
| Keploy | Keploy CLI and authenticated Keploy account | The [record/replay runner](keploy/README.md) drives five real HTTP requests into the recorder. Capture and replay require the CLI and account. |

See [provider setup](docs/provider-setup.md) for Cloud and self-hosted n8n. DuesZero records delivery only after n8n acknowledges the matching signed event ID.

## Deployment

The [Turso persistence experiment](docs/turso-persistence.md) documents the optional storage adapter, compatibility tests, and the deployment procedure for Render Free after hosted compatibility passes.

The live frontend is [dueszero-frontend.onrender.com](https://dueszero-frontend.onrender.com) (HTTP 200) and the live backend is [dueszero-api.onrender.com](https://dueszero-api.onrender.com) (`/health` and `/docs` return HTTP 200). Both run on Render Free.

To finish syncing the Render `dueszero-api` service and n8n Cloud workflow:

1. In Render Dashboard for `dueszero-api`, set `CORS_ORIGINS` to include `https://dueszero-frontend.onrender.com`, set `N8N_WEBHOOK_SECRET` to match `backend/.env`, and redeploy `dueszero-api` from `main` (which includes the `demo.run` Turso batching + Olostep shortener/timeout fix).
2. Run `python3 scripts/check-production.py https://dueszero-frontend.onrender.com https://dueszero-api.onrender.com` to verify CORS and bearer authentication.
3. Verify the signed Render receipt endpoint returns HTTP 200, then publish the [Cloud workflow](https://shreyagour.app.n8n.cloud/workflow/NRgjGTCIewY85xPn) and run the [four signed webhook checks](docs/provider-setup.md#n8n).
4. Run the recovery demo through `https://dueszero-frontend.onrender.com` and verify persistence across a `dueszero-api` restart. [Render Blueprints](https://render.com/docs/infrastructure-as-code) · [Render Free limits](https://render.com/docs/free)

SQLite in WAL mode remains the local default. The Free deployment stores reports and recovery checkpoints in Turso across Render restarts. Render's in-process scheduler pauses when the service sleeps. See the [Turso deployment notes](docs/turso-persistence.md) for cold-start limits and verification steps.

After provisioning both hosts, run `python3 scripts/check-production.py FRONTEND_HTTPS_ORIGIN API_HTTPS_ORIGIN` to verify public connectivity, authentication, and CORS. Confirm the same synthetic invoice and report remain available across a backend restart. Hosted verification requires deployed URLs.

## Verification

```bash
cd backend
.venv/bin/python -m pytest -q
DZ_LIVE=1 .venv/bin/python -m pytest -q -rs tests/test_live_integrations.py
```

```bash
cd frontend
npm run lint
npm run build
npx --no-install tsc --noEmit
```

Run the [browser smoke test](scripts/browser-smoke.cjs) against local frontend and backend servers with a disposable database. Install Playwright and Chromium in a test environment. Set `PLAYWRIGHT_MODULE` if Playwright is outside the repository, `FRONTEND_ORIGIN` if using a nondefault port, and `SCREENSHOT_DIR` to capture screenshots. Run `node --test automation/n8n/tests/*.test.cjs` to exercise the n8n validator code.

The backend suite passed 51 tests with four opt-in live cases skipped in the standard run. Separate live runs passed Turso Cloud, Olostep, Crustdata, and Gemini. All 161 executable evaluations passed, covering financial arithmetic, extraction, policy, injection resistance, tool execution, planning, and replanning. The original 11-step demonstration remains covered by the backend suite.

The production build, ESLint, and TypeScript checks passed. Playwright passed the recovery flow and 19 routes at desktop and mobile widths, including approval and PDF download. Local production-mode checks passed HTTPS-origin CORS configuration and bearer authentication, and the persistence suite reopened the SQLite database successfully.
