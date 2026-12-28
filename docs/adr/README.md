# Architecture decision records

| #                                                         | Decision                                                                         | Status                            |
| --------------------------------------------------------- | -------------------------------------------------------------------------------- | --------------------------------- |
| [0001](0001-record-architecture-decisions.md)             | Record architecture decisions                                                    | accepted                          |
| [0002](0002-vendored-platform-packages.md)                | Vendor `@resana/ui` and `resana-service` until they are published                | accepted                          |
| [0003](0003-typescript-7-and-classic-tooling.md)          | TypeScript 7 for the apps, 6.0 only inside lint and codegen tools                | accepted                          |
| [0004](0004-migrations-inside-the-api-package.md)         | Alembic migrations ship inside the API package                                   | accepted                          |
| [0005](0005-session-gate-in-next-proxy.md)                | The session gate lives in `src/proxy.ts`; the browser never sees a token         | accepted                          |
| [0006](0006-in-process-core-stand-in.md)                  | An in-process stand-in for Resana Core in dev, compose and tests                 | superseded by 0016                |
| [0007](0007-persian-first-locale.md)                      | Persian first: no Accept-Language redirect                                       | accepted                          |
| [0008](0008-lean-runtime-images.md)                       | Lean runtime images                                                              | accepted                          |
| [0009](0009-journeys-on-postgres-timers.md)               | Journeys run on durable PostgreSQL timers, not Temporal                          | accepted                          |
| [0010](0010-signing-ceremony.md)                          | The signing ceremony: exact hash, step-up code, hash chain, object lock          | accepted                          |
| [0011](0011-encrypted-documents-and-resumable-uploads.md) | Documents: encrypted at rest, resumable uploads, named readers only              | accepted                          |
| [0012](0012-portal-as-its-own-app.md)                     | The new-hire portal is its own Next.js app under /welcome                        | accepted                          |
| [0013](0013-pdf-rendering-through-core.md)                | PDFs are rendered by Core's document service                                     | accepted                          |
| [0014](0014-demo-data-through-the-api.md)                 | Demo data goes through the API                                                   | accepted                          |
| [0015](0015-keda-on-due-journey-timers.md)                | The journeys worker scales on due timers from the product chart                  | accepted                          |
| [0016](0016-run-on-the-vendored-real-core.md)             | Pazira runs on the vendored, real Resana Core; no stand-ins                      | accepted                          |
| [0017](0017-drafts-from-core-hire-records.md)             | Drafts start from the hires other products record in Core (`core.hire.recorded`) | accepted                          |
| [0018](0018-resana-hire-stack.md)                         | Pazira joins the Resana Hire Stack (Tier A, the previous Core)                   | superseded by 0016, 0017 and 0019 |
| [0019](0019-features-that-need-the-previous-core.md)      | What only the previous Core offered is off by default; the rest runs on Core v2  | accepted                          |
| [0020](0020-vendor-integrity.md)                          | Verify both the upstream Core snapshot and the local maintenance patch           | proposed                          |
