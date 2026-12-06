# Turso persistence experiment

DuesZero defaults to Python's built-in SQLite driver. Set `DATABASE_BACKEND=turso` explicitly to use the optional libSQL driver. This adapter targets Turso Cloud databases created with the **libSQL** engine. It opens a direct network connection and does not use a local replica, so Render's temporary filesystem is outside the database write path.

## Compatibility test

Prefer a disposable libSQL database for hosted verification. The suite creates uniquely named tables for each run and removes only those tables at teardown, so it can also use an existing database with schema-write permission. Set `DZ_TEST_TURSO_URL` and a database-scoped read/write `DZ_TEST_TURSO_TOKEN` through the test shell's secret configuration. Production environment variables alone do not select the test database.

```sh
cd backend
.venv/bin/python -m pip install -r requirements-turso.txt
.venv/bin/python -m pytest -q -m storage_compat --turso-storage
```

For a local network test, start the official `sqld` server against a temporary directory, bound to loopback. Use its HTTP origin as `DZ_TEST_TURSO_URL` and leave the test token unset if the local server runs without authentication. Hosted verification also needs the actual Turso TLS endpoint and token. [Turso Python quickstart](https://docs.turso.tech/sdk/python/quickstart) · [libSQL server releases](https://github.com/tursodatabase/libsql/releases)

The suite checks commits and visibility across two connections, nested savepoints, rollback including all 161 evaluations, concurrent payment requests, workspace isolation, recovery checkpoint resume after reconnect, financial reconciliation, signed receipt deduplication, and approval replay protection. Repeat it against hosted Turso before deploying. Verify a freshly started process can read data written by the previous process. The existing local SQLite database requires a separate, explicitly reviewed migration if its records are needed on the hosted service.

## Render Free

Use the [Render Free Blueprint](../render.yaml) from `main` to manage both services. When syncing an existing Blueprint, confirm that it updates `dueszero-api` in place and creates only `dueszero-frontend`. If the backend was created manually, create just the frontend from the dashboard using the settings below. Keep existing backend secrets and Turso settings. With no payment method, Render suspends free services or disables new builds when the applicable allowance is exhausted.

| Setting | Value |
| --- | --- |
| Root directory | `backend` |
| Build command | `pip install -r requirements.txt -r requirements-turso.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1` |
| Health check path | `/health` |
| Database | `DATABASE_BACKEND=turso`, `TURSO_DATABASE_URL`, and `TURSO_AUTH_TOKEN` |
| Production authentication | `ENVIRONMENT=production` and a strong, persistent `SECRET_KEY` |
| Integrations | Supply Gemini, Crustdata, and n8n settings through Render's environment settings. |
| CORS | Add the exact Render frontend HTTPS origin to the backend service's `CORS_ORIGINS` and redeploy. |

| Frontend setting | Value |
| --- | --- |
| Name, runtime, plan | `dueszero-frontend`, Node, Free |
| Root directory | `frontend` |
| Build command | `npm ci --include=dev && npm run build` |
| Start command | `npm run start -- --hostname 0.0.0.0 --port "$PORT"` |
| Health check path | `/` |
| Build environment | `NODE_VERSION=22`, `SKIP_INSTALL_DEPS=true`, `NEXT_PUBLIC_API_URL=https://dueszero-api.onrender.com` |

The Blueprint gets the API origin from the backend service's Render URL. For a manually created frontend, set that value before building because Next.js embeds it in the browser bundle. Run `python3 scripts/check-production.py FRONTEND_HTTPS_ORIGIN API_HTTPS_ORIGIN` from the repository root. With synthetic accounts, verify authentication, tenant isolation, receipt handling, and persistence across a backend restart. Publish the n8n workflow after confirming the Render endpoint accepts a correctly signed receipt.

Render Free spins down after 15 minutes without inbound traffic, and waking can take about a minute. The in-process scheduler runs only while the backend process is awake. It cannot guarantee a review cadence or wake the service. Cold starts can also outlast the n8n callback timeout, so webhook delivery must be tested on both warm and sleeping instances before relying on it. Render Free also applies workspace instance-hour, build, and outbound traffic limits. [Render Free limits](https://render.com/docs/free)
