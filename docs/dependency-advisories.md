# Dependency disposition — 7 October 2026

Scope: all installed core runtime, optional payment/email providers, tests/build/audit tools, and the full npm dependency tree. Scans use `pip-audit --local --format json` and `npm audit --audit-level=low --json`; evidence snapshots are under `docs/evidence/`. Scanner success means no currently reported advisory, not proof that every dependency is safe. The local application distribution is not on PyPI and is reported as unauditable; its source is covered by application/security tests and the audit findings instead.

The original audit reported 29 unique Python package/advisory pairs across 14 packages (51 entries with duplicate advisory descriptions) and 37 affected npm package reports. Those are package advisories, not 37 demonstrated remote exploits. Disposition followed actual imports, provider loading and deployment architecture:

| Component / original issue | Deployed reachability and decision | Current disposition |
|---|---|---|
| python-jose / ecdsa / pyasn1, including no-fix jose and ecdsa advisories | JWT verification is directly exposed to attacker-supplied sessions. The configured algorithm was RSA, making EC signing issues less direct, but the obsolete token stack was still unnecessary exposure. | Removed the complete jose/ecdsa/pyasn1 tree. PyJWT 2.15.1 + cryptography 50.0.2 retains fixed RS256 and explicit required claims; real-verifier security tests pass. |
| cryptography | Handles trusted JWKS RSA verification; runtime path. | Updated to 50.0.2, tested signed and forged sessions, key refresh and outage behavior. |
| Starlette / AnyIO | HTTP, WebSockets and asynchronous request handling are deployed. Some multipart/file-serving advisories target features not exposed by these routes, but keeping old vulnerable framework dependencies was unnecessary. | Updated FastAPI/Starlette together (0.142.2 / 1.7.0) and compatible AnyIO; HTTP and WebSocket regressions pass. |
| pydantic-settings / python-dotenv | Configuration loading at process startup; deployment environment files are operator controlled, not an HTTP upload surface. | Updated compatible versions, retained strict Clerk/money settings, tested startup and templates. |
| idna | URL/email/provider-client handling; several runtime consumers. | Updated transitive dependency through lock resolution. |
| Mako | Alembic template/build tooling; no application endpoint accepts template source. | Updated patched release; migration and packaging checks run. |
| Black / Click / Pygments / pytest | Developer, CLI and test tools; not exposed as application HTTP handlers. | Patched compatible tool versions; separated from runtime dependencies and scanned anyway. |
| Passlib / bcrypt incompatibility | Existing service/hash storage needs continued bcrypt verification; no public password-login route. | Removed Passlib, retained direct bcrypt 5.0.0 with golden compatibility vectors and explicit new-password byte limits. No hidden downgrade. |
| @clerk/react / @clerk/shared | Authentication frontend is shipped to users; do not waive auth SDK reports as development-only. | Compatible Clerk 6 updates; lock contains patched shared dependency versions. No current advisory. |
| react-router / react-router-dom | Browser navigation is deployed. Node SSR/server-handler findings do not map to this static SPA, but browser redirect parsing can be reachable. | Compatible Router 7.18.4 updates; frontend build/config checks pass. |
| Axios | No application imports; requests use fetch. | Removed rather than upgraded an unused runtime dependency. |
| shadcn CLI, proxy-addr, Express/Hono/MCP and related transitive tooling | CLI was installed as a runtime dependency despite no CLI invocation in build or app. These server handlers are not deployed by the SPA. Its CSS import was unused by rendered components. | Removed unused CLI/CSS import and transitive server tree; retained locally implemented components. |
| Radix wrappers, class-variance-authority, next-themes | No source imports. | Removed unused dependency entries. |
| Vite / PostCSS and build dependencies | Development server/build-time exposure, not the static production bundle. Local dev servers still process project/request input. | Vite 8.3.3 and PostCSS 8.5.29 with compatible plugins; build and lint verified. |
| setuptools CVE-2026-59890 / PYSEC-2026-3447 | Additional advisory found when expanding the scan to locked build tools: Unicode manifest exclusion bypass can leak unintended files into source archives, especially on macOS. Not a runtime web endpoint. | Targeted upgrade from 82.0.1 to fixed 83.0.0, rebuilt wheel/source archive. No broad force upgrade. |
| ESLint 9 support deprecation | Build/tooling maintenance issue, not an active advisory. | Upgraded ESLint and @eslint/js to 10 with compatible hooks/refresh peers; native JSX tracking removes the need for an extra React lint plugin. |

## Residual advisory policy

**No advisory exceptions are accepted in this baseline.** The dependency CI job fails on every advisory severity and on scanner failure; it scans development and optional providers as well as runtime. Do not suppress an ID silently. Any future temporary exception needs a committed record with package/version, advisory ID, deployed path analysis, compensating control, named responsible owner, rationale and expiration date, plus an explicit CI policy change reviewed alongside it. Current residual-advisory owner/rationale/expiry: not applicable because the exception list is empty.

Non-advisory maintenance item: Starlette's pinned httpx test transport emits a deprecation warning. Owner: backend maintainers. Review by 2026-11-06; migrate to its successor after verifying all HTTP/WebSocket fixtures. This warning does not affect production Uvicorn or justify changing successful tests without transport verification.

References: [PyJWT verification API](https://pyjwt.readthedocs.io/en/stable/api.html), [uv locking/sync](https://docs.astral.sh/uv/concepts/projects/sync/), [ESLint 10 migration and JSX tracking](https://eslint.org/docs/latest/use/migrate-to-10.0.0), and [PostgreSQL enum changes](https://www.postgresql.org/docs/18/sql-altertype.html). Exact resolved versions and hashes live in the committed lockfiles, not this prose table.

## Final hardening rerun on 8 October 2026

Unused Resend extra removed and uv.lock plus hashed requirements regenerated. Playwright 1.62.1 is a development-only browser regression dependency. Final local pip-audit and npm audit report zero known advisories; raw results are in docs/evidence/milestone-10-python-audit.json and milestone-10-npm-audit.json. No residual advisory exception is claimed or required. Remote CI execution is UNVERIFIED; rerun scans on the release commit. The Starlette/httpx deprecation warning is recorded separately from vulnerabilities and does not prevent the legacy tests from running.
