# Security policy

Bloodjango 0.2 is a local development alpha. Do not expose its HTTP port publicly or use live business data. The native core uses pre-alpha Blood. Password verification uses argon2-cffi. Authenticator codes use PyOTP. Neither relies on Blood's experimental cryptographic libraries.

Use a private OS account, terminal and encrypted disk. The database contains password hashes, authenticator seeds, sessions and audit history. TOTP seeds must be available for verification and are currently stored in the database without a separate encryption key. Treat backups as credentials. Do not share a QR code or include a database, screenshots of login setup or local logs in issues. There is no password-only fallback or self-service recovery. Keep a protected backup of your authenticator.

The host is the trust boundary. A local OS user with project access can run management commands and change the database. The planner is an internal component, never an authentication service. The local app uses loopback HTTP and a strict same-site session cookie. Session revocation, rate limits and the CSRF check do not protect a compromised workstation. Treat rendered inventory text and MCP results as untrusted data.

Report suspected problems privately through the author's [contact page](https://www.bakrmostafa.com/#contact). Include version, platform, and a minimal description without data or secrets. Avoid posting security details in public issues.

Linked apps in one project use the same access policy. The query endpoint may include full records from referenced apps. Use separate projects for unrelated audiences. Hiding a column in Studio changes presentation only. The audit trail records before and after values, user names, receipt IDs and reasons. Use synthetic data. Idempotency keys prevent accidental duplicate writes for the same user and app. They grant no access.
