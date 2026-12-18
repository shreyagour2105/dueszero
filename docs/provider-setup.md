# DuesZero provider setup

FastAPI reads `backend/.env` when it starts. Process environment variables take precedence. Edit the local file, then restart FastAPI. The repository's [configuration example](../.env.example) contains empty credentials and indicates which settings belong to other services or test commands.

## Recovery supervisor

| `RECOVERY_MODEL_PROVIDER` | Required settings | Endpoint |
| --- | --- | --- |
| `gemini` | `GEMINI_API_KEY`, `LANGGRAPH_MODEL` | Fixed at `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`. |
| `openai` | `OPENAI_API_KEY` or `RECOVERY_MODEL_API_KEY`, plus `LANGGRAPH_MODEL` | Defaults to `https://api.openai.com/v1/chat/completions`. `RECOVERY_MODEL_BASE_URL` overrides the base. |
| `openai-compatible` | `RECOVERY_MODEL_BASE_URL`, `RECOVERY_MODEL_API_KEY`, `LANGGRAPH_MODEL` | DuesZero appends `/chat/completions` to the base URL. Select a model and endpoint that support function tools. |
| `auto` (default) | Explicit `LANGGRAPH_MODEL` and configured provider credentials | Chooses compatible endpoint/key, Gemini, or OpenAI in that order; rules when unconfigured. |
| `deterministic` | No provider credentials | Local deterministic LangGraph execution. |

Set `RECOVERY_MODEL_REQUIRED=true` when you want recovery to return HTTP 503 on missing configuration or a failed model tool call. With it unset or false, missing credentials or a provider failure result in labelled deterministic fallback. A successful configured run returns `mode: llm_supervised`, and the supervisor writes the validated tool name to case activity. Recovery decisions and tool execution run in DuesZero.

### Gemini

Create a key in [Google AI Studio](https://aistudio.google.com/apikey). In `backend/.env`, set:

```dotenv
RECOVERY_MODEL_PROVIDER=gemini
LANGGRAPH_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=<your Google AI Studio key>
RECOVERY_MODEL_REQUIRED=true
```

Gemini uses Google's [OpenAI-compatible endpoint](https://aistudio.google.com/docs/openai). The Gemini key is sent only to the fixed Google endpoint for this provider.

From the repository root, verify live tool calling:

```bash
cd backend
DZ_LIVE=1 DZ_REQUIRE_LIVE_MODEL=1 RECOVERY_MODEL_PROVIDER=gemini \
  .venv/bin/python -m pytest -q tests/test_live_integrations.py -k model_returns_structured_tool_call
```

The test uses a synthetic invoice, fixture buyer evidence, and a disposable SQLite database. The live model must select investigation and refresh an existing plan using the resulting verification evidence. The test also submits a live model-selected reminder to the deterministic policy gate and checks that the owner's settings block it. Missing configuration or a deterministic fallback fails the test.

## Olostep

Create an API key in the [Olostep account dashboard](https://www.olostep.com/dashboard). Set `OLOSTEP_API_KEY` in `backend/.env`. The default `OLOSTEP_BASE_URL` is `https://api.olostep.com`. Restart FastAPI, then run from `backend/`:

```bash
DZ_LIVE=1 .venv/bin/python -m pytest -q -rs tests/test_live_integrations.py -k olostep
```

The test requests public markdown from IANA's Example Domains documentation. [Olostep Scrape API](https://docs.olostep.com/features/scrapes)

## n8n

### n8n Cloud

The [Cloud workflow](../automation/n8n/dueszero-recovery-cloud.ts) handles recovery reminders, buyer disputes, owner approval requests, and owner approval decisions. Each route forwards the signed envelope to DuesZero's receipt endpoint over HTTPS and returns its correlated acknowledgment. DuesZero validates HMAC-SHA256, applies a five-minute clock window, and atomically deduplicates receipts in SQLite. An identical retry gets the original acknowledgment. A different packet with the same event ID is rejected.

1. Deploy the DuesZero backend to an HTTPS origin reachable by n8n and provision the same `N8N_WEBHOOK_SECRET` used by the sender through its runtime secret settings.
2. Set `DUESZERO_BACKEND_ORIGIN` to that origin in n8n Variables, or set the four HTTP Request node URLs directly to the receipt routes at that origin if Variables are unavailable. The origin is public configuration. The HMAC key stays in DuesZero.
3. Publish the Cloud workflow and set `N8N_BASE_URL` to the n8n origin on the sending backend. Keep the built-in DuesZero scheduler for scheduled recovery reviews.

For Cloud or self-hosted deployments, run the smoke test below against a test workflow. It sends a synthetic signed event to each route and checks each acknowledgment's event ID. Check the matching n8n execution records. The dashboard reports a workspace as verified once a DuesZero automation run records a matching acknowledgment.

```bash
cd backend
DZ_LIVE=1 DZ_LIVE_N8N=1 .venv/bin/python -m pytest -q -rs tests/test_live_integrations.py -k n8n
```

### Self-hosted n8n

1. On a trusted self-hosted n8n instance, import and publish [the recovery webhook workflow](../automation/n8n/dueszero-recovery-webhook.json).
2. Generate a signing secret with `openssl rand -hex 32`. Set the same value as `N8N_WEBHOOK_SECRET` in DuesZero and n8n.
3. In DuesZero, set `N8N_BASE_URL` to the n8n origin, such as `https://n8n.example.com`. DuesZero constructs the production `/webhook/dueszero-…` paths.
4. Configure n8n's JavaScript runner to allow `crypto` via `NODE_FUNCTION_ALLOW_BUILTIN=crypto` and permit the validator to read `N8N_WEBHOOK_SECRET` via `$env`. The supplied workflow requires `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` where n8n enforces environment access. Scope these permissions to a trusted instance and its runner. With an external runner, use its documented environment overrides and allowlist. Restart both services after configuring them. [n8n task runner configuration](https://docs.n8n.io/hosting/configuration/task-runners/) · [n8n security environment variables](https://docs.n8n.io/hosting/configuration/environment-variables/security/)

The self-hosted template validates signatures and timestamps in the Code node. Use the Cloud workflow's DuesZero receipt path if you also need atomic deduplication.

## Keploy

Install the [Keploy CLI](https://keploy.io/docs/server/installation/), check `keploy --version`, then authenticate with `keploy login`. For CI use `KEPLOY_API_KEY` as a runner secret. The shell running Keploy needs the variable if using API-key authentication.

From the repository root:

```bash
bash keploy/record-replay.sh
```

The runner drives API traffic into Keploy and uses separate temporary databases for recording and replay. `KEPLOY_TEST_PORT` defaults to 48182. [Keploy record and replay](https://keploy.io/docs/server/install/)


## Real reminder email (Resend)

Set `RESEND_API_KEY` and `RESEND_FROM_EMAIL` in backend secrets (the sender must be verified by Resend). In Settings, an owner explicitly enables real emails; they are disabled by default. Use an independently verified buyer email supplied by the owner when creating an invoice. Imported document emails are only suggestions. No synthetic demo can send mail, even in live AI mode.

A policy-approved message is committed before sending; dispatch rechecks the current case, recipient, settings, and reminder cap. The request uses a stable message-specific idempotency key. Provider acceptance, failure, and uncertain outcomes are recorded separately. Acceptance does not establish inbox delivery. Do not retry an uncertain send without checking the provider. The system never automatically replays an interrupted dispatch.

## Settlement accounting and historical repair

A fulfilled discount posts a separate non-cash waiver only when the agreed payment total has been received. Partial installments keep the case open, and payments exceeding the agreed remaining amount are rejected. Older accepted settlements display an owner-only reconciliation action in the case workspace. It uses the persisted approval/evaluation and confirmed payment records; ambiguous histories are rejected without changing records. Existing historical PDFs remain immutable; generate a new report after reconciliation.
