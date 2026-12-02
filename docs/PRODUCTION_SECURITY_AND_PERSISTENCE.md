# Production hardening and persistence — required follow-up

The `safety` stage reduces known exposure **without implementing genuine production authentication**. It disables the spoofable legacy API endpoint families on `ENV=production` while keeping the JWT-cookie browser flows operating. Browser routes are still a classroom MVP and require security review before real users or personal information.

## Real email ownership verification

A production implementation must provide all of the following, in addition to a domain check:

1. Registration creates an **unverified** alumni account (always server-side `role=alumni`).
2. Verify domain using parsed mailbox domain and an explicit university-approved allowlist. Consider which domains the real university uses; the temporary allowlist here is only `uwi.edu` and `my.uwi.edu`.
3. Create a cryptographically random, single-use token; persist **a hash** of the token with user ID, expiry and used timestamp. Rate-limit sends and verification attempts.
4. Deliver an HTTPS confirmation link via a configured mail provider. Never display the token or email credentials publicly or in logs.
5. On callback, compare token hash in constant time, validate expiry, consume the token atomically, then set `email_verified=1`.
6. Require alumni verification for board access, publication, and notification audience selection at **every** server-side entry point (browser and API).
7. Test replay, wrong owner, expired token, malformed domain, attempts to register as admin, and unauthorized verification.

**The included admin eligibility queue is not this implementation.** It manually sets an eligibility flag for test identities only. It should not be treated as secure domain ownership verification.

## Managed persistent database

The current directly created Render service used ephemeral SQLite. `SQLModel.metadata.create_all` creates **new tables** on first boot, but is not a schema migration system for existing columns. This pack deliberately adds tables rather than modifying existing table columns.

Before using real data:

1. Select a managed PostgreSQL plan with persistent volumes/backups and a budget approved by the team. Existing account restrictions may prevent provisioning an extra free database.
2. Back up any relevant synthetic demo records if required (not secrets).
3. Configure `DATABASE_URI` in the Render environment to the managed database **without embedding credentials in Git**.
4. Review connection pool and TLS settings; verify driver configuration.
5. Use a migration tool like Alembic for future table/column changes, review migration SQL and rollback procedures.
6. Run test+staging startup; inspect schema, permissions, indexes and duplicate prevention constraints.
7. Verify data survives redeploy and restart and ensure backup restoration has been tested.
8. Restore the service from a known-good release if the rollout fails; do not silently discard student data.

## Additional requirements

- Replace the public demonstration passwords on the landing page with a private presenter credential sheet; the `polish` stage removes the public listing but cannot rotate already exposed demo secrets. Rotate external HTTP Basic gate secrets if exposed.
- Add login rate-limiting, secure cookie settings, access logs without sensitive data, audit trails, and user data retention/deletion policies.
- Implement a token-authenticated API or retire the inherited `X-User-Id` interface. Do not remove the production API guard until authenticated replacements and tests exist.
- Do not claim external campaign emails; this MVP has **in-app** Observer delivery.
