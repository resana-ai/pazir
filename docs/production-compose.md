# Pazira deployment

Use `compose.production.yaml` as the complete application Compose file. It expects externally managed infrastructure. The development Compose project contains local services and development credentials and must stay separate.

Set each required variable in the deployment secret manager. The `:?required` expressions fail before startup if a required value is empty. Run `docker compose -f compose.production.yaml config --quiet` to check interpolation without printing resolved secrets. Provision the external network `resana-production` and restrict it to trusted services. Configure TLS and route only the web-facing origins listed below. The API must be reachable on the private network by its service name `pazira-api:8000`. Wait for `/readyz` before enabling traffic.

## Shared network

Attach the database, broker, cache, Core and the product's other dependencies to the existing `resana-production` Docker network. Every service explicitly joins `products` so migration jobs can resolve these hosts before the API starts. Coolify reads the network name before Compose expands environment variables. Keep the literal name in the production file.

For an isolated environment, put the network override in a second Compose file such as `compose.site.yaml` and use `docker compose -f compose.production.yaml -f compose.site.yaml config --quiet`. Use the same files for deployment. In Coolify, supply the merged manifest with the target network name already resolved.

```yaml
networks:
  products:
    external: true
    name: resana-staging
```

## Database and identity

Use separate PostgreSQL credentials for migrations and the runtime application role. The runtime role must have neither superuser privileges nor BYPASSRLS. Follow the database grants shipped with this product. Back up the database before the migration job. Set `RESANA_KAFKA_BOOTSTRAP` to the broker used by the participating services and grant the worker access to the topics in the product's event contracts.

Register `deploy/resana/product.yaml` with the shared Core installation. `CORE_PUBLIC_URL` is the public HTTPS issuer and `CORE_INTERNAL_URL` is the corresponding private origin. Set `PAZIRA_WEB_URL` to the public HTTPS origin of `pazira-web:3000` in both projects. Use origins without trailing slashes. Keep `PAZIRA_PLATFORM_CLIENT_SECRET` identical on both sides.

## Portal and retention

Route `PAZIRA_PORTAL_ORIGIN` with the `/welcome` path preserved to `pazira-portal:3000`. Set `PAZIRA_PORTAL_URL` on Core to that origin plus `/welcome`. Give the portal and HR console separate randomly generated session secrets. Use at least 32 bytes of entropy for the application and session secrets. Enable S3 object lock before the first document is uploaded, verify encryption, retention and private access, and match the configured region.

Before rollout, record an authorised hire in Core, deliver the outbox event through Kafka, verify that HR can confirm the draft and check the tasks created by the journeys worker. Repeat with a revoked grant and verify that confirmation fails. Validate portal OTP, document signing and retention before inviting production users.
