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

The live backend is [dueszero-api.onrender.com](https://dueszero-api.onrender.com). Its [health endpoint](https://dueszero-api.onrender.com/health) and [API documentation](https://dueszero-api.onrender.com/docs) return HTTP 200. The Render frontend URL is pending provisioning.

1. If the live backend is already Blueprint-managed, open that existing Blueprint and review its sync plan. Apply it only if it reuses `dueszero-api` and creates just the Free `dueszero-frontend` service. The [Blueprint](render.yaml) references the existing service name so its environment and Turso connection can be reused.
2. For a dashboard-managed backend, keep that service and create only the frontend via **Render Dashboard → New → Web Service**. Select the private repository and `main`, choose Node and Free, and use the frontend build and start settings in the [Render runbook](docs/turso-persistence.md#render-free). Set frontend `NEXT_PUBLIC_API_URL` to the existing backend HTTPS origin before its build.
3. Add the actual frontend HTTPS origin to `CORS_ORIGINS` on the existing backend service and redeploy it. Keep Turso, the authentication signing key, and existing integration settings in place. Set Render's `N8N_WEBHOOK_SECRET` to the same value as the signed smoke-test sender in `backend/.env`.
4. Verify the signed Render receipt, publish the Cloud workflow, and run the [four signed webhook checks](docs/provider-setup.md#n8n). Check the matching n8n executions. [Render Blueprints](https://render.com/docs/infrastructure-as-code) · [Render Free limits](https://render.com/docs/free)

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
