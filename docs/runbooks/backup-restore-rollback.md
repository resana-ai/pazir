# Backup, restore and rollback

For an installation from `compose.production.yaml`. These steps have not been rehearsed yet: run a restore on a spare database
before the first release and note the date here.

## What to keep

| What                    | Where                                                                               | Without it                                                                   |
| ----------------------- | ----------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| The PostgreSQL database | `PAZIRA_MIGRATION_DATABASE_URL`                                                     | everything is lost                                                           |
| Files                   | the bucket in `PAZIRA_S3_BUCKET` (signed contracts and documents, with object lock) | the database points to files that are gone                                   |
| `PAZIRA_SECRET_KEY`     | the secret store                                                                    | encrypted fields and links cannot be read, or people cannot be matched again |

Valkey holds only caches, limits and work in progress. While it is away the API logs `valkey.away`, each API process counts limits and keeps answers itself, and the pages go on; a change by an assistant is refused until Valkey is back. Events that Kafka has not received yet wait in the database.

## Backup

Every night, from a machine that reaches the database, and before every release. Row level security hides rows from the product's
role, so use a superuser or a role with `BYPASSRLS`. `pg_dump` stops with an error when rows would be missing.

```sh
pg_dump --format=custom --no-owner --file="pazira-$(date -u +%Y%m%dT%H%MZ).dump" "$BACKUP_DATABASE_URL"
```

`BACKUP_DATABASE_URL` starts with `postgresql://`, without `+asyncpg`. Encrypt the file, keep it on another machine, and delete it
after 30 days. Never keep the keys in the same place.

Copy the bucket after the database, to storage that this product's keys cannot delete from.

## Restore

1. Stop everything that writes: `docker compose -f compose.production.yaml stop pazira-api pazira-journeys pazira-web pazira-portal`.
2. Create an empty database with the same roles as before, then load the copy. `OWNER` is the role in `PAZIRA_MIGRATION_DATABASE_URL`.

   ```sh
   pg_restore --no-owner --role=OWNER --exit-on-error --dbname="$RESTORE_DATABASE_URL" pazira-DATE.dump
   ```

   Check that every role the product signs in with still has its rights on tables and sequences.
   Put back the files that are missing from the bucket.

3. Start with `docker compose -f compose.production.yaml up -d`. The migration job runs first and the others wait for it.
4. Deletions that people asked for after the copy was made are undone by it. Before opening the site, repeat every deletion request
   that Core lists since the time of the copy.
5. Check `/readyz` of the API, sign in, and open one record you know.

## Rollback

1. Note the commit that is running now, and take a backup.
2. Look at the migrations between the two releases: `git diff --stat OLD NEW -- apps | grep migrations`.
3. No new migration: deploy the old commit. Nothing else is needed.
4. New migrations that only add tables or columns: deploy the old commit and leave the database as it is. Do not run a downgrade.
5. A migration that removed or changed data: restore the backup from before the release. What people did since then is lost, so
   prefer a new release that repairs the fault.
