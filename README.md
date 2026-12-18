# DuesZero

DuesZero is an accounts receivable and recovery workspace for Indian MSMEs. It imports invoices, reconciles payments, investigates buyers, prepares recovery plans, enforces dispute holds, routes settlements to owners, and produces PDF evidence packages.

![DuesZero overview with synthetic receivables and agent activity](docs/screenshots/dashboard.png)

![DuesZero recovery case for a synthetic invoice](docs/screenshots/case.png)

## Architecture

```mermaid
flowchart LR
    Browser[Next.js workspace] -->|Bearer token| API[FastAPI]
    API --> DB[(Local SQLite or hosted Turso)]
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

Case recovery and the demo return HTTP 202 and a job ID. The browser saves the ID per workspace and resumes polling `GET /api/v1/recovery/jobs/{id}` after a refresh. Temporary status errors use bounded exponential backoff. Reconnect checks the same job. The Render blueprint uses one queue worker. Interrupted case reviews can resume from checkpoints up to three total attempts. Interrupted demos retain committed synthetic records and stop without replaying payments or webhooks. The default **Deterministic synthetic demo** skips the model, Crustdata, Olostep, n8n, and real email. Select **Live AI + providers** to run the actual model supervisor plus configured buyer providers. It records validated model decisions and flags the run unverified if the AI is unavailable or executes no tools. Demo outreach always remains synthetic.

Crustdata and Olostep can run together when the buyer domain is already known. Without a domain, Olostep waits for the verified website from Crustdata. The asynchronous provider calls have total budgets of up to 12 seconds each for Crustdata and Olostep and 15 seconds per Gemini tool decision, with at most one retry for transient errors. Missing or failed evidence stays labelled in case activity. Model errors use the existing labelled deterministic fallback unless strict model mode is enabled.

The supervisor receives structured status, timing, and evidence outcomes. Configured extraction and classification calls receive bounded, secret-redacted document/reply text as untrusted data, with schema validation and rules fallback. Financial terms remain subject to deterministic policy and confirmation. Payment recording, balance changes, and approval decisions stay in authenticated application code. Reminder execution is policy checked. Real Resend delivery is explicitly opt-in per owner/workspace; demo outreach is always simulated. A provider acceptance ID is not proof of inbox delivery. With no model configured, the UI labels the deterministic LangGraph path. An incomplete model configuration or a failed model request is labelled as deterministic fallback.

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

The Render Free blueprint configures [the frontend](https://dueszero-frontend.onrender.com) and [the API](https://dueszero-api.onrender.com). Local development defaults to SQLite in WAL mode. The blueprint selects Turso for hosted storage because Render Free does not provide a persistent disk. The in-process scheduler pauses when the backend sleeps. [Render Free limits](https://render.com/docs/free)

New evidence reports store the PDF in a database BLOB with a 1 MiB per-PDF limit. Downloads check SHA-256 before returning bytes. Legacy reports use their original file if available and intact. Generate a new report when a legacy file has disappeared.

### Connectivity and startup

Render health checks use `/health` for process liveness. `/ready` reports whether storage has initialized. During a cold start, API requests that need storage return HTTP 503 with a retry hint and the usual CORS headers. Turso initialization runs outside the HTTP loop. Native libSQL operations run in a separate process with an eight-second default deadline per operation (`TURSO_OPERATION_TIMEOUT`), so stalled network I/O cannot hold the API's Python interpreter lock. Startup schema statements are batched. A database deadline does not replay a write.

The browser bounds individual requests, retries temporary failures on reads once, and shows authentication, availability and server errors separately. A gateway response without CORS headers may still appear to the browser as a network error. Render Free can take time to start a sleeping service before the API can respond at all.

### Submission release verification for `b90f34c`

Render's authenticated integrations endpoint reported the matching code revision and `turso` storage. An authenticated read succeeded, but subsequent authenticated production probes timed out or returned HTTP 502. Hosted recovery completion, new PDF retrieval, and successful Gemini, Crustdata and Olostep calls remain unverified. The hosted receipt rejected an invalid HMAC with HTTP 401. The production n8n webhook was still unregistered, and publication is pending full hosted signature and replay validation.

The synthetic local demo completed 11/11 checks over the libSQL adapter in 1.23 seconds, including queue polling. A fresh backend process using the same disposable libSQL database retrieved the invoice, the byte-identical PDF and the four signed receipts. Use the local demo when the hosted service is unreliable.

### Production baseline for `d6f3c0d` (6 December 2026)

GitHub `main` resolved to `d6f3c0d` and its verification check succeeded. The API health response exposes the app version. Confirming Render's deployed Git SHA, plan and database configuration requires the Render dashboard.

| Check | Observed result |
| --- | --- |
| HTTPS, bearer authentication and CORS | Frontend and backend health returned HTTP 200 on retry after an initial backend HTTP 502 with `x-render-routing: no-deploy`. The allowed frontend origin received the expected CORS headers for an unauthenticated HTTP 401 and an authorization preflight. An unrelated origin received HTTP 400 on preflight without an allow-origin header. |
| Recovery demo and autonomous review | The synthetic demo with a public buyer domain returned HTTP 502 after 46.6 seconds of observed request time. A demo without a buyer domain exceeded the 55-second client read timeout but later produced a retrievable invoice and a PDF with a matching SHA-256. The first recorded case event to report creation took 82 seconds on the server timeline. Full client-visible completion remains unverified. A separate autonomous review exceeded the 100-second client read timeout. |
| Gemini, Crustdata, Olostep and Turso | Hosted signup and a synthetic invoice write returned HTTP 201. An authenticated integration request showed the recovery supervisor, Crustdata and Olostep as configured. The demo recorded errors from Crustdata and Olostep. Gemini tool execution and the deployed database engine remain unverified. The provider table above records earlier independent live checks. |
| n8n Cloud | The production receipt rejected both an unsigned request and an invalid HMAC with HTTP 401. n8n reported the test webhook as unregistered (HTTP 404). The workflow was kept unpublished pending valid signature, invalid signature, expiry, identical replay and conflicting replay checks against the hosted receiver. |
| Production browser suite | Playwright reached signup, invoice creation and the invoice case. The suite timed out waiting for the expected simulated reminder after **Run recovery**. A follow-up run timed out waiting for the created invoice link. A separate production sweep passed initial render and horizontal overflow checks on 18 routes at desktop and mobile widths. That sweep did not wait for every data request. |
| Persistence across restart | A local API process restart retained the synthetic invoice, its byte-identical evidence PDF and all four signed receipts in SQLite. The production invoice and PDF hash were captured as a baseline. A controlled Render restart and post-restart check remain pending. This baseline release stored PDF files on the backend filesystem. |

After confirming the Render deployment, rerun `python3 scripts/check-production.py https://dueszero-frontend.onrender.com https://dueszero-api.onrender.com`. Time **Autonomous demo** in a synthetic workspace, confirm the configured providers report successful calls, and compare the same invoice and evidence PDF before and after a controlled backend restart. Validate the hosted receiver before publishing the existing n8n workflow. After publishing, exercise all four events and check their correlated acknowledgments. [Provider setup](docs/provider-setup.md#n8n)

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

The submission regression suite passed all 51 original backend checks and seven additional cases, with four opt-in live cases skipped. All 161 executable evaluations passed. The 13 storage compatibility cases passed against a disposable libSQL server over HTTP, including queued recovery and PDF retrieval after reopening the connection. The browser smoke suite exercises both queued workflows, policy holds, approvals, PDF downloads and 19 routes. Four n8n validator fixtures passed. A separate local HTTP check exercised all four receipt routes and verified valid and invalid signatures, expiry, identical replay, and conflicting replay.

[Promptfoo](https://www.promptfoo.dev/) 0.127.0 ran four synthetic document cases through DuesZero's actual scanner with four passes. With Python from the backend environment on `PATH`, run:

```bash
PROMPTFOO_DISABLE_TELEMETRY=1 promptfoo eval -c promptfoo/promptfooconfig.yaml --no-cache --no-share
```

Keploy 3.8.2 OSS installed successfully. The existing record/replay runner attempted capture, but the native recorder requires a privileged agent and could not start it in the cloud task environment. It recorded no tests, so replay remains pending. Keploy OSS does not capture native macOS applications and the Linux environment lacked the privileges to start its agent.

The local production build, ESLint, and TypeScript checks passed. Against the local production-mode frontend, Playwright passed the recovery flow and 19 routes at desktop and mobile widths, including approval and PDF download. Local production-mode checks passed HTTPS-origin CORS configuration and bearer authentication, and the persistence suite reopened the SQLite database successfully.

## Public submission audit

Gitleaks found no credential matches across the full reachable Git history before submission. The historical screenshots use synthetic example-domain accounts. Git author metadata includes a personal email address, so review that metadata before changing repository visibility. The repository is private.
