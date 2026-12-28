# Run a private onboarding walkthrough

Use separate browser profiles for HR and the new hire. Both use Core, but the HR console and the welcome portal are independent OAuth clients. The [system diagram](../DEVELOPMENT.md#architecture) shows how a record moves between the API, storage and the journeys worker.

## Install the workspace

Use a disposable host with Docker Compose supporting `--watch`, Make, uv with Python 3.14, Node 24 and pnpm 12. From the repository root run

```bash
make install
make dev
```

The first target installs all locked Python and JavaScript packages. The second starts [the development stack](../compose.yaml) and watches the sources. In a second terminal check each service.

```bash
docker compose ps
curl -fsS http://localhost:8080/readyz
curl -fsS http://localhost:8000/readyz
curl -fsS http://localhost:3000/api/healthz
curl -fsS http://localhost:3002/welcome/api/healthz
```

On an empty project, run `make seed-demo` once to create fictional people and their assignments. Use the [development role table](../DEVELOPMENT.md#quick-start) and [Mailpit](http://localhost:8025). Keep verification codes, invitation links and documents private. Use synthetic data only.

## Check a handoff

1. As the seeded people operations administrator, open [the HR console](http://localhost:3000). Find a seeded hire, open the onboarding record and check its manager, start date and assigned tasks.
2. In a different browser profile, sign in as that hire through [the welcome portal](http://localhost:3002/welcome). If the portal needs an invitation, use the message for that fictional hire in the development inbox. Leave other people's invitations untouched.
3. Complete one task assigned to the new hire. Refresh the HR record. Check the completed task and verify the IT or manager task remains with its original owner.
4. To inspect a template, use the legal reviewer account and open the exact submitted version. The [template review guide](contract-template-review.md) explains the optional second review and the rules for independent reviewers.

## Follow a connected hire

In a shared installation, an authorized Core hire event can create a **draft**. The hire's onboarding grant is separate from application access. HR confirms the record before the person is invited. If a record is missing, check the organization, product activation, grant and event consumer before entering a second copy manually. Use the [service contracts](../DEVELOPMENT.md#service-contracts) for event names.

The [journeys worker](../apps/journeys) handles timers and relays. A healthy HR page by itself cannot confirm that timers are advancing. A portal sign-in failure often points to the callback path or a session belonging to a different account. Keep the `/welcome` prefix on the portal's public and callback URLs.

Use `docker compose stop` to pause the stack while keeping local data. The [Makefile](../Makefile) target `make down` deliberately drops development volumes. Reserve it for a disposable reset.
