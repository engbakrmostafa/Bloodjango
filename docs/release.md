# Bloodjango 0.3.0 · Studio and mobile preview

Start with the English and Arabic inventory example. Provision a password in the terminal. On first browser login, leave the code blank to receive your private QR and recovery key. Save the key offline and verify your authenticator. No sample credentials are included.

- **Studio** can publish media, notices, layouts and numeric business rules. Export a saved design and import it into a matching workspace as a draft.
- **The assistant** can suggest a layout, field, rule or report using local Ollama or OpenAI. Administrators control the model, cloud consent and publication. The engine never runs generated SQL or code.
- **The backend** adds query chaining, related loading, grouped totals, result caches, pooling, background jobs and deployment checks.
- **Mobile** uses the same authenticated server. Android and iOS include native read-only lists and embedded web editing. HarmonyOS is source-only pending SDK validation. No hosted inventory, credentials, offline database or store releases are included.

## Packages

- Bloodjango-0.3.0.zip contains the source. Build the planner before launch.
- Bloodjango-0.3.0-Windows-x64.zip adds the compiled Windows planner. Extract into a new directory with Python installed, then open Start.cmd.
- Bloodjango-0.3.0-test.apk is a development build signed with a disposable certificate.
- Bloodjango-Simulator.zip is for an iPhone simulator on an Apple silicon Mac. It cannot be installed directly on a physical iPhone.
- SHA256SUMS.txt lists the package digests.

Use a private staging workspace with synthetic records. See the [setup instructions](https://github.com/engbakrmostafa/Bloodjango/blob/v0.3.0/README.md), [mobile guide](https://github.com/engbakrmostafa/Bloodjango/blob/v0.3.0/mobile/README.md), [HTTP benchmarks](https://github.com/engbakrmostafa/Bloodjango/blob/v0.3.0/docs/benchmarks.md) and [operating limits](https://github.com/engbakrmostafa/Bloodjango/blob/v0.3.0/docs/production.md).
