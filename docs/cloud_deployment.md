# Ma’wa — historical snapshot hosting

This deployment serves the compiled React UI and the existing read-only API on one origin. Kafka, Spark, and the local MongoDB remain local. It is not a live streaming deployment. Preserve the frozen snapshot; verify rights to host and publish source-derived results before exposing the service.

## Verify locally

From the repository root, build both packages with their lockfiles. The existing local dev commands remain unchanged. To test Atlas, use the dedicated read-only `maawa_backend` database user, not the temporary import administrator. Supply an Atlas `mongodb+srv://` connection string with the password URL-encoded and `authSource=admin`. Never commit it. In Git Bash, read it with `read -rs -p "Atlas URI: " MONGO_URI; echo`, then `export MONGO_URI`. Run `npm run check:db --prefix backend`. Expect 16 collections and 6579 documents. Stop on errors. Run `SERVE_FRONTEND=true API_HOST=127.0.0.1 API_PORT=3001 node backend/dist/server.js` from the repo root; verify `/`, `/api/health`, `/api/overview`, `/geography/west-bank.json` and all 19 API and 17 browser tests. Use a separate terminal for the tests. Close the server and unset MONGO_URI after testing.

## Deploy

Render Blueprint: deploy the committed and reviewed main branch, choose the free web service in Frankfurt (confirm region/plan before applying), and set MONGO_URI in the Render dashboard. Do not paste secrets into chats or Git. The process uses Render's PORT and listens on 0.0.0.0. The same origin serves both frontend and API, including geographic assets. The Node version is pinned to the current Render 24.x default as documented on 2026-12-08. The default CORS origin is the Render external URL when present. Verify actual outbound CIDRs from the service's Connect / Outbound tab and add only those ranges to Atlas Network Access. Initial health checks may fail until these ranges are allowed. Never open Atlas to all IPs to troubleshoot. Once the read-only account works, revoke the temporary import user if no longer needed.

Verify the deployment health and all regression tests against the actual HTTPS service URL before sharing. Free service cold starts and quotas can affect responsiveness. This service exposes analytical results publicly; confirm publication rights first, or protect the demo with access control before deploying. No raw datasets, archives, .env files or passwords should be included in Git.
