# Security policy

Bloodjango 0.3 is a preview for isolated evaluation. The compiled Blood toolchain is pre-alpha. There has been no independent security audit or production certification. Use synthetic data. Report suspected problems privately through the [contact page](https://www.bakrmostafa.com/#contact) with the version, platform and a minimal description. Omit credentials, business records, logs containing sensitive values and login screenshots.

## Authentication and secrets

- A trusted operator provisions the account and password. Protect the interval before first sign-in. Whoever first proves knowledge of the password can enroll an authenticator.
- Argon2id verifies passwords. QR codes are generated locally. A five-minute challenge requires a valid TOTP before creating a session. Five unsuccessful challenge attempts invalidate the challenge. A used TOTP time step cannot be replayed.
- Recovery requires the password and a 128-bit random recovery key. Only its digest persists. Completing replacement invalidates the old key, authenticator and sessions. Save the replacement key offline. Rotate it with a fresh code from the signed-in interface.
- TOTP seeds and provider keys are encrypted with Fernet. Protect the external master key independently of database backups. In local SQLite mode the default key sits alongside the database, so a copy of the whole directory exposes both. Losing the key prevents recovery. Keep pre-upgrade backups private because they can contain plaintext seeds.
- A private operating-system account, database access, trusted proxy and host code are part of the security boundary. Restrict the planner, stdio and MCP pipes to trusted processes. Keep the loopback server private. Expose only an HTTPS proxy in deployment mode. Use separate databases and master keys for separate trust domains.

## Data and AI

All apps in one database share accounts and roles. Hidden columns remain readable. Related records, audit history, job results and backups can contain sensitive data. Studio exports include labels, text, rules and public media URLs. Inspect them before sharing. Browsers fetch approved media directly from the selected hosts.

Only administrators can configure providers or request proposals. OpenAI receives a prompt, field names, types and visible column names after confirmation. Never type secrets into prompts. Provider costs and data handling depend on your account. The host validates structured proposals. A schema change requires separate approval and is permanent. Treat model output, imported designs and MCP results as untrusted.

Use an upstream rate limiter and monitoring. Built-in process-level throttling can affect other users during bursts. Test restore, account recovery and key custody before any live rollout. See [the deployment checklist](docs/production.md).
