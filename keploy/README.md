# Keploy API recording and replay

Install the [Keploy CLI](https://keploy.io/docs/server/install/) and sign in with `keploy login`, or provide `KEPLOY_API_KEY` through the environment for CI. Run `bash keploy/record-replay.sh` from the repository.

The runner launches FastAPI under `keploy record`, drives five real health and authentication requests, checks that Keploy wrote a test set, and launches `keploy test` with a fresh disposable database. Set `KEPLOY_TEST_PORT` to override the default port 48182. The temporary directory holds the recording, logs, and replay output. The runner uses synthetic requests and disables external integrations.
